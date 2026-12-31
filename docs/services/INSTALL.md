# Instalar y quitar Postgres y una aplicación, paso a paso

La guía para montar desde cero una instancia de Postgres y una aplicación encima, y para quitarlas (apartados 10 y 11). El ejemplo completo es **Firefly III en el portátil, en producción**. Las reglas (por qué cada instancia es independiente y cómo se forman los nombres) están en [`README.md`](README.md); aquí solo el procedimiento.

**Para DEV** es igual, con tres cambios:
- `inventory/dev/` en vez de `inventory/prod/`;
- `infra-dev.kdbx` en vez de `infra-pro.kdbx`;
- `--env dev --limit <tu VM>` en las órdenes, y desde la rama del PR, no desde un tag.

Primero DEV, luego producción ([`WORKFLOW.md`](../WORKFLOW.md)).

## 1. Qué vas a tener al final

| Pieza | Nombre | Qué es |
| --- | --- | --- |
| Postgres | `prod-pg-laptop` | El servidor de bases de datos. Puede alojar las bases de muchas aplicaciones |
| Base de Firefly | `ff_laptop` (base, esquema y usuario) | Los datos de esta instancia de Firefly. Solo suya |
| Firefly | `prod-ff-laptop` | La aplicación. **`ff` es Firefly III** |
| Red | `prod-ff-laptop-pg-laptop-net` | El único camino de Firefly: a su Postgres, sin internet |
| Puerto | `127.0.0.1:18100` | Por donde entras tú con el navegador, solo desde el portátil |
| Justificantes | volumen `prod-ff-laptop-uploads` | Los ficheros que adjuntas en Firefly |
| Tareas diarias | `prod-ff-laptop-cron.timer`, a la hora de `tasks_schedule` | Movimientos recurrentes, presupuestos y avisos de Firefly |
| Lanzador | «Firefly III (laptop)» en el menú | Abre Firefly en tu navegador |

## 2. Los nombres que eliges tú

Solo eliges **dos nombres cortos**, en minúsculas y cifras, sin guiones. Todo lo demás lo pone el código:

| Qué eliges | Dónde se escribe | Ejemplo | De él sale |
| --- | --- | --- | --- |
| La instancia de Postgres | `name:` en `postgres_hosts.yml` | `laptop` | `prod-pg-laptop` y los secretos `pg-laptop-…` |
| La instancia de la aplicación | `name:` en `firefly_hosts.yml` | `laptop` | su identificador `ff-laptop`, y de él `prod-ff-laptop`, `ff-laptop-app-key`, `ff-laptop-db-password` y, dentro de Postgres, `ff_laptop` |

**Escribe solo el nombre corto.** Con `name: laptop` sale `prod-ff-laptop`. Si escribieras `name: prod-ff-laptop`, el despliegue se para: no admite guiones. Así no puede salir `prod-ff-prod-ff-laptop`.

**Cambiar un nombre después** no es renombrar: es crear algo nuevo, vacío. Elígelos bien antes del primer despliegue.

## 3. El superusuario y las contraseñas

**El superusuario** es el administrador de esa Postgres.
- **Su nombre** lo eliges tú (el tuyo, por ejemplo; nunca `postgres`) y se escribe en `superuser:` de `postgres_hosts.yml`. No es secreto.
- **Su contraseña** sí es secreta y va en KeePassXC.
- Lo usan Ansible, para crear bases y usuarios, y tú, para la consola. Ninguna aplicación entra con él.

**Las contraseñas** viven solo en KeePassXC. Están en `infra-pro.kdbx`, dentro del grupo con el nombre de tu instalación (`infra_site` de `group_vars/all.yml`), y en el inventario solo va su nombre. `./deploy.sh secrets` las copia a la máquina como secretos de Podman, con el entorno delante (`prod-…`), y de ahí las leen los servicios. **Nunca las escribes en ningún otro sitio.**

