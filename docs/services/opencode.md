# opencode en el portátil, aislado (propuesta)

> **Estado: propuesta (R69), sin código.** Esta página es la ficha de [`ADD_APP.md`](ADD_APP.md), apartado 1, para que el operador decida. Lo marcado 🔍 no está verificado. Nada de aquí se implementa hasta que el operador apruebe la R69 y responda las preguntas del apartado 4.

## 1. El problema

opencode es un agente de programación: lee ficheros, los cambia y **ejecuta órdenes en una shell**. D14 lo permite solo en DEV, para pruebas. Hoy el operador lo usa también en el portátil, porque una VM pesa demasiado para el día a día.

En el portátil, opencode corre con el usuario del operador y ve lo mismo que él: `~/.ssh`, el agente SSH de KeePassXC, `~/.config/infra-podman`, el repo de datos y `deploy.sh`. Un modelo equivocado, o engañado por un fichero que lee, podría firmar un tag, desplegar o leer secretos.

Los permisos de opencode (`opencode.json`) ayudan, pero son un filtro dentro del mismo proceso, no una barrera: su comprobación de rutas en la shell es «best effort» según su propia documentación, y con `--auto` aprueba todo lo que no esté denegado.

## 2. La propuesta en una frase

opencode corre en un **contenedor Quadlet sin root, con un usuario de servicio propio** (`svc_agent`), sin nada del operador dentro, con salida solo hacia LiteLLM. El operador lo maneja desde su terminal con el cliente de opencode, que solo dibuja: las herramientas se ejecutan dentro del contenedor. El código entra y sale como **datos inertes** (un `git bundle` y parches), nunca como un repo compartido.

## 3. Ficha

