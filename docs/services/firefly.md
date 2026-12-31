# Firefly III (`ff`): requisitos (fase 2)

**`ff` es Firefly III:** su nombre corto en todo lo que se crea en la máquina. La instancia `laptop` es `prod-ff-laptop`, con su base `ff_laptop`. En el código y el inventario se llama `firefly` (`roles/firefly`, `firefly_instances`). Instalarla, paso a paso: [`INSTALL.md`](INSTALL.md).

Qué tiene que cumplir Firefly III antes de escribir su código. Es una propuesta: lo que esté aquí y no en SPEC, sección 3, se aprueba con este PR. Lo marcado 🔍 se verifica en DEV durante la fase y el PR que lo verifique lo deja escrito.

Ahí van tus finanzas. Por eso el principio es: **Firefly no puede enviar nada fuera del portátil**, y eso lo garantiza la red, no un ajuste de la aplicación.

**Usa la Postgres de la plataforma:** una instancia de Postgres del portátil (`networking.connects_to: [pg-laptop]`, que es `prod-pg-laptop`). Sin base dentro del contenedor ni SQLite.

Este documento dice solo lo propio de Firefly. Lo común (nombres, secretos, backups, red, Postgres) está en SPEC y en [`POSTGRES.md`](../POSTGRES.md), y aquí solo se enlaza.

**Por instancias (R48):** Firefly se despliega como cualquier aplicación, por instancias independientes: por ejemplo `casa` para el día a día y `canary` para probar una versión nueva. Cada una con su base, su red, su puerto, sus secretos y sus justificantes. Las reglas comunes, cómo se declaran y los nombres, en [`README.md`](README.md). Abajo, `<instancia>` es el nombre de la tuya.

## 1. Uso

| Tema | Decisión |
| --- | --- |
| Usuarios | Uno: el operador |
| Desde dónde | Solo desde el navegador del portátil (`networking.inbound.publish` en `127.0.0.1`). El móvil queda para más adelante (apartado 8) |
| Cómo entran los datos | A mano y con extractos del banco en CSV. Sin conexión con el banco. Los CSV, con el Data Importer de Firefly: [`firefly_importer.md`](firefly_importer.md) |
| Monedas | Euros y dólares. Los tipos de cambio se meten a mano, porque los automáticos van por internet |
| Criptomonedas | Solo si es fácil y estándar: crearla como una moneda más (por ejemplo, `BTC`) y anotar los saldos a mano, sin cotizaciones automáticas. Bitcoin cabe: cada moneda admite de 0 a 12 decimales y las cantidades se guardan con 12 (código de Firefly 6.7.9) |
| Justificantes | Los ficheros que adjuntas a un movimiento (la foto de un ticket, el PDF de una factura). Firefly los guarda en un volumen propio, que entra en el backup (apartado 5) |

## 2. Red: sin salida a internet

Así es mientras no escribas `networking.egress` en la instancia ([`README.md`](README.md), apartado 4): Firefly no la necesita para funcionar.

- **Cada instancia está en su red de Podman interna**, sin salida, cuyo único otro miembro es su Postgres: `prod-ff-<instancia>-pg-main-net` ([SPEC](../SPEC.md) 4.4, 4.12). Ni internet, ni la red de casa, ni otros contenedores.
- **Se llega a él solo desde el portátil**, por un puerto en `127.0.0.1`, publicado desde esa misma red interna. Elegido por el operador el 2026-11-07 frente a un proxy delante o una segunda red. Sin root funciona y el contenedor sigue sin salida (comprobado con Podman 4.9.3, [`COMPATIBILITY.md`](../COMPATIBILITY.md)); con root no funcionaría. Probado en `lifecycle` con Podman 4.9; 🔍 falta probarlo en el portátil, con Podman 5 y SELinux.
- **Es un servicio de `svc_runner`.** Quién lo arranca lo dice su `start_mode`: `always` (por defecto), la máquina al encender; `on_demand`, tú, su importador o sus tareas ([`START_MODE.md`](../START_MODE.md)). Al arrancar enciende también su Postgres. Se abre desde el menú de Sway con su lanzador (R47), que solo abre el navegador: si está parado, no conecta.
- **Se prueba en `lifecycle`**, que comprueba que desde el contenedor de Firefly:
  - no se llega a una IP pública;
  - no se resuelve un nombre de internet;
  - no se llega a otra red de la plataforma.
