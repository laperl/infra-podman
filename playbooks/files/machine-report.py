#!/usr/bin/env python3
"""What runs on this machine and whether it is well: the report of the check playbook.

Read-only, as the service user (playbooks/check.yml). It asks Podman and the service
user's systemd, reads the backup configuration and its status files, and prints one
report for the operator, in Spanish, ending with a summary line. Nothing here knows any
application by name: everything is found by the labels every unit of the platform carries
(infra.managed-by, infra.app; docs/NAMING.md, section 6).

Input, as JSON in the environment variable MACHINE_REPORT_INPUT:
  host      name of the machine in the inventory
  env       dev | prod
  declared  the instances the inventory declares for this machine, as <short>-<name>,
            "backup" and, on the machine of the observability store, "obs"
  start_modes  the start_mode the inventory asks for each container (R72), by its name. What
            counts is the one the machine has, which is read here: when they differ, the
            inventory has not been applied
  secrets   names of the Podman secrets the inventory installs on this machine
  outside   services outside the platform that an application of this machine needs, each
            {name, host, port, path, app}: today the model servers of LiteLLM (R66). Any
            HTTP answer to <path>/models counts as up, a 401 too
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

STATUS_DIR = os.environ.get("INFRA_BACKUP_STATUS_DIR", "/var/lib/infra-podman/backup-status")
MANAGED = "label=infra.managed-by=infra-podman"


# What could not be read. A report that says "none" because a command failed would be a
# lie: every failure ends here and report() shows it as a problem.
ERRORS: list[str] = []


def run(*argv: str) -> str:
    """Output of a command. A failure is noted in ERRORS and gives an empty string."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        ERRORS.append(f"«{' '.join(argv[:3])}» no se pudo ejecutar: {error}")
        return ""
    if done.returncode != 0:
        reason = (done.stderr.strip().splitlines() or ["sin mensaje"])[-1]
        ERRORS.append(f"«{' '.join(argv[:3])}» falló ({done.returncode}): {reason}")
        return ""
    return done.stdout


def run_json(*argv: str) -> list:
    out = run(*argv)
    try:
        return json.loads(out or "[]") or []
    except ValueError:
        ERRORS.append(f"«{' '.join(argv[:3])}» no devolvió JSON")
        return []


def unit_properties(unit: str) -> dict:
    """ActiveState, Result and the times of a unit of the service user's systemd."""
    out = run("systemctl", "--user", "show", unit,
              "--property=ActiveState,SubState,Result,NextElapseUSecRealtime,LastTriggerUSec")
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def read_lines(path: str) -> list[str]:
    try:
        with open(path, encoding="utf-8") as handle:
            return [line.strip() for line in handle if line.strip() and not line.startswith("#")]
    except OSError:
        return []


def read_quadlet(text: str) -> dict:
    """{start_mode, task} of a .container file, as Quadlet and systemd read it: [Install] makes
    the machine start it, and Type=oneshot makes it a task, which ends (docs/START_MODE.md)."""
    section, starts, task = "", False, False
    for line in map(str.strip, text.splitlines()):
        if line.startswith("["):
            section = line
        elif section == "[Install]" and line.startswith(("WantedBy=", "RequiredBy=")):
            starts = True
        elif section == "[Service]" and line == "Type=oneshot":
            task = True
    return {"start_mode": "always" if starts else "on_demand", "task": task}


def read_units(quadlets: str, units: str) -> dict:
    """What each .container file says, and each plain .service (a task that is not a container),
    by its name."""
    found = {}
    for path in sorted(glob.glob(os.path.join(quadlets, "*.container")) + glob.glob(os.path.join(units, "*.service"))):
        with open(path, encoding="utf-8") as handle:
            found[os.path.basename(path).rpartition(".")[0]] = read_quadlet(handle.read())
    return found


def stopped_unhealthy(folder: str) -> list[str]:
    """The containers an apply stopped because their healthcheck did not pass (D11) and that
    have not started since. roles/quadlet_deploy leaves the mark: for systemd they are only
    stopped."""
    found = []
    for path in sorted(glob.glob(os.path.join(folder, "*"))):
        name = os.path.basename(path)
        started = run("systemctl", "--user", "show", f"{name}.service", "--timestamp=unix",
                      "--property=ActiveEnterTimestamp", "--value").strip().lstrip("@")
        if not started.isdigit() or int(started) <= os.path.getmtime(path):
            found.append(name)
    return found