| Dato | Propuesta |
| --- | --- |
| Nombres | De código y corto: `opencode` (8 letras, R52). Instancia, por ejemplo, `main`: `prod-opencode-main` |
| Máquina | Solo el portátil. En DEV, para probarlo |
| Usuario | **Uno nuevo, `svc_agent`**, con linger, aparte de `svc_runner`. Es el disparador de SPEC 7.3: un agente con capacidad amplia de ejecutar órdenes. Si se escapara del contenedor, sería `svc_agent`: sin los secretos de Podman de `svc_runner` (Firefly, Postgres) y sin las claves del operador |
| Imagen | 🔍 La oficial parece ser `ghcr.io/anomalyco/opencode` (la citan imágenes derivadas; no lo he encontrado en su documentación). Le faltan `git`, Python y las herramientas de `lint` del repo. Propuesta: **una imagen propia en su propio repo** (SPEC 5.5), `FROM` la oficial por digest, con lo de `scripts/requirements-lint.txt`. Multiarquitectura no hace falta: solo x86_64 |
| Modo | `opencode serve` como unidad Quadlet, y en tu terminal `opencode attach http://127.0.0.1:18140` (V1) o `opencode --server http://127.0.0.1:18140` (V2). 🔍 Que con `attach` todas las herramientas (shell, ficheros) se ejecuten en el servidor y nada en tu máquina: lo dice su arquitectura cliente-servidor, pero hay que comprobarlo en DEV |
| Entrada | `127.0.0.1:18140` en prod y `17140` en DEV: el siguiente bloque libre (`NAMING.md`, apartado 10). Nunca en `tailscale_serve` |
| Secretos | La contraseña del servidor de opencode (HTTP basic): `<infra_site>/opencode-main-server-password` en KeePassXC. 🔍 opencode la lee solo de una variable (`OPENCODE_SERVER_PASSWORD` en V1, `OPENCODE_PASSWORD` en V2): sería la misma excepción de SPEC 4.5 que LiteLLM, con su aviso de `podman inspect` en Podman 4.9 (R66). La clave de la instancia de LiteLLM, igual. Ninguna credencial de GitHub ni SSH |
| Red de salida | `egress` con **una sola dirección: la IP de Tailscale del servidor** (sin DNS: la IP, no el nombre). En el portátil limita: tiene netavark 2.1.0 ([`COMPATIBILITY.md`](../COMPATIBILITY.md)). Sin internet, sin la red local y sin el `127.0.0.1` del portátil |
| Lo que la red no limita | `egress` limita por dirección, no por puerto: llegaría a **cualquier puerto** que el servidor sirva por Tailscale (SSH, la instancia externa de LiteLLM y lo que publique la observabilidad). Propuesta: una regla de nftables en el portátil para el tráfico de `svc_agent` que solo deje el puerto de la instancia local de LiteLLM. 🔍 Es justo lo que SPEC 7.1 manda probar en la fase 5 («una regla nftables por usuario captura el tráfico de salida»). Las ACL de Tailscale no sirven: no distinguen el contenedor del operador, salen con la misma identidad |
| Modelo | **Solo la instancia local de LiteLLM** (R66): el contenedor no ve nada privado, pero lo que escriba el operador en el chat sí puede serlo. La externa, solo si lo decide el operador |
| Datos | Un volumen con su clon de trabajo y otro con el estado de opencode (sesiones). Ninguno entra en las copias: se rehacen |
| Intercambio | Una carpeta de la máquina, `/var/lib/infra-podman/agent-exchange/` (`inbox/` y `outbox/`), de `svc_agent` y con un grupo en el que está el operador. **Entrada:** el operador deja un `git bundle` de la rama en `inbox/`, y opencode hace `git fetch` desde él. **Salida:** opencode deja `git format-patch` en `outbox/`, y el operador los lee, los aplica con `git am` en su propio clon, firma y hace push. Es el flujo de «orden» que ya existe ([`WORKFLOW.md`](../WORKFLOW.md), «Si una IA escribe el cambio y otra lo aplica») |
| Por qué no un repo compartido | Si el operador ejecutara `git` en un árbol que el agente puede escribir, un `.git/hooks/` o un `.git/config` plantado por el agente se ejecutaría **como el operador**. Un bundle y un parche son datos: no ejecutan nada al leerlos |
| Endurecimiento | El de SPEC 4.9 y 4.14: `NoNewPrivileges=true`, `DropCapability=all`, `ReadOnly=true` con `tmpfs` para `/tmp`, límites de memoria, CPU y procesos, SELinux activo, ni socket de Podman ni red del host. Dentro, opencode como usuario sin root de la imagen |
| Permisos dentro | Más abiertos que en el portátil (puede editar su clon y pasar el lint), porque la barrera es el contenedor. Siguen denegados `git push`, `gh`, `ssh` y cualquier `deploy.sh` |
| Registros | Al journal de `svc_agent` (R60). 🔍 Qué escribe opencode en ellos (¿prompts, código?) y a qué nivel |
| ¿Siempre en marcha? | Propuesta: con la máquina, como las demás, hasta que exista «Arrancar al usar y parar sin uso» ([`ROADMAP.md`](../ROADMAP.md)). Sin uso, solo escucha en `127.0.0.1` con contraseña |
| Lanzador | No: es de terminal. Como mucho, un alias para `attach` |
| Lo que no encaja | Tiene dos piezas nuevas para la plataforma: **el segundo usuario** (D3, SPEC 7.3) y **la regla de nftables por usuario** (SPEC 7.1, fase 5). Las dos son decisiones del operador |

## 4. Lo que decide el operador

1. **¿Se cambia D14** para permitir opencode en el portátil solo dentro de este contenedor? (R69)
2. **¿Usuario `svc_agent`** o seguir con `svc_runner`? Recomiendo `svc_agent`: con `svc_runner`, un escape vería tus finanzas.
3. **¿Fase 5a antes del cortafuegos (1b)?** R20 pide la 1b antes de la fase 5. Recomiendo que la 5a no espere a la 1b: no toca los servidores y solo publica en `127.0.0.1`.
4. **¿Imagen propia** en su repo, con las herramientas de `lint`, o la oficial tal cual (sin poder pasar el lint dentro)? Recomiendo la propia.
5. **¿Regla de nftables por usuario** para limitar el puerto, o aceptar que llegue a cualquier puerto del servidor por Tailscale hasta la fase 5? Recomiendo probarla en DEV en la propia 5a: es la misma prueba que pide SPEC 7.1.
6. **¿Siempre en marcha** o bajo demanda?

## 5. Mientras tanto (hasta que exista)

