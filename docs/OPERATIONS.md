# Manual de operaciones

El día a día: qué hay en marcha, cómo van las copias, cómo lanzar algo a mano, cómo se ve un sistema sano y cómo restaurar. Cómo está montado: [`ARCHITECTURE.md`](ARCHITECTURE.md). Cómo se hace un cambio: [`WORKFLOW.md`](WORKFLOW.md).

**Cómo leer las órdenes:**

- Funcionan **desde cualquier carpeta**. Cada bloque dice en qué máquina va: el portátil o el servidor principal.
- Usan la función `svc` de [`SETUP.md`](SETUP.md), paso 12, que tienes en tu `~/.bashrc` del portátil y del servidor principal. Hace falta porque los contenedores son de `svc_runner`, no tuyos. Pide la contraseña de sudo de esa máquina.
- Lo que va entre `<…>` lo cambias tú. Por ejemplo, `<base>` por el nombre de una base de datos.
- **`main` es la instancia de Postgres de los ejemplos:** cambia `pg-main` por `pg-<tu instancia>` ([`NAMING.md`](NAMING.md), apartado 3).
- **`servidor` es tu alias de ssh del servidor principal.** Si entras con otro nombre (por ejemplo `mi-servidor`), cámbialo en las órdenes de `ssh` y `scp`.
- **En DEV** (en `vm`): cambia `prod` por `dev`. Lo del servidor principal también se hace en `vm`, sin `ssh servidor`, y la carpeta de las copias es `<instalación>/dev-vm`.
- Los bloques de este manual están **probados**: el CI (workflow `lifecycle`) los ejecuta tal cual en cada PR. Lo que depende de SELinux o Tailscale, que el CI no tiene, está marcado **«por comprobar en el portátil»**.

## 1. Qué hay desplegado

| Contenedor | Máquina | Cómo corre | Quién lo lanza |
| --- | --- | --- | --- |
| `prod-pg-main` (Postgres) | Portátil | **Siempre** | systemd, al encender |
| `prod-ff-<instancia>` (Firefly III, uno por instancia) | Portátil | Según su `start_mode` | systemd al encender (`always`), o tú (`on_demand`); espera a que Postgres esté sano |
| `prod-ff-<instancia>-cron` (tareas de esa instancia) | Portátil | No es un contenedor: lanza una orden dentro de su Firefly | `prod-ff-<instancia>-cron.timer`, a la hora de su `tasks_schedule` |
| `prod-pgadmin-<instancia>` (pgAdmin 4, normalmente una) | Portátil | Según su `start_mode` | systemd al encender (`always`), o tú (`on_demand`) |
| `prod-ffimport-<instancia>` (Data Importer de Firefly, normalmente uno) | Portátil | Según su `start_mode` | systemd al encender (`always`), o tú (`on_demand`) |
| `prod-backup` (copia diaria) | Portátil | **Duerme** y despierta un rato | `prod-backup.timer`, a la hora de `backup_schedule` |
| `prod-backup-copy` (envío al servidor principal) | Portátil | **Duerme** y despierta un rato | `prod-backup-copy.timer`, a la hora de `backup_copy_schedule` |
| `prod-backup-server` (recibe las copias) | Servidor principal | Según su `start_mode` | systemd al encender (`always`), o tú (`on_demand`) |
| `prod-obs-metrics` y `prod-obs-logs` (el almacén de la observabilidad: VictoriaMetrics y VictoriaLogs, [`OBSERVABILITY.md`](OBSERVABILITY.md)) | Servidor principal | Según su `start_mode` | systemd al encender (`always`), o tú (`on_demand`) |
| `prod-obs-node` (`node_exporter`), `prod-obs-agent` (`vmagent`), `prod-obs-journal` (Fluent Bit) y, del sistema, `infra-podman-obs-gpu.timer` si hay GPU (los agentes de la observabilidad) | Cada máquina de `obs_agent_hosts` (el servidor principal y, desde la 3b, el portátil) | Según su `start_mode` | systemd al encender (`always`), o tú (`on_demand`) |
| `prod-litellm-<instancia>` (LiteLLM, la pasarela de modelos: una local y otra externa, [`services/litellm.md`](services/litellm.md)) | Servidor principal | Según su `start_mode` | systemd al encender (`always`), o tú (`on_demand`) |

El `start_mode` dice quién arranca cada uno, no quién lo para: con `systemctl --user stop` lo paras tú, sea cual sea. Si algo arranca y lo que necesita está parado, se arranca también: el importador enciende su Firefly, y este su Postgres ([`START_MODE.md`](START_MODE.md), apartado 4).

