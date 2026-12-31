"""quadlet_deploy pulls the images before it writes any unit.

A pull that fails (no space left on the device) must leave the machine as it was. With the
units already written, the next apply sees no change in them, restarts nothing and ends well
with the old image still running (found in DEV on 2026-12-25).
"""
import unittest
from pathlib import Path

import yaml

INSTALL = Path(__file__).resolve().parents[2] / "roles/quadlet_deploy/tasks/install.yml"


class PullBeforeInstall(unittest.TestCase):
    def test_images_are_pulled_before_the_units_are_written(self):
        names = [task["name"] for task in yaml.safe_load(INSTALL.read_text(encoding="utf-8"))]
        self.assertLess(names.index("Pull the missing images"), names.index("Install the units"))


class StartAgainOnceHealthy(unittest.TestCase):
    def test_what_stopped_with_a_network_waits_for_the_healthcheck(self):
        # Before it, an application would start against something that may not be healthy (D11).
        names = [task["name"] for task in yaml.safe_load(INSTALL.read_text(encoding="utf-8"))]
        self.assertLess(names.index("Wait for the healthcheck"),
                        names.index("Start again the services that stopped with a network"))


if __name__ == "__main__":
    unittest.main()
