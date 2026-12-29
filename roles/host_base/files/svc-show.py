#!/usr/bin/python3 -I
# svc-show - lists the containers that Ansible deployed on this machine: how each one is, since
# when, who starts it and how to start it. Installed by the base playbook as
# /usr/local/bin/svc-show (roles/host_base/files/svc-show.py). Change it there, never on the machine.
#
# Security:
#   - It only reads: Quadlet files, systemctl --user show and podman ps. It changes nothing.
#   - It grants nothing: it calls itself again through svc, so sudo asks for the password and
#     logs it, and from there it is the service user, never root.
#   - It never prints environment variables, secrets or the contents of a unit.
#   - Owned by root, and python3 -I ignores the caller's environment, folder and packages.
"""What containers of the platform there are on this machine, running or not."""
import json
import os
import re
import subprocess
import sys
import time

HELP = """Uso: svc-show

Lista los contenedores que Ansible ha desplegado en esta máquina, en marcha o no: cómo está
cada uno, desde cuándo, quién lo arranca y con qué orden se arranca. Solo lee. Pide tu
contraseña de sudo, porque son de otro usuario (svc --help).

ARRANQUE:
  always      la máquina al encender. Parado es una avería
  manual      tú, cuando lo necesites. Parado es normal
  scheduled   un temporizador. Entre una vez y otra, parado es normal

Lo que haya bajo ese usuario sin ser de la plataforma no sale en la lista: se avisa al final.
Para comparar con tu inventario, desde tu portátil: ./deploy.sh plan check

Opciones:
  -h, --help    esta ayuda"""
SVC = "/usr/local/bin/svc"
INSIDE = "--as-the-service-user"  # how it calls itself through svc
MANAGED = ("infra.managed-by", "infra-podman")
QUADLET_LIST_SINCE = (5, 6)  # the first Podman with "podman quadlet list"
HEADER = ("CONTENEDOR", "ESTADO", "DESDE", "ARRANQUE", "PARA ARRANCARLO")


