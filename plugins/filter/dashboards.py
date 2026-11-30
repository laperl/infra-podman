"""Dashboards of the observability store (R65, docs/OBSERVABILITY.md, section 4).

Each one is a JSON file that the web interface of VictoriaMetrics (/vmui, "Dashboards" tab)
reads from the folder given by -vmui.customDashboardsPath. VictoriaMetrics reads the folder
on every request and, if one file does not parse, it shows none of them: so every file is
checked here, on the machine that runs Ansible, before anything changes.

The format is the one of VictoriaMetrics' own documentation (app/vmui/README.md,
"Predefined dashboards"): a title and rows; each row, a title and panels; each panel, at
least one query in expr. Checked against v1.157.0 (playbooks/group_vars/all/images.yml).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DASHBOARD_KEYS = {"title", "rows"}
ROW_KEYS = {"title", "panels"}
PANEL_KEYS = {"title", "description", "unit", "expr", "alias", "showLegend", "width"}


def _text(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _texts(value) -> bool:
    return isinstance(value, list) and bool(value) and all(_text(item) for item in value)


def _unknown(where: str, data: dict, allowed: set[str]) -> list[str]:
    extra = sorted(set(data) - allowed)
    if not extra:
        return []
    return [f"{where}: unknown key {', '.join(extra)} (allowed: {', '.join(sorted(allowed))})"]


def _panel_problems(where: str, panel) -> list[str]:
    if not isinstance(panel, dict):
        return [f"{where} is not an object"]
    problems = _unknown(where, panel, PANEL_KEYS)
    if not _texts(panel.get("expr")):
        problems.append(f"{where}: expr must be a list with at least one query")
    if "title" in panel and not _text(panel["title"]):
        problems.append(f"{where}: title must be a text")
    for key in ("description", "unit"):
        if key in panel and not isinstance(panel[key], str):
            problems.append(f"{where}: {key} must be a text")
    if "alias" in panel and not (isinstance(panel["alias"], list)
                                 and all(isinstance(item, str) for item in panel["alias"])):
        problems.append(f"{where}: alias must be a list of texts")
    if "showLegend" in panel and not isinstance(panel["showLegend"], bool):
        problems.append(f"{where}: showLegend must be true or false")
    if "width" in panel:
        width = panel["width"]
        if isinstance(width, bool) or not isinstance(width, int) or not 1 <= width <= 12:
            problems.append(f"{where}: width must be a whole number from 1 to 12")
    return problems


def content_problems(name: str, text: str) -> list[str]:
    """What is wrong with the text of one dashboard file; an empty list when it is fine."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        return [f"{name} is not valid JSON ({error})"]
    if not isinstance(data, dict):
        return [f"{name} must be one JSON object"]
    problems = _unknown(name, data, DASHBOARD_KEYS)
    if not _text(data.get("title")):
        problems.append(f"{name}: title must be a text")
    rows = data.get("rows")
    if not isinstance(rows, list) or not rows:
        return problems + [f"{name}: rows must be a list with at least one row"]
    for r, row in enumerate(rows, 1):
        where = f"{name}, row {r}"
        if not isinstance(row, dict):
            problems.append(f"{where} is not an object")
            continue
        problems += _unknown(where, row, ROW_KEYS)
        if "title" in row and not _text(row["title"]):
            problems.append(f"{where}: title must be a text")
        panels = row.get("panels")
        if not isinstance(panels, list) or not panels:
            problems.append(f"{where}: panels must be a list with at least one panel")
            continue
        for p, panel in enumerate(panels, 1):
            problems += _panel_problems(f"{where}, panel {p}", panel)
    return problems


def dashboard_problems(paths) -> list[str]:
    """What is wrong with a list of dashboard files; an empty list when all are fine.

    Each path is read on the machine that runs Ansible. Two files with the same name would
    overwrite each other in the store's folder, so names must be unique.
    """
    if not isinstance(paths, (list, tuple)):
        return ["the dashboards are a list of paths to .json files"]
    problems = []
    seen: dict[str, str] = {}
    for item in paths:
        path = Path(str(item))
        if path.suffix != ".json":
            problems.append(f"{path} must end in .json")
            continue
        if path.name in seen:
            problems.append(f"{path.name} is twice: {seen[path.name]} and {path}")
            continue
        seen[path.name] = str(path)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as error:
            problems.append(f"{path} cannot be read ({error.strerror})")
            continue
        problems += content_problems(path.name, text)
    return problems


OWN_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def own_dashboard_problems(dashboards, role_files=()) -> list[str]:
    """What is wrong with the operator's own dashboards; an empty list when all are fine.

    They are data in his inventory (obs_store_dashboards_extra in group_vars), not files:
    each one is the dashboard itself, in YAML, plus a name, that becomes <name>.json in the
    store. The name cannot be repeated nor be the one of a role's dashboard (role_files).
    """
    if not isinstance(dashboards, (list, tuple)):
        return ["obs_store_dashboards_extra is a list of dashboards, each one with a name"]
    taken = {Path(str(item)).stem for item in role_files}
    problems = []
    seen = set()
    for n, item in enumerate(dashboards, 1):
        if not isinstance(item, dict):
            problems.append(f"obs_store_dashboards_extra, item {n} is not a dashboard (a mapping)")
            continue
        name = item.get("name")
        if not isinstance(name, str) or not OWN_NAME.match(name):
            problems.append(f"obs_store_dashboards_extra, item {n}: name must be lowercase letters, digits and dashes (gpu, host-overview)")
            continue
        if name in seen:
            problems.append(f"{name}: the name is twice in obs_store_dashboards_extra")
            continue
        if name in taken:
            problems.append(f"{name}: a role already brings a dashboard with that name; choose another")
            continue
        seen.add(name)
        content = {key: value for key, value in item.items() if key != "name"}
        problems += content_problems(f"{name} (obs_store_dashboards_extra)", json.dumps(content))
    return problems


def own_dashboard_json(item) -> str:
    """The JSON file of one of the operator's own dashboards: the dashboard without its name."""
    return json.dumps({key: value for key, value in item.items() if key != "name"},
                      indent=2, ensure_ascii=False) + "\n"


def role_dashboards(roles_dir) -> list[str]:
    """The dashboards every role brings: roles/<role>/files/dashboards/*.json, sorted.

    The fileglob lookup of Ansible takes no wildcard in the folder part, so they are found
    here, on the machine that runs Ansible.
    """
    return sorted(str(path) for path in Path(str(roles_dir)).glob("*/files/dashboards/*.json"))


class FilterModule:
    def filters(self):
        return {
            "dashboard_problems": dashboard_problems,
            "own_dashboard_json": own_dashboard_json,
            "own_dashboard_problems": own_dashboard_problems,
            "role_dashboards": role_dashboards,
        }
