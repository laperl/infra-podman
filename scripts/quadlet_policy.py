#!/usr/bin/env python3
"""Enforce the repository policy (docs/SPEC.md, sections 3, 4.3, 4.4, 4.12, 4.14 and 8) on rendered Quadlet units.

The Podman 4.9 generator does not catch everything we forbid: it accepts
``Notify=healthy`` silently and ignores ``.pod`` files without an error.
This check covers those gaps. It only uses the standard library.

Usage: quadlet_policy.py FILE [FILE ...]
Exit code 0 when every file complies, 1 otherwise.
"""

from __future__ import annotations

import ipaddress
import re
import shlex
import sys
from pathlib import Path

# D4: only native per-service templates of these kinds.
ALLOWED_SUFFIXES = {".container", ".network", ".volume"}

# D6: images pinned by digest (an optional tag before the digest is tolerated).
DIGEST_RE = re.compile(r"@sha256:[0-9a-f]{64}$")

# Section 8 / 4.3: patterns forbidden anywhere in a unit, comments excluded.
FORBIDDEN_PATTERNS = [
    (re.compile(r"\b(slirp4netns|pasta)\b", re.IGNORECASE),
     "slirp4netns/pasta options are forbidden (SPEC 4.3)"),
    (re.compile(r"\b(podman|docker)\.sock\b", re.IGNORECASE),
     "mounting the Podman or Docker socket is forbidden (SPEC 8)"),
]


# SPEC 4.12: explicit names, prefixed with the environment, and the infra.* labels.
NAME_KEYS = {".container": "ContainerName", ".network": "NetworkName", ".volume": "VolumeName"}
ENVIRONMENTS = ("prod", "dev")
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
NAME_PATTERNS = {
    # <env>-<app>[-<piece>]
    ".container": re.compile(rf"^(?:{'|'.join(ENVIRONMENTS)})-{SLUG}$"),
    # <env>-<client>-<receiver>-net, <env>-<instance>-egress-net, <env>-<app>-net
    ".network": re.compile(rf"^(?:{'|'.join(ENVIRONMENTS)})-[a-z0-9]+(?:-[a-z0-9]+)+-net$"),
    # <env>-<app>-<content>
    ".volume": re.compile(rf"^(?:{'|'.join(ENVIRONMENTS)})-[a-z0-9]+(?:-[a-z0-9]+)+$"),
}
NAME_HINTS = {
    ".container": "<env>-<app>[-<piece>]",
    ".network": "<env>-<client>-<receiver>-net",
    ".volume": "<env>-<app>-<content>",
}
REQUIRED_LABELS = ("infra.env", "infra.app", "infra.component", "infra.managed-by")
MANAGED_BY = "infra-podman"

# R55, SPEC 4.4: a container publishes on the address and host port the operator chose in
# the inventory, both written. Without the address Podman listens on every interface;
# without the host port it picks a different one on each start.
PUBLISH_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}:\d{1,5}:\d{1,5}(?:/(?:tcp|udp))?$")

# R46, SPEC 4.14: every container limits memory, CPU and number of processes. Podman 4.9
# has no Quadlet key for the first two, so they are flags in PodmanArgs=, written
# --flag=value (docs/COMPATIBILITY.md).
REQUIRED_PODMAN_ARGS = ("--memory", "--cpus")

# R51, SPEC 4.14: hardening of every container. A unit may skip one of these rules only
# with a decision approved by the operator, written in the unit as a comment:
#   # policy-exception: <rule> (R<number>)
# <rule> is one of the names below and R<number> must exist in docs/DECISIONS.md.
HARDENING_RULES = ("no-new-privileges", "drop-capability", "host-network",
                   "host-pid", "host-root", "label-disable", "shared-label")
EXCEPTION_RE = re.compile(r"^[#;]\s*policy-exception:\s*(\S+)\s+\(R(\d+)\)\s*$")
DECISIONS = Path(__file__).resolve().parent.parent / "docs" / "DECISIONS.md"

# R67, docs/COMPATIBILITY.md: a secret mounted as a file goes to /etc/secrets/<name>.
# With a read-only root, Podman mounts its own /run/secrets read-only, and crun >= 1.31
# (like runc) cannot create the secret's mount point inside it: the container does not
# start (exit code 127). A relative target, or none, also ends up in /run/secrets.
SECRET_DIR = "/etc/secrets/"
SECRET_TARGET_RE = re.compile(r"^/etc/secrets/[A-Za-z0-9._-]+$")


