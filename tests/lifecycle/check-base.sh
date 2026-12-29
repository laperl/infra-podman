#!/usr/bin/env bash
# After playbooks/base.yml: what the operator would check by hand on a machine.
set -euo pipefail
user=${1:-svc_runner}
uid=$(id -u "$user")

fail() { echo "::error title=check-base::$*"; exit 1; }

[[ -f /var/lib/systemd/linger/$user ]] || fail "linger is not enabled for $user"
grep -q "^$user:" /etc/subuid || fail "no subuid range for $user"
grep -q "^$user:" /etc/subgid || fail "no subgid range for $user"
[[ $(stat -c %a "$(getent passwd "$user" | cut -d: -f6)") == 700 ]] || fail "home of $user is not 0700"
[[ $(getent passwd "$user" | cut -d: -f7) == /usr/sbin/nologin ]] || fail "$user has a login shell"
if sudo -n -l -U "$user" 2>/dev/null | grep -q 'may run'; then fail "$user can use sudo"; fi

home=$(getent passwd "$user" | cut -d: -f6)
as_user() { # from /, because the service user cannot enter the runner's workspace
  cd / && sudo -u "$user" env HOME="$home" XDG_CONFIG_HOME="$home/.config" XDG_DATA_HOME="$home/.local/share" \
    XDG_RUNTIME_DIR="/run/user/$uid" "$@"
}
as_user systemctl --user is-active default.target >/dev/null || fail "the user manager of $user is not running"
rootless=$(as_user podman info --format '{{.Host.Security.Rootless}}' 2>&1) || true
[[ $rootless == true ]] || fail "podman is not rootless for $user: $rootless"

# svc, the operator's command: root owns it, and it runs as the service user, from any folder,
# with each argument intact.
svc=/usr/local/bin/svc
[[ $(stat -c '%U:%G %a' "$svc") == 'root:root 755' ]] || fail "$svc is not root:root 0755"
[[ $("$svc" id -un) == "$user" ]] || fail "svc does not run as $user"
[[ $("$svc" podman info --format '{{.Host.Security.Rootless}}') == true ]] || fail "svc podman does not work"
"$svc" systemctl --user is-active default.target >/dev/null || fail "svc systemctl --user does not work"
# shellcheck disable=SC2016  # literal on purpose: nothing may expand it on the way
[[ $("$svc" printf '%s|' 'a b' '$(id)' ';' '') == 'a b|$(id)|;||' ]] || fail "svc changes the arguments"
grep -q '^Uso: svc' <<<"$("$svc" --help)" || fail "svc --help shows no help"
rc=0; "$svc" sh -c 'exit 7' || rc=$?
[[ $rc == 7 ]] || fail "svc does not return the exit code of the command: $rc"
echo "::notice title=Podman for ${user}::$(as_user podman --version), cgroups $(as_user podman info --format '{{.Host.CgroupsVersion}}'), network $(as_user podman info --format '{{.Host.NetworkBackend}}')"
echo "ok: $user has linger, sub-IDs, a running user manager and rootless Podman"