Los horarios están en tu inventario; una tarea sin horario no tiene temporizador y solo la lanzas tú ([`START_MODE.md`](START_MODE.md), apartado 5). Si el portátil estaba apagado a la hora de un temporizador, la tarea se hace al encenderlo. Además, en **tu** usuario del portátil, `infra-podman-backup-notify.timer` mira cada hora cómo van las copias y te avisa en el escritorio si algo falla. No es un contenedor.

En el portátil:

<!-- test: deployed -->
```bash
svc podman ps                          # los que corren siempre
svc systemctl --user list-timers       # los que duermen: cuándo despiertan (NEXT) y la última vez (LAST)
sudo ls ~svc_runner/.config/containers/systemd/ ~svc_runner/.config/systemd/user/   # todo lo desplegado
```

En el servidor principal, la primera orden muestra `prod-backup-server`, `prod-obs-metrics` y `prod-obs-logs`.

Firefly, en el portátil. Cada instancia (por ejemplo `casa` o `canary`, [`services/README.md`](services/README.md)) tiene su contenedor, su temporizador y su puerto; cambia `<instancia>` por la suya:

<!-- test: deployed-firefly -->
```bash
svc podman ps --filter label=infra.component=app      # todas las aplicaciones, cada instancia con (healthy)
svc systemctl --user list-timers 'prod-ff-*'      # las tareas de cada instancia: cuándo tocan (NEXT) y la última vez (LAST)
svc podman port prod-ff-<instancia>               # su puerto: 8080/tcp -> 127.0.0.1:<puerto>
```

Cada instancia se abre desde su lanzador del menú («Firefly III (<instancia>)») o en el navegador, en `http://127.0.0.1:<puerto>`.

pgAdmin, en el portátil ([`services/pgadmin.md`](services/pgadmin.md)):

<!-- test: deployed-pgadmin -->
```bash
svc podman ps --filter label=infra.app=pgadmin-<instancia>   # en marcha, con (healthy)
svc podman port prod-pgadmin-<instancia>                     # su puerto: 8080/tcp -> 127.0.0.1:<puerto>
```

Se abre desde su lanzador («pgAdmin 4 (<instancia>)») o en `http://127.0.0.1:<puerto>`.

El Data Importer de Firefly, en el portátil ([`services/firefly_importer.md`](services/firefly_importer.md)):

<!-- test: deployed-ffimport -->
```bash
svc podman ps --filter label=infra.app=ffimport-<instancia>   # en marcha, con (healthy)
svc podman port prod-ffimport-<instancia>                     # su puerto: 8080/tcp -> 127.0.0.1:<puerto>
```

Se abre desde su lanzador («Firefly Importer (<instancia>)») o en `http://127.0.0.1:<puerto>`. Cómo importar un extracto: su página, apartado 6.

LiteLLM, en el servidor principal ([`services/litellm.md`](services/litellm.md)). Cada instancia, la local y la externa, con su contenedor y sus dos puertos:

<!-- test: deployed-litellm -->
```bash
svc podman ps --filter label=infra.app=litellm-<instancia>   # en marcha, con (healthy)
svc podman port prod-litellm-<instancia>                     # 4000/tcp, su API, y 4001/tcp, sus métricas, ambos en 127.0.0.1
```

Los clientes llegan por Tailscale, al puerto de su API (`tailscale serve`); en el propio servidor, en `http://127.0.0.1:<puerto>`.

## 2. Estado de los backups

En el portátil:

<!-- test: status -->
```bash
cat /var/lib/infra-podman/backup-status/prod-backup.status        # la copia diaria
cat /var/lib/infra-podman/backup-status/prod-backup-copy.status   # el envío al servidor principal
```

Lo que importa:

- `result=ok`: la última vez fue bien. En el envío, `result=unreachable` es que el servidor principal no respondía; no es un fallo, lo reintenta cada hora.
- `last_ok=`: la fecha de la última copia buena.
- `usage=` (solo el envío): cuánto ocupan tus copias en el servidor principal, sobre el tope de 30 GB.
- `message=`: qué ha pasado, en español. Si algo falla, dice qué hacer.

**Logs**, con lo que se volcó, lo que se guardó y cualquier error (nunca las claves):

```bash
sudo journalctl _SYSTEMD_USER_UNIT=prod-backup.service -n 50
sudo journalctl _SYSTEMD_USER_UNIT=prod-backup-copy.service -n 50
```

**Las copias que hay en el portátil**, la última de cada cosa (quita `--latest 1` para verlas todas):

<!-- test: snapshots -->
```bash
img=$(sudo sed -n 's/^Image=//p' ~svc_runner/.config/containers/systemd/prod-backup.container)
svc podman run --rm --network=none --security-opt label=disable -v prod-backup-repo:/repo:ro \
  --secret prod-backup-restic-password,type=env,target=RESTIC_PASSWORD -e RESTIC_REPOSITORY=/repo \
  "$img" --no-lock snapshots --latest 1
```

