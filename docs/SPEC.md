# Especificación: plataforma Podman + Ansible

Versión 1.11 · 5 de noviembre de 2026 · Operador: @Jau

Los cambios respecto a la versión 1, con su motivo, están en [`DECISIONS.md`](DECISIONS.md).

Este documento es la fuente de verdad del proyecto. Los cambios se hacen por pull request, como cualquier otro fichero.

## 1. Rol y reglas de trabajo

Eres el ingeniero que implementa esta plataforma para un operador único. Eres experto en Ansible, Podman (rootless, Quadlet, systemd), Linux, GitHub Actions y seguridad. Este documento es la especificación completa: lo que no esté aquí no está decidido.

**Reglas**

1. **No reabras decisiones cerradas** (sección 3). Si detectas un fallo real en una, explícalo con evidencia y espera aprobación antes de cambiarla.
2. **Verifica contra la documentación oficial** de la versión exacta que se usa (Podman 4.9 en el servidor, no la última). Si una opción no existe en esa versión, no la uses. No inventes módulos, opciones ni parámetros: si no puedes confirmarlos, dilo.
3. **Nunca toques producción.** Trabajas en el repositorio y abres pull requests. El `apply` en servidores lo ejecuta solo el operador.
4. **Nunca escribas secretos** en el repo, en logs, en el chat ni en ejemplos. Usa nombres de secretos y valores ficticios.
5. **Trabaja por fases** (sección 6). Un PR por fase o subfase, pequeño, con su criterio de hecho comprobado. No avances de fase sin aprobación.
6. **Simplicidad primero.** El operador es una sola persona. Antes de añadir una herramienta o capa, justifica por qué no basta con lo que ya hay.
7. **Marca tus supuestos.** Si algo es inferencia y no está verificado, escríbelo así en el PR.
8. **Pregunta antes de decidir** lo que figura como abierto (sección 7). Propón una opción con su motivo, no la implantes por tu cuenta.
9. **Idioma:** documentación y mensajes en español; código, nombres de variables y commits en inglés.

## 2. Contexto y entorno

**Objetivo:** una plataforma estándar y mantenible por una persona para desplegar, actualizar y vigilar servicios en contenedores Podman gestionados por systemd, con Ansible desde un nodo de control.

**Principio rector:** la IA propone, código determinista ejecuta y un humano aprueba lo irreversible.

**Solo software libre y gratuito:** herramientas oficiales de código abierto y sin coste. En Ansible, la versión comunitaria (ansible-core, ansible-navigator, ansible-builder, ansible-runner y colecciones de la comunidad, desde su repositorio de Git, R73). Nada de Red Hat Ansible Automation Platform, Automation Hub ni imágenes que pidan suscripción.

**Máquinas**

| Rol | Equipo | Sistema | Podman | Notas |
| --- | --- | --- | --- | --- |
| Nodo de control y servicios personales (PRO) | Portátil, solo CPU, 16 GB RAM | Fedora Atomic Sway 45 (desde el 2026-12-01) | El de Fedora 45 (Podman 6) | Ejecuta Ansible y KeePassXC. Desde la versión 1.2 aloja también el Postgres principal y las aplicaciones personales, disponibles sin conexión (R18). Disco cifrado: **no volver a preguntar**. Aloja la VM DEV |
| DEV | VM dentro del portátil | Fedora 45 x86_64 (no Atomic, desde el 2026-12-02) | 6 (dnf) | Probar cada cambio antes de producción. El operador despliega a mano desde la rama del PR; opencode con IA local solo ejecuta pruebas. Sin credenciales de producción. No lleva la versión de Podman del servidor: Podman 4.9 lo prueba el CI (`lifecycle`, Ubuntu 24.04), R64 |
| Servidor principal | Servidor ARM64 con GPU (CUDA 13) | Ubuntu 24.04, la versión de su fabricante | **4.9** | Docker con vLLM. Destino de las copias de backup (4.11). Se trata como **no fiable**: solo guarda datos cifrados en origen, salvo la observabilidad, que guarda en un disco cifrado (4.8, R62). Se queda en Ubuntu 24.04: es el único sistema que admite su fabricante |
| Servidor opcional | x86 con GPU | Fedora Atomic Sway 44 | 5 (6 con Fedora 45) | Parado. Solo se usará si hace falta. El diseño no debe depender de él |

**Excepción Docker en el servidor principal:** vLLM corre en Docker porque Podman 4.9 no ve la GPU con CUDA 13 (comprobado por el operador). Fuera de alcance de migrar.

**Red:** todo va por Tailscale. Ningún puerto expuesto a internet. Cada servicio publica en las direcciones y puertos que el operador escribe en el inventario (R55); lo habitual es `127.0.0.1`, y lo que haya que alcanzar desde otra máquina, con `tailscale serve`.

**Prioridad de servicio:** best effort. Lo primero es la integridad de los datos y la sencillez de recuperación, por delante de la alta disponibilidad.

**Servicios previstos:** Postgres (una o más instancias por máquina: la principal en el portátil y, cuando sus servicios lo necesiten, otra en el servidor principal), Firefly III, LiteLLM (ya funcionando contra vLLM), pgAdmin 4 para administrar Postgres (R37), instancias de OpenClaw, SearXNG, un servicio de audio y proyectos propios (por ejemplo `rag`) que publican imagen.

## 3. Decisiones cerradas (no reabrir)

| # | Decisión |
| --- | --- |
| D1 | Todos los contenedores Podman se gestionan con systemd mediante **Quadlet**, rootless |
| D2 | Despliegue con **Ansible** desde el portátil, ejecutado con **ansible-navigator** y una imagen de entorno de ejecución (Execution Environment) en Podman |
| D3 | **Un solo usuario de servicio** en cada máquina que aloja servicios (variable `service_user`, por defecto `svc_runner`), con `loginctl enable-linger`. Ansible entra por SSH con el usuario del operador y cambia al de servicio. Un segundo usuario solo se añadirá si se cumple un disparador (sección 7) |
| D4 | **Plantillas Quadlet nativas por servicio** (`.container.j2`, `.network.j2`, `.volume.j2`), sin un lenguaje intermedio propio en YAML |
| D5 | **Compatibilidad mínima: Podman 4.9.** Ver la sección 4.3 |
| D6 | **Imágenes fijadas por digest**, nunca etiquetas móviles. Para imágenes multiarquitectura se fija el digest del índice (manifest list) y se comprueba que incluye `linux/arm64` |
| D7 | **Secretos:** KeePassXC es la copia maestra; los secretos de Podman son el mecanismo de entrega. Lookup propio que invoca `keepassxc-cli`, la herramienta oficial de KeePassXC. Ver la sección 4.5 |
| D8 | **Un Postgres por máquina que lo necesite.** En una misma máquina pueden convivir varias instancias (por ejemplo, una de test), cada una con su nombre, su volumen y sus redes. Cada aplicación tiene **su base, tres grupos sin LOGIN (`_owner`, `_writer` y `_reader`) y usuarios a demanda** ([`POSTGRES.md`](POSTGRES.md)). **Sin replicación entre máquinas:** la protección son los backups (4.11). Modificada en las versiones 1.2 (R18) y 1.5 (R33) |
| D9 | **Una red por consumidor de Postgres**, todas con `isolate=true` (comprobado que funciona en el servidor principal) |
| D10 | **Cortafuegos: firewalld** en todos los servidores. Nada de ufw. Se aplica en la fase 1b |
| D11 | **Servicios con datos sin rollback automático de imagen.** Si falla el healthcheck tras un cambio, se detiene y se avisa para intervención humana |
| D12 | **GitHub**: el repo de código es público (R54); el repo de datos y **GHCR**, privados |
| D13 | **Tags y commits firmados con la clave SSH** del operador, servida por el agente SSH de KeePassXC |
| D14 | Claude solo accede al repositorio y abre pull requests. opencode con IA local solo en DEV. **Ninguna IA ejecuta el `apply`** |
| D15 | La dirección y el puerto de vLLM son **parámetros** (`vllm_host`, `vllm_port`), nunca valores fijos en el código |

## 4. Arquitectura técnica

### 4.1 Estructura del repositorio

