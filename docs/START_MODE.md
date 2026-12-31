# Quién arranca cada contenedor

Qué se queda en marcha, qué arrancas tú y qué se lanza a su hora. Vale para **todos** los contenedores y tareas de la plataforma, los de hoy y los que vengan (R72, R74).

> **Esto lo decide el código, no una persona ni una IA.** La fuente de la verdad es [`tests/lifecycle/start-mode/cases.yml`](../tests/lifecycle/start-mode/cases.yml): de ahí salen las tablas de esta página, y el CI ejecuta cada caso con systemd y Podman de verdad. **No se toca.** Si algo se comporta de otra forma, está mal el código. Si aparece un caso que no está, se para y se analiza con el operador antes de escribir nada (apartado 7).

## 1. En dos frases

- **`start_mode: always`** (por defecto): la arrancan la máquina al encender y cada `apply`.
- **`start_mode: on_demand`**: parada hasta que alguien la pida: tú, un temporizador si es una tarea con `schedule`, u otra que la necesite (apartado 4).

**El modo dice quién la arranca, no quién la para.** Nada se para por falta de uso: una tarea termina sola, y un servicio lo paras tú con `systemctl --user stop`, sea `always` u `on_demand`.

**Servicio o tarea:** un servicio se queda en marcha (pgAdmin); una tarea hace su trabajo y termina (una copia). No lo eliges tú: lo dice su unidad, que en una tarea lleva `Type=oneshot`.

```mermaid
flowchart TD
    A{¿Termina sola<br>cuando acaba?} -->|No: es un servicio| B{¿Que la arranque<br>la máquina al encender?}
    A -->|Sí: es una tarea| C{¿Tiene que<br>lanzarse sola?}
    B -->|Sí| D[start_mode: always]
    B -->|No: yo, u otra<br>que la necesite| E[start_mode: on_demand]
    C -->|No, la lanzo yo| F[start_mode: on_demand]
    C -->|Sí, a una hora| G[start_mode: on_demand<br>y schedule]
```

## 2. Qué combinaciones valen

<!-- cases: modes -->
|  | ¿Vale? | Cuándo está en marcha, o por qué no vale |
| --- | --- | --- |
| Servicio, `always` | ✅ | Desde que se enciende la máquina, hasta que tú la pares |
| Servicio, `on_demand` | ✅ | Cuando lo arranques tú, u otro que lo necesite |
| Servicio, `always` y `schedule` | ❌ | Error: lo que está siempre en marcha no tiene hora de arrancar |
| Servicio, `on_demand` y `schedule` | ❌ | Error: nadie lo pararía |
| Tarea, `always` | ❌ | Error: una tarea termina, no puede estar siempre en marcha |
| Tarea, `on_demand` | ✅ | Cuando tú la lances |
| Tarea, `always` y `schedule` | ❌ | Error: una tarea termina, no puede estar siempre en marcha |
| Tarea, `on_demand` y `schedule` | ✅ | A su hora, y cuando tú la lances |
<!-- end -->

Una que no vale para el `plan` y el `apply` **antes de escribir nada**, con un mensaje que dice qué poner. También:

- un `schedule` que systemd no entiende, o sin comillas (YAML lee `10:30` como un número);
- un `schedule` nuevo que no va a llegar nunca, como el 30 de febrero o una fecha pasada;
- los nombres antiguos, `manual` y `scheduled`.

## 3. Los estados

```mermaid
stateDiagram-v2
    direction LR
    state "Parada, sin error" as parada
    state "Arrancando" as arrancando
    state "En marcha" as marcha
    state "Parando" as parando
    state "Parada, con error" as error
    [*] --> parada: apply la instala
    parada --> arrancando: la máquina, un apply, tú,<br>su hora u otra que la necesita
    arrancando --> marcha: servicio
    arrancando --> parando: la tarea termina bien
    arrancando --> error: la tarea falla
    marcha --> arrancando: el servicio falla,<br>systemd lo reintenta
    arrancando --> error: 5 arranques en 10 s,<br>systemd desiste
    marcha --> parando: la paras, o termina sola
    parando --> parada
    error --> arrancando: tú, su hora,<br>o un apply si es always
    parada --> [*]: --retire
```

- Una tarea hace su trabajo en «Arrancando»: para systemd, solo ha arrancado cuando ha terminado.
- Al apagar la máquina se olvida todo: al encender, cada una parte de «Parada, sin error».
- **5 arranques en 10 s** es el límite de fábrica de systemd. Un contenedor que tarda más de 2 s en caerse no llega a él: se reintenta sin fin, y `check` lo enseña como `NO ESTÁ EN MARCHA (activating)`.

