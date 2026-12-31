# Compatibilidad con Podman 4.9

Copia de la sección 4.3 de [`SPEC.md`](SPEC.md), más lo comprobado en la práctica. Si este fichero y el SPEC discrepan, manda el SPEC.

## Reglas (SPEC 4.3)

- **Prohibido** usar funciones de Quadlet posteriores a 4.9. En concreto, `Notify=healthy` y los ficheros `.pod` llegaron con Podman 5.0. Cualquier clave se comprueba en la documentación de 4.9.
- **Dependencias entre servicios** (R74, [`START_MODE.md`](START_MODE.md), apartado 4):
  - **Su base está en Postgres** (Firefly): `Requires=` y `After=` más un `ExecStartPre` que espere, con tiempo máximo, a que esté sano. Fija `TimeoutStartSec` explícito. Probado en `lifecycle` con Firefly (fase 2): con Postgres en pausa, Firefly no arranca y se rinde a su `TimeoutStartSec`; con `Restart=on-failure`, arranca solo cuando Postgres vuelve a estar sano.
  - **Usa otro contenedor de la plataforma** (el Data Importer, Firefly; pgAdmin, Postgres): `Wants=` y `After=`.
  - **Una tarea:** `Wants=` y `After=` más la misma espera, para que un fallo se vea.
- **Red rootless:** en 4.9 la salida al exterior de las redes rootless usa slirp4netns. Podman 5.0 cambió a pasta y Podman 6 elimina slirp4netns. Por eso **ninguna plantilla lleva opciones de slirp4netns ni de pasta**: así el cambio de versión no toca el código.
- **Al actualizar el servidor principal a Podman 5 o superior:** se sustituye el patrón de espera por `Notify=healthy` en un único sitio de las plantillas.

## Cómo se comprueba una clave