- **Segunda capa, por si un día se abre la red por error:** todo lo que Firefly podría enviar fuera, apagado.

  | Ajuste | Qué haría si estuviera encendido |
  | --- | --- |
  | `ENABLE_EXTERNAL_RATES=false` | Descargar tipos de cambio de un almacén en Azure del autor |
  | `ENABLE_EXTERNAL_MAP=false` | Cargar un mapa externo para ubicar movimientos |
  | `ALLOW_WEBHOOKS=false` | Enviar avisos a otras direcciones |
  | `MAIL_MAILER=log` y `SEND_ERROR_MESSAGE=false` | Enviar correos, también un informe por cada error (`SEND_ERROR_MESSAGE` viene en `true`) |
  | Sin `TRACKER_*` | Analítica (Matomo) |
  | Comprobación de versiones: **«No»** en la administración, tras instalar | Consultar GitHub. De las versiones nuevas ya avisa `image-updates` |

  Las tres primeras ya no mandan en Firefly 6.7: solo dan el valor inicial, y el ajuste de verdad está en la administración (*Administration → Configuration*), guardado en la base. Al instalar se quedan apagadas; no las enciendas. La comprobación de contraseñas filtradas (casilla al cambiar la contraseña) consulta `api.pwnedpasswords.com`: con la red cerrada falla y Firefly sigue sin ella.

## 3. Seguridad

- **Acceso:**
  - registro cerrado tras crear tu usuario;
  - doble factor (TOTP) obligatorio, con KeePassXC;
  - sesiones con caducidad.
- **Secretos** en KeePassXC, grupo de la instalación, pasados como secretos de Podman. Firefly lee del fichero las variables terminadas en `_FILE`:
  - `ff-<instancia>-app-key`: `APP_KEY`, exactamente 32 caracteres. Si se pierde, se pierden las sesiones y las claves de la API; va en KeePassXC como cualquier otro secreto;
  - `ff-<instancia>-db-password`: la contraseña de su usuario de Postgres (`ff_<instancia>`).
- **Contenedor endurecido**, como el resto:
  - sin root (`www-data`) y sin capacidades extra;
  - con límites de memoria, CPU y procesos como variables (R46): 512 MB, 1 CPU y 200 procesos, que se cambian por instancia en el inventario (`memory`, `cpus`, `pids_limit`). Medido en DEV el 2026-11-11, en uso: 70 MB, 3 % de CPU y 12 procesos; los valores por defecto dejan holgura de sobra; y healthcheck en `/health`, que solo responde `OK` si Firefly lee su base;
  - imagen por digest, que existe para `linux/amd64` y `linux/arm64` (comprobado por el operador el 2026-11-08).
- **Logs sin datos financieros:** `APP_DEBUG=false`, nivel `notice` y al journal de `svc_runner` (`LOG_CHANNEL=stdout`). El registro de auditoría, **apagado** (`AUDIT_LOG_LEVEL=emergency`, el valor por defecto): según Firefly, «puede contener información financiera sensible». Decidido por el operador el 2026-11-08.
- **Postgres** (según [`POSTGRES.md`](../POSTGRES.md)):
  - **una base por instancia**, nunca compartida: `ff_<instancia>`, con su esquema del mismo nombre y sus grupos `ff_<instancia>_owner`, `_writer` y `_reader` (R35, R36, R48);
  - Firefly migra sola, así que cada instancia usa un único usuario, `ff_<instancia>`, en su `_owner` (`POSTGRES.md`, tabla de usuarios); la instancia lo dice con `connects_to: [pg-<instancia>]` y `pg_hba: [{instance: pg-<instancia>, database: ff_<instancia>}]` ([`NETWORK.md`](../NETWORK.md));
  - sus tablas, en el esquema de su base (`PGSQL_SCHEMA=ff_<instancia>`) y de su `_owner`: la base no tiene esquema `public` (probado en `lifecycle`);
  - `pg_hba` generado: cada usuario, solo en su base y solo desde la red de Firefly, cuya subred elige Podman (R45).

## 4. Actualizaciones

- **Igual que las demás imágenes:**
  1. digest fijo;
  2. aviso semanal de `image-updates`;
  3. PR;
  4. DEV y producción, con `--limit`.

  Nunca se actualiza sola.
