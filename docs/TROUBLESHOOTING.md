# Guía de problemas

Qué hacer cuando algo falla, ordenado por pieza. Busca el mensaje que ves (Ctrl+F con un trozo): aquí está tal como lo escribe el código, con `…` en lo que cambia en cada caso.

- Las órdenes funcionan desde cualquier carpeta, salvo `./deploy.sh`, que va en tu copia del código. Usan la función `svc` de [`SETUP.md`](SETUP.md), paso 12.
- En DEV, cambia `prod` por `dev` y `laptop`/`servidor` por `vm`.
- Lo que depende de SELinux está marcado **«por comprobar en el portátil»**: el CI no tiene SELinux.
- Cómo está montada cada pieza: [`ARCHITECTURE.md`](ARCHITECTURE.md). El día a día y cómo restaurar: [`OPERATIONS.md`](OPERATIONS.md).

## 0. Dónde mirar primero

| Qué | Orden |
| --- | --- |
| Los últimos despliegues, también los rechazados | `tail -5 ~/.local/state/infra-podman/deploy.log` |
| El estado de las copias | `cat /var/lib/infra-podman/backup-status/*.status` |
| Los logs de un servicio | `sudo journalctl _SYSTEMD_USER_UNIT=prod-<servicio>.service -n 50` |
| Qué corre y qué espera a su temporizador | `svc podman ps` y `svc systemctl --user list-timers` |
| Si todo está sano | [`OPERATIONS.md`](OPERATIONS.md), apartado 4 |

## 1. `deploy.sh`, KeePassXC y la conexión

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `ModuleNotFoundError: No module named 'ansible_navigator'` | Has actualizado Fedora y trae otro Python: el entorno de `ansible-navigator` se hizo con el anterior. `ls ~/.local/share/ansible-navigator/lib/` enseña la versión vieja | Rehaz el entorno: [`SETUP.md`](SETUP.md), paso 1 |
| `module 'dataclasses' has no attribute '_is_type'` y `Module result deserialization failed` en la primera tarea de una máquina | Esa máquina tiene Python 3.15 (Fedora 45) y la imagen de Ansible lleva un ansible-core anterior a 2.22, que no funciona con él | Actualiza el repo: la imagen de `ansible-navigator.yml` tiene que llevar ansible-core 2.22 o posterior (`execution-environment.yml`) |
| `deploy.sh: no existe el repo de datos …. ¿Está montado el volumen cifrado?` | El volumen cifrado donde vive el repo de datos no está montado | Móntalo y repite |
| `deploy.sh: --confirm-drop solo vale con apply postgres` | La usaste con `plan` o con otro playbook | Solo `./deploy.sh apply postgres … --confirm-drop <instancia>` |
| `deploy.sh: --retire solo vale con apply` o `--retire no vale con '<playbook>': su playbook no despliega por instancias` | La usaste con `plan`, o con un playbook que no tiene instancias que retirar | `./deploy.sh apply postgres … --retire <instancia>` o `./deploy.sh apply firefly … --retire <instancia>` |
| `deploy.sh: nombre de instancia no válido: …` | El nombre no es solo letras minúsculas y números | El de `name:` en `postgres_instances` |
| `deploy.sh: define data_repo = <ruta del repo de datos> en …` | Falta la línea `data_repo` en `~/.config/infra-podman/deploy.conf` | Añádela ([`SETUP.md`](SETUP.md), paso 7) |
| `deploy.sh: falta inventory/prod/hosts.yml en el repo de datos …` | El repo de datos no tiene el inventario de ese entorno | Revisa su estructura con [`inventory.example/`](../inventory.example/README.md) |
| `deploy.sh: define kdbx_prod=<ruta al .kdbx> en …` | Falta la ruta del `.kdbx` en `deploy.conf`, o el fichero no está ahí | Corrige la línea `kdbx_prod` (o `kdbx_dev`): [`SETUP.md`](SETUP.md), paso 7 |
| `deploy.sh: no hay agente SSH (SSH_AUTH_SOCK); desbloquea KeePassXC` | En esa terminal no hay agente SSH: `SSH_AUTH_SOCK` está vacía o no apunta a un agente | Ábrela desde tu sesión de escritorio, con KeePassXC desbloqueado. Comprueba: `ssh-add -l` lista tus claves |
| `deploy.sh: contraseña vacía` | Has pulsado Intro sin escribir la contraseña maestra | Repite y escríbela |
| `deploy.sh: apply --env prod necesita un terminal interactivo` | Lo has lanzado sin terminal (desde un script, por ejemplo) | Lánzalo tú desde una terminal |
| `deploy.sh: cancelado por el operador` | No has escrito exactamente `prod` en la confirmación | Repite y escribe `prod` |
| `deploy.sh: playbook desconocido '…'` | El nombre no corresponde a ningún `playbooks/<nombre>.yml` | Mira la lista: [`WORKFLOW.md`](WORKFLOW.md), «Los playbooks» |
| `kdbx: cannot list the group '…'` | La contraseña maestra es otra, o el grupo de KeePassXC no se llama como tu instalación (`infra_site`) | Repite con la contraseña buena. Si sigue, renombra el grupo ([`SETUP.md`](SETUP.md), paso 16) |
| `kdbx: there is no entry '…' in the group '…'` | Falta esa entrada en el `.kdbx`, o su título es distinto | Créala en KeePassXC, en el grupo de tu instalación, con ese título exacto. El PR que la pide lo dice en «Cómo desplegarlo» |
| `kdbx: the group '…' of … has 2 entries titled '…'` | Dos entradas con el mismo título en el grupo | Deja solo una |
| `infra_site is missing or not valid in group_vars/all.yml of the data repository` | Falta el nombre de la instalación en el repo de datos | `infra_site: laperl` en los dos `group_vars/all.yml` ([`SETUP.md`](SETUP.md), paso 16) |
| `'…' is not in infra_secrets for prod` | El nombre de `--rotate` no está en la lista de secretos | Copia el nombre exacto de `infra_secrets` (repo de datos, `group_vars/all.yml`) |
| `Incorrect sudo password` o `Missing sudo password` | Has escrito la contraseña de sudo de otra máquina, o falta `--limit` | Repite con `--limit` y la contraseña de esa máquina (R24) |
| `UNREACHABLE` en `laptop` | sshd está parado, o el alias `laptop` de `~/.ssh/config` no está bien | `ssh laptop true`; [`SETUP.md`](SETUP.md), paso 9 |
| `UNREACHABLE` en `servidor` | El servidor principal está apagado o fuera de Tailscale | `ssh servidor true` y `tailscale status` |
| `UNREACHABLE` en `vm` | La VM está apagada | Arráncala; `ssh vm true` |
| `Permission denied (publickey)` | Tu clave de acceso no está en el agente (KeePassXC bloqueado) o no está en el `authorized_keys` de esa máquina | Desbloquea KeePassXC; `ssh-add -l`. Si la clave está y sigue, [`SETUP.md`](SETUP.md), pasos 6 y 9.1 |
| `ansible-navigator` no puede descargar la imagen de Ansible | `podman login ghcr.io` se borra al reiniciar el portátil | `podman login ghcr.io --username laperl` con el token de KeePassXC ([`SETUP.md`](SETUP.md), paso 2) |

