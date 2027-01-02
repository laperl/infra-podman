"""Who starts each container and task (R72, docs/START_MODE.md): the rule and its cases.

The source of truth is tests/lifecycle/start-mode/cases.yml. Here: that no case is missing,
that the rule does what it says, that every role asks for it before it writes anything, what
check says, and that the page for people has the same tables. That each case really happens is
tested on a machine: tests/lifecycle/start-mode/run.py and tests/lifecycle/start-mode.sh.
"""
from __future__ import annotations

import importlib.util
import itertools
import re
import tempfile
import unittest
from pathlib import Path

import yaml
from jinja2 import ChainableUndefined, Environment

ROOT = Path(__file__).resolve().parents[2]
ROLES = ROOT / "roles"
CASES = yaml.safe_load((ROOT / "tests/lifecycle/start-mode/cases.yml").read_text(encoding="utf-8"))
TASK, SERVICE = "[Service]\nType=oneshot\n", "[Service]\nRestart=on-failure\n"
HOUR = "*-*-* 05:30:00"

# The states in which each thing can happen. One that is not here, and why:
COVERS = {
    "boot": {"running", "stopped", "failed"},
    "boot_late": {"stopped"},               # the state before does not matter: see boot
    "operator_start": {"running", "stopped", "failed"},
    "operator_stop": {"running"},
    "ends_well": {"running"},
    "fails_once": {"running"},
    "fails_always": {"running"},
    "timer": {"running", "stopped", "failed"},
    "timer_late": {"running"},
    "apply_same": {"running", "stopped", "failed"},
    "apply_changed": {"running", "stopped", "failed"},
    "apply_network": {"running"},           # stopped: nothing to stop, as apply_changed
    "apply_unhealthy": {"running"},         # an apply only asks what is running
}
CHANGES = {"to_on_demand": {"running", "stopped"}, "to_always": {"running", "stopped"},
           "schedule_passed": {"running", "stopped"}, "schedule_removed": {"stopped"}, "schedule_never": {"stopped"}}

# What can happen between two that depend on each other (R74), and which of them it says something
# about. One that is not here, and why:
DEPENDENCIES = {
    "start_dependent": {"needed", "requires", "wants", "task"},
    "start_dependent_needed_up": {"needed", "requires", "wants", "task"},
    "start_dependent_up": {"needed", "wants", "task"},      # requires: it is stopped with what it needs
    "stop_dependent": {"needed", "requires", "wants"},      # task: operator_stop, the other one does not matter
    "boot_always": {"needed", "requires", "wants"},         # task: it is never always
    "boot_on_demand": {"needed", "requires", "wants", "task"},
    "task_launched": {"needed", "task"},                    # a service has no hour
    "stop_needed": {"needed", "requires", "wants", "task"},
    "start_needed_again": {"needed", "requires", "wants", "task"},
    "apply_needed": {"needed", "requires", "wants", "task"},
    "apply_needed_network": {"needed", "requires", "wants"},    # task: the apply refuses, the next one
    "apply_needed_network_task": {"needed", "task"},            # a service does not stop the apply
    "apply_dependent": {"needed", "requires", "wants"},     # task: an apply never touches one
    "needed_fails_once": {"needed", "requires", "wants", "task"},
    "dependent_fails_once": {"needed", "wants"},            # requires: as above. task: nothing starts it again
    "needed_cannot_start": {"needed", "requires", "wants", "task"},
}

# Tasks that are not containers of the service user nor go through its systemd. Any other
# *.service.j2 has to follow the rule.
OUTSIDE = {
    "backup-notify.service.j2": "the operator's own session: it shows his desktop notifications",
    "obs-gpu.service.j2": "the system's systemd, as root: it reads the GPU every few seconds",
}


# The applications by instances, PostgreSQL too: today's and the ones that come.
APPS = yaml.safe_load((ROOT / "playbooks/group_vars/all/apps.yml").read_text(encoding="utf-8"))["infra_apps"]

# Who may start something of the service user by itself (R75). Any other role that does it has to ask
# first whether it must be running, with quadlet_deploy_running.
STARTS = {
    "roles/quadlet_deploy": "it is the one that knows who must be running",
    "roles/user_units": "timers, not containers",
    "roles/host_base": "the systemd of the machine, before there is any container",
    "roles/obs_agent/tasks/install.yml": "the timer that reads the GPU, of the systemd of the machine",
    "roles/backup/tasks/notify.yml": "the timer of the operator's own session",
    "roles/backup/tasks/run_now.yml": "the copy that an apply needs before it changes something (R74)",
}


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rule = load("start_mode_filter", "plugins/filter/start_mode.py")
machine_report = load("machine_report_start_mode", "playbooks/files/machine-report.py")
page = load("start_mode_doc", "scripts/start-mode-doc.py")


