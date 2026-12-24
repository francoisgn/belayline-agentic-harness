"""Tests of .github/workflows/security.yml: the Trivy step (#229: `trivy-ignorefile`) and how Semgrep and Trivy are
fetched (#270: no anonymous Docker Hub pull, pinned and verified, a failed fetch is a red job).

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
SEMGREP_STEP = "SAST · Semgrep CE"
TRIVY_IMAGE_RE = r"ghcr\.io/aquasecurity/trivy:0\.62\.1@sha256:[0-9a-f]{64}"
BASH = shutil.which("bash")

DOCKER = """#!/bin/bash
if [ "$1" = pull ]; then exit "${STUB_PULL_STATUS:-0}"; fi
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
        image = re.search(TRIVY_IMAGE_RE, step_script()).group(0)
        expected = ["run", "--rm", "-v", "%s:/src" % os.path.realpath(self.work), image, "fs", "/src",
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

    def test_image_that_cannot_be_pulled_is_an_error_and_nothing_runs(self):
        r = self.run_step("", STUB_PULL_STATUS="1")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("::error::", r.stdout)
        self.assertIn("nothing was scanned", r.stdout)
        self.assertIsNone(self.args(), "Trivy ran although its image was not pulled")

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


class NoDockerHubTest(unittest.TestCase):
    def test_every_image_of_the_reusable_workflows_names_its_registry(self):
        # An image without a registry host comes from Docker Hub, whose anonymous pulls answer 429 on GitHub runners.
        for path in sorted(WORKFLOW.parent.glob("*.yml")):
            text = path.read_text(encoding="utf-8")
            if "workflow_call:" not in text:
                continue
            code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
            for ref in re.findall(r"(?<![\w./-])([\w.-]+(?:/[\w.-]+)+):v?\d+\.\d+", code):
                with self.subTest(workflow=path.name, image=ref):
                    self.assertIn(".", ref.split("/")[0], "pulled from Docker Hub")


def requirements():
    m = re.search(r"<<'REQUIREMENTS'\n(.*?)\nREQUIREMENTS\n", step_script(SEMGREP_STEP), re.S)
    assert m, "no requirements lock in the Semgrep step"
    return m.group(1).splitlines()


class SemgrepLockTest(unittest.TestCase):
    def test_every_package_is_pinned_with_a_sha256(self):
        lines = requirements()
        for line in lines:
            with self.subTest(line=line):
                self.assertRegex(line, r"^[a-z0-9-]+==[0-9a-z.]+ --hash=sha256:[0-9a-f]{64}$")
        self.assertTrue([l for l in lines if l.startswith("semgrep==1.122.0 ")])
        self.assertTrue([l for l in lines if l.startswith("setuptools==")], "needed to build an sdist, pinned too")

    def test_inputs_go_through_env_not_into_the_script(self):
        self.assertNotIn("${{", step_script(SEMGREP_STEP))

    def test_the_lock_source_is_cited(self):
        self.assertIn("https://pypi.org/project/semgrep/1.122.0/", WORKFLOW.read_text(encoding="utf-8"))


FAKE_PYTHON = """#!/bin/bash
# `python -I -m venv DIR`: a venv whose python records pip calls and whose semgrep records its arguments.
dir="${@: -1}"
mkdir -p "$dir/bin"
cat > "$dir/bin/python" <<'PY'
#!/bin/bash
printf '%s\\n' "$*" >> "$PIP_LOG"
exit "${PIP_STATUS:-0}"
PY
cat > "$dir/bin/semgrep" <<'SG'
#!/bin/bash
printf '%s\\n' "$@" > "$STUB_LOG"
exit "${STUB_STATUS:-0}"
SG
chmod +x "$dir/bin/python" "$dir/bin/semgrep"
"""


@unittest.skipUnless(BASH, "bash not found")
class SemgrepStepTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.python = self.tmp / "python3.12"
        self.python.write_text(FAKE_PYTHON)
        self.python.chmod(0o755)
        (self.tmp / "work").mkdir()
        (self.tmp / "runner").mkdir()
        self.log = self.tmp / "semgrep.args"
        self.pip = self.tmp / "pip.log"

    def run_step(self, **env):
        e = dict(os.environ, CONFIGS="p/default p/secrets", PYTHON=str(self.python),
                 RUNNER_TEMP=str(self.tmp / "runner"), STUB_LOG=str(self.log), PIP_LOG=str(self.pip))
        e.update(env)
        script = self.tmp / "step.sh"
        script.write_text(step_script(SEMGREP_STEP))
        return subprocess.run([BASH, "-e", str(script)], cwd=self.tmp / "work", env=e, capture_output=True, text=True)

    def test_scan_arguments_are_unchanged_and_every_install_checks_hashes(self):
        r = self.run_step()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log.read_text().splitlines(),
                         ["scan", "--config", "p/default", "--config", "p/secrets", "--error", "--metrics=off",
                          "--disable-version-check"])
        calls = self.pip.read_text().splitlines()
        self.assertTrue(calls)
        for call in calls:
            self.assertIn("--require-hashes", call)
            self.assertIn("--no-deps", call)
            self.assertTrue(call.startswith("-I -m pip "), "run from the checkout: isolated mode")
        self.assertEqual(list((self.tmp / "work").iterdir()), [], "nothing written into the scanned checkout")

    def test_findings_still_fail_the_step(self):
        self.assertEqual(self.run_step(STUB_STATUS="1").returncode, 1)

    def test_failed_download_or_checksum_is_an_error_and_nothing_is_scanned(self):
        r = self.run_step(PIP_STATUS="1")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("::error::", r.stdout)
        self.assertIn("nothing was scanned", r.stdout)
        self.assertFalse(self.log.exists())

    def test_no_python_is_an_error(self):
        r = self.run_step(PYTHON="")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("::error::", r.stdout)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
