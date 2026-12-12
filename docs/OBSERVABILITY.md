# Observabilidad: cómo funciona

Para entender de un vistazo qué se mide, cómo llega al almacén, dónde se guarda y qué hacer al añadir una aplicación o una máquina. La regla es SPEC 4.8 y el porqué, R62. Las órdenes del día a día irán a [`OPERATIONS.md`](OPERATIONS.md) cuando se implante (fase 3a).

> **Estado:** fase 3a. El almacén (rol `obs_store`, playbook `obs-store`) y los agentes del servidor principal (rol `obs_agent`, playbook `obs-agent`). Los de las demás máquinas, en la 3b, con el disco cifrado.

## 1. La idea en cinco líneas

- **Un almacén** con dos bases: VictoriaMetrics (métricas) y VictoriaLogs (logs). Hoy vive en el servidor principal. Puede vivir en cualquier máquina (apartado 6).
- **Cada máquina envía; el almacén nunca va a buscar nada.** Ninguna máquina abre puertos para la observabilidad. Solo el almacén expone su entrada, con `tailscale serve` (R25).
- **Todas las máquinas llevan las mismas piezas**, también la del almacén, que se envía a sí misma. Así, mover el almacén o añadir una máquina es cambiar el inventario, no el diseño.
- **Sin conexión no se pierde nada.** Las métricas esperan en una cola en disco, y los logs, en el propio journal. Al volver la conexión se envía lo pendiente, en bloque.
- **Las aplicaciones casi no hacen nada.** Sus logs ya van al journal (R60). Solo si la aplicación publica sus propias métricas hay que decirlo (apartado 4).

## 2. El recorrido

```mermaid
flowchart LR
  subgraph M1["Portátil (no siempre conectado)"]
    direction TB
    a1["Contenedores<br/>LogDriver=journald"] --> j1[("journald")]
    ne1["node_exporter<br/>127.0.0.1:9100"] --> va1
    app1["métricas propias de una app<br/>(si las tiene), 127.0.0.1"] -.-> va1
    va1["vmagent"] --> q1[("cola en disco<br/>con tamaño máximo")]
    j1 --> ju1["Fluent Bit<br/>cursor + búfer en disco"]
  end

  subgraph M2["Servidor principal (hoy, también el almacén)"]
    direction TB
    a2["Contenedores y vLLM"] --> j2[("journald")]
    gpu["nvidia-smi<br/>(temporizador del host)"] -.-> ne2
    ne2["node_exporter"] --> va2
    va2["vmagent"] --> q2[("cola en disco")]
    j2 --> ju2["Fluent Bit"]
    subgraph ST["Almacén"]
      ts["tailscale serve<br/>:18010 y :18011"]
      vm["prod-obs-metrics<br/>VictoriaMetrics, 1 año"]
      vl["prod-obs-logs<br/>VictoriaLogs, 90 días"]
      ts --> vm
      ts --> vl
      vm --> disk[("Disco USB, LUKS2<br/>fichero de clave + clave de recuperación")]
      vl --> disk
    end
  end

  subgraph M3["Otra máquina (futura)"]
    direction TB
    x3["las mismas piezas"]
  end

  q1 -- "métricas, por Tailscale" --> ts
  ju1 -- "logs, por Tailscale" --> ts
  q2 -- "a sí mismo" --> ts
  ju2 -- "a sí mismo" --> ts
  x3 -- "métricas y logs" --> ts
  op(["Tú (y en la fase 6, la IA)"]) -- "webs y API de consulta" --> ts
```

El almacén no sabe cuántas máquinas hay: acepta lo que le llega. Cada máquina sabe una sola cosa: la dirección del almacén, que es un parámetro del inventario.

## 3. Las piezas