def templates() -> list[Path]:
    """Every container and every task of the service user, of every role."""
    return sorted(ROLES.glob("*/templates/*.container.j2")) + [
        path for path in sorted(ROLES.glob("*/templates/*.service.j2")) if path.name not in OUTSIDE]


def steps(tasks: list) -> list[dict]:
    """Every task of a file, also the ones inside a block, each with the conditions of its blocks."""
    found = []
    for task in tasks or []:
        inner = [step for part in ("block", "rescue", "always") for step in steps(task.get(part))]
        found += [{**step, "when": f"{step.get('when', '')} {task.get('when', '')}"} for step in inner] or [task]
    return found


def starts_something(task: dict) -> bool:
    """Whether it starts or restarts a unit or a container, with a module or with an order."""
    for module in ("ansible.builtin.systemd_service", "ansible.builtin.systemd", "ansible.builtin.service"):
        if (task.get(module) or {}).get("state") in ("started", "restarted"):
            return True
    orders = [str(task.get(f"ansible.builtin.{module}") or "") for module in ("command", "shell", "raw", "script")]
    words = " ".join(re.findall(r"[\w.-]+", " ".join(orders)))
    return bool(re.search(r"\bsystemctl\b.* (re)?start\b|\bpodman (container )?(re)?start\b", words))


def starts_without_asking(role_file: str, text: str) -> list[str]:
    """The tasks of a file that start something without asking whether it must be running."""
    if any(role_file == known or role_file.startswith(f"{known}/") for known in STARTS):
        return []
    return [task["name"] for task in steps(yaml.safe_load(text))
            if starts_something(task) and "in quadlet_deploy_running" not in str(task.get("when"))]


class CasesAreComplete(unittest.TestCase):
    def test_every_combination_is_there_once(self) -> None:
        wanted = set(itertools.product(("service", "task"), rule.MODES, (False, True)))
        found = [(case["kind"], case["mode"], case["schedule"]) for case in CASES["modes"]]
        self.assertEqual(set(found), wanted)
        self.assertEqual(len(found), len(wanted))

    def test_every_accepted_combination_has_its_column(self) -> None:
        self.assertEqual([case["column"] for case in CASES["modes"] if case["column"]], CASES["columns"])

    def test_every_event_in_every_state(self) -> None:
        found = {event["event"]: set(event) - {"event", "text"} for event in CASES["events"]}
        self.assertEqual(found, COVERS)
        self.assertEqual(len(CASES["events"]), len(COVERS), "an event is there twice")
        for event in CASES["events"]:
            for state in COVERS[event["event"]]:
                with self.subTest(event=event["event"], state=state):
                    self.assertEqual(len(event[state]), len(CASES["columns"]))
                    self.assertLessEqual(set(event[state]), set(CASES["results"]))

    def test_every_change(self) -> None:
        found: dict[str, set[str]] = {}
        for case in CASES["changes"]:
            self.assertNotIn(case["was"], found.setdefault(case["change"], set()))
            found[case["change"]].add(case["was"])
            self.assertIn(case["result"], CASES["results"])
        self.assertEqual(found, CHANGES)

    def test_every_dependency_with_every_kind_of_dependent(self) -> None:
        columns = CASES["dependency_columns"]
        self.assertEqual(columns, ["needed", "requires", "wants", "task"])
        found = {case["event"]: {column for column, result in zip(columns, case["results"], strict=True) if result != "none"}
                 for case in CASES["dependencies"]}
        self.assertEqual(found, DEPENDENCIES)
        self.assertEqual(len(CASES["dependencies"]), len(DEPENDENCIES), "a case is there twice")
        for case in CASES["dependencies"]:
            with self.subTest(event=case["event"]):
                self.assertLessEqual(set(case["results"]), set(CASES["results"]))
                self.assertLessEqual(set(case.get("notes", {})), set(columns))
        used = {note for case in CASES["dependencies"] for note in case.get("notes", {}).values() if len(note) == 1}
        self.assertEqual(used, set(CASES["dependency_notes"]), "a note that nobody uses, or that is not written")

    def test_no_case_has_a_key_that_nobody_reads(self) -> None:
        # YAML makes one out of a comma without quotes: «text: A su hora, y cuando tú la lances».
        self.assertEqual(set(CASES), {"modes", "results", "states", "columns", "events", "changes",
                                      "dependency_columns", "dependency_notes", "dependencies"})
        keys = {"modes": ({"kind", "mode", "schedule", "column", "text"}, set()),
                "events": ({"event", "text"}, set(CASES["states"])),
                "changes": ({"change", "text", "was", "result"}, set()),
                "dependencies": ({"event", "text", "results"}, {"notes"})}
        for name, (needed, optional) in keys.items():
            for case in CASES[name]:
                with self.subTest(list=name, case=case):
                    self.assertLessEqual(needed, set(case))
                    self.assertLessEqual(set(case), needed | optional)
                    self.assertIsInstance(case["text"], str)


