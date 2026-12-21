"""Tests of the `merge_gate.status_check` opt-out read by .github/workflows/merge-gate.yml (#299).

jq's `//` treats `false` as missing, so `.merge_gate.status_check // true` ignored an explicit `false`. The jq
expression is extracted from the workflow and run on configs; the same `//`-on-a-boolean pattern is searched for.
"""
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "merge-gate.yml"


def expression():
    m = re.search(r"""\$\(jq -r '([^']*status_check[^']*)' "\$CONFIG"\)""", WORKFLOW.read_text())
    assert m, "status_check expression not found in merge-gate.yml"
    return m.group(1)


@unittest.skipUnless(shutil.which("jq"), "jq not installed")
class StatusCheckOptOutTest(unittest.TestCase):
    def read(self, config):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.json"
            path.write_text(json.dumps(config))
            return subprocess.run(["jq", "-r", expression(), str(path)], capture_output=True, text=True, check=True).stdout.strip()

    def test_false_switches_the_status_off(self):
        self.assertEqual(self.read({"merge_gate": {"status_check": False}}), "false")

    def test_missing_key_keeps_the_status_on(self):
        for config in ({}, {"merge_gate": {}}, {"merge_gate": {"other": 1}}):
            self.assertEqual(self.read(config), "true", config)

    def test_true_keeps_the_status_on(self):
        self.assertEqual(self.read({"merge_gate": {"status_check": True}}), "true")

    def test_no_boolean_config_key_is_read_with_a_defaulting_true(self):
        # `x // true` turns an explicit false into true; the workflows must not use it.
        for path in (ROOT / ".github" / "workflows", ROOT / "templates" / ".github" / "workflows"):
            for f in path.glob("*.yml"):
                self.assertNotRegex(f.read_text(), r"//\s*true\b", f.name)


if __name__ == "__main__":
    unittest.main()
