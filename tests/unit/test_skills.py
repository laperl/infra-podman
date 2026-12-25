"""Agent skills in the repo (.claude/skills/*/SKILL.md, R71).

Checks the Agent Skills format (https://agentskills.io/specification) and a few
signs of hidden instructions. A skill that legitimately needs a `scripts/`
folder or one of these patterns gets an exception approved by the operator.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SKILLS = sorted(ROOT.glob(".claude/skills/*/SKILL.md"))
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
# Zero-width characters, word joiner, BOM and Unicode tag characters: invisible to a reviewer.
INVISIBLE = re.compile("[\u200b-\u200f\u2060\ufeff\U000e0000-\U000e007f]")
LONG_BASE64 = re.compile(r"[A-Za-z0-9+/]{200,}={0,2}")
OVERRIDE = re.compile(r"ignore (all |any )?(previous|prior|above) (instructions|rules)", re.I)
MAX_DESCRIPTION = 1024


def skill_files(skill: Path) -> list[Path]:
    return sorted(p for p in skill.parent.rglob("*") if p.is_file())


class Skills(unittest.TestCase):
    def test_there_are_skills(self) -> None:
        self.assertTrue(SKILLS, "no .claude/skills/*/SKILL.md found")

    def test_frontmatter(self) -> None:
        for skill in SKILLS:
            with self.subTest(skill=skill.parent.name):
                match = FRONTMATTER.match(skill.read_text(encoding="utf-8"))
                self.assertIsNotNone(match, "SKILL.md must start with a YAML frontmatter")
                meta = yaml.safe_load(match.group(1))
                self.assertEqual(meta.get("name"), skill.parent.name, "name must match the folder")
                description = meta.get("description") or ""
                self.assertTrue(description.strip(), "description is required")
                self.assertLessEqual(len(description), MAX_DESCRIPTION)

    def test_no_scripts(self) -> None:
        for skill in SKILLS:
            with self.subTest(skill=skill.parent.name):
                self.assertFalse((skill.parent / "scripts").exists(), "scripts/ needs an approved exception (R71)")

    def test_no_hidden_instructions(self) -> None:
        for skill in SKILLS:
            for path in skill_files(skill):
                with self.subTest(file=str(path.relative_to(ROOT))):
                    text = path.read_text(encoding="utf-8", errors="replace")
                    self.assertIsNone(INVISIBLE.search(text), "invisible Unicode characters")
                    self.assertIsNone(LONG_BASE64.search(text), "long base64-like blob")
                    self.assertIsNone(OVERRIDE.search(text), "instruction-override phrase")


if __name__ == "__main__":
    unittest.main()