class TheRule(unittest.TestCase):
    def test_it_accepts_and_refuses_what_the_cases_say(self) -> None:
        for case in CASES["modes"]:
            with self.subTest(case=case):
                unit = TASK if case["kind"] == "task" else SERVICE
                problems = rule.start_mode_problems(case["mode"], unit, HOUR if case["schedule"] else "")
                self.assertEqual(problems == [], case["column"] is not None, problems)

    def test_the_old_names_say_what_to_write(self) -> None:
        self.assertIn("Write on_demand", rule.start_mode_problems("manual", SERVICE)[0])
        self.assertIn("Write on_demand, with a schedule", rule.start_mode_problems("scheduled", TASK)[0])

    def test_anything_else_is_refused(self) -> None:
        for mode in ("", "Always", "on-demand", "yes", True, None, ["always"]):
            with self.subTest(mode=mode):
                self.assertTrue(rule.start_mode_problems(mode, SERVICE))
        # 10:30 without quotes is a number for YAML.
        self.assertIn("in quotes", rule.start_mode_problems("on_demand", TASK, yaml.safe_load("10:30"))[0])
        for schedule in ("05:30\nExecStart=/bin/true", "%h", "05:30\r"):
            with self.subTest(schedule=schedule):
                self.assertTrue(rule.start_mode_problems("on_demand", TASK, schedule))

    def test_only_a_line_of_its_own_makes_a_task(self) -> None:
        self.assertTrue(rule.is_task(TASK))
        self.assertFalse(rule.is_task("# Type=oneshot would make it a task\n" + SERVICE))