| Pieza | Qué hace | Dónde | Cómo se instala |
| --- | --- | --- | --- |
| journald | Guarda los logs de la máquina y de cada contenedor | Cada máquina | Ya está (con el journal en disco, `/var/log/journal`) |
| Fluent Bit (`<entorno>-obs-journal`) | Lee el journal y lo envía al almacén. Recuerda por dónde iba y guarda en disco lo que no pudo enviar (hasta `obs_agent_journal_buffer_max`, 1 GB); reintenta con pausas de hasta un minuto (`obs_agent_upload_retry`) | Cada máquina; su salud en `127.0.0.1:2020` | Contenedor Quadlet con la red del host y sin etiqueta de SELinux (R62). Del host, solo una ACL para leer el journal |
| `node_exporter` (`<entorno>-obs-node`) | Métricas del sistema: CPU, memoria, disco, red… | Cada máquina, `127.0.0.1:9100` | Contenedor Quadlet que ve la red, los procesos y `/` del host en solo lectura (R62) |
| Temporizador con `nvidia-smi` (`infra-podman-obs-gpu.timer`) | Métricas de la GPU (`obs_gpu_*`: temperatura, uso, consumo y reloj), a través de `node_exporter` | Solo donde hay `nvidia-smi` (`obs_agent_gpu: auto`, por defecto) | Unidad systemd del sistema |
| `vmagent` (`<entorno>-obs-agent`) | Lee las métricas de la máquina y las envía con la etiqueta `machine`; las guarda en disco si no hay conexión (hasta `obs_agent_queue_max`, 1 GB) | Cada máquina, `127.0.0.1:8429` | Contenedor Quadlet con la red del host (R62) |
| VictoriaMetrics (`<entorno>-obs-metrics`) | Guarda y sirve las métricas. Su web: `/vmui`, con un cuadro de mando por aplicación en la pestaña «Dashboards» (apartado 4, R65) | Solo en la máquina del almacén, `127.0.0.1:18010` | Contenedor Quadlet |
| VictoriaLogs (`<entorno>-obs-logs`) | Guarda y sirve los logs. Su web: `/select/vmui` | Solo en la máquina del almacén, `127.0.0.1:18011` | Contenedor Quadlet |

**La misma instalación en cualquier Linux con systemd y Podman** (Ubuntu, Fedora, Fedora Atomic): no se instala ningún paquete ni se toca la imagen base.

Sin métricas por contenedor (`prometheus-podman-exporter`) en la fase 3. Los arranques, paradas y fallos de cada contenedor están en sus logs. Se decide con las alertas (R62).

## 4. Al añadir una aplicación

Es un paso de [`services/ADD_APP.md`](services/ADD_APP.md) desde la fase 3a. Casi siempre no hay que hacer nada.

1. **Logs: nada.** Con `LogDriver=journald` (R60), que ya exige el CI, sus logs llegan solos. En VictoriaLogs se buscan por la unidad del contenedor: `_SYSTEMD_USER_UNIT:"prod-ff-<instancia>.service"`. Solo hay que comprobar en la ficha que la aplicación escribe sus registros en la salida estándar y no en un fichero dentro del contenedor. Si los escribe en un fichero, se configura para que no lo haga y se anota en su página.
2. **¿La aplicación publica sus propias métricas** (una ruta `/metrics` en formato Prometheus)? Se mira en su documentación oficial, al hacer la ficha.
   - **No:** no se hace nada más.
   - **Sí:** la aplicación publica ese puerto en `127.0.0.1`, como su web (`networking.inbound.publish`), y se añade a `obs_agent_extra_targets` de su máquina (`{job: <instancia>, target: "127.0.0.1:<puerto>"}`). No necesita `egress` ni otra red: `vmagent` tiene la red del host (R62).
3. **Su cuadro de mando** (R65): `roles/<rol>/files/dashboards/<rol>.json` (o `<rol>-<tema>.json` si son varios). Lo instala el rol `obs_store`, esté donde esté la aplicación: tras el `apply` del almacén aparece en `/vmui`, pestaña «Dashboards». Qué enseñar se decide en la ficha: lo que dice si la aplicación funciona (peticiones, errores, tiempos) con sus métricas si las tiene, y si no, las de su máquina.
   - **El formato** es el de los cuadros predefinidos de VictoriaMetrics: un título y filas; cada fila, un título y gráficas; cada gráfica, al menos una consulta en `expr`. Opcionales: `description`, `unit`, `alias`, `showLegend` y `width` (de 1 a 12 columnas). Ejemplo:

     ```json
     {
       "title": "Firefly III",
       "rows": [
         {"title": "Máquina", "panels": [
           {"title": "Memoria libre", "unit": "bytes", "width": 6, "expr": ["node_memory_MemAvailable_bytes"]}
         ]}
       ]
     }
     ```

   - **Un fichero que no se puede leer deja la pestaña vacía**: VictoriaMetrics no enseña ninguno. Por eso el `plan`, el `apply` y el CI (`tests/unit/test_dashboards.py`) validan cada uno y dicen qué le falta.
   - **Los logs no tienen cuadro** (VictoriaLogs no lo admite): su página de servicio lleva las búsquedas útiles, como la del paso 1.
4. **Comprobarlo:** tras el `apply`, sus logs y, si las tiene, sus métricas aparecen en el almacén, y su cuadro de mando en `/vmui`. El paso exacto irá a su página de servicio.