- **Antes de cambiar la imagen, una copia de la base**, como ya hace Postgres (`reason=pre-upgrade`). Una versión nueva cambia la estructura de la base al arrancar, y no se vuelve atrás solo con la imagen: volver atrás es restaurar la base más la imagen anterior.
- **Etiquetas de Firefly:** `fireflyiii/core` publica versiones exactas con prefijo, `version-6.7.9`, y etiquetas que se mueven con cada parche, `version-6.7` (consultado el 2026-11-08 con `skopeo list-tags`; su [documentación](https://docs.firefly-iii.org/references/faq/docker/) solo nombra `latest`, `beta`, `alpha` y `develop`). Se vigila la exacta: `# track: version-6.7.23`. `image-updates` reconoce las versiones con prefijo desde la fase 2 (la regla, en la cabecera de `playbooks/group_vars/all/images.yml`).
- **Las tareas programadas de Firefly** (movimientos recurrentes, presupuestos automáticos y avisos de facturas), con un temporizador diario de `svc_runner` que lanza `php artisan firefly-iii:cron` dentro del contenedor. Sin red añadida, y sin `STATIC_CRON_TOKEN`: según la [documentación de Firefly](https://docs.firefly-iii.org/how-to/firefly-iii/advanced/cron/), el token solo hace falta para lanzarlo por la web.

## 5. Copias y restauración

- **La base de cada instancia** (`ff_<instancia>`) entra sola en el backup diario: se vuelcan todas las bases, cada una en sus propias copias.
- **El volumen de justificantes no entra en el backup salvo que lo pidas:** `backup: [uploads]` en la instancia ([`README.md`](README.md), apartado 8). Por defecto no se copia, porque el operador ya copia sus justificantes por otra vía.
- **Restaurar la base**, probado en `lifecycle` y escrito en [`OPERATIONS.md`](../OPERATIONS.md), desde la copia local y desde la del servidor principal. Con los permisos de la base repuestos por Ansible (pendiente «Restaurar bases de aplicaciones»). El volumen, si lo copias: [`README.md`](README.md), apartado 8.
- **Conservación:** la de la máquina ([`BACKUPS.md`](../BACKUPS.md), apartado 6), que guarda cinco copias anuales. Hacienda puede revisar 4 años, así que da para los justificantes de la declaración.

## 6. Lo que importa para las cuentas

- **Cuadre con el banco:** conciliar cada cuenta con el saldo del extracto. Es lo que dice que no falta ni sobra nada.
- **Duplicados:** importar el mismo CSV dos veces no duplica movimientos. Se prueba en DEV con un fichero falso.
- **Datos de prueba siempre falsos** en DEV y en el CI. Nunca un extracto real fuera del portátil de producción.

## 7. La IA local, más adelante (fases 4 y 5)

En la fase 2 solo se deja listo el grupo `ff_<instancia>_reader` y se prueba que no puede escribir ni entrar en la base de otra instancia. El resto se diseña en su fase. Requisitos desde ya:

- **Solo lectura, garantizada por la base y no por la IA.** Entra con un usuario propio del grupo `ff_<instancia>_reader`, nunca con el usuario `ff_<instancia>` ni con un token de su API, que da acceso a todo 🔍.
- **Que vea solo lo necesario:** unas vistas preparadas (movimientos, categorías, saldos), no toda la base, que tiene usuarios, tokens y sesiones.
- **Nunca un modelo externo.** LiteLLM, en el servidor principal, apunta también a IAs de fuera. Lo que lea datos de Firefly solo puede llegar a vLLM local:
  - con su propia ruta o clave, limitada a los modelos locales 🔍;
  - y sin salida a internet en su red.

  Un nombre de modelo equivocado no puede acabar en un proveedor externo.
- **Nada guardado en el servidor principal.** Se trata como no fiable. Por Tailscale los datos viajan cifrados, pero ni vLLM ni LiteLLM pueden guardar en logs lo que preguntes ni lo que responda 🔍.

## 8. El móvil, si algún día lo quieres

Lo que supondría:

- **Firefly visible en tu red de Tailscale** con `tailscale serve`, en HTTPS. Firefly seguiría sin salida a internet: `serve` solo deja entrar.
- **Lo vería cualquier dispositivo de tu Tailscale**, salvo que se limite con las reglas de acceso de Tailscale. El doble factor pasa a ser imprescindible.
- **Si pierdes el móvil**, quien lo tenga desbloqueado entra en tu red y en las sesiones abiertas. Habría que caducar sesiones y poder quitar el móvil de Tailscale enseguida.
- **Las apps de móvil para Firefly son de terceros.** El navegador del móvil es lo más simple.

Queda en el ROADMAP. No entra en la fase 2.