def probe(outside: list[dict]) -> list[dict]:
    """Each service outside the platform, with answered: true when it gives any HTTP answer."""
    found = []
    for service in outside:
        url = f"http://{service.get('host')}:{service.get('port')}{str(service.get('path', '/v1')).rstrip('/')}/models"
        try:
            urllib.request.urlopen(url, timeout=5).close()
            answered = True
        except urllib.error.HTTPError:
            answered = True
        except (OSError, ValueError):
            answered = False
        found.append({**service, "answered": answered})
    return found


def collect() -> dict:
    """Everything the report needs, as plain data: what report() takes."""
    home = os.path.expanduser("~")
    # Ansible starts the script in a folder of the user it connects as, and rootless Podman
    # refuses to run from a folder its user cannot enter.
    os.chdir(home)
    quadlets = os.path.join(home, ".config/containers/systemd")
    units = os.path.join(home, ".config/systemd/user")
    backup = os.path.join(home, ".config/infra-podman/backup")
    timers = sorted(os.path.basename(path) for path in glob.glob(os.path.join(units, "*.timer")))
    # The services of the platform: one per Quadlet container, and the plain ones a timer
    # starts (the scheduled tasks of an application).
    services = sorted({os.path.basename(path)[: -len(".container")] + ".service"
                       for path in glob.glob(os.path.join(quadlets, "*.container"))}
                      | {os.path.basename(path) for path in glob.glob(os.path.join(units, "*.service"))})
    status = {}
    for path in sorted(glob.glob(os.path.join(STATUS_DIR, "*.status"))):
        status[os.path.basename(path)[: -len(".status")]] = dict(
            line.split("=", 1) for line in read_lines(path) if "=" in line)
    data = {
        "containers": run_json("podman", "ps", "--all", "--filter", MANAGED, "--format", "json"),
        "volumes": run_json("podman", "volume", "ls", "--filter", MANAGED, "--format", "json"),
        "networks": run_json("podman", "network", "ls", "--filter", MANAGED, "--format", "json"),
        "secrets": run("podman", "secret", "ls", "--format", "{{.Name}}").split(),
        "network_stack": run("podman", "info", "--format", "{{.Host.NetworkBackendInfo.Version}}").strip(),
        "timers": {timer: unit_properties(timer) for timer in timers},
        "services": {service: unit_properties(service) for service in services},
        "units": read_units(quadlets, units),
        "unhealthy": stopped_unhealthy(os.path.join(home, ".local/state/infra-podman/unhealthy")),
        "backup_items": read_lines(os.path.join(backup, "backup.conf")) + [
            line for path in sorted(glob.glob(os.path.join(backup, "backup.d", "*.conf")))
            for line in read_lines(path)],
        "backup_files": [os.path.basename(path)[: -len(".conf")]
                         for path in sorted(glob.glob(os.path.join(backup, "backup.d", "*.conf")))],
        "backup_status": status,
    }
    # podman ps does not tell a container without network from one on Podman's default
    # network, which has a way out: its network mode does.
    for container in data["containers"]:
        container["NetworkMode"] = run("podman", "inspect", "--format", "{{.HostConfig.NetworkMode}}",
                                       container.get("Id", "")).strip()
    data["errors"] = list(ERRORS)
    return data


def label(item: dict, name: str) -> str:
    return ((item.get("Labels") or item.get("labels") or {}).get(name)) or ""


def short_image(image: str) -> str:
    """registry/name@sha256:0123456789ab, without the rest of the digest."""
    name, _, digest = image.partition("@")
    return f"{name}@{digest[:19]}" if digest else name


def container_line(container: dict) -> tuple[str, str]:
    """(text, problem): how one container is, and what is wrong with it, if anything."""
    name = (container.get("Names") or ["?"])[0]
    state = container.get("State", "?")
    status = container.get("Status", "")
    if state != "running":
        health, problem = f"PARADO ({state})", f"{name} no está en marcha ({state})"
    elif "(unhealthy)" in status:
        health, problem = "en marcha, NO SANO", f"{name} está en marcha pero su comprobación de salud falla"
    elif "(starting)" in status:
        health, problem = "en marcha, arrancando", ""
    elif "(healthy)" in status:
        health, problem = "en marcha, sano", ""
    else:
        health, problem = "en marcha (sin comprobación de salud)", ""
    ports = ", ".join(f"{port.get('host_ip') or '0.0.0.0'}:{port.get('host_port')}->{port.get('container_port')}"
                      for port in container.get("Ports") or []) or "ninguna"
    mode = container.get("NetworkMode") or "?"
    networks = ", ".join(container.get("Networks") or []) or (
        "ninguna (sin red)" if mode == "none" else f"la de Podman por defecto, CON SALIDA ({mode})")
    text = (f"{name}: {health}. Entrada: {ports}. Redes: {networks}. "
            f"Imagen: {short_image(container.get('Image', '?'))}")
    return text, problem