## 4. Qué pasa en cada caso

<!-- cases: events -->
| Qué pasa | Cómo estaba | Servicio `always` | Servicio `on_demand` | Tarea `on_demand` | Tarea con `schedule` |
| --- | --- | --- | --- | --- | --- |
| La máquina se enciende o se reinicia | En marcha | Arranca | Parada, sin error | Parada, sin error | Parada, sin error |
| La máquina se enciende o se reinicia | Parada, sin error | Arranca | Parada, sin error | Parada, sin error | Parada, sin error |
| La máquina se enciende o se reinicia | Parada, con error | Arranca | Parada, sin error | Parada, sin error | Parada, sin error |
| La máquina se enciende, y su hora pasó mientras estaba apagada | Parada, sin error | Arranca | Parada, sin error | Parada, sin error | Arranca |
| Tú la arrancas | En marcha | Sigue en marcha, sin tocarla | Sigue en marcha, sin tocarla | Sigue en marcha, sin tocarla | Sigue en marcha, sin tocarla |
| Tú la arrancas | Parada, sin error | Arranca | Arranca | Arranca | Arranca |
| Tú la arrancas | Parada, con error | Arranca | Arranca | Arranca | Arranca |
| Tú la paras | En marcha | Parada, sin error | Parada, sin error | Parada, sin error | Parada, sin error |
| Termina sola, sin error | En marcha | Parada, sin error | Parada, sin error | Parada, sin error | Parada, sin error |
| Falla una vez | En marcha | Se reinicia | Se reinicia | Parada, con error | Parada, con error |
| Falla una y otra vez | En marcha | Parada, con error | Parada, con error | Parada, con error | Parada, con error |
| Llega su hora | En marcha | — | — | — | Sigue en marcha, sin tocarla |
| Llega su hora | Parada, sin error | — | — | — | Arranca |
| Llega su hora | Parada, con error | — | — | — | Arranca |
| Termina, y mientras trabajaba volvió a llegar su hora (la había lanzado su temporizador) | En marcha | — | — | — | Arranca |
| Un apply sin cambios | En marcha | Sigue en marcha, sin tocarla | Sigue en marcha, sin tocarla | Sigue en marcha, sin tocarla | Sigue en marcha, sin tocarla |
| Un apply sin cambios | Parada, sin error | Arranca | Parada, sin error | Parada, sin error | Parada, sin error |
| Un apply sin cambios | Parada, con error | Arranca | Parada, con error | Parada, con error | Parada, con error |
| Un apply que cambia su unidad | En marcha | Se reinicia | Se reinicia | Sigue en marcha, sin tocarla | Sigue en marcha, sin tocarla |
| Un apply que cambia su unidad | Parada, sin error | Arranca | Parada, sin error | Parada, sin error | Parada, sin error |
| Un apply que cambia su unidad | Parada, con error | Arranca | Parada, con error | Parada, con error | Parada, con error |
| Un apply que rehace su red (con una tarea trabajando, se niega) | En marcha | Se reinicia | Se reinicia | Sigue en marcha, sin tocarla | Sigue en marcha, sin tocarla |
| Tras un apply, no pasa su comprobación de salud | En marcha | Parada, sin error | Parada, sin error | — | — |
<!-- end -->

- **«Sigue en marcha, sin tocarla»** es literal: el mismo proceso, sin reiniciar.
- **Tú paras una tarea a medias:** la tabla dice «Parada, sin error», que es lo que pasa si su programa termina bien al recibir la señal. Si no, queda con error, y se vuelve a lanzar igual:

  | Qué hace su programa | Cómo queda |
  | --- | --- |
  | Termina con 0 | Parada, sin error |
  | No hace caso, pero acaba su trabajo antes de 90 s | Parada, sin error: el `stop` espera a que acabe |
  | No hace caso y pasan los 90 s (`TimeoutStopSec=`) | Parada, con error |
  | Sale con otro código, o la mata la señal | Parada, con error |

  Las tareas de Firefly dependen de la versión de Podman, porque trabajan con `podman exec`: con la 4.9.3 quedan sin error, y con la 6.2.1, con error (143).
- **Un `apply` y la salud:** si tras el `apply` un servicio no pasa su comprobación, se para y el `apply` falla (D11). `check` lo recuerda hasta que vuelva a arrancar.

### Si cambias su modo o su horario

