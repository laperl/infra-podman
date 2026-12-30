# LiteLLM (`litellm`), fase 4

**`litellm` es la pasarela de modelos de IA:** una sola API, compatible con la de OpenAI, delante de los modelos locales (vLLM, el reconocimiento de voz) y de los proveedores externos (Anthropic, OpenRouter). Su nombre de código y su nombre corto son el mismo, `litellm` (7 letras, R52). La instancia `servidor` es `prod-litellm-servidor`. Abajo, `servidor` es el nombre de tu servidor principal en el inventario.

Qué cumple LiteLLM y cómo se usa. Ficha aprobada por el operador el 2026-11-30, después de auditar la instalación que ya tenía (una unidad Quadlet de su usuario, con la red del host). Las decisiones están en R66.

**Fase 4a, sin base de datos:** solo con la clave maestra. **Fase 4b, cuando se pida:** un Postgres en el servidor principal y una clave virtual por cliente (apartado 9).

Fuentes de lo que dice este documento:

- **Documentación oficial:** [configuración](https://docs.litellm.ai/docs/proxy/configs), [todas las opciones](https://docs.litellm.ai/docs/proxy/config_settings), [producción](https://docs.litellm.ai/docs/proxy/prod), [buenas prácticas de seguridad](https://docs.litellm.ai/docs/proxy/security_best_practices), [salidas a internet y modo sin conexión](https://docs.litellm.ai/docs/proxy/outbound_requests), [telemetría](https://docs.litellm.ai/docs/proxy/telemetry), [salud](https://docs.litellm.ai/docs/proxy/health), [métricas de Prometheus](https://docs.litellm.ai/docs/proxy/prometheus), [filtro de contenido](https://docs.litellm.ai/docs/proxy/guardrails/litellm_content_filter), [la imagen y su usuario](https://docs.litellm.ai/docs/proxy/docker_image_security), [OWASP LLM Top 10](https://docs.litellm.ai/docs/proxy/security_owasp_llm_top10) y las [notas de la v1.108.0](https://docs.litellm.ai/release_notes/v1.108.0/v1-108-0).
- **Los incidentes de 2026:** el [del 21 de octubre](https://docs.litellm.ai/blog/security-incident-oct-21-2026) y [los cambios que trajo](https://docs.litellm.ai/blog/security-changes-after-oct-21-2026).
- **Lo comprobado por el operador** con `skopeo` y `podman` el 2026-11-30: el digest, las plataformas, el usuario y el Python de la imagen.

## 1. Ficha

| Dato | Valor |
| --- | --- |
| Nombres | De código `litellm`; corto `litellm`. Instancias: `servidor` (local) y `servidorext` (externa), apartado 2 |
| Imagen | `ghcr.io/berriai/litellm`, la oficial, en GHCR; sin suscripción. **Línea LTS 1.108** (soporte largo): `# track: v1.108.35 line: v1.108`: avisa de cada parche de la línea (apartado 7). Digest del índice y plataformas (`linux/amd64` y `linux/arm64`), de la ejecución de `image-updates` del 2026-12-25 |
| Usuario del contenedor | `root` dentro del contenedor, con `docker/prod_entrypoint.sh` como entrada (comprobado por el operador con `skopeo inspect --config`). Sin root en la máquina: ese root es `svc_runner`. Sin `User=` ni `UserNS=` |
| Endurecimiento | `DropCapability=all`, `NoNewPrivileges=true` y `ReadOnly=true` con carpetas temporales para lo que escribe al arrancar (la interfaz web, sus recursos y la caché), que LiteLLM documenta. **Comprobado en `lifecycle`** con Podman 4.9.3: arranca y atiende así, sin capacidades, como el root de la imagen y sin poder escribir en `/app` |
| Contrato | `database: none` en la 4a (`postgres` en la 4b), `providers: []` (vLLM y el STT no son instancias de la plataforma: se llega a ellos saliendo, apartado 3), `egress: true` |
| Entrada | HTTP en el 4000 dentro del contenedor. En producción, `127.0.0.1:18130` (local) y `127.0.0.1:18131` (externa), con `tailscale serve` en los mismos puertos; en DEV, `17130` y `17131` (R63) |
| Salud | `GET /health/readiness`: listo para atender; en la 4b responde 503 si no llega a su base. Sin autenticación. La pregunta la hace el Python de la imagen (`/app/.venv/bin/python`): no trae `curl` ni `wget`. **No pregunta a los modelos:** si vLLM se cae, LiteLLM no tiene la culpa y no debe reiniciarse (apartado 6) |
| Datos | Ninguno que guardar en la 4a: sin volúmenes con nombre. La imagen no declara `VOLUME` (comprobado por el operador) |
| Secretos | La clave maestra, las claves de los servidores de modelos y las de los proveedores externos: apartado 5 |
| Copias | Nada en la 4a: `litellm_backup_available: {}`. La configuración está en el repo y en tu inventario |
| Primer arranque | Sin base, sin migraciones y sin tareas programadas |
| Registros | En la salida estándar, al journal (R60). En JSON, nivel `INFO`: una línea por petición (ruta, código, cliente), **sin los prompts**. Configurable por instancia (apartado 6) |
| Métricas | Las de Prometheus de LiteLLM, en un puerto propio dentro del contenedor (`--prometheus_metrics_port`, desde la v1.101.0) que se publica en `127.0.0.1`: 18135 y 18136 en producción, 17135 y 17136 en DEV. **Comprobado en `lifecycle`:** están en la versión libre y se sirven en **`/metrics/`, con la barra final** (`/metrics` solo redirige), sin las etiquetas de quién llama |
| Navegador | Nada: la interfaz web está apagada (apartado 4) |
| ¿Siempre en marcha? | Sí: es la entrada de los agentes y de los clientes |
| Recursos | Como la instalación de hoy: 4 GB de memoria y 4 CPU por instancia, un proceso (`NUM_WORKERS=1`). El límite de procesos se mide en DEV |
| Lo que no encaja | Llegar a vLLM y al STT, que corren en Docker en el servidor principal y escuchan en su `127.0.0.1`: apartado 3 |

## 2. Dos instancias: lo local y lo externo

**La frontera de confianza es la instancia** (R66). Lo que no debe salir de casa no depende de una opción bien puesta, sino de que esa instancia no tenga a quién llamar.

| Instancia | Puerto | Modelos | Salida | Para |
| --- | --- | --- | --- | --- |
| `servidor` | 18130 | Solo los locales (vLLM, el STT) | Solo a los servidores de modelos | Tus finanzas, datos de clientes, agentes que leen tu correo o tus ficheros |
| `servidorext` | 18131 | Solo los externos, con nombre `ext-…` | A internet, con el filtro del apartado 4 | Información pública, tareas difíciles |

**Nadie elige entre ellas en cada petición.** Se decide una vez, al configurar cada cliente: cada uno recibe la URL y la clave de la instancia que puede usar. Dentro de una instancia, LiteLLM sí reparte entre sus modelos.

**Un caso típico con OpenClaw**, que admite un proveedor distinto por agente (`models.providers`, o `models.json` de cada agente):

1. **El agente «finanzas»**, que lee tu Firefly y tu correo: solo el proveedor local (18130). Si un correo malicioso le pide «manda esto a Claude», no puede: esa instancia no tiene claves de terceros.
2. **El agente «investigación»**, con información pública: los dos proveedores. Usa el modelo local por defecto y un `ext-…` para lo difícil. Si se le cuela un IBAN o un DNI, la instancia externa responde con un 400 y decides tú.
3. **El agente de un cliente** (desde la 4b): una clave virtual en la instancia local, limitada a sus modelos y a su presupuesto. Una instancia propia por cliente, solo si un contrato lo pide.
4. **Tú, desde un cliente de chat:** dos conexiones. El prefijo `ext-` te dice siempre que el modelo sale de casa.

**La regla que no se rompe:** en un agente que maneja datos tuyos o de clientes, nunca un modelo externo como reserva del local. OpenClaw cambia al de reserva sin avisar.

**Lo que cuesta:** un contenedor más, otra URL y otro juego de secretos. No aportaría si nunca hubiera datos que no deben salir ni agentes con contenido no fiable.

## 3. Red: cómo llega a los servidores de modelos

vLLM y el reconocimiento de voz corren en Docker, fuera de la plataforma. Antes de la fase 4 solo escuchaban en el `127.0.0.1` del servidor. Un contenedor sin root tiene su propio `127.0.0.1`: llegar al del servidor exige opciones de slirp4netns o pasta, prohibidas (SPEC 4.4).

**Lo que se hace:** cada servidor de modelos publica también en la dirección del puente de Docker, `172.17.0.1`. LiteLLM sale hacia ella por su red de salida (`egress`), como hacia cualquier otro destino. Lo cambias tú, una vez, donde arranques cada uno (su `docker run`, su unidad de systemd o su compose), **añadiendo** una publicación sin quitar la que ya tienen. Docker solo la aplica al crear el contenedor: después, reinicia su servicio.

```text
-p 127.0.0.1:8001:8000 -p 172.17.0.1:8001:8000      # vLLM
-p 127.0.0.1:8090:8090 -p 172.17.0.1:8090:8090      # reconocimiento de voz
```

- **`172.17.0.1` es el valor por defecto de Docker, no una garantía:** Docker evita los rangos que ya usa tu red, y se cambia en `daemon.json`. Por eso es un parámetro de cada servidor de modelos (`host`).
- **Cada `apply` comprueba desde el servidor que cada servidor de modelos responde.** Cualquier respuesta HTTP vale, también un 401: prueba que la dirección es buena. Si no responde, **avisa y sigue**, y `check` lo marca: vLLM tarda minutos en cargar un modelo, y LiteLLM funciona mientras tanto (la instancia externa, los demás modelos). El aviso dice qué mirar: `ip -4 addr show docker0` y si el contenedor está en marcha.
- **Quién más llega a `172.17.0.1`:** el propio servidor y sus contenedores de Docker. De la plataforma, solo los contenedores con `egress`. Desde tu red local no se anuncia, pero sin cortafuegos (R20) alguien que se lo proponga podría llegar. **Por eso los servidores de modelos tienen que pedir clave** ([`ROADMAP.md`](../ROADMAP.md)). LiteLLM la envía siempre. vLLM la acepta con `--api-key` o con su variable `VLLM_API_KEY`; la entrada de KeePassXC tiene que tener el mismo valor que él usa.
- **En el servidor principal, la lista de `egress` no limita** mientras tenga netavark 1.4 (Ubuntu 24.04, [`NETWORK.md`](../NETWORK.md)): la instancia local puede salir a internet aunque no tenga a quién llamar. Limitará con Ubuntu 26.04. Hasta entonces la garantía es que no tiene claves de terceros, y el modo sin conexión (apartado 4).
- **Descartado: la red del host** como `vmagent` (R62). LiteLLM recibe contenido no fiable de los agentes y tiene historial de fallos de SSRF (que el servidor pida una URL elegida por el cliente). Con la red del host vería todo lo que escucha en `127.0.0.1`, como VictoriaMetrics y su API de borrado.

## 4. Seguridad

- **Imagen por digest y en la línea LTS.** En 2026 LiteLLM sufrió dos ataques a su cadena de publicación. El de octubre publicó imágenes con malware en GHCR con los tags `v1.107.0`, `latest`, `main-latest` y `main-stable`, firmadas con la propia clave del proyecto. Una etiqueta no garantiza el contenido; un digest, sí.
- **La interfaz web y la documentación de la API, apagadas:** `DISABLE_ADMIN_UI=True`, `NO_DOCS=True` y `NO_OPENAPI=True`. Sin base de datos, la interfaz no sirve para casi nada: pide una base conectada para las claves y los gastos. Se revisa en la 4b.
- **Nada sale salvo las peticiones a los modelos:** `LITELLM_OFFLINE_MODE=true` (por ejemplo, la tabla de precios que descargaría de GitHub al arrancar) y `LITELLM_TELEMETRY_DISABLED=true`. Las dos existen en la documentación de la v1.108 ([referencia](https://docs.litellm.ai/docs/proxy/config_settings)) y `lifecycle` comprueba que arranca con ellas.
- **Ningún prompt en los registros:** nivel `INFO` y `turn_off_message_logging: true`, que impide mandarlos a cualquier destino de registros que se añada.
- **Filtro antes de salir, en la instancia externa:** el filtro de contenido de LiteLLM, sin piezas nuevas, con `BLOCK`: la petición se rechaza con un 400 que dice qué ha encontrado, y decides tú si la anonimizas o usas el modelo local. Expresiones regulares para IBAN, DNI y NIE, tarjetas, correos, teléfonos y claves (AWS, GitHub). **Comprobado en `lifecycle`:** está en la versión libre, y un IBAN, un DNI o un correo reciben el 400.
  - **No detecta nombres de persona.** Eso necesitaría Presidio, de Microsoft: funciona en inglés y español, y el catalán tiene modelos de spaCy pero no viene preparado. Exigiría mantener una imagen propia y pasar el idioma en cada llamada, y el propio proyecto avisa de que no garantiza encontrarlo todo. Queda en el [`ROADMAP.md`](../ROADMAP.md) para cuando un cliente lo pida.
- **La clave maestra empieza por `sk-`** y es de administrador: quien la tiene usa todos los modelos de esa instancia. Una por instancia. Se crea nueva al migrar: la de la instalación anterior pudo viajar sin cifrar por tu red local.
- **Sin cabeceras de proxy de confianza** (`trusted_proxy_ranges: []`): `tailscale serve` reenvía TCP, sin cabeceras con la IP del cliente.

## 5. Configuración

Todo es parámetro, con valor por defecto en el rol y cambiable por instancia en tu inventario. Lo de seguridad lo fija el rol y no se puede sobrescribir.

### 5.1. Los servidores de modelos

Los servicios de la máquina que sirven modelos y no son de la plataforma: hoy vLLM y el reconocimiento de voz; mañana, varios vLLM o ComfyUI. Una lista por máquina, en `litellm_hosts.yml`:

```yaml
litellm_model_servers:
  - name: vllm-qwen          # el nombre con el que lo citan los modelos
    host: 172.17.0.1         # apartado 3
    port: 8001
    secret: vllm-qwen-api-key
  - name: stt
    host: 172.17.0.1
    port: 8090
    secret: stt-api-key
```

Su clave es **una entrada por servidor**, que leen las instancias de LiteLLM de esa máquina con modelos en él (una sola línea en `infra_secrets`, con todas en `readers:`).

**ComfyUI no es un proveedor de LiteLLM.** La guía de Comfy para LiteLLM usa un endpoint de paso directo (*pass-through*), que no pide autenticación salvo con `auth: true`. Se decide cuando llegue.

### 5.2. Los modelos, en el formato de LiteLLM

En el formato nativo de LiteLLM, para que se pueda copiar de su documentación sin perder nada de lo que hay hoy (`stop`, `reasoning_effort`, `extra_body`, los costes, `mode`). Solo hay dos reglas:

- **`api_base` y `api_key` no se escriben nunca.** Un modelo local dice `server:` (el nombre de un servidor de modelos); uno externo dice `key:` (la variable de entorno de su clave, declarada en la instancia). El rol pone lo demás. Así ningún secreto llega al inventario.
- **En la instancia externa, todos los nombres empiezan por `ext-`.**

```yaml
litellm_instances:
  - name: servidor
    networking:
      inbound: {publish: ["127.0.0.1:18130:4000", "127.0.0.1:18135:4001"], tailscale_serve: [18130]}
      egress: ["172.17.0.1/32"]
    models:
      - model_name: qwen-3.8-27b-uncensored
        server: vllm-qwen
        litellm_params:
          model: "hosted_vllm//models/Qwen/…"
          temperature: 0.2
          top_p: 0.95
          max_tokens: 8192
          reasoning_effort: medium
          stop: ["<|im_end|>", "<|endoftext|>"]
        model_info: {mode: chat, input_cost_per_token: 0.0, output_cost_per_token: 0.0}
      - model_name: qwen-fast
        server: vllm-qwen
        litellm_params:
          model: "hosted_vllm//models/Qwen/…"
          temperature: 0.6
          top_p: 0.9
          max_tokens: 400
          extra_body: {chat_template_kwargs: {enable_thinking: false}}
        model_info: {mode: chat, input_cost_per_token: 0.0, output_cost_per_token: 0.0}
      - model_name: whisper-1
        server: stt
        litellm_params: {model: openai/whisper-1}
        model_info: {mode: audio_transcription}

  - name: servidorext
    networking:
      inbound: {publish: ["127.0.0.1:18131:4000", "127.0.0.1:18136:4001"], tailscale_serve: [18131]}
      egress: true
    keys:                     # variable de entorno: entrada de KeePassXC
      OPENROUTER_API_KEY: litellm-servidorext-openrouter-key
    guardrails: [personal-data]   # el filtro del apartado 4
    models:
      - model_name: ext-deepseek-r1
        key: OPENROUTER_API_KEY
        litellm_params: {model: openrouter/deepseek/deepseek-r1}
```

- **`claude-3-7-sonnet` no está:** Anthropic retiró ese modelo el 19 de febrero de 2026. Si quieres otro de Anthropic, se añade con su clave (`ANTHROPIC_API_KEY`).
- **`drop_params` va por modelo**, solo donde lo pidas (`litellm_params: {drop_params: true}`). Global descartaba en silencio parámetros de todos los modelos.

### 5.3. Los ajustes de cada instancia

| Ajuste | Por defecto | Para qué |
| --- | --- | --- |
| `start_mode` | `always` | `on_demand` si solo la quieres cuando la arranques tú ([`START_MODE.md`](../START_MODE.md)) |
| `log_level` | `INFO` | Una línea por petición, sin prompts. Bájalo a `WARNING` si hay demasiados |
| `request_timeout` | 600 s | El de LiteLLM es de 6000 s |
| `graceful_shutdown` | 60 s | Deja terminar las respuestas en curso al parar; el `TimeoutStopSec` de la unidad va a la par |
| `workers`, `memory`, `cpus`, `pids_limit` | 1, `4g`, 4, 128 (medido en DEV el 2026-12-03: unos 800 MB y de 13 a 15 procesos por instancia) | R46 |
| `metrics` | activadas en el 4001 de dentro, sin las etiquetas que identifican a quien llama | El cuadro de mando (apartado 6) |
| `guardrails` | ninguno | Los filtros que se aplican a todas las peticiones de la instancia. El rol trae `personal-data` (apartado 4); sus patrones son un parámetro |
| `litellm_settings_extra`, `router_settings_extra`, `general_settings_extra` | vacíos | Cualquier otra opción de LiteLLM sin tocar el rol. Lo de seguridad no se puede sobrescribir |

**Lo que fija el rol y no se toca:** la clave maestra desde su secreto, la interfaz y la documentación apagadas, el modo sin conexión, la telemetría apagada, los registros en JSON y sin prompts, y `trusted_proxy_ranges: []`.

### 5.4. Los secretos

Todos en KeePassXC, en el portátil. `./deploy.sh secrets` los lleva al servidor principal como secretos de Podman de `svc_runner`: KeePassXC no hace falta en el servidor (SPEC 4.5).

| Variable en el contenedor | Entrada en KeePassXC | Quién la lee |
| --- | --- | --- |
| `LITELLM_MASTER_KEY` | `<instalación>/litellm-<instancia>-master-key` (empieza por `sk-`) | Esa instancia |
| La de cada servidor de modelos | `<instalación>/<nombre del servidor>-api-key` | Las instancias de la máquina con modelos en ese servidor |
| La de cada proveedor externo (`keys:`) | `<instalación>/litellm-<instancia>-<proveedor>-key` | Esa instancia |

- **Como variable de entorno, no como fichero.** LiteLLM solo lee sus claves del entorno (`os.environ/…`). Es la excepción que admite SPEC 4.5: van como secretos de Podman de tipo variable (`Secret=…,type=env`). **Lo que vio `lifecycle`:** con Podman 4.9.3, `podman inspect` del contenedor **sí enseña su valor** (Podman 5 lo oculta). Aceptado (apartado 12, R66). No aparece en la unidad, en el `config.yaml`, en la salida de Ansible ni en el journal.
- **Una clave de proveedor por instancia:** puedes revocar la de un cliente sin tocar las demás, y el proveedor te enseña el gasto de cada una.
- **Rotar:** apartado 11.4. El `apply` no basta: la instancia lee sus claves al arrancar y hay que reiniciarla.

## 6. Observabilidad

- **Su cuadro de mando** (R65): `roles/litellm/files/dashboards/litellm.json`, en la pestaña «Dashboards» de `/vmui`. Peticiones, errores y tiempos por modelo y por instancia, con sus métricas.
- **Sus métricas llegan al almacén** si las añades a `obs_agent_extra_targets` de la máquina ([`OBSERVABILITY.md`](../OBSERVABILITY.md), apartado 4), una por instancia, con el nombre de la instancia como `job`: el cuadro de mando separa por él.

  ```yaml
  obs_agent_extra_targets:
    - {job: litellm-servidor, target: "127.0.0.1:18135", path: /metrics/}
    - {job: litellm-servidorext, target: "127.0.0.1:18136", path: /metrics/}
  ```

  Con la barra final: `/metrics` solo redirige a `/metrics/` (lo vio `lifecycle`). Después, `./deploy.sh apply obs-agent --limit servidor`. Las métricas no llevan quién llama (`prometheus_exclude_labels`), y su puerto no pide clave: por eso solo se publica en `127.0.0.1` y no va en `tailscale_serve`.
- **La salud de cada modelo** se vigila ahí y con `check`, no con el healthcheck: si vLLM está cargando, LiteLLM sigue sano.
- **Sus búsquedas de logs** en VictoriaLogs (`/select/vmui/`):

  | Para ver | Búsqueda |
  | --- | --- |
  | Todo lo de la instancia local | `_SYSTEMD_USER_UNIT:"prod-litellm-servidor.service"` |
  | Los errores de las dos | `_SYSTEMD_USER_UNIT:~"prod-litellm-.*" AND (error OR exception)` |
  | Lo que el filtro bloqueó | `_SYSTEMD_USER_UNIT:"prod-litellm-servidorext.service" AND "Content blocked"` |

  **Comprobado en `lifecycle`:** una línea JSON por evento, con `message`, `level`, `timestamp`, `component` y `logger`, y sin el texto de los prompts. Las búsquedas de arriba buscan en el texto de la línea.
- **Los avisos a partir de los logs** (errores por instancia cada 5 minutos como métrica del cuadro, y alertas) necesitan `vmalert`: queda con las alertas en el [`ROADMAP.md`](../ROADMAP.md).

## 7. Actualizaciones

- **Se sigue la línea LTS 1.108:** `image-updates` avisa de cada parche de esa línea (LiteLLM los saca casi a diario, así que habrá correo casi cada lunes). De una línea nueva solo avisa en la ejecución, sin correo: cambiar de línea es una decisión aparte, con sus notas de versión.
- **Al pasar de la 1.105 a la 1.108** (las notas de la v1.108.0):
  - `enforce_fallback_model_access` pasa a `true`, y el proxy no arranca si no puede cargar un destino de registros configurado. Hoy no se usa ninguno de los dos.
  - Los modelos de OpenRouter salen de la tabla de precios integrada: `get_model_info("openrouter/…")` da error. Afecta a `ext-deepseek-r1`: `lifecycle` no lo puede probar (no sale a OpenRouter); se prueba en el servidor al migrar.
  - `refusal` pasa a `message.refusal`: afecta a los clientes que lo lean.
- **Vuelta atrás:** el tag anterior y `apply` (no migra nada en la 4a).

## 8. Pasar de tu instalación actual sin cortar el servicio

La instalación de antes (una unidad Quadlet de tu usuario, con la red del host, en `0.0.0.0:4000`) y la nueva no chocan: la nueva escucha en `127.0.0.1:18130` y `18131`. Pueden estar en marcha a la vez, y los clientes se cambian de uno en uno. Lo de la plataforma va siempre con `deploy.sh`; a mano solo se toca lo que está fuera de ella: los `docker run` de los servidores de modelos y la instalación vieja.

| # | Dónde | Qué | Qué corta |
| --- | --- | --- | --- |
| 1 | Servidor, tu usuario | **Copia de lo viejo**, que es la vuelta atrás: su `.container`, su `config.yaml` y su fichero de secretos, en una carpeta tuya con permisos `0700` | Nada |
| 2 | Servidor | Cada servidor de modelos publica también en el puente de Docker (apartado 3), sin cambiar su clave: si hoy no la pide, todavía no, porque la instalación vieja lo llama sin ella. La dirección, con `ip -4 addr show docker0` | Ese servidor mientras se recrea su contenedor (vLLM tarda minutos en cargar el modelo) |
| 3 | Portátil, repo de datos | El servidor en el grupo `litellm_hosts` de `hosts.yml`; `litellm_hosts.yml` con tus servidores de modelos y tus dos instancias (apartado 5: los modelos de tu `config.yaml` viejo, sin `api_base` ni `api_key`), y sus líneas de `infra_secrets`. Ejemplo: `inventory.example/prod/` | Nada |
| 4 | Portátil | Las entradas en KeePassXC ([`SECRETS_INVENTORY.md`](../SECRETS_INVENTORY.md)): claves maestras **nuevas** (apartado 4) y la de cada servidor de modelos: **la que ya usa**, si pide una (si no, una nueva, que pedirá en el paso 8). Después, `./deploy.sh secrets --limit servidor` | Nada |
| 5 | Portátil | `./deploy.sh plan litellm --limit servidor`; si dice lo que esperas, `apply`. Arranca la nueva junto a la vieja y comprueba lo de 11.1. Después, `./deploy.sh plan check --limit servidor` | Nada |
| 6 | Cada cliente | Pruébalo (11.2) y cambia cada cliente a la URL y la clave de la instancia que le toca (apartado 2), de uno en uno | Ese cliente, al cambiarlo |
| 7 | Servidor, tu usuario | Para la vieja: `systemctl --user stop litellm.service`, quita su `.container` de `~/.config/containers/systemd/` (si es un enlace, por ejemplo de stow, quita solo el enlace) y `systemctl --user daemon-reload` | Lo que siguiera en el 4000 |
| 8 | Servidor | Cada servidor de modelos que aún no la pida, pide su clave: la entrada del paso 4 (apartado 3); los que ya la pedían, nada. Uno que no admita clave queda anotado en el [`ROADMAP.md`](../ROADMAP.md). Después, `./deploy.sh apply litellm --limit servidor`, que avisa si alguno no responde | Ese servidor mientras se recrea |
| 9 | Servidor, tu usuario | Tras unos días sin volver atrás: **borra** su fichero de secretos (`~/.config/secrets/litellm.secrets.env`), la carpeta de su configuración y la copia del paso 1, que también tiene sus secretos sin cifrar. Borrarlos no tiene vuelta atrás: es el final del camino de vuelta | Nada |

**Vuelta atrás:**

| Hasta | Qué haces |
| --- | --- |
| El paso 6 | Devuelve los clientes al 4000. La nueva puede quedarse o retirarse (11.6) |
| El paso 7 | Vuelve a poner el `.container` de la copia, `systemctl --user daemon-reload` y `systemctl --user start litellm.service`; después, los clientes |
| El paso 8 | Lo mismo, y además la vieja necesita la clave de cada servidor de modelos en su configuración, o quita `--api-key` de su `docker run` |

## 9. Fase 4b: claves virtuales con Postgres (preparada, no creada)

- **Un Postgres en el servidor principal**, en su disco interno (decisión del operador, 2026-11-30, R66). El disco USB cifrado se usará para copias, modelos y lo que no se lee a cada rato. Lo que guardaría: las claves virtuales (en hash) y los registros de gasto, sin prompts (`store_prompts_in_spend_logs` está apagado por defecto). Las credenciales de los proveedores, no: los modelos siguen en `config.yaml`.
- **Lo que queda preparado en la 4a:** el contrato y las variables del rol, para pasar de `database: none` a `postgres` con `connects_to` y `pg_hba`, como Firefly.
- **Lo que se crea entonces:** la *salt key*, que cifra lo que LiteLLM guarda en su base. Se fija antes del primer uso y no se cambia nunca.
- **Lo que queda por decidir entonces:** las copias de esa base. Hoy el backup solo vive en el portátil.

## 10. Lo que no se hace

- **La red del host:** apartado 3.
- **Gestionar vLLM, el STT o ComfyUI desde Ansible:** corren en Docker, fuera de la plataforma (SPEC 8). Pasarlos a Quadlet es otra decisión.
- **Anonimizar nombres de persona:** apartado 4.

## 11. Instalar y operar

Abajo, `servidor` es la máquina (lo que pones en `--limit`) y `<instancia>`, el `name:` de una instancia. Lo común a todas las aplicaciones (la función `svc`, `plan`, `apply`, retirar y purgar) está en [`OPERATIONS.md`](../OPERATIONS.md) y en [`README.md`](README.md), apartado 7: aquí solo va lo propio de LiteLLM. Todo cambio se hace en tu inventario y con `deploy.sh`, nunca a mano en la máquina.

### 11.1. Instalar

1. **En el servidor de modelos**, una vez: que publique también en el puente de Docker y pida clave (apartado 3). Si ya tienes una instalación de LiteLLM, sigue el apartado 8 en vez de esta lista.
2. **En tu inventario** (`litellm_hosts.yml`): la máquina en el grupo `litellm_hosts`, `litellm_model_servers` y las instancias (apartado 5; ejemplo en `inventory.example/prod/group_vars/litellm_hosts.yml`).
3. **Los secretos:** sus líneas en `infra_secrets`, sus entradas en KeePassXC ([`SECRETS_INVENTORY.md`](../SECRETS_INVENTORY.md)) y `./deploy.sh secrets --limit servidor`.
4. **`./deploy.sh plan litellm --limit servidor`** y después **`apply`**. Ningún `apply` de LiteLLM corta otra aplicación.
5. **Sus métricas**, si las quieres en el almacén: apartado 6.

**En DEV no hay vLLM.** El servidor de modelos solo para DEV lo sustituye: es el propio LiteLLM, con modelos que responden sin llamar a nada (`mock_response`) y que piden su clave, como vLLM. Se declara en `group_vars/onlydev_model_server_hosts.yml` (ejemplo en `inventory.example/dev/`), con la IP de la VM, y va antes que LiteLLM: `./deploy.sh apply onlydev-model-server --env dev --limit <vm>`. Se niega con `--env prod`. El CI usa el mismo.

**Qué comprueba cada `apply`:**

- que cada instancia pasa su comprobación de salud;
- que LiteLLM sirve los modelos del inventario, preguntándoselo a él;
- que llega a cada servidor de modelos **desde dentro del contenedor**, por el mismo camino que sus modelos (si no, avisa y sigue).

### 11.2. Probar que responde

En el propio servidor. La clave se escribe sin que se vea ni quede en el historial, y va a `curl` por su entrada estándar, no en la línea de órdenes:

```bash
read -rsp 'Clave maestra: ' LITELLM_KEY; echo     # la de esa instancia, de KeePassXC
printf 'Authorization: Bearer %s\n' "$LITELLM_KEY" \
  | curl -fsS -H @- http://127.0.0.1:18130/v1/models                     # los modelos que sirve
printf 'Authorization: Bearer %s\n' "$LITELLM_KEY" \
  | curl -fsS -H @- -H 'Content-Type: application/json' \
      -d '{"model": "qwen-fast", "messages": [{"role": "user", "content": "Di hola"}]}' \
      http://127.0.0.1:18130/v1/chat/completions                         # una respuesta de un modelo
unset LITELLM_KEY
```

- **Sin clave** responde `401`; **con un IBAN, un DNI o un correo** en la instancia externa, `400` con `Content blocked` (apartado 4).
- **Un cliente** (OpenClaw, un chat, un script) usa la API de OpenAI con dos datos: la URL base, `http://<servidor en tu tailnet>:<puerto de la instancia>/v1` (llega por `tailscale serve`), y la clave maestra de esa instancia. Qué instancia le toca a cada cliente: apartado 2.

### 11.3. Ver el estado

| Para ver | Dónde |
| --- | --- |
| Si todo está bien, de una vez | `./deploy.sh plan check --limit servidor`: acaba en `RESUMEN: todo correcto`. En «SERVICIOS DE FUERA» dice si responde cada servidor de modelos |
| Cada instancia, en la máquina | [`OPERATIONS.md`](../OPERATIONS.md), apartados 1 y 4: en marcha, sana y con sus dos puertos |
| Lo que gasta | `svc podman stats --no-stream prod-litellm-<instancia>`: memoria y procesos, frente a sus límites (5.3) |
| Peticiones, errores y tiempos | Su cuadro de mando en VictoriaMetrics, y sus búsquedas de logs en VictoriaLogs: apartado 6 |
| Sus logs, en la máquina | `sudo journalctl _SYSTEMD_USER_UNIT=prod-litellm-<instancia>.service -n 50`; qué significa cada error, en [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md), apartado 16 |

### 11.4. Cambiar algo

Cada cambio es: tu inventario, `./deploy.sh plan litellm --limit servidor` y `apply`. El `apply` reinicia **solo la instancia cuya configuración cambia** (su `config.yaml` lleva un hash en la unidad); esa instancia deja de atender unos segundos y las respuestas en curso tienen hasta `graceful_shutdown` para terminar.

| Quiero | Qué cambio | Además |
| --- | --- | --- |
| Añadir, cambiar o quitar un modelo | `models:` de la instancia (5.2). En la externa, su nombre empieza por `ext-` | El `apply` comprueba que la instancia sirve lo que dice el inventario |
| Un servidor de modelos nuevo | Una entrada en `litellm_model_servers` (5.1) y su dirección en el `egress` de la instancia local, si no está | Su línea en `infra_secrets`, con las instancias que lo usan en `readers:`; su entrada en KeePassXC y `./deploy.sh secrets --limit servidor`, antes del `apply` |
| Un proveedor externo nuevo | `keys:` de la instancia externa y sus modelos con `key:` (5.2) | Su línea `litellm-<instancia>-<proveedor>-key` en `infra_secrets`, su entrada en KeePassXC y `secrets`, antes del `apply` |
| Un ajuste (logs, tiempos, recursos, filtros) | La instancia (5.3) | Nada |
| Lo que bloquea el filtro | `litellm_personal_data_patterns` en `litellm_hosts.yml`. **Sustituye la lista entera:** copia la de `roles/litellm/defaults/main.yml` y cambia lo que quieras | Vale para todas las instancias con `personal-data` |

**Rotar una clave** no cambia la configuración, así que el `apply` no reinicia nada: LiteLLM la lee al arrancar y hay que reiniciar la instancia a mano.

| Clave | Orden de los pasos |
| --- | --- |
| La maestra de una instancia | KeePassXC → `./deploy.sh secrets --rotate litellm-<instancia>-master-key --limit servidor` → en la máquina, `svc systemctl --user restart prod-litellm-<instancia>.service` → la nueva en cada cliente de esa instancia |
| La de un servidor de modelos | Primero en el servidor (su `--api-key`) → KeePassXC → `--rotate <servidor>-api-key` → reiniciar cada instancia que la lee. Entre el primer paso y el último, sus modelos fallan |
| La de un proveedor | Una nueva en el proveedor → KeePassXC → `--rotate litellm-<instancia>-<proveedor>-key` → reiniciar la instancia → revoca la vieja en el proveedor |

### 11.5. Varias instancias

- **Cuándo:** una instancia es una frontera de confianza (apartado 2). Lo normal es una local y otra externa por máquina; otra más, para un cliente que lo pida por contrato.
- **Cuántas:** hasta cinco por máquina. La API, del x130 al x134, y sus métricas, del x135 al x139, en el mismo orden ([`NAMING.md`](../NAMING.md), apartado 10). Ansible rechaza un puerto repetido o fuera del bloque.
- **Sus ajustes van en la instancia**, nunca como variables `litellm_*` del inventario: esas ganarían a todas las instancias.
- **Ejemplo**, una tercera instancia local, `clientea`, en `litellm_instances`:

  ```yaml
    - name: clientea
      networking:
        inbound: {publish: ["127.0.0.1:18132:4000", "127.0.0.1:18137:4001"], tailscale_serve: [18132]}
        egress: ["172.17.0.1/32"]
      models:
        - model_name: qwen-fast
          server: vllm-qwen
          litellm_params: {model: "hosted_vllm//models/Qwen/example", max_tokens: 400}
  ```

  En `infra_secrets`, su clave maestra (`litellm-clientea-master-key`, con `readers: [litellm-clientea]`) y `litellm-clientea` en los `readers:` de `vllm-qwen-api-key`. Después, su entrada en KeePassXC, `secrets`, `plan` y `apply`. Para sus métricas, una línea más en `obs_agent_extra_targets` (`job: litellm-clientea`, `target: "127.0.0.1:18137"`) y `apply obs-agent` (apartado 6).
- **En otra máquina:** la máquina en el grupo `litellm_hosts` y, en `host_vars/<máquina>.yml` del repo de datos, sus propios `litellm_model_servers` y `litellm_instances`. Lo de `group_vars/litellm_hosts.yml` vale para todas las máquinas del grupo, así que con dos máquinas pon las instancias de cada una en su `host_vars`. Sus secretos, con `--limit <máquina>`.

### 11.6. Quitar una instancia

La instancia tiene que seguir en el inventario mientras la quitas: un `apply` solo retira o purga lo que está declarado.

1. **Retirarla:** `./deploy.sh apply litellm --limit servidor --retire <instancia>`. Se va el contenedor; su configuración y sus secretos se quedan. **Si no la quitas del inventario, el siguiente `apply` la vuelve a arrancar.**
2. **Purgarla**, si no va a volver: `./deploy.sh apply litellm --limit servidor --purge <instancia>`. Borra su configuración, su red de salida y sus secretos propios (la clave maestra y las de sus proveedores); no tiene datos que copiar. **No tiene vuelta atrás en la máquina:** las claves siguen en KeePassXC hasta que las borres tú. Las de los servidores de modelos se quedan: las comparten otras instancias.
3. **Después, lo que dice el `apply`:** quítala de `litellm_instances`; sus líneas de `infra_secrets` y su nombre de los `readers:` de las demás; sus entradas de KeePassXC; su línea de `obs_agent_extra_targets`; revoca sus claves en cada proveedor. Su `tailscale serve` se quita a mano: `sudo tailscale serve --tcp=<puerto> tcp://localhost:<puerto> off`.

**Quitar LiteLLM de una máquina:** purga cada instancia y saca la máquina del grupo `litellm_hosts`.

### 11.7. Empezar de cero con una instancia

No guarda datos en la fase 4a.

1. `./deploy.sh apply litellm --limit servidor --purge <instancia>`.
2. Vuelve a crear sus secretos (`./deploy.sh secrets --limit servidor`).
3. `apply`.

### 11.8. Actualizar

Llega un correo de `image-updates` con cada parche de la línea 1.108 ([`IMAGE_UPDATES.md`](../IMAGE_UPDATES.md)). Lo propio de LiteLLM, lo que cambia entre versiones y la vuelta atrás: apartado 7.

## 12. Lo que vio `lifecycle` (2026-12-02)

Las dos cosas se aceptan (R66, decisión del operador del 2026-12-02):

- **Los secretos en `podman inspect`:** con Podman 4.9.3 (el del servidor), `podman inspect` del contenedor enseña el valor de los secretos `type=env`. Solo puede hacerlo `svc_runner` (o root), que ya puede leer los secretos de Podman, guardados sin cifrar (SPEC 4.5, riesgo conocido), y el entorno del proceso. En Podman 5 ya no se ve. **Nunca pegues un `podman inspect` de LiteLLM** en un chat, una incidencia o un log: usa `--format` con lo que necesites.
- **La interfaz web:** con `DISABLE_ADMIN_UI=True`, la v1.108 sigue sirviendo sus páginas en `/ui/`, pero no deja entrar: el inicio de sesión responde 401, también con la clave maestra. Se revisa en la fase 4b.
