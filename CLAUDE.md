# Instrucciones para agentes de IA

Lee `docs/SPEC.md` antes de cualquier tarea. Es la fuente de verdad: lo que no esté ahí no está decidido.

## Reglas que no se saltan

- **Solo PRs.** Trabajas en una rama y abres un PR en borrador. Nunca haces merge, no creas tags y no accedes a servidores. El `apply` lo ejecuta solo el operador.
- **Una fase cada vez** (SPEC, sección 6). Cada PR comprueba el criterio de hecho de su fase. No avances sin aprobación.
- **No reabras decisiones cerradas** (SPEC, sección 3). Lo abierto (sección 7) se propone y se espera aprobación.
- **Podman 4.9 es el mínimo.** Comprueba cada clave de Quadlet en la documentación de 4.9. Nada de `Notify=healthy`, ficheros `.pod` ni opciones de slirp4netns o pasta.
- **Imágenes por digest**, nunca `:latest`.
- **La imagen de Ansible no se toca sin preguntar antes al operador.** Antes de cambiar `execution-environment.yml`, el digest de `ansible-navigator.yml` o algo que acabe dentro de la imagen (sus dependencias, `scripts/requirements-ee-build.txt`, `.github/workflows/ee-image.yml`), explícale qué cambiarías y por qué, y espera a que lo apruebe. En el PR, dilo en la primera línea de la descripción. Esa imagen recibe la contraseña de KeePassXC, las de sudo y el agente SSH.
- **Cero secretos** en el repo, logs, ejemplos o el chat. Solo nombres de secretos y valores ficticios.
- **No inventes** módulos, opciones ni parámetros. Si no puedes verificarlo en la documentación oficial, dilo en el PR.
- **Simplicidad.** El operador es una sola persona. Justifica cualquier herramienta nueva.
- **Solo software libre y gratuito.** Ansible comunitario; nada de Automation Platform, Automation Hub ni imágenes con suscripción.
- **Skills de terceros: ninguna salvo que sea imprescindible** (R71). Antes de descargar o instalar una, di al operador cuál, de dónde viene y qué ejecuta, y espera a que lo apruebe. Las skills del repo las comprueba `tests/unit/test_skills.py`.
- **Nunca se adapta un test para que pase.** Si un test falla, se cambia el código hasta que lo pase. Si crees que lo que está mal es el test, para y pregunta al operador.
- **Quién arranca cada contenedor (`start_mode`) y cada temporizador no se toca** (R72 y R74, `docs/START_MODE.md`). Lo decide el código: la fuente de la verdad es `tests/lifecycle/start-mode/cases.yml`, y no lo que recuerdes. Si algo se comporta de otra forma o aparece un caso que no está, para y analízalo con el operador antes de escribir nada.
- **Si el CI falla 5 veces por lo mismo**, para y pregunta.

## Qué leer para cada tarea

No leas todo el repo: lee lo que pide la tarea. Cada cosa se explica en un solo sitio; los demás documentos enlazan, no repiten.

| Tarea | Lee |
| --- | --- |
| Cualquiera | `docs/SPEC.md` (secciones 3, 4, 6 a 8) y la fila de la fase en `docs/ROADMAP.md` |
| Cualquier nombre nuevo (contenedor, red, volumen, secreto, variable, base) | `docs/NAMING.md`: es obligatoria |
| Un servicio (Firefly, pgAdmin…) | `docs/services/README.md` (lo común e instancias), `docs/services/INSTALL.md` (instalar, paso a paso), `docs/services/<servicio>.md`, `roles/<servicio>/` y su `CLAUDE.md`, si lo tiene |
| Añadir una aplicación nueva | `docs/services/ADD_APP.md`: la lista ordenada, de la ficha a la entrega |
| Postgres, bases o usuarios | `docs/POSTGRES.md` y `roles/postgres/` |
| La red (`connects_to`, `pg_hba`, `inbound`, `egress`) | `docs/NETWORK.md`: reglas, casos y orden de los `apply`; `plugins/filter/networking.py` |
| Qué arranca solo, qué arranca el operador, tareas y temporizadores | `docs/START_MODE.md` y `tests/lifecycle/start-mode/cases.yml` |
| Métricas o logs (observabilidad) | `docs/OBSERVABILITY.md` (cómo funciona, diagrama y qué hacer al añadir una aplicación o una máquina) y SPEC 4.8 |
| Backups o restaurar | `docs/BACKUPS.md` (cómo funcionan), SPEC 4.11, `roles/backup/`, `roles/backup_server/` y `docs/OPERATIONS.md`, apartado 5 |
| Secretos | SPEC 4.5, `docs/SECRETS_INVENTORY.md` y `playbooks/secrets.yml` |
| Escribir o aplicar una orden (un parche de otra IA) | `docs/WORKFLOW.md`, «Si una IA escribe el cambio y otra lo aplica»: quién prueba qué y cómo se deja escrito |
| Despliegue o `deploy.sh` | SPEC 4.10, `deploy.sh` y `docs/WORKFLOW.md` |
| Una imagen nueva (`image-updates`, digest, canario) | `docs/IMAGE_UPDATES.md` y `playbooks/group_vars/all/images.yml` |
| Un fallo | `docs/TROUBLESHOOTING.md`, en la pieza que falla |
| Cómo encaja todo | `docs/ARCHITECTURE.md` |
| Por qué algo es así | `docs/DECISIONS.md`, solo la R que lo cita |
| Una auditoría | `docs/ARCHITECTURE.md` y, por pieza, lo de esta tabla |

## Dónde va cada cosa nueva

- **Un servicio nuevo:** siempre por instancias y con un nombre corto (añádelo a la tabla de `docs/NAMING.md`, apartado 2, y sigue su lista del apartado 9), con lo común de [`docs/services/README.md`](docs/services/README.md) (R48) y su contrato declarado en el rol (apartado 9 de esa página, R56): una base de datos por instancia, nunca un esquema compartido. Su rol en `roles/<servicio>/`, su página en `docs/services/<servicio>.md` (solo lo propio de ese servicio) y un `CLAUDE.md` corto en su rol: qué no se toca, qué tests tiene y qué leer.
- **Al añadirlo, al día:** las tablas de `docs/ARCHITECTURE.md`, `docs/OPERATIONS.md` (apartados 1 y 4) y `docs/TROUBLESHOOTING.md` (una sección), y `docs/SECRETS_INVENTORY.md`. No se copian textos entre ellos.
- **Software propio** (por ejemplo `rag`): en su propio repo, que publica su imagen (SPEC 5.5). Aquí solo su despliegue.

## Convenciones

- Documentación y mensajes en español; código, variables y commits en inglés.
- Commits con prefijo convencional (`feat:`, `fix:`, `docs:`, `chore:`, `ci:`).
- Lista completa de prohibiciones: SPEC, sección 8.
- **Procedimientos guiados** (como `docs/services/ADD_APP.md`; las skills de `.claude/skills/` solo remiten a ellos, para que valgan con cualquier IA): al terminar una tarea guiada por uno, evalúa con el operador lo que no previó y propón el cambio en un PR propio.