El cambio se hace en el inventario y **no vale hasta el `apply`**. Mientras, `check` dice `PENDIENTE DE APLICAR`.

<!-- cases: changes -->
| Qué cambias | Cómo estaba | Tras el `apply` |
| --- | --- | --- |
| De `always` a `on_demand` | En marcha | Se reinicia |
| De `always` a `on_demand` | Parada, sin error | Parada, sin error |
| De `on_demand` a `always` | En marcha | Se reinicia |
| De `on_demand` a `always` | Parada, sin error | Arranca |
| Cambias `schedule` a una hora de hoy que ya pasó | Parada, sin error | Parada, sin error |
| Cambias `schedule` a una hora de hoy que ya pasó | En marcha | Sigue en marcha, sin tocarla |
| Quitas `schedule`: ya solo la lanzas tú | Parada, sin error | Parada, sin error |
| Pones un `schedule` que no va a llegar nunca: el apply se niega | Parada, sin error | Parada, sin error |
<!-- end -->

- **Pasar a `on_demand` no la para.** Párala tú después del `apply`.
- **Una fecha única que ya pasó** no bloquea los demás cambios: el `apply` avisa de que esa tarea no se va a ejecutar más, y `check` lo cuenta como problema.

### Si una necesita a otra (R74)

Si algo arranca y lo que necesita está parado, **se arranca también, y se queda encendido**. Solo el de su instancia: el importador `casa` enciende el Firefly de su `connects_to`, y este su Postgres; los demás siguen como estaban.

<!-- graph: dependencies -->
```mermaid
flowchart LR
    ffimport[Data Importer<br>ffimport] -.->|Wants| ff[Firefly III<br>ff]
    ff_cron[Tareas de Firefly<br>ff-cron] -.->|Wants| ff
    ff -->|Requires| pg[Postgres<br>pg]
    pgadmin[pgAdmin 4<br>pgadmin] -.->|Wants| pg
    backup[Copia diaria<br>backup] -.->|Wants| pg
    litellm[LiteLLM<br>litellm]
```

- **Flecha continua (`Requires=`):** no puede funcionar sin ello, porque tiene ahí su base. Si lo paras, se para también.
- **Flecha de puntos (`Wants=`):** lo usa. Si lo paras, un servicio sigue en marcha y da error hasta que vuelva.
- **Sin flecha:** no necesita a nadie, y nadie la necesita. LiteLLM habla con sus modelos, que no son de la plataforma.
- **De dónde sale:** del contrato de cada rol y de `connects_to` ([`services/README.md`](services/README.md), apartado 9). En el inventario no se escribe nada. El grafo se escribe a mano y un test falla si no es el de las unidades.
- **Solo dentro de una máquina:** systemd no arranca nada en otra.

<!-- cases: dependencies -->
| Qué pasa | Lo necesitado | Quien no puede funcionar sin él (`Requires=`) | Un servicio que lo usa (`Wants=`) | Una tarea que lo usa (`Wants=`) |
| --- | --- | --- | --- | --- |
| Arrancas a quien depende; lo necesitado, parado | Arranca | Arranca | Arranca | Arranca |
| Lo mismo, con lo necesitado en marcha | Sigue en marcha, sin tocarla | Arranca | Arranca | Arranca |
| Arrancas a quien depende, que ya estaba en marcha; lo necesitado, parado | Arranca | — | Sigue en marcha, sin tocarla | Sigue en marcha, sin tocarla (a) |
| Paras a quien depende | Sigue en marcha, sin tocarla | Parada, sin error | Parada, sin error | — (b) |
| La máquina se enciende; quien depende es `always` y lo necesitado `on_demand` | Arranca | Arranca | Arranca | — |
| La máquina se enciende; los dos `on_demand` | Parada, sin error | Parada, sin error | Parada, sin error | Parada, sin error |
| Una tarea se lanza, por su hora o por ti; lo necesitado, parado | Arranca | — | — | Arranca |
| Paras lo necesitado | Parada, sin error | Parada, sin error | Sigue en marcha, sin tocarla | Parada, con error (c) |
| Vuelves a arrancar lo necesitado | Arranca | Parada, sin error | Sigue en marcha, sin tocarla | Parada, con error |
| Un `apply` reinicia lo necesitado | Se reinicia | Se reinicia | Sigue en marcha, sin tocarla | Parada, con error (c) |
| Un `apply` rehace una red de lo necesitado en la que no está quien depende | Se reinicia | Se reinicia | Sigue en marcha, sin tocarla | — |
| Lo mismo, con una tarea que lo usa trabajando: el `apply` se niega | Sigue en marcha, sin tocarla | — | — | Sigue en marcha, sin tocarla |
| Un `apply` reinicia a quien depende; lo necesitado, parado | Arranca | Arranca (solo si es `always`) | Se reinicia | — |
| Lo necesitado falla una vez | Se reinicia | Se reinicia | Sigue en marcha, sin tocarla | Parada, con error (c) |
| Quien depende falla una vez; lo necesitado, parado | Arranca | — | Se reinicia | — |
| Lo necesitado no puede arrancar | Parada, con error | Parada, sin error (no llega a arrancar) | Arranca | Parada, con error |

