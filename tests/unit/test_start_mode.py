"""start_mode (R72, docs/services/README.md, section 7): who starts each container.

What check says of an instance the operator starts, and that only always writes [Install].
What an apply does is tested on a machine: tests/lifecycle/start-mode.sh.
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

import yaml
from jinja2 import ChainableUndefined, Environment

ROOT = Path(__file__).resolve().parents[2]
ROLES = ("litellm", "pgadmin", "firefly_importer")


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


machine_report = load("machine_report_start_mode", "playbooks/files/machine-report.py")
networking = load("networking_start_mode", "plugins/filter/networking.py")


def report(service: dict | None, manual: list[str]) -> tuple[str, list[str]]:
    data = {"containers": [], "volumes": [], "networks": [], "secrets": [], "timers": {}, "backup_items": [],
            "backup_files": [], "backup_status": {}, "network_stack": "netavark 1.14.0",
            "services": {"prod-pgadmin-casa.service": service} if service else {}}
    lines, problems = machine_report.report(data, "laptop", "prod", ["pgadmin-casa"], [], manual)
    return "\n".join(lines), problems


class Report(unittest.TestCase):
    def test_a_manual_instance_that_is_stopped_is_not_a_problem(self) -> None:
        text, problems = report({"ActiveState": "inactive", "Result": "success"}, ["pgadmin-casa"])
        self.assertEqual(problems, [])
        self.assertIn("prod-pgadmin-casa: PARADO A PROPÓSITO (start_mode: manual)", text)
        self.assertIn("svc systemctl --user start prod-pgadmin-casa.service", text)
        self.assertNotIn("FALTA", text)

    def test_the_same_without_manual_is_a_problem(self) -> None:
        self.assertEqual(report({"ActiveState": "inactive", "Result": "success"}, [])[1],
                         ["pgadmin-casa está declarada y no tiene contenedor",
                          "prod-pgadmin-casa.service no está en marcha (inactive)"])

    def test_a_manual_instance_that_failed_is_a_problem(self) -> None:
        self.assertIn("prod-pgadmin-casa.service no está en marcha (failed)",
                      report({"ActiveState": "failed", "Result": "exit-code"}, ["pgadmin-casa"])[1])

    def test_a_manual_instance_never_installed_is_a_problem(self) -> None:
        self.assertEqual(report(None, ["pgadmin-casa"])[1], ["pgadmin-casa está declarada y no tiene contenedor"])


class Inventory(unittest.TestCase):
    def test_only_the_manual_ones(self) -> None:
        machine = {"litellm_instances": [{"name": "local"}, {"name": "ext", "start_mode": "manual"}],
                   "pgadmin_instances": [{"name": "casa", "start_mode": "always"}]}
        apps = {"litellm": "litellm", "pgadmin": "pgadmin", "postgres": "pg"}
        self.assertEqual(networking.manual_instance_ids(apps, machine), ["litellm-ext"])
        self.assertEqual(networking.manual_instance_ids(apps, {}), [])


class Templates(unittest.TestCase):
    def test_the_default_is_always(self) -> None:
        for role in ROLES:
            with self.subTest(role=role):
                defaults = yaml.safe_load((ROOT / "roles" / role / "defaults/main.yml").read_text(encoding="utf-8"))
                self.assertEqual(defaults[f"{role}_start_mode"], f"{{{{ {role}_item.start_mode | default('always') }}}}")

    def test_only_always_writes_install(self) -> None:
        # Its end alone: the rest needs Ansible's filters, and tests/quadlet/run.sh renders it whole.
        for role in ROLES:
            text = (ROOT / "roles" / role / "templates" / f"{role}.container.j2").read_text(encoding="utf-8")
            template = Environment(trim_blocks=True, undefined=ChainableUndefined).from_string(
                text[text.index("{% if " + role + "_start_mode"):])
            with self.subTest(role=role):
                self.assertEqual(template.render({f"{role}_start_mode": "always"}), "\n[Install]\nWantedBy=default.target\n")
                self.assertEqual(template.render({f"{role}_start_mode": "manual"}), "")


if __name__ == "__main__":
    unittest.main()