```text
(raíz del repo)/
  deploy.sh                    # plan | apply | secrets
  ansible-navigator.yml
  ansible.cfg                  # rutas de plugins y roles
  execution-environment.yml    # imagen de Ansible (ansible-builder)
  inventory.example/           # datos inventados para el CI y como plantilla; el real, en el repo de datos (4.13)
  plugins/lookup/kdbx.py       # lookup propio que invoca keepassxc-cli
  roles/
    host_base/                 # usuario de servicio, linger, firewalld
    service_user/              # solo lee: carpeta, ids y entorno del usuario de servicio, para los demás roles
    quadlet_deploy/            # copia, valida y activa Quadlets
    user_units/                # instala o quita un temporizador de systemd del usuario de servicio
    start_mode/                # la regla de quién arranca cada contenedor, antes de escribir nada (R72)
    tailscale_serve/           # expone puertos de la máquina por Tailscale (4.4)
    podman_secrets/            # exige los secretos de Podman que necesita un rol (4.5)
    postgres/  firefly/  ...   # un rol fino por servicio con sus plantillas
  playbooks/
  scripts/                     # utilidades de CI: render y validación de Quadlets
  tests/                       # fixtures y pruebas de CI
  docs/  SPEC.md  VISION.md  ROADMAP.md  DECISIONS.md  COMPATIBILITY.md  SECRETS_INVENTORY.md
  docs/services/               # lo propio de cada servicio (firefly.md…); lo común, en SPEC y POSTGRES.md
  CLAUDE.md
```

`CLAUDE.md` resume para cualquier agente las reglas de la sección 1 y las prohibiciones de la sección 8, y dice qué leer para cada tarea. Cada rol de servicio puede tener el suyo, corto, con lo propio de ese servicio.

### 4.2 Despliegue de Quadlets

El rol `quadlet_deploy`, para cada servicio:

1. Renderiza las plantillas en un directorio temporal del servidor.
2. Las valida con el generador de Quadlet del propio servidor antes de instalarlas: `QUADLET_UNIT_DIRS=<temporal> /usr/lib/systemd/system-generators/podman-system-generator --user --dryrun`. Esa ruta y esa variable están documentadas en el manual de Podman 4.9 de Ubuntu 24.04.
3. Si es válido, las copia a `~/.config/containers/systemd/` del usuario de servicio.
4. Ejecuta `daemon-reload` y reinicia solo lo que cambió, mediante handlers con `ansible.builtin.systemd_service` y `scope: user`. Hay que gestionar `XDG_RUNTIME_DIR` al cambiar de usuario.
5. Una red cuyo fichero cambia **se vuelve a crear**: Podman no modifica una red que ya existe, así que sin eso el cambio no tendría efecto. Para ello se paran y se arrancan los contenedores que la usan, y los que se paran con ellos (R74); el `plan` lo anuncia. Si una tarea está trabajando con alguno, el `apply` se niega antes de cambiar nada. Una red que el rol ya no quiere se borra. Una red no guarda datos; un volumen sí, y nunca se toca así (R59).
6. Al destruir un servicio, elimina el `.container` pero **nunca el `.volume`**, salvo purga explícita.
7. Arranca y reinicia según su **modo de arranque** (R72, [`START_MODE.md`](START_MODE.md)): `always` (por defecto) u `on_demand`, y `schedule` si es una tarea. Solo `always` lleva `[Install]`. Un `apply` no arranca lo que está en `on_demand` y parado, salvo que lo necesite algo que ese `apply` arranca o reinicia (R74). Lo que no vale se rechaza en el `plan`, antes de escribir nada.

Un segundo `apply` sin cambios debe dar **cero cambios** (idempotencia).

### 4.3 Compatibilidad con Podman 4.9

Esta sección debe copiarse a `docs/COMPATIBILITY.md`.

- **Prohibido** usar funciones de Quadlet posteriores a 4.9. En concreto, `Notify=healthy` y los ficheros `.pod` llegaron con Podman 5.0. Cualquier clave se comprueba en la documentación de 4.9.
- **Dependencias entre servicios** (R74, [`START_MODE.md`](START_MODE.md), apartado 4):
  - **Su base está en Postgres** (Firefly): `Requires=` y `After=` más un `ExecStartPre` que espere, con tiempo máximo, a que esté sano. Fija `TimeoutStartSec` explícito. Comprobado en 4.9 (sección 7).
  - **Usa otro contenedor de la plataforma** (el Data Importer, Firefly; pgAdmin, Postgres): `Wants=` y `After=`.
  - **Una tarea:** `Wants=` y `After=` más la misma espera, para que un fallo se vea.
- **Red rootless:** en 4.9 la salida al exterior de las redes rootless usa slirp4netns. Podman 5.0 cambió a pasta y Podman 6 elimina slirp4netns. Por eso **ninguna plantilla lleva opciones de slirp4netns ni de pasta**: así el cambio de versión no toca el código.
- **Al actualizar el servidor principal a Podman 5 o superior:** se sustituye el patrón de espera por `Notify=healthy` en un único sitio de las plantillas.
- **El generador de 4.9 no basta para hacer cumplir estas reglas:** acepta `Notify=healthy` e ignora los `.pod` sin error. El CI añade una comprobación de política propia (`scripts/quadlet_policy.py`). Detalle en `docs/COMPATIBILITY.md`.

### 4.4 Redes y Postgres

- **Redes dentro de una máquina ([`NETWORK.md`](NETWORK.md), la fuente de verdad):** una por cada pareja de instancias que se hablan, `<entorno>-<quien conecta>-<destino>-net` (por ejemplo `prod-ff-casa-pg-main-net`), solo para esos dos contenedores. **Interna** (`Internal=true`: sin salida a internet, a la red de casa ni al host; y `DNS=127.0.0.1`, para que tampoco salgan consultas de DNS) y con `Options=isolate=true` (D9). **Sin subred fija:** la elige Podman, sin solaparse con sus otras redes, y Ansible la lee para `pg_hba.conf` (R45). Dentro de la pareja se encuentran por el nombre del contenedor.
- El contenedor de Postgres se une a la red de cada aplicación que se le conecta, y solo a las suyas: con varias instancias en la misma máquina no hay una red común. Las aplicaciones no se ven entre sí. Sin ninguna, `Network=none` (R30).
- En Postgres, el modelo de [`POSTGRES.md`](POSTGRES.md): una base y tres grupos por aplicación y usuarios a demanda. En `pg_hba.conf`, generado desde el inventario, los usuarios de una base solo se admiten en esa base y desde la subred de la red de cada aplicación que la nombra en su `pg_hba` ([`NETWORK.md`](NETWORK.md), apartado 4). El superusuario y `backup` nunca entran por TCP, salvo el superusuario desde la red de pgAdmin (R37).
- Postgres **no publica puertos** en el host.
- **Red de una instancia (R59):** la decide el operador en su bloque `networking`: `inbound`, quién entra desde fuera de la máquina; `connects_to`, con qué otras instancias de la misma máquina habla; `egress`, a dónde sale de la máquina. Lo que no se escribe está cerrado: sin nada, `Network=none`. `connects_to` lo escribe solo quien inicia la conversación, entre dos instancias cualesquiera de la máquina, y cada pareja tiene su red, como la de arriba. Postgres no inicia conexiones. Hacia Postgres, la aplicación dice además en qué bases entra, en `pg_hba` (fuera de `networking`). El rol de la aplicación declara lo que necesita para funcionar (R56; [`services/README.md`](services/README.md), apartado 9), y el `plan` se para si falta. Las reglas, los casos y el orden de los `apply`: [`NETWORK.md`](NETWORK.md). La red del host sigue prohibida.
- **Salida (R59):** la decide el operador en `networking.egress` de cada instancia: nada, ningún sitio; una lista de direcciones o rangos IPv4, solo a esos; `true`, a todo. Es una red propia del contenedor, sin ruta por defecto y con una ruta por destino, y sin DNS, o una red corriente si es a todo ([`services/README.md`](services/README.md), apartado 4). Limitar a unos destinos necesita netavark 1.7.0 o posterior: donde no lo hay (Ubuntu 24.04), la red sale a todo, y la plataforma lo avisa al aplicar y lo cuenta como problema en `check` ([`COMPATIBILITY.md`](COMPATIBILITY.md)). El contenedor que envía las copias sale así solo a la IP del servidor de copias. Filtrar la salida por nombre de dominio queda para una fase posterior.
- **Exposición (R55, R59):** cada aplicación publica donde diga su lista `networking.inbound.publish` del inventario, con el formato de Podman y Docker, `<dirección>:<puerto>:<puerto interno>`, los tres obligatorios ([`services/README.md`](services/README.md), apartado 4). La dirección y el puerto los decide el operador; lo habitual es `127.0.0.1` y puertos desde el 18100. Para alcanzar un servicio desde otra máquina se recomienda `tailscale serve --bg --tcp=<puerto> tcp://localhost:<puerto>`, que aplica Ansible, antes que publicar en la IP de Tailscale: un servicio de usuario no puede esperar limpiamente a que esa interfaz tenga dirección, y puede fallar al arrancar.
- **Plan de puertos (R63):** `17xxx` en DEV y `18xxx` en prod; infraestructura del x000 al x099 y un bloque de 10 por aplicación desde el x100. Los puertos de las instancias los escribe el operador y Ansible los comprueba ([`NAMING.md`](NAMING.md), apartado 10).

