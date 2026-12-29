"""The Ansible image and ansible-lint use the same collections, at the same commit (R73)."""
from __future__ import annotations

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


class Collections(unittest.TestCase):
    def test_the_image_and_lint_have_the_same(self) -> None:
        lint = yaml.safe_load((ROOT / "requirements.yml").read_text(encoding="utf-8"))["collections"]
        image = yaml.safe_load((ROOT / "execution-environment.yml").read_text(encoding="utf-8"))
        self.assertEqual(image["dependencies"]["galaxy"]["collections"], lint)


if __name__ == "__main__":
    unittest.main()
