# Rol `litellm`

LiteLLM, la pasarela de modelos de IA, en contenedores Quadlet sin root, **por instancias** (R48): `playbooks/litellm.yml` aplica el rol una vez por cada elemento de `litellm_instances`. Requisitos y decisiones: [`docs/services/litellm.md`](../../docs/services/litellm.md) y R66; lo común a toda aplicación: [`docs/services/README.md`](../../docs/services/README.md).

## Qué leer

- `docs/services/litellm.md`: las dos instancias, la red hacia los servidores de modelos, la seguridad y la configuración.
- `plugins/filter/litellm.py`: qué se rechaza de una instancia y cómo se escribe su `config.yaml`.
- `docs/NETWORK.md` (la salida, `egress`) y `docs/COMPATIBILITY.md` (claves de Podman 4.9, SELinux y ficheros montados).

## Qué no se toca

- **La frontera es la instancia** (R66). Una instancia con `keys:` es externa: todos sus modelos se llaman `ext-…` y usan una clave de proveedor. Una sin `keys:` es local: solo modelos de sus servidores de modelos y nunca `egress: true`. Lo comprueba `litellm_problems`.
- **`api_base` y `api_key` nunca en el inventario:** los pone el rol desde el servidor de modelos o la clave de proveedor.
- **Lo que fija el rol:** la clave maestra desde su secreto, la interfaz web y la documentación de la API apagadas, el modo sin conexión, la telemetría apagada, los registros en JSON y sin prompts, y `trusted_proxy_ranges: []`. Los `*_settings_extra` no pueden cambiarlo.
- **Los secretos, como variables de entorno** (`Secret=…,type=env`): LiteLLM solo los lee del entorno (excepción de SPEC 4.5). Nunca en la línea de órdenes: la comprobación de modelos los lee dentro del contenedor.
- **La configuración se monta por su carpeta**, solo lectura, y su hash va en la unidad: un `config.yaml` nuevo reinicia el contenedor. Así, con SELinux, el contenedor nunca lee un fichero nuevo sin reiniciarse (`docs/COMPATIBILITY.md`).
- **Cada `apply` pregunta a LiteLLM** qué modelos sirve y los compara con el inventario (criterio de hecho de la fase 4a, SPEC 6). Y pregunta, desde dentro del contenedor, si llega a cada servidor de modelos: si no, es un aviso, no un fallo (R66). Desde la máquina no se vería el problema de pasta de Podman 5 y 6.
- **Sin red del host** (R66) y sin `User=`: el root de la imagen es el usuario de servicio.

## Tests

- `lint`: renderiza `litellm.container` y su red de salida, política y generador de Podman 4.9; la copia de referencia en `tests/quadlet/golden`.
- `unit`: el contrato (`test_app_contract.py`) y `test_litellm.py` (rechazos, `config.yaml`, secretos y patrones de datos personales).
- `lifecycle`, job `litellm` (`tests/lifecycle/check-litellm.sh`): las dos instancias contra el servidor de modelos solo para DEV (`roles/onlydev_model_server`, el propio LiteLLM con `mock_response`, en el puente de Docker del runner). Rechazos, plan, apply, reaplicar sin cambios, endurecimiento, secretos, interfaz cerrada, los modelos, de punta a punta, el filtro, métricas, logs sin prompts, reinicio por configuración nueva, `check`, el servidor de modelos caído, retirar, purgar y quitar.
- El cuadro de mando, `files/dashboards/litellm.json`: lo valida `test_dashboards.py`, y `lifecycle` comprueba que cada métrica que usa existe.