- **(a)** Aún lo estaba esperando; ahora ya puede trabajar.
- **(b)** Es el caso «Tú la paras» del apartado 4: lo necesitado no influye.
- **(c)** Mientras lo está usando.
<!-- end -->

- **Esta tabla manda sobre la de arriba,** que dice qué hace cada una por sí sola.
- **Una tarea, siempre con `Wants=`:** con `Requires=`, si lo que necesita no arranca, ni se ejecutaría y quedaría «Parada, sin error», sin rastro. Así espera a que esté sano, falla y `check` lo enseña. La de Firefly espera 10 minutos; 15 si Firefly está esperando a su Postgres. La copia espera 5 a cada Postgres, y si no llega dice cuál es.
- **Una tarea que lo está usando** se corta si lo paras, si se cae o si un `apply` lo reinicia. Queda con error, y nadie la relanza: su hora, o tú. Una que ya no lo usa sigue y termina bien: la copia, cuando ya ha volcado las bases.
- **Si un `apply` rehace una red,** se reinicia lo que está en ella y lo que no puede funcionar sin ello, aunque esté en otra. Ejemplo: al rehacer la red de Firefly `casa` con su Postgres se reinician los dos, y también el Firefly `canary` si usa ese Postgres; pgAdmin sigue en marcha, y solo se reinicia si la red es la suya. Arrancan cuando lo que necesitan está sano.
- **Si una tarea está trabajando con algo que se va a parar, no rehace la red:** se niega, dice cuál es y no cambia nada. Espera a que termine y repite. No ve una importación a medias, que no es una tarea, ni una tarea que empiece justo después de mirarlo.
- **Postgres también:** la copia diaria enciende el que esté parado, lo pararas tú o un `apply` por no estar sano. Si no quieres que vuelva mientras lo miras, para antes `prod-backup.timer`, y arráncalo al terminar.
- **Firefly puede volver sin que lo pidas:** si lo paraste y después falla el importador, systemd reinicia el importador, y con él su Firefly.
- **Firefly en `on_demand` con `tasks_schedule`:** a esa hora se enciende para hacer sus tareas, y se queda encendido. Y si su importador está en `always`, se enciende con él al encender la máquina.

Parar algo que otros usan no se bloquea ni se pregunta. Para ver antes a quién afecta:

```bash
svc systemctl --user list-dependencies --reverse --all prod-pg-main.service
```

## 5. Cómo se escribe

En el inventario, y después `plan` y `apply`:

```yaml
# Una aplicación con instancias
pgadmin_instances:
  - name: casa
    start_mode: on_demand

# Una pieza de la plataforma, en el inventario de su máquina o de su grupo
obs_store_start_mode: on_demand

# El horario de una tarea
backup_schedule: "*-*-* 13:00:00"        # en group_vars/all.yml
firefly_instances:
  - name: casa
    tasks_schedule: "*-*-* 05:30:00"     # en su instancia
```

| Qué | Dónde se escribe | Hoy admite |
| --- | --- | --- |
| LiteLLM, pgAdmin, Firefly, Data Importer | `start_mode` en su instancia | `always`, `on_demand` |
| Almacén de observabilidad | `obs_store_start_mode` | `always`, `on_demand` |
| Agentes de observabilidad | `obs_agent_start_mode` | `always`, `on_demand` |
| Servidor de copias | `backup_server_start_mode` | `always`, `on_demand` |
| Servidor de modelos falso, solo en DEV | `onlydev_model_server_start_mode` | `always`, `on_demand` |
| Postgres | No se escribe: el `plan` lo rechaza | Solo `always`, hasta su PR ([`ROADMAP.md`](ROADMAP.md)) |
| Copia diaria y su envío | `backup_schedule` y `backup_copy_schedule` | Tareas: con horario, o sin él |
| Tareas propias de Firefly | `tasks_schedule` en su instancia | Tarea: con horario, o sin él |