## 2. Firmas

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `deploy.sh: HEAD (…) no tiene ningún tag firmado por una clave de confianza.` | El tag está en otro commit (lo creaste antes del `git pull`) o no está firmado. El mensaje dice dónde está el último tag | Si no lo has subido: `git tag -d <tag>` y repite [`WORKFLOW.md`](WORKFLOW.md), paso 5. Comprueba con `git tag --points-at HEAD` y `git verify-tag <tag>`. Si ya lo subiste, crea el siguiente número |
| `deploy.sh: hay cambios sin commit o ficheros sin seguimiento; en prod solo se despliega un tag firmado y limpio` | Hay algo modificado en tu copia del código | `git status`. Guarda tus cambios en otra rama o descártalos |
| `deploy.sh: el repo de datos tiene cambios sin commit o ficheros sin seguimiento (…)` | Has editado datos y no has hecho el commit | `git -C ~/infra-podman-data status`. Commit firmado o `git restore` ([`WORKFLOW.md`](WORKFLOW.md), «Cambiar datos») |
| `deploy.sh: el último commit del repo de datos (…) no está firmado por una clave de confianza.` | Commit hecho sin firma o con otra clave | `git -C ~/infra-podman-data verify-commit HEAD`. Revisa la firma de ese repo ([`SETUP.md`](SETUP.md), paso 14) y rehaz el commit: `git -C ~/infra-podman-data commit --amend --no-edit -S` |
| `deploy.sh: falta …/allowed_signers (ver docs/SIGNING.md)` | Falta tu lista de claves de confianza | [`SIGNING.md`](SIGNING.md), paso 2 |
| `deploy.sh: … no puede apuntar a un fichero del repo` (o `del repo de datos`) | `allowed_signers` es un enlace a un fichero de uno de los repos. Así cualquiera con acceso al repo podría añadir su clave (R4) | Que sea un fichero propio en `~/.config/infra-podman/` |
| `gpg.ssh.allowedSignersFile needs to be configured and exist` | Al comprobar un tag a mano, git no sabe qué claves son de confianza | Configúralo en ese repo ([`SIGNING.md`](SIGNING.md)). A `deploy.sh` no le afecta |
| El PR no deja mergear: «Commits must have verified signatures» | Hay un commit sin firmar en la rama del PR (por ejemplo, un `git merge main` local). Bloquea el *Squash and merge* aunque el commit final lo firme GitHub (R68) | Firma de nuevo los commits del PR: `git rebase --exec 'git commit --amend --no-edit -S' origin/main` y `git push --force-with-lease`. Para poner al día una rama, `git rebase`, nunca `git merge` |
| GitHub muestra el tag como «no verificado» | La clave no está dada de alta en GitHub como **Signing Key**, o el correo no está verificado. `deploy.sh` sí lo verifica, y es quien decide | [`SIGNING.md`](SIGNING.md), paso 3 (ROADMAP) |

## 3. Usuario de servicio

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `svc_runner does not exist on …. Apply the base playbook first` | Falta el usuario de servicio en esa máquina | `./deploy.sh apply base --limit <máquina>` |
| `Podman 4.9 or newer is required. Found: …` | Podman no está instalado o es antiguo | En Ubuntu: `sudo apt install podman` |
| `… is missing on …` (por ejemplo `/usr/bin/newuidmap`) | Falta una orden que Podman sin root necesita | En Ubuntu lo instala `apply base`. En el portátil viene con Fedora: avísame |
| `/etc/subuid has no range for svc_runner` (o `/etc/subgid`) | El usuario no tiene rangos de identificadores para sus contenedores | El mensaje da la orden `sudo usermod --add-subuids … --add-subgids … svc_runner`: avísame antes, para elegir un rango que no pise otro |
| `podman info as svc_runner does not report rootless mode` | Podman no funciona sin root para ese usuario | `svc podman info` y mándame la salida |
| Los contenedores no arrancan tras reiniciar | Falta el linger del usuario | `loginctl show-user svc_runner -p Linger` tiene que decir `Linger=yes`. Si no, `./deploy.sh apply base --limit <máquina>` |

## 4. Quadlet y systemd

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `… did not pass its healthcheck in … s and has been STOPPED, without rolling back the image (D11).` | El contenedor arrancó pero no está sano. Ansible lo ha parado y no vuelve atrás solo | Mira por qué: `sudo journalctl _SYSTEMD_USER_UNIT=prod-<servicio>.service -n 50`. Mientras lo miras, para también lo que lo usa (con Firefly, su importador): podría volver a encenderlo (R74). Si fue un cambio de imagen, vuelve al tag anterior ([`WORKFLOW.md`](WORKFLOW.md)) o mándame los logs |
| Un `apply` que rehacía una red ha fallado, y otro servicio se ha quedado parado | Para rehacerla se paran también los que no pueden funcionar sin lo que está en ella, y se arrancan al final: si falla antes, no llega a hacerlo. Repetir el `apply` no lo arranca, porque la red ya está cambiada (R74) | `./deploy.sh plan check` y arranca a mano lo que siga parado: `svc systemctl --user start prod-<corto>-<instancia>.service`. Mira también los de `on_demand`: `check` los enseña parados, pero no los cuenta como problema |
| Falla la tarea `Run the generator in dry-run mode` con `unsupported key` | Una plantilla usa una clave que el Podman de esa máquina no entiende. No se ha instalado nada | Mándame la salida: es un fallo del código, el CI debió verlo |
| `Changed …. If the object already exists, Podman keeps it as it is` | Ha cambiado un fichero de volumen o de red. Podman no cambia uno que ya existe | Es un aviso. Recrearlo borra datos: pídemelo antes |
| `Could not find the requested service` justo después de instalar una unidad | El systemd de `svc_runner` busca sus unidades en otra carpeta: alguna variable `XDG_*` global apunta a otro usuario | `grep XDG_ /etc/environment` tiene que salir vacío ([`COMPATIBILITY.md`](COMPATIBILITY.md)) |
| `template: ps:… error calling index: cannot index slice/array with type string` | Una plantilla Go lee `.Labels` de `podman ps`: en Podman 6 ya no es un mapa | Es un fallo del código: usa `--format json` ([`COMPATIBILITY.md`](COMPATIBILITY.md), «Podman 6») y avísame |
| `crun: open …/merged/run/secrets/<x>: No such file or directory` y código 127 (en la copia: «restic ha terminado con error (exit-code, 127)») | Un secreto montado en `/run/secrets` con la raíz en solo lectura: con crun 1.31 o posterior el contenedor no arranca. La aplicación no ha llegado a ejecutarse | La unidad viene de antes de R67: actualiza el repo y haz `apply` del rol. Si es una unidad nueva, su `Secret=` debe ir a `/etc/secrets/<x>` ([`COMPATIBILITY.md`](COMPATIBILITY.md)) |
| Un temporizador no se ha disparado | El temporizador está parado, o la máquina estaba apagada (se recupera al encender) | `svc systemctl --user list-timers` tiene que listarlo con su próxima hora. Si no, `./deploy.sh apply backup --limit laptop` |

