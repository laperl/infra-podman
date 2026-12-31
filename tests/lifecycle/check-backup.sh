#!/usr/bin/env bash
# What the operator would check by hand on dev-backup. Usage: check-backup.sh <step>
#   installed  timer enabled, nothing run by the apply, no network, never at boot
#   ok         last run good: tagged snapshots, restores of a database and of the data
#              repository, roles saved, no plain dump left on disk
#   failed     last run failed and the status explains why
#   retention  R28 on fake-dated snapshots, with the values of the installed unit
#   latest     prints the time of the newest pgdump snapshot of pg-main
#   kept <r> [db]  there is a pgdump snapshot of db (lifecycle_app) tagged reason=<r>
#   broken-pg on|off   dev-pg-main cannot start, or can again
#   slow-dump  starts a backup that stays dumping lifecycle_app (its table is locked)
#   release    lets that dump go on, and waits until the backup ends
#   reason-free  no reason is left waiting for the next backup
#   cut-dumping, cut-saved, cut-waiting  PostgreSQL stops while the backup dumps it, once it is
#              dumped, or while the backup still waits for it (docs/START_MODE.md, section 4)
#   newest <reason>  prints the ID of the newest snapshot of lifecycle_app with that reason
#   has <id>   that snapshot is still in the repository
#   week       the flag of backup-run.sh that keeps the last 7 days, on fake-dated snapshots, and
#              that the list of docs/IMAGE_UPDATES.md is shown in the time zone of the machine
#   destroyed  timer and container unit gone, repository kept (SPEC 4.2)
set -Eeuo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
as=$here/as-svc.sh
unit=dev-backup
home=$(getent passwd svc_runner | cut -d: -f6)
status=/var/lib/infra-podman/backup-status/$unit.status
image=$(sed -n 's/^restic_image: *"\([^"]*\)".*/\1/p' "$here/../../playbooks/group_vars/all/images.yml")
# fd 3 is the real stdout: a failure inside a command whose output is discarded must
# still reach the annotations.
exec 3>&1
fail() { echo "::error title=check-backup::$*" >&3; exit 1; }
# Any unexpected failure names its line, command and error: the job log is not readable
# from the checks API.
errlog=$(mktemp)
exec 2> >(tee "$errlog" >&2)
trap 'fail "line $LINENO: $BASH_COMMAND: $(tail -5 "$errlog" | tr "\n" " ")"' ERR
field() { sed -n "s/^$1=//p" "$status"; }
restic_cli() { # restic_cli <args...>: restic on the real repository, with the real secret
  "$as" podman run --rm --network=none -v dev-backup-repo:/repo \
    --secret dev-backup-restic-password,type=mount,target=/etc/secrets/restic-password \
    -e RESTIC_REPOSITORY=/repo -e RESTIC_PASSWORD_FILE=/etc/secrets/restic-password \
    ${OUT:+-v "$OUT:/out"} "$image" --no-cache "$@"
}

state() { "$as" systemctl --user show --property=ActiveState --value "$1.service"; }
until_ok() { # until_ok <what> <command...>: up to 2 minutes
  local what=$1
  shift
  for _ in $(seq 1 240); do
    if "$@" >/dev/null 2>&1; then return 0; fi
    sleep 0.5
  done
  fail "after 2 minutes, still not: $what"
}
ended() { [[ $(state "$unit") == inactive || $(state "$unit") == failed ]]; }
psql_admin() { "$as" podman exec dev-pg-main psql -X -U ci_admin -d lifecycle_app -tAq -c "$1"; }
lock_taken() { [[ $(psql_admin "SELECT count(*) FROM pg_locks WHERE relation = 'app.t'::regclass AND mode = 'AccessExclusiveLock' AND granted") == 1 ]]; }
dump_waits() { [[ $(psql_admin "SELECT count(*) FROM pg_stat_activity WHERE application_name = 'pg_dump' AND wait_event_type = 'Lock'") == 1 ]]; }
restic_runs() { [[ $("$as" podman container inspect --format '{{.State.Running}}' "$unit") == true ]]; }
pg_healthy() { "$as" podman healthcheck run dev-pg-main; }