**La hora está solo en tu inventario.** Ningún rol trae una, y el `.timer` lo escribe Ansible: no lo edites en la máquina.

| Escribes | Qué pasa tras el `apply` |
| --- | --- |
| Un horario | Se lanza a su hora, y cuando tú quieras |
| Nada, o `""` | No hay `.timer`: **solo la lanzas tú**. El `plan`, el `apply` y `check` lo dicen |

El horario se escribe como `año-mes-día hora:minuto:segundo`, y `*` es «cualquiera» ([`systemd.time`](https://www.freedesktop.org/software/systemd/man/latest/systemd.time.html), «Calendar Events»):

| Quieres | Escribes |
| --- | --- |
| Cada día a las 13:00 | `"*-*-* 13:00:00"` |
| Cada hora, en el minuto 30 | `"*-*-* *:30:00"` |
| De lunes a viernes a las 13:00 | `"Mon..Fri *-*-* 13:00:00"` |
| Dos veces al día, a las 9:00 y a las 21:00 | `"*-*-* 09,21:00:00"` |

Piensa antes de poner en `on_demand` algo que otra máquina necesita: el servidor de copias parado no recibe copias, y el almacén parado no recibe métricas ni logs.

```bash
svc systemctl --user start prod-pgadmin-casa.service   # arrancarla
svc systemctl --user stop prod-pgadmin-casa.service    # pararla
svc systemctl --user list-timers                       # cuándo se lanza cada tarea
./deploy.sh plan check                                 # cómo está cada una, y su start_mode
```

## 6. Cómo está hecho

```mermaid
flowchart LR
    I[Inventario<br>start_mode] --> R[Rol de la aplicación]
    R -->|1. antes de escribir nada| S[roles/start_mode]
    S --> F[plugins/filter/<br>start_mode.py]
    F -->|no vale| X[Se para:<br>nada ha cambiado]
    F -->|vale| Q[roles/quadlet_deploy]
    R -->|2. despliega| Q
    Q --> U[Unidad de Quadlet<br>Install solo con always]
    R -->|3. si tiene schedule| T[roles/user_units<br>su .timer]
```

| Pieza | Qué hace |
| --- | --- |
| [`plugins/filter/start_mode.py`](../plugins/filter/start_mode.py) | **La regla**, en un solo sitio |
| [`roles/start_mode`](../roles/start_mode/tasks/main.yml) | La pregunta antes de que el rol escriba nada, y pregunta a la máquina por el horario |
| [`roles/quadlet_deploy`](../roles/quadlet_deploy/tasks/install.yml) | Arranca, reinicia o no toca cada contenedor. Antes de rehacer una red, pregunta a systemd quién depende de los que están en ella ([`network_users.yml`](../roles/quadlet_deploy/tasks/network_users.yml)). Con Quadlet no vale `systemctl enable`: solo arranca al encender la unidad que lleva `[Install]` |
| [`roles/user_units`](../roles/user_units/tasks/install.yml) | El temporizador, o ninguno si no hay horario. Si cambia, borra lo que systemd recuerda de su última ejecución: si no, podría lanzar la tarea en ese momento |
| [`machine-report.py`](../playbooks/files/machine-report.py) | Lo que dice `check`: lee el modo **de la máquina**, no el del inventario |
| [`cases.yml`](../tests/lifecycle/start-mode/cases.yml) | Los casos |
| [`test_start_mode.py`](../tests/unit/test_start_mode.py) | Que no falte ningún caso, que todo rol use la regla y que esta página diga lo mismo |
| [`run.py`](../tests/lifecycle/start-mode/run.py) | Cada caso, de verdad: job `start-mode` de `lifecycle` |
| [`test_app_contract.py`](../tests/unit/test_app_contract.py) | Que cada unidad arranque lo que dice su contrato, que una tarea diga en qué contenedor trabaja, y que el grafo sea ese |

**Fuera de la regla,** porque no son contenedores de `svc_runner`: el aviso de escritorio (tu sesión) y la lectura de la GPU (el systemd del sistema).

## 7. Si falla o aparece un caso nuevo

1. **Para.** No cambies el resultado de un caso para que pase un test.
2. **Si la máquina no hace lo que dice la tabla,** el código está mal: se arregla el código.
3. **Si el caso no está en la tabla,** se analiza con el operador. Solo después se añade a `cases.yml`, y luego el código.
4. `scripts/start-mode-doc.py` vuelve a escribir las tablas de esta página.