| Entrada en KeePassXC | Qué es | Quién la usa | ¿Tiene que coincidir con otra cosa? |
| --- | --- | --- | --- |
| `pg-laptop-superuser-password` | Contraseña del superusuario de `prod-pg-laptop` | Ansible y la consola | No |
| `ff-laptop-db-password` | Contraseña del usuario de Postgres `ff_laptop` | **Dos lados:** Postgres (Ansible se la pone al usuario) y Firefly (la lee para entrar en su base) | Sí, y por eso es **una sola entrada**: los dos leen el mismo secreto y siempre coinciden |
| `ff-laptop-app-key` | La clave interna de Firefly (`APP_KEY`): cifra sus sesiones y las claves de su API. No es un usuario | Solo Firefly | No. Exactamente **32 letras y números**, y no se cambia nunca con Firefly en uso |
| `backup-restic-password`, `backup-server-password` (ya las tienes) | Las de los backups ([`SECRETS_INVENTORY.md`](../SECRETS_INVENTORY.md)) | Los backups | Ya están puestas |

**Tu usuario de Firefly**, el que usas en la web, no es nada de esto. Lo creas tú en Firefly la primera vez (paso 8) y guardas su contraseña donde quieras, por ejemplo en KeePassXC. Ansible no lo conoce.

Para generar valores, usa el generador de KeePassXC, o en una terminal:
```bash
head /dev/urandom | LC_ALL=C tr -dc 'A-Za-z0-9' | head -c 32; echo     # 32 letras y números
```

## 4. Crear las entradas en KeePassXC

En `infra-pro.kdbx`, grupo `<instalación>`, crea:

1. `pg-laptop-superuser-password`;
2. `ff-laptop-db-password`;
3. `ff-laptop-app-key`, con exactamente 32 letras y números.

El nombre de cada entrada es el **título** y el valor va en el campo **contraseña**.

## 5. El repo de datos

En `~/infra-podman-data/inventory/prod/`. Son los ficheros enteros para un portátil `laptop` y un servidor principal `servidor`: son los alias de tu `~/.ssh/config`, así que si los tuyos son otros, usa los tuyos. Lo que va entre `<…>` es tuyo. Si ya tienes alguno de estos ficheros con más cosas, conserva lo tuyo y añade solo lo que falta.

### `hosts.yml`

```yaml
---
all:
  children:
    control:
      hosts:
        localhost:
          ansible_connection: local
          ansible_python_interpreter: "{{ ansible_playbook_python }}"
    servers:
      hosts:
        laptop: {}
        servidor: {}
    backup_clients:
      hosts:
        laptop: {}
    backup_servers:
      hosts:
        servidor: {}
    postgres_hosts:
      hosts:
        laptop: {}
    firefly_hosts:          # máquinas con Firefly
      hosts:
        laptop: {}
```

### `group_vars/all.yml`

```yaml
---
infra_env: prod
infra_site: <instalación>
service_user: svc_runner

# Solo NOMBRES de las entradas de KeePassXC (grupo <instalación>), nunca valores.
# readers: quién lee cada secreto; es el único sitio donde se escribe (SECRETS_INVENTORY.md).
infra_secrets:
  - name: pg-laptop-superuser-password
    group: postgres_hosts
    readers: [pg-laptop]
  - name: ff-laptop-db-password
    group: postgres_hosts
    readers: [pg-laptop, ff-laptop]   # Postgres le pone la contraseña al usuario y Firefly entra con ella
  - name: ff-laptop-app-key
    group: firefly_hosts
    readers: [ff-laptop]
  - name: backup-restic-password
    group: backup_clients
    readers: [backup]
  - name: backup-server-password
    group: [backup_clients, backup_servers]
    readers: [backup, backup-server]

backup_server_max_size_gb: <el tuyo>

ansible_ssh_common_args: "-o ForwardAgent=no"
```

### `group_vars/postgres_hosts.yml`

```yaml
---
postgres_instances:
  - name: laptop                    # → prod-pg-laptop
    superuser: <tu_admin>           # el nombre del administrador; su contraseña, pg-laptop-superuser-password
    databases:
      - name: ff_laptop             # la base de la instancia laptop de Firefly
        users:
          - name: ff_laptop         # el usuario con el que entra Firefly
            group: owner            # puede crear sus tablas (Firefly las crea al arrancar)
```

