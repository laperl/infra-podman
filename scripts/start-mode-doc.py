#!/usr/bin/env python3
"""Writes the tables of docs/START_MODE.md from tests/lifecycle/start-mode/cases.yml (R72).

Usage: scripts/start-mode-doc.py      rewrites what is between the markers of the page
tests/unit/test_start_mode.py fails when the page and the cases differ.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "docs/START_MODE.md"
CASES = ROOT / "tests/lifecycle/start-mode/cases.yml"
HEADS = {"service_always": "Servicio `always`", "service_on_demand": "Servicio `on_demand`",
         "task_on_demand": "Tarea `on_demand`", "task_schedule": "Tarea con `schedule`"}
DEPENDENCY_HEADS = {"needed": "Lo necesitado", "requires": "Quien no puede funcionar sin él (`Requires=`)",
                    "wants": "Un servicio que lo usa (`Wants=`)", "task": "Una tarea que lo usa (`Wants=`)"}


def table(head: list[str], rows: list[list[str]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def dependencies(cases: dict, results: dict[str, str]) -> str:
    """The table of what depends on what, and below it, its notes."""
    columns = cases["dependency_columns"]
    rows = []
    for case in cases["dependencies"]:
        notes = case.get("notes", {})
        rows.append([case["text"], *(results[result] + (f" ({notes[column]})" if column in notes else "")
                                     for column, result in zip(columns, case["results"], strict=True))])
    notes = "\n".join(f"- **({letter})** {text}" for letter, text in cases["dependency_notes"].items())
    return table(["Qué pasa", *(DEPENDENCY_HEADS[column] for column in columns)], rows) + "\n\n" + notes


def tables(cases: dict) -> dict[str, str]:
    results = {**cases["results"], "none": "—"}
    modes = table(["", "¿Vale?", "Cuándo está en marcha, o por qué no vale"], [
        [f"{'Tarea' if case['kind'] == 'task' else 'Servicio'}, `{case['mode']}`" + (" y `schedule`" if case["schedule"] else ""),
         "✅" if case["column"] else "❌", case["text"]] for case in cases["modes"]])
    events = table(["Qué pasa", "Cómo estaba", *(HEADS[column] for column in cases["columns"])], [
        [event["text"], text, *(results[result] for result in event[state])]
        for event in cases["events"] for state, text in cases["states"].items() if state in event])
    changes = table(["Qué cambias", "Cómo estaba", "Tras el `apply`"], [
        [case["text"], cases["states"][case["was"]], results[case["result"]]] for case in cases["changes"]])
    return {"modes": modes, "events": events, "changes": changes, "dependencies": dependencies(cases, results)}


def updated(text: str) -> str:
    """The page with its tables written again."""
    for name, content in tables(yaml.safe_load(CASES.read_text(encoding="utf-8"))).items():
        pattern = re.compile(rf"(<!-- cases: {name} -->\n).*?(<!-- end -->)", re.S)
        text, count = pattern.subn(lambda found, content=content: f"{found[1]}{content}\n{found[2]}", text)
        if count != 1:
            raise SystemExit(f"{PAGE.name} needs the markers of {name} once, and has them {count} times")
    return text


if __name__ == "__main__":
    PAGE.write_text(updated(PAGE.read_text(encoding="utf-8")), encoding="utf-8")
    sys.exit(0)