## 5. Postgres

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `<lector> is not a reader of: <secretos>` (cualquier playbook) | A ese secreto le falta ese lector en `readers:`, o no está en `infra_secrets` | En `inventory/<entorno>/group_vars/all.yml` del repo de datos, añade el lector a `readers:` de su línea ([`SECRETS_INVENTORY.md`](SECRETS_INVENTORY.md)) |
| `Missing Podman secrets on …: prod-pg-main-superuser-password` | Falta el secreto en esa máquina | `./deploy.sh secrets --limit laptop` (entrada `pg-main-superuser-password` en KeePassXC) |
| `Each instance needs its superuser in the data repository` | Falta `superuser:` en la instancia, o su nombre no es válido | En el repo de datos, `superuser:` en `postgres_instances` ([`SETUP.md`](SETUP.md), paso 15.1) |
| `prod-pg-main was not created with the platform's parameters` | La instancia se creó antes del estándar o con otros parámetros. Ansible no toca nada (D11) | [`SETUP.md`](SETUP.md), paso 15. Borra datos: solo si está vacía |
| `prod-pg-main would restart on a new image, and there is no backup service on …` | Cambia la imagen de Postgres y no hay backup con el que hacer antes una copia | `./deploy.sh apply backup --limit laptop` y repite |
| `The backup before changing the image of prod-pg-main failed, so the image has NOT been changed (D11).` | La copia previa al cambio de imagen falló. Postgres sigue igual | Arregla el backup (apartado 6) y repite. Si Postgres no arranca por una imagen nueva, vuelve primero a la anterior ([`IMAGE_UPDATES.md`](IMAGE_UPDATES.md), apartado 6) |
| El `apply postgres` falla en `Read the databases and roles of the instance`, con Postgres en marcha pero sin contestar o reiniciándose sin parar | Lee sus bases antes de llegar a la copia, y no puede | `svc systemctl --user stop prod-pg-main.service` y repite el `apply`: parado, sigue adelante |
| `Rotating pg-… only changes the Podman secret. PostgreSQL keeps the old password until you run ALTER ROLE first` | Es un aviso: cambiar el secreto no cambia la contraseña en la base | Primero `ALTER ROLE`, después `--rotate` ([`SECRETS_INVENTORY.md`](SECRETS_INVENTORY.md)) |
| `Rotating pg-… changes the Podman secret. PostgreSQL takes it on the next apply of postgres` | Es un aviso, para un usuario de aplicación | `./deploy.sh apply postgres --limit laptop` y reinicia la aplicación ([`POSTGRES.md`](POSTGRES.md), apartado 4) |
| `--retire …: there is no instance … in the inventory of …` | La instancia que quieres retirar ya no está en el fichero | Vuelve a declararla, retírala y quítala después ([`POSTGRES.md`](POSTGRES.md), apartado 7) |
| `Missing Podman secrets on …: prod-<usuario>-db-password` (con `-` en lugar de `_`) | Un usuario de `databases:` no tiene su secreto en esa máquina | Su entrada en KeePassXC y en `infra_secrets`, y `./deploy.sh secrets --limit laptop` ([`POSTGRES.md`](POSTGRES.md), apartado 6) |
| `databases: of pg-main in the data repository …` | Un nombre o un grupo de `databases:` no es válido, o un usuario está repetido | Corrige el repo de datos según el mensaje ([`POSTGRES.md`](POSTGRES.md), apartado 6) |
| `A user name is in more than one PostgreSQL instance of …` | El mismo usuario está en dos instancias de Postgres de esa máquina, y su contraseña (`<usuario>-db-password`) sería la misma | Dale otro nombre en una de ellas ([`NAMING.md`](NAMING.md), apartado 5) |
| `The network prod-<aplicación>-pg-main-net exists but is not internal with isolate and DNS 127.0.0.1` | Esa red no la creó Ansible y podría tener salida | Lo que dice el mensaje: parar Postgres, borrar la red y repetir el `apply` |
| `the password of … has characters other than printable ASCII` | La contraseña del secreto tiene letras con tilde, eñes u otros caracteres | Genera otra en KeePassXC con letras, números y símbolos, y `--rotate` |
| `Still connected to what would be dropped from prod-pg-main (user\|database): …` | Quitaste del inventario un usuario o una base que una aplicación sigue usando. También pasa justo después de pararla si tenía una consulta larga en marcha: PostgreSQL no se entera hasta que la consulta termina. No se ha cambiado nada | Para esa aplicación y repite el `apply`. Si sigue saliendo, espera a que termine esa consulta ([`POSTGRES.md`](POSTGRES.md), apartado 7) |
| `prod-pg-main has no databases: in the inventory, so these databases would be dropped: …` | Falta `databases:` o está vacío, y hay bases creadas por Ansible. No se ha cambiado nada | Si es un error, vuelve a poner las bases. Si quieres borrarlas todas, repite con `--confirm-drop main` |
| `prod-pg-main would drop the databases …, and there is no backup service on …` | Esa máquina no tiene copias, y sin copia no se borra una base | `./deploy.sh apply backup --limit <máquina>` antes, o vuelve a poner la base en el inventario |
| `The backup before dropping … from prod-pg-main failed, so nothing has been dropped.` | Falló la copia previa al borrado | Mira el log que da el mensaje y repite cuando la copia funcione (OPERATIONS, apartado 2) |
| `not in the inventory and not created by Ansible, left as it is: …` | Es un aviso: hay una base o un rol hecho a mano, o de antes de la fase 2 | Nada, si es tuyo. Ansible nunca lo toca |
| `Not in the inventory of …, left running as they are: pg-…` | Es un aviso: en esa máquina hay una instancia que ya no está en el inventario | Para retirarla conservando sus datos, vuelve a declararla y `./deploy.sh apply postgres --limit laptop --retire <instancia>` ([`POSTGRES.md`](POSTGRES.md), apartado 7) |
| `svc podman healthcheck run prod-pg-main && echo sano` no dice `sano` | Postgres no está sano | `sudo journalctl _SYSTEMD_USER_UNIT=prod-pg-main.service -n 50` y `svc systemctl --user restart prod-pg-main.service` |

## 6. Backup local

Los mensajes que empiezan por «La copia de … ha fallado» salen en el aviso de escritorio y en `cat /var/lib/infra-podman/backup-status/prod-backup.status`.

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `Missing Podman secrets on …: prod-backup-restic-password` | Falta la clave de restic en esa máquina | `./deploy.sh secrets --limit laptop` (entrada `backup-restic-password`) |
| `prod-pg-main no está sano tras esperar 300 s: no se pueden volcar sus bases.` | La copia lo arranca si está parado, pero no ha llegado a funcionar | Mira por qué (apartado 5): `sudo journalctl _SYSTEMD_USER_UNIT=prod-pg-main.service -n 50`. Después, `svc systemctl --user start prod-backup.service` |
| `prod-pg-… no está instalado y la copia lo sigue esperando.` | Has retirado esa instancia y la copia aún la tiene en su lista | Quítala del inventario y `./deploy.sh apply backup --limit laptop` |
| `Another backup was already running and has not ended in 2h.` | Un `apply` necesitaba una copia y otra llevaba demasiado en marcha. No ha cambiado nada | Mira qué hace: `sudo journalctl _SYSTEMD_USER_UNIT=prod-backup.service -n 100`. Cuando termine, repite el `apply` |
| `AVISO: no se ha podido hacer la copia previa. … vuelve a la imagen que tenía antes` | Vuelves atrás y la copia ha fallado, normalmente porque Postgres no arranca con la imagen nueva | Nada: el `apply` sigue. La copia buena es la de antes de actualizar ([`IMAGE_UPDATES.md`](IMAGE_UPDATES.md), apartado 6) |
| `el rol backup no puede leer la lista de bases de …` | Al rol `backup` le falta algo en Postgres | `./deploy.sh apply postgres --limit laptop` (lo repone) y repite la copia |
| `no existe o no se puede leer …/infra-podman-data.bundle` | No está la copia del repo de datos que deja `deploy.sh` | Haz un `./deploy.sh plan` correcto cualquiera: al terminar la deja. Después repite la copia |
| `deploy.sh: AVISO: no se ha podido dejar la copia del repo de datos en …` | `deploy.sh` no puede escribir en `/var/lib/infra-podman/data-repo` | `ls -ld /var/lib/infra-podman/data-repo`: tiene que ser tuyo. Si no, `./deploy.sh apply backup --limit laptop` |
| `falta …/backup.conf. Vuelve a aplicar el playbook backup.` | Falta la configuración del backup | `./deploy.sh apply backup --limit laptop` |
| `ERROR: the repository exists but cannot be opened (wrong password?)` (en los logs) | El secreto `prod-backup-restic-password` no es la clave con la que se creó el repositorio | **No borres nada.** Busca en el historial de esa entrada de KeePassXC la clave buena y pídeme cómo cambiarla |
| `la última copia correcta es de …, hace más de 36 h. Comprueba el temporizador` | Hace más de un día y medio sin copia buena | `svc systemctl --user list-timers` y los logs de `prod-backup.service` |
| `Todavía no se ha hecho ninguna copia (instalado hace … h)` | El backup está instalado pero no ha copiado nunca | `svc systemctl --user start prod-backup.service` y mira el resultado |
| `… su fichero de estado no es válido (… no es un número). Míralo: cat -v …` | El fichero está dañado o alguien lo ha cambiado. Lo escribe `svc_runner`; el aviso no usa ese valor | Míralo con esa orden (`-v` enseña los caracteres ocultos). Si está a medias o vacío, bórralo y lanza una copia: `svc rm <fichero>` y `svc systemctl --user start prod-backup.service` (o `prod-backup-copy.service`). Si contiene una orden, **no lo borres**: alguien ha usado `svc_runner`; pide ayuda |
| `No existe /var/lib/infra-podman/backup-status: el backup no está instalado.` | El aviso está instalado, pero el backup no | `./deploy.sh apply backup --limit laptop` |

