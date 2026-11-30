"""Dashboards of the observability store (plugins/filter/dashboards.py, R65)."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PLUGIN = REPO / "plugins/filter/dashboards.py"
spec = importlib.util.spec_from_file_location("dashboards_filter", PLUGIN)
dashboards_filter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dashboards_filter)
problems = dashboards_filter.dashboard_problems
content = dashboards_filter.content_problems

GOOD = {"title": "App", "rows": [{"title": "Row", "panels": [{"title": "Up", "width": 6, "expr": ["up"]}]}]}


def text(data) -> str:
    return json.dumps(data)


class RepositoryDashboards(unittest.TestCase):
    """Every dashboard a role brings must load: one bad file hides all of them."""

    def test_every_role_dashboard_is_fine(self) -> None:
        self.assertEqual(problems(dashboards_filter.role_dashboards(REPO / "roles")), [])

    def test_a_role_names_its_dashboards_after_itself(self) -> None:
        for path in REPO.glob("roles/*/files/dashboards/*"):
            role = path.parents[2].name
            self.assertTrue(path.name == f"{role}.json" or path.name.startswith(f"{role}-"),
                            f"{path}: name it {role}.json or {role}-<topic>.json")

    def test_the_lifecycle_fixtures(self) -> None:
        here = REPO / "tests/lifecycle"
        self.assertEqual(problems([str(here / "obs-dashboard-ci.json")]), [])
        found = problems([str(here / "obs-dashboard-bad.json")])
        self.assertEqual(len(found), 1)
        self.assertIn("expr must be a list", found[0])


class ContentProblems(unittest.TestCase):
    def test_what_is_fine(self) -> None:
        self.assertEqual(content("a.json", text(GOOD)), [])
        full = {"title": "App", "rows": [{"panels": [{
            "title": "p", "description": "d", "unit": "MB", "expr": ["a", "b"],
            "alias": ["x"], "showLegend": False, "width": 12}]}]}
        self.assertEqual(content("a.json", text(full)), [])

    def test_what_is_not(self) -> None:
        panel = GOOD["rows"][0]["panels"][0]
        for data, part in (
            ("{bad", "is not valid JSON"),
            ([], "one JSON object"),
            ({"rows": GOOD["rows"]}, "title must be a text"),
            ({"title": "App"}, "rows must be a list"),
            ({"title": "App", "rows": []}, "rows must be a list"),
            ({"title": "App", "rows": [{"title": "r"}]}, "panels must be a list"),
            ({"title": "App", "rows": [{"panels": [{**panel, "expr": []}]}]}, "expr must be a list"),
            ({"title": "App", "rows": [{"panels": [{**panel, "expr": "up"}]}]}, "expr must be a list"),
            ({"title": "App", "rows": [{"panels": [{**panel, "width": 13}]}]}, "width must be"),
            ({"title": "App", "rows": [{"panels": [{**panel, "width": True}]}]}, "width must be"),
            ({"title": "App", "rows": [{"panels": [{**panel, "showLegend": "no"}]}]}, "showLegend"),
            ({"title": "App", "rows": [{"panels": [{**panel, "exp": ["up"]}]}]}, "unknown key exp"),
            ({**GOOD, "row": []}, "unknown key row"),
        ):
            found = content("a.json", data if isinstance(data, str) else text(data))
            self.assertTrue(found, data)
            self.assertTrue(any(part in item for item in found), (data, found))


class DashboardProblems(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)

    def write(self, relative: str, data) -> str:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else text(data), encoding="utf-8")
        return str(path)

    def test_fine(self) -> None:
        self.assertEqual(problems([]), [])
        self.assertEqual(problems([self.write("a.json", GOOD), self.write("b.json", GOOD)]), [])

    def test_not_a_list(self) -> None:
        self.assertIn("list of paths", problems("a.json")[0])

    def test_names(self) -> None:
        first = self.write("one/app.json", GOOD)
        second = self.write("two/app.json", GOOD)
        self.assertIn("is twice", problems([first, second])[0])
        self.assertIn("must end in .json", problems([self.write("a.yml", GOOD)])[0])
        self.assertIn("cannot be read", problems([str(self.root / "missing.json")])[0])

    def test_role_dashboards(self) -> None:
        self.write("roles/zeta/files/dashboards/zeta.json", GOOD)
        self.write("roles/alfa/files/dashboards/alfa.json", GOOD)
        self.write("roles/alfa/files/dashboards/notes.md", "not a dashboard")
        self.write("roles/alfa/files/other/alfa.json", GOOD)
        found = dashboards_filter.role_dashboards(self.root / "roles")
        self.assertEqual([Path(f).relative_to(self.root).as_posix() for f in found],
                         ["roles/alfa/files/dashboards/alfa.json", "roles/zeta/files/dashboards/zeta.json"])

    def test_every_bad_file_is_named(self) -> None:
        found = problems([self.write("a.json", "{"), self.write("b.json", GOOD), self.write("c.json", {"title": "x"})])
        self.assertEqual(len(found), 2)
        self.assertTrue(found[0].startswith("a.json"))
        self.assertTrue(found[1].startswith("c.json"))


if __name__ == "__main__":
    unittest.main()
