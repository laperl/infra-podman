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


def role_dashboards(roles_dir) -> list[str]:
    """The dashboards every role brings: roles/<role>/files/dashboards/*.json, sorted.

    The fileglob lookup of Ansible takes no wildcard in the folder part, so they are found
    here, on the machine that runs Ansible.
    """
    return sorted(str(path) for path in Path(str(roles_dir)).glob("*/files/dashboards/*.json"))


class FilterModule:
    def filters(self):
        return {"dashboard_problems": dashboard_problems, "role_dashboards": role_dashboards}