- La primera línea lee qué imagen de restic está instalada.
- La ruta de cada copia dice qué es: `/backup/pg-main/pgdump/<base>` (una base), `/backup/pg-main/pgdump/_roles` (los roles, sin contraseñas) o `/backup/infra-podman/files/data-repo` (tu repo de datos).
- `--security-opt label=disable`: en Fedora, el volumen es privado del contenedor de backup para SELinux. Así otro contenedor puede leerlo sin cambiar esa marca. Con `:ro` y `--no-lock` solo lee: no toca nada. Por comprobar en el portátil.
- Para ver las copias del servidor principal, mira el apartado 5.2.

## 3. Lanzar a mano

En el portátil. Cada orden espera a que termine; sin salida es que ha ido bien.

<!-- test: run-now -->
```bash
svc systemctl --user start prod-backup.service        # una copia ahora (segundos o minutos)
svc systemctl --user start prod-backup-copy.service   # enviarla al servidor principal ahora
grep -h '^result=' /var/lib/infra-podman/backup-status/prod-backup*.status   # dos result=ok
```

Otras:

| Qué | Orden | Dónde |
| --- | --- | --- |
| Arrancar o parar una instancia de `start_mode: on_demand` ([`START_MODE.md`](START_MODE.md)) | `svc systemctl --user start prod-<corto>-<instancia>.service`, o `stop` | La suya |
| Ver a quién afecta parar algo, antes de pararlo ([`START_MODE.md`](START_MODE.md), apartado 4) | `svc systemctl --user list-dependencies --reverse --all prod-pg-main.service` | La suya |
| Reiniciar Postgres | `svc systemctl --user restart prod-pg-main.service` | Portátil |
| Reiniciar el servidor de copias | `svc systemctl --user restart prod-backup-server.service` | Servidor principal |
| Comprobar ahora el aviso de escritorio | `systemctl --user start infra-podman-backup-notify.service` (tu usuario, sin `svc`) | Portátil |
| Consola de Postgres | `svc podman exec -it prod-pg-main psql -U <superusuario> -d postgres` | Portátil |

## 4. Cómo se ve un sistema sano

Repásalo tras un reinicio, tras un `apply` o cuando quieras quedarte tranquilo.

**De un vistazo:** `./deploy.sh plan check --env <entorno>` (añade `--limit <máquina>` para una sola). Solo lee. Por cada máquina dice:

| Bloque | Qué dice |
| --- | --- |
| `SERVICIOS` | Cada contenedor: en marcha o parado, sano o no, por dónde se entra, sus redes y su imagen. `FALTA` si una instancia del inventario no tiene contenedor. Al final de cada línea, su `start_mode`: `on_demand` y parado sin error no es un problema. `PENDIENTE DE APLICAR` si el inventario dice otro modo que la máquina ([`START_MODE.md`](START_MODE.md)) |
| `TAREAS PROGRAMADAS` | Cada temporizador: activo o no, cuándo salta, cuándo saltó y cómo terminó |
| `REDES` y `VOLÚMENES` | Los que hay y de qué instancia son. De cada red, a dónde deja salir, tal como la tiene Podman: `interna (sin salida)`, `salida SOLO a <direcciones>` o `CON SALIDA A TODO` |
| `COPIAS` | Qué copia el backup de esa máquina, línea a línea, y el resultado de la última copia y del último envío (apartado 2). `FUERA DE LA COPIA`: un volumen que nada copia; se activa con `backup:` en su instancia ([`services/README.md`](services/README.md), apartado 8) |
| `SECRETOS` | Cuántos pide el inventario y cuáles faltan |
| `SOBRA` | Lo que hay en la máquina y el inventario ya no declara. No es un fallo |
| `RESUMEN` | `todo correcto`, o la lista de problemas |

Vale igual para cualquier aplicación: las encuentra por sus etiquetas ([`NAMING.md`](NAMING.md), apartado 6). Lo que sigue es lo mismo a mano, pieza a pieza.

**En el portátil:**

<!-- test: healthy -->
```bash
svc systemctl --user is-active prod-pg-main.service prod-backup.timer prod-backup-copy.timer
svc podman healthcheck run prod-pg-main && echo sano
svc podman port prod-pg-main
grep -h '^result=' /var/lib/infra-podman/backup-status/prod-backup*.status
```

| Orden | Lo que tiene que salir |
| --- | --- |
| `is-active` | Tres líneas `active`: Postgres en marcha y los dos temporizadores esperando su hora |
| `healthcheck` | `sano` |
| `podman port` | Nada: Postgres no publica ningún puerto |
| `grep` | Dos líneas `result=ok`. `result=unreachable` en la segunda solo si el servidor principal está apagado o fuera de Tailscale |

**Firefly, en el portátil:**

Por cada instancia, con su nombre y su puerto:

<!-- test: healthy-firefly -->
```bash
svc systemctl --user is-active prod-ff-<instancia>.service prod-ff-<instancia>-cron.timer
svc podman healthcheck run prod-ff-<instancia> && echo sano
svc podman port prod-ff-<instancia>
curl -s http://127.0.0.1:<puerto>/health; echo
```

| Orden | Lo que tiene que salir |
| --- | --- |
| `is-active` | Dos líneas `active`: esa instancia en marcha y su temporizador esperando su hora |
| `healthcheck` | `sano`: responde y lee su base |
| `podman port` | Una sola línea, `8080/tcp -> 127.0.0.1:<puerto>`: solo se llega desde el portátil |
| `curl` | `OK` |

**pgAdmin, en el portátil:**

<!-- test: healthy-pgadmin -->
```bash
svc systemctl --user is-active prod-pgadmin-<instancia>.service
svc podman healthcheck run prod-pgadmin-<instancia> && echo sano
svc podman port prod-pgadmin-<instancia>
curl -s http://127.0.0.1:<puerto>/misc/ping; echo
```

| Orden | Lo que tiene que salir |
| --- | --- |
| `is-active` | `active` |
| `healthcheck` | `sano`: responde |
| `podman port` | Una sola línea, `8080/tcp -> 127.0.0.1:<puerto>`: solo se llega desde el portátil |
| `curl` | `PING` |

**El Data Importer de Firefly, en el portátil:**

<!-- test: healthy-ffimport -->
```bash
svc systemctl --user is-active prod-ffimport-<instancia>.service
svc podman healthcheck run prod-ffimport-<instancia> && echo sano
svc podman port prod-ffimport-<instancia>
curl -s http://127.0.0.1:<puerto>/health; echo
```

| Orden | Lo que tiene que salir |
| --- | --- |
| `is-active` | `active` |
| `healthcheck` | `sano`: responde. No mira si Firefly responde |
| `podman port` | Una sola línea, `8080/tcp -> 127.0.0.1:<puerto>`: solo se llega desde el portátil |
| `curl` | `OK` |

Y el aviso de escritorio, en tu usuario: `systemctl --user is-active infra-podman-backup-notify.timer` → `active`.

**En el servidor principal:**

<!-- test: healthy-server -->
```bash
svc systemctl --user is-active prod-backup-server.service
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:18000/
```

Tiene que salir `active` y `401`: el servidor responde y pide contraseña. Además, `sudo tailscale serve status` tiene que mostrar el puerto 18000.

LiteLLM, en el servidor principal, cada instancia:

<!-- test: healthy-litellm -->
```bash
svc systemctl --user is-active prod-litellm-<instancia>.service
svc podman healthcheck run prod-litellm-<instancia> && echo sano
svc podman port prod-litellm-<instancia>
curl -s http://127.0.0.1:<puerto>/health/readiness; echo
```

| Orden | Lo que tiene que salir |
| --- | --- |
| `is-active` | `active` |
| `healthcheck` | `sano`: atiende. No mira si los modelos responden |
| `podman port` | Dos líneas, `4000/tcp -> 127.0.0.1:<puerto>` y la de sus métricas: solo se llega desde el servidor y, por `tailscale serve`, desde tu red de Tailscale |
| `curl` | Un JSON con `"status"` |

Si un modelo local no responde, el problema está en su servidor de modelos: `./deploy.sh plan check --limit servidor` lo dice en «SERVICIOS DE FUERA».

El almacén de la observabilidad, también en el servidor principal:

<!-- test: healthy-obs -->
```bash
svc systemctl --user is-active prod-obs-metrics.service prod-obs-logs.service
curl -s http://127.0.0.1:18010/health; echo
curl -s http://127.0.0.1:18011/health; echo
```

Tiene que salir `active` dos veces y `OK` dos veces. Con el disco cifrado, además, el apartado 6.2. `sudo tailscale serve status` tiene que mostrar los puertos 18010 y 18011. Sus interfaces web, desde el portátil por Tailscale: `http://<servidor>:18010/vmui` (métricas) y `http://<servidor>:18011/select/vmui` (logs), con el nombre del servidor en tu red de Tailscale.

Los agentes, en cada máquina que envía (el servidor principal y, desde la 3b, el portátil):

<!-- test: healthy-obs-agent -->
```bash
svc systemctl --user is-active prod-obs-node.service prod-obs-agent.service prod-obs-journal.service
curl -s http://127.0.0.1:8429/health; echo
curl -s http://127.0.0.1:2020/api/v1/health; echo
```

Tiene que salir `active` tres veces, `OK` y `ok` (la salud de Fluent Bit). Con GPU, además, `systemctl is-active infra-podman-obs-gpu.timer` dice `active`. En la web de métricas, `node_load1{machine="<máquina>"}` muestra datos de los últimos minutos; en la de logs, `_SYSTEMD_USER_UNIT:"prod-obs-agent.service"` muestra sus líneas.