class EveryRole(unittest.TestCase):
    """Today's containers and tomorrow's: a role that forgets the rule fails here."""

    def test_there_are_containers_and_tasks(self) -> None:
        kinds = {rule.is_task(path.read_text(encoding="utf-8")) for path in templates()}
        self.assertEqual(kinds, {True, False})

    def test_each_unit_asks_for_the_rule_before_its_role_writes(self) -> None:
        reads = {"ansible.builtin.assert", "ansible.builtin.debug", "ansible.builtin.stat", "ansible.builtin.set_fact"}
        for path in templates():
            role = path.parts[-3]
            with self.subTest(unit=path.name):
                tasks = yaml.safe_load((ROLES / role / "tasks/main.yml").read_text(encoding="utf-8"))
                asked = [i for i, task in enumerate(tasks)
                         if (task.get("ansible.builtin.include_role") or {}).get("name") == "start_mode"]
                self.assertEqual(len(asked), 1, f"roles/{role}/tasks/main.yml includes roles/start_mode once")
                units = tasks[asked[0]]["vars"]["start_mode_units"]
                self.assertIn(path.name, [unit["template"] for unit in units])
                for task in tasks[:asked[0]]:
                    self.assertTrue(reads & set(task), f"{role}: «{task['name']}» goes before the rule")

    def test_each_role_says_its_mode_to_quadlet_deploy(self) -> None:
        calls = 0
        for path in sorted(ROLES.glob("*/tasks/*.yml")):
            for task in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
                if (task.get("ansible.builtin.include_role") or {}).get("name") != "quadlet_deploy":
                    continue
                if task["vars"].get("quadlet_deploy_state") == "absent":
                    continue
                calls += 1
                with self.subTest(file=str(path.relative_to(ROOT))):
                    role = path.parts[-3]
                    self.assertEqual(task["vars"].get("quadlet_deploy_start_mode"), f"{{{{ {role}_start_mode }}}}")
                    defaults = yaml.safe_load((ROLES / role / "defaults/main.yml").read_text(encoding="utf-8"))
                    self.assertIn(f"{role}_start_mode", defaults)
        self.assertGreater(calls, 0)

    def test_only_always_writes_install(self) -> None:
        # Its end alone: the rest needs Ansible's filters, and tests/quadlet/run.sh renders it whole.
        for path in templates():
            text, role = path.read_text(encoding="utf-8"), path.parts[-3]
            with self.subTest(unit=path.name):
                if rule.is_task(text):
                    self.assertNotIn("[Install]", text.splitlines())
                    continue
                self.assertEqual(text.splitlines().count("[Install]"), 1)
                end = text[text.index("{% if " + role + "_start_mode"):]
                template = Environment(trim_blocks=True, undefined=ChainableUndefined).from_string(end)
                self.assertEqual(template.render({f"{role}_start_mode": "always"}), "\n[Install]\nWantedBy=default.target\n")
                self.assertEqual(template.render({f"{role}_start_mode": "on_demand"}), "")

    def test_no_role_brings_an_hour(self) -> None:
        # The hour is the operator's, in his inventory. Without one there is no timer.
        timers = [path for path in sorted(ROLES.glob("*/templates/*.timer.j2"))
                  if path.name.replace(".timer.", ".service.") not in OUTSIDE]
        self.assertTrue(timers)
        for path in timers:
            with self.subTest(timer=path.name):
                text, role = path.read_text(encoding="utf-8"), path.parts[-3]
                hours = re.findall(r"^On[A-Za-z]+=(.*)$", text, flags=re.M)
                self.assertEqual(len(hours), 1)
                name = re.fullmatch(r"\{\{ (\w+_schedule) \}\}", hours[0])
                self.assertIsNotNone(name, f"{hours[0]!r} is not a variable of the inventory")
                default = yaml.safe_load((ROLES / role / "defaults/main.yml").read_text(encoding="utf-8"))[name[1]]
                self.assertRegex(default, rf"^$|^\{{\{{ {role}_item\.\w+ \| default\(''\) \}}\}}$")
                calls = [task["vars"] for file in sorted((ROLES / role / "tasks").glob("*.yml"))
                         for task in yaml.safe_load(file.read_text(encoding="utf-8")) or []
                         if (task.get("ansible.builtin.include_role") or {}).get("name") == "user_units"]
                self.assertIn(hours[0], [call.get("user_units_schedule") for call in calls])

    def test_the_default_of_an_instance_is_always(self) -> None:
        for role in APPS:
            with self.subTest(role=role):
                defaults = yaml.safe_load((ROLES / role / "defaults/main.yml").read_text(encoding="utf-8"))
                self.assertEqual(defaults[f"{role}_start_mode"], f"{{{{ {role}_item.start_mode | default('always') }}}}")

    def test_no_role_starts_what_is_stopped_on_demand(self) -> None:
        # R75: what an application sets up by itself, it does in its own tasks, and only while it runs.
        files = sorted(ROLES.glob("*/tasks/*.yml")) + sorted(ROLES.glob("*/handlers/*.yml"))
        for path in files:
            with self.subTest(file=str(path.relative_to(ROOT))):
                self.assertEqual(starts_without_asking(str(path.relative_to(ROOT)), path.read_text(encoding="utf-8")), [],
                                 "ask first: when: <name> in quadlet_deploy_running (docs/START_MODE.md)")
        for known in STARTS:
            self.assertTrue((ROOT / known).exists(), f"{known} is not there any more")

    def test_a_role_that_starts_it_without_asking_is_noticed(self) -> None:
        good = "- name: x\n  ansible.builtin.systemd_service: {name: a.service, state: restarted}\n  when: a in quadlet_deploy_running\n"
        bad = [good[:good.index("  when")], "- name: x\n  block:\n" + "".join(f"    {line}\n" for line in good[:good.index("  when")].splitlines()),
               "- name: x\n  ansible.builtin.command: {argv: [systemctl, --user, start, a.service]}\n",
               "- name: x\n  ansible.builtin.command: podman start a\n"]
        self.assertEqual(starts_without_asking("roles/new/tasks/main.yml", good), [])
        for text in bad:
            with self.subTest(text=text):
                self.assertEqual(starts_without_asking("roles/new/tasks/main.yml", text), ["x"])

    def test_a_role_that_works_inside_its_container_asks_whether_it_runs(self) -> None:
        found = set()
        for role in sorted(path.name for path in ROLES.iterdir()):
            text = "".join(path.read_text(encoding="utf-8") for path in sorted((ROLES / role / "tasks").glob("*.yml")))
            if re.search(r"podman['\", ]+exec\b", re.sub(r"^\s*#.*$", "", text, flags=re.M)):
                found.add(role)
                with self.subTest(role=role):
                    self.assertRegex(text, rf"{role}_name in quadlet_deploy_running", "stopped on demand, there is nobody to ask")
        self.assertLessEqual({"postgres", "litellm"}, found)

    def test_every_application_is_tried_with_its_real_image(self) -> None:
        # tests/lifecycle/start-mode.sh: stopped stays stopped, running stays running, back to always.
        jobs = yaml.safe_load((ROOT / ".github/workflows/lifecycle.yml").read_text(encoding="utf-8"))["jobs"]
        orders = " ".join(step.get("run", "") for job in jobs.values() for step in job.get("steps", []))
        for role in APPS:
            with self.subTest(role=role):
                self.assertTrue(f"tests/lifecycle/start-mode.sh {role} " in orders, "add the step to its job of lifecycle.yml")

    def test_check_knows_the_containers_without_instances(self) -> None:
        apps = yaml.safe_load((ROOT / "playbooks/group_vars/all/apps.yml").read_text(encoding="utf-8"))
        found: dict[str, list[str]] = {}
        for path in templates():
            role = path.parts[-3]
            if role not in apps["infra_apps"] and not rule.is_task(path.read_text(encoding="utf-8")):
                found.setdefault(role, []).append(path.name.removesuffix(".container.j2"))
        self.assertEqual(apps["infra_services"], found)


