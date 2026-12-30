#!/usr/bin/env python3
"""Runs every case of cases.yml with the real systemd and Podman (R72, docs/START_MODE.md).

Usage: run.py            on a throwaway machine with the base playbook applied (lifecycle)

Four containers, one for each accepted combination, installed by the same roles as every
container of the platform (probes.yml). For each case: put the four in the state of "was", make
it happen once, and compare each one with its column. A case that nothing here knows how to
make happen is an error, so a new line in cases.yml cannot stay untested.
"""
from __future__ import annotations

import json
import os
import pwd
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
CASES = yaml.safe_load((HERE / "cases.yml").read_text(encoding="utf-8"))
COLUMNS = CASES["columns"]
USER = pwd.getpwnam("svc_runner")
CONTROL = Path(USER.pw_dir) / "probes"
UP = ("active", "activating", "reloading")
FAR = "*-02-29 04:00:00"
failures: list[str] = []


def unit(column: str) -> str:
    return "dev-probe-" + column.replace("_", "-")


def service(*argv: str, check: bool = True) -> str:
    done = subprocess.run([HERE.parent / "as-svc.sh", *argv], capture_output=True, text=True, check=False)
    if check and done.returncode:
        raise RuntimeError(f"{' '.join(argv)}: {done.returncode} {done.stderr.strip()}")
    return done.stdout.strip()


def systemctl(*argv: str, check: bool = True) -> str:
    return service("systemctl", "--user", *argv, check=check)


def state(column: str) -> str:
    return systemctl("show", f"{unit(column)}.service", "--property=ActiveState", "--value")


def folder(column: str) -> str:
    return str(CONTROL / column.replace("_", "-"))


def write(column: str, name: str, text: str) -> None:
    subprocess.run(["sudo", "-u", USER.pw_name, "tee", f"{folder(column)}/{name}"], input=text, text=True,
                   stdout=subprocess.DEVNULL, check=True, cwd="/")


def starts(column: str) -> int:
    """How many times its process has started: the only way to tell running from restarted."""
    done = subprocess.run(["sudo", "cat", f"{folder(column)}/starts"], capture_output=True, text=True, check=False)
    return len(done.stdout.split())


def until(what: str, test: Callable[[], bool], seconds: float = 40) -> bool:
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        if test():
            return True
        time.sleep(0.3)
    print(f"    not in {seconds:.0f} s: {what}")
    return False


def working(column: str, before: int) -> bool:
    return state(column) in UP and starts(column) > before


def put(column: str, was: str) -> None:
    """Leaves one probe in the state it must be in before the case."""
    name = f"{unit(column)}.service"
    systemctl("stop", name, check=False)
    systemctl("reset-failed", name, check=False)
    write(column, "do", "fail\n" if was == "failed" else "run\n")
    if was == "stopped":
        return
    before = starts(column)
    systemctl("start", "--no-block", name)
    if was == "failed":
        ok = until(f"{column} fails for good", lambda: state(column) == "failed")
        write(column, "do", "run\n")
        if column.startswith("service"):
            time.sleep(10)      # its StartLimitIntervalSec=: until then systemd refuses any start
    else:
        ok = until(f"{column} works", lambda: working(column, before))
    if not ok:
        raise RuntimeError(f"{column} could not be left {was}")


def play(playbook: str, *extra: str, **values: object) -> tuple[int, str]:
    argv = ["ansible-playbook", "-i", str(HERE.parent / "inventory.yml"), playbook, "-e", json.dumps(values), *extra]
    done = subprocess.run(argv, capture_output=True, text=True, check=False, cwd=HERE.parents[2])
    return done.returncode, done.stdout + done.stderr


def apply(*extra: str, good: bool = True, **values: object) -> str:
    code, out = play(str(HERE / "probes.yml"), *extra, **values)
    if (code == 0) != good:
        print(out[-6000:])
        raise RuntimeError(f"the apply {'failed' if good else 'should have failed'}: {values}")
    return out