Si algo no sale así: los logs del apartado 2 y [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md).

## 5. Restaurar

Reglas, en todos los casos:

- **Nunca encima de la base que tienes.** Se restaura con otro nombre (`<base>_restaurada`), lo compruebas y después se cambia por la buena. Si la copia resulta mala, no has perdido nada.
- **El volcado sin cifrar no toca ningún disco.** Va de restic directo a Postgres o, como mucho, pasa por la memoria (`/dev/shm`) y se borra.
- Para leer las copias **basta la clave de restic** (`backup-restic-password` en KeePassXC).

**Lo normal: el script.** `scripts/restore-db.sh`, en el portátil y desde tu copia del repo, hace 5.1 o 5.2 de una vez. Restaura con el nombre `<base>_restaurada`, compara las filas de cada tabla con la base en uso y borra la restaurada. Si algo falla, también la borra, y el volcado sin cifrar nunca queda en el servidor principal. `-h` lo explica todo. Las órdenes de 5.1 y 5.2 quedan como plan B, si el script falla.

Comprobar la copia local:

<!-- test: restore-script-local -->
```bash
scripts/restore-db.sh pg-main <base>
```

Comprobar la del servidor principal. Te pedirá allí la contraseña de sudo y la clave de restic:

<!-- test: restore-script-server -->
```bash
scripts/restore-db.sh --server servidor pg-main <base>
```

- Sale `IGUALES` si la copia tiene las mismas filas que la base en uso. Si algo ha cambiado después de la copia, sale `DISTINTAS` con las tablas y sus filas (solo números) y termina con 3: no es un fallo.
- **Para restaurar de verdad**, lo mismo con `--swap`. Antes, para la aplicación que usa la base y cierra pgAdmin: el script no la cambia si alguien está conectado. Con Firefly, para también su importador, que podría volver a encenderla (R74). Te pide que escribas el nombre de la base y deja la de antes como `<base>_antigua`. Al terminar te dice cómo deshacerlo y qué falta (`apply postgres`, arrancar la aplicación).
- Otra copia que no sea la más nueva: `--snapshot <ID>` (apartado 2). **Tras volver atrás de una actualización, la buena no es la más nueva:** [`IMAGE_UPDATES.md`](IMAGE_UPDATES.md), apartado 6.

### 5.1 Desde la copia local

En el portátil. No para nada: la base que tienes sigue funcionando.

**Paso 1. Restaurar con otro nombre.**

<!-- test: restore-local -->
```bash
db=<base>
superuser=<superusuario>
img=$(sudo sed -n 's/^Image=//p' ~svc_runner/.config/containers/systemd/prod-backup.container)
svc podman exec prod-pg-main createdb -U "$superuser" -T template0 "${db}_restaurada"
svc podman run --rm --network=none --security-opt label=disable -v prod-backup-repo:/repo:ro \
  --secret prod-backup-restic-password,type=env,target=RESTIC_PASSWORD -e RESTIC_REPOSITORY=/repo \
  "$img" --no-lock dump --path "/backup/pg-main/pgdump/$db" latest "/backup/pg-main/pgdump/$db/$db.dump" \
  | svc podman exec -i prod-pg-main pg_restore -U "$superuser" -d "${db}_restaurada" --single-transaction --exit-on-error
```

- `<superusuario>` es el `superuser:` de tu repo de datos.
- `latest` es la copia más nueva. Para otra, pon su ID (la primera columna de `snapshots` sin `--latest 1`, apartado 2).
- Si `pg_restore` falla, la base nueva queda vacía. Bórrala antes de repetir: `svc podman exec prod-pg-main dropdb -U "$superuser" "${db}_restaurada"`.

**Paso 2. Mirar que es lo que esperas.** Las tablas y cuántas filas tienen, aproximadamente:

<!-- test: check-restored -->
```bash
svc podman exec prod-pg-main psql -U "$superuser" -d "${db}_restaurada" -c "SELECT schemaname, relname, n_live_tup FROM pg_stat_user_tables ORDER BY 1, 2"
```

**Paso 3. Cambiarla por la que tienes.** Si la usa una aplicación (desde la fase 2), párala antes: `svc systemctl --user stop prod-<aplicación>.service`. Con Firefly, para también su importador: si se arranca o se reinicia, la vuelve a encender (R74).

<!-- test: swap -->
```bash
svc podman exec prod-pg-main psql -U "$superuser" -d postgres -1 \
  -c "ALTER DATABASE \"$db\" RENAME TO \"${db}_antigua\"" -c "ALTER DATABASE \"${db}_restaurada\" RENAME TO \"$db\""
```

