# Registro de decisiones

Las decisiones vigentes viven en [`SPEC.md`](SPEC.md): las cerradas D1 a D15 en su sección 3 y el resto en la sección que corresponda. Este fichero registra **cuándo y por qué** se tomó cada decisión posterior a la versión 1 del SPEC, para no volver a discutirla.

Cada entrada: fecha, decisión, motivo, quién la aprobó y dónde quedó reflejada en el SPEC.

## 2026-11-02

### R1. Sistema de la VM DEV: Ubuntu Server 24.04 x86_64

> **Sustituida por R64** (2026-11-29): la VM DEV es Fedora 44.

- **Decisión:** la VM DEV usa Ubuntu Server 24.04 x86_64, con Podman 4.9 instalado por apt.
- **Motivo:** DEV sirve para ver sorpresas antes de que lleguen al servidor principal, así que debe llevar la misma versión de Podman (4.9) y la misma base (Ubuntu 24.04). Una distro con Podman 5 aceptaría funciones que fallarían en el servidor principal. La diferencia de arquitectura (x86_64 frente a ARM64) la cubre el workflow `lifecycle`, que corre en ARM64.
- **Aprobada por:** el operador.
- **SPEC:** sección 2 (tabla de máquinas) y 7.2.

### R2. Uso de DEV

- **Decisión:** el portátil es el nodo de control también para DEV. El operador despliega en DEV a mano con `deploy.sh --env dev`, desde la rama del PR, antes del merge. opencode, en DEV, solo ejecuta pruebas; no hace `apply`. D14 no cambia.
- **Motivo:** mantiene a cualquier IA lejos del `apply` y permite probar una rama antes de mergearla.
- **Aprobada por:** el operador.
- **SPEC:** sección 4.10 y paso 3 de 5.1.

### R3. `deploy.sh --env dev|prod`

- **Decisión:** `deploy.sh` recibe `--env dev|prod`, con `prod` por defecto. Solo `prod` exige un tag firmado. `--env` lo consume `deploy.sh` y no llega a ansible-navigator, que no tiene ninguna opción con ese nombre.
- **Motivo:** con DEV se prueban ramas de PR, que no tienen tag. Por defecto `prod`, para que olvidarse la opción sea lo más seguro.
- **Aprobada por:** el operador.
- **SPEC:** sección 4.10.

### R4. Firmantes permitidos fuera del repo

- **Decisión:** `deploy.sh` verifica los tags contra `~/.config/infra-podman/allowed_signers`, en el portátil y fuera del repo. El fichero de firmantes del repo queda como referencia para configurar git y para que GitHub y los colaboradores sepan qué clave es la válida.
- **Motivo:** si la verificación usara el fichero del repo, cualquiera con permiso de escritura (incluida una IA) podría añadir su clave a ese fichero, firmar su propio tag y pasar la comprobación. Eso anularía el control de 5.2 («el control efectivo es el tag firmado»).
- **Aprobada por:** el operador.
- **SPEC:** sección 5.3.

### R5. Imagen base de la imagen de Ansible: Fedora minimal

- **Decisión:** la imagen de Ansible parte de Fedora minimal, fijada por digest. `keepassxc-cli` se instala con el paquete `keepassxc` de Fedora.
- **Motivo:** Fedora empaqueta `keepassxc-cli` y la imagen corre en el portátil, que también es Fedora. Si la versión empaquetada no abre bases guardadas con KeePassXC 2.8, se propondrá otra base (SPEC 7.1).
- **Aprobada por:** el operador.
- **SPEC:** sección 4.1.

### R6. Comprobación de política además del generador de Quadlet

- **Decisión:** el workflow `lint` ejecuta `scripts/quadlet_policy.py` además del generador de Podman 4.9.
- **Motivo:** comprobado que el generador de 4.9 acepta `Notify=healthy`, ignora los ficheros `.pod` y no exige digests (ver [`COMPATIBILITY.md`](COMPATIBILITY.md)). Sin esta comprobación, las prohibiciones de la sección 8 no se harían cumplir.
- **Propuesta en:** PR de la fase 0a. Pendiente de aprobación con ese PR.
- **SPEC:** secciones 4.3 y 5.4.

### R7. Aplazados

- **Decisión:** el escáner de vulnerabilidades en CI y las propuestas automáticas de actualización de digests no entran en la fase 0. Siguen abiertos en SPEC 7.2.
- **Motivo:** evitar herramientas nuevas antes de que la base funcione.
- **Aprobada por:** el operador, con la condición de no olvidarlos. Están en [`ROADMAP.md`](ROADMAP.md).

### R8. Corrección: Fedora 44 trae Podman 5, no 6

