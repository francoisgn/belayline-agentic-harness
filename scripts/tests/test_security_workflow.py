"""Tests of the Trivy step of .github/workflows/security.yml (#229: `trivy-ignorefile`).

The `run:` block of the step is extracted from the workflow and run the way GitHub runs a step without `shell:`
(`bash -e {0}`), in a fake checkout, with a stub `docker` on the PATH that records its arguments (no network):
- the input exists and defaults to empty; it reaches the script through `env:`, never interpolated in `run:`;
- input empty: Trivy gets no `--ignorefile` (behaviour unchanged);
- input set to a file of the repository: Trivy gets `--ignorefile /src/<path>` (the repository is mounted at /src);
- a missing file or a path that leaves the repository fails the step before Trivy runs (Trivy skips a missing
  ignore file without a word: the job would stay red, or a path typed wrong would look accepted).
"""
import os
import pathlib
import re
import shutil
import stat
import subprocess
import tempfile
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "security.yml"
STEP = "SCA · Trivy (dependencies)"
BASH = shutil.which("bash")

DOCKER = """#!/bin/bash
printf '%s\\n' "$@" > "$STUB_LOG"
exit "${STUB_STATUS:-0}"
"""


def step_text(name=STEP):
    text = WORKFLOW.read_text(encoding="utf-8")
    m = re.search(r"^      - name: %s\n(.*?)(?=^      - |\Z)" % re.escape(name), text, re.S | re.M)
    assert m, name
    return m.group(1)


def step_script(name=STEP):
    run = re.search(r"^        run: \|\n((?:          .*\n|\n)+)", step_text(name), re.M)
    assert run, name
    return textwrap.dedent(run.group(1))


class InputTest(unittest.TestCase):
    def test_input_is_a_string_that_defaults_to_empty(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        m = re.search(r"^      trivy-ignorefile:\n((?:        .*\n)+)", text, re.M)
        self.assertTrue(m, "input trivy-ignorefile not declared")
        self.assertRegex(m.group(1), r"(?m)^        type: string$")
        self.assertRegex(m.group(1), r'(?m)^        default: ""$')

    def test_input_goes_through_env_not_into_the_script(self):
        self.assertRegex(step_text(), r"(?m)^          IGNOREFILE: \$\{\{ inputs\.trivy-ignorefile \}\}$")
        self.assertNotIn("${{", step_script())


@unittest.skipUnless(BASH, "bash not found")
class TrivyStepTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        docker = self.bin / "docker"
        docker.write_text(DOCKER)
        docker.chmod(docker.stat().st_mode | stat.S_IEXEC)
        self.work = self.tmp / "work"
        (self.work / "security").mkdir(parents=True)
        (self.work / "security" / "trivyignore").write_text("# accepted until tar 8\nCVE-2026-0001 exp:2027-03-01\n")
        (self.tmp / "outside").write_text("CVE-2026-0002\n")
        self.log = self.tmp / "docker.args"

    def run_step(self, ignorefile=None, **env):
        e = dict(os.environ, PATH="%s:%s" % (self.bin, os.environ["PATH"]), STUB_LOG=str(self.log),
                 SEVERITY="HIGH,CRITICAL", UNFIXED="true")
        e.pop("IGNOREFILE", None)
        if ignorefile is not None:
            e["IGNOREFILE"] = ignorefile
        e.update(env)
        script = self.tmp / "step.sh"
        script.write_text(step_script())
        # As GitHub runs a step with no `shell:`: bash -e {0}.
        return subprocess.run([BASH, "-e", str(script)], cwd=self.work, env=e, capture_output=True, text=True)

    def args(self):
        return self.log.read_text().splitlines() if self.log.exists() else None

    def test_empty_input_leaves_the_trivy_call_unchanged(self):
        expected = ["run", "--rm", "-v", "%s:/src" % os.path.realpath(self.work), "aquasec/trivy:0.62.1", "fs", "/src",
                    "--scanners", "vuln", "--severity", "HIGH,CRITICAL", "--exit-code", "1", "--no-progress",
                    "--ignore-unfixed"]
        for value in (None, ""):
            with self.subTest(ignorefile=value):
                self.log.unlink(missing_ok=True)
                r = self.run_step(value)
                self.assertEqual(r.returncode, 0, r.stderr)
                got = self.args()
                got[3] = "%s:/src" % os.path.realpath(got[3][:-len(":/src")])
                self.assertEqual(got, expected)

    def test_empty_input_without_ignore_unfixed(self):
        r = self.run_step("", UNFIXED="false")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("--ignorefile", self.args())
        self.assertNotIn("--ignore-unfixed", self.args())

    def test_set_input_passes_the_file_under_the_mount(self):
        r = self.run_step("security/trivyignore")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = self.args()
        self.assertIn("--ignorefile", got)
        self.assertEqual(got[got.index("--ignorefile") + 1], "/src/security/trivyignore")
        self.assertIn("--ignore-unfixed", got)

    def test_leading_dot_slash_is_accepted(self):
        r = self.run_step("./security/trivyignore")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = self.args()
        self.assertEqual(got[got.index("--ignorefile") + 1], "/src/./security/trivyignore")

    def test_trivy_findings_still_fail_the_step(self):
        r = self.run_step("security/trivyignore", STUB_STATUS="1")
        self.assertEqual(r.returncode, 1)

    def test_missing_file_fails_before_trivy_runs(self):
        r = self.run_step("security/typo")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("::error::", r.stdout)
        self.assertIn("security/typo", r.stdout)
        self.assertIsNone(self.args(), "Trivy ran although the ignore file is missing")

    def test_directory_is_not_a_file(self):
        r = self.run_step("security")
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNone(self.args())

    def test_path_outside_the_repository_is_refused(self):
        for value in (str(self.tmp / "outside"), "../outside", "security/../../outside", ".."):
            with self.subTest(ignorefile=value):
                r = self.run_step(value)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("::error::", r.stdout)
                self.assertIsNone(self.args(), "Trivy ran with a path outside the repository")


if __name__ == "__main__":
    unittest.main()