- La de antes queda como `<base>_antigua`. Para deshacerlo, renombra al revés.
- Cuando estés seguro, bórrala: `svc podman exec prod-pg-main dropdb -U "$superuser" "${db}_antigua"`.
- Arranca la aplicación si la paraste: `svc systemctl --user start prod-<aplicación>.service`.
- Los permisos sobre la propia base (quién puede conectarse) no van en la copia. Desde la fase 2 los pondrá Ansible con un `apply postgres` (ROADMAP).

### 5.2 Desde el servidor principal

Para cuando la copia local no está o no sirve. Se lee **directamente del volumen del servidor principal**: no hace falta su servidor de copias ni su contraseña, solo la clave de restic. Funciona aunque el servidor esté caído.

**Paso 1, en el servidor principal.** Saca el volcado a la memoria del servidor principal, no a su disco.

**Ojo: en el servidor principal, no en el portátil.** En otra máquina, podman crea en silencio un volumen vacío con ese nombre y restic contesta `repository does not exist`. Si te pasa, borra ese volumen vacío en esa máquina (`svc podman volume rm prod-backup-server-data`), **nunca en el servidor principal**.

- `<imagen_de_restic>`: la línea que da en el portátil `sudo sed -n 's/^Image=//p' ~svc_runner/.config/containers/systemd/prod-backup.container`. Es la misma que `restic_image` en `playbooks/group_vars/all/images.yml`.
- `<instalación>`: tu `infra_site` (por ejemplo, `laperl`).
- La clave de restic se pega cuando la pide; no se ve ni se guarda.

<!-- test: server-dump -->
```bash
img=<imagen_de_restic>
db=<base>
read -rs -p 'Clave de restic: ' key; echo
install -m 600 /dev/null /dev/shm/restaurar.dump
printf '%s' "$key" | svc podman run --rm -i --network=none -v prod-backup-server-data:/data:ro \
  -e RESTIC_REPOSITORY=/data/<instalación>/prod-laptop -e RESTIC_PASSWORD_FILE=/dev/stdin \
  "$img" --no-lock dump --path "/backup/pg-main/pgdump/$db" latest "/backup/pg-main/pgdump/$db/$db.dump" > /dev/shm/restaurar.dump
unset key
```

Para ver antes qué copias hay, la misma orden con `snapshots --latest 1` en lugar de todo lo que va desde `dump`, y sin `> /dev/shm/restaurar.dump`.

**Paso 2, en el portátil.** Lo carga en una base nueva y lo borra del servidor principal:

<!-- test: server-restore -->
```bash
db=<base>
superuser=<superusuario>
svc podman exec prod-pg-main createdb -U "$superuser" -T template0 "${db}_restaurada"
ssh -n servidor cat /dev/shm/restaurar.dump \
  | svc podman exec -i prod-pg-main pg_restore -U "$superuser" -d "${db}_restaurada" --single-transaction --exit-on-error
ssh servidor rm /dev/shm/restaurar.dump
```

Y sigue con los pasos 2 y 3 de 5.1.

### 5.3 El repo de datos

Si lo borras o lo estropeas. En el portátil, lo saca de la copia local a una carpeta nueva, sin tocar el que tienes:

<!-- test: data-repo -->
```bash
img=$(sudo sed -n 's/^Image=//p' ~svc_runner/.config/containers/systemd/prod-backup.container)
install -m 600 /dev/null /dev/shm/datos.bundle
svc podman run --rm --network=none --security-opt label=disable -v prod-backup-repo:/repo:ro \
  --secret prod-backup-restic-password,type=env,target=RESTIC_PASSWORD -e RESTIC_REPOSITORY=/repo \
  "$img" --no-lock dump --path /backup/infra-podman/files/data-repo latest \
  /backup/infra-podman/files/data-repo/infra-podman-data.bundle > /dev/shm/datos.bundle
git clone -q /dev/shm/datos.bundle ~/infra-podman-datos-restaurados && rm /dev/shm/datos.bundle
git -C ~/infra-podman-datos-restaurados log -1 --format='%h %ad %s'
```

Tiene todos los commits, con sus firmas, tal como estaban tras la última ejecución correcta de `deploy.sh`.

### 5.4 Portátil perdido o nuevo

En el servidor principal están tus bases y tu repo de datos. Necesitas tu copia de `infra-pro.kdbx` (la que guardas a mano), tu cuenta de GitHub y el servidor principal encendido. En este orden:

1. **Prepara el portátil nuevo:** [`SETUP.md`](SETUP.md), pasos 0 a 10.
2. **En el servidor principal**, saca el repo de datos a su memoria, como en 5.2:
   <!-- test: lost-server -->
   ```bash
   img=<imagen_de_restic>
   read -rs -p 'Clave de restic: ' key; echo
   install -m 600 /dev/null /dev/shm/restaurar.bundle
   printf '%s' "$key" | svc podman run --rm -i --network=none -v prod-backup-server-data:/data:ro \
     -e RESTIC_REPOSITORY=/data/<instalación>/prod-laptop -e RESTIC_PASSWORD_FILE=/dev/stdin \
     "$img" --no-lock dump --path /backup/infra-podman/files/data-repo latest \
     /backup/infra-podman/files/data-repo/infra-podman-data.bundle > /dev/shm/restaurar.bundle
   unset key
   ```
   `<imagen_de_restic>`: `restic_image` en `playbooks/group_vars/all/images.yml`, en GitHub.
3. **En el portátil nuevo**, tráelo y bórralo del servidor principal:
   <!-- test: lost-laptop -->
   ```bash
   scp -q servidor:/dev/shm/restaurar.bundle /dev/shm/datos.bundle && ssh servidor rm /dev/shm/restaurar.bundle
   git clone -q /dev/shm/datos.bundle ~/infra-podman-data && rm /dev/shm/datos.bundle
   git -C ~/infra-podman-data remote remove origin
   git -C ~/infra-podman-data log -1 --format='%h %ad %s'
   ```
4. **Configura ese repo:** la firma y la línea `data_repo` ([`SETUP.md`](SETUP.md), paso 14, puntos 2 y 5).
5. **Despliega**, desde tu copia del código y con `--limit laptop`: `./deploy.sh secrets`, y `plan` y `apply` de `base`, `postgres` y `backup`.
6. **Las bases:** como 5.2, una por una. En la fase 1 no hay ninguna aparte de `postgres`, que la prepara Ansible.
7. **Comprueba** que todo está sano (apartado 4).

La copia local del portátil nuevo empieza vacía. El servidor principal sigue guardando todas las anteriores.

## 6. El disco cifrado del almacén

El disco USB del servidor principal donde vive el almacén de la observabilidad (SPEC 4.8, R62, R70): LUKS2 con dos llaves y Btrfs con un subvolumen por uso. Cómo encaja: [`OBSERVABILITY.md`](OBSERVABILITY.md), apartado 7. Todo se hace a mano y una vez; Ansible solo comprueba que el almacén está en un dispositivo cifrado.

| Pieza | Valor |
| --- | --- |
| Volumen LUKS y etiqueta de la partición | `usbcdata` (`/dev/mapper/usbcdata`, `/dev/disk/by-partlabel/usbcdata`) |
| Llave de la máquina | `/etc/cryptsetup-keys.d/usbcdata.key`, solo root; copia en KeePassXC, en base64 |
| Llave de recuperación | La de `systemd-cryptenroll --recovery-key`, en KeePassXC |
| Subvolúmenes | `@obs` (montado en `/srv/obs`, de `svc_runner`, 0700), `@backups`, `@models`, `@sync-laptop`, `@media`, `@games` (sin montar hasta que se usen) |

### 6.1 Prepararlo

En el servidor principal. **Borra el disco entero:** antes, `lsblk`, `findmnt` y `sudo lsof /dev/sdX*` para ver que nadie lo usa. Cada orden que destruye algo va después de su prueba en seco.

```bash
# El disco por su número de serie, no por /dev/sdX (cambia entre arranques)
DISK='/dev/disk/by-id/usb-<modelo>_<serie>-0:0'
# Borrar las firmas: primero en seco (--no-act), después sin él
sudo wipefs --all --no-act "$DISK"-part* "$DISK"
# Una partición GPT de tipo «Linux LUKS»: primero en seco (--no-act), después sin él
printf 'label: gpt\nname=usbcdata, type=CA7D7CCB-63ED-4C53-861C-1742536059CC\n' | sudo sfdisk --no-act "$DISK"
sudo udevadm settle; PART='/dev/disk/by-partlabel/usbcdata'
# La llave de la máquina: 4 KiB aleatorios, solo root
sudo install -d -m 0700 /etc/cryptsetup-keys.d
sudo sh -c 'umask 077 && head -c 4096 /dev/urandom > /etc/cryptsetup-keys.d/usbcdata.key'
# LUKS2 con esa llave (pide escribir YES) y la de recuperación, que se copia a KeePassXC
sudo cryptsetup luksFormat --type luks2 --label usbcdata --key-file /etc/cryptsetup-keys.d/usbcdata.key "$PART"
sudo systemd-cryptenroll --unlock-key-file=/etc/cryptsetup-keys.d/usbcdata.key --recovery-key "$PART"
sudo cryptsetup open --test-passphrase "$PART"            # escribe la de recuperación: sin salida es que vale
sudo base64 -w0 /etc/cryptsetup-keys.d/usbcdata.key; echo  # a KeePassXC, atributo protegido; después, clear
# Btrfs y los subvolúmenes
sudo cryptsetup open --key-file /etc/cryptsetup-keys.d/usbcdata.key "$PART" usbcdata
sudo mkfs.btrfs --label usbcdata /dev/mapper/usbcdata
TOP=$(mktemp -d); sudo mount /dev/mapper/usbcdata "$TOP"
for s in obs backups models sync-laptop media games; do sudo btrfs subvolume create "$TOP/@$s"; done
sudo umount "$TOP" && rmdir "$TOP" && sudo cryptsetup close usbcdata
```

