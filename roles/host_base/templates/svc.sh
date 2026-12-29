#!/usr/bin/bash
# svc - runs one command as the service user, the owner of every container (SPEC D3).
# {{ ansible_managed | default('Managed by infra-podman') }}: installed by the base playbook as /usr/local/bin/svc
# (roles/host_base/templates/svc.sh). Change it there, never on the machine.
#
# Security:
#   - It grants nothing: no setuid, no sudoers rule. It only shortens a sudo command the
#     operator could already type, so sudo still asks for the password and logs every call.
#   - Owned by root and writable only by root: nobody else can change what runs under sudo.
#   - The command is passed on as separate words, never through eval or a second shell.
#   - It pins PATH, so a program called sudo in the caller's folders is not picked up here.
#
# The name keeps .sh in the repository, unlike other templates, so that lint runs shellcheck on it.
set -euo pipefail
PATH=/usr/sbin:/usr/bin:/sbin:/bin

service_user='{{ service_user }}'   # service_user in the inventory

usage() {
  cat <<HELP
Uso: svc <orden> [argumentos…]

Ejecuta una orden como $service_user, el dueño de los contenedores de esta máquina.
Con tu usuario, «podman ps» no los ve. Pide tu contraseña de sudo.

Ejemplos:
  svc podman ps                                   los contenedores en marcha
  svc podman logs --tail 50 <contenedor>          sus últimas líneas de log
  svc podman exec -it <contenedor> sh             entrar en uno
  svc systemctl --user status <unidad>.service    el estado de un servicio
  svc systemctl --user list-timers                las tareas programadas

Ten en cuenta:
  - La orden se ejecuta desde /, no desde tu carpeta: usa rutas completas.
  - $service_user no puede leer tu carpeta personal.
  - Desde otra máquina hace falta un terminal, para la contraseña: ssh -t <máquina> svc podman ps
  - Es para mirar y para el día a día. Los cambios van por Ansible (./deploy.sh).

Opciones:
  -h, --help    esta ayuda

Manual: docs/OPERATIONS.md del repo infra-podman.
HELP
}

die() { echo "svc: $*" >&2; exit 1; }

case ${1:-} in
  -h | --help) usage; exit 0 ;;
  '') usage >&2; exit 2 ;;
  # Never hand an option to env or sudo: only a command can come first.
  -*) echo "svc: opción desconocida: $1 (svc --help)" >&2; exit 2 ;;
esac

entry=$(getent passwd "$service_user") || die "no existe el usuario $service_user: ./deploy.sh apply base"
IFS=: read -r _ _ uid _ _ home _ <<<"$entry"
# Without its runtime folder, podman and systemctl --user fail with obscure messages.
[[ -d /run/user/$uid ]] || die "no está en marcha la sesión de systemd de $service_user (falta /run/user/$uid): ./deploy.sh apply base"

cd /   # the service user cannot enter the operator's folder
# sudo cleans the environment; these two are what podman and systemctl --user need.
exec sudo -u "$service_user" env HOME="$home" XDG_RUNTIME_DIR="/run/user/$uid" "$@"
