"""Tests of .github/workflows/merge-gate.yml (#299): the `merge_gate.status_check` opt-out and the status scope.

The `Run the gate` script is extracted from the workflow and run under bash with a stub `gh` and a stub gate script:
a comment on a PR that the gate does not cover (a promotion PR) must not set a red `merge-gate` status there.

jq's `//` treats `false` as missing, so `.merge_gate.status_check // true` ignored an explicit `false`. The jq
expression is extracted from the workflow and run on configs; the same `//`-on-a-boolean pattern is searched for.
"""
import json
import os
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


def run_script():
    """The body of the `run: |` block of the `Run the gate` step, dedented."""
    lines = WORKFLOW.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "run: |")
    indent = len(lines[start]) - len(lines[start].lstrip()) + 2
    return "\n".join(line[indent:] for line in lines[start + 1:])


HEAD = "0123456789abcdef0123456789abcdef01234567"
# `gh api` stub: the PR's base and head, the statuses of the head, and a log of every POSTed status.
GH = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
path = args[1]
jq = args[args.index("--jq") + 1] if "--jq" in args else None
if "-f" in args:
    fields = dict(args[i + 1].split("=", 1) for i, a in enumerate(args) if a == "-f")
    with open(os.environ["GH_LOG"], "a") as log:
        log.write(json.dumps(dict(fields, path=path)) + "\\n")
    sys.exit(0)
if "/pulls/12" in path:
    data = os.environ.get("GH_PULL")
elif "/statuses" in path:
    data = os.environ.get("GH_STATUSES")
else:
    data = "[]"
if not data:
    sys.stderr.write("HTTP 503\\n")
    sys.exit(1)
import subprocess
if jq:
    sys.exit(subprocess.run(["jq", "-r", jq], input=data, text=True).returncode)
print(data)
"""


@unittest.skipUnless(shutil.which("jq") and shutil.which("bash"), "jq or bash not installed")
class StatusScopeTest(unittest.TestCase):
    def run_gate(self, base, head, rc=1, statuses=(), config=None, pull=True, event_ref=""):
        """The statuses POSTed by the step for PR #12 (base <- head), the gate script answering `rc`."""
        if config is None:
            config = {"integration_branch": "develop"}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "gh").write_text(GH)
            (tmp / "gh").chmod(0o755)
            (tmp / "config.json").write_text(json.dumps(config))
            (tmp / "gate.py").write_text(f"import sys\nprint('Merge gate of o/r#12, head {HEAD}')\n"
                                         f"print('warning   cycle 4')\nprint('the answer')\nsys.exit({rc})\n")
            env = dict(os.environ, PATH=f"{tmp}:{os.environ['PATH']}", PR="12", MERGED="false", RUN_URL="u",
                       SCRIPT=str(tmp / "gate.py"), CONFIG=str(tmp / "config.json"), GITHUB_REPOSITORY="o/r",
                       DEFAULT_BRANCH="main", INPUT_REF=event_ref, GITHUB_STEP_SUMMARY=str(tmp / "summary"),
                       GH_LOG=str(tmp / "log"), GH_STATUSES="" if statuses is None else json.dumps(list(statuses)),
                       GH_PULL=json.dumps({"base": {"ref": base}, "head": {"ref": head}}) if pull else "")
            (tmp / "step.sh").write_text(run_script())
            done = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", str(tmp / "step.sh")], cwd=tmp,
                                  env=env, capture_output=True, text=True, timeout=30, check=False)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.output = done.stdout
            log = tmp / "log"
            return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def states(self, *args, **kwargs):
        return [s["state"] for s in self.run_gate(*args, **kwargs)]

    def test_promotion_pr_gets_no_status_when_the_gate_does_not_pass(self):
        for rc in (1, 2, 3):
            self.assertEqual(self.states("beta", "develop", rc=rc), [], rc)

    def test_an_out_of_scope_pending_says_how_to_unblock(self):   # #331
        statuses = [{"context": "merge-gate", "state": "success"}]
        posted = self.run_gate("beta", "develop", statuses=statuses)
        self.assertEqual(posted[0]["description"], "base beta is out of scope: needs a green gate or /merge-override")

    def test_a_config_that_cannot_be_read_counts_as_in_scope(self):   # #331: both `|| base=""`
        self.assertEqual(self.states("beta", "develop", config=[]), ["failure"])

    def test_the_step_is_given_the_ref_input_and_the_default_branch(self):   # #331: the tests set them themselves
        text = WORKFLOW.read_text()
        self.assertIn("\n          INPUT_REF: ${{ inputs.ref }}\n", text)
        self.assertIn("\n          DEFAULT_BRANCH: ${{ github.event.repository.default_branch }}\n", text)

    def test_promotion_pr_still_gets_a_real_green(self):
        self.assertEqual(self.states("beta", "develop", rc=0), ["success"])

    def test_promotion_pr_earlier_status_is_overwritten_without_red(self):
        for earlier in ("success", "failure", "error", "pending"):
            statuses = [{"context": "merge-gate", "state": earlier}]
            self.assertEqual(self.states("beta", "develop", statuses=statuses), ["pending"], earlier)
        self.assertEqual(self.states("beta", "develop", statuses=[{"context": "other", "state": "success"}]), [])

    def test_unreadable_statuses_overwrite_rather_than_keep_a_green(self):
        self.assertEqual(self.states("beta", "develop", statuses=None), ["pending"])

    def test_pr_to_the_integration_branch_is_judged(self):
        self.assertEqual(self.states("develop", "feat/x"), ["failure"])
        self.assertEqual(self.states("develop", "feat/x", rc=0), ["success"])

    def test_a_warning_of_the_gate_is_an_annotation_and_leaves_the_status_alone(self):   # #325
        self.assertEqual(self.states("develop", "feat/x", rc=0), ["success"])
        self.assertIn("\n::warning::cycle 4\n", self.output)

    def test_hotfix_pr_to_the_production_branch_is_judged(self):
        self.assertEqual(self.states("master", "hotfix/crash"), ["failure"])

    def test_batch_slice_is_judged_only_with_batches_on(self):
        on = {"integration_branch": "develop", "batches": {"enabled": True}}
        self.assertEqual(self.states("batch/k", "feat/x", config=on), ["failure"])
        self.assertEqual(self.states("batch/k", "feat/x"), [])

    def test_without_integration_branch_the_ref_input_then_the_default_branch(self):
        self.assertEqual(self.states("main", "feat/x", config={}), ["failure"])
        self.assertEqual(self.states("develop", "feat/x", config={}, event_ref="develop"), ["failure"])
        self.assertEqual(self.states("main", "feat/x", config={}, event_ref="develop"), [])

    def test_unreadable_base_keeps_the_gate_answer_and_never_invents_a_green(self):
        self.assertEqual(self.states("beta", "develop", pull=False), ["failure"])
        self.assertEqual(self.states("beta", "develop", pull=False, rc=2), ["error"])


if __name__ == "__main__":
    unittest.main()