def reboot() -> None:
    """What a boot is for these units: their systemd ends, with everything it knew, and starts."""
    runtime = Path(f"/run/user/{USER.pw_uid}")
    subprocess.run(["sudo", "systemctl", "stop", f"user@{USER.pw_uid}.service"], check=True)
    if not until("the runtime folder of the user goes", lambda: not runtime.exists(), 90):
        raise RuntimeError("the systemd of svc_runner did not go away")
    subprocess.run(["sudo", "systemctl", "start", f"user@{USER.pw_uid}.service"], check=True)


class Values:
    """The version of the unit and of the network, raised to make an apply change them."""
    version = 1
    network = 1

    @classmethod
    def now(cls) -> dict[str, str]:
        return {"probe_version": str(cls.version), "probe_network": str(cls.network)}


def tick(seconds: str) -> None:
    """A second timer for the same task, so that its hour comes now and not in months."""
    text = f"[Timer]\n{seconds}\nAccuracySec=1us\nUnit={unit('task_schedule')}.service\n"
    subprocess.run(["sudo", "-u", USER.pw_name, "tee", f"{USER.pw_dir}/.config/systemd/user/dev-probe-tick.timer"],
                   input=text, text=True, stdout=subprocess.DEVNULL, check=True, cwd="/")
    systemctl("daemon-reload")
    systemctl("start", "dev-probe-tick.timer")


def forget_tick() -> None:
    systemctl("stop", "dev-probe-tick.timer", check=False)


# --- How each event happens. Each one returns the columns it has made happen. -------------------
def boot(columns: list[str]) -> None:
    reboot()


def boot_late(columns: list[str]) -> None:
    # What systemd remembers of the last run of the timer, moved years back: when it starts, a
    # time has passed since then (Persistent=).
    stamp = f"{USER.pw_dir}/.local/share/systemd/timers/stamp-{unit('task_schedule')}.timer"
    subprocess.run(["sudo", "-u", USER.pw_name, "touch", "-d", "9 years ago", stamp], check=True, cwd="/")
    reboot()


def operator(verb: str) -> Callable[[list[str]], None]:
    def run(columns: list[str]) -> None:
        for column in columns:
            systemctl(verb, "--no-block", f"{unit(column)}.service")
    return run


def does(what: str) -> Callable[[list[str]], None]:
    def run(columns: list[str]) -> None:
        for column in columns:
            write(column, "do", f"{what}\n")
    return run


def timer(columns: list[str]) -> None:
    tick("OnActiveSec=1")
    time.sleep(3)
    forget_tick()


def timer_late(columns: list[str]) -> None:
    # Launched by its timer, and its hour (every 5 s) comes again, more than once, while it works.
    systemctl("stop", f"{unit('task_schedule')}.service")
    before = starts("task_schedule")
    tick("OnCalendar=*:*:0/5")
    if not until("the timer starts it", lambda: working("task_schedule", before)):
        raise RuntimeError("the timer did not start the task")
    time.sleep(12)
    if starts("task_schedule") != before + 1:
        failures.append("timer_late: the task was started twice at the same time")
    baseline["task_schedule"] = starts("task_schedule")
    write("task_schedule", "do", "end-once\n")
    until("it runs again", lambda: working("task_schedule", baseline["task_schedule"]), 4)
    # Once, and not once for each hour it missed: this second run also goes on working.
    time.sleep(12)
    forget_tick()
    if starts("task_schedule") != baseline["task_schedule"] + 1:
        failures.append(f"timer_late: it ran {starts('task_schedule') - baseline['task_schedule']} more time(s), and not once")


def apply_same(columns: list[str]) -> None:
    out = apply(**Values.now())
    fresh = "changed=0 " in out
    # It starts what must always be running: with the four as they should be, nothing changes.
    if all(state(c) in UP for c in columns) and was_now == "running" and not fresh:
        print(out[-3000:])
        failures.append("apply_same: an apply with nothing to do shows changes")


def apply_changed(columns: list[str]) -> None:
    Values.version += 1
    apply(**Values.now())


def apply_network(columns: list[str]) -> None:
    Values.network += 1
    for column in columns:
        task = column.startswith("task")
        out = apply(good=not task, probe_only=[column.replace("_", "-")], **Values.now())
        if task and "is working and uses it" not in out:
            failures.append(f"apply_network: {column} refused for another reason: {out[-800:]}")