def labels_from(value: str) -> dict[str, str]:
    """Parse one Label= value: one or more key=value pairs, optionally quoted."""
    labels = {}
    for item in shlex.split(value):
        key, _, val = item.partition("=")
        labels[key] = val
    return labels


def check_names_and_labels(path: Path, keys: dict[str, str], labels: dict[str, str]) -> list[str]:
    errors: list[str] = []
    name_key = NAME_KEYS[path.suffix]
    name = keys.get(name_key)
    if not name:
        errors.append(f"{path}: {name_key}= is required; without it Podman prefixes 'systemd-' (SPEC 4.12)")
    else:
        if not NAME_PATTERNS[path.suffix].match(name):
            errors.append(f"{path}: {name_key}={name} must look like {NAME_HINTS[path.suffix]}, "
                          f"lower case, starting with {' or '.join(ENVIRONMENTS)} (SPEC 4.12)")
        if path.stem != name:
            errors.append(f"{path}: the file must be named after the object: {name}{path.suffix} (SPEC 4.12)")
    missing = [label for label in REQUIRED_LABELS if not labels.get(label)]
    if missing:
        errors.append(f"{path}: missing label(s) {', '.join(missing)} (SPEC 4.12)")
    env = labels.get("infra.env")
    if env and env not in ENVIRONMENTS:
        errors.append(f"{path}: infra.env={env} must be one of {', '.join(ENVIRONMENTS)} (SPEC 4.12)")
    if env and name and not name.startswith(f"{env}-"):
        errors.append(f"{path}: {name_key}={name} does not start with its infra.env '{env}-' (SPEC 4.12)")
    managed_by = labels.get("infra.managed-by")
    if managed_by and managed_by != MANAGED_BY:
        errors.append(f"{path}: infra.managed-by must be {MANAGED_BY} (SPEC 4.12)")
    return errors


def check_exposure_and_limits(path: Path, values: dict[str, list[str]]) -> list[str]:
    """Check the keys of a .container that may be written several times.

    values maps each key to every value it has in the unit, in order.
    """
    errors: list[str] = []
    for port in values.get("PublishPort", []):
        if not PUBLISH_RE.match(port):
            errors.append(f"{path}: PublishPort={port} must be "
                          f"<address>:<host port>:<container port> (R55, SPEC 4.4)")
    args: list[str] = []
    for value in values.get("PodmanArgs", []):
        try:
            args += shlex.split(value)
        except ValueError as error:
            errors.append(f"{path}: cannot parse PodmanArgs={value}: {error}")
    missing = [f"{flag}=<value> in PodmanArgs=" for flag in REQUIRED_PODMAN_ARGS
               if not any(arg.startswith(f"{flag}=") and len(arg) > len(flag) + 1 for arg in args)]
    if not any(values.get("PidsLimit", [])):
        missing.append("PidsLimit=<number>")
    if missing:
        errors.append(f"{path}: missing resource limit(s): {', '.join(missing)} (R46, SPEC 4.14)")
    return errors


def policy_exceptions(path: Path, text: str) -> tuple[set[str], list[str]]:
    """Return the hardening rules this unit is allowed to skip, and the errors found.

    An exception names a known rule and a decision that exists in docs/DECISIONS.md.
    """
    allowed: set[str] = set()
    errors: list[str] = []
    decisions = DECISIONS.read_text(encoding="utf-8") if DECISIONS.is_file() else ""
    for raw in text.splitlines():
        line = raw.strip()
        if "policy-exception" not in line or line[:1] not in ("#", ";"):
            continue
        match = EXCEPTION_RE.match(line)
        if not match:
            errors.append(f"{path}: malformed exception '{line}': write "
                          f"'# policy-exception: <rule> (R<number>)' (R51)")
            continue
        rule, number = match.groups()
        if rule not in HARDENING_RULES:
            errors.append(f"{path}: unknown rule '{rule}' in a policy-exception; "
                          f"known: {', '.join(HARDENING_RULES)} (R51)")
        elif not re.search(rf"^### R{number}\.", decisions, re.MULTILINE):
            errors.append(f"{path}: policy-exception for {rule} cites R{number}, "
                          f"which is not in docs/DECISIONS.md (R51)")
        else:
            allowed.add(rule)
    return allowed, errors


