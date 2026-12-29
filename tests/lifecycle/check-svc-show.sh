#!/usr/bin/env bash
# svc-show on a machine with PostgreSQL (always) and the backup (scheduled), run as the operator:
# what it says of each one, also stopped; what is not of the platform is told apart; and it
# changes nothing. Usage: check-svc-show.sh
set -Eeuo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
as=$here/as-svc.sh
show=/usr/local/bin/svc-show
pg=dev-pg-main
stranger=ci-stranger
out=
fail() { echo "::error title=check-svc-show::$* | $(tr '\n' '~' <<<"$out")"; exit 1; }
trap 'fail "line $LINENO: $BASH_COMMAND"' ERR
trap '"$as" podman rm --force --ignore "$stranger" >/dev/null 2>&1 || true' EXIT
units() { "$as" systemctl --user list-units --all --no-legend --plain 'dev-*' | sort; }
says() { grep -Eq -- "$1" <<<"$out" || fail "it does not say: $1"; }

[[ $(stat -c '%U:%G %a' "$show") == 'root:root 755' ]] || fail "$show is not root:root 0755"
date='[0-9]{2}/[0-9]{2}/[0-9]{4} [0-9]{2}:[0-9]{2}'

before=$(units)
out=$("$show" 2>&1)
says "^$pg +en marcha, sano +$date +always +-\$"
says '^dev-backup +en espera +- +scheduled +svc systemctl --user start dev-backup\.service$'
says 'podman quadlet list.* necesita Podman 5\.6 .* 4\.9\.'
! grep -q OJO <<<"$out" || fail "it reports a container that is not there"
[[ $(units) == "$before" ]] || fail "svc-show changed something"

# A container nobody deployed with Ansible.
"$as" podman create --name "$stranger" "$("$as" podman inspect --format '{{.Image}}' "$pg")" >/dev/null
out=$("$show" 2>&1)
says "^OJO.*: $stranger\$"
! grep -q "^$stranger" <<<"$out" || fail "it lists a container that is not of the platform"
"$as" podman rm "$stranger" >/dev/null

# Stopped, with the command it gives to start it: run as printed.
"$as" systemctl --user stop "$pg.service"
out=$("$show" 2>&1)
says "^$pg +PARADO +$date +always +svc systemctl --user start $pg\\.service\$"
start=$(sed -nE "s/^$pg .* (svc systemctl .*)\$/\1/p" <<<"$out")
bash -c "$start"
out=$("$show" 2>&1)
says "^$pg +en marcha, (sano|comprobando) +$date +always +-\$"
"$as" podman wait --condition=healthy "$pg" >/dev/null
echo "ok: svc-show lists what Ansible deployed, says how to start it and changes nothing"