- **Decisión:** se corrige el SPEC. El portátil y el servidor opcional (Fedora 44) tienen Podman 5. Podman 6 llega con Fedora 45.
- **Motivo:** la propuesta de cambio de Fedora [Changes/Podman6](https://fedoraproject.org/wiki/Changes/Podman6) figura como aceptada para Fedora 45 (`ChangeAcceptedF45`). Lo señaló el operador.
- **SPEC:** secciones 2, 7.1 y 9.

### R9. Validación de plantillas con un Podman más nuevo

- **Decisión:** el workflow `lint` tiene un segundo job, `quadlet-forward`, que pasa las mismas comprobaciones con el Podman de Fedora 44 (5). Cuando salga Fedora 45 se cambia su digest para validar con Podman 6. Las plantillas siguen escritas solo para 4.9 (D5).
- **Motivo:** ver a tiempo qué dejaría de funcionar al actualizar el servidor principal, sin ramificar las plantillas por versión.
- **Aprobada por:** el operador («dejarla preparada»).
- **SPEC:** sección 5.4.

### R10. Rulesets de GitHub: no se crean

- **Decisión:** no se crean rulesets ni reglas de protección de rama mientras el plan sea gratuito.
- **Motivo:** comprobado en el formulario de rulesets de este repo: «Your rulesets won't be enforced on this private repository until you move to GitHub Team organization account». Confirma SPEC 5.2: el control es el tag firmado.
- **SPEC:** sección 7.2 (plan de GitHub).
- **Sustituida por R68** (2026-12-05): el aviso era de cuando el repo era privado. Desde que es público (R54), los rulesets se aplican con la cuenta gratuita.

### R11. La contraseña maestra no pasa por ansible-navigator

- **Hallazgo:** en el código de ansible-navigator 26.10.0 y ansible-runner 2.4.3, toda variable que se pase al contenedor (`--penv`) acaba en `self.config.env`, y ansible-runner la escribe **en texto plano** en `<artifact_dir>/env.list` (`ansible_runner/runner.py`) para dárselo a `podman --env-file`. Ese directorio es temporal y se borra al terminar, pero si el proceso se interrumpe, queda. Además, pasar una variable con `podman run -e` la guarda en la configuración del contenedor en disco mientras existe (es lo que dice la especificación OCI; sin comprobar en el portátil). Las dos vías incumplen SPEC 4.5: «nunca se escribe en disco».
- **Propuesta:** `deploy.sh secrets` no usa ansible-navigator. Lanza la misma imagen con `podman run -i` y le pasa la contraseña por la **entrada estándar**. Dentro del contenedor se lee con `read` y se exporta solo a ese proceso, que es lo que el lookup espera. `plan` y `apply` siguen con ansible-navigator, porque no llevan la contraseña. Así se ha hecho ya la prueba del operador (`docs/SETUP.md`, paso 4).
- **Por qué no es reabrir D2:** el despliegue sigue siendo con ansible-navigator y la misma imagen. Solo cambia el lanzador de la orden que maneja la contraseña maestra.
- **Aprobada por:** el operador, el 2026-11-02, manteniendo ansible-navigator para todo lo demás. Se implementa en la fase 0c.
- **SPEC:** sección 4.5.

### R12. Solo software libre y gratuito

- **Decisión:** todo lo que use la plataforma es software libre, oficial y gratuito. En Ansible se usa la versión comunitaria: ansible-core, ansible-navigator, ansible-builder y ansible-runner desde PyPI, y las colecciones (de dónde se bajan lo cambia R73). Nada de Red Hat Ansible Automation Platform, Automation Hub, imágenes de `registry.redhat.io` ni nada que pida suscripción.
- **Motivo:** decisión del operador. Las «imágenes de entorno de ejecución» (Execution Environments) son un formato abierto de la comunidad. La nuestra se construye sobre Fedora, no sobre las imágenes de pago de Red Hat.
- **Aprobada por:** el operador.
- **SPEC:** secciones 2 y 8.

### R13. Token de GHCR: clásico de momento

- **Decisión:** el portátil descarga la imagen de Ansible con un token clásico de solo `read:packages`, guardado en KeePassXC.
- **Motivo:** GHCR solo admite tokens clásicos. Ese token puede leer **todos** los paquetes a los que llega tu cuenta y el operador lo creó sin caducidad.
- **Pendiente:** buscar una vía más segura antes de la fase 1, porque los servidores necesitarán lo mismo (SPEC 5.6). Está en [`ROADMAP.md`](ROADMAP.md).

### R14. Inventario por entorno

- **Decisión:** `inventory/dev/` e `inventory/prod/`, cada uno con su `hosts.yml`, `group_vars/` y `host_vars/`. Sustituye a `group_vars/` y `host_vars/` en la raíz (SPEC 4.1).
- **Motivo:** Ansible solo carga `group_vars/` y `host_vars/` junto al inventario o al playbook. En la raíz no se cargarían. Además, DEV y producción necesitan valores distintos.
- **Direcciones fuera del repo:** los hosts son alias de `~/.ssh/config` (`vm`, `servidor`). La IP y el usuario viven en el portátil.
- **Propuesta en:** PR de la fase 0c.

### R15. Protecciones adicionales de `deploy.sh` en producción

- **Decisión:** en `prod`:
  - el checkout tiene que estar limpio;
  - `secrets` también exige el tag firmado;
  - `apply` pide escribir `prod` en un terminal interactivo.
- **Motivo:**
  - Un fichero sin commit se desplegaría sin estar firmado.
  - El playbook de `secrets` recibe la contraseña maestra, así que debe ser código firmado.
  - La confirmación evita un `apply` por error y bloquea cualquier ejecución sin persona delante (D14).
- **Propuesta en:** PR de la fase 0c.

### R16. Contenedores de Ansible con `label=disable`

- **Decisión:** ansible-navigator y `deploy.sh secrets` lanzan la imagen con `--security-opt label=disable`.
- **Motivo:** ansible-runner 2.4.3 monta `~/.ssh` y el socket del agente SSH sin etiqueta SELinux (`_handle_automounts` en `config/_base.py`). En Fedora, con SELinux activo, el contenedor no podría usarlos. Reetiquetarlos (`:z`) cambiaría la etiqueta de tu `~/.ssh` en el portátil, que es peor.
- **Coste:** SELinux no aísla ese contenedor del resto de tu usuario. Es nuestra propia imagen, lanzada por ti, y Podman sin root ya la limita a tus permisos.
- **Estado:** funciona. El operador ejecutó `plan check` y `secrets` contra DEV el 2026-11-02 con esta opción. No se ha probado sin ella, así que no está demostrado que sea imprescindible. Se mantiene hasta que alguien lo pruebe.

### R17. La VM DEV no ve las claves del operador, y `infra-dev.kdbx` vive solo en el portátil

- **Hallazgo:** el 2026-11-02 el operador vio todas sus claves con `ssh-add -l` dentro de la VM. Eso solo ocurre si la sesión SSH reenvía el agente (`ssh -A` o `ForwardAgent yes`).
- **Riesgo:** mientras dure la sesión, cualquier proceso de la VM, incluido opencode con IA local, puede usar las claves del agente: entrar en el servidor principal o firmar un tag. Contradice D14 y R2 («la VM no tiene nada de producción»).
- **Decisión (propuesta):**
  - `ForwardAgent no` para la VM en `~/.ssh/config` (`docs/SETUP.md`, paso 6);
  - `-o ForwardAgent=no` en los inventarios, para las conexiones de Ansible, que no necesitan reenvío (Ansible corre en el portátil);
  - `infra-dev.kdbx` solo existe en el portátil, sin copia en la VM y sin copia de seguridad.
- **Motivo del kdbx:** solo tiene valores ficticios y se recrea con los nombres de `infra_secrets` en `inventory/dev/group_vars/all.yml`. La VM no es nodo de control (R2), así que no lo necesita.
- **Salvedad:** si DEV guardara datos que dependan de un secreto de ese fichero (por ejemplo, un volumen de Postgres de DEV creado con su contraseña), perderlo obligaría a recrear ese volumen. Es DEV y es aceptable. Si DEV deja de ser desechable, se reconsidera.
- **Propuesta en:** PR de la fase 0c.

### R18. El portátil es el principal de los datos personales; sin réplica

- **Decisión:**
  - El Postgres principal y las aplicaciones personales viven en el portátil, para tenerlas siempre disponibles, también sin conexión.
  - No hay réplica de Postgres en el servidor principal.
  - D8 pasa a ser «un Postgres por máquina que lo necesite»: en una misma máquina pueden convivir varias instancias, cada una con su nombre, su volumen y sus redes.
  - Los servicios del servidor principal que necesiten base de datos (por ejemplo, LiteLLM en la fase 4) tendrán su propia instancia allí, sin sincronizarse con la del portátil.
- **Motivo:**
  - Una réplica copia también los errores.
  - Con conexión intermitente, el portátil acumula WAL sin límite o la réplica se rompe. Según la documentación de Postgres, por defecto `max_slot_wal_keep_size = -1`.
  - Sería de solo lectura en el servidor principal.
  - Dejaría los datos en claro en una máquina que se trata como no fiable.
  - Para una sola persona, los backups (R19) protegen más con menos piezas.
- **Redes:** sigue D9. Cada red de consumidor se une solo a su instancia; no hay una red común para todos los Postgres.
- **Aprobada por:** el operador, el 2026-11-02, con la condición de no complicarlo en exceso.
- **SPEC:** secciones 2, 3 (D3, D8), 4.4, 4.7 y 6.

### R19. Backups con restic y copia append-only en el servidor principal

- **Decisión:**
  - En el portátil, una vez al día, `pg_dump` de cada base y copia de los volúmenes de datos a un repositorio restic local. El operador lo pidió diario en vez de cada hora, para no cargar el portátil.
  - Cuando el servidor principal está alcanzable, copia a un rest-server de restic en el servidor principal en modo `--append-only`, desde el que se aplica la retención.
  - restic y rest-server corren como contenedores Quadlet.
- **Motivo:**
  - Un solo binario que cifra en origen y deduplica.
  - El servidor principal no necesita disco cifrado, porque solo recibe datos cifrados.
  - En modo append-only, un portátil comprometido no puede borrar la copia externa.
  - borg necesitaría borg instalado también en el servidor principal.
- **Pérdida aceptada:** lo hecho desde la última copia diaria, o desde el último contacto con el servidor principal si se pierde el portátil.
- **Aprobada por:** el operador, el 2026-11-02.
- **SPEC:** sección 4.11. Cierra la decisión abierta de backups de 7.2.

### R20. El cortafuegos sale de la fase 1

- **Decisión:** firewalld (D10) pasa a la fase 1b. Se hará cuando el operador lo decida, antes de la fase 5. Empieza con una auditoría de solo lectura de lo que escucha cada servidor, sigue con un ensayo en `vm` y se aplica en dos pasos, con una puerta de emergencia por la red local.
- **Motivo:**
  - Con R18, la fase 1 apenas toca el servidor principal.
  - Un error en el cortafuegos obliga a ir físicamente al servidor principal.
  - Todavía está pendiente comprobar cómo convive firewalld con Docker y NVIDIA.
- **Riesgo conocido mientras tanto:** Docker publica sus puertos en todas las interfaces y se salta ufw. Si vLLM se lanzó con `-p`, puede estar accesible desde la red de casa. La auditoría lo confirmará.
- **Aprobada por:** el operador, el 2026-11-02.

### R21. Escáner y actualizaciones automáticas, después de la fase 3

- **Decisión:** Trivy (escáner de vulnerabilidades) y Dependabot (PRs de actualización de las actions y de los paquetes de Python) se añaden después de la fase 3. Las actualizaciones de digests de imágenes se deciden más adelante, porque Dependabot no las cubre en plantillas Quadlet.
- **Aprobada por:** el operador («no es urgente»).

### R22. Convención de nombres y etiquetas

- **Decisión:** los contenedores, redes, volúmenes y secretos se nombran `<entorno>-<app>[-<pieza>]`. Las redes, `<entorno>-<consumidor>-<proveedor>-net`. Todos llevan las etiquetas `infra.env`, `infra.app`, `infra.component` e `infra.managed-by`. Detalle en SPEC 4.12.
- **Motivo:** el operador quiere saber de un vistazo de quién es cada objeto, para qué sirve y de qué entorno es. El nombre lo hace legible y las etiquetas permiten filtrar con `podman … --filter label=…`, sin herramientas nuevas. Es el mismo patrón que las etiquetas recomendadas de Kubernetes.
- **Comprobado:** `ContainerName=`, `NetworkName=`, `VolumeName=` y `Label=` existen en Quadlet 4.9. Sin los nombres explícitos, Podman antepone `systemd-`.
- **Aprobada por:** el operador, con el merge del PR #5 (2026-11-03).
- **SPEC:** sección 4.12.

## 2026-11-03

### R23. Ansible entra en el portátil por SSH a `127.0.0.1`

- **Decisión:**
  - El portátil es un servidor más del inventario de producción (`laptop`). Ansible entra por SSH, con el usuario del operador, y cambia a `svc_runner` con sudo, igual que en el servidor principal (D3).
  - sshd escucha **solo en `127.0.0.1`**, solo con clave y solo para el usuario del operador. Se configura a mano una vez (`docs/SETUP.md`, paso 9), porque Ansible lo necesita para entrar.
  - El contenedor de Ansible usa la red del host (`--network=host` en `ansible-navigator.yml`). En la red propia de Podman, `127.0.0.1` sería el propio contenedor.
- **Motivo:**
  - Ansible corre dentro de un contenedor (D2). Una conexión `local` actuaría dentro del contenedor, no en el portátil.
  - Así no se instala Ansible en el portátil y el portátil se trata igual que el resto.
  - sshd en loopback no abre nada hacia la red.
- **Coste:** el contenedor de Ansible ve los servicios del portátil que escuchan en `127.0.0.1`. Es nuestra imagen, lanzada por el operador.
- **Supuesto sin probar:** que con Podman 5 sin root y `--network=host` el contenedor llega al sshd de `127.0.0.1`. Lo comprueba el operador con `check` contra `laptop`.
- **Aprobada por:** el operador, el 2026-11-03.
- **SPEC:** sección 7.1.

### R24. `deploy.sh` pide siempre la contraseña de sudo

- **Decisión:** `deploy.sh plan` y `apply` pasan `--ask-become-pass` a Ansible. La contraseña se teclea en el terminal; si un playbook no la necesita, basta con pulsar Intro.
- **Por qué no repite el problema de R11:** la contraseña no viaja como variable de entorno ni como argumento, ni se escribe en un fichero. En `mode: stdout`, ansible-navigator 26.10.0 entrega a ansible-runner 2.4.3 la entrada estándar del terminal (`input_fd`), y este lanza el contenedor con `--interactive` (y `--tty` si la entrada y la salida son un terminal). La lee `ansible-playbook` dentro del contenedor y solo la guarda en memoria.
- **Contraseñas distintas por máquina:** Ansible pide una sola por ejecución. La del portátil y la del servidor principal no coinciden (confirmado por el operador el 2026-11-03), así que en producción se despliega siempre una máquina cada vez, con `--limit` (`docs/WORKFLOW.md`, paso 6).
- **Usuario:** el del operador, que ya está en `wheel` (Fedora) o `sudo` (Ubuntu). `svc_runner` no tiene sudo ni contraseña.
- **Aprobada por:** el operador, el 2026-11-03 («que la pida siempre»).
- **SPEC:** sección 7.1.

### R25. Exposición de servicios: `127.0.0.1` y `tailscale serve`

- **Decisión:** los contenedores publican solo en `127.0.0.1`. Lo que haya que alcanzar desde otra máquina (el primero, el rest-server del servidor principal) se expone con `tailscale serve --bg --tcp=<puerto> tcp://localhost:<puerto>`, aplicado por Ansible con sudo.
- **Motivo:**
  - Publicar en la IP de Tailscale puede fallar al arrancar si la interfaz aún no tiene dirección, y un servicio de usuario no puede esperar limpiamente a `tailscaled`, que es un servicio del sistema.
  - Una sola regla para todos los contenedores.
  - Según la [documentación de Tailscale](https://tailscale.com/docs/reference/tailscale-cli/serve), con `--bg` la configuración sobrevive a los reinicios.
- **Pendiente de comprobar en el servidor principal (Tailscale 1.104.4):** la documentación no dice si el modo `--tcp` necesita certificados HTTPS ni qué permisos pide.
- **Aprobada por:** el operador, el 2026-11-03. Cierra la decisión abierta de SPEC 7.2.
- **SPEC:** secciones 2, 4.4 y 4.8.

### R26. Retención solo en el repositorio local

- **Decisión:** la retención (borrar copias antiguas) es automática solo en el repositorio restic del portátil. En el servidor principal no se borra nada en la fase 1.
- **Motivo:** para borrar, restic necesita la clave del repositorio. Si la retención se hiciera desde el servidor principal, la clave viviría en una máquina que se trata como no fiable, que es justo lo que SPEC 4.11 evita. Con la deduplicación, la copia del servidor principal crece poco; se decide más adelante con el tamaño real.
- **Aprobada por:** el operador, el 2026-11-03.
- **SPEC:** sección 4.11. Cambia «la retención se aplica desde el servidor principal».

### R27. Imagen de PostgreSQL: `pgvector/pgvector:pg18`

- **Decisión:** el Postgres compartido usa la imagen del proyecto pgvector para PostgreSQL 18, fijada por digest. Es la única imagen de Postgres que se actualiza.
- **Motivo:** el operador quiere poder usar embeddings más adelante sin cambiar de imagen. La extensión no se carga hasta `CREATE EXTENSION vector`, así que sin usarla no cuesta nada.
- **Comprobado el 2026-11-03:** trae la misma versión de PostgreSQL que la imagen oficial (18.6), se reconstruyó tres días después que ella e incluye `linux/amd64` y `linux/arm64`. Base Debian 12, frente a Debian 13 de la oficial. En CI: PostgreSQL 18.6 y pgvector 0.8.7.
- **Datos:** PostgreSQL 18 guarda los datos en `/var/lib/postgresql/18/docker`; el volumen se monta en `/var/lib/postgresql`.
- **Aprobada por:** el operador, el 2026-11-03.
- **SPEC:** imagen en `playbooks/group_vars/all/images.yml`.

### R28. Retención: 7 diarias, 12 mensuales y 5 anuales

- **Decisión:** el repositorio local de restic guarda 7 copias diarias, 12 mensuales y 5 anuales (`restic forget --keep-daily 7 --keep-monthly 12 --keep-yearly 5`).
- **Motivo:** el esquema habitual de copias diarias, mensuales y anuales. Los 5 años cubren con margen los 4 años en que Hacienda puede revisar datos fiscales, por si Firefly guarda finanzas. `--keep-yearly 1` solo habría guardado la del año en curso.
- **Validación:** el CI crea copias con fechas inventadas (`restic backup --time`), aplica la retención y comprueba que quedan las esperadas (PR 3/4).
- **Ampliada (2026-12-31):** se guardan también todas las copias de los últimos 7 días (`--keep-within 7d`), contados desde la más nueva de cada motivo. Con una por día, una segunda copia `pre-upgrade` borraba la buena de ese mismo día, como al actualizar dos instancias a la vez. Cuesta poco disco, porque restic no repite lo que ya tiene. Aprobada por el operador, el 2026-12-31.
- **Aprobada por:** el operador, el 2026-11-03.
- **SPEC:** sección 4.11.

### R29. `deploy.sh secrets` pide también la contraseña de sudo

- **Decisión:** para instalar los secretos en una máquina hace falta convertirse en `svc_runner`, y eso pide sudo. `deploy.sh secrets` pide la contraseña maestra de KeePassXC y después la de sudo, y las pasa las dos por la entrada estándar del contenedor de Ansible. Dentro, `ansible-playbook --become-password-file scripts/become-password.sh` lee la de sudo, sin que aparezca nunca como argumento ni en un fichero.
- **Motivo:** con `podman run -i` no hay terminal dentro del contenedor, así que `--ask-become-pass` no podría preguntar. ansible-core ejecuta un `--become-password-file` que sea ejecutable y usa lo que imprime (comprobado en el código de ansible-core 2.21.5 y, de nuevo, en el de 2.22.1).
- **Riesgo, el mismo que acepta SPEC 4.5:** dentro del contenedor, la contraseña de sudo queda como variable de entorno solo de ese proceso, igual que la maestra.
- **Una máquina cada vez** (`--limit`), porque las contraseñas de sudo son distintas (R24).
- **Propuesta en:** PR 2/4 de la fase 1.
- **SPEC:** sección 4.5.

### R30. Postgres sin red hasta que tenga consumidores

- **Decisión:** mientras una instancia no tenga consumidores, su contenedor va con `Network=none`. En la fase 2 cada consumidor trae su red aislada (D9) y la instancia se une a ella.
- **Motivo:** en la fase 1 nadie se conecta a Postgres por red; los backups usan `podman exec`. Sin red no publica puertos ni puede salir a ningún sitio.
- **Propuesta en:** PR 2/4 de la fase 1.
- **SPEC:** sección 4.4.

### R31. La firma se configura solo en este repo

- **Corrección:** `SIGNING.md` decía `git config --global` para la firma. Con eso, todos los repos del operador firmaban sus commits y pedían KeePassXC abierto. Ahora todo se configura solo en este repo, y la guía explica cómo deshacer lo global.
- **Por qué basta:** `deploy.sh` verifica los tags con su propia configuración (`-c gpg.ssh.program=ssh-keygen -c gpg.ssh.allowedSignersFile=…`), sin depender de la de git.
- **Detectado por:** el operador, el 2026-11-03.

### R32. `deploy.sh secrets` monta el agente SSH en la misma ruta

- **Corrección:** `deploy.sh secrets` montaba el socket del agente en `/run/ssh-agent.sock`. Si `~/.ssh/config` fija `IdentityAgent` con la ruta del portátil, ssh no encontraba el agente dentro del contenedor y fallaba con `Permission denied (publickey)`. En la fase 0 no se vio porque `secrets` aún no se conectaba a ninguna máquina. Ahora se monta en la misma ruta que en el portátil, como hace ansible-navigator (ansible-runner 2.4.3), y también `/etc/ssh/ssh_known_hosts` si existe.
- **Detectado por:** el operador, el 2026-11-03, con `deploy.sh secrets --env dev --limit vm`.

### R33. Estándar de PostgreSQL del operador

- **Decisión:** las instancias y las bases de las aplicaciones siguen el estándar que el operador ya usaba en `personal-data-platform` (sus ADR 0003 y 0004), adaptado a esta plataforma. Detalle en [`POSTGRES.md`](POSTGRES.md).
- **Un solo modelo por aplicación:** base `<app>` cuyo dueño es `<app>_owner`; tres grupos sin LOGIN (`_owner`, `_writer` y `_reader`); usuarios LOGIN a demanda, cada uno en un grupo; esquema `<app>` con `vector`, sin `public`; solo conectan sus roles y `backup`. Sin grupo `_migrate`.
- **Cambia D8**, de «una base y un rol por aplicación» a «una base y tres grupos por aplicación, con usuarios a demanda». Lo aprobó el operador.
- **Del estándar anterior no se mantienen:** la red compartida `postgres-net` (sigue D9: una red aislada por consumidor), los ficheros de contraseñas (`.pass`, `.pgpass`), sustituidos por KeePassXC y secretos de Podman (D7), y el puerto publicado en el host.
- **Aprobada por:** el operador, el 2026-11-03.
- **SPEC:** D8, sección 4.4 y [`POSTGRES.md`](POSTGRES.md).

### R34. Parámetros fijos de cada instancia

- **Decisión:** superusuario `laperl` (configurable), `POSTGRES_DB=postgres`, `UTF8`, locale `builtin` `C.UTF-8`, zona horaria `UTC`, checksums de datos y `scram-sha-256`. Iguales en todas las instancias.
- **Motivo:** el operador pide que nunca den problemas con ningún idioma ni emoji, que el orden de los textos no cambie al actualizar el sistema base y que las migraciones futuras sean predecibles. El proveedor `builtin` (desde PostgreSQL 17) no depende de glibc ni de ICU. UTC con `timestamptz` es lo estándar para las fechas.
- **`pg-main` se recrea** con estos parámetros mientras está vacía: solo se fijan al crear la base por primera vez.
- **Por comprobar en el CI:** que la imagen admite el proveedor `builtin` y que los checksums quedan activados.
- **Aprobada por:** el operador, el 2026-11-03.

### R35. Quién crea las tablas

- **Decisión:**
  - en las aplicaciones propias, un usuario de migraciones en `_owner` y otro de uso diario en `_writer`;
  - en las de terceros que migran solas (por ejemplo Firefly), un único usuario en `_owner`;
  - los cambios a mano los hace el superusuario con `SET ROLE <app>_owner`;
  - a los usuarios de `_owner` se les fija `ALTER ROLE … SET role = <app>_owner`, para que lo que creen quede a nombre del grupo.
- **Motivo:** el dueño de un objeto es quien lo crea, y los privilegios por defecto solo se aplican a lo que crea `_owner`. Separar el usuario de migraciones del de uso diario es la práctica recomendada. Dar `_owner` solo durante la instalación y quitarlo después es frágil: si se olvida quitarlo, sobran permisos; si no se da al actualizar, la actualización falla.
- **Por comprobar en el CI:** `ALTER ROLE … SET role`.
- **Aprobada por:** el operador, el 2026-11-03.

### R36. `_reader` no puede modificar datos de ninguna forma

- **Decisión:** `_reader` solo tiene acceso al esquema y `SELECT` sobre las tablas. Sin permiso de ejecución sobre las funciones de la aplicación ni sobre las secuencias. Si hiciera falta una función concreta, se concede a mano.
- **Motivo:** el estándar anterior daba `EXECUTE` a `_reader`, y una función `SECURITY DEFINER` le habría permitido modificar datos. El operador lo prohíbe.
- **Comprobación:** el CI verifica que `_reader` no puede insertar, modificar, borrar ni ejecutar una función que escribe.
- **Aprobada por:** el operador, el 2026-11-03.

### R37. pgAdmin como aplicación de la plataforma

- **Decisión:**
  - pgAdmin 4 es una aplicación más de `svc_runner`, desplegada con Ansible en la fase 2;
  - tiene su propia red aislada hacia la instancia y publica solo en `127.0.0.1` del portátil;
  - su contraseña de entrada está en KeePassXC;
  - el superusuario solo puede entrar por TCP desde la subred de pgAdmin, con `scram-sha-256`.
- **Motivo:** el operador administra con pgAdmin. El que tiene en su propio Podman no puede llegar a las redes de `svc_runner`, y Postgres no publica puertos (4.4).
- **Servicio nuevo** (SPEC 8): aprobado por el operador el 2026-11-03.

### R38. Los datos del operador viven fuera de este repo

- **Decisión:** el código (roles, plantillas, playbooks, CI y documentación) sigue en este repo, en GitHub. Los **datos** (inventario, bases, usuarios y configuración de cada aplicación) pasan a un **repo git solo en el portátil**, en el disco cifrado, sin GitHub, con todos sus commits firmados. Su copia de seguridad la hacen los backups de restic (local y servidor principal, cifrados). Detalle en SPEC 4.13.
- **Motivo:** el operador no quiere que GitHub sepa qué aplicaciones usa ni cómo se llaman sus bases y usuarios. Un repo privado puede acabar visible: en 2022 se robaron repos privados de decenas de organizaciones con tokens de OAuth robados. Separar código y datos es como lo hacen quienes publican sus repos de Ansible. Así este repo es publicable y los datos nunca salen de las máquinas del operador.
- **Se mantiene el control:** en `prod`, `deploy.sh` exige el tag firmado del código y además que el último commit del repo de datos esté firmado por una clave de confianza y sin cambios pendientes.
- **Coste:** los cambios de datos no pasan por el CI de GitHub; se comprueban con `deploy.sh plan`. Claude no ve el repo de datos: cada PR dice qué hay que añadir en él.
- **Descartado:** dejar los datos en este repo privado (quedarían en GitHub) y guardarlos en una carpeta sin git (sin firma, `deploy.sh` desplegaría datos sin aprobar).
- **Aprobada por:** el operador, el 2026-11-03.

### R39. Un solo repo de infraestructura para todas las aplicaciones

- **Decisión:** el despliegue de todas las aplicaciones vive en este repo (código) y en el de datos. Las aplicaciones propias tienen su repo, construyen su imagen y la publican en GHCR (SPEC 5.5); aquí solo se apunta su digest.
- **Motivo:** es lo estándar para una persona. Cada aplicación añade unas pocas plantillas y unas líneas de datos, y tener un solo sitio para `plan`, tag y `apply` simplifica. Si muchas aplicaciones se parecen, se creará un rol genérico «aplicación en contenedor».
- **Aprobada por:** el operador, el 2026-11-03.

### R40. Cómo lee `deploy.sh` el repo de datos

- **Decisión** (implementa R38 en la fase 1c):
  - El repo de datos está en `~/infra-podman-data`, en el volumen cifrado. Es un repo solo para este proyecto: la carpeta `ansible/` puede tener otros.
  - Su ruta es la línea `data_repo` de `~/.config/infra-podman/deploy.conf`, y la usan DEV y producción: el inventario de DEV también son datos.
  - Tiene que ser la raíz de su propio repo git, con al menos un commit, y ni el repo de código puede estar dentro del de datos ni al revés.
  - En DEV acepta datos sin commit (el registro lo marca con `+dirty`), para probar antes de firmar. En producción, sin cambios y con el último commit firmado, comprobado con `git verify-commit` contra el mismo `allowed_signers` que los tags y con `ssh-keygen` forzado.
  - `allowed_signers` no puede apuntar a un fichero de ninguno de los dos repos (R4).
  - El registro de despliegues gana una columna, el commit del repo de datos, entre el tag y los hosts (SPEC 4.10). Las líneas anteriores se quedan con siete columnas.
  - El repo de código guarda `inventory.example/`, con nombres inventados y comentado, para el CI y como plantilla.
- **Cómo llega el inventario al contenedor de Ansible:** en `plan` y `apply`, ansible-runner 2.4.3 monta él solo la carpeta del fichero que se pasa con `-i`, en la misma ruta (`_handle_ansible_cmd_options_bind_mounts`). Comprobado en su código y con ansible-navigator 26.10.0 y un `podman` falso. Ese montaje no es de solo lectura; Ansible no escribe en el inventario. En `secrets` se monta en solo lectura.
- **Motivo:** el inventario no debe estar en GitHub (R38) y producción solo debe recibir datos aprobados con la firma del operador.
- **Propuesta en:** PR de la fase 1c.

### R41. Superusuario como dato, y sin `public` ni `vector` en la base `postgres`

- **Decisión** (fase 1d):
  - **El superusuario de cada instancia se declara en el repo de datos** (`superuser:` en `postgres_instances`), sin valor por defecto en el código. Cambia lo que decían R34 y `POSTGRES.md` («`laperl`, configurable»): un nombre de usuario real no va en el código (R38). El operador usa `laperl`. No existe ningún rol `postgres`.
  - **Sin esquema `public`** en la base `postgres` ni en `template1`. Así toda base nueva nace sin él, como ya pedía `POSTGRES.md` para las de las aplicaciones.
  - **Sin extensión `vector` en la base `postgres`**: allí solo entran el superusuario y `backup`, así que no sirve. Cada aplicación la tiene en su propio esquema (fase 2).
  - **Healthcheck por el socket**, comprobando que el servidor definitivo escucha (`listen_addresses` no vacío). Por TCP, cada comprobación quedaba rechazada por `pg_hba.conf` y apuntada como `FATAL` en el log cada 30 segundos.
  - **Ansible no recrea nunca una instancia.** Lee en cada `apply` cómo se creó y, si no coincide con R34, se para con un mensaje que remite a `SETUP.md`, paso 15. Recrear es un paso manual del operador, porque borra datos (D11).
- **Por qué `backup` sigue sin contraseña** (pregunta del operador): solo entra por el socket de dentro del contenedor, y para llegar ahí hay que ser `svc_runner`. Quien puede eso ya lee los ficheros del volumen y la contraseña del superusuario, que Podman guarda sin cifrar (SPEC 4.5). Una contraseña no protegería nada más. Por TCP está rechazado, y el CI lo comprueba.
- **Aprobada por:** el operador, el 2026-11-03.

## 2026-11-04

### R42. Nombre de la instalación, obligatorio, y grupo de KeePassXC

- **Decisión:**
  - Cada instalación de la plataforma tiene un nombre propio, `infra_site`, en `group_vars/all.yml` de su repo de datos: `laperl` para la del operador y, por ejemplo, el de un cliente para la suya. Obligatorio, igual en dev y prod, minúsculas, números y guiones.
  - **El grupo de KeePassXC es ese nombre:** `laperl/<secreto>`. Se acaba el `Infra_Podman` fijo en el código. El lookup lo toma del inventario; sin él, no lee nada, y `playbooks/secrets.yml` se para al empezar.
  - **Sin ambigüedad:** antes de leer, el lookup lista el grupo (`keepassxc-cli ls`) y se para si la entrada no existe o si hay dos con el mismo título. KeePassXC permite títulos repetidos, y entonces no estaba claro cuál se usaba.
  - **Se aplaza, con su disparador en el ROADMAP:** gestionar varias instalaciones desde el portátil (cuando llegue el primer cliente) y alojar backups de clientes en el servidor principal (1e2 o después).
- **Motivo:** el operador quiere gestionar en el futuro su infraestructura y la de clientes, con secretos y backups separados por nombre, sin duplicados y sin depender de que no haya errores humanos. Ahora es buen momento: en las máquinas no cambia nada, porque los secretos de Podman no llevan el grupo en su nombre.
- **Corrección incluida:** `secrets.yml` empieza con una parte en `localhost` (comprueba `infra_site` y `--rotate` y lee los secretos de prueba). Con `--limit <máquina>`, que es como se usa siempre desde R24, Ansible se la saltaba sin avisar: «skipping: no hosts matched». `deploy.sh secrets` añade ahora `localhost` al `--limit`. Detectado por el operador en DEV el 2026-11-04.
- **Comprobado:** pruebas unitarias con un `keepassxc-cli` falso; en el sandbox, con `keepassxc-cli` 2.7.6 real y una base con dos entradas de título repetido, creada con pykeepass porque `keepassxc-cli add` no permite crearlas: `ls` lista el título dos veces y el lookup se para. En el CI, `tests/ee` con la 2.8.0 de la imagen.

### R43. Backups locales (fase 1e1)

- **Decisión:**
  - **La fase 1e se divide en dos PR:** 1e1, copias locales; 1e2, copia al servidor principal. El servidor principal tiene sus propios riesgos: disco al 97 %, otra contraseña de sudo y `tailscale serve --tcp` sin comprobar.
  - **Un contenedor Quadlet de un solo uso** (`<entorno>-backup`, `Type=oneshot`), arrancado solo por `<entorno>-backup.timer` a las 13:00, con `Persistent=true`. Así se cumple D1 también para los backups. Ni un `apply` ni el arranque de la máquina lanzan una copia: `quadlet_deploy` gana `quadlet_deploy_start: false` para no arrancarlo ni reiniciarlo.
  - **Separación de permisos:** los volcados los hace el servicio en el host (`ExecStartPre`), con `podman exec` y el rol `backup`. El contenedor de restic no tiene red y solo ve la carpeta temporal, sus scripts y el repositorio; no puede llegar a Postgres. Al terminar, `ExecStopPost` borra los volcados sin cifrar.
  - **Una copia por cosa**, etiquetada `site` (el nombre de la instalación, R42), `env`, `app`, `type` y `reason`. La retención 7/12/5 se agrupa también por etiquetas. Sin eso, la copia diaria del mismo día sustituía a la hecha antes de un cambio de imagen, que es justo la que permite volver atrás. Lo destapó el CI.
  - **Repo de datos:** `deploy.sh` deja tras cada ejecución correcta una copia (`git bundle`, de git) en `/var/lib/infra-podman/data-repo`, legible solo por el operador y `svc_runner`. El servicio de backup no puede leer la carpeta del operador, y `SECURE_vc` puede no estar montado a esa hora. Esa copia queda fuera de VeraCrypt, protegida por el LUKS del portátil; solo contiene el inventario, sin secretos. Aprobado por el operador.
  - **Aviso:** `<entorno>-backup.status` en `/var/lib/infra-podman/backup-status` (fechas y un mensaje en español, nunca datos). Un temporizador en la sesión del operador lo lee cada hora y muestra una notificación de escritorio (`notify-send`, ya presente en Sway) si la última copia falló o tiene más de 36 horas. Se instala en la cuenta del operador; `SETUP.md`, paso 17, dice cómo quitarlo. Todo queda en journald.
  - **Antes de cambiar la imagen de Postgres**, el rol `postgres` lanza el backup (`reason=pre-upgrade`) y espera; si falla, no cambia la imagen (D11).
  - **Restauración con `--exclude-xattr '*'`:** restic guarda los atributos extendidos de las carpetas y, si el destino no los admite, termina con error aunque restaure los ficheros.
  - **Sin copia de volúmenes de aplicaciones todavía:** no hay ninguno y, en Fedora, montar el volumen de otro contenedor choca con SELinux. Pasa a la fase 2 (ROADMAP).
- **Comprobado en `lifecycle`** (Ubuntu 24.04, Podman 4.9.3): copia, restauración de una base con los mismos datos, roles sin contraseñas, repo de datos clonable, fallo con mensaje, retención R28 con 37 copias de fechas inventadas (quedan las 20 esperadas), copia antes del cambio de imagen que sobrevive a la diaria, segundo `apply` con cero cambios y la clave nunca en los logs ni en el journal.
- **Aprobada por:** el operador, el 2026-11-04.

### R44. Copia de los backups al servidor principal (fase 1e2)

- **Decisión:**
  - **Servidor:** rest-server 0.14.0 de restic en el servidor principal, como contenedor Quadlet `<entorno>-backup-server` (D1), con su volumen `<entorno>-backup-server-data`. Opciones `--append-only` (se puede añadir, nunca borrar ni cambiar), `--private-repos` y `--max-size`. Solo en `127.0.0.1:18000`, expuesto con `tailscale serve --bg --tcp=18000` (R25). Ansible añade solo ese puerto y nunca toca ni reinicia el resto de la configuración de `tailscale serve`.
  - **Con usuario y contraseña:** el usuario es el nombre de la instalación (`infra_site`), y con `--private-repos` solo entra en su carpeta. Sin contraseña, cualquier equipo de Tailscale (el móvil, la VM DEV o, en la fase 5, los agentes) podría descargarse las copias cifradas o subir basura hasta el tope. La contraseña es `<instalación>/backup-server-password` en KeePassXC; en el servidor principal solo se guarda su hash (bcrypt), que genera el `htpasswd` de la propia imagen. Un `apply` comprueba que el hash corresponde al secreto, de modo que un `--rotate` se aplica solo.
  - **Para recuperar los datos basta la clave de restic:** si el servidor falla o se pierde su contraseña, las copias se leen directamente del volumen en el servidor principal (`SETUP.md`, paso 18). Probado en `lifecycle`.
  - **Carpeta del repositorio:** `<instalación>/<entorno>-<máquina>`, por ejemplo `laperl/prod-laptop`. El ROADMAP proponía `laperl/prod/laptop`, pero rest-server solo admite dos niveles de carpeta (`MaxFolderDepth = 2` en su código): con tres, crear el repositorio da `404`. Lo destapó el CI. Misma clave que el repositorio local (`backup-restic-password`), aprobado por el operador: una entrada menos y la misma protección, porque las dos viven en el mismo `.kdbx`.
  - **Tope de 30 GB**, aviso al 80 %. El repositorio local ocupaba 23 kB el 2026-11-05 y el servidor principal tenía 146 GB libres. Se cambia en el repo de datos (`backup_server_max_size_gb`), y lo leen el servidor y el portátil.
  - **Copia:** un segundo contenedor de un solo uso en el portátil, `<entorno>-backup-copy`, cada hora (minuto 30) con `restic copy`. Solo ve el repositorio local cifrado (en solo lectura), sus scripts, una carpeta para su resultado y las dos claves. El contenedor de la 1e1 sigue sin red. La primera vez crea el repositorio del servidor con los mismos parámetros que el local (`--copy-chunker-params`), para que la deduplicación funcione.
  - **SELinux:** el repositorio local está marcado como privado del contenedor de backup (`:Z`). El de copia lo monta sin volver a marcarlo y sin etiqueta propia (`SecurityLabelDisable=true`), como la orden manual de `SETUP.md` 17.5. Sigue sin root, de solo lectura y sin capacidades. **Por comprobar en el portátil.**
  - **Si el servidor no responde,** la copia termina sin error (código 75) y lo vuelve a intentar a la hora siguiente.
  - **Avisos** (el mismo aviso de escritorio de la 1e1): si una copia falla; si pasan más de 7 días sin una copia correcta en el servidor; y si el servidor pasa del 80 % de su tope. Cada mensaje dice en español qué ha pasado y qué hacer.
  - **DEV y CI no tienen Tailscale:** cliente y servidor en la misma máquina; la copia comparte la red del servidor (`Network=container:<entorno>-backup-server`). La VM DEV no usa el servidor principal aunque pudiera llegar a él a través del portátil: no toca nada de producción (R2, R17).
  - **Secretos para dos grupos:** `group:` de `infra_secrets` acepta una lista, porque la contraseña del servidor la necesitan las dos puntas (`[backup_clients, backup_servers]`).
  - **Backups de clientes, más adelante (ROADMAP):** un rest-server aparte por instalación, con su contenedor, su volumen, su puerto y su tope. Nada de este diseño lo impide.
- **Comprobado en `lifecycle`** (Ubuntu 24.04, Podman 4.9.3), con cliente y servidor en el mismo runner: servidor solo en `127.0.0.1`, sin acceso sin contraseña ni con una equivocada, sin acceso a la carpeta de otra instalación y con solo el hash guardado; copia, copia sin cambios, copia de un backup nuevo, borrado rechazado por el servidor, servidor que no responde (sin error), servidor lleno (fallo con mensaje), restauración desde el volumen del servidor sin pasar por él, segundo `apply` con cero cambios y ninguna contraseña en los logs ni en el journal. Los mensajes y avisos, con pruebas propias (`tests/backup/run.sh`).
- **Comprobado en el servidor principal** (Tailscale 1.104.4, `v0.5.0`, 2026-11-05): `tailscale serve --tcp` funciona sin pedir nada más; el puerto 18000 queda solo dentro de la red de Tailscale y la página que ya había no cambia. El segundo `apply backup-server` da `changed=0`, así que Ansible lee bien `tailscale serve status --json`.
- **Aprobada por:** el operador, el 2026-11-05.

## 2026-11-07

### R45. Redes internas por consumidor, subred elegida por Podman y contraseñas desde el secreto (fase 2)

- **Decisión:**
  - **Red de cada consumidor interna** (`Internal=true`) además de aislada (`isolate=true`, D9): ni el consumidor ni Postgres tienen salida a internet, a la red de casa o al host. Comprobado con Podman 4.9.3 sin root: un contenedor de una red interna no tiene ruta de salida, pero sí resuelve por nombre a los de su red; otro consumidor no ve a Postgres por la red ajena ni resuelve sus contenedores, y Postgres no reenvía paquetes de una red a otra (`ip_forward` a 0).
  - **Sin DNS hacia fuera:** cada red lleva `DNS=127.0.0.1`. En Podman 4.9 el DNS de una red interna reenvía al host lo que no es un contenedor; lo destapó `lifecycle` ([`COMPATIBILITY.md`](COMPATIBILITY.md)).
  - **Sin subred fija.** La elige Podman al crear la red, sin solaparse con sus otras redes, y Ansible la lee (`podman network ls`) para escribir `pg_hba.conf`. Una red que aún no existe no tiene línea: sus usuarios quedan rechazados. Cambia la sección 4.4, que pedía una subred fija en cada `.network`: el operador no quiere un inventario de direcciones a mano.
  - **Contraseña de cada usuario desde su secreto de Podman,** en cada `apply`. Ansible calcula el SCRAM-SHA-256 en el servidor y envía solo eso: según la documentación de PostgreSQL, una contraseña ya cifrada se guarda tal cual, y una en claro podría acabar en su log. Si ya coincide, no envía nada. Por eso la rotación de estos usuarios es: secreto, `apply`, reiniciar el consumidor (SPEC 4.5).
  - **Altas, cambios y bajas** por el fichero: lo que se quita se borra, con las salvaguardas de [`POSTGRES.md`](POSTGRES.md), sección 7 (aprobadas por el operador el 2026-11-07).
- **Vuelta atrás:** el código de la fase 1 no conoce las bases; con él, Postgres vuelve a `Network=none` y conserva los datos. Probado en `lifecycle`.
- **Aprobada por:** el operador, el 2026-11-07.
- **SPEC:** 4.4, 4.5 y [`POSTGRES.md`](POSTGRES.md).

### R46. Límites de recursos en todos los contenedores, como variables

- **Decisión:** todo contenedor lleva tope de memoria, de procesador y de procesos, como variables con valor por defecto que se cambian en el inventario. Se mantiene `PodmanArgs=--memory … --cpus …` (fase 0, [`COMPATIBILITY.md`](COMPATIBILITY.md)), no `MemoryMax=` en `[Service]`.
- **Motivo:** el operador lo pide como requisito general. `MemoryMax=` también funcionaría, pero limita el servicio entero: Quadlet arranca los contenedores con `--cgroups=split`, que separa `conmon` y la aplicación en dos grupos dentro del del servicio (documentación de Podman 4.9.3). `--memory` limita solo la aplicación, se ve en `podman inspect` y, si se pasa, Podman lo anota (`OOMKilled`), lo que se puede probar. Podman ya pone 2048 procesos por defecto cuando el sistema lo permite; en el portátil, `svc_runner` tiene los controladores `cpu`, `io`, `memory` y `pids` (comprobado por el operador el 2026-11-07).
- **Aprobada por:** el operador, el 2026-11-07.
- **SPEC:** 4.14.

### R47. Un lanzador en el menú para cada aplicación de escritorio

- **Decisión:** cada aplicación que el operador abre desde el escritorio (Firefly, pgAdmin y las que lleguen) tiene un `.desktop` que Ansible instala en su cuenta, en `~/.local/share/applications`. El menú del portátil es rofi en modo `drun`, que lee esa carpeta.
- **Aprobada por:** el operador, el 2026-11-07. Se implementa con Firefly.
- **SPEC:** 4.14.

### R48. Toda aplicación admite varias instancias

- **Decisión:** cualquier aplicación (Firefly, pgAdmin y las que lleguen) se despliega por instancias, aunque haya una sola, como ya hace Postgres (D8). Cada rol recibe una lista (`<app>_instances`) y el playbook lo aplica una vez por instancia. Cada instancia tiene su nombre (`^[a-z0-9]{1,14}$`), su puerto, su imagen, su red con su subred, su volumen, sus secretos y su lanzador. Nada se comparte entre instancias. **En Postgres, cada instancia tiene su propia base de datos, con un único esquema del mismo nombre; nunca dos instancias en la misma base**, aunque varias aplicaciones e instancias compartan la misma Postgres. Puertos desde el 18100, elegidos por el operador. Detalle en [`services/README.md`](services/README.md).
- **Motivo:** lo pide el operador como regla general, para tener instancias de uso, canary y test. Es el patrón de `postgres_instances` y el de los roles de sistema de Podman (`linux-system-roles.podman`, lista `podman_quadlet_specs`). La base por instancia, y no el esquema compartido, la eligió el operador: aísla más y cada instancia se copia y restaura sola.
- **Aprobada por:** el operador, el 2026-11-08. Firefly es la primera aplicación que la cumple (PR 3 de la fase 2).
- **SPEC:** 4.12.

### R49. Cada aplicación tiene un nombre corto en lo que se crea

- **Decisión:** lo que una aplicación crea en la máquina (contenedores, volúmenes, bases, usuarios, redes, secretos, etiquetas) lleva su **nombre corto**, no el entero. Firefly III es **`ff`**: la instancia `laptop` es `prod-ff-laptop`, su base `ff_laptop`, su red `prod-ff-laptop-pg-<postgres>-net` y su clave `ff-laptop-app-key`. En el código y el inventario la aplicación conserva su nombre entero (`roles/firefly`, `firefly_hosts`, `firefly_instances`, `firefly_image`), para que se sepa qué es. El nombre corto vive en una sola variable del rol (`firefly_short`), no en el inventario. El operador solo escribe la instancia, y el código rechaza guiones en ella: un nombre entero no puede acabar duplicado (`prod-ff-prod-ff-laptop`).
- **Motivo:** lo pide el operador (nombres como `prod-ff-laptop`). La tabla de nombres cortos está en [`NAMING.md`](NAMING.md), apartado 2.
- **Aprobada por:** el operador, el 2026-11-11.
- **SPEC:** 4.12.

### R50. Una sola regla de nombres

- **Decisión:**
  - **Un identificador por instancia**, `<corto>-<instancia>` (`ff-laptop`). Todo lo suyo cuelga de él con `-`: contenedor `prod-ff-laptop`, red `prod-ff-laptop-pg-<postgres>-net` (el `consumer:` de Postgres es ese identificador) y secretos `ff-laptop-app-key` y `ff-laptop-db-password`.
  - **Solo dentro de Postgres** el `-` pasa a `_`: base, esquema y usuario `ff_laptop`, porque Postgres no admite `-` en un nombre sin comillas. Fuera, la regla de los nombres DNS (RFC 1123): minúsculas, cifras y `-`.
  - **La contraseña de cualquier usuario de base** es `<usuario>-db-password` con `-` en lugar de `_`. Sustituye a `pg-<instancia>-<usuario>-password`. Un nombre de usuario no se repite en dos instancias de Postgres de una máquina; si se repite, el `apply` se para.
  - `test_dummy` pasa a `test-dummy`.
  - **El entorno** va delante de todo lo que corre en las máquinas (`prod-…`), y nunca en los títulos de KeePassXC: allí lo separa el fichero (`infra-dev.kdbx`, `infra-pro.kdbx`).
- **Motivo:** el operador veía los nombres incoherentes: `ffdevlaptop`, `ff_devlaptop` y `ff-devlaptop` para lo mismo, y secretos de una aplicación repartidos. El entorno se mantiene en las máquinas para que un error entre dev y prod se vea.
- **Aprobada por:** el operador, el 2026-11-11. Corrige R49 en el consumidor y en el nombre de las contraseñas.
- **SPEC:** 4.5, 4.12.

## 2026-11-12

### R51. Endurecimiento en todo contenedor, con excepción aprobada

- **Decisión:** todo contenedor lleva `NoNewPrivileges=true` y `DropCapability=all` (más las capacidades imprescindibles con `AddCapability=`), y ninguno usa la red del host (`Network=host`). Es la regla general, no solo la de los agentes (SPEC 4.9). Una plantilla puede saltarse una de las tres solo por un motivo de peso y **preguntando antes al operador**: la excepción se escribe en la propia plantilla, como comentario `# policy-exception: <regla> (R<número>)`, con la decisión de este fichero que la aprueba. Las reglas se llaman `no-new-privileges`, `drop-capability` y `host-network`. El job `lint` rechaza la plantilla que incumple una regla sin esa línea, o que cita una decisión que no existe (`scripts/quadlet_policy.py`).
- **Motivo:** lo pide el operador. Los cinco contenedores ya cumplían las tres; al ser regla del CI, una aplicación nueva no puede olvidarlas. La excepción queda a la vista en la plantilla y en la copia de `tests/quadlet/golden`, y no depende de la memoria de nadie.
- **Aprobada por:** el operador, el 2026-11-12.
- **SPEC:** 4.14, 8.

### R52. El nombre corto de una aplicación, de 2 a 8 letras

- **Decisión:** el nombre corto de una aplicación nueva tiene de 2 a 8 letras (antes, de 2 a 6), y es su nombre real cuando cabe: `rotki`, `litellm`, `openclaw`. `pg` y `ff` no cambian.
- **Motivo:** con 6 letras, `litellm` y `openclaw` obligaban a inventar una abreviatura, lo contrario de un nombre intuitivo y descriptivo. Corrige R49 solo en la longitud.
- **Aprobada por:** el operador, el 2026-11-12.
- **SPEC:** 4.12 ([`NAMING.md`](NAMING.md), apartado 2).

### R53. Subfase 2b: contrato de aplicaciones

- **Decisión:** entre Firefly y pgAdmin se añade la subfase 2b. Reúne lo común para añadir aplicaciones sin copiar código de otra: guardarraíles en el CI, piezas comunes de los roles, perfiles de base de datos y de red, lista de puertos, copias por aplicación, retirar y purgar, y una skill que guía el alta. No cambia nada de lo ya desplegado. pgAdmin pasa a ser una aplicación más, que se añade después con esa skill.
- **Motivo:** el operador quiere instalar más aplicaciones, distintas entre sí (con y sin Postgres, con y sin red), y que operar la plataforma siga siendo sencillo. Firefly era el único molde. `CLAUDE.md` obliga a trabajar por fases de la SPEC, y este trabajo no estaba en ninguna.
- **Aprobada por:** el operador, el 2026-11-12.
- **SPEC:** 6.

### R54. Repo de código público, con licencia y sin datos del operador

- **Decisión:** el repo de código es público desde el 2026-11-13, con licencia GPL-3.0-or-later. El repo de datos y las imágenes de GHCR siguen privados. Desde ahora nada en el repo identifica al operador ni a sus máquinas: sin marcas ni modelos de equipos, sin nombres reales de máquinas, sin rutas personales y sin direcciones. La documentación usa `laptop`, `servidor` y `vm` y la ruta de ejemplo `~/infra-podman-data`. El historial anterior no se reescribe: cuando la plataforma esté lista, el operador abrirá un repo nuevo, copia de este sin historial.
- **Motivo:** en un repo público, GitHub Actions no consume minutos y permite proteger `main` en una cuenta gratuita. El código no lleva secretos (escaneo del historial completo el 2026-11-13, sin hallazgos) y la seguridad no depende de ocultarlo, pero los datos del operador y de sus equipos solo sirven a un atacante. Reescribir el historial rompería los tags firmados y no borraría las ramas de los PRs, que GitHub conserva.
- **Sustituye a:** D12 en lo que decía de «repos privados».
- **Aprobada por:** el operador, el 2026-11-14.
- **SPEC:** 2, 3 (D12), 5.2 y 5.4.

### R55. La entrada de una aplicación: una lista de dirección y puerto que escribe el operador

- **Decisión:** cada instancia declara por dónde se entra a ella en `inbound.publish`, una lista con el formato de Podman y Docker: `<dirección>:<puerto>:<puerto interno>`, los tres obligatorios. Va tal cual a `PublishPort=`. La dirección la decide el operador: ya no está fijada a `127.0.0.1`. Desaparece `port:`. Lo único que se comprueba es el formato y que dos instancias de una máquina no repitan dirección y puerto.
- **Motivo:** el operador quiere un formato estándar, sin nombres propios ni listas de direcciones permitidas, y poder publicar en otra dirección de la máquina cuando lo decida. Una sola forma de escribirlo para todas las aplicaciones, con uno o con varios puertos.
- **Lo que se pierde, a sabiendas:** antes un error en el inventario no podía abrir una aplicación a la red de casa (R25). Ahora `0.0.0.0` o la IP de la red local se aceptan: es responsabilidad del operador. El CI solo exige que la dirección y el puerto estén escritos.
- **Sigue valiendo de R25:** `tailscale serve` es la forma recomendada de llegar desde otra máquina, y el motivo: publicar en la IP de Tailscale puede fallar al arrancar si la interfaz aún no tiene dirección.
- **Sustituye a:** R25 en lo que decía de «solo en `127.0.0.1`».
- **También el servidor de copias:** `backup_server_inbound`, con `publish` y `tailscale_serve` (una lista de puertos). `tailscale serve` es una pieza común, el rol `tailscale_serve`. Desaparecen `backup_server_port` y `backup_server_tailscale`.
- **Aprobada por:** el operador, el 2026-11-14.
- **SPEC:** 2 y 4.4.

### R56. El contrato de una aplicación: base propia, proveedores y salida

- **Decisión:** cada rol de aplicación declara en `<app>_contract` tres cosas: si guarda sus datos en Postgres (`database`), con qué otros contenedores habla (`providers`) y si sale a internet (`egress`). Las fija el rol, no el inventario. De ahí sale su red: una red interna por proveedor, `Network=none` si no hay nada, y una red con salida solo si la declara. La entrada la escribe el operador (R55). Sustituye a los tres perfiles `none`, `internal` y `egress` que se propusieron al abrir la subfase 2b.
- **Motivo:** los tres perfiles mezclaban cosas independientes: una aplicación puede hablar con Postgres sin tener base propia, o salir a internet sin publicar ningún puerto. Con tres respuestas separadas, todos los casos del operador (sin red, solo entra, entra y sale, solo sale) tienen una traducción única, hecha con lo que Podman 4.9 ya trae: `Network=none`, redes con `Internal=true` y una red normal.
- **Lo que no se hace:** limitar a qué destinos sale un contenedor. Podman no tiene una clave para ello; lo habitual es un proxy de salida con lista de destinos, que aquí sería un proveedor más. Queda para una fase posterior, como decidió el operador.
- **Hoy:** dos tipos de proveedor, `postgres` y `firefly`. Firefly III (`database: postgres`, `providers: [postgres]`) y pgAdmin 4 (`database: none`, `providers: [postgres]`) hablan con Postgres. El Data Importer de Firefly (`database: none`, `providers: [firefly]`) habla con Firefly: `firefly` se añadió con él, aprobado por el operador el 2026-11-18 (`docs/services/firefly_importer.md`, apartado 2). Ninguna sale (`egress: false`). La plantilla de la red con salida se escribe con la primera aplicación que la declare.
- **Aprobada por:** el operador, el 2026-11-14.
- **SPEC:** 4.4.

### R57. Purgar una instancia: copia de sus volúmenes y después borrado

- **Decisión:** `./deploy.sh apply <app> --purge <instancia>` retira la instancia y después borra sus volúmenes y sus secretos propios. Antes copia cada volumen que exista con el backup de la máquina, con `reason=pre-purge`. Si la máquina no tiene backup, lo tiene de antes de que copiara volúmenes, o la copia falla, no se borra nada y la instancia queda solo retirada. Escribir el nombre de la instancia es la única confirmación, como en `--confirm-drop`. La base no se toca: se borra por el camino de Postgres, con su copia `pre-drop`. Las entradas de KeePassXC las borra el operador.
- **Motivo:** el volumen de una instancia se borraba con cuatro órdenes a mano en la máquina y sin copia previa: el único borrado de datos de la plataforma sin red de seguridad. Una sola orden, elegida por el operador frente a exigir un `--retire` antes.
- **Por qué la copia tiene su propio motivo:** la retención agrupa por etiquetas, así que una copia diaria nunca borra la de `pre-purge`.
- **Repetirla es seguro:** si los volúmenes ya no existen, no se lanza ninguna copia y solo se termina la limpieza.
- **Aprobada por:** el operador, el 2026-11-14.
- **SPEC:** 4.10.

### R58. El servidor de copias no tiene salida

- **Decisión:** `<entorno>-backup-server` vive en una red propia e interna, `<entorno>-backup-server-net`, como las de Postgres (R45): sin salida a internet, a la red local ni al host, y sin DNS. Solo se llega a él por su puerto publicado.
- **Motivo:** no declaraba red, así que usaba la de Podman por defecto, que tiene salida. Lo destapó el informe de `check`. Un servidor que solo recibe copias no necesita salir a ningún sitio.
- **No cambia:** por dónde se entra (`backup_server_inbound`, R55), `tailscale serve`, ni el cliente que comparte su red en DEV y en el CI (`Network=container:…`).
- **Aprobada por:** el operador, el 2026-11-15.
- **SPEC:** 4.11.

### R59. La red de cada instancia la decide el operador, en `networking`

- **Decisión:** toda instancia, de cualquier aplicación, lleva en el inventario un mismo bloque, `networking`, y lo que no se escribe está cerrado. Tiene tres partes:
  - `inbound`: quién entra. `publish`, una lista de `<dirección>:<puerto>:<puerto interno>` (R55), y `tailscale_serve`, una lista de puertos.
  - `connects_to`: con qué otras instancias de la misma máquina habla. Lo escribe solo quien inicia la conversación; cada pareja tiene su propia red interna, que se borra al quitar la línea. Vale entre dos instancias cualesquiera de la máquina; Postgres es una aplicación más, salvo que no inicia conexiones. Hacia Postgres, la aplicación dice además, en `pg_hba` (fuera de `networking`), en qué bases entra (2026-11-17).
  - `egress`: a dónde sale. Nada, ningún sitio; una lista de direcciones o rangos, solo a esos; `true`, a todo (internet y red local).
- **Motivo:** R56 dejaba en el rol si una aplicación sale a internet y con quién habla, y solo existía la red con Postgres. Que una aplicación pueda salir no significa que el operador quiera que salga: es decisión suya. El rol solo dice qué necesita la aplicación para funcionar.
- **Cambia R56:** el contrato del rol pasa a decir lo que la aplicación necesita, no lo que se le concede.
- **Por pasos:** primero, el bloque `networking` con `inbound` dentro (este cambio; `inbound` suelto y `backup_server_inbound` dejan de leerse). Después `egress` y, por último, `connects_to`. Hasta entonces, una clave de `networking` que aún no se lee se rechaza: no se ignora en silencio. El estado está en `docs/ROADMAP.md`.
- **Límite de `egress` con lista (2026-11-16):** se hace con rutas, que necesitan netavark 1.7.0 o posterior. En una máquina con uno anterior (Ubuntu 24.04 trae el 1.4.0) no limita y la red sale a todo. El operador decidió no rechazarlo ni construir un contenedor intermedio: se avisa al planificar y al aplicar, y `check` lo cuenta como problema. Con Ubuntu 26.04 en el servidor y en DEV limitará en todas partes.
- **`connects_to` y Postgres (2026-11-16; sustituido el 2026-11-17, punto siguiente):** `pg_instance` deja de leerse; la instancia de Postgres va en `connects_to`. La red de la pareja la sigue creando el rol de Postgres a partir de `consumer`, sin cambios en las unidades, y los dos datos se validan entre sí: una instancia de la plataforma con `consumer` y sin `connects_to` para el `plan`. Un `consumer` que no es una instancia de la plataforma (un contenedor propio del operador) sigue llevando solo `consumer`. Hoy solo Postgres admite conexiones.
- **`pg_hba` en lugar de `consumer` (2026-11-17):** había dos sitios para lo mismo (la red salía de `consumer` y `connects_to` solo se comprobaba encima), y un `consumer` con una errata creaba una red para nadie sin avisar. Ahora:
  - `connects_to` es lo único que abre una red, entre dos instancias cualesquiera de la máquina, con una plantilla común (`roles/quadlet_deploy/templates/pair.network.j2`). La pareja con Postgres la sigue poniendo el rol `postgres`, porque `pg_hba.conf` necesita su subred.
  - `pg_hba: [{instance, database}]`, en la aplicación, dice en qué bases entra. Genera una línea por cada usuario declarado en esa base, solo desde la red de esa pareja; nunca `all`.
  - `consumer` deja de leerse y se rechaza. Un `consumer` que no era una instancia de la plataforma (un contenedor propio) deja de tener entrada.
  - Postgres no inicia conexiones (sin `connects_to` ni `pg_hba` en sus instancias). Postgres con Postgres (réplica, `postgres_fdw`) y Postgres hacia una aplicación quedan fuera hasta que hagan falta.
  - **Lo que el operador asume:** si una base tiene varios usuarios o la nombran dos aplicaciones, cada una puede intentar entrar con cualquiera de ellos y la segunda barrera es la contraseña (`readers:`); añadir una pareja reinicia a los dos contenedores; la dirección de una pareja la fija el inventario, no la red, que se oye en los dos sentidos (un cortafuegos por pareja sería la fase 1b).
  - Las unidades, los nombres de las redes y `pg_hba.conf` de una instalación que ya existe no cambian: nada se reinicia al migrar. Reglas, casos y migración: [`NETWORK.md`](NETWORK.md).
- **Fuera:** conexiones entre máquinas (son entrada en una y salida en la otra), salida filtrada por nombre de dominio, IPv6 y la red del host.
- **Aprobada por:** el operador, el 2026-11-16; `pg_hba` y `connects_to` entre cualquier pareja, el 2026-11-17.
- **SPEC:** 4.4; [`NETWORK.md`](NETWORK.md).

### R60. Los registros de todos los contenedores, al journal, escrito en cada unidad

- **Decisión:** cada `.container` lleva `LogDriver=journald`. La política de `tests/quadlet` (`scripts/quadlet_policy.py`) rechaza una unidad sin él o con otro valor, sin excepciones. Las aplicaciones escriben sus registros en la salida estándar (2026-11-20).
- **Motivo:** SPEC 4.8 dice «logs en journald», pero ni Quadlet ni los roles lo fijaban: lo decidía la configuración de Podman de cada máquina (`containers.conf`). En una Ubuntu 24.04 mínima con Podman 4.9.3, por ejemplo, Podman guardaba por defecto los registros en un fichero propio (`podman info --format '{{.Host.LogDriver}}'` decía `k8s-file`, que es solo el nombre de ese formato de fichero de Podman; no hay Kubernetes), y con él `journalctl` no ve nada de la aplicación. En las máquinas del operador sale `journald` (comprobado en DEV con el importer de Firefly), y el operador quiere que sea así siempre, no por casualidad.
- **Cómo:** la clave existe en Podman 4.9 (`podman-systemd.unit.5`, v4.9.3: «Equivalent to the Podman `--log-driver` option»), comprobada con su generador: `--log-driver journald`.
- **Al aplicarlo:** cada contenedor cambia una línea de su unidad, así que el primer `apply` de cada aplicación tras este cambio la reinicia una vez.

### R61. `lifecycle` ejecuta en cada PR solo los jobs de lo que cambia

- **Decisión:** en un PR, el job `changes` de `lifecycle` mira los ficheros que cambia y ejecuta solo los jobs que les afectan, según las reglas escritas en `tests/lifecycle/jobs.yml` y aplicadas por `scripts/lifecycle-jobs.py`. En cada merge a `main` y a mano («Run workflow») se ejecutan todos. El resultado que cuenta es el job `lifecycle-ok` (2026-11-23).
- **Motivo:** cada aplicación nueva añade un job de unos 10 minutos. Probarlas todas por un cambio en una sola obligaba a esperar y enseñaba fallos ajenos. El operador lo pidió el 2026-11-20 y aprobó las reglas el 2026-11-23, con una condición: escritas en un sitio y comprobadas, para que se hagan siempre igual.
- **Las reglas** (las razones de cada una, en el propio fichero):
  - Un fichero fuera de las rutas que activan el workflow se ignora.
  - Lo común ejecuta todo.
  - Cada aplicación ejecuta su job y los de las que dependen de ella.
  - En `images.yml`, solo los jobs de la imagen cuya línea cambia.
  - **Un fichero que las reglas no conocen ejecuta todo:** un olvido del mapa nunca deja algo sin probar.
- **Cómo se mantiene al día:** `tests/unit/test_lifecycle_jobs.py`, en `lint`, comprueba que el mapa y el workflow nombran los mismos jobs. Comprueba también que las reglas de cada job cubren todo lo que el job usa: los ficheros que nombran sus pasos, los roles de sus playbooks con los que estos incluyen, y sus imágenes. Lo calcula del repo, no de una lista escrita a mano.
- **Descartado:**
  - Una ejecución semanal completa: sobra con la de cada merge a `main`. Las versiones nuevas de las imágenes ya las avisa `image-updates`.
  - Acciones de terceros como `dorny/paths-filter`: una dependencia más para algo que hacen unas líneas de Python.


## 2026-11-24

### R62. Observabilidad: VictoriaMetrics y VictoriaLogs en el servidor, enviado desde cada máquina

- **Decisión:** métricas y logs de todas las máquinas se guardan en el servidor principal, en VictoriaMetrics y VictoriaLogs. Cada máquina los envía; el servidor no se conecta a ninguna. Retención: 1 año de métricas y 90 días de logs. Datos en un disco USB externo con LUKS2, que se abre con el TPM al arrancar (sin TPM, con un fichero de clave: R70) y con una clave de recuperación en KeePassXC en cualquier otra máquina. Se instala desde cero y se apagan Prometheus, Grafana y sus exporters de Docker. Detalle: SPEC 4.8.
- **Motivo:** el operador pidió (2026-11-24):
  - Logs además de métricas.
  - Que el portátil, que no siempre está conectado, envíe sus datos de forma eficiente, sin reintentar todo el rato.
  - Software libre y gratuito, lo que usan hoy los expertos.
  - Que la IA pueda analizarlo más adelante.
  - Que se puedan añadir máquinas y mover el almacén a otra.
  - Un procedimiento para las métricas y los logs de cada aplicación nueva, y buena documentación con diagrama: [`OBSERVABILITY.md`](OBSERVABILITY.md).
  - Sin sobreingeniería: herramientas básicas de Linux salvo que otra mejore mucho.
- **Cómo cumple cada petición:**
  - **Envío eficiente:** `vmagent` guarda las métricas en una cola en disco mientras no hay conexión y las envía en bloque al volver. Para los logs, el propio journal es la cola y `systemd-journal-upload` recuerda por dónde iba.
  - **Ligereza:** dos binarios sin dependencias, con su propio almacenamiento. VictoriaLogs está lista para producción desde su v1.0.0 (noviembre de 2024).
  - **Herramientas básicas:** journald, `systemd-journal-upload`, `node_exporter`, un temporizador systemd con `nvidia-smi` para la GPU y LUKS con `systemd-cryptenroll`. Solo se añade `vmagent`, porque es lo que evita huecos y reintentos. Va en todas las máquinas, también en la del almacén, aunque allí podría leer VictoriaMetrics directamente: con todas iguales, añadir una máquina o mover el almacén es cambiar el inventario (petición del operador, 2026-11-24).
  - **IA (fase 6):** las dos bases tienen API HTTP de consulta.
- **Sin Postgres:** ninguna de las dos lo necesita (Grafana, si llega, usa SQLite por defecto). La Postgres del portátil no sirve: el servidor dependería de una máquina que no siempre está encendida, y D8 pone un Postgres en cada máquina que lo necesita.
- **Lo que cambia de principio, a sabiendas:** el servidor se trataba como no fiable y solo guardaba datos cifrados en origen. Ahora guarda logs del portátil, que llevan datos personales, legibles para quien controle el servidor encendido. LUKS protege si se pierde o se roba el disco; no protege del propio servidor. Por eso los logs del portátil solo se envían cuando el directorio está en el disco cifrado.
- **Sin copia de la observabilidad:** si el disco muere, se pierde la historia. Se acepta; copiarla se decidiría aparte.
- **Descartado:**
  - **Prometheus con Loki y Grafana (LGTM):** más piezas y más configuración para una sola persona. Prometheus solo lee (no recibe) salvo con opciones añadidas, y Loki pide más ajuste que VictoriaLogs.
  - **SigNoz:** necesita ClickHouse y varios servicios: demasiado para este tamaño.
  - **OpenObserve:** una sola pieza para todo, pero más joven; se prefieren dos herramientas maduras y ligeras del mismo proyecto.
  - **Que el servidor lea las métricas del portátil:** obligaría a abrir un puerto en el portátil y perdería lo medido sin conexión.
  - **Exporter de NVIDIA basado en DCGM:** no es compatible con la GPU del servidor.
  - **Grafana desde el principio:** las interfaces web de VictoriaMetrics y VictoriaLogs bastan para empezar.
  - **Que Ansible prepare el disco:** cifrar o formatear es irreversible y se hace una vez; queda como procedimiento manual escrito.
- **Por fases:** 3a en el servidor, con sus propios datos y en el disco interno. 3b cuando llegue el disco: se traslada el directorio (parar, copiar, cambiar el parámetro, `apply`) y se añade el portátil.
- **Al implantarla (2026-11-24, aprobado por el operador):**
  - **`vmagent` con la red del host** (`Network=host`, con `# policy-exception: host-network (R62)` en su unidad). Un contenedor sin root no llega al `127.0.0.1` de la máquina, donde escuchan los exporters, salido de su propia red; las formas de hacerlo son opciones de slirp4netns o pasta, prohibidas (SPEC 4.3). Lo que se acepta: `vmagent` ve todo lo que escucha en `127.0.0.1` de su máquina, aunque solo pide lo que dice su configuración. Escucha solo en `127.0.0.1`, sin capacidades, sin secretos y con sistema de ficheros de solo lectura salvo su cola. Descartado: `vmagent` como programa suelto con un servicio systemd. Ve lo mismo y pierde el endurecimiento del contenedor y el aviso de versiones nuevas de `image-updates`.
  - **Sin `prometheus-podman-exporter` en la fase 3:** no tiene paquete en Ubuntu 24.04 y no hace falta para el almacén. Se pierden las gráficas por contenedor (CPU, memoria, red, reinicios); los arranques, paradas y fallos de cada contenedor siguen en sus logs. Las alertas de «contenedor caído» se deciden con las alertas: un temporizador con `systemctl --user is-active` para `node_exporter`, o este exporter.
  - **Métricas propias de una aplicación:** por un puerto que la aplicación publica en `127.0.0.1`, que `vmagent` lee con la red del host. Sustituye a la «red de pareja» que preveía [`OBSERVABILITY.md`](OBSERVABILITY.md): no hace falta.
  - **Nombres y puertos:** nombre corto `obs` ([`NAMING.md`](NAMING.md)): `<entorno>-obs-metrics` (VictoriaMetrics) y `<entorno>-obs-logs` (VictoriaLogs), en `127.0.0.1:18010` y `127.0.0.1:18011`, con `tailscale serve` en los mismos puertos.
  - **Los datos, una carpeta y no un volumen de Podman** (`obs_store_dir`): así pueden estar en un disco externo y moverse copiando una carpeta. Con `obs_store_encrypted: true`, el `apply` se para si esa carpeta no está en un dispositivo cifrado abierto y montado.
  - **Sin healthcheck dentro de los contenedores:** el rol espera a que `/health` responda desde la máquina. Así no depende de qué programas traiga cada imagen, que son mínimas (la de VictoriaLogs, sin shell).
  - **Los agentes, en contenedores (rol `obs_agent`, cambiado el 2026-11-29 a petición del operador):** la primera versión instalaba `node_exporter` y `systemd-journal-upload` como paquetes de Ubuntu. Falló en la VM DEV, que es Fedora 44 (R64), y no valía para el portátil Fedora Atomic sin capas, que el operador no quiere. Lo que se suele hacer en sistemas inmutables, y lo que recomienda Fedora CoreOS, es ejecutar los servicios como contenedores Quadlet. Así la instalación es la misma en cualquier Linux con systemd y Podman.
    - **`node_exporter`** (`<entorno>-obs-node`): imagen oficial, con la red, los procesos y `/` del host en solo lectura (`--path.rootfs=/host`), como documenta su proyecto.
    - **`vmagent`** (`<entorno>-obs-agent`): sin cambios. Lee también las métricas de Fluent Bit.
    - **Fluent Bit** (`<entorno>-obs-journal`): sustituye a `systemd-journal-upload`.
      - **Qué hace:** lee `/var/log/journal` en solo lectura, guarda su cursor y un búfer en disco (1 GB como máximo) y envía a `/insert/jsonline` de VictoriaLogs, agrupando por `_HOSTNAME`, `_SYSTEMD_UNIT` y `_SYSTEMD_USER_UNIT`. Entre intentos fallidos espera cada vez más, hasta `obs_agent_upload_retry` (60 s).
      - **Por qué Fluent Bit:** es el estándar para leer el journal desde un contenedor, y VictoriaLogs lo documenta como cliente.
      - **Descartados:** `systemd-journal-upload`, que es un paquete del host y en Atomic obliga a capas; una imagen propia con él, que habría que construir y mantener; y `vlagent`, que no lee el journal.
      - **Lo que se acepta:** lee el journal con su propia versión de systemd. Una imagen vieja ya tuvo problemas con journals más nuevos. Se controla con la imagen reciente, `image-updates` y las pruebas en Ubuntu (CI) y en Fedora (DEV). Si falla, no se pierde nada: el journal local sigue ahí.
    - **Excepciones a la política de los contenedores, todas solo de lectura, sin capacidades y sin secretos:**
      - **Red del host** en los tres: el almacén puede estar en `127.0.0.1` de la misma máquina, y los exporters escuchan ahí.
      - **Procesos del host y `/` del host** en `node_exporter`: lo que mide es la máquina.
      - **Sin etiqueta de SELinux** en `node_exporter` y Fluent Bit: SELinux les ocultaría los ficheros del host y el journal. Nunca se reetiqueta nada del host.
      - La política (`scripts/quadlet_policy.py`) exige ahora una excepción escrita también para `--pid=host`, para montar `/` y para `SecurityLabelDisable`. La que ya tenía la copia de los backups cita R44.
    - **Del host, solo dos cosas:**
      - **Lectura del journal para `svc_runner`:** una ACL en `/etc/tmpfiles.d/infra-podman-journal.conf`, como la que systemd da a `adm` y `wheel`. Los ficheros nuevos del journal la heredan y systemd la repone en cada arranque. Se descartó meter a `svc_runner` en el grupo `systemd-journal`: el cambio de grupo no llega a sus contenedores hasta reiniciar su sesión de systemd, que para todas sus aplicaciones.
      - **La GPU,** solo donde hay `nvidia-smi` (`obs_agent_gpu: auto`, por defecto). Un temporizador ejecuta `nvidia-smi` cada 30 s en métricas `obs_gpu_*`, y omite lo que da `[N/A]`. Corre como root, porque los dispositivos de la GPU y la carpeta `/var/lib/infra-podman/textfile` son de root; systemd solo le deja escribir ahí. Con `true`, el `apply` se para si no hay `nvidia-smi`.
    - **Si otro programa ocupa el puerto de `node_exporter`** (el viejo de Docker), el `apply` se para antes de cambiar nada. Los distingue por su cgroup.
    - **En una máquina que no es la del almacén,** el `apply` se niega mientras el almacén no tenga `obs_store_encrypted: true` (SPEC 4.8). Queda para la 3b.
    - **Una configuración nueva de `vmagent` o de Fluent Bit reinicia su contenedor:** su hash va en un comentario de la unidad.
    - **Nada que deshacer de la primera versión:** no llegó a instalarse en ninguna máquina (en DEV se paró en su comprobación). El parámetro `-journald.streamFields` del almacén se queda; no estorba.
  - **Sin autenticación propia en las dos bases:** las alcanzan las máquinas de tu red de Tailscale, y desde ellas se puede leer y, en VictoriaMetrics, también borrar datos (su API de borrado). Se acepta, porque esa red es solo tuya. Si un día entra otra persona o un agente con más permisos, se protege con las claves que ofrecen (`-deleteAuthKey` y otras).
- **Aprobada por:** el operador, el 2026-11-24 (datos en el servidor con disco USB, LUKS con TPM y clave de recuperación, retención, VictoriaMetrics y VictoriaLogs sin Postgres; al hacer merge de este PR, el resto).
- **SPEC:** 2 (servidor principal), 4.8, 6 (fase 3), 7.1, 7.2 y 9. Cómo funciona: [`OBSERVABILITY.md`](OBSERVABILITY.md).

## 2026-11-26

### R63. Plan de puertos: el entorno en el millar y un bloque de 10 por aplicación

- **Decisión:**
  - **El millar dice el entorno:** todo puerto de la máquina que publica la plataforma es `17xxx` en DEV y `18xxx` en prod.
  - **Infraestructura y aplicaciones, separadas:** la infraestructura va del x000 al x099; las aplicaciones, desde el x100.
  - **Un bloque de 10 por nombre corto.** El servidor de copias, x000; el almacén de la observabilidad, x010 y x011; Firefly, x100; pgAdmin, x110; el importador, x120; la siguiente aplicación, x130.
  - **Escrito a mano y comprobado.** El puerto de cada instancia lo escribe el operador en el inventario. Ansible lo rechaza si cae fuera de su bloque o si otra instancia de la máquina ya lo usa.
  - **Los de infraestructura salen del entorno** sin escribirlos (`infra_port_base`).
  - **Fuente única:** [`playbooks/group_vars/all/ports.yml`](../playbooks/group_vars/all/ports.yml); lo explica [`NAMING.md`](NAMING.md), apartado 10.
- **Motivo:** el operador lo pidió el 2026-11-26: DEV en 17000, prod en 18000, con lógica, y siempre de la misma manera.
  - El bloque por aplicación, en vez de su idea de «básicas» y «secundarias», es para que el puerto de una instancia se deduzca sin consultar nada, y para que no haya que decidir qué es «básico» con cada aplicación nueva.
  - Que lo compruebe Ansible sigue su regla de que las reglas no dependan de la memoria.
- **Escritos y no asignados solos:** el operador preguntó si Ansible debería buscar un puerto libre y sumar 1. Se descartó por lo que se suele recomendar en infraestructura declarada, que el estado deseado esté escrito y no se descubra al aplicar:
  - **No sería reproducible:** el puerto dependería del orden en que se instalan las cosas, y la misma instancia podría acabar en un puerto distinto en otra máquina o tras reinstalar.
  - **No sería estable:** cambiaría la dirección guardada en el navegador y la dirección de vuelta de OAuth del importador, que lleva el puerto.
  - **Calcularlo por la posición de la instancia en la lista** tampoco: quitar una instancia movería las de detrás.
  - Escrito en el inventario, el puerto se lee en un sitio, se revisa en el commit y sale igual cada vez.
- **Lo que se acepta:**
  - **No protege por sí solo.** El número de puerto no protege nada; lo que protege es publicar en `127.0.0.1` (R55).
  - **Los puertos están dentro de un rango que IANA reserva para registros** (1024 a 49151). En `127.0.0.1` y por Tailscale no choca con nada externo.
  - **Por debajo del rango de Linux para conexiones salientes** (32768 en adelante), así que no compiten con ellas.
- **Fuera del plan:** Postgres, que no tiene puerto. `node_exporter` (9100) y `vmagent` (8429) usan sus puertos conocidos, solo en `127.0.0.1`.
- **Lo que cambia en el inventario del operador** (lista en el PR):
  - **DEV:**
    - pgAdmin, de 18110 a 17110.
    - El importador, de 18115 a 17120.
    - El servidor de copias, de 18000 a 17000.
    - El almacén, de 18010/18011 a 17010/17011, si lo escribió.
  - **Prod:** los importadores, de 18115/18116 a 18120/18121. Cada cliente OAuth de Firefly cambia su dirección de vuelta.
- **Aprobada por:** el operador, el 2026-11-26.
- **SPEC:** 4.4 (exposición y plan de puertos); [`NAMING.md`](NAMING.md), apartado 10.

## 2026-11-29

### R64. La VM DEV es Fedora 44 (sustituye a R1)

> **Al día** (2026-12-02): DEV pasó a Fedora 45 x86_64, con Podman 6.2.1 (dnf). El portátil, a Fedora Atomic Sway 45 el 2026-12-01. El resto de la decisión no cambia: Podman 4.9 lo sigue probando el CI. Lo que trajo Podman 6: [`COMPATIBILITY.md`](COMPATIBILITY.md), «Podman 6».

- **Decisión:** la VM DEV es Fedora 44 x86_64, no Atomic, con Podman 5 instalado con `dnf`. Es lo que tiene la máquina; R1 decía Ubuntu Server 24.04 con Podman 4.9, y no era así.
- **Motivo:** el operador lo confirmó el 2026-11-29: «Ubuntu con Podman 4.9 es solo mi servidor». Se descubrió porque el agente de la observabilidad, que entonces solo aceptaba Ubuntu, se paró en `vmiadev` (R62).
- **Lo que cambia:** DEV ya no prueba la versión de Podman del servidor principal. Lo que solo falla en Podman 4.9 lo detecta el CI: los jobs de `lifecycle` corren en Ubuntu 24.04 con Podman 4.9, y `tests/quadlet` valida con el generador de 4.9. DEV prueba lo demás, y además Fedora con SELinux, como el portátil.
- **Aprobada por:** el operador, el 2026-11-29.
- **SPEC:** sección 2 (tabla de máquinas). [`SETUP.md`](SETUP.md), apartado 6.

## 2026-11-30

### R65. Un cuadro de mando por aplicación, como código, en la web de VictoriaMetrics

- **Decisión:** cada aplicación o servicio nuevo trae su cuadro de mando: un JSON en `roles/<rol>/files/dashboards/<rol>.json`, en el formato de los cuadros predefinidos de la web de VictoriaMetrics (`/vmui`, pestaña «Dashboards»). El rol `obs_store` los instala todos, estén donde estén sus aplicaciones, junto a los del operador (`obs_store_dashboards_extra`, en el repo de datos), y quita los que ya no estén declarados. Para los logs, su página de servicio lleva las búsquedas de VictoriaLogs que hacen falta para ver qué pasa.
- **Motivo:** el operador pidió (2026-11-30) poder ver lo que pasa en cada aplicación sin montar nada a mano cada vez, como lo haría un experto en operaciones, y que valga para todas las aplicaciones y servicios. Lo habitual es tener los cuadros de mando escritos en el repo e instalados por la herramienta de despliegue, no hechos a mano en la web.
- **Cómo funciona:** VictoriaMetrics lee la carpeta de `-vmui.customDashboardsPath` en cada petición (`/vmui/custom-dashboards`), así que un cuadro cambiado no reinicia nada. Comprobado con el binario oficial v1.157.0, la versión de `images.yml`.
- **Lo que se protege:** si un fichero de la carpeta no se puede leer, VictoriaMetrics no enseña ninguno (comprobado con el mismo binario). Por eso cada fichero se valida antes de cambiar nada, en el `plan` y en el `apply` (`plugins/filter/dashboards.py`), y en el CI (`tests/unit/test_dashboards.py`). Un fichero mal escrito para el `apply` con su nombre y qué le falta.
- **Lo que se acepta:**
  - La propia documentación de VictoriaMetrics sitúa su web para explorar y diagnosticar una sola señal, y Grafana o Perses para los cuadros de mando. Estos son sencillos (filas de gráficas con sus consultas), sin variables ni alertas. Bastan para empezar; Grafana sigue aplazada (R62).
  - VictoriaLogs v1.54.0 no tiene cuadros predefinidos (comprobado en sus opciones): las vistas de logs son búsquedas escritas en cada página.
  - Lo que ve el cuadro depende de lo que la aplicación mida. Sin métricas propias, solo hay las de la máquina y la GPU, y los logs.
  - **La carpeta de los cuadros lleva la etiqueta de SELinux compartida** (`:z`, `container_file_t`, `s0`), no la privada: Ansible escribe cuadros nuevos con el contenedor en marcha, y la privada solo se pone al arrancarlo ([`COMPATIBILITY.md`](COMPATIBILITY.md)). Otro contenedor podría leerlos; no son secretos. Es una excepción a la política (`# policy-exception: shared-label (R65)`). Además, cada `apply` pregunta a VictoriaMetrics y para si no sirve todos los cuadros instalados: un fallo así ya no pasa en silencio.
- **Descartado:**
  - **Grafana ahora:** otra pieza, con su base y sus usuarios, para una sola persona (R62).
  - **Cuadros hechos a mano en la web:** se pierden al mover el almacén y nadie los revisa.
- **Lo que ya estaba instalado** (Firefly, su importador, pgAdmin, Postgres, las copias y los agentes) recibe su cuadro después de LiteLLM: [`ROADMAP.md`](ROADMAP.md).
- **Aprobada por:** el operador, el 2026-11-30.
- **SPEC:** 4.8. Cómo se hace: [`OBSERVABILITY.md`](OBSERVABILITY.md), apartado 4; [`services/ADD_APP.md`](services/ADD_APP.md), paso 13.

### R66. LiteLLM: dos instancias, servidores de modelos por el puente de Docker y Postgres en el disco interno

- **Decisión:** LiteLLM (fase 4) entra como cualquier aplicación (R48, R56), con las respuestas del operador a su ficha ([`services/litellm.md`](services/litellm.md)):
  - **Dos instancias por frontera de confianza:** una local, solo con los modelos de la máquina y sin claves de terceros, para lo confidencial; otra externa, solo con proveedores externos, con modelos que se llaman `ext-…` y un filtro que bloquea datos personales antes de salir. Cada cliente recibe la URL y la clave de la instancia que puede usar. Desde la 4b, una clave virtual por cliente.
  - **Los servidores de modelos** (`litellm_model_servers`: vLLM y el reconocimiento de voz, que corren en Docker fuera de la plataforma) publican también en la dirección del puente de Docker (`172.17.0.1`, un parámetro), y LiteLLM sale hacia ellos por su `egress`. Cada `apply` comprueba que responden: si no, avisa y sigue, y `check` lo marca. Tienen que pedir clave.
  - **Los modelos, en el formato nativo de LiteLLM** en el inventario, sin `api_base` ni `api_key`: los pone el rol desde el servidor de modelos o la clave de proveedor.
  - **Los secretos, en KeePassXC y como variables de entorno** (`Secret=…,type=env`): LiteLLM solo lee sus claves del entorno (excepción de SPEC 4.5).
  - **Imagen de la línea LTS 1.108, por digest**, con aviso por línea (`# track: … line: v1.108`).
  - **Interfaz web y documentación de la API, apagadas; modo sin conexión; telemetría apagada; registros en JSON, nivel `INFO`, sin prompts.**
  - **Healthcheck con `/health/readiness`**, el que documenta LiteLLM para las sondas, con el Python de la imagen. No pregunta a los modelos.
  - **Cada `apply` comprueba con la propia aplicación** que lo instalado funciona: `/health/readiness` y que los modelos de cada instancia son los del inventario. Criterio de hecho de la 4a, aprobado por el operador el 2026-12-01 (lección del #79: que el contenedor arranque no basta).
  - **Fase 4b:** un Postgres en el servidor principal, en su disco interno.
- **Motivo:** la auditoría de la instalación anterior (2026-11-30) encontró la red del host, el puerto 4000 en todas las interfaces sin cortafuegos, secretos en un fichero de texto, una clave escrita en la configuración, imagen por etiqueta y sin `LogDriver`. El operador pidió que nada confidencial saliera sin preguntar, que todo lo importante fuera parametrizable y pensado para la seguridad, la robustez y la observabilidad, y que sirviera para varios OpenClaw y clientes.
- **Por qué dos instancias:** lo habitual con LiteLLM es una pasarela y una clave por cliente con su lista de modelos, pero todo viene abierto por defecto y las claves necesitan base de datos. Separar por frontera de confianza da la garantía por estructura: un agente engañado no puede mandar datos fuera desde una instancia que no tiene a quién llamar. Cuesta un contenedor, una URL y un juego de secretos.
- **Por qué avisar y no parar** si un servidor de modelos no responde: vLLM tarda minutos en cargar un modelo y LiteLLM funciona mientras tanto (la instancia externa, los demás modelos). Parar el despliegue por eso bloquearía cambios que no tienen nada que ver; una dirección mal escrita se ve igual en el aviso y en `check`.
- **Lo que se acepta:**
  - En el servidor principal la lista de `egress` no limita mientras tenga netavark 1.4 (Ubuntu 24.04): la instancia local podría salir a internet. La garantía, hasta Ubuntu 26.04, es que no tiene claves de terceros y el modo sin conexión.
  - `172.17.0.1` lo alcanzan también los contenedores de Docker del servidor y los de la plataforma con salida; por eso los servidores de modelos piden clave.
  - El filtro no detecta nombres de persona: lo confidencial va a la instancia local.
  - **Con Podman 4.9, `podman inspect` enseña el valor de los secretos `type=env`** (lo vio `lifecycle` el 2026-12-02; Podman 5 lo oculta). Solo lo ve `svc_runner` o root, que ya pueden leer los secretos de Podman. La regla: nunca pegar un `podman inspect` de LiteLLM en ningún sitio. Se resuelve con Ubuntu 26.04 en el servidor. Descartado un script de arranque que los leyera de fichero: una pieza más, que sustituye la entrada de la imagen. Aprobado por el operador el 2026-12-02.
  - **Con `DISABLE_ADMIN_UI=True`, la v1.108 sigue sirviendo las páginas de `/ui/`,** pero no deja iniciar sesión (401, también con la clave maestra). Sin sesión no hacen nada y la API sigue pidiendo clave. Se revisa en la 4b. Aprobado por el operador el 2026-12-02.
  - En la 4b, la base de LiteLLM queda sin cifrar en un disco sin cifrar: guarda claves virtuales en hash y registros de gasto sin prompts. El operador lo decidió así (2026-11-30): el disco USB cifrado será para las copias, los modelos y lo que no se lee a cada rato. Cierra SPEC 7.2 para este caso.
- **Descartado:**
  - **La red del host**, como `vmagent` (R62): LiteLLM recibe contenido no fiable de los agentes y tiene historial de fallos de SSRF; vería todo lo que escucha en `127.0.0.1` del servidor, como VictoriaMetrics y su API de borrado.
  - **Un programa intermedio en el host** (`systemd-socket-proxyd`): una pieza más para lo mismo.
  - **Presidio** para anonimizar nombres: exige una imagen propia con los modelos de español y catalán, el idioma en cada llamada, y no garantiza encontrarlo todo ([`ROADMAP.md`](ROADMAP.md)).
  - **El Postgres del portátil** para las claves virtuales: el servidor dependería de una máquina que no siempre está encendida (D8, R62).
- **Aprobada por:** el operador, el 2026-11-30.
- **SPEC:** 4.5 (secretos como variable), 6 (fase 4) y 7.2. Cómo se usa: [`services/litellm.md`](services/litellm.md).

## 2026-12-02

### R67. Los secretos montados van en `/etc/secrets/`, nunca bajo `/run`

- **Decisión:** todo secreto de Podman montado como fichero se monta en `/etc/secrets/<nombre>` (`Secret=<secreto>,type=mount,target=/etc/secrets/<nombre>,…`), y las variables `*_FILE` apuntan ahí. Nunca bajo `/run` ni `/var/run`, ni con un `target` relativo o sin él (acaban en `/run/secrets`). Lo exige `scripts/quadlet_policy.py`.
- **Motivo:** con la raíz en solo lectura (SPEC 4.14), Podman monta su carpeta de secretos en solo lectura sobre `/run/secrets`, y desde crun 1.31 (como runc) el runtime no puede crear dentro el punto de montaje de cada secreto: el contenedor no arranca (código 127). Pasó en el portátil al pasar a Fedora 45 (Podman 6.2.1, crun 1.31) el 2026-12-01: Postgres, pgAdmin, el backup y la copia al servidor dejaron de arrancar. Pruebas, versiones y enlaces upstream: [`COMPATIBILITY.md`](COMPATIBILITY.md).
- **Por qué `/etc/secrets`:** el único estándar de facto es `/run/secrets`, justo el que falla. Para una ruta propia no hay estándar; Kubernetes y OpenShift usan `/etc/<nombre>` en sus ejemplos de secretos montados, y el FHS pone en `/etc` la configuración propia de la máquina. No depende de nada especial de Podman: ni de su `/run/secrets` ni del tmpfs que pone en `/run` (prueba F). La carpeta la crea el runtime; no hace falta en la imagen ni en el host.
- **Descartado:**
  - **Esperar al arreglo de Podman** ([podman#30265](https://github.com/podman-container-tools/podman/pull/30265)): Podman 6.2.1 ya lo lleva y un `target` absoluto bajo `/run/secrets` sigue fallando.
  - **`Tmpfs=/run/secrets`:** funciona (prueba G), pero depende de cómo combine Podman su propio montaje con el tmpfs y deja una carpeta escribible junto a los secretos.
  - **Otra carpeta de `/run`** (`/run/keys`): sigue dentro del tmpfs que gestiona Podman, sin ninguna ventaja.
  - **Quitar `ReadOnly=true`:** empeora el endurecimiento de todos los contenedores.
  - **Secretos como variables de entorno:** se ven en `podman inspect` (SPEC 4.5).
  - **`/etc/secrets/infra-podman/<nombre>`:** cada contenedor solo ve sus propios secretos; el subdirectorio no separa nada más y alarga todas las rutas.
- **Lo que se acepta:** cambiar la ruta cambia las unidades de Postgres, Firefly, pgAdmin, el backup y la copia: el `apply` las reinicia. Los datos no se tocan (`POSTGRES_PASSWORD_FILE` solo se lee al crear una base vacía).
- **Aprobada por:** el operador, el 2026-12-02.
- **SPEC:** 4.5 (Entrega).

## 2026-12-05

### R68. `main` protegida con un ruleset, sin bypass (sustituye a R10)

- **Decisión:** `main` se protege con el ruleset de repositorio `no_commits_en_main`, que apunta a la rama por defecto, con las reglas de SPEC 5.2: solo por PR y solo *Squash*; checks obligatorios `lint`, `quadlet-forward` y `lifecycle-ok`, de GitHub Actions; commits firmados; sin force-push ni borrado; 0 aprobaciones. Lista de bypass vacía. Activo desde el 2026-11-15 (el operador lo creó tras hacer público el repo, R54) y completado el 2026-12-05 con `lifecycle-ok` y *Squash* como único método.
- **Ruleset y no protección clásica:** GitHub los ofrece en repos públicos con el plan gratuito; varios pueden aplicarse a la vez, tienen estado (activo o desactivado, sin borrarlos) y cualquiera con lectura los ve, así que se comprueban con `gh api` sin sesión. No se usan los dos a la vez: serían dos sitios que mantener.
- **`lifecycle-ok` y no los jobs uno a uno:** los jobs de `lifecycle` corren según lo que cambia el PR (R61); un job saltado por su `if` cuenta como éxito, y `lifecycle-ok` falla si alguno falla o se cancela. Para que el check llegue siempre, `lifecycle` arranca en todos los PR, sin filtro de `paths` (#93): un workflow que no arranca deja su check pendiente y el PR bloqueado. No se exige `build-test-publish` (`ee-image`): publica la imagen, no prueba el cambio, y solo corre si cambia lo suyo.
- **Sin «Require branches to be up to date»:** con PR apilados obligaría a poner al día cada uno, y el push a `main` ya ejecuta `lifecycle` entero antes del tag (`WORKFLOW.md`).
- **Sin bypass:** con bypass para el administrador, cualquier proceso con su identidad podría saltarse el CI o empujar a `main`, incluida una IA que actúe en su nombre. La salida de emergencia es desactivar el ruleset, que deja rastro en su historial. El control efectivo sigue siendo el tag firmado (SPEC 5.2).
- **Descartado:** un segundo workflow con el mismo nombre que pase siempre en los PR de docs (lo que sugería la documentación antigua de GitHub): dos ficheros que tienen que coincidir. El bypass «solo para PR»: permite mergear con el CI en rojo, justo lo que se quiere impedir.
- **Lo que no cubre:** los tags. No crearlos sigue siendo una regla de proceso para las IA; `deploy.sh` solo acepta los firmados por el operador.
- **Aprobada por:** el operador, el 2026-12-05.
- **SPEC:** 5.2, 5.4 y 9.

## 2026-12-11

### R70. El disco del almacén se abre con un fichero de clave, sin TPM (cambia R62)

- **Decisión:** el disco USB del almacén (LUKS2, volumen `usbcdata`) tiene dos llaves. La de la máquina es un fichero aleatorio de 4 KiB en `/etc/cryptsetup-keys.d/`, solo de root, en el disco interno: `/etc/crypttab` lo usa al arrancar, sin pedir nada. La de recuperación la genera `systemd-cryptenroll --recovery-key` y abre el disco en cualquier otra máquina. Las dos se guardan en KeePassXC (el fichero, en base64). Sustituye en R62 «se abre con el TPM al arrancar».
- **Motivo:** el servidor principal no tiene TPM2 (comprobado el 2026-12-11: no hay `/dev/tpm*` y `systemd-cryptenroll --tpm2-device=list` no encuentra ninguno). Además, su disco interno no está cifrado y Secure Boot está desactivado. Así, un TPM daría la misma protección que el fichero: el disco USB perdido, tirado o robado por separado no se lee. Ninguno de los dos protege si se llevan la máquina entera, que arranca y abre el disco sola, ni de quien tenga root con el disco montado (lo que R62 ya acepta).
- **Arranque sin el disco:** `nofail` en `crypttab` y en `fstab`, con una espera corta al dispositivo. La máquina arranca igual y el almacén no. En `fstab`, además, `x-systemd.before=user@<uid de svc_runner>.service`: un montaje con `nofail` no va antes de `local-fs.target`, y sin esa orden el almacén podría arrancar antes que el disco y quedarse parado.
- **Descartado:**
  - **Clevis con Tang:** necesita otro servidor encendido siempre. Demasiado para una sola persona.
  - **Abrirlo a mano en cada arranque:** el almacén no vuelve solo tras un corte de luz o una actualización.
  - **Que el almacén espere al disco desde su unidad** (`RequiresMountsFor=`): sus unidades son del gestor de systemd de `svc_runner`, que no monta los discos del sistema, y no está comprobado que esa dependencia espere en vez de fallar. Cambiaría además las unidades de referencia de `tests/quadlet`. El orden en `fstab` sí está documentado y no toca la plataforma.
- **Si algún día hay TPM:** `systemd-cryptenroll --tpm2-device=auto` añade una llave más; después se borra la ranura del fichero.
- **Aprobada por:** el operador, el 2026-12-11.
- **SPEC:** 4.8.

## 2026-12-25

### R71. Skills de agentes: sin skills de terceros y comprobadas en el CI

- **Decisión:** no se usan skills de terceros salvo que sean imprescindibles. Antes de descargar o instalar una, la IA dice al operador cuál es, de dónde viene y qué ejecuta, y espera su aprobación; además, se audita. Las skills del repo (`.claude/skills/`) las comprueba `tests/unit/test_skills.py` en el job `lint`: formato del estándar Agent Skills (frontmatter con `name` igual a la carpeta y `description` de 1.024 caracteres como máximo), ninguna carpeta `scripts/` y ninguna señal de instrucciones escondidas (caracteres Unicode invisibles, bloques largos tipo base64, frases para saltarse las instrucciones). Una skill que necesite `scripts/` o dé un falso positivo lleva una excepción aprobada por el operador. Una skill se queda solo si aporta lo que el modelo no puede adivinar (reglas del repo, preferencias, datos); al cambiar de modelo se revisa si sigue haciendo falta.
- **Motivo:** una skill es código e instrucciones que el agente sigue con los permisos del usuario. En los registros públicos, el 26,1 % de las skills tiene al menos una vulnerabilidad, y las que llevan scripts tienen 2,12 veces más probabilidad de tenerla (arXiv 2601.10338); otro estudio confirmó 157 skills maliciosas entre 98.380 (arXiv 2602.06547). El test usa solo la biblioteca estándar y PyYAML, que ya está en `scripts/requirements-lint.txt`: no añade herramientas ni toca la imagen de Ansible.
- **Descartado:**
  - **El validador de referencia del estándar (`skills-ref`):** una dependencia más para comprobar tres campos.
  - **Un paso nuevo en `lint.yml`:** el paso de tests unitarios ya lo recoge.
- **Aprobada por:** el operador, el 2026-12-25.
- **SPEC:** 8.

### R72. Cada contenedor dice quién lo arranca: `start_mode`

- **Decisión:** todo contenedor y toda tarea de `svc_runner` tiene un modo de arranque, y solo hay dos:
  - **`always`** (por defecto): lo arrancan la máquina al encender y cada `apply`. Parado es una avería.
  - **`on_demand`**: parado hasta que alguien lo pida: el operador, o un temporizador si es una tarea con `schedule`. Un `apply` no lo arranca. Desde la R74, también lo arranca otro que lo necesite.
- **Servicio o tarea:** es una tarea si su unidad lleva `Type=oneshot`. Lo fija el rol, no el inventario. Un servicio no admite `schedule` (nadie lo pararía) y una tarea no admite `always` (termina).
- **El horario es del operador:** se escribe en el inventario, con el formato de systemd (`OnCalendar=`), y ningún rol trae una hora. Sin horario, la tarea no tiene temporizador y solo la lanza él; `plan`, `apply` y `check` lo dicen. Sustituye a `backup_time`, `backup_copy_minute` y `cron_time`, que se rechazan: ignorarlos dejaría las copias sin hacer.
- **La fuente de la verdad es código:** `tests/lifecycle/start-mode/cases.yml` tiene todos los casos y el CI los ejecuta con systemd y Podman de verdad. La regla está en un solo sitio, `plugins/filter/start_mode.py`, y la aplica Ansible en el `plan` y en el `apply`, antes de escribir nada. La página [`START_MODE.md`](START_MODE.md) sale de esos casos. No se toca salvo que falle o aparezca un caso nuevo; entonces se para y se analiza con el operador.
- **Motivo:** lo pide el operador: un `apply` arrancó una LiteLLM de DEV que tenía parada, y pgAdmin solo lo quiere cuando lo usa. Quiere una regla sin excepciones, igual para lo de hoy y lo de mañana, y que su comportamiento no dependa de la memoria de nadie.
- **Cómo, sin piezas nuevas:** `[Install]` y el temporizador son cosas independientes en systemd. Con Quadlet no vale `systemctl enable` (ni `enabled:` de Ansible): sus unidades son generadas, y el generador aplica la sección `[Install]` del fichero ([manual de Podman 4.9](https://docs.podman.io/en/v4.9.0/markdown/podman-systemd.unit.5.html), «Enabling unit files»). `state: restarted` de `ansible.builtin.systemd_service` arranca también lo que está parado, así que el rol pregunta antes con `systemctl is-active`.
- **Cómo lo hacen otros:** Nomad separa `service` de `batch` y solo deja que sea periódico lo segundo ([documentación](https://developer.hashicorp.com/nomad/docs/job-specification/periodic)).
- **Aceptado por el operador:**
  - Si a una tarea que lanzó su temporizador le llega otra vez su hora mientras trabaja, se repite una vez al terminar. Evitarlo pide `DeferReactivation=`, que no está en el systemd de Ubuntu 24.04.
  - Una fecha única que ya pasó no bloquea los demás `apply` de su rol: se avisa.
- **Descartado:**
  - **Tres valores (`always`, `manual`, `scheduled`):** la primera versión de esta decisión, del 2026-12-25. Permitía un `scheduled` sin temporizador; con el horario aparte, no se puede escribir.
  - **Un `task_type` en el inventario:** repetiría lo que ya dice `Type=oneshot`, y podría contradecirlo.
  - **Que el `apply` respete cualquier cosa parada:** un servicio caído en producción se quedaría caído sin avisar.
  - **Recordar si estaba en marcha antes de apagar:** Podman tampoco lo hace (`unless-stopped` es igual que `always`), y siempre parada es más previsible.
- **Por partes:** aquí, la regla para todos, y `on_demand` en LiteLLM, pgAdmin, la observabilidad, el servidor de copias y onlydev. Postgres, Firefly y su Data Importer la cumplen con `always` y **rechazan** `on_demand` hasta sus PR ([`ROADMAP.md`](ROADMAP.md)). El Data Importer y Firefly ya lo admiten (R74).
- **Aprobada por:** el operador, el 2026-12-25; con este modelo, el 2026-12-29; el horario solo en el inventario, el 2026-12-30.
- **SPEC:** 4.2.

## 2026-12-29

### R73. Las colecciones de Ansible, de su repositorio de Git y fijadas por commit, no de Galaxy (cambia R12)

- **Decisión:** `requirements.yml` baja `containers.podman` de su repositorio oficial de GitHub, fijada por el SHA del commit de su versión. `ansible.posix` se quita: nada del repo la usa.
- **Alcance:** el job `lint` (`requirements.yml`) y la imagen de Ansible (`execution-environment.yml`), con el mismo commit. En la imagen, `git` se instala solo en la fase que baja la colección y no llega a la imagen final. La imagen construida así (`sha-5f827d8`) sustituye a la anterior en `ansible-navigator.yml`; lo aprobó el operador el 2026-12-29.
- **Motivo: seguridad.** El caso, en breve:
  - **Qué pasó:** Ansible Galaxy, el registro público de colecciones, cerró el 2026-12-26 por un incidente de seguridad que confirmó su equipo ([aviso oficial](https://forum.ansible.com/t/galaxy-ansible-com-currently-down/47041)). La empresa que dice haberlo descubierto lo sitúa desde el 2026-12-07. A 2026-12-29, nadie ha dicho que se alterase ninguna colección.
  - **Cómo se vio aquí:** el job `lint` empezó a fallar con un 503. Eso solo pedía esperar; se cambia por lo siguiente.
  - **El riesgo:** Galaxy se fijaba por número de versión, y quien controle el registro puede servir otro contenido con el mismo número. El SHA de un commit identifica el contenido, como el digest de las imágenes (D6) y el SHA de las actions. Importa porque esa colección va también en la imagen de Ansible, que recibe la contraseña de KeePassXC.
  - **Si afectó a la plataforma:** no. La imagen en uso ese día (`sha-d44657e`) se construyó el 2026-12-02, antes de esa fecha, y el 2026-12-29 el operador comprobó que el código Python de su colección es idéntico, por SHA-256, al del commit oficial de la 1.21.2. Las cinco construidas entre el 21 y el 25 de diciembre no están fijadas en ningún sitio: no se usan.
- **Actualizaciones:** el aviso semanal del repo (workflow `image-updates`, lunes a las 10:00) mira también las colecciones, con `scripts/collection-updates.sh`. Avisa de una versión nueva y de una etiqueta que ya no apunta al commit fijado, que en una versión publicada es sospechoso. Antes no las miraba nadie. No depende de ninguna IA: es una action de GitHub con `git ls-remote`. El cambio sigue siendo un PR a mano.
- **Descartado:**
  - **El paquete `ansible` de PyPI:** trae unas 90 colecciones para usar un módulo.
  - **Esperar a que vuelva Galaxy:** no hay fecha, y no arregla el fallo de fondo.
- **Aprobada por:** el operador, el 2026-12-29.
- **SPEC:** 2.

## 2026-12-30

### R74. Lo que otro necesita se arranca con él, y se queda encendido (amplía R72)

- **Decisión:** si algo arranca y lo que necesita está parado, se arranca también, el de su instancia, y se queda encendido. Ejemplo: arrancar el importador `casa` enciende el Firefly `casa`, y este su Postgres.
  - **`on_demand`** pasa a ser: lo arranca el operador, su horario si es una tarea, u otro servicio o tarea que lo necesite.
  - **Nada se para por falta de uso.** Una tarea termina sola; un servicio lo para el operador con `systemctl --user stop`, sea `always` u `on_demand`.
  - **Postgres** no tiene por qué ser `always`. Lo admitirá en su PR.
  - **Parar algo que otros usan es un `stop` normal:** no se bloquea ni se pregunta. Quien no puede funcionar sin ello se para también; un servicio que solo lo usa sigue y da error hasta que vuelva; una tarea que lo está usando acaba con error.
- **De dónde sale:** del contrato que cada rol ya tiene (R56) y de `connects_to`. Nada nuevo en el inventario.
  - Su base está en Postgres (`database: postgres`): `Requires=`, `After=` y la espera a que esté sano (SPEC 4.3).
  - Cualquier otro de sus `providers`: `Wants=` y `After=`.
  - Una tarea: `Wants=`, `After=` y la espera.
  - Una instancia de `connects_to` que no es de sus `providers` solo comparte red: no se arranca.
- **Motivo:** con `on_demand`, abrir el importador con Firefly parado daba error, y había que saber de memoria qué arrancar antes y en qué orden. systemd ya sabe hacerlo.
- **Por qué `Wants=` en las tareas:** con `Requires=`, si lo que necesitan no arranca, ni se ejecutan y quedan «paradas, sin error», sin rastro. Con `Wants=` se ejecutan, fallan y `check` lo enseña.
- **Los casos** están en `tests/lifecycle/start-mode/cases.yml`, como los de la R72, y el CI los provoca de verdad. La tabla y el grafo, en [`START_MODE.md`](START_MODE.md), apartado 4.
- **Fuentes:** `Requires=`, `Wants=` y `After=`, en [systemd.unit de systemd 255](https://manpages.ubuntu.com/manpages/noble/man5/systemd.unit.5.html). Quadlet pasa `[Unit]` a systemd tal cual, y se nombra el `.service`: [Podman 4.9](https://docs.podman.io/en/v4.9.0/markdown/podman-systemd.unit.5.html).
- **El Data Importer admite `on_demand`:** al pararlo quedaba con error (137), porque su imagen pide `SIGQUIT` y no le hace caso. Con `--stop-signal=SIGTERM` termina con 0. Sin `SuccessExitStatus=`, que taparía errores de verdad.
- **Firefly también lo admite** (2026-12-31), y por lo mismo se para con `SIGTERM`: con `SIGINT`, la señal de su Compose oficial, quedaba con error (111) cada vez que se paraba.
- **Aceptado por el operador:**
  - Si paró Firefly y después falla el importador, systemd reinicia el importador, y con él Firefly.
  - Un `apply` que reinicia Firefly corta la tarea que esté trabajando dentro. Se ve como error.
- **La copia diaria arranca los Postgres que vuelca**, con `Wants=` y `After=`. Espera en `backup-prepare.sh`, y no en su unidad, para que el fallo diga qué Postgres no ha llegado: 5 minutos como mucho. Uno retirado falla enseguida.
- **La copia previa a un cambio de imagen (D11) se hace también con la aplicación parada, y al volver atrás:** se compara con la imagen de la unidad instalada. Tras cada copia correcta se apunta qué imagen había; si se vuelve a esa y no se puede copiar, el `apply` avisa y sigue, porque un Postgres roto no se puede volcar y no habría forma de volver. Con cualquier otra imagen, se para. La de volver atrás lleva su propio motivo, `pre-rollback`: con el mismo, volver atrás más de 7 días después borraba la buena.
- **Rehacer una red no deja a nadie parado** (aprobado el 2026-12-31). Para rehacerla se paran los contenedores que están en ella, y con ellos quien no puede funcionar sin ellos, que se quedaba parado. `quadlet_deploy` pregunta antes a systemd quién depende de ellos (`systemctl list-dependencies --reverse`, también en cadena), sin nombrar aplicaciones:
  - Los servicios que estaban en marcha se vuelven a arrancar al final, después de la comprobación de salud: si lo que necesitan no queda sano, no se arrancan (D11).
  - Con una tarea trabajando, el `apply` se niega y no cambia nada: cortada, puede dejar su trabajo a medias. Que se niegue también cuando un `apply` normal reinicia algo se descartó el 2026-12-31, por puntual: solo se hará si llega a molestar ([`ROADMAP.md`](ROADMAP.md)).
  - Por eso una tarea que trabaja dentro de otro contenedor tiene que declararlo: `tests/unit/test_app_contract.py` falla si no.
  - **Descartado: no copiar si un `apply` la paró por no estar sana.** No cubría pararla a mano ni un fallo al reiniciar, y dejaba sin copia una actualización hecha sobre algo ya parado.
- **Un `apply` que necesita una copia no se une a otra ya en marcha:** la espera, como mucho `backup_timeout` (2 h), y hace la suya.
- **Descartado: parar solo lo que nadie usa.** `always` y `on_demand` dicen quién arranca, no quién para. systemd no distingue quién arrancó algo, así que apagaría también lo que abre el operador; evitarlo pedía un interruptor por servicio y una unidad de gracia. Y ahorra poco: lo que más ocupa (pgAdmin, unos 240 MB) ya lo abre y lo cierra él. Con ello se descartan `StopWhenUnneeded=`, un `.target` como interruptor, «úsalo y déjalo como estaba» y la activación por socket (`systemd-socket-proxyd`).
- **Aprobada por:** el operador, el 2026-12-30; Firefly en `on_demand`, el 2026-12-31.
- **SPEC:** 4.2 y 4.3.