### 4.5 Secretos

- **Copia maestra:** `infra-pro.kdbx` en el portátil, con rutas `<instalación>/<secreto>`. En DEV, `infra-dev.kdbx` con las mismas rutas y valores ficticios. La bóveda personal nunca se toca.
- **Nombre de la instalación (R42):** `infra_site` en el repo de datos (por ejemplo `laperl`), obligatorio, igual en dev y prod y distinto en cada instalación. Es el grupo de KeePassXC de sus secretos; no hay ningún grupo fijo en el código. El lookup lista el grupo antes de leer y se para si la entrada falta o si su título está repetido.
- **Lectura:** lookup propio `plugins/lookup/kdbx.py` que invoca `keepassxc-cli show -q -s -a password <base> <entrada>`, instalado en la imagen de Ansible. `deploy.sh secrets` pide la contraseña maestra con `read -s` y la pasa por la **entrada estándar** del contenedor de la imagen de Ansible, lanzado con `podman run -i` y no con ansible-navigator, que escribiría las variables de entorno en un fichero (R11 en `DECISIONS.md`). Dentro del contenedor queda como variable de entorno solo de ese proceso; el lookup se la entrega a `keepassxc-cli` por la entrada estándar, **nunca como argumento** (los argumentos son visibles en la lista de procesos). Nunca se escribe en disco ni en logs. Cada consulta vuelve a descifrar la base, lo que es aceptable porque solo ocurre al crear o rotar secretos. No se usa la colección `viczem.keepass`.
- **Sustituible:** el lookup es la única pieza que sabe cómo se leen los secretos. Si `keepassxc-cli` no convence, se cambia su implementación (por ejemplo, a la librería pykeepass) sin tocar playbooks ni roles.
- **Creación:** `deploy.sh secrets` (playbook `secrets`), máquina a máquina con `--limit`. Instala cada secreto declarado en `infra_secrets` como `<entorno>-<nombre>` en las máquinas de su grupo. Pide también la contraseña de sudo de esa máquina, que viaja por la entrada estándar como la maestra (R29). Usa `containers.podman.podman_secret` con `no_log: true`. Solo se lee KeePassXC si el secreto **no existe** en el servidor o si se pide rotarlo. Un despliegue normal no pide la contraseña.
- **El lookup va siempre en los argumentos de la tarea, nunca en `loop:`.** Comprobado en la fase 0 (`tests/ee/`): con `when:` falso, Ansible no evalúa el lookup de los argumentos, pero `loop:` se evalúa antes que `when:` y el lookup se ejecutaría igualmente.
- **Entrega:** como fichero en `/etc/secrets/` (`Secret=nombre,type=mount,target=/etc/secrets/<nombre>,mode=0400`), nunca bajo `/run`: con la raíz en solo lectura el contenedor no arranca (R67, [`COMPATIBILITY.md`](COMPATIBILITY.md)). Para Postgres, `POSTGRES_PASSWORD_FILE`. Variables de entorno solo si la aplicación no admite fichero, como secretos de Podman de tipo variable (`type=env`): LiteLLM, que solo lee sus claves del entorno (R66).
- **Riesgo residual conocido:** Podman guarda los secretos en el disco del servidor sin cifrar, porque es el único driver disponible.
- **Rotación en Postgres:** para el superusuario, primero `ALTER ROLE` en la base y después el secreto, porque su secreto solo se lee al crear la base. Para los usuarios de las aplicaciones, primero el secreto (`--rotate`), después `apply postgres`, que fija la contraseña desde el secreto (R45), y por último reiniciar el consumidor.
- **Inventario:** `docs/SECRETS_INVENTORY.md` con nombre, ruta en KeePassXC, consumidores y política de rotación. Nunca valores.

### 4.6 Cortafuegos

Se aplica en la fase 1b, empezando por una auditoría de solo lectura (R20).

- firewalld con backend nftables en los servidores. En el servidor principal: instalarlo y desactivar ufw si está activo. Docker se integra con firewalld creando su propia zona.
- Entrada: solo por `tailscale0`, incluido SSH. Gestionado por Ansible.
- Nunca vaciar el conjunto de reglas completo (`flush ruleset`): borraría las de Docker y las de netavark.
- **Control de salida de los agentes:** diferido a la fase de OpenClaw (sección 6).

### 4.7 Excepción Docker

vLLM sigue en Docker y Ansible no lo gestiona en esta etapa, como el reconocimiento de voz. LiteLLM los alcanza por parámetros (D15): la dirección y el puerto de cada uno, en la lista de servidores de modelos de la máquina (`litellm_model_servers`, R66), porque hay más de uno. Publican también en la dirección del puente de Docker, y LiteLLM sale hacia ella. Hoy LiteLLM usa solo clave maestra; su Postgres (necesario para las virtual keys) llegará en la fase 4b, como una instancia en el servidor principal (D8), en su disco interno (R66).

### 4.8 Observabilidad

Métricas y logs de todas las máquinas, guardados en un almacén que hoy está en el servidor principal y puede moverse a otra máquina (R62). Cómo funciona, con su diagrama: [`OBSERVABILITY.md`](OBSERVABILITY.md). Se instala desde cero; el Prometheus, el Grafana y los exporters que hoy corren en Docker en el servidor se apagan cuando lo nuevo funcione.

- **Almacén, hoy en el servidor principal:** VictoriaMetrics (métricas) y VictoriaLogs (logs), una instancia de cada una, como contenedores Quadlet de `svc_runner` (D1, D3), con imagen por digest. Sin base de datos externa: cada una guarda sus datos en su directorio. Se consultan con la interfaz web que trae cada una; Grafana, solo si un día se echa en falta. Cada aplicación trae su cuadro de mando como código, que se ve en la web de VictoriaMetrics, y sus búsquedas de logs en su página (R65).
- **Retención:** 1 año de métricas y 90 días de logs, como parámetros del inventario.
- **Dónde se guardan:** en un directorio que es parámetro del inventario. Su sitio definitivo es un disco USB externo cifrado con LUKS2, que el operador prepara a mano ([`OPERATIONS.md`](OPERATIONS.md), apartado 6): se abre solo al arrancar con un fichero de clave del servidor (no tiene TPM, R70) y, en cualquier otra máquina, con una clave de recuperación; las dos, guardadas en KeePassXC. Ansible no formatea ni cifra discos: comprueba que el directorio está montado y, si está configurado como cifrado, que lo está. Mientras no haya disco, el directorio vive en el disco interno y solo recibe lo del propio servidor.
- **Todo va de cada máquina al almacén**, nunca al revés: el almacén no se conecta a ninguna máquina y estas no abren puertos. Expone solo las rutas de entrada y las interfaces web, en `127.0.0.1` y con `tailscale serve` (R25). Cada máquina conoce solo la dirección del almacén, un parámetro del inventario: mover el almacén o añadir una máquina no cambia el diseño.
- **Los agentes de cada máquina, en contenedores Quadlet de `svc_runner`** (R62): la misma instalación en cualquier Linux con systemd y Podman, sin paquetes del sistema ni cambios en la imagen base (Fedora Atomic).
  - **`node_exporter`** (`<entorno>-obs-node`): las métricas de la máquina, solo en `127.0.0.1`, viendo el host como documenta su proyecto para un contenedor (red, procesos y `/` en solo lectura). Las métricas por contenedor (`prometheus-podman-exporter`) quedan fuera de la fase 3 y se deciden con las alertas.
  - **`vmagent`** (`<entorno>-obs-agent`): las lee y las envía. Si el almacén no está alcanzable, las guarda en una cola en disco con tamaño máximo y las manda en bloque al volver la conexión: no se pierden datos ni se reintenta sin pausa.
  - **Fluent Bit** (`<entorno>-obs-journal`): lee el journal en solo lectura y lo envía. Recuerda por dónde iba (un cursor) y guarda en disco lo que el almacén aún no ha recibido.
  - Los tres van con la red del host (el almacén puede estar en la misma máquina, en `127.0.0.1`), sin capacidades y sin secretos; `node_exporter` y Fluent Bit, sin etiqueta de SELinux. Son excepciones aprobadas a la política de los contenedores (R62).
  - **Del host, solo dos cosas:** permiso de lectura del journal para `svc_runner` (una ACL de `tmpfiles.d`, como systemd se la da a `adm` y `wheel`) y, donde haya `nvidia-smi`, un temporizador systemd que deja los valores de la GPU en un fichero que lee `node_exporter`.
  - Las métricas propias de una aplicación, si las publica, salen por un puerto que la aplicación publica en `127.0.0.1`, como su web, y `vmagent` las lee de ahí: la aplicación no necesita `egress` ni otra red ([`OBSERVABILITY.md`](OBSERVABILITY.md), apartado 4).