**Abrirlo y montarlo al arrancar.** Copia antes `/etc/crypttab` y `/etc/fstab`. En `/etc/crypttab`, con el UUID de `sudo cryptsetup luksUUID "$PART"`:

```text
usbcdata UUID=<uuid> /etc/cryptsetup-keys.d/usbcdata.key luks,nofail,headless=true,x-systemd.device-timeout=15s
```

En `/etc/fstab`, con el uid de `id -u svc_runner`:

```text
/dev/mapper/usbcdata /srv/obs btrfs subvol=@obs,noatime,compress=zstd:1,nofail,x-systemd.device-timeout=15s,x-systemd.before=user@<uid>.service 0 0
```

- `nofail` y la espera corta: sin el disco, la máquina arranca igual.
- `x-systemd.before=user@<uid>.service`: con `nofail`, el montaje no va antes de `local-fs.target`; así se monta antes de que arranquen los contenedores de `svc_runner` (R70).

Después, `sudo findmnt --verify`, `sudo mkdir -p /srv/obs`, `sudo systemctl daemon-reload`, `sudo systemctl start systemd-cryptsetup@usbcdata.service`, `sudo mount /srv/obs` y `sudo chown svc_runner:svc_runner /srv/obs && sudo chmod 0700 /srv/obs`. Por último, un reinicio de prueba (apartado 6.2).

### 6.2 Cómo se ve sano

En el servidor principal:

```bash
systemctl is-active systemd-cryptsetup@usbcdata.service
findmnt /srv/obs
lsblk --inverse --noheadings --output NAME,TYPE "$(findmnt --noheadings --nofsroot --output SOURCE --target /srv/obs)"
```

Tiene que salir `active`, `/srv/obs` sobre `/dev/mapper/usbcdata[/@obs]` y una capa `crypt`: es lo mismo que comprueba el `apply` del almacén. Si no, [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md), apartado 14.

### 6.3 Abrirlo en otra máquina

Con la clave de recuperación de KeePassXC. Mientras está fuera, el almacén está parado y las máquinas acumulan (sin tardar más de lo que aguanta su cola, [`OBSERVABILITY.md`](OBSERVABILITY.md), apartado 6).

```bash
# En el servidor principal: parar el almacén, desmontar y cerrar
svc systemctl --user stop prod-obs-metrics.service prod-obs-logs.service
sudo umount /srv/obs && sudo systemctl stop systemd-cryptsetup@usbcdata.service
# En la otra máquina, con el disco conectado: abrir en solo lectura con la clave de recuperación
sudo cryptsetup open --readonly /dev/disk/by-partlabel/usbcdata usbcdata
sudo mount -o ro,subvol=@obs /dev/mapper/usbcdata /mnt && sudo ls /mnt
sudo umount /mnt && sudo cryptsetup close usbcdata
# De vuelta en el servidor principal
sudo systemctl start systemd-cryptsetup@usbcdata.service && sudo mount /srv/obs
svc systemctl --user start prod-obs-metrics.service prod-obs-logs.service
```

Tiene que listar `logs` y `metrics`. Después, la comprobación del almacén del apartado 4.

### 6.4 Cambiar la llave de la máquina

Si el fichero ha podido salir de la máquina. Los datos no se tocan.

```bash
# Ver las ranuras: la 0 es el fichero, la 1 la de recuperación
sudo cryptsetup luksDump /dev/disk/by-partlabel/usbcdata | grep -E '^  [0-9]+: '
# Un fichero nuevo, añadirlo abriendo con el viejo, y borrar la ranura vieja
sudo sh -c 'umask 077 && head -c 4096 /dev/urandom > /etc/cryptsetup-keys.d/usbcdata.key.new'
sudo cryptsetup luksAddKey --key-file /etc/cryptsetup-keys.d/usbcdata.key /dev/disk/by-partlabel/usbcdata /etc/cryptsetup-keys.d/usbcdata.key.new
sudo cryptsetup luksKillSlot --key-file /etc/cryptsetup-keys.d/usbcdata.key.new /dev/disk/by-partlabel/usbcdata 0
sudo mv /etc/cryptsetup-keys.d/usbcdata.key.new /etc/cryptsetup-keys.d/usbcdata.key
```

Comprueba antes, con `luksDump`, que la ranura 0 es la del fichero viejo. Al terminar, la copia nueva en base64 a KeePassXC.
