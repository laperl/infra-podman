"""Who starts each container or task of the platform (R72, docs/START_MODE.md).

The one place where the rule is written. A unit is a task when its template says
Type=oneshot (it does something and ends) and a service otherwise (it stays running). Its
role decides that, never the inventory. What is accepted:

                 always   on_demand   on_demand + schedule
    service      yes      yes         no: nobody would stop it
    task         no       yes         yes

roles/start_mode asks before a role writes anything, and roles/quadlet_deploy asks again.
tests/lifecycle/start-mode/cases.yml says what happens in each case, and it is tested.
Do not change this without a new case there, agreed with the operator.
"""
from __future__ import annotations

import re

MODES = ("always", "on_demand")
OLD = {"manual": "on_demand", "scheduled": "on_demand, with a schedule in a task"}
TASK = re.compile(r"^Type=oneshot\s*$", re.M)


def is_task(unit_text) -> bool:
    """Whether the text of a unit, or of its template, is a task."""
    return bool(TASK.search(str(unit_text)))


def start_mode_problems(mode, unit_text, schedule="") -> list[str]:
    """What is wrong with this mode for this unit; an empty list when nothing is."""
    if not isinstance(mode, str) or mode not in MODES:
        if isinstance(mode, str) and mode in OLD:
            return [f"start_mode: {mode} no longer exists. Write {OLD[mode]}"]
        return [f"start_mode is always or on_demand, not {mode!r}"]
    if not isinstance(schedule, str):
        return [f"schedule must be text, in quotes: YAML read it as {schedule!r}"]
    if re.search(r"[\n\r%]", schedule):
        return ["schedule is one line, without %"]
    task = is_task(unit_text)
    problems = []
    if mode == "always" and schedule:
        problems.append("always and schedule do not go together: something that is always running has no time to start at")
    if task and mode == "always":
        problems.append("it is a task (Type=oneshot): it ends, so it cannot be always running. Write on_demand,"
                        " with a schedule if a timer starts it")
    if not task and schedule:
        problems.append("it is a service: it stays running and nobody would stop it, so it takes no schedule."
                        " Only a task (Type=oneshot) does")
    return problems


def expected_start_modes(services, apps, variables, env) -> dict[str, str]:
    """{container: the start_mode the inventory asks for} of one machine, for the check
    playbook. services: infra_services (role -> its containers, without the environment).
    apps: infra_apps (role -> short name)."""
    found = {f"{env}-{name}": variables.get(f"{role}_start_mode", "always")
             for role, names in services.items() for name in names}
    for role, short in apps.items():
        for instance in variables.get(f"{role}_instances") or []:
            if "name" in instance:
                found[f"{env}-{short}-{instance['name']}"] = instance.get("start_mode", "always")
    return found


class FilterModule:
    def filters(self):
        return {"is_task": is_task, "start_mode_problems": start_mode_problems,
                "expected_start_modes": expected_start_modes}