- **Logs:** cada contenedor lleva `LogDriver=journald`, sea cual sea el valor por defecto de Podman en la máquina, y lo exige la política de `tests/quadlet` (R60). Las aplicaciones escriben sus registros en la salida estándar.
- **Los logs del portátil llevan datos personales.** Solo se envían cuando el directorio del servidor está en el disco cifrado.
- **Fuera de esta fase:** alertas, trazas y el análisis con IA (fase 6). Las dos bases tienen una API HTTP de consulta, que es por donde entrará la fase 6.

### 4.9 Endurecimiento de contenedores de agentes

Para OpenClaw, SearXNG y el servicio de audio: `NoNewPrivileges=true`, `DropCapability=ALL` (y añadir solo lo imprescindible), `ReadOnly=true` donde se pueda con volúmenes o tmpfs para escrituras, límites de memoria, y **nunca** el socket de Podman o de Docker ni red de host. Comprobar que cada clave existe en Quadlet 4.9.

### 4.10 deploy.sh

- `deploy.sh plan <playbook> [--env dev|prod] [--limit]`: ejecuta `--check --diff` y muestra el plan.
- `deploy.sh apply <playbook> [--env dev|prod] [--limit]`: aplica. Lo lanza solo el operador, también en DEV.
- `deploy.sh secrets [--env dev|prod] [--rotate nombre]`: pide la contraseña de KeePassXC y crea o rota secretos. Con `dev` usa `infra-dev.kdbx`.
- `--confirm-drop <instancia>`, solo con `apply postgres`, confirma que se borran todas sus bases. `--retire <instancia>`, con `apply` y cualquier playbook por instancias, retira esa instancia conservando sus datos. `--purge <instancia>`, con `apply` y un playbook que sepa purgar, la retira y después **borra** sus volúmenes y sus secretos propios, tras copiar los volúmenes (`reason=pre-purge`); si la copia no se puede hacer, no borra nada (R57) ([`services/INSTALL.md`](services/INSTALL.md), apartados 10 y 11; [`POSTGRES.md`](POSTGRES.md), sección 7). Quedan en el registro, junto al playbook.
- `--env` vale `prod` por defecto. Con `prod`, antes de `plan` o `apply` comprueba que el checkout es un **tag firmado** válido (`git verify-tag`). Con `dev` se despliega desde la rama del PR, sin tag.
- `secrets --env prod` también exige el tag firmado: el playbook que se ejecuta recibe la contraseña maestra.
- `apply --env prod` pide además escribir `prod` en un terminal interactivo. Sin terminal, se rechaza.
- Con `prod`, el checkout tiene que estar limpio (sin cambios ni ficheros sin seguimiento).
- Desde la fase 1c, el inventario se lee del **repo de datos** (4.13), cuya ruta está en `~/.config/infra-podman/deploy.conf` (`data_repo`), también en DEV. Con `prod`, ese repo tiene que estar limpio y su último commit firmado por una clave de `allowed_signers` (`git verify-commit`), además del tag firmado del código.
- Cada ejecución deja una línea en un registro local (`~/.local/state/infra-podman/deploy.log`): fecha, entorno, acción, playbook, tag o rama, commit del repo de datos, hosts y resultado, incluidos los rechazos.

### 4.11 Backups

Sin réplica entre máquinas: una réplica copia también los errores, como un borrado equivocado, una migración rota o un ransomware (R18).

- **Herramienta:** restic (R19). Cifra en origen y la clave de cada repositorio vive en KeePassXC.
- **Qué se copia:** todas las bases de cada instancia, una a una, con el rol `backup` de solo lectura ([`POSTGRES.md`](POSTGRES.md)), y sus roles sin contraseñas; **lo que declare cada aplicación** y el operador active por instancia, que puede ser nada: un volumen entero o lo que saque una orden propia de la aplicación ([`services/README.md`](services/README.md), apartado 8); y el **repo de datos** del operador (4.13), a partir de la copia que `deploy.sh` deja en `/var/lib/infra-podman/data-repo` tras cada ejecución correcta (R43).
- **Cómo (fase 1e1, R43):** un contenedor Quadlet de un solo uso (`<entorno>-backup`), arrancado por su temporizador, por el operador o por un `apply` que necesita una copia antes de cambiar algo. Arranca su Postgres si está parado (R74). Antes de arrancarlo, el propio servicio vuelca las bases en una carpeta temporal. El contenedor, sin red, guarda una copia por cosa con las etiquetas `site` (el nombre de la instalación, R42), `env`, `app`, `type` y `reason` (`daily`, `pre-upgrade`, `pre-rollback`, `pre-drop` o `pre-purge`) y la ruta `<app>/<tipo>/<nombre>`. Al terminar, se borran los volcados sin cifrar y se escribe un resumen para el aviso.
- **Avisos:** si una copia falla o la última correcta tiene más de 36 horas, una notificación en el escritorio del operador (un temporizador en su sesión). Para la copia externa: si falla, si pasan más de 7 días sin una correcta o si el servidor pasa del 80 % de su tope (R44). Todo queda en journald, sin secretos.
- **En el portátil:** un temporizador de systemd de usuario, **una vez al día** y con `Persistent=true` para ponerse al día si el portátil estaba apagado, vuelca cada base con `pg_dump` y lo guarda, con lo que declaren las aplicaciones, en un repositorio restic local, en el disco cifrado.
- **Copia externa (fase 1e2, R44):** cada hora, si el servidor principal responde por Tailscale, un contenedor de un solo uso (`<entorno>-backup-copy`) copia con `restic copy` las copias que falten a un **rest-server de restic en el servidor principal** (`<entorno>-backup-server`), en modo `--append-only`: el portátil puede añadir copias pero no borrarlas. El contenedor solo ve el repositorio local cifrado, en solo lectura. El servidor publica en `127.0.0.1:18000`, no tiene salida a ninguna red (R58), se expone con `tailscale serve` (R25), pide usuario (`infra_site`) y contraseña, y cada instalación solo entra en su carpeta, `<instalación>/<entorno>-<máquina>`. Tope de tamaño (`--max-size`) en el repo de datos. Para recuperar los datos basta la clave de restic: las copias se leen también directamente del volumen del servidor principal. **Retención (R26, R28):** automática solo en el repositorio local del portátil: 7 copias diarias, 12 mensuales y 5 anuales, por separado para cada motivo (`reason`), y todas las de los últimos 7 días, de forma que una copia diaria nunca borra la hecha antes de un cambio de imagen. En el servidor principal no se borra nada en la fase 1: borrar exige la clave del repositorio, que no debe vivir en un disco sin cifrar; se decide más adelante con el tamaño real.
- **El servidor principal no necesita disco cifrado para esto:** solo recibe datos cifrados. Puede usar un disco USB externo por capacidad.
- **restic y rest-server** corren como contenedores Quadlet (D1), fijados por digest.
- **Pérdida aceptada:** lo hecho desde la última copia diaria; y si se pierde el portátil, desde el último contacto con el servidor principal.
- **Restauración:** se prueba al cerrar la fase 1, desde la copia local y desde la del servidor principal. Con `--exclude-xattr '*'` (`docs/COMPATIBILITY.md`).


