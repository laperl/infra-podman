#!/usr/bin/env bash
# THROWAWAY experiment, never merged: it only prints what happens.
set -uo pipefail
as=tests/lifecycle/as-svc.sh
home=$(getent passwd svc_runner | cut -d: -f6)
q=$home/.config/containers/systemd; u=$home/.config/systemd/user
pg=dev-pg-main ff=dev-ff-casa im=dev-ffimport-ci
S() { "$as" systemctl --user "$@"; }
say() { echo "RESULT $*"; }
healthy() { for _ in $(seq 60); do "$as" podman healthcheck run "$1" >/dev/null 2>&1 && return 0; sleep 2; done; say "$1 NOT healthy"; }
st() {
  local out=""
  for n in $pg $ff $im $pg-grace; do case $(S is-active "$n.service") in active) out+=" $n" ;; activating) out+=" $n(...)" ;; failed) out+=" $n(FAILED)" ;; esac; done
  say "$(printf '%-62s' "$1") up:${out:- none}"
}
put() { sudo -u svc_runner mkdir -p "$u"; sudo -u svc_runner tee "$u/$1" >/dev/null; }

echo "== versions"; "$as" podman --version; systemctl --version | head -1
echo "== stop signals"
for n in $im $ff; do say "$n image STOPSIGNAL: $("$as" podman inspect "$n" --format '{{.Config.StopSignal}}')"; done
signal() { # <name> <signal or as-is>
  if [[ $2 != as-is ]]; then
    sudo sed -i -E '/^PodmanArgs=/{s/ --stop-signal=[A-Z]+//;s/$/ --stop-signal='"$2"'/}' "$q/$1.container"
    S daemon-reload; S restart "$1.service"; healthy "$1"
  fi
  local t0; t0=$(date +%s.%N)
  S stop "$1.service"
  say "$1 signal=$2 $(S show "$1.service" -p ActiveState,Result,ExecMainStatus | tr '\n' ' ') seconds=$(echo "$(date +%s.%N) - $t0" | bc | cut -c1-5)"
  S reset-failed "$1.service" 2>/dev/null; S start "$1.service"; healthy "$1"
}
signal $im as-is; signal $im SIGINT; for _ in 1 2 3; do signal $im SIGTERM; done
signal $ff as-is; for _ in 1 2 3; do signal $ff SIGTERM; done

echo "== dependencies with Quadlet 4.9"
grace="ExecStopPost=-/usr/bin/systemctl --user --no-block restart $pg-grace.service"
for n in $pg $ff $im; do
  sudo sed -i -e '/^\[Install\]/,$d' -e 's/^\[Unit\]/[Unit]\nStopWhenUnneeded=true/' "$q/$n.container"
  printf '[Unit]\nRequires=%s.service\nAfter=%s.service\n' "$n" "$n" | put "$n.target"
done
sudo sed -i "s/^\[Unit\]/[Unit]\nWants=$ff.service/" "$q/$im.container"
sudo sed -i "s#^\[Service\]#[Service]\n$grace#" "$q/$ff.container"
printf '[Unit]\nRequires=%s.service\nAfter=%s.service\nStartLimitIntervalSec=0\n[Service]\nExecStart=/usr/bin/sleep 20\n' $pg $pg | put $pg-grace.service
printf '[Unit]\nRequires=%s.service\nAfter=%s.service\n[Service]\nType=oneshot\nExecStart=/bin/sh -c "until podman healthcheck run %s; do sleep 1; done; podman exec %s pg_dumpall -U postgres --globals-only --no-role-passwords | wc -l"\n%s\n' $pg $pg $pg $pg "$grace" | put exp-backup.service
printf '[Unit]\nRequires=%s.service\nAfter=%s.service\n[Service]\nType=oneshot\nExecStart=/bin/sh -c "until podman healthcheck run %s; do sleep 1; done; podman exec %s true"\n' $ff $ff $ff $ff | put exp-cron.service
S daemon-reload
echo "== what the generator made of the dependencies"
S show $im.service -p Wants,StopWhenUnneeded; S show $ff.service -p Requires,StopWhenUnneeded; S show $pg.service -p RequiredBy,WantedBy
S stop $im.service $ff.service $pg.service; sleep 25; st "0 all stopped"
S start $im.target; healthy $im; healthy $ff; st "1 open the importer: its Firefly and PostgreSQL come up"
S stop $im.target; sleep 8; st "2 close the importer (grace 20 s)"; sleep 25; st "3 after the grace"
S start $ff.target; S start $im.target; healthy $ff; healthy $im; S stop $im.target; sleep 25; st "4 Firefly opened by me, importer closed"
S start exp-cron.service; sleep 3; st "5 cron task ended, Firefly opened by me"
S stop $ff.target; sleep 30; st "6 Firefly closed, after the grace"
S start exp-cron.service; say "cron $(S show exp-cron.service -p Result --value)"; sleep 6; st "7 cron task with Firefly stopped, ended"; sleep 25; st "8 after the grace"
S start exp-backup.service; say "backup $(S show exp-backup.service -p Result --value)"; st "9 backup with PostgreSQL stopped, ended"; sleep 25; st "10 after the grace"
S start $ff.target; healthy $ff; S restart $ff.service; healthy $ff; sleep 22; st "11 an apply restarts Firefly"
S restart $pg.service; healthy $pg; healthy $ff; sleep 22; st "12 an apply restarts PostgreSQL"
"$as" podman kill -s KILL $ff >/dev/null; sleep 5; healthy $ff; sleep 22; st "13 Firefly crashes"
S stop $ff.target; sleep 30; st "14 closed"
S start $pg.service; sleep 5; st "15 PostgreSQL started by its .service"
sudo systemctl stop "user@$(id -u svc_runner).service"; sudo systemctl start "user@$(id -u svc_runner).service"; sleep 15; st "16 after a reboot"
S --failed --no-legend
