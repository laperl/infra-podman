#!/usr/bin/env bash
# start_mode of an instance (R72, docs/services/README.md, section 7), on the runner, with an
# instance already deployed and running with the default, always. It leaves it as it was.
# Usage: start-mode.sh <role> <instance> <container> <vars file of the job>
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
as=$here/as-svc.sh
role=$1 instance=$2 name=$3 vars=$4
service=$name.service
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
home=$(getent passwd svc_runner | cut -d: -f6)
unit=$home/.config/containers/systemd/$name.container
wants=/run/user/$(id -u svc_runner)/systemd/generator/default.target.wants/$service
fail() { local m="$*"; echo "::error title=start-mode $name::${m//$'\n'/ | }"; exit 1; }

# <output> <key=value>...: the instances of the job, with this one changed.
change() {
  python3 - "$vars" "$role" "$instance" "$@" <<'PY'
import sys
import yaml
source, role, instance, output, *changes = sys.argv[1:]
items = yaml.safe_load(open(source, encoding="utf-8"))[f"{role}_instances"]
next(item for item in items if item["name"] == instance).update(change.split("=", 1) for change in changes)
yaml.safe_dump({f"{role}_instances": items}, open(output, "w", encoding="utf-8"))
PY
}
play() { "$here/playbook.sh" -i "${INV:?}" -e "@$vars" "$@"; }
state() { "$as" systemctl --user show "$service" --property=ActiveState --value; }
started() { "$as" podman inspect "$name" --format '{{.State.StartedAt}}'; }
no_changes() { grep -Eq 'changed=0 +unreachable=0 +failed=0' "$1" || fail "$2 shows changes"; }
stopped() {
  [[ $(state) == inactive ]] \
    || fail "$1: $service is $(state), not inactive ($("$as" systemctl --user show "$service" --property=Result,ExecMainStatus | tr '\n' ' '))"
  if "$as" podman container exists "$name"; then fail "$1: $name exists"; fi
}
healthy() {
  [[ $(state) == active ]] || fail "$1: $service is $(state), not active"
  for _ in $(seq 60); do
    if "$as" podman healthcheck run "$name" >/dev/null 2>&1; then return; fi
    sleep 3
  done
  fail "$1: $name is not healthy"
}
in_report() { # <text>: check says it of this container, and nothing of it is a problem
  play -e "@$work/manual.yml" playbooks/check.yml >"$work/check.log" 2>&1
  grep -q "$name: .*$1" "$work/check.log" || fail "check does not say '$1': $(grep "$name" "$work/check.log" | head -3)"
  if grep -E "^[^:]*  - .*(${name#*-})" "$work/check.log"; then fail "check counts $name as a problem"; fi
}

change "$work/manual.yml" start_mode=manual
change "$work/bigger.yml" start_mode=manual pids_limit=300
change "$work/scheduled.yml" start_mode=scheduled

if play -e "@$work/scheduled.yml" "playbooks/$role.yml" --check >"$work/refusal.log" 2>&1; then
  fail "start_mode: scheduled was accepted"
fi
grep -q 'start_mode always or manual' "$work/refusal.log" || fail "scheduled refused for another reason: $(tail -5 "$work/refusal.log")"
sudo test -e "$wants" || fail "with always, the machine does not start it: no $wants"

"$as" systemctl --user stop "$service"
stopped "after systemctl stop"
play -e "@$work/manual.yml" "playbooks/$role.yml"
stopped "after an apply with manual"
if sudo grep -q '^\[Install\]' "$unit"; then fail "$unit still has [Install]"; fi
if sudo test -e "$wants"; then fail "the machine would still start it: $wants"; fi
play -e "@$work/manual.yml" "playbooks/$role.yml" >"$work/second.log"
no_changes "$work/second.log" "the second apply with manual"
stopped "after a second apply with manual"
play -e "@$work/manual.yml" "playbooks/$role.yml" --check >"$work/plan.log"
no_changes "$work/plan.log" "the plan with manual"
in_report 'PARADO A PROP'
echo "ok: stopped stays stopped"

"$as" systemctl --user start "$service"
healthy "started by hand"
in_report 'en marcha, .*Arranque: manual'
before=$(started)
play -e "@$work/manual.yml" "playbooks/$role.yml" >"$work/same.log"
no_changes "$work/same.log" "an apply with it running"
[[ $(started) == "$before" ]] || fail "an apply without changes restarted it"
play -e "@$work/bigger.yml" "playbooks/$role.yml"
healthy "after a change with it running"
[[ $(started) != "$before" ]] || fail "a changed unit did not restart it"
echo "ok: running stays running, with its changes"

"$as" systemctl --user stop "$service"
play "playbooks/$role.yml"
healthy "back to always"
sudo test -e "$wants" || fail "back to always, the machine does not start it: no $wants"
echo "ok: back to always"