`ff_laptop` es el identificador de la instancia de Firefly, `ff-laptop`, con `_`, porque Postgres no admite `-` ([`NAMING.md`](../NAMING.md)). Aquí no se dice quién entra: lo dice Firefly en su instancia, con `connects_to` y `pg_hba` (abajo; [`NETWORK.md`](../NETWORK.md)). Otra aplicación sería otro bloque `- name:` dentro de `databases:`.

### `group_vars/firefly_hosts.yml`

```yaml
---
firefly_instances:
  - name: laptop                    # → prod-ff-laptop
    networking:
      inbound:
        publish: ["127.0.0.1:18100:8080"]   # dirección:puerto:puerto interno; bloque de Firefly: 18100 a 18109 (DEV: 17100…)
      connects_to: [pg-laptop]      # con quién habla en la máquina: su Postgres, prod-pg-laptop
    pg_hba:                         # en qué bases de ese Postgres entra: la suya
      - {instance: pg-laptop, database: ff_laptop}
    language: es_ES
    timezone: Europe/Madrid
    launcher_command: [flatpak, run, org.mozilla.firefox, --new-window]
```

`launcher_command` abre el lanzador con tu Firefox de Flatpak. Comprueba antes que se llama así: `flatpak list --app | grep -i firefox`, en la segunda columna. Sin esta línea, se abre tu navegador predeterminado.

Después, commit firmado:
```bash
cd ~/infra-podman-data
git diff
git add -A && git commit -m "prod: Postgres laptop and Firefly laptop"
git verify-commit HEAD
```

## 6. Todo lo que puedes ajustar

**Cada instancia de Firefly** (dentro de `firefly_instances`). Lo que no pongas toma el valor por defecto de `roles/firefly/defaults/main.yml`:

| Parámetro | Por defecto | Para qué |
| --- | --- | --- |
| `name` | obligatorio | La instancia, sin guiones |
| `networking.inbound.publish` | obligatorio | Lista de `<dirección>:<puerto>:<puerto interno>` ([`README.md`](README.md), apartado 4). Para Firefly, `127.0.0.1`, un puerto de su bloque (18100 a 18109 en prod, 17100 a 17109 en DEV; [`NAMING.md`](../NAMING.md), apartado 10) y `8080` |
| `networking.connects_to` | obligatorio | En qué Postgres está su base, como `[pg-<instancia>]`. Solo esa ([`README.md`](README.md), apartado 4) |
| `networking.egress` | ninguna | A dónde puede salir, si quieres que salga ([`README.md`](README.md), apartado 4) |
| `image` | `firefly_image` | Qué imagen de `images.yml` usa (por ejemplo, una canary) |
| `language` | `en_US` | Idioma de la pantalla de entrada y de los usuarios nuevos |
| `timezone` | `UTC` | Zona horaria |
| `log_level` | `notice` | Cuánto escribe en el log |
| `memory`, `cpus`, `pids_limit` | `512m`, `1`, `200` | Límites. Medido en DEV: unos 70 MB y 12 procesos |
| `start_timeout` | `300` | Segundos que espera a que Postgres esté sano al arrancar |
| `tasks_schedule` | ninguno: solo cuando tú las lances | Cuándo se hacen sus tareas, como `"*-*-* 05:30:00"` ([`START_MODE.md`](../START_MODE.md), apartado 5) |
| `start_mode` | `always` | `on_demand` si solo lo quieres cuando lo arranques tú, u otro que lo necesite ([`START_MODE.md`](../START_MODE.md)) |
| `launcher` | `true` | `false` para no poner lanzador |
| `launcher_name` | `Firefly III (<instancia>)` | Su nombre en el menú |
| `launcher_command` | `[xdg-open]` | El navegador, como lista de palabras y sin la dirección |

