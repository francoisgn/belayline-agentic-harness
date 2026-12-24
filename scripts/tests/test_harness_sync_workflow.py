"""Tests of the run scripts of templates/.github/workflows/harness-sync.yml (#160).

The `run:` block of the "Sync" and "Open the draft PR" steps is extracted from the template and run the way GitHub
runs a step without `shell:` (`bash -e {0}`), with stubs of `git`, `gh` and `harness-sync.sh` on the PATH (no network):
- sync status 0 and 3 reach the PR step (`status` output written); 2, a clone failure and a `tee` failure fail the step;
- an open PR of this repository from the branch is a no-op, found by head branch whatever the repository's PR count; a fork's PR is ignored (#299); a closed PR is kept for the
  schedule and re-offered by hand, a merged one (reverted) is re-offered, both from a fresh branch (#299);
- a branch without PR gets its PR, with no new commit nor push, and a body that does not claim this run's log (#299);
- no branch and no PR: commit, push, PR;
- the two 🟠 notes of #313 over a target's `.github/workflows/`: the missing-`harness-pr.yml` note, which fires only
  where a `harness.yml` exists, and the "#313 not applied" note, over every shape of a `pull_request` `types:` the
  awk must read (inline, scalar, block list indented or at the indent of `types:`, flow mapping on one line, on the
  `on:` line or over two, `pull_request_target`, quoted, indented by four, CRLF) and the shapes it must stay quiet
  on (an `issues:` types list, `branches: [types-closed]`, a comment naming the actions, and this harness's own
  templates). Neutralising either condition in the template turns them red.
"""
import json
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
  ls-remote) [ -z "$STUB_BRANCH" ] || echo "0000000000000000000000000000000000000000	refs/heads/chore/harness-sync-v1.0.0"
             [ -z "$STUB_REMOTE_EXTRA" ] || echo "0000000000000000000000000000000000000000	refs/heads/$STUB_REMOTE_EXTRA" ;;
esac
exit 0
"""
GH = """#!/bin/bash
echo "gh $*" >> "$STUB_LOG"
# Like the real `gh pr list`: --head filters by head branch name, then --limit truncates (newest first = list order).
if [ "$2" = list ]; then
  head=""; limit=30
  while [ $# -gt 0 ]; do
    case "$1" in --head) head=$2; shift ;; --limit) limit=$2; shift ;; esac
    shift
  done
  echo "${STUB_PR_JSON:-[]}" | jq -c --arg h "$head" --argjson n "$limit" '[.[] | select($h == "" or .headRefName == $h)] | .[:$n]'