CASA = "prod-pgadmin-casa"


def report(service: dict | None = None, unit: dict | None = None, wanted: dict | None = None, **more) -> tuple[str, list[str]]:
    data = {"containers": [], "volumes": [], "networks": [], "secrets": [], "timers": {}, "backup_items": [],
            "backup_files": [], "backup_status": {}, "network_stack": "netavark 1.14.0",
            "services": {f"{CASA}.service": service} if service else {}, "units": {CASA: unit} if unit else {}, **more}
    lines, problems = machine_report.report(data, "laptop", "prod", ["pgadmin-casa"], [], wanted)
    return "\n".join(lines), problems


STOPPED, FAILED = {"ActiveState": "inactive", "Result": "success"}, {"ActiveState": "failed", "Result": "exit-code"}
ON_DEMAND, ALWAYS = {"start_mode": "on_demand", "task": False}, {"start_mode": "always", "task": False}


class Report(unittest.TestCase):
    def test_on_demand_and_stopped_is_not_a_problem(self) -> None:
        text, problems = report(STOPPED, ON_DEMAND)
        self.assertEqual(problems, [])
        self.assertIn(f"{CASA}: parado, sin error. start_mode: on_demand. "
                      f"Se arranca con: svc systemctl --user start {CASA}.service", text)
        self.assertNotIn("FALTA", text)

    def test_always_and_stopped_is_a_problem(self) -> None:
        text, problems = report(STOPPED, ALWAYS)
        self.assertEqual(problems, ["pgadmin-casa está declarada y no tiene contenedor", f"{CASA}.service no está en marcha (inactive)"])
        self.assertIn(f"{CASA}: parado, sin error. start_mode: always", text)

    def test_an_error_is_always_a_problem(self) -> None:
        for unit in (ON_DEMAND, ALWAYS):
            text, problems = report(FAILED, unit)
            self.assertIn(f"{CASA}.service no está en marcha (failed)", problems)
            self.assertIn(f"{CASA}: parado, CON ERROR (exit-code). start_mode: {unit['start_mode']}", text)

    def test_never_installed_is_a_problem(self) -> None:
        self.assertEqual(report()[1], ["pgadmin-casa está declarada y no tiene contenedor"])

    def test_stopped_by_an_apply_for_its_health_is_a_problem(self) -> None:
        text, problems = report(STOPPED, ON_DEMAND, unhealthy=[CASA])
        self.assertIn(f"{CASA} está parado: no pasó su comprobación de salud en el último apply", problems)
        self.assertIn("NO PASÓ SU COMPROBACIÓN DE SALUD", text)

    def test_what_counts_is_the_machine_and_not_the_inventory(self) -> None:
        text, problems = report(STOPPED, ALWAYS, {CASA: "on_demand"})
        self.assertIn(f"{CASA}.service no está en marcha (inactive)", problems)
        self.assertIn(f"{CASA}: start_mode: on_demand está en el inventario y no se ha aplicado", problems)
        self.assertIn(f"PENDIENTE DE APLICAR {CASA}", text)
        self.assertEqual(report(STOPPED, ON_DEMAND, {CASA: "on_demand"})[1], [])

    def test_a_running_one_says_its_mode_at_the_end(self) -> None:
        container = {"Names": [CASA], "State": "running", "Status": "Up 1 hour (healthy)", "NetworkMode": "bridge",
                     "Image": "x@sha256:" + "a" * 64, "Labels": {"infra.app": "pgadmin-casa"}}
        text, problems = report({"ActiveState": "active"}, ON_DEMAND, containers=[container])
        self.assertEqual(problems, [])
        self.assertRegex(text, rf"{CASA}: en marcha, sano\. Entrada: .*\. start_mode: on_demand\n")

    def test_a_task_that_rests_is_not_a_problem(self) -> None:
        task = {"prod-x": {"start_mode": "on_demand", "task": True}}
        text, problems = report(units={CASA: ON_DEMAND, **task}, services={f"{CASA}.service": STOPPED, "prod-x.service": STOPPED})
        self.assertEqual(problems, [])
        self.assertIn("prod-x: tarea sin horario, parada", text)
        self.assertEqual(report(units={CASA: ON_DEMAND, **task},
                                services={f"{CASA}.service": STOPPED, "prod-x.service": FAILED})[1],
                         ["prod-x.service no está en marcha (failed)"])

    def test_a_task_that_is_not_a_container_and_has_no_schedule(self) -> None:
        with tempfile.TemporaryDirectory() as quadlets, tempfile.TemporaryDirectory() as folder:
            Path(quadlets, f"{CASA}.container").write_text(SERVICE, encoding="utf-8")
            Path(folder, "prod-ff-casa-cron.service").write_text(TASK, encoding="utf-8")
            units = machine_report.read_units(quadlets, folder)
        self.assertEqual(units, {CASA: ON_DEMAND, "prod-ff-casa-cron": {"start_mode": "on_demand", "task": True}})
        text, problems = report(units=units, services={f"{CASA}.service": STOPPED, "prod-ff-casa-cron.service": STOPPED})
        self.assertEqual(problems, [])
        self.assertIn("prod-ff-casa-cron: tarea sin horario, parada. Solo se ejecuta si la lanzas tú", text)

    def test_a_timer_that_will_not_come_again_is_a_problem(self) -> None:
        text, problems = report(STOPPED, ON_DEMAND, timers={"prod-x.timer": {"ActiveState": "active", "SubState": "elapsed"}})
        self.assertEqual(problems, ["el temporizador prod-x.timer ya no se va a ejecutar nunca más"])
        self.assertIn("Cambia su schedule en el inventario, o quítalo, y haz apply", text)

    def test_the_mode_is_read_as_quadlet_reads_it(self) -> None:
        self.assertEqual(machine_report.read_quadlet("[Service]\n[Install]\nWantedBy=default.target\n"), ALWAYS)
        self.assertEqual(machine_report.read_quadlet("# [Install]\n" + SERVICE), ON_DEMAND)
        self.assertEqual(machine_report.read_quadlet(TASK), {"start_mode": "on_demand", "task": True})


class Inventory(unittest.TestCase):
    def test_what_each_container_should_be(self) -> None:
        machine = {"litellm_instances": [{"name": "local"}, {"name": "ext", "start_mode": "on_demand"}],
                   "obs_store_start_mode": "on_demand"}
        self.assertEqual(rule.expected_start_modes({"obs_store": ["obs-logs"], "obs_agent": ["obs-node"]},
                                                   {"litellm": "litellm", "postgres": "pg"}, machine, "dev"),
                         {"dev-obs-logs": "on_demand", "dev-obs-node": "always",
                          "dev-litellm-local": "always", "dev-litellm-ext": "on_demand"})


class ThePage(unittest.TestCase):
    def test_its_tables_are_the_ones_of_the_cases(self) -> None:
        text = page.PAGE.read_text(encoding="utf-8")
        self.assertEqual(page.updated(text), text, "run scripts/start-mode-doc.py: docs/START_MODE.md does not match cases.yml")

    def test_it_has_its_diagrams(self) -> None:
        text = page.PAGE.read_text(encoding="utf-8")
        self.assertGreaterEqual(len(re.findall(r"^```mermaid$", text, flags=re.M)), 3)


if __name__ == "__main__":
    unittest.main()