Pon estos ajustes **dentro de cada instancia**. No escribas variables sueltas como `firefly_memory`: mandarían sobre todas las instancias.

**Cada instancia de Postgres** (dentro de `postgres_instances`): `name`, `superuser` y `databases`. Las bases y los usuarios se explican en [`POSTGRES.md`](../POSTGRES.md), apartado 6.

**Comunes a todas las Postgres de la máquina**, como variables sueltas en `postgres_hosts.yml`:
- `postgres_memory` (`1g`);
- `postgres_cpus` (`2`);
- `postgres_pids_limit` (`500`);
- `postgres_shm_size` (`256m`);
- `postgres_timezone` (`UTC`).

## 7. Las órdenes, en orden

Desde tu copia del código, en el tag firmado ([`WORKFLOW.md`](../WORKFLOW.md), apartados 5 y 6). Cada `apply` pide escribir `prod` y la contraseña de sudo del portátil. Repite cada `apply` una segunda vez: tiene que dar `changed=0`.

```bash
./deploy.sh secrets --env prod --limit laptop          # 1. KeePassXC → secretos de Podman en el portátil
./deploy.sh plan  postgres --env prod --limit laptop   # 2. lee qué va a crear
./deploy.sh apply postgres --env prod --limit laptop   #    prod-pg-laptop, la base ff_laptop, su usuario y su red
./deploy.sh apply backup   --env prod --limit laptop   # 3. que la copia diaria vuelque también prod-pg-laptop
./deploy.sh plan  firefly  --env prod --limit laptop   # 4. lee qué va a crear
./deploy.sh apply firefly  --env prod --limit laptop   #    prod-ff-laptop; el primer arranque crea las tablas y tarda
```

**El orden importa:**
- **Primero los secretos.** Sin ellos, Postgres y Firefly se paran diciendo cuál falta.
- **Después Postgres.** Crea la base, el usuario y la red que Firefly necesita; si faltan, Firefly se para y dice qué declarar.
- **El backup**, cada vez que añades o quitas una instancia de Postgres.

**Si también vas a importar extractos**, el Data Importer es otra instancia, en `group_vars/firefly_importer_hosts.yml`, con este Firefly en su `connects_to` ([`firefly_importer.md`](firefly_importer.md), apartado 8). Hace falta un `apply firefly_importer` y un `apply firefly`, **uno de cada, en cualquier orden** ([`NETWORK.md`](../NETWORK.md), apartado 6). Cada rol escribe solo las unidades de su aplicación, así que cada lado tiene que unirse a la red de la pareja en su propio `apply`. Con un Firefly nuevo, si el importer ya está declarado antes del `apply firefly`, ese único `apply` lo crea ya con las dos redes. Con un Firefly que ya existe, su `apply` lo reinicia una vez.

## 8. Comprobar y entrar

En el portátil:

```bash
svc podman ps --filter label=infra.component=app       # prod-ff-laptop … (healthy)
svc podman healthcheck run prod-pg-laptop && echo sano  # Postgres sano
svc podman port prod-ff-laptop                          # 8080/tcp -> 127.0.0.1:18100
curl -s http://127.0.0.1:18100/health; echo             # OK
svc systemctl --user list-timers 'prod-ff-*'            # sus tareas: cuándo tocan, si tienen tasks_schedule
```

La función `svc` está en [`SETUP.md`](../SETUP.md), paso 12. Comprobación completa: [`OPERATIONS.md`](../OPERATIONS.md), apartado 4.

Abre «Firefly III (laptop)» desde el menú y, **la primera vez**:

1. **Crea tu usuario.** El primero que se registra es el administrador.
2. **Activa el doble factor** (TOTP), con KeePassXC como autenticador.
3. En *Administration → Configuration*, deja **apagados** el registro de usuarios nuevos, los tipos de cambio externos, el mapa y los webhooks.
4. Cuando pregunte si buscar actualizaciones, di **No**: de las versiones nuevas ya avisa `image-updates`.

**Para mirar los datos de su base**, en modo solo lectura:

