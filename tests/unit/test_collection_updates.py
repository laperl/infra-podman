"""scripts/collection-updates.sh against a local Git repository: no network."""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/collection-updates.sh"


class CollectionUpdates(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)
        self.repo = self.work / "podman-collection.git"
        self.git("init", "-q", str(self.repo), at=self.work)
        self.pinned = self.commit("1.21.2")

    def git(self, *arguments: str, at: Path | None = None) -> str:
        environment = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
        for role in ("AUTHOR", "COMMITTER"):
            environment |= {f"GIT_{role}_NAME": "ci", f"GIT_{role}_EMAIL": "ci@example.org"}
        return subprocess.run(["git", *arguments], cwd=at or self.repo, env=environment, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, *tags: str, annotated: bool = False) -> str:
        self.git("commit", "-q", "--allow-empty", "-m", " ".join(tags))
        for tag in tags:
            self.git("tag", "-f", *(["-a", "-m", tag] if annotated else []), tag)
        return self.git("rev-parse", "HEAD")

    def check(self, code: int, *texts: str, version: str | None = None) -> str:
        file = self.work / "requirements.yml"
        file.write_text(f"---\ncollections:\n  - name: {self.repo}\n    type: git\n"
                        f"    version: {version or self.pinned + '  # track: 1.21.2'}\n", encoding="utf-8")
        done = subprocess.run(["bash", str(SCRIPT), str(file)], capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        for text in texts:
            self.assertIn(text, done.stdout)
        return done.stdout

    def test_up_to_date_ignoring_lower_ones_and_previews(self) -> None:
        self.commit("1.9.9", "1.22.0-rc1", "v2.0.0", "latest")
        self.check(0, "ok: podman-collection is up to date (1.21.2)")

    def test_a_higher_version_with_its_commit(self) -> None:
        for annotated in (False, True):
            newer = self.commit("1.21.10", annotated=annotated)
            self.check(1, "::error title=New version of podman-collection::", " 1.21.10 (", f"Commit: {newer}")

    def test_a_tag_that_moved_is_a_warning_of_its_own(self) -> None:
        moved = self.commit("1.21.2")
        out = self.check(1, "has MOVED", moved, self.pinned)
        self.assertNotIn("New version", out)

    def test_only_a_full_commit_is_accepted(self) -> None:
        for version in ('"1.21.2"', self.pinned, "main  # track: 1.21.2", self.pinned[:12] + "  # track: 1.21.2"):
            self.check(2, "must be a full commit", version=version)

    def test_a_tag_or_a_repository_that_is_not_there(self) -> None:
        self.check(2, "has no tag 9.9.9", version=f"{self.pinned}  # track: 9.9.9")
        self.repo = self.work / "missing.git"
        self.check(2, "cannot list the tags")

    def test_the_real_file_has_the_format(self) -> None:
        text = (ROOT / "requirements.yml").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^ +version: [0-9a-f]{40}  # track: [0-9.]+$")


if __name__ == "__main__":
    unittest.main()
