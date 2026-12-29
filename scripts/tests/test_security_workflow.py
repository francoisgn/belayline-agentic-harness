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
import sys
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
    def test_the_lock_is_in_the_order_the_documented_command_prints(self):
        # the comment's own `| sort` command, on the lock shuffled: a bump must show only real changes (#354)
        m = re.search(r"(?m)^\s*#.*\| (LC_ALL=C sort[^\n]*)$", WORKFLOW.read_text(encoding="utf-8"))
        self.assertTrue(m, "no sort command in the comment")
        lines = requirements()
        out = subprocess.run([BASH, "-c", m.group(1)], input="\n".join(reversed(lines)) + "\n",
                             capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(out, lines)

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

    def test_the_trivy_advisory_is_cited(self):
        self.assertIn("https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23",
                      WORKFLOW.read_text(encoding="utf-8"))


FAKE_PYTHON = """#!/bin/bash
# The interpreter check (`-I -c CODE`) runs CODE under the version in FAKE_VERSION. `-I -m venv DIR` makes a venv whose
# python records each pip call (and the requirements file it reads) and whose semgrep records its arguments.
printf '%s %s\\n' "$0" "$*" >> "$PY_LOG"
if [ "$2" = -c ]; then
  exec "$REAL_PYTHON" -I -c "import sys; sys.version_info = ($FAKE_VERSION, 0); exec(sys.argv[1])" "$3"
fi
dir="${@: -1}"
mkdir -p "$dir/bin"
cat > "$dir/bin/python" <<'PY'
#!/bin/bash
printf '%s\\n' "$*" >> "$PIP_LOG"
for last; do :; done
cat "$last" >> "$PIP_LOG.files.$(wc -l < "$PIP_LOG")"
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
        for name in ("work", "runner", "tools", "path"):
            (self.tmp / name).mkdir()
        # A closed PATH: the machine's own python3.12 must not be found.
        for tool in ("bash", "cat", "chmod", "grep", "mkdir", "sort", "wc"):
            os.symlink(shutil.which(tool), self.tmp / "path" / tool)
        self.python = self.cached("3.12.16")
        self.log = self.tmp / "semgrep.args"
        self.pip = self.tmp / "pip.log"
        self.py = self.tmp / "python.log"

    def fake(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(FAKE_PYTHON)
        path.chmod(0o755)
        return path

    def cached(self, version):
        return self.fake(self.tmp / "tools" / "Python" / version / "x64" / "bin" / "python3.12")

    def run_step(self, **env):
        e = dict(os.environ, CONFIGS="p/default p/secrets", RUNNER_TOOL_CACHE=str(self.tmp / "tools"),
                 RUNNER_TEMP=str(self.tmp / "runner"), STUB_LOG=str(self.log), PIP_LOG=str(self.pip),
                 PY_LOG=str(self.py), REAL_PYTHON=sys.executable, FAKE_VERSION="3, 12", PATH=str(self.tmp / "path"))
        e.update(env)
        script = self.tmp / "step.sh"
        script.write_text(step_script(SEMGREP_STEP))
        return subprocess.run([BASH, "-e", str(script)], cwd=self.tmp / "work", env=e, capture_output=True, text=True)

    def interpreters(self):
        return [line.split()[0] for line in self.py.read_text().splitlines() if " -m venv " in line]

    def assert_nothing_scanned(self, r):
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("::error::", r.stdout)
        self.assertIn("nothing was scanned", r.stdout)
        self.assertFalse(self.log.exists())

    def test_scan_arguments_are_unchanged_and_every_install_checks_hashes(self):
        r = self.run_step()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log.read_text().splitlines(),
                         ["scan", "--config", "p/default", "--config", "p/secrets", "--error", "--metrics=off",
                          "--disable-version-check"])
        calls = self.pip.read_text().splitlines()
        self.assertEqual(len(calls), 2)
        for call in calls:
            self.assertIn("--require-hashes", call)
            self.assertIn("--no-deps", call)
            self.assertTrue(call.startswith("-I -m pip "), "run from the checkout: isolated mode")
        self.assertEqual(list((self.tmp / "work").iterdir()), [], "nothing written into the scanned checkout")

    def test_the_interpreter_is_always_isolated_from_the_checkout(self):
        self.assertEqual(self.run_step().returncode, 0)
        for line in self.py.read_text().splitlines():
            self.assertEqual(line.split()[1], "-I", line)

    def test_the_build_tool_is_the_pinned_one(self):
        self.assertEqual(self.run_step().returncode, 0)
        first, second = self.pip.read_text().splitlines()
        build = (self.tmp / "pip.log.files.1").read_text().splitlines()
        self.assertEqual(len(build), 1)
        self.assertTrue(build[0].startswith("setuptools=="), build)
        self.assertNotIn("--no-build-isolation", first)
        self.assertIn("--no-build-isolation", second, "an isolated build fetches unpinned build tools")

    def test_old_container_paths_of_local_rules_still_work(self):
        r = self.run_step(CONFIGS="/src/rules /src /src/ /src/a/b.yml rules ./rules p/default /srcery/x")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log.read_text().splitlines()[2:-3:2],
                         ["./rules", ".", "./", "./a/b.yml", "rules", "./rules", "p/default", "/srcery/x"])

    def test_findings_still_fail_the_step(self):
        self.assertEqual(self.run_step(STUB_STATUS="1").returncode, 1)

    def test_failed_download_or_checksum_is_an_error_and_nothing_is_scanned(self):
        self.assert_nothing_scanned(self.run_step(PIP_STATUS="1"))

    def test_the_newest_python_312_of_the_tool_cache_is_used(self):
        shutil.rmtree(self.tmp / "tools" / "Python")
        self.cached("3.12.2")
        newest = self.cached("3.12.9")  # after 3.12.2 in the order of the shell's glob
        self.fake(self.tmp / "path" / "python3.12")
        self.assertEqual(self.run_step().returncode, 0)
        self.assertEqual(self.interpreters(), [str(newest)])

    def test_python312_on_the_path_when_the_tool_cache_has_none(self):
        on_path = self.fake(self.tmp / "path" / "python3.12")
        for cache in (str(self.tmp / "empty"), ""):
            with self.subTest(cache=cache):
                self.py.unlink(missing_ok=True)
                self.pip.unlink(missing_ok=True)
                r = self.run_step(RUNNER_TOOL_CACHE=cache)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.interpreters(), [str(on_path)])

    def test_no_python_is_an_error(self):
        self.assert_nothing_scanned(self.run_step(RUNNER_TOOL_CACHE=str(self.tmp / "empty")))

    def test_another_python_version_is_not_used(self):
        for version in ("3, 11", "3, 13"):
            with self.subTest(version=version):
                self.assert_nothing_scanned(self.run_step(FAKE_VERSION=version))

    def test_no_action_beyond_checkout(self):
        # An adopter that lists the allowed actions changes nothing to move to this release.
        uses = re.findall(r"(?m)^\s*(?:- )?uses:\s*([^@\s]+)@", WORKFLOW.read_text(encoding="utf-8"))
        self.assertEqual(uses, ["actions/checkout"])


if __name__ == "__main__":
    unittest.main()