### 4.12 Nombres y etiquetas

Para saber de un vistazo de quién es cada contenedor, red o volumen, para qué sirve y de qué entorno es, sin herramientas nuevas (R22).

**Nombres:** la norma completa, de obligado cumplimiento, está en [`NAMING.md`](NAMING.md) (R48, R49, R50). En resumen:
- **Toda aplicación va por instancias** (R48), cada una con su base, red, puerto, secretos y volumen ([`services/README.md`](services/README.md)).
- **Un identificador por instancia,** `<corto>-<instancia>`: `ff-laptop`, `pg-laptop`.
- **En las máquinas, el entorno va delante:** `prod-ff-laptop`, `prod-pg-laptop-data`, `prod-ff-laptop-pg-laptop-net`.
- **Dentro de Postgres, `_` en lugar de `-`:** `ff_laptop`.
- **Secretos:** KeePassXC sin entorno (`ff-laptop-db-password`); Podman, con el entorno delante (`prod-ff-laptop-db-password`).
- **Ficheros Quadlet:** se llaman como el objeto (`prod-ff-laptop.container` crea `prod-ff-laptop.service`). Siempre se fijan `ContainerName=`, `NetworkName=` y `VolumeName=`.

**Etiquetas:** todo contenedor, red y volumen lleva:
- `infra.env` (`prod`, `dev`);
- `infra.app` (`pg-main`, `ff-laptop`…);
- `infra.component` (`db`, `app`, `backup`…);
- `infra.managed-by=infra-podman`.

Sirven para filtrar, por ejemplo `podman ps --filter label=infra.app=ff-laptop` o `podman volume ls --filter label=infra.env=prod`. Es la misma idea que las etiquetas recomendadas de Kubernetes (`app.kubernetes.io/name`, `component`, `managed-by`), sin Kubernetes.

**CI:** a partir de la fase 1, la política de Quadlet del CI rechaza los objetos sin nombre explícito, sin prefijo de entorno o sin estas etiquetas.

### 4.13 Código y datos

Desde la fase 1c (R38):

| Qué | Dónde | Quién lo cambia |
| --- | --- | --- |
| **Código:** roles, plantillas, playbooks, `deploy.sh`, CI, documentación, digests de imágenes (`images.yml`) e `inventory.example/` con datos inventados | Este repo, en GitHub. Publicable | Claude por PR; el operador mergea y firma el tag |
| **Datos:** inventario de cada entorno (`inventory/dev/`, `inventory/prod/`): máquinas, aplicaciones, instancias, bases, usuarios y configuración de cada aplicación | **Repo git de datos, solo en el portátil** (`~/infra-podman-data`), en el disco cifrado, sin remoto en GitHub. Todos sus commits firmados | Solo el operador. Cada PR de código dice qué hay que añadir en él |
| **Secretos** | KeePassXC (4.5) | Solo el operador |

- **Copia de seguridad del repo de datos:** los backups de 4.11 (local y servidor principal, cifrados).
- **CI:** valida el código con `inventory.example/` y los inventarios de `tests/`. Los datos reales los valida `deploy.sh plan`.
- Claude nunca ve el repo de datos.
- **Estructura:** la de [`inventory.example/`](../inventory.example/README.md), dentro de una carpeta `inventory/`. Un repo de datos por proyecto: la carpeta `ansible/` del operador puede tener otros.
- `deploy.sh` exige que `data_repo` sea la raíz de su propio repo git y que ninguno de los dos repos contenga al otro. En DEV acepta datos sin commit; en prod, no (R40).

### 4.14 Límites de recursos y aplicaciones de escritorio

- **Límites en todo contenedor (R46):** memoria (`--memory`), procesador (`--cpus`) y número de procesos (`PidsLimit=`), siempre como **variables del rol** con un valor por defecto prudente, que se cambian en el inventario. En Podman 4.9 la memoria y el procesador van en `PodmanArgs=`, porque Quadlet no tiene clave propia ([`COMPATIBILITY.md`](COMPATIBILITY.md)). Los valores salen de medir en DEV. Lo cumplen los contenedores nuevos desde el primero; los que ya existían lo completan en su siguiente PR.
- **Endurecimiento en todo contenedor (R51):** `NoNewPrivileges=true`, `DropCapability=all` (más las capacidades imprescindibles) y nunca la red del host. Saltarse una de las tres exige un motivo de peso, preguntar antes al operador y dejarlo escrito en la plantilla: `# policy-exception: <regla> (R<número>)`, con la decisión que lo aprueba. Lo comprueba el job `lint`.
- **Lanzador en el menú (R47):** cada aplicación que el operador abre desde el escritorio tiene un lanzador `.desktop` que Ansible instala en la cuenta del operador (`~/.local/share/applications`), como el aviso de los backups. Su nombre y su dirección son datos del inventario.

## 5. CI/CD, firma y flujo de cambios

### 5.1 Flujo de un cambio

1. El operador describe la idea. Claude trabaja en una rama y abre un PR en borrador.
2. El CI se ejecuta en cada push. Claude corrige en el mismo PR hasta que está en verde, con un máximo de 5 intentos por el mismo fallo; después pregunta.
3. El operador revisa y, si es un servicio nuevo, lo prueba en DEV.
4. Merge a `main` y **tag firmado** creado por el operador.
5. En el portátil: `deploy.sh plan`, revisión y `deploy.sh apply`.

### 5.2 Repositorio en GitHub (público)

- **Protección de `main`: activa** con el ruleset `no_commits_en_main` (R68), creado por el operador el 2026-11-15 y completado el 2026-12-05. Reglas: solo por PR y solo con **Squash and merge**; CI en verde obligatorio (`lint`, `quadlet-forward` y `lifecycle-ok`, de GitHub Actions), sin exigir que la rama esté al día con `main`; commits firmados; sin force-push ni borrado; 0 aprobaciones (GitHub no deja aprobar el propio PR), y **nadie en la lista de bypass**, tampoco el operador. En una emergencia, el operador pone el ruleset en *Disabled*, arregla y lo vuelve a *Active*; queda en su historial.
- **Comprobarlo** (no hace falta sesión: los rulesets de un repo público los lee cualquiera): `gh api repos/laperl/infra-podman/rulesets/27317650` debe dar `"enforcement":"active"`, `"bypass_actors":[]`, `"allowed_merge_methods":["squash"]` y los tres checks. 🔍 No verificado: si sin sesión de administrador GitHub enseña la lista de bypass o la da siempre vacía; para ella, manda lo que se ve en *Settings → Rules*. La protección clásica de rama no se usa: `gh api repos/laperl/infra-podman/branches/main/protection` responde «Branch not protected», y es lo esperado.
- **Firmas en la rama del PR:** un commit sin firmar en la rama del PR bloquea el *Squash and merge*, aunque el commit final lo firme GitHub. Para poner al día una rama (PR apilados), `git rebase`, que firma de nuevo con `commit.gpgsign=true`, nunca un `git merge` local ([`TROUBLESHOOTING.md`](TROUBLESHOOTING.md), apartado 2).
- **El control efectivo es la firma:** `deploy.sh` solo despliega código desde un tag firmado con la clave SSH del operador, que vive en su KeePassXC, y datos desde un commit firmado del repo de datos (4.13). Un cambio que llegue a `main` por error no alcanza los servidores sin esa firma.
- Claude trabaja solo en ramas y PRs (regla de `CLAUDE.md`). Desde R68, GitHub impide a cualquiera empujar directamente a `main`. Los tags no los protege el ruleset: que Claude no los cree sigue siendo una regla de proceso, y el control es que `deploy.sh` solo acepta los firmados por el operador. No accede a secretos de Actions de producción.
- Ajustes del repo: solo **Squash and merge** permitido y borrado automático de ramas tras el merge.
- Antes de hacer público cualquier repo: escaneo del historial completo en busca de secretos. Hecho en este el 2026-11-13, con gitleaks sobre todas las ramas, PRs y tags: sin hallazgos.
- **El repo es público: nada que identifique al operador o a sus máquinas.** Ni marcas o modelos de equipos, ni nombres reales de máquinas, ni rutas personales, ni direcciones. La documentación usa los nombres genéricos `laptop`, `servidor` y `vm` y la ruta de ejemplo `~/infra-podman-data`; los reales viven en el repo de datos (4.13) y en el `~/.ssh/config` del operador.

