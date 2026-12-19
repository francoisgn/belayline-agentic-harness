"""Tests of the `require-token` input of .github/workflows/repo-settings.yml (#285): `require-token` is the documented
name, `require_token` a deprecated alias; either set to false turns the missing token into a warning. The run block is
extracted and run with a stub `python3` that prints its arguments."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import textwrap
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "repo-settings.yml"
BASH = shutil.which("bash")


def load():
    # PyYAML reads the key `on` as True
    return yaml.safe_load(WORKFLOW.read_text())


class InputTests(unittest.TestCase):
    def test_both_inputs_are_declared_booleans_defaulting_to_true(self):
        inputs = load()[True]["workflow_call"]["inputs"]
        for name in ("require-token", "require_token"):
            self.assertEqual(inputs[name]["type"], "boolean", name)
            self.assertIs(inputs[name]["default"], True, name)
        self.assertIn("deprecated", inputs["require_token"]["description"].lower())

    def test_template_and_docs_name_the_kebab_case_input(self):
        for rel in ("templates/.github/workflows/harness.yml", "docs/ADOPTION.md"):
            text = (ROOT / rel).read_text()
            self.assertIn("require-token: false", text, rel)


class AliasLogicTests(unittest.TestCase):
    def effective(self, new, old):
        step = next(s for s in load()["jobs"]["settings"]["steps"] if "REQUIRE_TOKEN" in s.get("env", {}))
        run, env = step["run"], step["env"]
        self.assertEqual(env["REQUIRE_TOKEN"], "${{ inputs.require-token }}")
        self.assertEqual(env["REQUIRE_TOKEN_DEPRECATED"], "${{ inputs.require_token }}")
        with tempfile.TemporaryDirectory() as d:
            stub = pathlib.Path(d, "python3")
            stub.write_text('#!/bin/sh\necho "ARGS: $*"\n')
            stub.chmod(0o755)
            e = {"PATH": d + os.pathsep + os.environ["PATH"], "GITHUB_REPOSITORY": "o/r", "APPLY": "false",
                 "FILE": "f.json", "SCRIPT": "s.py", "REQUIRE_TOKEN": new, "REQUIRE_TOKEN_DEPRECATED": old}
            r = subprocess.run([BASH, "-e", "-c", textwrap.dedent(run)], env=e, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.split("--require-token ")[1].split()[0]

    def test_default_is_true(self):
        self.assertEqual(self.effective("true", "true"), "true")

    def test_either_false_is_effective(self):
        self.assertEqual(self.effective("false", "true"), "false")
        self.assertEqual(self.effective("true", "false"), "false")
        self.assertEqual(self.effective("false", "false"), "false")


if __name__ == "__main__":
    unittest.main()