def limits_routes(stack: str) -> bool:
    """Whether this network stack honours a network without default route: netavark from
    1.7.0. An older one stores the routes and ignores them (docs/COMPATIBILITY.md)."""
    name, _, version = stack.partition(" ")
    try:
        return name == "netavark" and tuple(int(part) for part in version.split(".")[:2]) >= (1, 7)
    except ValueError:
        return False


def network_kind(network: dict, stack: str) -> tuple[str, str]:
    """(text, problem): where a network lets its containers go, as it really is here."""
    if network.get("internal"):
        return "interna (sin salida)", ""
    if (network.get("options") or {}).get("no_default_route") == "true":
        routes = ", ".join(route.get("destination", "?") for route in network.get("routes") or [])
        if not limits_routes(stack):
            return (f"dice salir solo a {routes or 'ningún sitio'}, pero ESTA MÁQUINA NO LIMITA "
                    f"({stack or 'pila de red desconocida'}): SALE A TODO (internet y red local)",
                    f"la red {network.get('name')} no limita la salida en esta máquina: hace falta netavark 1.7.0 o posterior")
        dns = ", CON DNS" if network.get("dns_enabled") else ", sin DNS"
        return f"salida SOLO a {routes or 'ningún sitio'}{dns}", ""
    return "CON SALIDA A TODO (internet y red local)", ""


def describe_item(line: str) -> str:
    """One line of backup.conf or backup.d, in words."""
    kind, _, rest = line.partition(" ")
    words = rest.split()
    if kind == "pg" and len(words) >= 2:
        return f"{words[0]}: todas sus bases, una por una (pg_dump en {words[1]})"
    if kind == "file" and len(words) >= 3:
        return f"{words[0]}: el fichero {words[2]} ({words[1]})"
    if kind == "volume" and len(words) >= 3:
        return f"{words[0]}: el volumen {words[2]} entero ({words[1]})"
    if kind == "exec" and len(words) >= 4:
        return f"{words[0]}: lo que imprime «{' '.join(words[3:])}» en {words[2]} ({words[1]})"
    return f"línea que no se entiende: {line}"


def stopped_line(name: str, unit: dict, properties: dict, unhealthy: bool) -> tuple[str, bool]:
    """(text, whether it is a problem) of a container that is installed and not running."""
    state, result = properties.get("ActiveState", "?"), properties.get("Result", "?")
    mode = unit.get("start_mode")
    if unhealthy:
        how = "parado por el último apply: NO PASÓ SU COMPROBACIÓN DE SALUD"
    elif state == "failed":
        how = f"parado, CON ERROR ({result})"
    elif state == "inactive":
        how = "parado, sin error"
    else:
        how = f"NO ESTÁ EN MARCHA ({state})"
    text = f"{name}: {how}" + (f". start_mode: {mode}" if mode else "")
    fine = state == "inactive" and not unhealthy and mode == "on_demand"
    if fine or unhealthy or state == "failed":
        text += f". Se arranca con: svc systemctl --user start {name}.service"
    return text, not fine