### 5.3 Firma con SSH

- Git configurado con `gpg.format ssh` y `user.signingkey` apuntando a la clave pública. La privada la sirve el agente SSH de KeePassXC.
- La verificación de `deploy.sh` usa un fichero de firmantes permitidos **fuera del repo**, en el portátil (`~/.config/infra-podman/allowed_signers`). Si usara el del repo, cualquiera con permiso de escritura podría añadir su propia clave y firmar un tag que pasaría la comprobación.
- El repo incluye una copia de referencia de ese fichero, para configurar git y documentar qué clave es la válida. No es la que decide.
- La clave pública se sube a GitHub como clave de firma, para que los commits aparezcan verificados.

### 5.4 Workflows del repo de infraestructura

| Workflow | Cuándo | Qué hace |
| --- | --- | --- |
| `lint` | Cada push | yamllint, ansible-lint, shellcheck de `deploy.sh` y de los scripts, y validación de las plantillas Quadlet renderizadas: política del repo (sección 8) y generador de Podman 4.9. Un segundo job repite la validación con un Podman más nuevo (hoy el 5 de Fedora 44), sin cambiar las plantillas |
| `lifecycle` | Cada PR (solo los jobs de lo que cambia, R61) y push a `main` que toca un rol | Con Podman rootless y systemd de usuario: desplegar, esperar healthcheck, reaplicar (cero cambios) y destruir conservando el volumen. Runner `ubuntu-24.04` (Podman 4.9, el mínimo) para los servicios del portátil y `ubuntu-24.04-arm` para los del servidor principal. Usa secretos aleatorios generados en el propio CI, nunca KeePassXC |
| `ee-image` | Cambio en `execution-environment.yml` | Construye la imagen de Ansible con ansible-builder y la publica en GHCR privado, fijada por digest |

En un repo público los runners estándar de GitHub no consumen minutos. Aun así, cada workflow corre solo cuando cambia lo que prueba (sus `paths:`), y los trabajos se mantienen cortos. La excepción es `lifecycle` en los PR: arranca siempre, porque su check `lifecycle-ok` es obligatorio (5.2), y un workflow que no arranca deja el PR bloqueado; su job `changes` decide qué se ejecuta.

### 5.5 Proyectos propios con imagen

Cada repo de proyecto construye su imagen (multiarquitectura si se despliega en más de una arquitectura), la publica en **GHCR privado** con el token integrado de Actions y deja el digest en la salida del workflow. El repo de infraestructura solo referencia ese digest.

### 5.6 Descarga desde GHCR en los servidores

El usuario de servicio se autentica en `ghcr.io` con un token de solo lectura de paquetes. Ese token es un secreto más: vive en KeePassXC y Ansible lo instala con el módulo de login de `containers.podman`, sin que aparezca en logs.

## 6. Fases de implementación

Cada fase termina en un PR (o varios pequeños) y no se pasa a la siguiente sin aprobación del operador.

| Fase | Contenido | Criterio de hecho |
| --- | --- | --- |
| **0. Base** | Estructura del repo, `CLAUDE.md` y `docs/`; firma SSH y fichero de firmantes permitidos; workflow `lint`; imagen de Ansible; esqueleto de `deploy.sh`; lookup `kdbx.py` probado contra `infra-dev.kdbx` | CI en verde; `deploy.sh plan` funciona contra DEV; un tag sin firmar es rechazado; el lookup lee un secreto ficticio de un `.kdbx` creado con KeePassXC 2.8 |
| **1. Postgres y backups** | Rol `host_base` en el portátil y en el servidor principal (usuario de servicio y linger); Postgres en el portátil, parametrizado por instancia, con volumen, secreto como fichero y healthcheck; **repo de datos (4.13)**; **instancia según [`POSTGRES.md`](POSTGRES.md)** (recrear `pg-main`); backups según 4.11, con rest-server en el servidor principal; workflow `lifecycle` | `apply` correcto y un segundo `apply` con cero cambios; sobrevive a un reinicio del portátil; no publica puertos; restauración correcta desde la copia local y desde la del servidor principal; ningún secreto en repo ni logs |
| 1b. Cortafuegos (cuando el operador lo decida, antes de la fase 5) | Auditoría de solo lectura de lo que escucha cada servidor; ensayo en `vm` con Docker y Tailscale; firewalld en dos pasos (primero con SSH también desde la red local como puerta de emergencia, después solo por Tailscale); ufw desactivado | Solo se entra por Tailscale; vLLM sigue funcionando; el operador no pierde el acceso en ningún paso |
| **2. Firefly III y pgAdmin** | En el portátil, con los requisitos de [`services/firefly.md`](services/firefly.md): en la Postgres `main` de la plataforma, sin salida a internet, solo en `127.0.0.1` y copia de sus justificantes. Bases y usuarios declarados como datos según [`POSTGRES.md`](POSTGRES.md), con `pg_hba` generado; red propia con `isolate=true` para cada aplicación que se conecta; espera a Postgres según 4.3; pgAdmin solo en `127.0.0.1` (R37) | Firefly solo arranca con Postgres sano; no alcanza otras redes; al destruirlo se conserva su volumen; `_reader` no puede modificar datos; pgAdmin administra la instancia |
| **2b. Contrato de aplicaciones** (R53) | Lo común para añadir aplicaciones sin copiar código de otra: guardarraíles en el CI (copia de referencia de las unidades, puertos, límites y endurecimiento), piezas comunes de los roles, perfiles de base de datos y de red, lista de puertos, copias por aplicación, retirar y purgar, y la skill que guía el alta. pgAdmin se añade después, con ella | Las unidades de Postgres, Firefly y los backups son idénticas a `tests/quadlet/golden` salvo los cambios que anuncie cada PR; `lifecycle` en verde; `plan` en producción sin cambios no anunciados; una aplicación nueva se añade con la skill sin tocar `deploy.sh` ni los demás roles |
| **3. Observabilidad** (R62) | Según 4.8, en PR pequeños. **3a:** VictoriaMetrics y VictoriaLogs en el servidor principal, con sus métricas, las de su GPU y sus logs; se apaga lo de Docker. **3b, cuando el disco USB cifrado esté montado:** traslado del directorio al disco, y métricas y logs del portátil | **3a:** métricas y logs del servidor visibles en las interfaces web; la retención es la del inventario; sobrevive a un reinicio; nada escucha fuera de `127.0.0.1` salvo lo expuesto con `tailscale serve`; un segundo `apply` sin cambios; Prometheus y Grafana de Docker apagados. **3b:** con el portátil sin conexión unas horas, al volver llegan sus métricas y sus logs de ese tiempo sin huecos; el directorio está en el disco cifrado y se abre en otra máquina con la clave de recuperación |
| 4. LiteLLM (4a hecha con una excepción, [`ROADMAP.md`](ROADMAP.md); R66) | **4a:** pasar LiteLLM a Quadlet como aplicación de la plataforma, con dos instancias (local y externa) y los servidores de modelos como parámetros. **4b:** su base en una instancia de Postgres en el servidor principal cuando lleguen las virtual keys | **4a:** los modelos de hoy responden en las dos instancias, por Tailscale; nada escucha fuera de `127.0.0.1` salvo lo expuesto con `tailscale serve`; un segundo `apply` sin cambios; cada `apply` comprueba con el propio LiteLLM que lo instalado funciona (`/health/readiness` responde y los modelos de cada instancia son los del inventario), no solo que el contenedor arranca; la instancia local no tiene claves de terceros; la unidad vieja retirada. **4b:** una clave virtual limitada a sus modelos funciona, y otra sin permiso para un modelo es rechazada |
| 5. Agentes (más adelante) | OpenClaw, SearXNG y audio con el endurecimiento de 4.9; control de salida por usuario tras una prueba previa (sección 7); evaluar el disparador del segundo usuario | Un contenedor de agente no alcanza la LAN, Tailscale ni Postgres salvo lo permitido |
| 6. Análisis de logs (más adelante) | Exportar journald, limpiar datos sensibles y analizar con el vLLM local en solo lectura, sin herramientas | Un log con instrucciones maliciosas no provoca ninguna acción |

