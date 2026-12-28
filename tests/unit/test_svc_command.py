"""svc, the operator's command (roles/host_base/templates/svc.sh): what can be checked
without sudo. The real run, as the service user, is in tests/lifecycle/check-base.sh."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

import jinja2

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "roles/host_base/templates/svc.sh"
MISSING_USER = "no-such-user-ci"


class SvcCommand(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.script = Path(folder.name) / "svc"
        environment = jinja2.Environment(undefined=jinja2.StrictUndefined, keep_trailing_newline=True)
        self.script.write_text(
            environment.from_string(TEMPLATE.read_text(encoding="utf-8")).render(
                service_user=MISSING_USER, ansible_managed="Ansible managed"),
            encoding="utf-8")

    def run_svc(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["bash", str(self.script), *arguments], capture_output=True, text=True, check=False)

    def test_help(self) -> None:
        for option in ("-h", "--help"):
            result = self.run_svc(option)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Uso: svc", result.stdout)
            self.assertIn(MISSING_USER, result.stdout)

    def test_no_command_shows_the_help_as_an_error(self) -> None:
        result = self.run_svc()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("Uso: svc", result.stderr)

    def test_an_option_never_reaches_sudo_or_env(self) -> None:
        for option in ("-S", "--", "--user=root", "-u"):
            result = self.run_svc(option, "id")
            self.assertEqual(result.returncode, 2, option)
            self.assertIn("opción desconocida", result.stderr)

    def test_a_missing_service_user_says_what_to_do(self) -> None:
        result = self.run_svc("podman", "ps")
        self.assertEqual(result.returncode, 1)
        self.assertIn("deploy.sh apply base", result.stderr)


if __name__ == "__main__":
    unittest.main()
