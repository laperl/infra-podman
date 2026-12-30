#!/bin/sh
# Runs inside a probe: writes down each start and does what the file do of its folder says.
# Usage: probe.sh [folder, /ctl by default]
ctl=${1:-/ctl}
trap 'exit 0' TERM INT
echo start >>"$ctl/starts"
while :; do
  case $(cat "$ctl/do") in
    end) exit 0 ;;
    fail) exit 3 ;;
    end-once) echo run >"$ctl/do"; exit 0 ;;
    fail-once) echo run >"$ctl/do"; exit 3 ;;
  esac
  sleep 0.2
done