def apply_unhealthy(columns: list[str]) -> None:
    for column in columns:
        subprocess.run(["sudo", "-u", USER.pw_name, "touch", f"{folder(column)}/sick"], check=True, cwd="/")
        out = apply(good=False, probe_only=[column.replace("_", "-")], **Values.now())
        if "did not pass its healthcheck" not in out:
            failures.append(f"apply_unhealthy: {column} failed for another reason: {out[-800:]}")
    report = check_report()
    for column in columns:
        subprocess.run(["sudo", "rm", "-f", f"{folder(column)}/sick"], check=True)
        if f"{unit(column)}: parado por el último apply: NO PASÓ SU COMPROBACIÓN DE SALUD" not in report:
            failures.append(f"apply_unhealthy: check does not say why {column} is stopped")


EVENTS: dict[str, Callable[[list[str]], None]] = {
    "boot": boot, "boot_late": boot_late, "operator_start": operator("start"), "operator_stop": operator("stop"),
    "ends_well": does("end"), "fails_once": does("fail-once"), "fails_always": does("fail"),
    "timer": timer, "timer_late": timer_late, "apply_same": apply_same, "apply_changed": apply_changed,
    "apply_network": apply_network, "apply_unhealthy": apply_unhealthy,
}


def check_report() -> str:
    code, out = play("playbooks/check.yml")
    if code:
        raise RuntimeError(f"the check playbook failed: {out[-2000:]}")
    return out


def as_expected(column: str, want: str) -> bool:
    now, ran = state(column), starts(column) - baseline[column]
    if want == "running":
        return now in UP and ran == 0
    if want in ("started", "restarted"):
        return now in UP and ran > 0
    return now == {"stopped": "inactive", "failed": "failed"}[want]


def compare(title: str, column: str, want: str) -> None:
    good = until(f"{column} is {want}", lambda: as_expected(column, want))
    if good and want in ("running", "stopped", "failed"):
        time.sleep(1.5)     # and it stays so: nothing starts it a moment later
        good = as_expected(column, want)
    said = f"{state(column)}, {starts(column) - baseline[column]} new start(s)"
    print(f"  {'ok  ' if good else 'FAIL'} {title}: {column} -> {want} ({said})", flush=True)
    if not good:
        failures.append(f"{title}: {column} should be {want}, and it is {said}")


baseline: dict[str, int] = {}
was_now = ""


def run_events() -> None:
    global was_now
    for event in CASES["events"]:
        for was in [state for state in CASES["states"] if state in event]:
            want = {c: result for c, result in zip(COLUMNS, event[was], strict=True) if result != "none"}
            title = f"{event['event']}, {was}"
            print(f"== {title}", flush=True)
            for column in COLUMNS:
                put(column, was if column in want else "stopped")
            baseline.update({c: starts(c) for c in COLUMNS})
            was_now = was
            EVENTS[event["event"]](list(want))
            for column, result in want.items():
                compare(title, column, result)


def run_changes() -> None:
    passed = time.strftime("*-*-* %H:%M:%S", time.localtime(time.time() - 3600))
    values: dict[str, tuple[str, dict]] = {
        "to_on_demand": ("service_always", {"probe_modes": {"service-always": "on_demand"}}),
        "to_always": ("service_on_demand", {"probe_modes": {"service-on-demand": "always"}}),
        "schedule_passed": ("task_schedule", {"probe_schedule": passed}),
        "schedule_removed": ("task_schedule", {"probe_schedule": ""}),
        "schedule_never": ("task_schedule", {"probe_schedule": "2020-01-01 04:00:00"}),
    }
    for case in CASES["changes"]:
        column, change = values[case["change"]]
        title = f"{case['change']}, {case['was']}"
        print(f"== {title}", flush=True)
        only = {"probe_only": [column.replace("_", "-")], **Values.now()}
        put(column, "stopped")
        apply(**only)
        if case["change"] == "schedule_passed":
            # It ran yesterday, as far as systemd knows: the new hour looks like a missed one.
            stamp = f"{USER.pw_dir}/.local/share/systemd/timers/stamp-{unit(column)}.timer"
            subprocess.run(["sudo", "-u", USER.pw_name, "touch", "-d", "1 day ago", stamp], check=True, cwd="/")
        put(column, case["was"])
        baseline[column] = starts(column)
        out = apply(good=case["change"] != "schedule_never", **{**only, **change})
        compare(title, column, case["result"])
        if case["change"] == "schedule_never" and "will never come from today on" not in out:
            failures.append(f"schedule_never: refused for another reason: {out[-800:]}")
        if case["change"] == "schedule_removed" and systemctl("list-timers", "--all").count(unit(column)):
            failures.append("schedule_removed: its timer is still there")
        if case["change"] != "schedule_never":
            again = apply(**{**only, **change})
            if "changed=0 " not in again:
                print(again[-3000:])
                failures.append(f"{title}: a second apply shows changes")
    apply(**Values.now())