```bash
svc podman exec -it prod-pg-laptop psql -U <tu_admin> -d ff_laptop
```

Dentro, primero `SET default_transaction_read_only = on;` y `SET search_path = ff_laptop;`. Luego `\dt` para ver las tablas y `\q` para salir.

## 9. Si algo falla

Cada mensaje dice qué falta y qué hacer. Si no basta, búscalo en [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md): el apartado 5 es Postgres y el 11 es Firefly.

## 10. Quitar una instancia de Firefly y borrar su base

En este orden: primero la aplicación, luego su base. Mientras Firefly esté conectado, Postgres no deja borrarla.

Se usan estos nombres; cámbialos por los tuyos:
- `<entorno>`: `dev` o `prod`;
- `<máquina>`: el alias de la máquina en `hosts.yml` (tu VM, `laptop`…);
- `<instancia>`: la de Firefly: su `name:` en `firefly_instances`, por ejemplo `laptop` ([`NAMING.md`](../NAMING.md), «De dónde sale `<instancia>`»);
- `<postgres>`: la instancia de Postgres donde está su base: su `name:` en `postgres_instances`, por ejemplo `main`.

En DEV, `--env dev` y `infra-dev.kdbx`; en producción, desde un tag ([`WORKFLOW.md`](../WORKFLOW.md)).

**Antes de nada, si los datos importan:** la copia diaria ya tiene su base. Si quieres una copia de este momento, lanza `svc systemctl --user start <entorno>-backup.service` ([`OPERATIONS.md`](../OPERATIONS.md), apartado 3).

**1. Purgar la instancia**, mientras **sigue** en `firefly_instances`:
```bash
./deploy.sh apply firefly --env <entorno> --limit <máquina> --purge <instancia>
```
Hace esto, en orden:
1. para Firefly y quita su contenedor, sus tareas diarias y su lanzador;
2. copia sus justificantes en el backup de la máquina (`reason=pre-purge`). Si la máquina no tiene backup o la copia falla, **se para aquí sin borrar nada**: la instancia queda retirada, con sus datos;
3. borra el volumen de justificantes y su clave de aplicación;
4. te dice lo que queda por hacer.

Las demás instancias siguen igual, y su base todavía no se toca.

**Si solo quieres pararla y conservar sus datos**, usa `--retire <instancia>` en lugar de `--purge`: hace solo el punto 1. **Antes de volver a ponerla**, lanza una copia (`svc systemctl --user start <entorno>-backup.service`): si entretanto la imagen es más nueva, cambia la base al arrancar, y el `apply` no hace la copia previa de algo que no está instalado.

**No ejecutes otro `apply firefly` hasta el paso 2.** Mientras siga declarada en el fichero, un `apply` sin `--retire` ni `--purge` la vuelve a crear.

**2. Quitarla del repo de datos** y hacer un commit firmado:
- en `group_vars/firefly_hosts.yml`, su bloque `- name: <instancia>` de `firefly_instances`. Si era la única instancia, deja `firefly_instances: []`;
- en `group_vars/postgres_hosts.yml`, su base `- name: ff_<instancia>`, con su usuario, dentro de `databases:`;
- en `group_vars/all.yml`, sus dos líneas de `infra_secrets`: `ff-<instancia>-db-password` y `ff-<instancia>-app-key`.

**3. Borrar su base:**
```bash
./deploy.sh plan  postgres --env <entorno> --limit <máquina>   # lee qué va a borrar
./deploy.sh apply postgres --env <entorno> --limit <máquina>
```
El `apply` hace esto, en orden ([`POSTGRES.md`](../POSTGRES.md), apartado 7):
1. comprueba que nadie está conectado a la base;
2. hace una copia completa antes de borrar (`reason=pre-drop`), que llega también al servidor principal;
3. borra la base `ff_<instancia>` y sus tres grupos;
4. borra el usuario `ff_<instancia>` y su secreto de Podman, y quita su red. Para eso Postgres se reinicia una vez, y las otras aplicaciones de esa Postgres pierden la conexión unos segundos;
5. al final, te recuerda borrar su entrada de KeePassXC.

