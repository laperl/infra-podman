"""Every application role says what kind of application it is (R56).

An application role is one deployed by instances (<role>_instances in its defaults).
Its <role>_contract must be complete and agree with its Quadlet templates and with the
table of docs/services/README.md, section 9. PostgreSQL is the platform's provider, not
an application.

From the same contract comes what each one starts when it needs it (R74): its units have to say
it, and the graph of docs/START_MODE.md has to show it, no more and no less.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
PLATFORM = {"postgres"}
PROVIDERS = {"postgres", "firefly"}


def application_roles() -> list[str]:
    roles = []
    for defaults in sorted((REPO / "roles").glob("*/defaults/main.yml")):
        role = defaults.parent.parent.name
        if role not in PLATFORM and f"{role}_instances" in yaml.safe_load(defaults.read_text()):
            roles.append(role)
    return roles


def network_lines(role: str) -> list[str]:
    lines = []
    for template in sorted((REPO / "roles" / role / "templates").glob("*.container.j2")):
        lines += re.findall(r"^Network=(.*)$", template.read_text(), flags=re.M)
    return lines


def shorts() -> dict[str, str]:
    return yaml.safe_load((REPO / "playbooks/group_vars/all/apps.yml").read_text())["infra_apps"]


def needs(role: str, unit: str) -> dict[str, tuple[str, str]]:
    """{short name of what it needs: (Requires or Wants, the variable with its name)} of the text
    of a unit. The variable says what it is: <role>_<short>, <role>_<short>_name, or <role>_name
    when it is the container of its own role. Any other way to start or stop one with another is
    an error: it would be an arrow that nobody sees."""
    found = {}
    for line in re.findall(r"^[ \t]*(?:Requires|Wants|BindsTo|PartOf|Requisite|Upholds)[ \t]*=.*$", unit, flags=re.M):
        read = re.fullmatch(r"(Requires|Wants)=\{\{ (\w+) \}\}\.service", line)
        if not read:
            raise AssertionError(f"write it as Requires= or Wants={{{{ variable }}}}.service, one per line (R74): {line!r}")
        kind, variable = read.groups()
        short = variable.removeprefix(f"{role}_").removesuffix("name").strip("_")
        found[short or shorts()[role]] = (kind, variable)
    return found


def waits_for(unit: str, variable: str) -> bool:
    """The wait of SPEC 4.3: until its healthcheck passes."""
    return bool(re.search(r"^ExecStartPre=.*until podman healthcheck run \{\{ " + variable + r" \}\} ", unit, flags=re.M))


def waits_in_its_script(role: str, unit: str) -> bool:
    """The same wait, in the script of its own role that the unit runs in ExecStartPre=: the one of
    the backup, that says which PostgreSQL did not answer. Only a line that runs, not a comment."""
    for name in re.findall(r"^ExecStartPre=\{\{ " + role + r"_scripts_dir \}\}/([a-z-]+\.sh)$", unit, flags=re.M):
        script = (REPO / "roles" / role / "files" / name).read_text()
        if script_waits(script):
            return True
    return False


def script_waits(script: str) -> bool:
    return bool(re.search(r'^[ \t]*until podman healthcheck run "\$container" ', script, flags=re.M))


def works_without_saying_it(role: str, unit: str) -> list[str]:
    """The places where a unit enters another container (podman exec) that it does not declare that
    it needs: its own lines, and the scripts of its role that they run."""
    declared = [f"{{{{ {variable} }}}}" for _, variable in needs(role, unit).values()]
    lines = re.findall(r"^Exec\w+=.*$", unit, flags=re.M)
    found = [line for line in lines if "podman exec" in line and not any(name in line for name in declared)]
    for name in re.findall(r"\{\{ " + role + r"_scripts_dir \}\}/([a-z-]+\.sh)", "\n".join(lines)):
        if not declared and "podman exec" in (REPO / "roles" / role / "files" / name).read_text():
            found.append(name)
    return found


def tasks_of_the_platform() -> list[tuple[str, Path]]:
    """Every task (Type=oneshot) of every role, with its role."""
    found = []
    for path in sorted((REPO / "roles").glob("*/templates/*.j2")):
        if path.name.endswith((".container.j2", ".service.j2")) and re.search(r"^Type=oneshot$", path.read_text(), flags=re.M):
            found.append((path.parts[-3], path))
    return found


def graph() -> tuple[set[str], set[tuple[str, str, str]]]:
    """(names, arrows) of the graph of docs/START_MODE.md, which is written by hand."""
    page = (REPO / "docs/START_MODE.md").read_text()
    blocks = re.findall(r"<!-- graph: dependencies -->\n```mermaid\n(.*?)```", page, flags=re.S)
    assert len(blocks) == 1, "docs/START_MODE.md needs its graph once, after its marker"
    names, arrows = set(), set()
    for line in blocks[0].splitlines()[1:]:
        node = r"([a-z][a-z0-9_]*)(?:\[.*?\])?"
        arrow = re.fullmatch(rf"\s*{node} (?:(-->)\|Requires\||(-\.->)\|Wants\|) {node}", line)
        alone = re.fullmatch(rf"\s*{node}", line)
        assert arrow or alone, f"not a name nor an arrow of the graph: {line!r}"
        if arrow:
            names |= {arrow[1], arrow[4]}
            arrows.add((arrow[1], "Requires" if arrow[2] else "Wants", arrow[4]))
        else:
            names.add(alone[1])
    return names, arrows


class AppContract(unittest.TestCase):
    def test_there_is_at_least_one_application(self) -> None:
        self.assertIn("firefly", application_roles())

    def test_every_application_declares_a_complete_contract(self) -> None:
        for role in application_roles():
            with self.subTest(role=role):
                defaults = yaml.safe_load((REPO / "roles" / role / "defaults/main.yml").read_text())
                contract = defaults.get(f"{role}_contract")
                self.assertIsInstance(contract, dict, f"{role}_contract is missing in its defaults")
                self.assertEqual(set(contract), {"database", "providers", "egress"})
                self.assertIn(contract["database"], ("none", "postgres"))
                self.assertIsInstance(contract["providers"], list)
                self.assertLessEqual(set(contract["providers"]), PROVIDERS)
                self.assertIsInstance(contract["egress"], bool)
                if contract["database"] == "postgres":
                    self.assertIn("postgres", contract["providers"], "its own database needs the provider postgres")

    def test_the_units_agree_with_the_contract(self) -> None:
        for role in application_roles():
            with self.subTest(role=role):
                contract = yaml.safe_load((REPO / "roles" / role / "defaults/main.yml").read_text())[f"{role}_contract"]
                lines = network_lines(role)
                self.assertTrue(lines, "a container without Network= gets Podman's default network, with a way out")
                if contract["providers"]:
                    self.assertTrue([line for line in lines if line.endswith(".network")],
                                    "an application with providers joins a network with each")
                if not contract["egress"]:
                    for line in lines:
                        self.assertTrue(line == "none" or line.endswith(".network"),
                                        f"Network={line} is not none or a .network unit")
                    for network in sorted((REPO / "roles" / role / "templates").glob("*.network.j2")):
                        self.assertIn("Internal=true", network.read_text(),
                                      f"{network.name}: without egress every network is internal")

    def test_every_application_joins_the_networks_of_its_pairs(self) -> None:
        # connects_to works between any two instances (docs/NETWORK.md): an application
        # that did not join them would leave a pair without its network on one side.
        for role in application_roles():
            with self.subTest(role=role):
                defaults = (REPO / "roles" / role / "defaults/main.yml").read_text()
                self.assertIn(f"{role}_pair_networks:", defaults)
                self.assertIn(f"{role}_pair_units:", defaults)
                self.assertIn("pairs_of(", defaults)
                containers = "".join(t.read_text() for t in (REPO / "roles" / role / "templates").glob("*.container.j2"))
                self.assertIn(f"{role}_pair_networks", containers)

    def test_every_application_is_in_the_table_of_the_common_page(self) -> None:
        page = (REPO / "docs/services/README.md").read_text()
        for role in application_roles():
            with self.subTest(role=role):
                self.assertTrue(re.search(rf"(?m)^\| .*`{role}`.*\|", page),
                                f"{role} has no row in the table of docs/services/README.md, section 9")


    def test_every_application_is_in_the_list_of_applications(self) -> None:
        shorts = yaml.safe_load((REPO / "playbooks/group_vars/all/apps.yml").read_text())["infra_apps"]
        for role in application_roles():
            with self.subTest(role=role):
                defaults = yaml.safe_load((REPO / "roles" / role / "defaults/main.yml").read_text())
                self.assertEqual(shorts.get(role), defaults[f"{role}_short"],
                                 f"{role} is missing in infra_apps (playbooks/group_vars/all/apps.yml): its instances would be "
                                 "reported as undeclared and nothing could connect to them")


    def test_each_application_starts_what_its_contract_says(self) -> None:
        for role in application_roles():
            with self.subTest(role=role):
                contract = yaml.safe_load((REPO / "roles" / role / "defaults/main.yml").read_text())[f"{role}_contract"]
                wanted = {shorts()[provider]: "Requires" if contract["database"] == provider else "Wants"
                          for provider in contract["providers"]}
                for path in sorted((REPO / "roles" / role / "templates").glob("*.container.j2")):
                    unit = path.read_text()
                    found = needs(role, unit)
                    self.assertEqual({short: kind for short, (kind, _) in found.items()}, wanted,
                                     f"{path.name}: Requires= for its own database, Wants= for any other of its providers (R74)")
                    for short, (kind, variable) in found.items():
                        self.assertIn(f"\nAfter={{{{ {variable} }}}}.service\n", unit)
                        if kind == "Requires":
                            self.assertTrue(waits_for(unit, variable), f"{path.name} does not wait for {short} (SPEC 4.3)")

    def test_a_task_shows_that_what_it_needs_is_down(self) -> None:
        # With Requires= it would not even run, and it would look stopped without error (R74).
        tasks = tasks_of_the_platform()
        self.assertIn("firefly-cron.service.j2", [path.name for _, path in tasks])
        for role, path in tasks:
            with self.subTest(task=path.name):
                unit = path.read_text()
                for short, (kind, variable) in needs(role, unit).items():
                    self.assertEqual(kind, "Wants")
                    self.assertIn(f"\nAfter={{{{ {variable} }}}}.service\n", unit)
                    self.assertTrue(waits_for(unit, variable) or waits_in_its_script(role, unit),
                                    f"it does not wait for {short} (SPEC 4.3)")

    def test_a_script_without_the_wait_is_noticed(self) -> None:
        script = (REPO / "roles/backup/files/backup-prepare.sh").read_text()
        unit = (REPO / "roles/backup/templates/backup.container.j2").read_text()
        self.assertTrue(waits_in_its_script("backup", unit))
        self.assertTrue(script_waits(script))
        without = re.sub(r"^[ \t]*until podman healthcheck.*$", "", script, flags=re.M)
        self.assertNotEqual(without, script)
        self.assertFalse(script_waits(without))
        self.assertFalse(script_waits(re.sub(r"^([ \t]*)(until podman healthcheck)", r"\1# \2", script, flags=re.M)))
        # A unit that runs no script has to wait by itself, as the tasks of Firefly.
        self.assertFalse(waits_in_its_script("backup", re.sub(r"^ExecStartPre=.*$", "", unit, flags=re.M)))
        cron = (REPO / "roles/firefly/templates/firefly-cron.service.j2").read_text()
        self.assertFalse(waits_in_its_script("firefly", cron))

    def test_a_task_says_in_which_container_it_works(self) -> None:
        # From what a task declares, an apply knows that it would cut it (roles/quadlet_deploy).
        for role, path in tasks_of_the_platform():
            with self.subTest(task=path.name):
                self.assertEqual(works_without_saying_it(role, path.read_text()), [], "write its Wants= and After= (R74)")
        # And one that did not say it would be noticed, in its unit and in its script.
        for role, name in (("firefly", "firefly-cron.service.j2"), ("backup", "backup.container.j2")):
            unit = re.sub(r"^Wants=.*$", "", (REPO / "roles" / role / "templates" / name).read_text(), flags=re.M)
            self.assertNotEqual(works_without_saying_it(role, unit), [])

    def test_the_graph_of_the_page_is_the_real_one(self) -> None:
        # Every application, also the ones that need nobody, and every task that needs something:
        # ff_cron is the task firefly-cron.
        names, arrows = set(shorts().values()), set()
        for role in application_roles():
            for path in (REPO / "roles" / role / "templates").glob("*.container.j2"):
                arrows |= {(shorts()[role], kind, short) for short, (kind, _) in needs(role, path.read_text()).items()}
        for role, path in tasks_of_the_platform():
            found = needs(role, path.read_text())
            if found:
                task = path.name.split(".")[0].replace(role, shorts().get(role, role), 1).replace("-", "_")
                names.add(task)
                arrows |= {(task, kind, short) for short, (kind, _) in found.items()}
        self.assertEqual(graph(), (names, arrows), "write it by hand in docs/START_MODE.md: its graph is not what the units say")

    def test_nobody_else_needs_anything(self) -> None:
        # The graph shows the applications and their tasks. Any other container that needed one would be
        # an arrow that nobody sees: PostgreSQL, the observability, the server of the copies…
        seen = {path for _, path in tasks_of_the_platform()}
        seen |= {path for role in application_roles() for path in (REPO / "roles" / role / "templates").glob("*.container.j2")}
        others = [path for kind in ("container", "service") for path in sorted((REPO / "roles").glob(f"*/templates/*.{kind}.j2"))
                  if path not in seen]
        self.assertIn("pg.container.j2", [path.name for path in others])
        for path in others:
            with self.subTest(unit=path.name):
                self.assertEqual(needs(path.parts[-3], path.read_text()), {}, "add it to the graph of docs/START_MODE.md (R74)")

    def test_only_pgadmin_administers_postgres(self) -> None:
        # R37: the superuser over TCP, only from the network of pgAdmin. A fixed exception,
        # not something any application can ask for.
        apps = yaml.safe_load((REPO / "playbooks/group_vars/all/apps.yml").read_text())
        self.assertEqual(apps["infra_postgres_admins"], ["pgadmin"])


if __name__ == "__main__":
    unittest.main()