def run_one_time() -> None:
    """A date that comes only once: refused when it is already past, and once installed it does
    not block the other applies when it passes; it is said, by the apply and by check."""
    print("== a schedule that has already run its last time", flush=True)
    put("task_schedule", "stopped")
    once = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() + 45))
    apply(probe_schedule=once, **Values.now())
    baseline["task_schedule"] = starts("task_schedule")
    until("its hour comes", lambda: working("task_schedule", baseline["task_schedule"]), 60)
    write("task_schedule", "do", "end\n")
    until("it ends", lambda: state("task_schedule") == "inactive")
    if "it will not run any more" not in apply(probe_schedule=once, **Values.now()):
        failures.append("one time: the apply does not say that it will not run any more")
    if f"{unit('task_schedule')}.timer ya no se va a ejecutar nunca más" not in check_report():
        failures.append("one time: check does not say that it will not run any more")
    apply(**Values.now())


def run_report() -> None:
    """What the check playbook says of each one, stopped."""
    print("== check", flush=True)
    for column in COLUMNS:
        put(column, "stopped")
    report = check_report()
    summary = report[report.index("RESUMEN"):]
    for column, mode, problem in (("service_always", "always", True), ("service_on_demand", "on_demand", False)):
        if f"{unit(column)}: parado, sin error. start_mode: {mode}" not in report:
            failures.append(f"check: it does not say how {column} is")
        if (f"{unit(column)}.service no está en marcha" in summary) != problem:
            failures.append(f"check: {column} stopped should {'' if problem else 'not '}be a problem")
    if f"{unit('task_on_demand')}: tarea sin horario, parada" not in report:
        failures.append("check: it does not list the task without a schedule")
    if unit("task_on_demand") in summary or unit("task_schedule") in summary:
        failures.append("check: a task that is resting is not a problem")


def main() -> int:
    unknown = {case["event"] for case in CASES["events"]} - EVENTS.keys()
    if unknown:
        print(f"::error title=start-mode::nothing here makes these happen: {', '.join(sorted(unknown))}")
        return 1
    for column in COLUMNS:
        subprocess.run(["sudo", "-u", USER.pw_name, "mkdir", "-p", folder(column)], check=True, cwd="/")
        write(column, "probe.sh", (HERE / "probe.sh").read_text(encoding="utf-8"))
        write(column, "do", "run\n")
        write(column, "starts", "")
    apply("--check", **Values.now())
    apply(**Values.now())
    started = time.monotonic()
    for part in (run_events, run_changes, run_one_time, run_report):
        try:
            part()
        except (RuntimeError, subprocess.CalledProcessError) as error:
            failures.append(f"{part.__name__}: {error}")
        print(f"-- {part.__name__}: {time.monotonic() - started:.0f} s so far", flush=True)
    for failure in failures:
        print(f"::error title=start-mode::{failure}".replace("\n", " | ")[:1500])
    print(f"{len(failures)} failure(s)" if failures else "ok: every case behaves as cases.yml says")
    return 1 if failures else 0


if __name__ == "__main__":
    os.environ.setdefault("ANSIBLE_NOCOLOR", "1")
    sys.exit(main())