## 7. Copia al servidor principal

Los mensajes salen en el aviso de escritorio y en `cat /var/lib/infra-podman/backup-status/prod-backup-copy.status`. Si la copia al servidor principal falla, **tus copias locales siguen bien**.

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `result=unreachable` y `El servidor de copias (…) no responde. Se volverá a intentar cada hora.` | El servidor principal está apagado o fuera de Tailscale. No es un fallo | Nada, si es puntual. Si dura, la fila siguiente |
| `la última copia correcta es de …, hace más de 168 h. El servidor de copias (…) no responde` | Una semana sin llegar al servidor principal | 1. `ssh servidor true`. 2. Desde el portátil: `curl -s -o /dev/null -w '%{http_code}\n' http://<nombre del servidor principal>.<tu red>.ts.net:18000/`: `401` es que responde; `000`, que no llega. 3. En el servidor principal, el apartado 8 |
| `backup_remote_url as http://<IP>:<port> … a name is not possible` (al planificar `backup`) | `backup_remote_url` lleva un nombre. El contenedor que envía las copias solo tiene ruta a una dirección y no tiene DNS (R59) | Pon la IP de Tailscale del servidor, que no cambia: en el servidor, `tailscale ip -4`. Escríbela en `backup_remote_url` del repo de datos y `./deploy.sh apply backup --limit laptop` |
| `… connects_to: [pg-<instance>] … (it replaces pg_instance:` (al planificar `firefly`) | La instancia no dice con qué Postgres habla, o lo dice con la clave antigua `pg_instance` (R59) | En la instancia, dentro de `networking`: `connects_to: [pg-<instancia de Postgres>]`, y quita `pg_instance` |
| `consumer: is no longer read, and a PostgreSQL instance has no networking: or pg_hba:` (al planificar `postgres`) | El inventario es de antes: un usuario con `consumer:`, o `networking`/`pg_hba` escritos en una instancia de Postgres | Quítalos. Quién entra lo dice la aplicación, en su instancia: `connects_to` y `pg_hba` ([`NETWORK.md`](NETWORK.md), apartado 11) |
| `… is in connects_to and nothing in pg_hba says which of its databases` o `… is not a database of pg-<instancia>` (al planificar la aplicación) | Falta `pg_hba` en la instancia, o nombra una base que ese Postgres no tiene | `pg_hba: [{instance: pg-<instancia>, database: <su base>}]`, con una base declarada en `postgres_hosts.yml` ([`NETWORK.md`](NETWORK.md), apartado 4) |
| `WARNING: pg-<instancia> …: in pg_hba, … names …: not a database of this instance` (al planificar `postgres`) | Una aplicación nombra una base que esa instancia no tiene: no se le da red ni acceso | Lo mismo que la fila anterior; el `plan` de esa aplicación se para hasta que lo corrijas |
| `The inventory no longer has the pair of …, but … still uses it: kept` | Has quitado una línea de `connects_to` y el otro lado aún tiene la red | Nada: se borra con el `apply` del otro lado ([`NETWORK.md`](NETWORK.md), apartado 6) |
| `<destino> is not an instance of this machine (there are: …)` | En `connects_to` hay un nombre que no es `<corto>-<instancia>` de esa máquina | Usa uno de los que lista el mensaje |
| `WARNING: … limits the way out … this machine has netavark …` al planificar o aplicar, y `ESTA MÁQUINA NO LIMITA` en `plan check` | Has escrito una lista en `egress` (o `backup_remote_url` en otra máquina) y el netavark de esa máquina es anterior a 1.7.0: ignora las rutas y el contenedor sale a todo (R59) | No es un fallo del despliegue. Para que limite, la máquina necesita netavark 1.7.0 o posterior (Ubuntu 26.04, Fedora con Podman 5). Hasta entonces, esa salida es a todo: decide si la quieres así |
| `Network is unreachable` en los logs de la copia | La dirección de `backup_remote_url` no es la del servidor: la red del contenedor solo llega a la que está escrita (R59) | Comprueba la IP (`tailscale ip -4` en el servidor) y lo que sale en `./deploy.sh plan check`, bloque `REDES`: `salida SOLO a <esa IP>` |
| `el servidor de copias no acepta el usuario o la contraseña.` | La contraseña del portátil y el hash del servidor principal no coinciden | `./deploy.sh secrets --rotate backup-server-password --limit servidor`, lo mismo con `--limit laptop`, y `./deploy.sh apply backup-server --limit servidor` |
| `la clave de restic no abre el repositorio del servidor.` | `backup-restic-password` no es la clave con la que se creó la copia del servidor principal | **No borres nada.** La buena está en el historial de esa entrada de KeePassXC. Nunca se crea un repositorio nuevo encima |
| `el servidor de copias está al … % de su tope` o `el servidor de copias está lleno` | Las copias del servidor principal se acercan a su tope (30 GB) o lo han alcanzado. Lleno, no copia nada nuevo | En el servidor principal, `df -h /`. Sube `backup_server_max_size_gb` en `group_vars/all.yml` del repo de datos, commit firmado, `./deploy.sh apply backup-server --limit servidor` y `./deploy.sh apply backup --limit laptop`. En el servidor principal no se borra nada solo (R26) |
| `el servidor de copias no deja escribir en …` | La carpeta no empieza por el nombre de la instalación | `infra_site` tiene que ser el mismo en el repo de datos que en la carpeta del mensaje |
| `Missing Podman secrets on …: prod-backup-server-password` (al aplicar `backup`, con `backup_remote_url`) | Falta la contraseña del servidor en esa máquina | `./deploy.sh secrets --limit laptop` (o `servidor`; entrada `backup-server-password`) |
| `Missing Podman secrets on servidor: prod-backup-server-password` | Lo mismo, en el servidor principal, al desplegar el servidor | `./deploy.sh secrets --limit servidor` |
| `Fatal: repository does not exist: unable to open config file: stat /data/<instalación>/prod-<máquina>/config` (al restaurar desde el servidor principal) | Lo has ejecutado en otra máquina, no en el servidor principal: allí no está el volumen de las copias y podman ha creado uno vacío con ese nombre. O `<instalación>` no es tu `infra_site` | En el servidor principal. En la otra máquina, borra el volumen vacío: `svc podman volume rm prod-backup-server-data` (**nunca en el servidor principal**). Mejor, `scripts/restore-db.sh --server <alias>` ([`OPERATIONS.md`](OPERATIONS.md), 5), que lo comprueba |
| El servidor no arranca o has perdido su contraseña | — | Las copias siguen en su volumen y se leen solo con la clave de restic: [`OPERATIONS.md`](OPERATIONS.md), 5.2. Para una contraseña nueva: cámbiala en KeePassXC y sigue la fila «no acepta el usuario o la contraseña» |

## 8. Tailscale

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `'tailscale serve status' failed on …. Is Tailscale installed and connected?` | Tailscale no está instalado o no está conectado en esa máquina | En el servidor principal: `tailscale status`. En una máquina sin Tailscale (la VM DEV), quita `tailscale_serve` de `backup_server_networking` en el repo de datos |
| `tailscale serve already uses port 18000 on … for something else` | Ese puerto ya lo usa otra cosa en `tailscale serve`. Ansible no la toca | `sudo tailscale serve status`. Libéralo a mano o elige otro puerto en `backup_server_networking` en el repo de datos |
| `sudo tailscale serve status` no muestra el 18000 | Se ha borrado la configuración de `tailscale serve` | `./deploy.sh apply backup-server --limit servidor` (solo añade ese puerto) |
| Quieres quitar el puerto 18000 | — | En el servidor principal: `sudo tailscale serve --tcp=18000 tcp://localhost:18000 off` |