Si era la **última** base de esa Postgres, se para y te pide confirmarlo. Repite el `apply` con `--confirm-drop <postgres>`.

**4. En KeePassXC:** borra las entradas `ff-<instancia>-app-key` y `ff-<instancia>-db-password`.

**5. Sus copias, si también las quieres borrar** (opcional). La de su base es la ruta `/backup/pg-<postgres>/pgdump/ff_<instancia>`, y la de sus justificantes, `/backup/ff-<instancia>/volume/uploads`. Se borran como las de una instancia de Postgres ([`POSTGRES.md`](../POSTGRES.md), apartado 7, «Borrar del todo una instancia retirada», paso 4), cambiando el filtro `--tag app=pg-<postgres>` por:
```
--path /backup/pg-<postgres>/pgdump/ff_<instancia>
```
Así solo se borran las copias de esa base, no las de otras bases de la misma Postgres.

**Comprobar que no queda nada:** `./deploy.sh plan check --env <entorno> --limit <máquina>`. Solo lee, y al final lista lo que hay en la máquina y el inventario ya no declara: contenedores, volúmenes, redes, secretos y ficheros de copia. Después de una baja completa no debe listar nada de esa instancia.

**Comprobar:**
- `svc podman ps -a --filter name=<entorno>-ff-<instancia>` no saca ninguna línea, y `svc podman volume ls` ya no lista `<entorno>-ff-<instancia>-uploads`;
- `svc podman exec <entorno>-pg-<postgres> psql -U <tu_admin> -d postgres -c '\l'` ya no lista `ff_<instancia>`.

## 11. Quitar una instancia de Postgres (y crear otra con otro nombre)

**Primero quita todas sus aplicaciones** (apartado 10). Lo que quede en ella se pierde cuando borres sus datos. Para ver qué bases tiene:
```bash
svc podman exec <entorno>-pg-<postgres> psql -U <tu_admin> -d postgres -c '\l'
```
Si solo salen `postgres`, `template0` y `template1`, está vacía.

**1. Si vas a crear otra, créala primero**, con los pasos 4 a 7: sus entradas en KeePassXC, su bloque en `postgres_instances`, `secrets` y `apply postgres`. Las dos pueden convivir. Así, si algo falla, la vieja sigue ahí.

**2. Retirar la vieja**, mientras **sigue** en `postgres_instances`:
```bash
./deploy.sh apply postgres --env <entorno> --limit <máquina> --retire <postgres>
```
Para su contenedor y quita su servicio, y conserva su volumen.

**No ejecutes otro `apply postgres` hasta el paso 3.** Mientras siga declarada en el fichero, un `apply` sin `--retire` la vuelve a crear con sus mismos datos.

**3. Quitarla del repo de datos y aplicar el backup.** Haz estos cambios y un commit firmado:
- borra su bloque de `postgres_instances`;
- borra su línea `pg-<postgres>-superuser-password` de `infra_secrets`.

Y **en seguida**:
```bash
./deploy.sh apply backup --env <entorno> --limit <máquina>
```
La copia diaria vuelca todas las instancias declaradas. Hasta este `apply` sigue intentando volcar la retirada, y falla con `<entorno>-pg-<postgres> no está instalado…`.

**4. Borrar sus datos, su configuración y su secreto en la máquina, y su entrada de KeePassXC.** Son las órdenes de [`POSTGRES.md`](../POSTGRES.md), apartado 7, «Borrar del todo una instancia retirada», pasos 2 y 3. **Sin vuelta atrás.**

**5. Sus copias, si las quieres borrar** (opcional): el paso 4 de esa misma sección, en el portátil y en el servidor principal. Primero con `--dry-run`.

**Comprobar:**
- `svc podman ps -a --filter name=<entorno>-pg-<postgres>` y `svc podman volume ls --filter name=<entorno>-pg-<postgres>` no sacan nada;
- `./deploy.sh apply postgres …` ya no avisa de ninguna instancia sin declarar.