def check_hardening(path: Path, values: dict[str, list[str]], allowed: set[str]) -> list[str]:
    """Check the hardening every container needs unless an approved exception skips it."""
    errors: list[str] = []
    hint = "or an approved '# policy-exception: {rule} (R<number>)' (R51, SPEC 4.14)"
    if "no-new-privileges" not in allowed and \
            [v.lower() for v in values.get("NoNewPrivileges", [])] != ["true"]:
        errors.append(f"{path}: NoNewPrivileges=true is required, "
                      + hint.format(rule="no-new-privileges"))
    if "drop-capability" not in allowed and \
            not any(v.lower() == "all" for v in values.get("DropCapability", [])):
        errors.append(f"{path}: DropCapability=all is required, "
                      + hint.format(rule="drop-capability"))
    if "host-network" not in allowed and \
            any(v.lower() == "host" or v.lower().startswith("host:") for v in values.get("Network", [])):
        errors.append(f"{path}: Network=host is forbidden: use a .network unit, Network=none, "
                      + hint.format(rule="host-network"))
    args: list[str] = []
    for value in values.get("PodmanArgs", []):
        try:
            args += shlex.split(value)
        except ValueError:
            pass  # reported by check_exposure_and_limits
    flags = {a for a in args} | {f"{a}={b}" for a, b in zip(args, args[1:])}
    # Seeing every process of the machine (R62).
    if "host-pid" not in allowed and (
            "--pid=host" in flags or [v.lower() for v in values.get("Pid", [])] == ["host"]):
        errors.append(f"{path}: sharing the processes of the host (--pid=host) is forbidden, "
                      + hint.format(rule="host-pid"))
    # The whole file system of the machine, even read-only (R62).
    if "host-root" not in allowed and any(v.split(":", 1)[0] == "/" for v in values.get("Volume", [])):
        errors.append(f"{path}: mounting / of the host is forbidden, "
                      + hint.format(rule="host-root"))
    # Without SELinux separation (R62).
    if "label-disable" not in allowed and (
            [v.lower() for v in values.get("SecurityLabelDisable", [])] == ["true"]
            or "--security-opt=label=disable" in flags):
        errors.append(f"{path}: turning off the SELinux label is forbidden, "
                      + hint.format(rule="label-disable"))
    # A shared SELinux label (":z"): any container may read that folder, not only its own
    # (R65, docs/COMPATIBILITY.md). The private one (":Z") is the rule.
    if "shared-label" not in allowed and any(
            "z" in v.split(":")[2].split(",") for v in values.get("Volume", []) if v.count(":") >= 2):
        errors.append(f"{path}: a shared SELinux label (:z) is forbidden, use :Z, "
                      + hint.format(rule="shared-label"))
    return errors


def check_secrets(path: Path, values: dict[str, list[str]]) -> list[str]:
    """R67: every secret mounted as a file has target=/etc/secrets/<name>."""
    errors: list[str] = []
    for value in values.get("Secret", []):
        options = dict(item.partition("=")[::2] for item in value.split(",")[1:])
        if options.get("type", "mount") != "mount":
            continue
        target = options.get("target", "")
        if not SECRET_TARGET_RE.match(target) or ".." in target:
            errors.append(f"{path}: Secret={value} must have target={SECRET_DIR}<name>: under "
                          "/run/secrets a read-only container does not start with crun >= 1.31 "
                          "or runc (docs/COMPATIBILITY.md, R67)")
    return errors