Las fases 0 a 3 son el alcance actual. Las 4 a 6 se diseñan en detalle cuando lleguen.

## 7. Verificaciones pendientes y decisiones abiertas

### 7.1 Verificar antes o durante la fase indicada

Son supuestos razonables pero no comprobados. Si alguno falla, detente y propón alternativa.

| Fase | Qué verificar |
| --- | --- |
| 0 | Cómo instalar ansible-navigator en Fedora Atomic 44 y que la imagen de Ansible funcione con el Podman del portátil (5 en Fedora 44; 6 al pasar a Fedora 45) y el reenvío del agente SSH. Instalación: **comprobada** (`docs/SETUP.md`). Agente SSH: **comprobado** el 2026-11-02 con `deploy.sh plan check --env dev` y `--security-opt=label=disable` (R16) |
| 0 | Que `keepassxc-cli` dentro de la imagen de Ansible abre un `.kdbx` guardado con KeePassXC 2.8, cómo se instala en esa imagen y qué versión trae. Se instala con el paquete `keepassxc` de Fedora 44 y trae la **2.8.0**. **Comprobado** el 2026-11-02 por el operador: el lookup lee `Infra_Podman/test-dummy` (hoy `<instalación>/test-dummy`, R42) de `infra-dev.kdbx` creado con KeePassXC 2.8 de escritorio (`docs/SETUP.md`, paso 4) |
| 0 | Que `keepassxc-cli` acepta la contraseña maestra por la entrada estándar sin terminal. La documentación oficial describe `-q` (silencia la petición de contraseña) y `-s`/`-a`, pero no detalla este comportamiento. **Comprobado** con 2.7.6 en local y con 2.8.0, la que trae la imagen de Ansible, en CI (`tests/ee/run.sh`) |
| 0 | Que Ansible no evalúa el lookup de KeePassXC en una tarea saltada (`when:` falso) cuando el secreto ya existe. **Comprobado**, salvo en `loop:` (ver 4.5) |
| 1 | Que el runner `ubuntu-24.04` permite usar Podman 4.9 rootless con systemd de usuario para `lifecycle` (y `ubuntu-24.04-arm` cuando haya servicios del servidor principal con datos). **Comprobado** el 2026-11-03 (jobs `base` y `postgres`): usuario de servicio con linger, Podman 4.9.3 rootless, Quadlet, healthcheck y reinicio. Salvedad del runner, no de los servidores: su `/etc/environment` fija `XDG_*` para su propio usuario y el workflow lo quita (`docs/COMPATIBILITY.md`) |
| 1b | Que instalar firewalld en el sistema del servidor principal convive con Docker y con la pila de la GPU |
| 1 | En la página oficial de facturación de GitHub, que el almacenamiento y la transferencia de imágenes en GHCR siguen siendo gratuitos. **Comprobado** el 2026-11-05 en [«How use of GitHub Packages is measured»](https://docs.github.com/en/billing/concepts/product-billing/github-packages): «Container image storage and bandwidth for the Container registry is currently free», y GitHub avisará con al menos un mes de antelación si cambia. La página no distingue entre imágenes públicas y privadas; si un día se cobrara, la cuenta gratuita incluye 500 MB y 1 GB al mes para todo GitHub Packages. Cuánto se gasta se ve en GitHub, Settings → Billing and licensing |
| 1 | Cómo despliega Ansible en el propio portátil desde el contenedor de ansible-navigator. **R23:** SSH a `127.0.0.1` (sshd solo en loopback y solo con clave) con `--network=host` en el contenedor (`docs/SETUP.md`, paso 9). **Comprobado:** cada `plan` y `apply` en el portátil desde `v0.1.0` (2026-11-03) entra así |
| 1 | Que ansible-navigator permite pedir la contraseña de sudo (`--ask-become-pass`) con la configuración del repo. **Comprobado en el código** de ansible-navigator 26.10.0 y ansible-runner 2.4.3: en `mode: stdout` el terminal pasa al contenedor (`--interactive`, y `--tty` si la entrada y la salida son un terminal) (R24). **Comprobado:** `deploy.sh` la pide en cada `plan` y `apply`, en el portátil, el servidor principal y DEV, desde `v0.1.0` (2026-11-03) |
| 1 | Que la imagen oficial de rest-server incluye `linux/arm64`. **Comprobado** el 2026-11-03 por el operador (0.14.0: amd64, arm64 y otras). Cómo se expone: con `tailscale serve` (R25), que Ansible ejecuta con sudo. Los certificados HTTPS ya están activados en la red del operador (sirve una página con `tailscale serve`, 2026-11-05). **Comprobado** en el servidor principal (Tailscale 1.104.4) el 2026-11-05: `--tcp` no pide nada más y Ansible lee bien `tailscale serve status --json` (R44) |
| 1 | Que `pgvector/pgvector:pg18` admite `initdb --locale-provider=builtin --builtin-locale=C.UTF-8`, deja los checksums de datos activados y arranca con el endurecimiento de [`POSTGRES.md`](POSTGRES.md) en Podman 4.9 (R34). **Comprobado** el 2026-11-03 en `lifecycle` (fase 1d): `b\|C.UTF-8\|UTF8`, checksums `on`, UTC, solo cinco capacidades y sistema de ficheros de solo lectura |
| 2 | Que `ALTER ROLE … SET role = <app>_owner` hace que lo creado por un usuario de `_owner` quede a nombre del grupo, y que `_reader` no puede modificar datos (R35, R36). **Comprobado** el 2026-11-07 en `lifecycle` con PostgreSQL 18.6 y pgvector 0.8.7 (`tests/lifecycle/check-postgres-apps.sh access`): el usuario entra como `<app>_owner`, lo que crea es de `<app>_owner`, y `_reader` no puede insertar, modificar, borrar, vaciar, usar secuencias, crear tablas ni ejecutar una función `SECURITY DEFINER` |
| 2 | Que el patrón de espera con `ExecStartPre` funciona en 4.9 y respeta `TimeoutStartSec`. **Comprobado** en cada ejecución de `lifecycle` con Podman 4.9 (`tests/lifecycle/check-firefly.sh wait`), la última en `main` el 2026-11-23: con Postgres en pausa, Firefly no arranca, se rinde al llegar a su `TimeoutStartSec` (60 s en el inventario de pruebas) y arranca solo cuando Postgres vuelve a estar sano |
| 3 | Cómo se instalan los agentes en Ubuntu 24.04 ARM64 y en Fedora 44 (también Atomic). **Resuelto** (R62, 2026-11-29): no se instalan paquetes; los tres agentes son contenedores Quadlet. `prometheus-podman-exporter` no tiene paquete en Ubuntu 24.04 y queda fuera de la fase 3 |
| 3 | Que las imágenes oficiales de VictoriaMetrics, VictoriaLogs y `vmagent` incluyen `linux/arm64` y arrancan sin root con Podman 4.9; y cómo lee `vmagent` los exporters de `127.0.0.1` sin opciones de slirp4netns ni pasta. **Arquitecturas comprobadas** por el operador el 2026-11-24 (v1.157.0, v1.54.0 y v1.157.0: `linux/arm64` en las tres). **Sin root con Podman 4.9:** el job `obs-store` de `lifecycle`. **`vmagent`:** un contenedor sin root no llega al `127.0.0.1` de la máquina sin esas opciones; va con la red del host, excepción aprobada (R62)
| 3 | Qué valores da `nvidia-smi` para la GPU del servidor. **Comprobado** el 2026-11-24: da temperatura, uso, consumo y reloj; la memoria sale `[N/A]` (es la del sistema, que mide `node_exporter`)
| 3 | Que Fluent Bit en contenedor lee el journal del host (sistema y usuario de `svc_runner`) con su ACL, lo envía con los contenedores separados por `_SYSTEMD_USER_UNIT`, y que tras días sin conexión envía lo pendiente sin reintentar sin pausa. **Probado en CI** (job `obs-agent`, Ubuntu 24.04, Podman 4.9): un minuto sin almacén. En Fedora 44 con SELinux: en DEV, por el operador. Días sin conexión: en el portátil (3b) |
| 3b | Que el servidor tiene TPM2 (`systemd-cryptenroll --tpm2-device=list`). Si no lo tiene, se propone otra forma de abrir el disco al arrancar. **Comprobado el 2026-12-11: no tiene; se abre con un fichero de clave (R70)** |
| 5 | Que una regla nftables por usuario captura el tráfico de salida de slirp4netns, y qué excepciones de DNS hacen falta (incluido el DNS de Tailscale, 100.100.100.100) |
| 5 | Que las claves de endurecimiento de la sección 4.9 existen en Quadlet de Podman 4.9. Adelantado en la fase 0: todas existen salvo `Memory=` (ver `docs/COMPATIBILITY.md`) |

### 7.2 Decisiones abiertas (proponer y esperar aprobación)

| Tema | Opciones conocidas |
| --- | --- |
| Escáner de vulnerabilidades en CI | Propuesta: Trivy. Aplazado hasta después de la fase 3 (R21) |
| Propuestas automáticas de actualización de digests | Propuesta: Dependabot para las actions y Python; los digests de imágenes, más adelante. Siempre como PR, nunca aplicación automática. Aplazado hasta después de la fase 3 (R21) |
| Cifrado de los datos propios del servidor principal | Para la observabilidad, decidido: disco USB con LUKS2, fichero de clave y clave de recuperación (4.8, R62, R70). Para el Postgres de LiteLLM (fase 4b), decidido: el disco interno, sin cifrar (R66). Para lo que venga después: se decide en cada fase |

### 7.3 Disparador para un segundo usuario de servicio

Se evalúa si un agente (por ejemplo OpenClaw) recibe capacidad amplia de ejecutar comandos o procesa contenido no confiable teniendo credenciales. Añadirlo es cambiar una variable para servicios sin datos; los servicios con datos requieren migrar su volumen.

## 8. Prohibiciones

- Etiquetas móviles de imagen (`:latest` y similares).
- Funciones de Quadlet o Podman posteriores a 4.9 mientras el servidor principal siga en 4.9 (por ejemplo `Notify=healthy` o ficheros `.pod`).
- Opciones específicas de slirp4netns o de pasta en las plantillas.
- Montar el socket de Podman o de Docker en cualquier contenedor, o usar red de host en cualquier contenedor sin una excepción aprobada (R51; en los de agentes, nunca).
- Secretos en Git, aunque estén cifrados, y valores de secretos en logs, en la salida de Ansible o en el chat.
- La colección `viczem.keepass`. Tocar la bóveda personal del operador.
- ufw. Vaciar el conjunto completo de reglas nftables.
- Rollback automático de imagen en servicios con datos.
- Borrar volúmenes al destruir un servicio sin una purga explícita.
- Que cualquier IA ejecute `apply`, haga merge, cree tags o acceda a los servidores.
- Gestionar desde Ansible el Docker de vLLM en esta etapa.
- Añadir herramientas, paneles o servicios no listados aquí sin aprobación.
- Descargar o instalar skills de terceros sin avisar antes al operador y sin su aprobación (R71).
- Software de pago o que pida suscripción (por ejemplo, Ansible Automation Platform, Automation Hub o `registry.redhat.io`).
- Preguntar de nuevo por el cifrado del portátil: ya está resuelto.

## 9. Fuentes de referencia

Verificadas en noviembre de 2026. Para cualquier detalle técnico, manda la documentación oficial de la versión instalada.

**Podman y Quadlet**

- [Manual de Quadlet en Podman 4.9 (Ubuntu 24.04)](https://manpages.ubuntu.com/manpages/noble/man5/quadlet.5.html): validación con el generador y `QUADLET_UNIT_DIRS`.
- [Notas de Podman 5.0](https://github.com/containers/podman/releases/tag/v5.0.0): llegada de `Notify=healthy` y ficheros `.pod`.
- [Cambios de Podman 5.0](https://blog.podman.io/2024/03/podman-5-0-breaking-changes-in-detail/): paso de slirp4netns a pasta.
- [Podman 6 en Fedora](https://fedoraproject.org/wiki/Changes/Podman6): eliminación de slirp4netns. Aceptado para Fedora 45 (`ChangeAcceptedF45`), no para la 44.
- [podman network create](https://docs.podman.io/en/stable/markdown/podman-network-create.1.html): opción `isolate`.
- [Opción `--secret`](https://docs.podman.io/en/v4.6.0/_sources/markdown/options/secret.md.txt): `target`, `uid`, `gid` y `mode`.
- [Secretos de Podman](https://www.redhat.com/en/blog/new-podman-secrets-command): almacenamiento sin cifrar con el driver de ficheros.
- [prometheus-podman-exporter](https://pkg.go.dev/github.com/containers/prometheus-podman-exporter).

**Observabilidad**

- [vmagent](https://docs.victoriametrics.com/vmagent/): cola en disco (`-remoteWrite.tmpDataPath`) y su límite (`-remoteWrite.maxDiskUsagePerURL`).
- [VictoriaLogs: entrada desde journald](https://docs.victoriametrics.com/victorialogs/data-ingestion/journald/) y [lista para producción desde la v1.0.0](https://docs.victoriametrics.com/victorialogs/faq/).
- [Fluent Bit, entrada systemd](https://docs.fluentbit.io/manual/data-pipeline/inputs/systemd) (cursor en `db`) y [VictoriaLogs con Fluent Bit](https://docs.victoriametrics.com/victorialogs/data-ingestion/fluentbit/).
- [node_exporter en contenedor](https://github.com/prometheus/node_exporter#docker) (`--path.rootfs=/host`).
- [systemd-cryptenroll](https://man7.org/linux/man-pages/man1/systemd-cryptenroll.1.html): TPM2 y claves de recuperación en LUKS2.
- [crypttab](https://man7.org/linux/man-pages/man5/crypttab.5.html) y [systemd.mount](https://man7.org/linux/man-pages/man5/systemd.mount.5.html): abrir y montar el disco al arrancar (`nofail`, `x-systemd.before=`), R70.

**Ansible**

- [containers.podman.podman_secret](https://docs.ansible.com/ansible/8/collections/containers/podman/podman_secret_module.html): `skip_existing` y `force`.
- [Manual de keepassxc-cli](https://man.archlinux.org/man/keepassxc-cli.1.en): orden `show` y opciones `-q`, `-s`, `-a`, `--no-password` y `-k`.

**Cortafuegos y Docker**

- [Docker: filtrado de paquetes y cortafuegos](https://docs.docker.com/engine/network/packet-filtering-firewalls/): integración con firewalld e incompatibilidad con ufw.
- [firewalld.conf](https://manpages.ubuntu.com/manpages/resolute/man5/firewalld.conf.5.html).

**Hardware, secretos y GitHub**

- Documentación del fabricante del servidor principal: solo admite su propia versión de Ubuntu 24.04. No se enlaza: identificaría el equipo (5.2).
- [KeePassXC 2.8.0](https://keepassxc.org/blog/2026-10-21-2.8.0-released/).
- [Agente SSH de KeePassXC](https://github.com/keepassxreboot/keepassxc/blob/develop/docs/topics/SSHAgent.adoc).
- [Ramas protegidas en GitHub](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches): en repos privados requieren Pro, Team o Enterprise; en los públicos, no.
- [Reglas disponibles en los rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets): firmas, métodos de merge y checks obligatorios (R68).
- [Checks obligatorios que no llegan](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks): un workflow saltado por `paths` deja el check pendiente; un job saltado por `if` cuenta como éxito.
- [Facturación de GitHub Actions](https://docs.github.com/en/actions/concepts/billing-and-usage): los runners estándar son gratuitos en repos públicos.
- [LiteLLM virtual keys](https://docs.litellm.ai/docs/proxy/virtual_keys): requieren Postgres.