case $1 in
  installed)
    "$as" systemctl --user is-enabled "$unit.timer" >/dev/null || fail "$unit.timer is not enabled"
    "$as" systemctl --user is-active "$unit.timer" >/dev/null || fail "$unit.timer is not active"
    [[ ! -e $status ]] || fail "a backup ran during the apply (only the timer may start it)"
    gen=$("$as" systemctl --user cat "$unit.service")
    grep -q -- '--network=none' <<<"$gen" || fail "the backup container has a network"
    grep -q -- '--cap-drop=all' <<<"$gen" || fail "the backup container keeps capabilities"
    grep -q -- '--read-only' <<<"$gen" || fail "the backup container root is writable"
    ! "$as" test -e "/run/user/$(id -u svc_runner)/systemd/generator/default.target.wants/$unit.service" \
      || fail "$unit.service would start at boot"
    echo "::notice title=Backup timer::$("$as" systemctl --user list-timers "$unit.timer" --no-pager | sed -n 2p)"
    ;;
  ok)
    [[ $(field result) == ok ]] || fail "status: $(cat "$status" 2>/dev/null)"
    [[ $(stat -c %a "$status") == 644 ]] || fail "status file not readable by the operator"
    ! "$as" test -e "$home/.local/state/infra-podman/backup/staging" || fail "the plain dumps were left on disk"
    snaps=$(restic_cli snapshots --json)
    for want in "app=pg-main reason=daily /backup/pg-main/pgdump/lifecycle_app" \
      "app=pg-main type=pgdump /backup/pg-main/pgdump/postgres" \
      "app=pg-main type=pgdump /backup/pg-main/pgdump/_roles" \
      "app=infra-podman type=files /backup/infra-podman/files/data-repo"; do
      read -r app type path <<<"$want"
      jq -e --arg a "$app" --arg t "$type" --arg p "$path" \
        'any(.[]; (.tags | index("site=ci-site") and index("env=dev") and index($a) and index($t)) and .paths == [$p])' \
        <<<"$snaps" >/dev/null || fail "no snapshot $want with site=ci-site and env=dev"
    done
    echo "::notice title=Backup snapshots::$(jq -r '[.[] | .paths[0]] | unique | join(", ")' <<<"$snaps")"

    # --exclude-xattr '*': the saved folders carry extended attributes (ACLs here, SELinux
    # labels on Fedora) that the target may not accept; restic then restores the files but
    # ends with an error. Dumps and bundles need none (docs/COMPATIBILITY.md).
    OUT=$("$as" mktemp -d)
    export OUT
    restic_cli restore latest --path /backup/pg-main/pgdump/lifecycle_app --target /out --exclude-xattr '*' >/dev/null
    restic_cli restore latest --path /backup/pg-main/pgdump/_roles --target /out --exclude-xattr '*' >/dev/null
    restic_cli restore latest --path /backup/infra-podman/files/data-repo --target /out --exclude-xattr '*' >/dev/null
    sql() { "$as" podman exec -i dev-pg-main psql -X -U ci_admin -v ON_ERROR_STOP=1 -tAq "$@"; }
    sql -d postgres -c "DROP DATABASE IF EXISTS lifecycle_restored" -c "CREATE DATABASE lifecycle_restored"
    "$as" cat "$OUT/backup/pg-main/pgdump/lifecycle_app/lifecycle_app.dump" \
      | "$as" podman exec -i dev-pg-main pg_restore -U ci_admin -d lifecycle_restored --exit-on-error
    want=$(sql -d lifecycle_app -c "SELECT count(*) || ':' || sum(n) FROM app.t")
    got=$(sql -d lifecycle_restored -c "SELECT count(*) || ':' || sum(n) FROM app.t")
    [[ $got == "$want" ]] || fail "restored database differs: $got instead of $want"
    sql -d postgres -c "DROP DATABASE lifecycle_restored"
    "$as" grep -q 'CREATE ROLE backup' "$OUT/backup/pg-main/pgdump/_roles/roles.sql" || fail "roles not saved"
    ! "$as" grep -q 'SCRAM-SHA-256' "$OUT/backup/pg-main/pgdump/_roles/roles.sql" || fail "role passwords were saved"
    "$as" git clone -q "$OUT/backup/infra-podman/files/data-repo/infra-podman-data.bundle" "$OUT/clone" \
      || fail "the data repository copy cannot be cloned"
    [[ $("$as" git -C "$OUT/clone" log -1 --format=%s) == "lifecycle data" ]] || fail "wrong data repository restored"
    "$as" rm -rf "$OUT"
    echo "::notice title=Restore::database rows $got, roles and data repository restored"
    ;;
  failed)
    [[ $(field result) == failed ]] || fail "status: $(cat "$status" 2>/dev/null)"
    [[ $(field message) == *"$2"* ]] || fail "status message does not say '$2': $(field message)"
    [[ -n $(field last_ok_epoch) ]] || fail "the last good backup was forgotten"
    echo "::notice title=Failure message::$(field message)"
    ;;
  retention)
    gen=$("$as" systemctl --user cat "$unit.service")
    d=$(grep -o 'BACKUP_KEEP_DAILY=[0-9]*' <<<"$gen" | head -1 | cut -d= -f2)
    m=$(grep -o 'BACKUP_KEEP_MONTHLY=[0-9]*' <<<"$gen" | head -1 | cut -d= -f2)
    y=$(grep -o 'BACKUP_KEEP_YEARLY=[0-9]*' <<<"$gen" | head -1 | cut -d= -f2)
    [[ $d/$m/$y == 7/12/5 ]] || fail "the unit keeps $d/$m/$y, R28 says 7/12/5"
    # Fake dates: 10 daily, the 15th of 21 months, and 6 earlier years. Throwaway repository
    # and password, not the real ones.
    dates="2019-01-10 2020-01-10 2021-01-10 2022-01-10 2023-01-10 2024-01-10"
    for ym in 2025-0{1..9} 2025-1{0..2} 2026-0{1..9}; do dates="$dates $ym-15"; done
    for dd in 25 26 27 28 29 30 31; do dates="$dates 2026-10-$dd"; done
    dates="$dates 2026-11-01 2026-11-02 2026-11-03"
    kept=$("$as" podman run --rm --network=none --entrypoint /bin/sh -e RESTIC_PASSWORD=retention-test \
      -e RESTIC_REPOSITORY=/tmp/r "$image" -c "
        set -e; restic init -q; echo x > /tmp/f
        for t in $dates; do restic backup -q --host h --time \"\$t 12:00:00\" /tmp/f; done
        restic forget -q --host h --keep-daily $d --keep-monthly $m --keep-yearly $y
        restic snapshots --json" | jq -r '.[].time[0:10]' | sort | tr '\n' ' ')
    expected="2022-01-10 2023-01-10 2024-01-10 2025-12-15 2026-01-15 2026-02-15 2026-03-15 2026-04-15 "
    expected+="2026-05-15 2026-06-15 2026-07-15 2026-08-15 2026-09-15 2026-10-28 2026-10-29 2026-10-30 "
    expected+="2026-10-31 2026-11-01 2026-11-02 2026-11-03 "
    [[ $kept == "$expected" ]] || fail "retention kept: $kept"
    echo "::notice title=Retention R28::37 snapshots, 20 kept: $kept"
    ;;
  latest)
    restic_cli snapshots --json --tag app=pg-main,type=pgdump | jq -r 'map(.time) | max'
    ;;
  kept)
    db=${3:-lifecycle_app}
    restic_cli snapshots --json --tag "app=pg-main,type=pgdump,reason=$2" \
      | jq -e --arg p "/backup/pg-main/pgdump/$db" 'any(.[]; .paths == [$p])' >/dev/null \
      || fail "no pgdump snapshot of $db tagged reason=$2"
    ;;
  newest)
    restic_cli snapshots --json --tag "app=pg-main,type=pgdump,reason=$2" --path /backup/pg-main/pgdump/lifecycle_app \
      | jq -er 'max_by(.time) | .id'
    ;;
  has)
    restic_cli snapshots --json | jq -e --arg id "$2" 'any(.[]; .id == $id)' >/dev/null || fail "the snapshot $2 is gone"
    ;;
  week)
    # The installed script, not the one of the repository. An update of two applications that
    # share PostgreSQL makes two copies (the first one is the good one), going back 10 days later
    # makes another with its own reason, and then comes the next update.
    within=$("$as" grep -o -- '--keep-within [0-9a-z]*' "$home/.local/share/infra-podman/backup/backup-run.sh")
    [[ $within == "--keep-within 7d" ]] || fail "backup-run.sh says: $within"
    out=$("$as" podman run --rm --network=none --entrypoint /bin/sh -e RESTIC_PASSWORD=retention-test \
      -v /usr/share/zoneinfo/Asia/Tokyo:/etc/localtime:ro -e RESTIC_REPOSITORY=/tmp/r "$image" -c "
        set -e; restic init -q; echo x > /tmp/f
        copy() { restic backup -q --host h --tag reason=\$2 --time \"\$1\" /tmp/f
          restic forget -q --host h --group-by host,paths,tags $within --keep-daily 7 --keep-monthly 12 --keep-yearly 5; }
        copy '2025-10-01 10:00:00' pre-upgrade; copy '2025-12-04 17:00:00' pre-upgrade
        copy '2025-12-04 17:06:00' pre-upgrade; copy '2025-12-14 12:00:00' pre-rollback
        restic snapshots; echo ===
        copy '2025-12-14 13:00:00' pre-upgrade; restic snapshots")
    kept=$(grep -oE '^=+$|20[0-9-]{8} [0-9:]{5}' <<<"$out" | grep -v -- '----' | tr '\n' ' ')
    # The hours, as they were written: the list is shown in the time zone of the machine.
    [[ $kept == "2025-10-01 10:00 2025-12-04 17:00 2025-12-04 17:06 2025-12-14 12:00 === 2025-10-01 10:00 2025-12-04 17:06 2025-12-14 12:00 2025-12-14 13:00 " ]] \
      || fail "kept: $kept"
    ! grep -q 'shown in UTC' <<<"$out" || fail "the list is not in the time zone of the machine"
    ;;
  broken-pg)
    # A drop-in of systemd: the unit of the repository is not touched.
    if [[ $2 == on ]]; then
      # shellcheck disable=SC2016  # expanded as the service user
      "$as" sh -c 'd=$HOME/.config/systemd/user/dev-pg-main.service.d; mkdir -p "$d"; printf "[Service]\nExecStartPre=/bin/false\n" >"$d/broken.conf"'
    else
      # shellcheck disable=SC2016
      "$as" sh -c 'rm "$HOME/.config/systemd/user/dev-pg-main.service.d/broken.conf"'
      "$as" systemctl --user reset-failed dev-pg-main.service
    fi
    "$as" systemctl --user daemon-reload
    ;;
  slow-dump)
    "$as" podman exec -d dev-pg-main psql -X -U ci_admin -d lifecycle_app -q \
      -c "BEGIN; LOCK TABLE app.t IN ACCESS EXCLUSIVE MODE; SELECT pg_sleep(900)"
    until_ok "the table is locked" lock_taken
    "$as" systemctl --user start --no-block "$unit.service"
    until_ok "pg_dump waits for the table" dump_waits
    ;;
  release)
    psql_admin "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE query LIKE '%pg_sleep(900)%' AND pid <> pg_backend_pid()" >/dev/null
    until_ok "the backup ends" ended
    ;;
  reason-free)
    ! "$as" test -e "$home/.local/state/infra-podman/backup/next-reason" || fail "a reason is waiting for the next backup, which may be another one"
    ;;
  cut-dumping)
    "$0" slow-dump
    "$as" systemctl --user stop dev-pg-main.service
    until_ok "the backup ends" ended
    [[ $(state "$unit") == failed ]] || fail "PostgreSQL stopped during the dump and the backup is $(state "$unit")"
    "$0" failed "pg_dump de la base lifecycle_app de dev-pg-main ha fallado"
    ;;
  cut-saved)
    "$as" systemctl --user start --no-block "$unit.service"
    until_ok "restic runs" restic_runs
    # Held still, so that it is certainly working when PostgreSQL stops.
    "$as" podman pause "$unit" >/dev/null
    "$as" systemctl --user stop dev-pg-main.service
    [[ $(state "$unit") == activating ]] || fail "the backup was not working any more: $(state "$unit")"
    "$as" podman unpause "$unit" >/dev/null
    until_ok "the backup ends" ended
    [[ $(state "$unit") == inactive && $(field result) == ok ]] || fail "everything was dumped and the backup is $(state "$unit"): $(field message)"
    [[ $(state dev-pg-main) == inactive ]] || fail "dev-pg-main is $(state dev-pg-main)"
    ;;
  cut-waiting)
    "$as" systemctl --user stop dev-pg-main.service
    "$0" broken-pg on
    "$as" systemctl --user start --no-block "$unit.service"
    until_ok "dev-pg-main fails" "$as" systemctl --user is-failed dev-pg-main.service
    "$as" systemctl --user stop dev-pg-main.service
    sleep 10
    [[ $(state "$unit") == activating ]] || fail "the backup does not wait: $(state "$unit"), $(field message)"
    "$0" broken-pg off
    "$as" systemctl --user start dev-pg-main.service
    until_ok "the backup ends" ended
    [[ $(state "$unit") == inactive && $(field result) == ok ]] || fail "PostgreSQL came back and the backup is $(state "$unit"): $(field message)"
    until_ok "dev-pg-main is healthy" pg_healthy
    ;;
  destroyed)
    ! "$as" systemctl --user is-enabled "$unit.timer" >/dev/null 2>&1 || fail "the timer is still enabled"
    ! "$as" test -e "$home/.config/systemd/user/$unit.timer" || fail "the timer file is still there"
    ! "$as" test -e "$home/.config/containers/systemd/$unit.container" || fail "$unit.container is still installed"
    "$as" podman volume exists dev-backup-repo || fail "the repository volume was removed (SPEC 4.2)"
    [[ $(restic_cli snapshots --json | jq length) -gt 0 ]] || fail "the snapshots are gone"
    ;;
  *) echo "usage: $0 installed|ok|failed <text>|retention|latest|kept <reason>|broken-pg on/off|slow-dump|release|reason-free|cut-dumping|cut-saved|cut-waiting|newest <reason>|has <id>|week|destroyed" >&2; exit 2 ;;
esac
[[ $1 == latest || $1 == newest ]] || echo "ok: $1"
