"""Podman --format templates that work in Podman 4.9, 5 and 6 (docs/COMPATIBILITY.md, «Podman 6»)."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Everything that runs podman on a machine: roles, playbooks, their scripts, deploy.sh and
# the lifecycle checks.
SOURCES = ["roles", "playbooks", "scripts", "plugins", "tests/lifecycle", "deploy.sh"]
SUFFIXES = {".yml", ".yaml", ".j2", ".sh", ".py", ""}
# In a Go template of podman ps, pod ps or volume ls, .Labels is a map in 4.9 and a list of
# key=value in 6; .Label "x" does not exist in 4.9. inspect's .Config.Labels is a map in all.
FORBIDDEN = re.compile(r"\{\{[^}]*(?<!Config)\.Labels?\b[^}]*\}\}")


def files():
    for source in SOURCES:
        path = ROOT / source
        if path.is_file():
            yield path
        else:
            yield from (p for p in path.rglob("*") if p.is_file() and p.suffix in SUFFIXES)


class PodmanTemplates(unittest.TestCase):
    def test_no_labels_in_go_templates(self) -> None:
        found = [f"{path.relative_to(ROOT)}:{number}: {line.strip()}"
                 for path in files() if path != Path(__file__)
                 for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
                 if FORBIDDEN.search(line)]
        self.assertEqual(found, [], "use --format json, or podman inspect with .Config.Labels "
                                    "(docs/COMPATIBILITY.md, «Podman 6»):\n" + "\n".join(found))

    def test_the_check_catches_both_forms(self) -> None:
        for bad in ['{{ index .Labels "infra.app" }}', '{{ .Label "infra.app" }}', "{{json .Labels}}"]:
            self.assertRegex(bad, FORBIDDEN)
        for good in ['{{ index .Config.Labels "infra.app" }}', "{{.Names}}", "{{.State.Running}}"]:
            self.assertNotRegex(good, FORBIDDEN)


if __name__ == "__main__":
    unittest.main()