1. Manual de referencia: [quadlet(5) de Podman 4.9 en Ubuntu 24.04](https://manpages.ubuntu.com/manpages/noble/man5/quadlet.5.html).
2. En la práctica: el workflow `lint` renderiza las plantillas y las pasa por el generador de Podman 4.9 de Ubuntu 24.04 (`podman 4.9.3+ds1-1ubuntu0.2`) en modo `--dryrun`. Una clave desconocida da `unsupported key` y el CI falla.

## Lo que el generador de 4.9 no detecta

Comprobado el 2 de noviembre de 2026 con Podman 4.9.3 de Ubuntu 24.04:

| Caso | Qué hace el generador 4.9 | Quién lo detecta |
| --- | --- | --- |
| `Notify=healthy` | Lo acepta sin error (código de salida 0), pero **no lo cumple**: genera `--sdnotify=conmon`, igual que sin `Notify`. systemd da el servicio por listo en cuanto arranca el contenedor, no cuando está sano (ver abajo) | `scripts/quadlet_policy.py` |
| Fichero `.pod` | Lo ignora en silencio. Solo falla la clave `Pod=` del `.container` | `scripts/quadlet_policy.py` |
| Imagen sin digest (`:latest`) | Solo da un aviso si el nombre no es completo; con nombre completo, nada | `scripts/quadlet_policy.py` |
| Opciones de slirp4netns o pasta | Las acepta: son válidas en 4.9 | `scripts/quadlet_policy.py` |
| Socket de Podman o Docker montado | Lo acepta | `scripts/quadlet_policy.py` |
| Directorio sin ficheros | Falla con `No files parsed` | `scripts/validate-quadlets.sh` lo trata como «nada que validar» |

Por eso el CI ejecuta dos comprobaciones: la política del repo y el generador. Cada caso tiene una plantilla de prueba en `tests/quadlet/fixtures/invalid/`, que el CI exige que se rechace por el motivo correcto.

### Por qué `Notify=healthy` es peligroso en 4.9

Salida real del generador 4.9.3 para cada valor:

| En la plantilla | Lo que genera | Cuándo da systemd el servicio por listo |
| --- | --- | --- |
| (sin `Notify`) | `Type=notify` y `--sdnotify=conmon` | Al arrancar el contenedor |
| `Notify=true` | `Type=notify` y `--sdnotify=container` | Cuando la aplicación lo avisa |
| `Notify=healthy` | `Type=notify` y `--sdnotify=conmon` | **Al arrancar el contenedor**, como si no estuviera |

En Podman 5 o superior, `Notify=healthy` hace esperar a que el healthcheck pase. En 4.9 se ignora sin avisar. Firefly arrancaría antes de que Postgres estuviera sano y nada lo indicaría. Por eso se prohíbe y se usa el patrón de espera de la sección 4.3 del SPEC.

## Claves comprobadas contra el generador 4.9

Aceptadas: `ContainerName`, `NetworkName`, `VolumeName`, `Label` (también en `.network` y `.volume`), `Environment`, `HealthRetries`, `HealthTimeout`, `ShmSize`, `NoNewPrivileges`, `DropCapability`, `AddCapability`, `ReadOnly`, `ReadOnlyTmpfs`, `Tmpfs`, `UserNS`, `Secret` (con `type=mount,target=…,mode=…`), `HealthCmd`, `HealthInterval`, `HealthStartPeriod`, `Sysctl`, `AutoUpdate`, `PodmanArgs`, `PublishPort`, `Network`, `Volume` y, en `.network`, `Subnet` y `Options=isolate=true`.

### Límites de recursos

Podman 4.9 sí limita memoria, CPU y procesos. Lo que falta en Quadlet 4.9 es la clave `Memory=`, no la función:

| Límite | En Quadlet 4.9 | Comprobado con el generador |
| --- | --- | --- |
| Memoria | `PodmanArgs=--memory=512m` | Sí |
| CPU | `PodmanArgs=--cpus=1.5` | Sí |
| Procesos | `PidsLimit=200` (clave propia) | Sí |
| `/dev/shm` | `ShmSize=64m` (clave propia) | Sí |
| `Memory=` | **No existe**: `unsupported key` | — |

Los límites se pasan como **parámetros por servicio** y se escriben en un único sitio de las plantillas, para cambiar en un solo punto a claves nativas si la versión de Podman del servidor principal llega a tenerlas (se comprobará en la documentación de esa versión). Diseño en la fase 1 (ver [`ROADMAP.md`](ROADMAP.md)).

`MemoryMax=` en `[Service]` (systemd) también funcionaría, pero limita el servicio entero (incluido `conmon`), no solo el contenedor. Se prefieren las opciones de Podman.

Aceptar una clave solo demuestra que el generador la entiende, no que el contenedor se comporte como se espera. Eso lo comprueba el workflow `lifecycle` (fase 1).

## Redes internas (fase 2, R45)

En la documentación de Quadlet de Podman 4.9.3 existen `NetworkName=`, `Internal=` (`--internal`), `Options=` (`--opt`) y `Label=` para los ficheros `.network`, y el generador de 4.9.3 los acepta. Probado a mano con Podman 4.9.3 (netavark y aardvark-dns 1.4) sin root, el 2026-11-06 y 07:

- **Podman no cambia una red que ya existe.** El servicio que genera Quadlet ejecuta `podman network create --ignore`: si la red existe, la deja como está aunque su fichero haya cambiado, sin avisar. Probado el 2026-11-16: una red creada sin `--internal` sigue sin serlo tras un segundo `create --ignore --internal`. Por eso `quadlet_deploy` la borra y la vuelve a crear cuando su fichero cambia (SPEC 4.2).
- **Salida limitada a unos destinos (R59): depende de netavark, no de Podman.** Probado el 2026-11-16:
  - **Hace falta netavark 1.7.0 o posterior**, que es donde aparecen `no_default_route` y las rutas estáticas (notas de versión de netavark). **Ubuntu 24.04 trae netavark 1.4.0**: Podman 4.9.3 acepta esas opciones y las guarda en la red, y netavark las ignora sin avisar. La red parece limitada y llega a todo. Lo demostró `lifecycle` con un contenedor real (`Firefly reached 172.17.0.1:18999, and only 10.1.0.57 is allowed`). Ubuntu 26.04 trae Podman 5.7.
  - Por eso `quadlet_deploy` avisa al planificar y al aplicar, y el playbook `check` lo cuenta como problema: `ESTA MÁQUINA NO LIMITA … SALE A TODO`. No se rechaza: lo decide el operador.
  - `Options=no_default_route=true` con `PodmanArgs=--route=<destino>,<puerta de enlace>` describe una red sin ruta por defecto y con solo esas rutas. Quadlet 4.9 no tiene clave propia para las rutas; `PodmanArgs=` las pasa.
  - La ruta necesita la puerta de enlace, así que estas redes llevan `Subnet=` y `Gateway=` fijos, calculados del nombre dentro de `10.90.0.0/16` (`roles/quadlet_deploy/templates/egress.network.j2`).
  - Podman rechaza una subred que ya use otra red, o que se solape (`subnet … is already used`): dos redes no pueden chocar en silencio.
  - Podman **acepta sin avisar** una puerta de enlace que no está en la subred de la red. Lo comprueba `scripts/quadlet_policy.py`.
  - `--route=<destino>,blackhole` no existe en 4.9.3 (`invalid route gateway`). Por eso «todo internet menos la red local» no se puede expresar.
  - Que el contenedor llega al destino permitido y no a otro lo prueba `lifecycle` (jobs `backup-copy` y `firefly`) con un contenedor real, **solo si el runner tiene netavark 1.7.0 o posterior**. Con el de hoy (Ubuntu 24.04) comprueba que se avisa. Con netavark nuevo no está probado todavía por el CI: la prueba es a mano ([`services/README.md`](services/README.md), apartado 4).
- **Sin `Subnet=`, Podman elige la subred** de su rango (`10.89.0.0/24`, `10.89.1.0/24`…), sin repetir una que ya use otra red.
- **Un contenedor en una red interna no tiene ruta de salida** (`Network is unreachable`), **pero en 4.9 sí resuelve nombres de internet:** el DNS de la red (aardvark-dns 1.4) reenvía al del host lo que no es un contenedor. Lo destapó `lifecycle` el 2026-11-07. La documentación actual de `podman network create` dice que en una red interna responde `NXDOMAIN`, pero eso es de versiones posteriores. Es un canal de fuga (los datos pueden ir dentro del nombre consultado), así que cada red lleva `DNS=127.0.0.1` (clave de Quadlet 4.9.3, «network-scoped DNS resolver»): las consultas externas van ahí, donde nadie responde, y los nombres de los contenedores se siguen resolviendo.
- **Con dos redes internas y aisladas**, un contenedor de una no resuelve ni alcanza a los de la otra, aunque haya un contenedor (Postgres) en las dos: dentro de él `ip_forward` es 0.
- **Un fichero de configuración se monta por su carpeta, no suelto.** Ansible (y `sed -i`) reescriben un fichero creando uno nuevo; un montaje del fichero suelto sigue enseñando al contenedor el antiguo, y una recarga no ve el cambio. Lo destapó `lifecycle` con `pg_hba.conf`: Postgres recargaba y seguía rechazando a los usuarios nuevos.
- **Publicar un puerto en `127.0.0.1` desde una red interna funciona sin root** y el contenedor sigue sin salida. Con root no: netavark no crea las reglas para una red interna (discusión de Podman [#21451](https://github.com/podman-container-tools/podman/discussions/21451)). Lo usará Firefly; se comprueba en su PR y, en el portátil, con Podman 5.

## Comprobado en el workflow `lifecycle`

El 2026-11-03, en `ubuntu-24.04` con Podman 4.9.3 sin root y systemd de usuario:

- `pgvector/pgvector:pg18` arranca con `Network=none`, pasa el healthcheck, no publica puertos y sobrevive a un reinicio del servicio. Tras destruirlo, el volumen sigue y un nuevo despliegue encuentra los mismos datos.
- PostgreSQL 18 guarda los datos en `/var/lib/postgresql/18/docker`: el volumen se monta en `/var/lib/postgresql`.
- **Endurecimiento de Postgres (fase 1d):** la imagen arranca y se inicializa con `ReadOnly=true`, `Tmpfs=` para `/var/run/postgresql` y `/tmp`, `DropCapability=all` más `CHOWN SETUID SETGID FOWNER DAC_OVERRIDE` y `NoNewPrivileges=true`. Dentro del contenedor, el conjunto de capacidades es exactamente esas cinco y no se puede escribir fuera del volumen.
- **`Exec=`** sustituye el comando de la imagen y mantiene su punto de entrada: `Exec=postgres -c …` añade opciones al arranque.
- **`HealthCmd=`** con comillas y una tubería: Quadlet 4.9 lo pasa entero a `--health-cmd` y Podman lo ejecuta con `sh -c`.
- **Contenedores de un solo uso (backup, fase 1e1):** `Type=oneshot` en `[Service]` funciona en 4.9. El generador no añade `--sdnotify`, conserva `ExecStartPre=` y `ExecStopPost=` propios y, sin `[Install]`, el servicio no arranca al encender. Lo arranca un `.timer` normal de systemd.
- **`Entrypoint=` no existe en Quadlet 4.9** (`unsupported key`). Se usa `PodmanArgs=--entrypoint=…`.
- **Validación de una unidad que usa otra de otro rol:** Podman 5 rechaza `Network=<x>.network` si no encuentra ese `.network` (`requested Quadlet unit … was not found`); 4.9 no lo comprueba. Por eso `quadlet_deploy` valida con `QUADLET_UNIT_DIRS=<temporal>:<carpeta instalada>`: las unidades nuevas primero y, detrás, las ya instaladas. Si un nombre está en las dos, gana la primera carpeta (`cmd/quadlet/main.go`, `loadUnitsFromDir`, igual en 4.9.3). Visto en la VM DEV al desplegar Firefly.
- **`StopSignal=` tampoco existe en Quadlet 4.9** (no está en `podman-systemd.unit.5.md` del tag `v4.9.3`). Firefly y su Data Importer usan `PodmanArgs=--stop-signal=SIGTERM`: con esa señal terminan con 0, y systemd no lo toma por un error (R74).
- **Firefly (fase 2), comprobado en `lifecycle` con 4.9.3:**
  - `Network=<x>.network` de un `.network` que instala otro rol (Postgres) funciona: el generador lee el `NetworkName=` porque los dos ficheros están en la misma carpeta (`addNetworks` en `quadlet.go`).
  - `Secret=…,type=mount,uid=33,gid=33,mode=0400` deja el fichero de `www-data` con permisos `0400`.
  - `PublishPort=127.0.0.1:<puerto>:8080` desde una red interna, sin root: responde en `127.0.0.1` y no en la IP del equipo.
  - Dos instancias en dos redes internas: subredes distintas, y ninguna llega a la otra.
- **La unidad generada conserva la sección original** como `[X-Container]`: cada valor aparece dos veces en `systemctl --user cat`.
- **SELinux y el volumen del backup (Fedora):** el contenedor de backup monta su repositorio con `:Z`, que lo marca como privado. Otro contenedor que lo monte sin más recibe `stat /repo/config: permission denied`. Para consultarlo a mano: `--security-opt label=disable`, que no cambia la marca (como el contenedor de Ansible, R16). En Ubuntu no pasa, por eso el CI no lo vio. Detectado por el operador en el portátil el 2026-11-04.
- **SELinux y los ficheros que Ansible escribe con el contenedor en marcha (Fedora):** `:Z` pone la etiqueta privada del contenedor solo al arrancarlo. Un fichero nuevo que Ansible crea después en esa carpeta recibe la etiqueta por defecto de su ruta (la de `~/.config`), y el contenedor no puede leerlo hasta que se reinicia. Pasó con los cuadros de mando de VictoriaMetrics (R65): la web enseñaba un error (`open /dashboards/<fichero>.json: permission denied` en el journal) y volvía a sus cuadros de serie. En Ubuntu no pasa, por eso el CI no lo vio; lo detectó el operador en DEV (Fedora) el 2026-11-30.
  - **Sustituir un fichero que ya existe no da problemas:** Ansible (`copy`, `template`) le pone la etiqueta del fichero que reemplaza. Solo fallan los **ficheros nuevos**.
  - **La regla:** si Ansible crea ficheros nuevos en una carpeta montada y el contenedor no se reinicia después, la carpeta se monta con `:z` (etiqueta compartida, `s0`) y Ansible pone a la carpeta y a cada fichero `setype: container_file_t` y `selevel: s0`. Cualquier contenedor puede leerlos: solo para lo que no es secreto, y con `# policy-exception: shared-label (R<número>)` en la unidad (lo exige el job `lint`). Si se puede, mejor reiniciar el contenedor al cambiar lo que lee, con un hash en su unidad, como `obs_agent`.
  - **Revisado el 2026-12-01:** el resto de montajes con `:Z` no tienen el problema. `obs_agent` y `backup_server` reinician el contenedor cuando cambia lo que Ansible escribe, `backup` arranca de cero en cada copia y `pg_hba.conf` de Postgres existe antes de arrancar y luego solo se sustituye.
- **restic y los atributos extendidos:** restic guarda los de cada carpeta (listas de permisos, etiquetas de SELinux en Fedora). Si el destino de una restauración no los admite, restaura los ficheros pero termina con error. Se restaura con `--exclude-xattr '*'` (restic 0.18 o posterior). Visto en el CI y [en Fedora](https://discussion.fedoraproject.org/t/selinux-errors-on-restic-restore-test/181360).
- **Copia al servidor principal (fase 1e2, R44), comprobado con el generador 4.9.3:**
  - `SecurityLabelDisable=true` existe y genera `--security-opt label:disable`.
  - `Network=container:<nombre>` pasa tal cual a `--network`: en DEV y en el CI, la copia comparte la red del servidor.
  - `SuccessExitStatus=` en `[Service]` se conserva: el código 75 (el servidor no responde) no es un fallo.
  - `Environment="OPTIONS=--a --b"`, con comillas, llega como un único valor.
  - `Volume=<nombre>.volume:` solo da el nombre de `VolumeName=` si el `.volume` está en la misma carpeta: si no, 4.9 inventa `systemd-<nombre>`. Por eso el contenedor de copia va en el mismo rol que el de backup y se valida con su `.volume`.
- **Un fichero montado en una ruta que no existe en la imagen** (`/etc/postgresql/pg_hba.conf`) funciona también con `ReadOnly=true`.
- **Salvedad del runner de GitHub, no de los servidores:** su `/etc/environment` fija `XDG_CONFIG_HOME` y otras `XDG_*` para su propio usuario, y PAM se las pasa al systemd de **cualquier** usuario. El generador de Quadlet de `svc_runner` buscaba entonces sus unidades en `/home/runner/.config`. El workflow borra esas líneas antes de crear el usuario. Si alguna vez un servidor tuviera lo mismo, el síntoma sería `Could not find the requested service` justo después de instalar una unidad.

## Podman 6 (Fedora 45)

El portátil y DEV pasaron a Fedora 45 el 2026-12-01 y 2026-12-02: **Podman 6.2.1, crun 1.31, netavark 2.1.0, Python 3.15**. El CI (`lint` y `lifecycle`) sigue en Ubuntu 24.04 con Podman 4.9, como el servidor principal: **lo que solo falla en Podman 6 no lo ve el CI**, se comprueba en DEV. Las plantillas no se ramifican por versión: cada cosa se escribe de forma que valga en 4.9, 5 y 6.

**Cambios incompatibles de las [notas de Podman 6.0.0](https://github.com/podman-container-tools/podman/releases/tag/v6.0.0), cruzados con el repo** (revisado el 2026-12-02; 6.1 y 6.2 no traen nada que afecte, según sus notas):

| Cambio en Podman 6 | ¿Afecta? | Qué se hace |
| --- | --- | --- |
| `podman ps --format` da `.Labels` como lista de `clave=valor`, no como mapa: `{{ index .Labels "x" }}` falla con `cannot index slice/array with type string`. `{{ .Label "x" }}` sí va en 5 y 6, pero no existe en 4.9 | **Sí**: la tarea «Read the … instances running on this machine» de `postgres.yml`, `firefly.yml`, `firefly_importer.yml` y `pgadmin.yml` | `--format json` y se leen las etiquetas en Ansible: en JSON, `Labels` es un mapa en 4.9 y en 6 (comprobado en las dos). **Regla: nunca `.Labels` en una plantilla Go; JSON o `podman inspect … .Config.Labels`** |
| Secretos montados con la raíz en solo lectura (crun 1.31) | **Sí** | `target=/etc/secrets/<nombre>` (R67, apartado siguiente) |
| Python 3.15 en la máquina (Fedora 45): ansible-core 2.21 no funciona | **Sí**, en DEV | ansible-core 2.22 en la imagen de Ansible (PR #86) |
| El aislamiento de redes (`isolate`) pasa a estar activado por defecto | No | Todas las redes del repo lo ponen explícito (`Options=isolate=true`) |
| `label!=` combina con AND; `podman volume ls` combina varios filtros con AND | No | No se usa `label!=`; `volume ls` se usa con un solo filtro |
| `podman volume prune` solo borra volúmenes anónimos | No | No se usa |
| `host.containers.internal` con `--net=host` pasa a `127.0.0.1` | No | No se usa |
| `MemorySwappiness` en `inspect` pasa a `nil` | No | No se lee |
| slirp4netns, CNI, iptables y BoltDB retirados | No | El repo ya no los usa (arriba, «Reglas»). La base de datos de `svc_runner` es SQLite (comprobado) |

**Plantillas de `--format` comprobadas en DEV con Podman 6.2.1** (2026-12-02), las mismas que en 4.9: `ps {{.Names}}`, `info {{.Host.NetworkBackendInfo.Version}}` y `{{.Host.Security.Rootless}}`, `network ls --format json` y `{{.Name}}`, `container inspect {{.State.Running}} {{.Image}}`, `image inspect {{.Id}}`, `secret ls {{.Name}}`, `secret inspect {{len .SecretData}}`, `inspect {{.HostConfig.NetworkMode}}`, y en JSON de `ps` (`Names` lista, `Ports` puede ser `null`) y de `volume ls` (`Labels` mapa). Todas dan lo mismo que en 4.9.

**Visto y pendiente:** `podman inspect` del contenedor de Postgres avisa `Could not find mount at destination "/var/run/postgresql"`: en la imagen `/var/run` es un enlace a `/run`. Es un aviso por la salida de errores y no cambia el resultado.

## Secretos montados con la raíz en solo lectura (Podman 6, crun 1.31, R67)

- **El fallo:** con `ReadOnly=true`, Podman monta su propia carpeta de secretos **en solo lectura** sobre `/run/secrets`. Desde crun 1.31 el runtime ya no crea puntos de montaje dentro de un montaje de solo lectura (runc ya se comportaba así), y un secreto con `target=/run/secrets/<x>` deja el contenedor sin arrancar:

  ```
  Error: crun: open `…/merged/run/secrets/<x>`: No such file or directory: OCI runtime attempted to invoke a command that was not found
  ```

  Código 127. No es que falte el secreto ni el programa: el contenedor no llega a arrancar. Un `target` relativo, o ninguno, acaba también en `/run/secrets` y falla igual.
- **Dónde pasó:** el portátil al pasar a Fedora 45 (Podman 6.2.1, crun 1.31), el 2026-12-01. Postgres, pgAdmin, el backup y la copia al servidor dejaron de arrancar; Firefly, con ellos.
- **Upstream:** [podman#30301](https://github.com/podman-container-tools/podman/issues/30301), [crun#2480](https://github.com/containers/crun/issues/2480). El arreglo de Podman ([podman#30265](https://github.com/podman-container-tools/podman/pull/30265), llevado a 6.2.1 y 5.8) no basta aquí: con Podman 6.2.1 un `target` absoluto bajo `/run/secrets` sigue fallando (prueba A de abajo).
- **La regla:** todo secreto montado como fichero va en **`target=/etc/secrets/<nombre>`**, nunca bajo `/run` ni `/var/run` (en muchas imágenes es un enlace a `/run`). `/etc/secrets` no tiene que existir en la imagen: el runtime crea la carpeta antes de poner la raíz en solo lectura. Lo exige `scripts/quadlet_policy.py`. Kubernetes y OpenShift usan `/etc/<nombre>` en sus ejemplos de secretos montados.
- **Pruebas del operador en el portátil** (2026-12-02, Fedora 45, Podman 6.2.1, crun 1.31, sin root, imagen de restic de `images.yml`; `0` = arranca y lee el secreto):

  | Prueba | Resultado |
  | --- | --- |
  | A. `--read-only` + `target=/run/secrets/x` | 127 |
  | B. Igual con `--read-only-tmpfs=false` | 127 |
  | C. `--read-only` + `target=/secrets/x` | 0 |
  | D. Sin `--read-only` + `target=/run/secrets/x` | 0 |
  | E. `--read-only` + `target=/etc/secrets/x` | 0 |
  | F. Igual con `--read-only-tmpfs=false` (no depende del tmpfs de `/run`) | 0 |
  | G. `--read-only` + `--tmpfs /run/secrets` + `target=/run/secrets/x` | 0 |
  | T1/T2. Postgres de `images.yml` con el endurecimiento de su plantilla: `/run/secrets` → 127; `/secrets` → arranca y acepta conexiones | |

  No se probó con runc (no está instalado en el portátil). G también funciona, pero se descartó: depende de cómo combine Podman su montaje de `/run/secrets` con un tmpfs propio, y deja una carpeta escribible junto a los secretos.

## Versiones más nuevas

Las plantillas se escriben para 4.9 y no se ramifican por versión. Está previsto, como mejora posterior a la fase 2, que Ansible lea la versión de Podman del servidor y use `Notify=healthy` en el único sitio del patrón de espera cuando sea 5 o superior. Ver [`ROADMAP.md`](ROADMAP.md).
