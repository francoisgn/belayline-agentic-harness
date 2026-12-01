"""Tests of the run scripts of templates/.github/workflows/harness-sync.yml (#160).

The `run:` block of the "Sync" and "Open the draft PR" steps is extracted from the template and run the way GitHub
runs a step without `shell:` (`bash -e {0}`), with stubs of `git`, `gh` and `harness-sync.sh` on the PATH (no network):
- sync status 0 and 3 reach the PR step (`status` output written); 2, a clone failure and a `tee` failure fail the step;
- a PR from the branch (open, closed, merged) is a no-op; a branch without PR gets its PR, with no new commit nor push;
- no branch and no PR: commit, push, PR.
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
WORKFLOW = ROOT / "templates" / ".github" / "workflows" / "harness-sync.yml"
BASH = shutil.which("bash")


def step_script(name):
    text = WORKFLOW.read_text()
    m = re.search(r"^      - name: %s\n(.*?)(?=^      - |\Z)" % re.escape(name), text, re.S | re.M)
    assert m, name
    run = re.search(r"^        run: \|\n((?:          .*\n|\n)+)", m.group(1), re.M)
    assert run, name
    return textwrap.dedent(run.group(1))


GIT = """#!/bin/bash
echo "git $*" >> "$STUB_LOG"
case "$1" in
  clone) [ -z "$STUB_CLONE_FAIL" ] || exit 128
         mkdir -p "${@: -1}/scripts"
         printf '#!/bin/bash\\necho sync-output\\nexit %s\\n' "${STUB_SYNC_STATUS:-0}" > "${@: -1}/scripts/harness-sync.sh"
         chmod +x "${@: -1}/scripts/harness-sync.sh" ;;
  status) [ "${STUB_CHANGED:-1}" = 1 ] && echo " M file" ;;
  ls-remote) [ -n "$STUB_BRANCH" ] || exit 2 ;;
esac
exit 0
"""
GH = """#!/bin/bash
echo "gh $*" >> "$STUB_LOG"
[ "$2" = list ] && echo "$STUB_PR_STATE"
exit 0
"""


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for name, body in (("git", GIT), ("gh", GH)):
            p = self.bin / name
            p.write_text(body)
            p.chmod(p.stat().st_mode | stat.S_IEXEC)
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.rt = self.tmp / "rt"
        self.rt.mkdir()
        (self.rt / "sync.log").write_text("sync-output\n")
        self.log = self.tmp / "calls.log"
        self.out = self.tmp / "output"

    def run_step(self, name, **env):
        e = dict(os.environ, PATH="%s:%s" % (self.bin, os.environ["PATH"]), RUNNER_TEMP=str(self.rt),
                 GITHUB_OUTPUT=str(self.out), STUB_LOG=str(self.log), TOKEN="t", HARNESS_REPO="o/h",
                 GITHUB_REPOSITORY="o/p", TAG="v1.0.0", SYNC_WORKFLOWS="true", STATUS="0", DEFAULT_BRANCH="main")
        e.update(env)
        # As GitHub runs a step with no `shell:`: bash -e {0}.
        script = self.tmp / "step.sh"
        script.write_text(step_script(name))
        return subprocess.run([BASH, "-e", str(script)], cwd=self.work, env=e, capture_output=True, text=True)

    def calls(self):
        return self.log.read_text() if self.log.exists() else ""

    def output(self):
        return self.out.read_text() if self.out.exists() else ""

    def test_sync_status_0_and_3_reach_the_pr_step(self):
        for status in ("0", "3"):
            self.out.unlink(missing_ok=True)
            r = self.run_step("Sync", STUB_SYNC_STATUS=status)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("status=%s" % status, self.output())
            self.assertIn("changed=true", self.output())

    def test_sync_status_2_fails_the_step(self):
        r = self.run_step("Sync", STUB_SYNC_STATUS="2")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("status=", self.output())

    def test_sync_clone_failure_fails_the_step(self):
        r = self.run_step("Sync", STUB_CLONE_FAIL="1")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("status=", self.output())

    def test_sync_tee_failure_fails_the_step(self):
        # sync.log cannot be opened for writing: it is a directory.
        (self.rt / "sync.log").unlink()
        (self.rt / "sync.log").mkdir()
        r = self.run_step("Sync")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("tee could not write", r.stdout)
        self.assertNotIn("status=", self.output())

    def test_pr_exists_is_a_noop(self):
        for state in ("OPEN", "CLOSED", "MERGED"):
            self.log.unlink(missing_ok=True)
            r = self.run_step("Open the draft PR", STUB_PR_STATE=state, STUB_BRANCH="1")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("pr create", self.calls())
            self.assertNotIn("push", self.calls())
            self.assertIn(state.lower(), r.stdout.lower())
            self.assertIn("--state all", self.calls())

    def test_branch_without_pr_creates_the_pr_without_a_push(self):
        r = self.run_step("Open the draft PR", STUB_PR_STATE="", STUB_BRANCH="1", STATUS="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("pr create --draft", self.calls())
        self.assertNotIn("push", self.calls())
        self.assertNotIn("commit", self.calls())

    def test_no_branch_no_pr_commits_pushes_and_creates(self):
        r = self.run_step("Open the draft PR", STUB_PR_STATE="")
        self.assertEqual(r.returncode, 0, r.stderr)
        for word in ("commit", "push", "pr create --draft"):
            self.assertIn(word, self.calls())


if __name__ == "__main__":
    unittest.main()