En el portátil, opencode solo de lectura, nunca con `--auto`. Este es el perfil de V2 del operador, revisado. Va en `~/.config/opencode/opencode.jsonc`, fuera del repo; gana la última regla que coincide y, si ninguna coincide, pregunta (documentación de permisos de opencode). 🔍 Que los patrones con `**` o con `*` en medio funcionen en `resource`: pídele `cat ~/.ssh/config` y `git push` (los debe denegar) y `find . -name x` (te debe preguntar).

```jsonc
"permissions": [
  // 1. Edición bloqueada; lectura y búsqueda libres
  { "action": "edit", "resource": "*", "effect": "deny" },
  { "action": "read", "resource": "*", "effect": "allow" },
  { "action": "glob", "resource": "*", "effect": "allow" },
  { "action": "grep", "resource": "*", "effect": "allow" },

  // 2. Shell: lista blanca de inspección; el resto pregunta.
  //    Sin find (-delete, -exec), echo (> fichero) ni git branch (-D)
  { "action": "shell", "resource": "*", "effect": "ask" },
  { "action": "shell", "resource": "ls *", "effect": "allow" },
  { "action": "shell", "resource": "cat *", "effect": "allow" },
  { "action": "shell", "resource": "git status *", "effect": "allow" },
  { "action": "shell", "resource": "git diff *", "effect": "allow" },
  { "action": "shell", "resource": "git log *", "effect": "allow" },
  { "action": "shell", "resource": "git show *", "effect": "allow" },
  { "action": "shell", "resource": "pwd *", "effect": "allow" },
  { "action": "shell", "resource": "df *", "effect": "allow" },
  { "action": "shell", "resource": "du *", "effect": "allow" },
  { "action": "shell", "resource": "free *", "effect": "allow" },
  { "action": "shell", "resource": "podman ps *", "effect": "allow" },

  // 3. Subagentes y carpetas de fuera: preguntar
  { "action": "subagent", "resource": "*", "effect": "ask" },
  { "action": "external_directory", "resource": "*", "effect": "ask" },

  // 4. Denegaciones, al final: ninguna regla anterior las anula
  { "action": "read", "resource": "*.kdbx", "effect": "deny" },
  { "action": "read", "resource": "*.env", "effect": "deny" },
  { "action": "read", "resource": "**/.ssh/**", "effect": "deny" },
  { "action": "read", "resource": "**/.config/infra-podman/**", "effect": "deny" },
  { "action": "shell", "resource": "cat *.kdbx", "effect": "deny" },
  { "action": "shell", "resource": "cat *.ssh/*", "effect": "deny" },
  { "action": "shell", "resource": "git push *", "effect": "deny" },
  { "action": "shell", "resource": "git tag *", "effect": "deny" },
  { "action": "shell", "resource": "gh *", "effect": "deny" },
  { "action": "shell", "resource": "*deploy.sh*", "effect": "deny" },
  { "action": "shell", "resource": "ansible-navigator *", "effect": "deny" },
  { "action": "shell", "resource": "ansible-playbook *", "effect": "deny" },
  { "action": "shell", "resource": "ssh *", "effect": "deny" },
  { "action": "shell", "resource": "keepassxc-cli *", "effect": "deny" },
  { "action": "shell", "resource": "eval *", "effect": "deny" }
]
```

## 6. Más adelante: LiteLLM también en el portátil

Si un día hay una instancia de LiteLLM en el portátil, opencode se conecta a ella con una pareja de `connects_to` ([`NETWORK.md`](../NETWORK.md)), una red interna, y **pierde toda salida**: ni Tailscale ni la regla de nftables. Es la versión más aislada de esta ficha.

## 7. Cómo se haría (después de aprobar)

En PR pequeños, como cualquier aplicación ([`ADD_APP.md`](ADD_APP.md)): el segundo usuario en `host_base`; la imagen en su repo; el rol `opencode`, con su `lifecycle`; la carpeta de intercambio y sus dos órdenes; la regla de nftables, probada en DEV; y esta página pasada de propuesta a manual.

**Criterio de hecho propuesto (fase 5a):** desde dentro del contenedor, la instancia local de LiteLLM responde, y no se llega a internet, a la red local, al `127.0.0.1` del portátil ni a otro puerto del servidor; dentro no hay nada de `~` del operador ni su agente SSH; un parche hecho por opencode llega a `outbox/` y se aplica con `git am` en el clon del operador; un segundo `apply` sin cambios.