def check_network(path: Path, values: dict[str, list[str]], labels: dict[str, str]) -> list[str]:
    """R59: a network is internal, or it is the one way out of a container, written as such.

    A way out limited to some destinations works by routing: no default route and one route
    per destination through the gateway of the network. Podman accepts a gateway outside
    the subnet without a word, and then nothing is reachable, so that is checked here.
    """
    errors: list[str] = []
    internal = [v.lower() for v in values.get("Internal", [])] == ["true"]
    limited = "no_default_route=true" in values.get("Options", [])
    if not internal and labels.get("infra.component") != "egress":
        errors.append(f"{path}: a network with a way out must say so: Internal=true, or "
                      "Label=infra.component=egress (roles/quadlet_deploy/templates/egress.network.j2, R59)")
    if not limited:
        return errors
    routes = [v[len("--route="):] for v in values.get("PodmanArgs", []) if v.startswith("--route=")]
    try:
        subnet = ipaddress.ip_network(values.get("Subnet", [""])[0])
        gateway = ipaddress.ip_address(values.get("Gateway", [""])[0])
        destinations = [(ipaddress.ip_network(route.split(",")[0]), route.split(",")[1]) for route in routes]
    except (ValueError, IndexError) as error:
        return errors + [f"{path}: a network without default route needs Subnet=, Gateway= and "
                         f"PodmanArgs=--route=<destination>,<gateway>, all valid: {error} (R59)"]
    if gateway not in subnet:
        errors.append(f"{path}: Gateway={gateway} is not inside Subnet={subnet} (R59)")
    if not destinations:
        errors.append(f"{path}: a network without default route and without any --route reaches nothing (R59)")
    for destination, via in destinations:
        if via != str(gateway):
            errors.append(f"{path}: the route to {destination} goes through {via}, not through Gateway={gateway} (R59)")
        if destination.overlaps(subnet):
            errors.append(f"{path}: the destination {destination} overlaps the network's own Subnet={subnet} (R59)")
    if [v.lower() for v in values.get("DisableDNS", [])] != ["true"]:
        errors.append(f"{path}: a network limited to some destinations needs DisableDNS=true: "
                      "its DNS would be another way out (R59)")
    return errors


def logical_lines(text: str):
    """Yield (line_number, line) joining backslash continuations, skipping comments."""
    buffer, start = "", 0
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not buffer and (not line or line[0] in "#;"):
            continue
        if not buffer:
            start = number
        if line.endswith("\\"):
            buffer += line[:-1] + " "
            continue
        yield start, buffer + line
        buffer = ""
    if buffer:
        yield start, buffer


def check_file(path: Path) -> list[str]:
    errors: list[str] = []
    if path.suffix not in ALLOWED_SUFFIXES:
        return [f"{path}: unit type '{path.suffix}' is not allowed "
                f"(only {', '.join(sorted(ALLOWED_SUFFIXES))}; .pod needs Podman >= 5.0)"]

    keys: dict[str, str] = {}
    # Every value of each key: PublishPort=, PodmanArgs= and others can be repeated.
    values: dict[str, list[str]] = {}
    labels: dict[str, str] = {}
    text = path.read_text(encoding="utf-8")
    for number, line in logical_lines(text):
        where = f"{path}:{number}"
        for pattern, message in FORBIDDEN_PATTERNS:
            if pattern.search(line):
                errors.append(f"{where}: {message}")
        if line.startswith("[") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        keys[key] = value
        values.setdefault(key, []).append(value)
        if key == "Label":
            try:
                labels.update(labels_from(value))
            except ValueError as error:
                errors.append(f"{where}: cannot parse Label={value}: {error}")
        if key == "Notify" and value.lower() == "healthy":
            errors.append(f"{where}: Notify=healthy needs Podman >= 5.0 (SPEC 4.3)")
        if key == "Image" and not DIGEST_RE.search(value):
            errors.append(f"{where}: image '{value}' must be pinned by digest @sha256:<64 hex> (D6)")
    if path.suffix == ".container":
        if [v.lower() for v in values.get("LogDriver", [])] != ["journald"]:
            errors.append(f"{path}: LogDriver=journald is required: every container logs to the "
                          "journal of its service user, whatever Podman's default (SPEC 4.8, R60)")
        errors += check_exposure_and_limits(path, values)
        allowed, exception_errors = policy_exceptions(path, text)
        errors += exception_errors + check_hardening(path, values, allowed) + check_secrets(path, values)
    if path.suffix == ".network":
        errors += check_network(path, values, labels)
    return errors + check_names_and_labels(path, keys, labels)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__.strip().splitlines()[-2], file=sys.stderr)
        return 2
    errors = [error for name in argv for error in check_file(Path(name))]
    for error in errors:
        print(f"POLICY: {error}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