**Tus propios cuadros de mando (opcional).** Los de las aplicaciones los traen sus roles y no hay que escribir nada en el inventario. Los tuyos son para lo que no cubre ningún rol, como la GPU o una vista de varias aplicaciones juntas.
- **Dónde:** son datos de tu inventario, como cualquier otra variable. Van en `inventory/<entorno>/group_vars/obs_store_hosts.yml`, en la lista `obs_store_dashboards_extra`. No son ficheros sueltos: no hay rutas que mantener, y `deploy.sh` ya le deja ver a Ansible esa carpeta.
- **Cómo:** cada uno es el cuadro en YAML, con el mismo formato que el JSON de arriba, más un `name` (letras minúsculas, cifras y guiones). Se instala como `<name>.json`:

  ```yaml
  obs_store_dashboards_extra:
    - name: gpu
      title: GPU
      rows:
        - title: Uso
          panels:
            - {title: Carga de la máquina, width: 12, expr: ["node_load1"]}
  ```

- **Se validan igual** antes de cambiar nada. Un nombre repetido, o igual al de un cuadro de un rol, también para el `plan`.
- **Al quitar uno de la lista**, el siguiente `apply` del almacén lo borra.
- **Si la lista crece mucho**, no la partas en una carpeta `group_vars/obs_store_hosts/` mientras exista el fichero `obs_store_hosts.yml`. Con los dos a la vez, Ansible lee solo la carpeta y deja de leer el fichero sin avisar (comprobado con ansible-core 2.21). Si la partes, pasa todo el fichero a la carpeta.

Los datos sensibles de cada aplicación (cuentas, importes, contraseñas en un log) se revisan en la ficha: lo que no debe salir de la máquina se deja fuera.

## 5. Al añadir una máquina

1. Ponerla en el inventario con la dirección del almacén.
2. `./deploy.sh apply` de la observabilidad en esa máquina: instala sus piezas.
3. Comprobar que llegan sus métricas y sus logs.

No se toca el almacén ni las demás máquinas.

## 6. Mover el almacén a otra máquina

Para cuando el servidor principal se cambie o la observabilidad tenga su propia máquina.

```mermaid
flowchart LR
  s1["1. Instalar el almacén<br/>en la máquina nueva<br/>(obs_store_hosts)"] --> s2["2. Parar el almacén viejo<br/>(las máquinas acumulan<br/>en su cola y su journal)"]
  s2 --> s3["3. Llevar los datos:<br/>el disco USB, abierto con la<br/>clave de recuperación, o una copia"]
  s3 --> s4["4. Cambiar la dirección<br/>del almacén en el inventario"]
  s4 --> s5["5. apply en cada máquina:<br/>envían lo pendiente al nuevo"]
  s5 --> s6["6. Retirar el almacén viejo"]
```

Mientras dura, no se pierde nada: cada máquina guarda en su cola y en su journal. Solo hay que no tardar más de lo que aguanta la cola (su tamaño máximo es un parámetro). El journal guarda lo que su propia configuración le deje.

## 7. El disco del almacén

- **LUKS2**, preparado a mano una vez ([`OPERATIONS.md`](OPERATIONS.md), apartado 6): formatear y cifrar es irreversible y Ansible no lo hace. Ansible comprueba que el directorio está montado y cifrado, y se para si no lo está.
- **Se abre solo al arrancar** con un fichero de clave del disco interno de la máquina (el servidor principal no tiene TPM, R70). **En cualquier otra máquina**, con la clave de recuperación. Las dos, en KeePassXC.
- **Btrfs con un subvolumen por uso**; el almacén tiene el suyo, `@obs`, montado en `/srv/obs` y de `svc_runner`.
- **Si la máquina arranca sin el disco**, arranca igual. El almacén no arranca; las demás máquinas siguen acumulando.
- **Sin copia de seguridad:** si el disco muere, se pierde la historia. Se acepta (R62).
- **Hasta que llegue el disco** (fase 3a), el almacén usa el disco interno y solo recibe lo del propio servidor. Los logs del portátil, con datos personales, esperan al disco cifrado (3b, apartado 10).

## 8. Instalar el almacén (fase 3a)

En el repo de datos, una vez por entorno:

1. En `inventory/<entorno>/hosts.yml`, el grupo `obs_store_hosts` con la máquina del almacén: el servidor principal en `prod`, la VM en `dev` (como en `inventory.example/`).
2. Solo en `dev`, sin Tailscale: `group_vars/obs_store_hosts.yml` como el de `inventory.example/dev/`. En `prod` no hace falta nada: todo tiene valor por defecto.
3. `./deploy.sh plan obs-store --env dev`, `apply`, y la comprobación de [`OPERATIONS.md`](OPERATIONS.md), apartado 4. Después, lo mismo en `prod` con `--limit` a la máquina del almacén.

No necesita secretos. Pide la contraseña de `sudo`: crea su carpeta y, en `prod`, configura `tailscale serve`.

## 9. Instalar los agentes (fase 3a, en el servidor principal)

Después del almacén.

1. **Apaga lo viejo de Docker:** Prometheus, Grafana, su `node_exporter` y el exporter de la GPU. El `node_exporter` viejo ocupa el puerto 9100 y el `apply` se para si lo encuentra. No hay nada que conservar (R62).
2. En el repo de datos, en `inventory/<entorno>/hosts.yml`, el grupo `obs_agent_hosts` con la misma máquina que `obs_store_hosts`. Nada más: la GPU se detecta sola (`obs_agent_gpu: auto`).
3. `./deploy.sh plan obs-agent`, `apply`, y la comprobación de [`OPERATIONS.md`](OPERATIONS.md), apartado 4. Primero en `dev` y después en `prod`.

**La primera vez envía todo el journal que hay en la máquina,** no solo lo nuevo: puede tardar unos minutos. VictoriaLogs descarta lo que tenga más de 90 días.

Las demás máquinas (el portátil) esperan a la 3b (apartado 10): el `apply` se niega mientras el almacén no esté en el disco cifrado, porque sus logs llevan datos personales (SPEC 4.8).

## 10. Pasar al disco cifrado y añadir el portátil (fase 3b)

Una vez, con el disco ya preparado y montado en `/srv/obs` ([`OPERATIONS.md`](OPERATIONS.md), apartado 6). Es el traslado del apartado 6, pero dentro de la misma máquina: mientras el almacén está parado, el servidor guarda lo suyo en su cola y en su journal.

**1. Parar el almacén y copiar sus datos** (en el servidor principal):

```bash
# Parar las dos bases: nadie escribe mientras se copia
svc systemctl --user stop prod-obs-metrics.service prod-obs-logs.service
# Copiar conservando dueños, permisos y enlaces (los ficheros de dentro pueden ser de los subuid de svc_runner)
sudo rsync -aHAX --numeric-ids /home/svc_runner/.local/share/infra-podman/prod-obs/ /srv/obs/
# Comprobar: no debe listar nada
sudo rsync -aHAXn --numeric-ids --checksum --itemize-changes /home/svc_runner/.local/share/infra-podman/prod-obs/ /srv/obs/
```

**2. Cambiar el almacén en el repo de datos,** en `inventory/prod/group_vars/obs_store_hosts.yml`:

```yaml
obs_store_dir: /srv/obs
obs_store_encrypted: true
```

`./deploy.sh plan obs-store --limit servidor`: los cambios son la carpeta de las dos unidades y nada más. Después, `apply` y la comprobación de [`OPERATIONS.md`](OPERATIONS.md), apartado 4. En la web de métricas siguen estando los datos de antes del traslado.

**3. Añadir el portátil,** en el repo de datos:

- En `inventory/prod/hosts.yml`, el portátil en el grupo `obs_agent_hosts`.
- En `inventory/prod/host_vars/<portátil>.yml`, la dirección del almacén: `obs_agent_store: <servidor>.<tailnet>.ts.net`. Solo en el portátil: el servidor sigue enviando a `127.0.0.1`.

`./deploy.sh plan obs-agent --limit <portátil>`, `apply` y la comprobación de los agentes de [`OPERATIONS.md`](OPERATIONS.md), apartado 4, en el portátil. La primera vez envía todo su journal (apartado 9).

**4. Criterio de hecho de la 3b** (SPEC 6):

- **Sin huecos:** con el portátil encendido y sin conexión unas horas (por ejemplo, `sudo tailscale down`), y después con conexión. En la web de métricas, `node_load1{machine="<portátil>"}` no tiene hueco en ese tiempo. En la de logs, `_HOSTNAME:<portátil> | stats by (_time:5m) count() lineas` tiene líneas en cada tramo de 5 minutos.
- **En otra máquina con la clave de recuperación:** [`OPERATIONS.md`](OPERATIONS.md), apartado 6.3.

**5. Borrar la carpeta vieja,** pasados unos días sin problemas. Es irreversible:

```bash
sudo rm -r /home/svc_runner/.local/share/infra-podman/prod-obs
```