def run(*argv):
    """The output of a command. A failure stops the program: half a list would be a lie."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        sys.exit(f"svc-show: no se pudo ejecutar «{' '.join(argv[:3])}»: {error}")
    if done.returncode != 0:
        reason = (done.stderr.strip().splitlines() or ["sin mensaje"])[-1]
        sys.exit(f"svc-show: «{' '.join(argv[:3])}» falló: {reason}")
    return done.stdout


def read_quadlet(text):
    """(is it of the platform, does the machine start it) of a .container file."""
    managed = starts = False
    section = ""
    for line in map(str.strip, text.splitlines()):
        if line.startswith("["):
            section = line
        elif section == "[Container]" and line.startswith("Label="):
            managed = managed or line[len("Label="):].strip().strip("\"'") == "=".join(MANAGED)
        elif section == "[Install]" and line.startswith(("WantedBy=", "RequiredBy=")):
            starts = True
    return managed, starts


def parse_units(text):
    """{unit: its properties} from systemctl show, one block for each unit."""
    units = {}
    for block in text.split("\n\n"):
        properties = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        if properties.get("Id"):
            units[properties["Id"]] = properties
    return units


def moment(value):
    """@1766000000 (systemctl --timestamp=unix) as 28/12/2026 18:02, or - if it never happened."""
    if not re.fullmatch(r"@[1-9][0-9]*", value or ""):
        return "-"
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(int(value[1:])))


def start_mode(starts, unit):
    if starts:
        return "always"
    return "scheduled" if ".timer" in unit.get("TriggeredBy", "") else "manual"


def state(mode, unit, health):
    """How it is, in capitals when it needs a look."""
    active = unit.get("ActiveState", "")
    if unit.get("LoadState") != "loaded":
        return "SIN CARGAR EN SYSTEMD"
    if active == "active":
        return {"unhealthy": "en marcha, ENFERMO", "healthy": "en marcha, sano",
                "starting": "en marcha, comprobando"}.get(health, "en marcha")
    if active in ("activating", "reloading"):
        return "trabajando" if mode == "scheduled" else "arrancando"
    if active == "deactivating":
        return "parando"
    if active == "failed":
        return "HA FALLADO"
    if mode == "scheduled":
        return "en espera"
    return "parado" if mode == "manual" else "PARADO"


def row(name, starts, unit, health):
    mode = start_mode(starts, unit)
    active = unit.get("ActiveState") in ("active", "activating", "reloading", "deactivating")
    since = "ActiveEnterTimestamp" if unit.get("ActiveState") == "active" else "InactiveEnterTimestamp"
    if unit.get("ActiveState") in ("activating", "reloading", "deactivating"):
        since = "InactiveExitTimestamp"
    return (name, state(mode, unit, health), moment(unit.get(since)), mode,
            "-" if active else f"svc systemctl --user start {name}.service")


def table(rows):
    widths = [max(len(line[column]) for line in [HEADER, *rows]) for column in range(len(HEADER))]
    return ["  ".join(cell.ljust(width) for cell, width in zip(line, widths)).rstrip() for line in [HEADER, *rows]]


def has_quadlet_list(version):
    found = re.search(r"(\d+)\.(\d+)", version)
    return bool(found) and tuple(map(int, found.groups())) >= QUADLET_LIST_SINCE


def report(rows, others, version):
    lines = table(rows) if rows else ["Ansible no ha desplegado ningún contenedor en esta máquina."]
    if others:
        lines += ["", "OJO, no son de la plataforma y están bajo el mismo usuario: " + ", ".join(sorted(others))]
    lines += ["", "Parar uno:   svc systemctl --user stop <contenedor>.service",
              "Sus logs:    sudo journalctl _SYSTEMD_USER_UNIT=<contenedor>.service -n 50"]
    if has_quadlet_list(version):
        lines.append("Recuerda:    también puedes usar «svc podman quadlet list» (Quadlets, redes y volúmenes)")
    else:
        lines.append("Recuerda:    «podman quadlet list» necesita Podman 5.6 o posterior; esta máquina tiene "
                     + (version.split() or ["?"])[-1])
    return lines


def health_of(container):
    """healthy, unhealthy or starting, or nothing without a healthcheck: podman ps says it in Status."""
    found = re.search(r"\((healthy|unhealthy|starting)\)", container.get("Status") or "")
    return found.group(1) if found else ""


def main():
    folder = os.path.expanduser("~/.config/containers/systemd")
    quadlets, others = {}, set()
    for file in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if file.endswith(".container"):
            name = file[: -len(".container")]
            with open(os.path.join(folder, file), encoding="utf-8") as handle:
                managed, starts = read_quadlet(handle.read())
            if managed:
                quadlets[name] = starts
            else:
                others.add(name)
    containers = {}
    for container in json.loads(run("podman", "ps", "--all", "--format", "json") or "[]") or []:
        name = (container.get("Names") or ["?"])[0]
        containers[name] = container
        if (container.get("Labels") or {}).get(MANAGED[0]) != MANAGED[1]:
            others.add(name)
    units = parse_units(run("systemctl", "--user", "show", "--timestamp=unix",
                            "--property=Id,LoadState,ActiveState,ActiveEnterTimestamp,InactiveEnterTimestamp,"
                            "InactiveExitTimestamp,TriggeredBy",
                            *(f"{name}.service" for name in quadlets))) if quadlets else {}
    rows = [row(name, starts, units.get(f"{name}.service", {}), health_of(containers.get(name, {})))
            for name, starts in quadlets.items()]
    print("\n".join(report(rows, others, run("podman", "--version").strip())))


if __name__ == "__main__":
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(HELP)
    elif sys.argv[1:] == [INSIDE]:
        main()
    elif sys.argv[1:]:
        print("svc-show: no lleva argumentos (svc-show --help)", file=sys.stderr)
        sys.exit(2)
    else:
        try:
            os.execv(SVC, [SVC, os.path.abspath(__file__), INSIDE])
        except OSError as failure:
            sys.exit(f"svc-show: no se pudo ejecutar {SVC}: {failure}. Lo instala ./deploy.sh apply base")
