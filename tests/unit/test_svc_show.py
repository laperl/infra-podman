"""svc-show (roles/host_base/files/svc-show.py): what it says of each container. The real run,
with systemd and Podman, is in tests/lifecycle/check-svc-show.sh."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "roles/host_base/files/svc-show.py"
spec = importlib.util.spec_from_file_location("svc_show", SCRIPT)
svc_show = importlib.util.module_from_spec(spec)
spec.loader.exec_module(svc_show)

LABEL = "Label=infra.managed-by=infra-podman"
START = "svc systemctl --user start x.service"


def unit(active: str, **more: str) -> dict[str, str]:
    return {"LoadState": "loaded", "ActiveState": active, "ActiveEnterTimestamp": "@1766000000",
            "InactiveEnterTimestamp": "@1766003600", **more}


class Quadlet(unittest.TestCase):
    def test_label_and_install(self) -> None:
        for text, expected in ((f"[Container]\n{LABEL}\n[Install]\nWantedBy=default.target\n", (True, True)),
                               (f"[Container]\n{LABEL}\n", (True, False)),
                               (f"[Container]\n# {LABEL}\n", (False, False)),
                               ("[Container]\nLabel=infra.managed-by=other\n", (False, False)),
                               (f"[Unit]\n{LABEL}\n[Container]\nImage=x\n", (False, False))):
            self.assertEqual(svc_show.read_quadlet(text), expected, text)


class Rows(unittest.TestCase):
    def check(self, starts: bool, properties: dict[str, str], health: str, state: str, mode: str, start: str) -> None:
        found = svc_show.row("x", starts, properties, health)
        self.assertEqual((found[1], found[3], found[4]), (state, mode, start))

    def test_always(self) -> None:
        self.check(True, unit("active"), "healthy", "en marcha, sano", "always", "-")
        self.check(True, unit("active"), "unhealthy", "en marcha, ENFERMO", "always", "-")
        self.check(True, unit("active"), "", "en marcha", "always", "-")
        self.check(True, unit("inactive"), "", "PARADO", "always", START)
        self.check(True, unit("failed"), "", "HA FALLADO", "always", START)

    def test_manual(self) -> None:
        self.check(False, unit("inactive"), "", "parado", "manual", START)
        self.check(False, unit("active"), "healthy", "en marcha, sano", "manual", "-")
        self.check(False, unit("failed"), "", "HA FALLADO", "manual", START)

    def test_scheduled(self) -> None:
        timer = {"TriggeredBy": "x.timer"}
        self.check(False, unit("inactive", **timer), "", "en espera", "scheduled", START)
        self.check(False, unit("activating", **timer), "", "trabajando", "scheduled", "-")
        self.check(False, unit("failed", **timer), "", "HA FALLADO", "scheduled", START)

    def test_a_unit_systemd_does_not_know(self) -> None:
        self.check(True, {}, "", "SIN CARGAR EN SYSTEMD", "always", START)

    def test_since(self) -> None:
        self.assertRegex(svc_show.row("x", True, unit("active"), "")[2], r"^\d\d/\d\d/2025 \d\d:\d\d$")
        self.assertNotEqual(svc_show.row("x", True, unit("active"), "")[2], svc_show.row("x", True, unit("inactive"), "")[2])
        for never in ("", "0", "@0", "n/a", None):
            self.assertEqual(svc_show.moment(never), "-")

    def test_blocks_of_systemctl(self) -> None:
        found = svc_show.parse_units("Id=a.service\nActiveState=active\n\nId=b.service\nActiveState=inactive\n")
        self.assertEqual({name: item["ActiveState"] for name, item in found.items()},
                         {"a.service": "active", "b.service": "inactive"})


class Report(unittest.TestCase):
    def test_reminds_of_podman_quadlet_list_where_it_exists(self) -> None:
        self.assertIn("«svc podman quadlet list»", "\n".join(svc_show.report([], set(), "podman version 6.0.1")))
        old = "\n".join(svc_show.report([], set(), "podman version 4.9.3"))
        self.assertIn("necesita Podman 5.6", old)
        self.assertIn("4.9.3", old)
        self.assertNotIn("svc podman quadlet list", old)
        self.assertTrue(svc_show.has_quadlet_list("podman version 5.10.0"))
        self.assertFalse(svc_show.has_quadlet_list("podman version 5.5.2"))

    def test_what_is_not_of_the_platform_is_told_apart(self) -> None:
        rows = [svc_show.row("x", True, unit("active"), "")]
        lines = svc_show.report(rows, {"intruso"}, "podman version 6.0.1")
        self.assertTrue(lines[0].startswith("CONTENEDOR"))
        self.assertTrue(lines[1].startswith("x "))
        self.assertIn("OJO, no son de la plataforma", "\n".join(lines))
        self.assertNotIn("OJO", "\n".join(svc_show.report(rows, set(), "podman version 6.0.1")))


class Command(unittest.TestCase):
    def run_it(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *arguments], capture_output=True, text=True, check=False)

    def test_help_and_arguments(self) -> None:
        self.assertIn("Uso: svc-show", self.run_it("--help").stdout)
        wrong = self.run_it("--all")
        self.assertEqual((wrong.returncode, wrong.stdout), (2, ""))


if __name__ == "__main__":
    unittest.main()