## 9. SELinux (por comprobar en el portátil)

El portátil y la VM DEV (Fedora) tienen SELinux; el servidor principal y el CI (Ubuntu), no. Cada volumen va marcado como privado de su contenedor (`:Z`), y otro contenedor no puede leerlo sin más.

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `stat /repo/config: permission denied` al leer las copias con una orden propia | El volumen `prod-backup-repo` es privado del contenedor de backup | Añade `--security-opt label=disable` a la orden, como las de [`OPERATIONS.md`](OPERATIONS.md). No cambia la marca del volumen |
| La copia al servidor principal falla y sus logs hablan de permisos al leer el repositorio local | El contenedor de copia no puede leer el repositorio local. Debería poder: va sin etiqueta propia (`SecurityLabelDisable`, R44) | Mándame los logs: `sudo journalctl _SYSTEMD_USER_UNIT=prod-backup-copy.service -n 50` |
| `deploy.sh` no llega a las máquinas aunque KeePassXC está abierto | El contenedor de Ansible no puede usar tu `~/.ssh` ni el agente sin `label=disable` (R16) | Comprueba que `ansible-navigator.yml` sigue con `--security-opt=label=disable` |

## 10. El CI

Los errores salen en GitHub, en el PR: pestaña **Checks**, en el job en rojo, como anotaciones (`::error`).

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `POLICY: …` (job `lint`) | Una plantilla incumple una regla del repo: `Notify=healthy`, imagen sin digest, falta un nombre o una etiqueta, un puerto publicado sin dirección o sin puerto del host (R55), falta un límite de memoria, procesador o procesos (R46), falta `NoNewPrivileges=true` o `DropCapability=all`, o usa la red del host (R51)… | Lo corrige Claude en el mismo PR |
| `FAIL: the rendered units differ from tests/quadlet/golden` (job `lint` o `quadlet-forward`) | Lo que los roles instalarían ya no es igual a la copia guardada en `tests/quadlet/golden`: ha cambiado una plantilla o un valor por defecto. Una versión nueva de una imagen no lo provoca: la copia no guarda el digest, solo el repositorio. El `diff` de encima dice qué líneas | Si el cambio es el que se quería: `tests/quadlet/run.sh --update-golden` y commit; el PR enseña entonces el cambio exacto de cada unidad. Si no se quería (un refactor), el fallo es el aviso: se corrige el código, no la copia |
| `GENERATOR: … rejected the units:` (job `lint` o `quadlet-forward`) | El generador de Podman no acepta una plantilla. En `quadlet-forward` (Podman más nuevo) avisa de lo que fallará al actualizar el servidor principal | Lo corrige Claude en el mismo PR |
| `the second apply changed something` (job `lifecycle`) | Un segundo `apply` sin cambios cambió algo: no es idempotente (SPEC 4.2) | Lo corrige Claude en el mismo PR |
| `… appears in the logs` o `the password appears in the Ansible output` | Una contraseña de prueba ha salido en los logs | No mergees. Lo corrige Claude |
| `unknown placeholder in the block '…'` o `the block '…' failed` (`check-operations`) | Un bloque de [`OPERATIONS.md`](OPERATIONS.md) ya no funciona tal como está escrito | Lo corrige Claude en el mismo PR |
| Correo de GitHub: `image-updates` ha fallado, con `New version of …_image` o `New image for …_image` | Hay una versión nueva de esa imagen. No es un fallo | [`IMAGE_UPDATES.md`](IMAGE_UPDATES.md) |
| `image-updates` falla con `cannot read … from the registry` o `cannot list the tags of …` | Docker Hub no respondía o ha limitado las descargas | Lánzalo otra vez a mano (Actions → `image-updates` → Run workflow). Si sigue, avísame |
| `Platforms: not an index` o sin `linux/arm64` en la imagen nueva | Esa versión no trae las dos arquitecturas | No la uses todavía; avísame (D6) |
| `Expected Podman 4.9` | La máquina de GitHub trae otra versión de Podman | Avísame: hay que revisar el workflow |
| El PR espera `lifecycle-ok` («Expected — Waiting for status to be reported») | El PR se creó antes del 2026-12-05 (#93) y su último commit no lanzó `lifecycle`, o alguien ha vuelto a poner `paths:` en su `pull_request` (lo impide un test) | Un commit nuevo en la rama del PR lanza `lifecycle`: pide a Claude que la ponga al día con `git rebase origin/main` y `git push --force-with-lease` |
| El mismo fallo 5 veces seguidas | — | Claude para y te pregunta (`CLAUDE.md`) |

## 11. Firefly III

Cada instancia tiene sus nombres ([`services/README.md`](services/README.md)): cambia `<instancia>` por la suya (`casa`, `canary`…). Sus logs: `sudo journalctl _SYSTEMD_USER_UNIT=prod-ff-<instancia>.service -n 50`. Los de sus tareas diarias: `sudo journalctl _SYSTEMD_USER_UNIT=prod-ff-<instancia>-cron.service -n 50`.

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `firefly_instances of … (group_vars/firefly_hosts.yml of the data repository): each instance with a name, and neither a name nor an address and port of networking.inbound.publish repeated on the same machine` | Una instancia sin nombre, o dos con el mismo nombre o con la misma dirección y puerto | Corrige `firefly_instances` en el repo de datos: cada una su nombre y su `networking.inbound.publish` ([`services/README.md`](services/README.md), apartado 4) |
| `Instance … of firefly_instances (roles/firefly/defaults/main.yml): name ^[a-z0-9]{1,14}$; …` | Un ajuste de esa instancia no vale: nombre, `networking.inbound.publish` (también si aún tiene `port:`, que ya no se lee), imagen, zona horaria, límites o el comando del navegador | El mensaje dice el formato de cada uno. El comando del navegador va como lista de palabras, sin espacios dentro de una palabra ni la dirección: `[flatpak, run, org.mozilla.firefox, --new-window]` |
| `… is retired, and nothing has been deleted: there is no backup service on …` o `the backup of … is missing or too old` (con `--purge`) | La purga copia los volúmenes antes de borrarlos, y esa máquina no tiene el backup, o lo tiene de antes de que copiara volúmenes | `./deploy.sh apply backup --limit <máquina>` y repite el `--purge`. La instancia está retirada, con sus datos |
| `The backup before purging … failed, so its volumes and secrets have NOT been deleted` | La copia previa a la purga ha fallado | Mira por qué con la orden que da el mensaje, arréglalo y repite el `--purge`. No se ha borrado nada |
| `Firefly … needs the PostgreSQL instance prod-pg-main and the network prod-ff…-pg-main-net on …` | Falta la base, el usuario o la red de esa instancia en Postgres | El mensaje dice qué declarar en `postgres_hosts.yml` (base y usuario `ff_<instancia>`, `group: owner`; y en la instancia, `connects_to` y `pg_hba`). Después `./deploy.sh apply postgres --limit laptop` |
| `Missing Podman secrets on …: prod-ff-<instancia>-app-key` (o `prod-ff-<instancia>-db-password`) | Falta ese secreto en la máquina | Decláralo en `infra_secrets`, crea su entrada en KeePassXC y `./deploy.sh secrets --limit laptop` ([`SECRETS_INVENTORY.md`](SECRETS_INVENTORY.md)) |
| `The secret prod-ff-<instancia>-app-key has … characters, and Firefly needs exactly 32` | La clave de la aplicación no tiene 32 caracteres | Antes del primer arranque: corrige la entrada de KeePassXC y `./deploy.sh secrets --limit laptop --rotate ff-<instancia>-app-key`. **Con Firefly ya en uso, no la cambies**: pídeme ayuda |
| `prod-ff-<instancia> did not pass its healthcheck in 300 s and has been STOPPED` | Firefly no llega a leer su base. El primer arranque crea todas las tablas y tarda | Mira sus logs. Si dicen `password authentication failed`, el secreto de su usuario no coincide: `./deploy.sh apply postgres --limit laptop` fija la contraseña desde el secreto. Después `svc systemctl --user start prod-ff-<instancia>.service` |
| `Job for prod-ff-<instancia>.service failed because a timeout was exceeded.` | Firefly ha esperado a que Postgres estuviera sano y no lo ha estado a tiempo (SPEC 4.3). Vuelve a intentarlo solo | `svc podman healthcheck run prod-pg-main && echo sano`. Si Postgres está mal, su apartado (5). Cuando esté sano, Firefly arranca solo |
| `prod-ff-<instancia> would start a new image, which changes its database, and there is no backup service on …` | Al cambiar la imagen de una instancia se hace antes una copia, y no hay servicio de backup | `./deploy.sh apply backup --limit laptop` y repite |
| `The backup before changing the image of prod-ff-<instancia> failed, so the image has NOT been changed` | La copia previa ha fallado; esa instancia sigue con su imagen anterior | El apartado 6 (backup local), con los logs que salen en el mensaje |
| `There is no user in the system with the "owner"-role, cannot continue.` (en los logs de `prod-ff-<instancia>-cron.service`) | Las tareas diarias necesitan un usuario, y aún no has creado el tuyo en esa instancia | Crea tu usuario en `http://127.0.0.1:<puerto>` (el primero es el administrador). Hasta entonces, el temporizador falla cada día sin más consecuencia |
| `check` dice que `prod-ff-<instancia>-cron.service` está parada, con error | Sus tareas trabajan dentro de Firefly: si se para, se cae o un `apply` lo reinicia a medias, se cortan. O Firefly no ha estado sano en el tiempo que lo esperan ([`START_MODE.md`](START_MODE.md), apartado 4) | Con Firefly sano, lánzalas otra vez: `svc systemctl --user start prod-ff-<instancia>-cron.service` |
| `Not in the inventory of …, left running as they are: ff-<instancia>` | Has quitado una instancia del inventario y sigue en marcha: quitarla no la para | Si querías retirarla, vuelve a declararla y `./deploy.sh apply firefly … --retire <instancia>` ([`services/INSTALL.md`](services/INSTALL.md), apartado 10; apartado 7) |
| La página no carga en `http://127.0.0.1:<puerto>`, o el lanzador abre el navegador y no conecta | Esa instancia está parada o arrancando, o el puerto es de otra. Con `start_mode: on_demand`, parada es lo normal: la arrancas tú, su importador o sus tareas (R74) | `svc systemctl --user status prod-ff-<instancia>.service`. Si está parada, `svc systemctl --user start prod-ff-<instancia>.service` y recarga. `svc podman port prod-ff-<instancia>` dice su puerto |
| Al pararlo queda con error, `ExecMainStatus=111` | Su contenedor es anterior al cambio de señal (R74): se paraba con `SIGINT` | No se pierde nada. `./deploy.sh apply firefly --limit laptop`: la próxima vez se para sin error |

## 12. pgAdmin 4

Lo propio de pgAdmin está en [`services/pgadmin.md`](services/pgadmin.md). Sus logs: `sudo journalctl _SYSTEMD_USER_UNIT=prod-pgadmin-<instancia>.service -n 50`.

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `Instance … of pgadmin_instances (roles/pgadmin/defaults/main.yml): name ^[a-z0-9]{1,14}$; email …` | Un ajuste de esa instancia no vale: nombre, email, `networking` (sin `egress`), sin ninguna Postgres en `connects_to`, o con `pg_hba`, que pgAdmin no usa | El mensaje dice el formato de cada uno. pgAdmin solo lleva `connects_to: [pg-<instancia>]`: entra como superusuario (R37) |
| `pgAdmin … needs prod-pgadmin-…-pg-…-net … apply postgres first` | La red de pgAdmin con esa Postgres aún no existe: la crea el rol `postgres`, y con ella la línea del superusuario en `pg_hba.conf` | `./deploy.sh apply postgres --limit laptop` y después `apply pgadmin` |
| `Missing Podman secrets on …: prod-pgadmin-<instancia>-login-password` | Falta su secreto en la máquina | Decláralo en `infra_secrets`, crea su entrada en KeePassXC con tu contraseña y `./deploy.sh secrets --limit laptop` ([`SECRETS_INVENTORY.md`](SECRETS_INVENTORY.md)) |
| `prod-pgadmin-<instancia> did not pass its healthcheck in … s and has been STOPPED` | pgAdmin no llega a servir. El primer arranque crea su base y tarda | Mira sus logs. Si hablan de un fichero de solo lectura o de permisos en `/var/lib/pgadmin`, pídeme ayuda: es el endurecimiento ([`services/pgadmin.md`](services/pgadmin.md), apartado 4) |
| El lanzador abre el navegador y no conecta | pgAdmin está parada. Con `start_mode: on_demand` es lo normal: la arrancas tú (R72) | `svc systemctl --user start prod-pgadmin-<instancia>.service` y recarga. Lo dice `./deploy.sh plan check` |
| No te deja entrar con tu email y la contraseña de KeePassXC | pgAdmin solo lee el secreto al crear tu usuario, en el primer arranque. Si la cambiaste dentro de pgAdmin, vale la nueva | Usa la que pusiste en pgAdmin. Si la perdiste y no tienes nada guardado en él, retírala, borra su volumen y vuelve a desplegarla: se crea tu usuario otra vez |
| Al registrar o conectar un servidor: `pg_hba.conf rejects connection for host …, user <superusuario>` | Esa Postgres no tiene la línea del superusuario para esta pgAdmin: falta en `connects_to`, o no se aplicó `postgres` después | Añade la Postgres a `connects_to` de la instancia, `./deploy.sh apply postgres` y `apply pgadmin` |
| Al conectar: `password authentication failed for user <superusuario>` | La contraseña no es la del superusuario de esa Postgres | Cópiala de `pg-<instancia>-superuser-password` en KeePassXC. pgAdmin no la guarda: la pide cada vez |
| `Not in the inventory of …, left running as they are: pgadmin-<instancia>` | Has quitado la instancia del inventario y sigue en marcha | Vuelve a declararla y `./deploy.sh apply pgadmin … --retire <instancia>` (apartado 11, la misma fila) |

## 13. Data Importer de Firefly

Lo propio del importer está en [`services/firefly_importer.md`](services/firefly_importer.md). Sus logs: `sudo journalctl _SYSTEMD_USER_UNIT=prod-ffimport-<instancia>.service -n 50`.

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `Instance … of firefly_importer_instances (roles/firefly_importer/defaults/main.yml): name …` | Un ajuste de esa instancia no vale: nombre, `networking` (sin `egress` ni `pg_hba`), sin ningún Firefly en `connects_to` o uno que no existe en esa máquina, `client_id` con más de un Firefly, `locale`… | El mensaje dice el formato de cada uno. Lo normal: `connects_to: [ff-<instancia>]`, `client_id` y `locale: es_ES` |
| Tras `apply firefly_importer`, Firefly no está en la red del importer | La red de la pareja la escribe el importer, pero Firefly solo se une en su propio `apply` | `./deploy.sh apply firefly --limit laptop`: Firefly se reinicia una vez ([`NETWORK.md`](NETWORK.md), apartado 6) |
| Al pulsar «Authenticate», Firefly dice que el cliente no existe o no vuelve al importer | El `client_id` no es el de ese Firefly (cada Firefly tiene los suyos; el de DEV no vale en producción), o la dirección de vuelta del cliente no es la del importer | En Firefly, en tu perfil, sección OAuth: mira el número y la dirección de vuelta, `http://127.0.0.1:<puerto>/callback`. Corrige el `client_id` de la instancia y aplica |
| Firefly devuelve `"error": "invalid_client"`, `"Client authentication failed"` | Firefly no acepta ese cliente OAuth: el `client_id` no existe en ese Firefly, o la dirección de vuelta no coincide al carácter con la que envía el importer (otro puerto, `localhost` en vez de `127.0.0.1`, una `/` de más). El importer la forma con la dirección de tu navegador | En la barra del navegador, compara `client_id` y `redirect_uri` con el cliente de tu perfil de Firefly, sección OAuth. Abre el importer desde su lanzador, en `http://127.0.0.1:<puerto>`. Si la dirección de vuelta está mal, borra el cliente, créalo de nuevo, pon su Client ID en la instancia y aplica |
| Firefly devuelve una página que solo dice «Empty» | El cliente OAuth se creó con «Confidential» marcado | Bórralo y créalo de nuevo con la casilla desmarcada; pon su nuevo Client ID en la instancia y aplica |
| El lanzador abre el navegador y no conecta | El importador está parado. Con `start_mode: on_demand` es lo normal: lo arrancas tú (R72), y con él su Firefly (R74) | `svc systemctl --user start prod-ffimport-<instancia>.service` y recarga. Lo dice `./deploy.sh plan check` |
| Al pararlo queda con error, `ExecMainStatus=137` | Lo paraste en sus primeros segundos, mientras arrancaba: la imagen aún no hace caso de la señal, y Podman lo mata a los 10 s. O su unidad es anterior a la R74, y entonces pasa siempre | No se pierde nada. Arráncalo, espera a que esté sano (`svc podman healthcheck run prod-ffimport-<instancia> && echo sano`) y páralo. Si pasa también así: `./deploy.sh apply firefly_importer --limit laptop`, y repite |
| El importer dice que no llega a Firefly | Firefly está parado, arrancando o no está en la red de la pareja | `svc podman healthcheck run prod-ff-<instancia> && echo sano`. Si está sano: `./deploy.sh apply firefly --limit laptop` |
| Pide «Authenticate» cada poco | La sesión dura `session_lifetime` minutos (120 por defecto), y se borra al reiniciar el contenedor | Es lo esperado. Si te molesta, sube `session_lifetime` en la instancia |
| Importes multiplicados por mil, o divididos | El locale no es el de tu banco: `14.000` se lee distinto en `en_US` y en `es_ES` | `locale: es_ES` en la instancia y aplica. Deshaz la importación por su etiqueta ([`services/firefly_importer.md`](services/firefly_importer.md), apartado 6.5) |
| Movimientos que no se importan, «duplicados» | Firefly ya tiene uno con la misma huella, también si lo borraste | Lo explica el apartado 6.6 de su página: purga los borrados o cambia el método de duplicados en ese JSON |

## 14. Almacén de la observabilidad

Cómo funciona: [`OBSERVABILITY.md`](OBSERVABILITY.md). Sus logs, en el servidor principal: `sudo journalctl _SYSTEMD_USER_UNIT=prod-obs-metrics.service` (o `prod-obs-logs.service`).

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `obs_store_encrypted is true, but … is not on an open encrypted device` | Has pedido el disco cifrado y la carpeta no está en él: el disco no está conectado, no se ha abierto o no está montado | `lsblk` y `findmnt <carpeta>`. Ábrelo y móntalo, y vuelve a aplicar. No se ha cambiado nada |
| Tras un reinicio, `prod-obs-metrics` o `prod-obs-logs` fallan con `no such file or directory` en `/srv/obs/…` | El disco no estaba abierto o montado cuando arrancaron: no está conectado, falló la llave o falta `x-systemd.before=` en `fstab` | [`OPERATIONS.md`](OPERATIONS.md), apartado 6.2. Con el disco montado, `svc systemctl --user restart prod-obs-metrics.service prod-obs-logs.service`. Si fue la llave: `sudo journalctl -b -u systemd-cryptsetup@usbcdata` |
| `victoriametrics_image and victorialogs_image pinned by digest …` | Un ajuste de `obs_store_*` no vale | El mensaje dice cuál; los valores válidos, en `roles/obs_store/defaults/main.yml` |
| `Wait until both bases answer` falla tras un minuto | Una de las dos no arranca | Sus logs (arriba). Si dice que no puede escribir en `/storage`, la carpeta no es de `svc_runner`: `sudo ls -ld <carpeta>/metrics <carpeta>/logs` |
| `VictoriaMetrics does not serve the … dashboard(s) installed …` | VictoriaMetrics no puede leer o no acepta uno de los cuadros, y entonces no sirve ninguno: la pestaña «Dashboards» enseña un error y vuelve a sus cuadros de serie. El mensaje trae su respuesta | Con `permission denied`: `sudo ls -laZ <carpeta de los cuadros>`. Todos los ficheros deben tener `container_file_t:s0` ([`COMPATIBILITY.md`](COMPATIBILITY.md), SELinux) y ser de `svc_runner`. Con otro error, el cuadro que dice: en `roles/<rol>/files/dashboards/` o en `obs_store_dashboards_extra` |
| `tailscale serve already uses port 18010 …` | Ese puerto ya lo usa otra cosa en `tailscale serve` | Como en el apartado 8: libéralo o cambia el puerto en `obs_store_metrics_networking` (y `obs_store_logs_networking`) |
| La web no carga desde el portátil | No llega por Tailscale | En el servidor principal: `sudo tailscale serve status` debe mostrar 18010 y 18011, y `curl -s http://127.0.0.1:18010/health` debe decir `OK` |
| Quieres quitarlo sin perder los datos | — | `deploy.sh` aún no tiene opción para esto: escribe `obs_store_state: absent` en `group_vars/obs_store_hosts.yml` del repo de datos y `./deploy.sh apply obs-store --limit servidor`. Para los dos contenedores y deja la carpeta. Borrar la historia se hace a mano: es irreversible |

## 15. Agentes de la observabilidad

Cómo funcionan: [`OBSERVABILITY.md`](OBSERVABILITY.md). Sus logs: `sudo journalctl _SYSTEMD_USER_UNIT=prod-obs-node.service` (o `prod-obs-agent`, `prod-obs-journal`) y, la GPU, `sudo journalctl -u infra-podman-obs-gpu`.

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `Port 9100 is taken by another program` | Otro `node_exporter`, casi siempre el viejo de Docker | Apágalo (`docker ps`, `docker stop`) y vuelve a aplicar. No se ha cambiado nada |
| `This machine is not the one of the store, and the store is not on an encrypted disk` | Has puesto en `obs_agent_hosts` una máquina distinta de la del almacén antes de la 3b | Quítala del grupo hasta que el almacén esté en el disco cifrado (SPEC 4.8) |
| `keeps the journal only in memory: there is no /var/log/journal` | El journal de esa máquina no se guarda en disco | `sudo mkdir /var/log/journal && sudo systemctl restart systemd-journald`, y vuelve a aplicar |
| `obs_agent_gpu is true, but there is no …nvidia-smi` | Has pedido la GPU y no hay driver | Instala el driver de NVIDIA o deja `obs_agent_gpu` en `auto` |
| No llegan métricas de la máquina | `vmagent` no alcanza el almacén | `curl -s http://127.0.0.1:8429/metrics \| grep vmagent_remotewrite_pending` muestra lo que espera en cola; `curl -s http://<almacén>:18010/health` desde esa máquina debe decir `OK` |
| No llegan logs | Fluent Bit no alcanza el almacén, o no puede leer el journal | `curl -s http://127.0.0.1:2020/api/v1/health`. Si no dice `ok`, sus logs (arriba). Si dicen que no puede abrir el journal: `getfacl /var/log/journal` debe mostrar `user:svc_runner:r-x`; si no, vuelve a aplicar |
| La GPU no sale (`obs_gpu_up 0`) | `nvidia-smi` no respondió | `nvidia-smi` a mano; `systemctl status infra-podman-obs-gpu` |
| El primer envío de logs tarda | La primera vez envía todo el journal de la máquina | Espera; `curl -s http://127.0.0.1:2020/api/v2/metrics/prometheus \| grep fluentbit_output_proc_records_total` muestra que avanza |

## 16. LiteLLM

Lo propio de LiteLLM está en [`services/litellm.md`](services/litellm.md). Sus logs, en el servidor principal: `sudo journalctl _SYSTEMD_USER_UNIT=prod-litellm-<instancia>.service -n 50` (en JSON, sin los prompts).

**Diagnóstico en orden.** Una petición pasa por: el cliente → Tailscale → la instancia → el servidor de modelos. Busca el primer eslabón que falla, en este orden, en la máquina de LiteLLM:

| # | Pregunta | Orden | Bien si… |
| --- | --- | --- | --- |
| 1 | ¿La instancia está sana? | `./deploy.sh plan check --limit servidor` | `prod-litellm-<instancia>: en marcha, sano` |
| 2 | ¿Responde y pide clave? | `curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:<puerto>/v1/models` | `401` |
| 3 | ¿Acepta tu clave y sirve sus modelos? | La prueba de [`services/litellm.md`](services/litellm.md), 11.2 | Los modelos del inventario |
| 4 | ¿Llega al servidor de modelos? | El mismo `check`, apartado «SERVICIOS DE FUERA»; el `apply` lo prueba también desde dentro del contenedor | `responde` |
| 5 | ¿El servidor de modelos funciona sin LiteLLM? | `curl -fsS http://172.17.0.1:<puerto>/health`, y una petición directa a él | `200` |
| 6 | ¿Llega el cliente? | Desde su máquina, `curl -s -o /dev/null -w '%{http_code}\n' http://<nombre en la tailnet>:<puerto>/v1/models` | `401` |

El primero que no dé lo esperado es el eslabón roto: su fila, abajo.

| Lo que ves | Por qué | Qué hacer |
| --- | --- | --- |
| `Instance … of litellm_instances (roles/litellm/defaults/main.yml, docs/services/litellm.md, section 5): …` | Un ajuste de esa instancia no vale. El final del mensaje dice cuál: un modelo con `api_key` o `api_base` en el inventario, un `server:` que no está en `litellm_model_servers`, un modelo sin `ext-` en la instancia externa (o con `ext-` en la local), `egress: true` en la local, un servidor de modelos fuera de su `egress`… | Corrígelo como dice. La regla de fondo: lo local, solo con `server:` y sin `keys:`; lo externo, con `keys:` y modelos `ext-…` (R66) |
| `… cannot set master_key: the role fixes it` | Un `*_settings_extra` intenta cambiar lo que fija el rol por seguridad | Quítalo. Lo que fija el rol: [`services/litellm.md`](services/litellm.md), 5.3 |
| `Missing Podman secrets on …: prod-litellm-…` | Falta en la máquina la clave maestra, la de un servidor de modelos o la de un proveedor | Decláralo en `infra_secrets` con la instancia en `readers:`, crea su entrada en KeePassXC y `./deploy.sh secrets --limit servidor` ([`SECRETS_INVENTORY.md`](SECRETS_INVENTORY.md)) |
| `prod-litellm-<instancia> did not pass its healthcheck in … s and has been STOPPED` | LiteLLM no llega a atender. Lo más habitual: un error en su `config.yaml` (una opción de `*_settings_extra` que la v1.108 no conoce) | Sus logs: el error de arranque sale en las primeras líneas. Su configuración, tal como la escribió el rol: `sudo cat ~svc_runner/.config/infra-podman/prod-litellm-<instancia>/config.yaml` |
| `… is running, but it does not serve what the inventory says. Expected …; it answered …` | Arrancó, pero no sirve los modelos del inventario: un modelo que LiteLLM rechaza al cargar | Sus logs, buscando el nombre del modelo. Corrige el modelo en el inventario y aplica |
| `WARNING: the model server … does not answer from inside …`, y desde la máquina tampoco | El servidor de modelos no responde en esa dirección: está parado, cargando el modelo (vLLM tarda minutos) o no publica en el puente de Docker | `docker ps`; `ip -4 addr show docker0` debe dar la dirección de `host:`; su `docker run` debe publicar también en ella ([`services/litellm.md`](services/litellm.md), apartado 3). LiteLLM ya está instalado: no hay que repetir nada cuando vuelva |
| `WARNING: the model server … does not answer from inside prod-litellm-…` (o `dev-…`), con `ConnectionRefusedError` o `timed out`, y desde la máquina sí responde | El contenedor no llega a esa dirección. Con Podman 5 y 6 la red sin root usa pasta, que copia las direcciones de la máquina dentro: una IP de la propia máquina puede quedar sin camino. Con Podman 4.9 (el servidor) no pasa | Sin solución probada todavía: el CI no lo ve (Podman 4.9) y lo ve DEV. Anótalo con el mensaje en [`COMPATIBILITY.md`](COMPATIBILITY.md), «Podman 6», y no cambies la red a mano |
| `plan check` dice `… no responde: lo necesita litellm` | Lo mismo, visto por `check` | Igual que la fila anterior |
| Un cliente recibe `400` con `Content blocked: … pattern detected` | El filtro de datos personales de la instancia externa encontró algo (un IBAN, un DNI, un correo…). Es lo esperado | Quita el dato o usa el modelo local. Si es un falso positivo que se repite, ajusta `litellm_personal_data_patterns` |
| Un cliente recibe `401` | Le falta la clave, o no es la de esa instancia: cada instancia tiene la suya | La clave maestra de esa instancia, de KeePassXC. La local y la externa no comparten clave |
| Un modelo local responde `401` o `Unauthorized` en los logs | La clave de su servidor de modelos no coincide con la que él pide | La entrada de KeePassXC tiene que ser la que usa el servidor: el `--api-key` de vLLM o su variable `VLLM_API_KEY`. Corrígela, `./deploy.sh secrets --rotate <servidor>-api-key --limit servidor` y reinicia la instancia (`svc systemctl --user restart prod-litellm-<instancia>.service`): `apply` no la reinicia ([`services/litellm.md`](services/litellm.md), 11.4) |
| Un cliente recibe `400`, y en los logs: `user_api_key_auth(): Exception occured - No connected db` | **La clave no es la clave maestra de esa instancia.** LiteLLM busca entonces una clave virtual en su base de datos, y en la fase 4a no la tiene. No falta ninguna base: la clave es otra | La del cliente: la clave vieja guardada, otra instancia o un espacio de más al pegarla. Compruébala con la prueba 3 del diagnóstico y vuelve a ponerla en el cliente (en opencode, `/connect`) |
| En los logs, todas las peticiones vienen de `10.90.x.x` o `10.89.x.x` | Con Podman sin root, LiteLLM ve como origen la puerta de enlace de su red, no la máquina del cliente. Es normal | Para saber qué cliente es: sus propios logs o, en la máquina, `tailscale status` mientras hace la petición |
| Un cliente no llega por Tailscale (`000` o `Could not resolve host`) y en la máquina responde | Usa el alias de SSH (el de `--limit`), que solo conoce tu `~/.ssh/config`, en vez del nombre de la máquina en la tailnet. O falta su `tailscale serve` | El nombre de `tailscale status`, o su IP `100.x`. Y en la máquina, `sudo tailscale serve status` debe mostrar el puerto de la API |
| Un servidor de modelos de Docker no aparece en `172.17.0.1` tras añadir su `-p` | Docker solo publica puertos al crear el contenedor | Reinicia su servicio para que se cree de nuevo. `ss -lnt \| grep <puerto>` debe mostrar las dos direcciones |
| La transcripción (`whisper-1`) falla y el chat funciona | El servidor de voz está parado, cargando, o no acepta ese audio | El paso 5 del diagnóstico con él: `/health` y una transcripción directa, `curl -F model=whisper-1 -F file=@<audio> http://172.17.0.1:<puerto>/v1/audio/transcriptions`. Si directa falla, es el servidor de voz; si directa va y por LiteLLM no, los logs de la instancia |
| `Not in the inventory of …, left running as they are: litellm-<instancia>` | Has quitado la instancia del inventario y sigue en marcha | Vuelve a declararla y `./deploy.sh apply litellm --limit servidor --retire <instancia>` |