def report(data: dict, host: str, env: str, declared: list[str], secrets: list[str],
           start_modes: dict[str, str] | None = None) -> tuple[list[str], list[str]]:
    """The lines of the report and the list of problems."""
    lines: list[str] = [f"=== {host} ({env}) ==="]
    problems: list[str] = []
    units = data.get("units") or {}
    unhealthy = data.get("unhealthy") or []
    containers = sorted(data["containers"], key=lambda item: (item.get("Names") or [""])[0])
    if data.get("errors"):
        lines.append("NO SE HA PODIDO LEER (lo que sigue está incompleto: no te fíes de un «ninguno»)")
        lines.extend(f"  {error}" for error in data["errors"])
        problems.extend(f"no se pudo leer: {error}" for error in data["errors"])

    lines.append("SERVICIOS (contenedores de la plataforma)")
    for container in containers:
        text, problem = container_line(container)
        mode = units.get((container.get("Names") or [""])[0], {}).get("start_mode")
        lines.append(f"  {text}" + (f". start_mode: {mode}" if mode else ""))
        if problem:
            problems.append(problem)

    # Installed and not running. A task (Type=oneshot) sleeps between runs, and that is normal:
    # the ones with a timer are below. A container that exists and is stopped is listed above.
    running_names = {(container.get("Names") or [""])[0] for container in containers}
    timed = {timer[: -len(".timer")] for timer in data["timers"]}
    resting: set[str] = set()
    down: list[str] = []
    for service, properties in sorted(data["services"].items()):
        name = service[: -len(".service")]
        unit = units.get(name, {})
        if name in running_names or name in timed:
            continue
        if unit.get("task") and properties.get("ActiveState") != "failed":
            continue
        text, problem = stopped_line(name, unit, properties, name in unhealthy)
        lines.append(f"  {text}")
        if not problem:
            resting.add(name)
        elif name in unhealthy:
            down.append(f"{name} está parado: no pasó su comprobación de salud en el último apply")
        else:
            down.append(f"{service} no está en marcha ({properties.get('ActiveState', '?')})")
    running_apps = {label(container, "infra.app") for container in containers}
    for instance in sorted(set(declared) - {"backup"} - running_apps):
        if not any(name == f"{env}-{instance}" or name.startswith(f"{env}-{instance}-") for name in resting):
            lines.append(f"  FALTA {instance}: está en el inventario y no tiene contenedor")
            problems.append(f"{instance} está declarada y no tiene contenedor")
    problems.extend(down)
    if not containers and not data["services"] and not set(declared) - {"backup"}:
        lines.append("  ninguno")

    for name, wanted in sorted((start_modes or {}).items()):
        real = units.get(name, {}).get("start_mode")
        if real and real != wanted:
            lines.append(f"  PENDIENTE DE APLICAR {name}: el inventario dice start_mode: {wanted} y la máquina tiene {real}")
            problems.append(f"{name}: start_mode: {wanted} está en el inventario y no se ha aplicado")

    lines.append("TAREAS PROGRAMADAS (temporizadores del usuario de servicio)")
    for timer, properties in sorted(data["timers"].items()):
        active = properties.get("ActiveState", "?")
        service = data["services"].get(timer[: -len(".timer")] + ".service") or {}
        last_result = service.get("Result") or "?"
        last_text = {"success": "bien", "?": "?"}.get(last_result, f"MAL ({last_result})")
        lines.append(f"  {timer}: {'activo' if active == 'active' else 'INACTIVO (' + active + ')'}. "
                     f"Próxima: {properties.get('NextElapseUSecRealtime') or 'sin fecha'}. "
                     f"Última: {properties.get('LastTriggerUSec') or 'nunca'}"
                     + (f". La última terminó: {last_text}" if service else ""))
        if active != "active":
            problems.append(f"el temporizador {timer} no está activo ({active})")
        elif properties.get("SubState") == "elapsed":
            lines.append(f"    OJO: {timer} ya no se va a ejecutar nunca más. Cambia su schedule en el inventario, o quítalo, y haz apply")
            problems.append(f"el temporizador {timer} ya no se va a ejecutar nunca más")
        if service and last_result not in ("success", "?"):
            problems.append(f"la última ejecución de {timer[: -len('.timer')]}.service terminó mal ({last_result})")
    for name, unit in sorted(units.items()):
        if unit.get("task") and name not in timed:
            state = (data["services"].get(f"{name}.service") or {}).get("ActiveState", "?")
            lines.append(f"  {name}: tarea sin horario, {'en marcha' if state in ('active', 'activating') else 'parada'}. "
                         f"Solo se ejecuta si la lanzas tú, con: svc systemctl --user start {name}.service")
    if not data["timers"] and not any(unit.get("task") for unit in units.values()):
        lines.append("  ninguna")

    outside = data.get("outside") or []
    if outside:
        lines.append("SERVICIOS DE FUERA (no son de la plataforma; una aplicación los necesita)")
    for service in outside:
        where = f"{service.get('host')}:{service.get('port')}"
        if service.get("answered"):
            lines.append(f"  {service.get('name')} en {where} (para {service.get('app')}): responde")
        else:
            lines.append(f"  {service.get('name')} en {where} (para {service.get('app')}): NO RESPONDE")
            problems.append(f"{service.get('name')} ({where}) no responde: lo necesita {service.get('app')}")

    lines.append("REDES")
    for network in sorted(data["networks"], key=lambda item: item.get("name", "")):
        subnets = ", ".join(subnet.get("subnet", "?") for subnet in network.get("subnets") or [])
        kind, problem = network_kind(network, data.get("network_stack", ""))
        if problem:
            problems.append(problem)
        lines.append(f"  {network.get('name')}: {kind}, {subnets or 'sin subred'} (de {label(network, 'infra.app') or '?'})")
    if not data["networks"]:
        lines.append("  ninguna")

    lines.append("VOLÚMENES (datos)")
    for volume in sorted(data["volumes"], key=lambda item: item.get("Name", "")):
        lines.append(f"  {volume.get('Name')} (de {label(volume, 'infra.app') or '?'})")
    if not data["volumes"]:
        lines.append("  ninguno")

    lines.append("COPIAS")
    if data["backup_items"]:
        lines.append("  Qué copia el backup diario de esta máquina:")
        lines.extend(f"    {describe_item(item)}" for item in data["backup_items"])
    else:
        lines.append("  Esta máquina no tiene backup configurado (playbook backup).")
    for unit, status in sorted(data["backup_status"].items()):
        result = status.get("result", "?")
        lines.append(f"  {unit}: resultado {result}, última buena {status.get('last_ok') or 'nunca'}"
                     + (f", ocupa {status['usage']}" if status.get("usage") else "")
                     + (f". {status['message']}" if result != "ok" and status.get("message") else ""))
        if result == "failed":
            problems.append(f"{unit}: la última copia falló")

    # A volume is in the backup when a line names it, or when its instance is copied with
    # its own tool (pg). The backup's own volumes are the copy itself.
    words = [item.split() for item in data["backup_items"]]
    copied = {item[3] for item in words if item[0] == "volume" and len(item) > 3}
    dumped = {item[1] for item in words if item[0] == "pg" and len(item) > 1} | {"backup"}
    for volume in sorted(data["volumes"], key=lambda item: item.get("Name", "")):
        if volume.get("Name") not in copied and label(volume, "infra.app") not in dumped:
            lines.append(f"  FUERA DE LA COPIA: el volumen {volume.get('Name')} (de {label(volume, 'infra.app') or '?'})")

    lines.append("SECRETOS")
    missing = sorted(set(secrets) - set(data["secrets"]))
    lines.append(f"  {len(secrets)} declarados para esta máquina, {len(secrets) - len(missing)} instalados")
    for name in missing:
        lines.append(f"  FALTA {name} (./deploy.sh secrets)")
        problems.append(f"falta el secreto {name}")

    leftovers: list[str] = []
    for kind, items, key in (("contenedor", containers, "Names"), ("volumen", data["volumes"], "Name"),
                             ("red", data["networks"], "name")):
        for item in items:
            app = label(item, "infra.app")
            if app not in declared:
                name = item.get(key)
                leftovers.append(f"{kind} {name[0] if isinstance(name, list) else name} (de {app or '?'})")
    leftovers += [f"secreto {name} (no está en infra_secrets)" for name in sorted(data["secrets"])
                  if name.startswith(f"{env}-") and name not in secrets]
    leftovers += [f"copias de {name} (fichero en backup.d)" for name in data["backup_files"] if name not in declared]
    lines.append("SOBRA (está en la máquina y el inventario no lo declara; no se toca nada)")
    lines.extend(f"  {item}" for item in leftovers)
    if not leftovers:
        lines.append("  nada")

    if problems:
        lines.append(f"RESUMEN: {len(problems)} PROBLEMA(S)")
        lines.extend(f"  - {problem}" for problem in problems)
    else:
        lines.append("RESUMEN: todo correcto")
    return lines, problems


def main() -> int:
    given = json.loads(os.environ.get("MACHINE_REPORT_INPUT") or "{}")
    data = collect()
    data["outside"] = probe(given.get("outside", []))
    lines, _ = report(data, given.get("host", "?"), given.get("env", "?"),
                      given.get("declared", []), given.get("secrets", []), given.get("start_modes", {}))
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