fi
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
                 GITHUB_REPOSITORY="o/p", TAG="v1.0.0", SYNC_WORKFLOWS="true", STATUS="0", DEFAULT_BRANCH="main", GITHUB_RUN_ID="42")
        e.update(env)
        # As GitHub runs a step with no `shell:`: bash -e {0}.
        script = self.tmp / "step.sh"
        script.write_text(step_script(name))
        return subprocess.run([BASH, "-e", str(script)], cwd=self.work, env=e, capture_output=True, text=True)

    def calls(self):
        return self.log.read_text() if self.log.exists() else ""

    def output(self):
        return self.out.read_text() if self.out.exists() else ""

    def test_a_flow_note_is_not_read_as_a_missing_harness_pr(self):
        (self.rt / "sync.log").write_text("🟠 .github/workflows/harness-pr.yml: the flow of the pr job contradicts "
                                          "branch_model B\n")
        r = self.run_step("Open the draft PR")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("is missing", self.body())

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

    @staticmethod
    def prs(*items):
        """JSON of `gh pr list`: (state, head branch[, cross-repository]) per PR."""
        return json.dumps([{"state": i[0], "headRefName": i[1], "isCrossRepository": len(i) > 2 and i[2]} for i in items])

    BR = "chore/harness-sync-v1.0.0"

    def body(self):
        return (self.rt / "body.md").read_text()

    def test_open_pr_is_a_noop_even_by_hand(self):
        for event in ("schedule", "workflow_dispatch"):
            self.log.unlink(missing_ok=True)
            r = self.run_step("Open the draft PR", STUB_PR_JSON=self.prs(("OPEN", self.BR)), STUB_BRANCH="1", EVENT_NAME=event)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("pr create", self.calls())
            self.assertNotIn("push", self.calls())
            self.assertIn("already open", r.stdout)
            self.assertIn("--state all", self.calls())

    def test_open_pr_of_a_reoffer_branch_is_a_noop(self):
        r = self.run_step("Open the draft PR", STUB_PR_JSON=self.prs(("CLOSED", self.BR), ("OPEN", self.BR + "-42")),
                          STUB_REMOTE_EXTRA="chore/harness-sync-v1.0.0-42")
        self.assertIn("already open", r.stdout)
        self.assertNotIn("pr create", self.calls())

    def test_fork_pr_with_the_same_branch_name_is_ignored(self):
        # #299 item 4: an open PR from a fork must not stop the sync.
        r = self.run_step("Open the draft PR", STUB_PR_JSON=self.prs(("OPEN", self.BR, True), ("MERGED", self.BR, True)))
        self.assertEqual(r.returncode, 0, r.stderr)
        for word in ("commit", "push", "pr create --draft"):
            self.assertIn(word, self.calls())
        self.assertNotIn("-42", self.calls())  # a first offer, not a re-offer

    def test_another_tags_branch_is_not_this_tags_pr(self):
        # v1.0.10 must not read as v1.0.1: the sync of v1.0.1 ignores the branch of v1.0.10, and the reverse.
        for tag, other in (("v1.0.1", "chore/harness-sync-v1.0.10"), ("v1.0.10", "chore/harness-sync-v1.0.1-42"),
                           ("v1.0.1", "chore/harness-sync-v1.0.1-rc1")):
            self.log.unlink(missing_ok=True)
            r = self.run_step("Open the draft PR", TAG=tag, STUB_PR_JSON=self.prs(("OPEN", other)),
                              STUB_REMOTE_EXTRA=other)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("pr create --draft", self.calls(), other)

    def test_open_pr_is_found_beyond_the_hundred_newest_prs_of_the_repository(self):
        # Regression: the PR was looked up in a window of the newest PRs of the repository; a busy repository pushed
        # the open sync PR out of it, and `gh pr create` then failed on a branch that already had its PR.
        unrelated = [("OPEN", "feature/%d" % i) for i in range(150)]
        listing = self.prs(*unrelated, ("OPEN", self.BR))
        r = self.run_step("Open the draft PR", STUB_PR_JSON=listing, STUB_BRANCH="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("already open", r.stdout)
        self.assertNotIn("pr create", self.calls())
        self.assertIn("--head %s" % self.BR, self.calls())
        # Same for a re-offer branch, found through the remote.
        self.log.unlink(missing_ok=True)
        listing = self.prs(*unrelated, ("CLOSED", self.BR), ("OPEN", self.BR + "-7"))
        r = self.run_step("Open the draft PR", STUB_PR_JSON=listing, STUB_BRANCH="1", STUB_REMOTE_EXTRA="chore/harness-sync-v1.0.0-7")
        self.assertIn("already open", r.stdout)
        self.assertNotIn("pr create", self.calls())

    def test_closed_pr_is_kept_for_the_schedule_and_offered_again_by_hand(self):
        # #299 item 5: a refusal stays quiet every Monday, a manual run offers the tag again from a fresh branch.
        r = self.run_step("Open the draft PR", STUB_PR_JSON=self.prs(("CLOSED", self.BR)), EVENT_NAME="schedule")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("closed without merge", r.stdout)
        self.assertNotIn("pr create", self.calls())
        self.assertNotIn("push", self.calls())
        r = self.run_step("Open the draft PR", STUB_PR_JSON=self.prs(("CLOSED", self.BR)), STUB_BRANCH="1",
                          EVENT_NAME="workflow_dispatch")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("push -q https://x-access-token:t@github.com/o/p.git HEAD:refs/heads/%s-42" % self.BR, self.calls())
        self.assertIn("--head %s-42" % self.BR, self.calls())

    def test_merged_pr_whose_tag_is_not_in_place_is_offered_again(self):
        # #299 item 5: the step only runs when .harness/VERSION differs from the tag, so a merged PR was reverted.
        for event in ("schedule", "workflow_dispatch"):
            self.log.unlink(missing_ok=True)
            r = self.run_step("Open the draft PR", STUB_PR_JSON=self.prs(("MERGED", self.BR)), STUB_BRANCH="1", EVENT_NAME=event)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("HEAD:refs/heads/%s-42" % self.BR, self.calls())
            self.assertIn("pr create --draft", self.calls())
            self.assertIn("sync-output", self.body())

    def test_merged_pr_wins_over_an_older_closed_one(self):
        # A revert behind a refusal: the schedule offers the tag again (the closed PR does not keep it quiet).
        r = self.run_step("Open the draft PR", STUB_PR_JSON=self.prs(("CLOSED", self.BR + "-7"), ("MERGED", self.BR)),
                          STUB_BRANCH="1", STUB_REMOTE_EXTRA="chore/harness-sync-v1.0.0-7", EVENT_NAME="schedule")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("pr create --draft", self.calls())

    def test_branch_without_pr_creates_the_pr_without_a_push(self):
        r = self.run_step("Open the draft PR", STUB_PR_JSON="[]", STUB_BRANCH="1", STATUS="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("pr create --draft", self.calls())
        self.assertNotIn("push", self.calls())
        self.assertNotIn("commit", self.calls())

    def test_retry_body_does_not_claim_this_runs_log(self):
        # #299 item 6: the branch comes from an earlier run; neither this run's log nor its conflict status is reported.
        self.run_step("Open the draft PR", STUB_PR_JSON="[]", STUB_BRANCH="1", STATUS="3", SYNC_WORKFLOWS="false")
        body = self.body()
        self.assertIn("earlier run", body)
        self.assertNotIn("sync-output", body)
        self.assertNotIn("Conflicts", body)
        self.assertNotIn("not touched", body)
        self.assertIn("Direct-PR:", body)

    def test_no_branch_no_pr_commits_pushes_and_creates(self):
        r = self.run_step("Open the draft PR", STUB_PR_JSON="[]", STATUS="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        for word in ("commit", "push", "pr create --draft"):
            self.assertIn(word, self.calls())
        self.assertIn("sync-output", self.body())
        self.assertIn("Conflicts", self.body())

    # --- the two 🟠 notes of #313 (review round 4, finding 4) -----------------------------------------------------

    def workflows(self, harness=None, harness_pr=None):
        """Write the target's `.github/workflows/` as the body script will read it (cwd = self.work)."""
        d = self.work / ".github" / "workflows"
        d.mkdir(parents=True, exist_ok=True)
        for name, text in (("harness.yml", harness), ("harness-pr.yml", harness_pr)):
            p = d / name
            if text is None:
                p.unlink(missing_ok=True)
            else:
                p.write_bytes(text if isinstance(text, bytes) else text.encode())

    CODE_ONLY = "on:\n  pull_request:\n    types: [opened, reopened, synchronize, ready_for_review]\n"
    MISSING = "`.github/workflows/harness-pr.yml` is missing"
    NOT_APPLIED = "#313 not applied"

    def note_body(self, **files):
        self.workflows(**files)
        self.run_step("Open the draft PR", STUB_PR_JSON="[]")
        return self.body()

    def test_missing_harness_pr_note_follows_the_sync_log(self):
        # harness-sync.sh decides (harness.yml present, file missing, not under `exclude`); the bold note follows it,
        # so a project that excluded harness-pr.yml on purpose is not told on every sync PR (#326).
        (self.rt / "sync.log").write_text("🟠 .github/workflows/harness-pr.yml is missing: 1.1.0 moved...\n")
        self.assertIn(self.MISSING, self.note_body(harness=self.CODE_ONLY))
        (self.rt / "sync.log").write_text("sync-output\n")
        self.assertNotIn(self.MISSING, self.note_body(harness=self.CODE_ONLY))

    def test_313_note_fires_on_every_shape_of_a_metadata_trigger(self):
        shapes = {
            "inline list": "on:\n  pull_request:\n    types: [opened, edited]\n",
            "block list indented": "on:\n  pull_request:\n    types:\n      - opened\n      - labeled\n",
            "block list at the indent of types:": "on:\n  pull_request:\n    types:\n    - unlabeled\n",
            "scalar": "on:\n  pull_request:\n    types: closed\n",
            "flow mapping": "on:\n  pull_request: {types: [opened, edited]}\n",
            "flow mapping on the `on:` line": "on: {pull_request: {types: [opened, labeled]}}\n",
            "flow mapping over two lines": "on: {pull_request: {types: [\n  opened, edited]}}\n",
            # An inline list wrapped by hand: the actions sit on the continuation lines only (round 5, finding 2).
            "inline list wrapped by hand": "on:\n  pull_request:\n    types: [opened,\n      edited]\n",
            "inline list opened and closed on their own lines": "on:\n  pull_request:\n    types: [\n      opened,\n      labeled,\n    ]\n",
            "inline list wrapped at the indent of types:": "on:\n  pull_request:\n    types: [opened,\n    closed]\n",
            "pull_request_target": self.CODE_ONLY + "  pull_request_target:\n    types: [labeled]\n",
            "quoted": "on:\n  pull_request:\n    \"types\": ['opened', 'edited']\n",
            "indented by four": "on:\n    pull_request:\n        types: [edited]\n",
            "CRLF": "on:\r\n  pull_request:\r\n    types: [opened, edited]\r\n",
            "CRLF, block list at the indent of types:": "on:\r\n  pull_request:\r\n    types:\r\n    - closed\r\n",
        }
        for name, text in shapes.items():
            with self.subTest(shape=name):
                self.assertIn(self.NOT_APPLIED, self.note_body(harness=text, harness_pr="on: {}\n"))

    def test_313_note_stays_quiet_on_a_harness_yml_that_took_the_fix(self):
        quiet = {
            "the template's own trigger": self.CODE_ONLY,
            "flow mapping, code actions only": "on: {pull_request: {types: [opened, synchronize]}}\n",
            # The metadata actions of OTHER triggers are not the rule: only `pull_request` decides a PR's checks.
            "issues types": self.CODE_ONLY + "  issues:\n    types: [opened, edited, labeled, closed]\n",
            "a branch filter that reads like a type": "on:\n  pull_request:\n    branches: [types-closed]\n    types: [opened]\n",
            # The flow form of that branch filter is the shape the old awk fired on (round 5, finding 3).
            "a branch filter that reads like a type, flow form": "on:\n  pull_request: {branches: [types-closed], types: [opened]}\n",
            "a comment naming the actions": "on:\n  pull_request:\n    types: [opened]  # not edited, labeled\n",
            # A key that merely ends in `pull_request` is not the trigger (round 5, finding 5).
            "a key ending in pull_request": self.CODE_ONLY + "env:\n  my_pull_request: {types: [closed]}\n",
        }
        for name, text in quiet.items():
            with self.subTest(shape=name):
                self.assertNotIn(self.NOT_APPLIED, self.note_body(harness=text, harness_pr="on: {}\n"))

    def test_the_real_template_of_this_harness_trips_neither_note(self):
        templates = WORKFLOW.parent
        self.assertNotIn(self.NOT_APPLIED, self.note_body(
            harness=(templates / "harness.yml").read_text(),
            harness_pr=(templates / "harness-pr.yml").read_text()))


if __name__ == "__main__":
    unittest.main()
