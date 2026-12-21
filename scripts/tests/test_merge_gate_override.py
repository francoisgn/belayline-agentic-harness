"""Tests of scripts/merge-gate.py, #233: commits after the approval (base merges, declared nits), the operator
override (always possible, always annotated), the post-merge mode and the gate's own status (offline, injected HTTP).

Run: python3 -m unittest discover -s scripts/tests -p 'test_*.py'
"""
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("test_merge_gate_shared", HERE / "test_merge_gate.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
mg, REPO, HEAD, OLD = base.mg, base.REPO, base.HEAD, base.OLD
BASE_SHA = "1111111111111111111111111111111111111111"   # base branch when the PR was opened
MAIN = "2222222222222222222222222222222222222222"       # base branch merged into the PR after the approval
MID = "3333333333333333333333333333333333333333"


def commit(sha, parents, message, date="2026-11-10T09:00:00Z"):
    return {"sha": sha, "parents": [{"sha": p} for p in parents],
            "commit": {"message": message, "committer": {"date": date}}}


def verdict(sha=OLD, text="APPROVED", at="2026-11-10T10:00:00Z", extra="No finding."):
    return {"body": f"**Adversarial review (model-b): {text}** — head {sha[:7]}\n\n{extra}" + base.FOOTER,
            "created_at": at, "user": {"login": "reviewer"}}


def override(text, login="operator", at="2026-11-10T12:00:00Z"):
    return {"body": text, "created_at": at, "user": {"login": login}}


def pr_file(name, blob="b0", adds=1, dels=0, status="modified"):
    return {"filename": name, "sha": blob, "additions": adds, "deletions": dels, "status": status}


def state(**over):
    """A PR approved on OLD whose head HEAD came after the approval; each test sets what HEAD is."""
    s = base.state(comments=[verdict()])
    s["pull"] = dict(s["pull"], base={"sha": BASE_SHA, "ref": "main"})
    s["commits"] = [commit(OLD, [BASE_SHA], "feat: the change"),
                    commit(HEAD, [OLD], "fix: more code", date="2026-11-10T11:00:00Z")]
    s["compare"] = {f"{BASE_SHA}...{OLD}": [pr_file("app/a.py"), pr_file("docs/x.md")]}
    s["perms"] = {"operator": "admin", "dev": "write", "reviewer": "write"}
    s.update(over)
    return s


def fake_http(s, fail=()):
    inner = base.fake_http(s, fail)
    prefix = f"/repos/{REPO}"

    def http(path, payload=None):
        if path.startswith(f"{prefix}/pulls/12/commits?"):
            return s["commits"] if path.endswith("page=1") else []
        if path.startswith(f"{prefix}/compare/"):
            key = path[len(f"{prefix}/compare/"):]
            if key.startswith("main..."):   # is the merged parent on the base branch?
                return {"status": s.get("on_base", {}).get(key.split("...", 1)[1], "behind"), "files": []}
            if key not in s["compare"]:
                raise AssertionError(f"unexpected compare {key}")
            return {"status": "ahead", "files": s["compare"][key]}
        if path.startswith(f"{prefix}/collaborators/") and path.endswith("/permission"):
            login = path.split("/collaborators/", 1)[1].split("/", 1)[0]
            role = s["perms"].get(login, "read")
            return {"role_name": role, "permission": {"maintain": "write", "triage": "read"}.get(role, role)}
        if path.startswith(f"{prefix}/commits/{HEAD}/statuses?"):
            return s.get("head_statuses", []) if path.endswith("page=1") else []
        return inner(path, payload)
    return http


def gate(s, config=None, args=()):
    """(exit code, output) of the gate on PR #12, with the extended fake API."""
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        cfg = pathlib.Path(tmp) / "config.json"
        if config is not None:
            cfg.write_text(json.dumps(config), encoding="utf-8")
        code = mg.run(["12", "--config", str(cfg), *args], http=fake_http(s), env=base.ENV, out=out)
    return code, out.getvalue()


APPROVAL = "adversarial review APPROVED on the head"


class AfterApprovalTests(unittest.TestCase):
    def test_a_code_commit_after_the_approval_is_still_a_stale_approval(self):
        code, out = gate(state())
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("stale approval", base.line(out, APPROVAL))
        self.assertIn(HEAD[:7], base.line(out, APPROVAL))

    def test_a_merge_of_the_base_that_brings_only_base_content_keeps_the_approval(self):
        s = state(commits=[commit(OLD, [BASE_SHA], "feat"), commit(HEAD, [OLD, MAIN], "Merge main into feat")])
        s["compare"].update({f"{OLD}...{HEAD}": [pr_file("README.md", "r2")],
                             f"{OLD}...{MAIN}": [pr_file("README.md", "r2"), pr_file("lib/b.py", "c1")]})
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
        self.assertIn("1 base merge", base.line(out, APPROVAL))

    def test_a_merge_that_leaves_a_file_unlike_the_base_needs_a_new_verdict(self):
        s = state(commits=[commit(OLD, [BASE_SHA], "feat"), commit(HEAD, [OLD, MAIN], "Merge main into feat")])
        s["compare"].update({f"{OLD}...{HEAD}": [pr_file("app/a.py", "mixed")],
                             f"{OLD}...{MAIN}": [pr_file("app/a.py", "theirs")]})
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("app/a.py", base.line(out, APPROVAL))

    def test_a_declared_nit_commit_within_bounds_keeps_an_approval_with_nits(self):
        s = state(comments=[verdict(text="APPROVED, with nits", extra="Nits: wording, a name.")])
        s["commits"][1] = commit(HEAD, [OLD], "nits: wording from the review")
        s["compare"][f"{OLD}...{HEAD}"] = [pr_file("app/a.py", adds=2, dels=1)]
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
        self.assertIn("1 nit commit", base.line(out, APPROVAL))

    def test_a_nit_commit_needs_a_verdict_that_mentions_nits(self):
        s = state()
        s["commits"][1] = commit(HEAD, [OLD], "nits: wording")
        s["compare"][f"{OLD}...{HEAD}"] = [pr_file("app/a.py", adds=1)]
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("stale approval", base.line(out, APPROVAL))

    def test_a_nit_commit_beyond_the_line_bound_needs_a_new_verdict(self):
        s = state(comments=[verdict(text="APPROVED, with nits")])
        s["commits"][1] = commit(HEAD, [OLD], "nits: rewrite")
        s["compare"][f"{OLD}...{HEAD}"] = [pr_file("app/a.py", adds=30, dels=5)]
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("35 lines", base.line(out, APPROVAL))

    def test_the_bounds_come_from_the_config(self):
        s = state(comments=[verdict(text="APPROVED, with nits")])
        s["commits"][1] = commit(HEAD, [OLD], "nits: rewrite")
        s["compare"][f"{OLD}...{HEAD}"] = [pr_file("app/a.py", adds=30, dels=5)]
        code, out = gate(s, config={"merge_gate": {"nit_max_lines": 40}})
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)

    def test_a_nit_commit_outside_the_files_of_the_approved_diff_needs_a_new_verdict(self):
        s = state(comments=[verdict(text="APPROVED, with nits")])
        s["commits"][1] = commit(HEAD, [OLD], "nits: also this")
        s["compare"][f"{OLD}...{HEAD}"] = [pr_file("app/other.py", adds=1)]
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("app/other.py", base.line(out, APPROVAL))

    def test_a_merge_then_a_nit_commit_both_accepted(self):
        s = state(comments=[verdict(text="APPROVED, with nits")],
                  commits=[commit(OLD, [BASE_SHA], "feat"), commit(MID, [OLD, MAIN], "Merge main"),
                           commit(HEAD, [MID], "nits: wording")])
        s["compare"].update({f"{OLD}...{MID}": [pr_file("README.md", "r2")], f"{OLD}...{MAIN}": [pr_file("README.md", "r2")],
                             f"{MID}...{HEAD}": [pr_file("docs/x.md", adds=1)]})
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)

    def test_a_merge_of_a_branch_that_is_not_on_the_base_needs_a_new_verdict(self):
        other = "4444444444444444444444444444444444444444"
        s = state(commits=[commit(OLD, [BASE_SHA], "feat"), commit(HEAD, [OLD, other], "Merge feature-x")],
                  on_base={other: "ahead"})
        s["compare"].update({f"{OLD}...{HEAD}": [pr_file("app/z.py", "z1")], f"{OLD}...{other}": [pr_file("app/z.py", "z1")]})
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("not on main", base.line(out, APPROVAL))

    def test_a_compare_too_large_to_be_read_whole_is_not_trusted(self):
        s = state(commits=[commit(OLD, [BASE_SHA], "feat"), commit(HEAD, [OLD, MAIN], "Merge main")])
        many = [pr_file(f"f{i}.txt", "x") for i in range(300)]
        s["compare"].update({f"{OLD}...{HEAD}": many, f"{OLD}...{MAIN}": many})
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("300 files", base.line(out, APPROVAL))

    def test_a_truncated_commit_list_is_not_trusted(self):
        s = state(commits=[commit(OLD, [BASE_SHA], "feat"), commit(MID, [OLD, MAIN], "Merge main")])  # HEAD missing
        s["compare"].update({f"{OLD}...{MID}": [pr_file("README.md", "r2")], f"{OLD}...{MAIN}": [pr_file("README.md", "r2")]})
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("does not end at the head", base.line(out, APPROVAL))

    def test_nit_bounds_are_cumulative(self):
        s = state(comments=[verdict(text="APPROVED, with nits")],
                  commits=[commit(OLD, [BASE_SHA], "feat"), commit(MID, [OLD], "nits: one"), commit(HEAD, [MID], "nits: two")])
        s["compare"].update({f"{OLD}...{MID}": [pr_file("app/a.py", adds=12)], f"{MID}...{HEAD}": [pr_file("app/a.py", adds=12)]})
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("24 lines", base.line(out, APPROVAL))

    def test_no_nits_in_the_verdict_is_not_a_permission_for_nit_commits(self):
        s = state(comments=[verdict(extra="No nits, no finding.")])
        s["commits"][1] = commit(HEAD, [OLD], "nits: sneaky")
        s["compare"][f"{OLD}...{HEAD}"] = [pr_file("app/a.py", adds=1)]
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)

    def test_switched_off_in_the_config_the_approval_stays_exact(self):
        s = state(commits=[commit(OLD, [BASE_SHA], "feat"), commit(HEAD, [OLD, MAIN], "Merge main into feat")])
        s["compare"].update({f"{OLD}...{HEAD}": [pr_file("README.md", "r2")], f"{OLD}...{MAIN}": [pr_file("README.md", "r2")]})
        code, out = gate(s, config={"merge_gate": {"accept_base_merges": False}})
        self.assertEqual(code, mg.EXIT_NOT_READY, out)


class ApprovalAfterBaseMergeTests(unittest.TestCase):   # #243 point 2, opt-in (operator decision 2026-12-10)
    ON = {"merge_gate": {"approval_survives_base_merges": True}}

    def conflict_merge(self, on_base="behind"):
        """A base merge after the approval whose conflict was resolved: app/a.py is unlike the base's version."""
        s = state(commits=[commit(OLD, [BASE_SHA], "feat"), commit(HEAD, [OLD, MAIN], "Merge main into feat")],
                  on_base={MAIN: on_base})
        s["compare"].update({f"{OLD}...{HEAD}": [pr_file("app/a.py", "resolved")],
                             f"{OLD}...{MAIN}": [pr_file("app/a.py", "theirs")]})
        return s

    def test_off_by_default_a_resolved_conflict_needs_a_new_verdict(self):
        code, out = gate(self.conflict_merge())
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("unlike the base", base.line(out, APPROVAL))

    def test_on_a_merge_whose_parent_is_on_the_base_keeps_the_approval_conflicts_resolved_or_not(self):
        for status in ("behind", "identical"):
            with self.subTest(on_base=status):
                code, out = gate(self.conflict_merge(status), config=self.ON)
                self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
                self.assertIn("1 base merge", base.line(out, APPROVAL))
                self.assertIn("approval_survives_base_merges", base.line(out, APPROVAL))

    def test_on_a_merge_of_a_branch_that_is_not_on_the_base_still_needs_a_new_verdict(self):
        code, out = gate(self.conflict_merge("ahead"), config=self.ON)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("not on main", base.line(out, APPROVAL))

    def test_on_a_code_commit_after_the_merge_still_needs_a_new_verdict(self):
        s = self.conflict_merge()
        s["commits"] = [commit(OLD, [BASE_SHA], "feat"), commit(MID, [OLD, MAIN], "Merge main"), commit(HEAD, [MID], "fix: more")]
        code, out = gate(s, config=self.ON)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("stale approval", base.line(out, APPROVAL))

    def test_on_an_octopus_merge_needs_a_new_verdict(self):   # review of #273, N3: exactly two parents
        s = self.conflict_merge()
        s["commits"][-1] = commit(HEAD, [OLD, MAIN, MID], "Merge main and topic into feat")
        s["on_base"][MID] = "ahead"
        code, out = gate(s, config=self.ON)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("3 parents", base.line(out, APPROVAL))

    def test_on_but_base_merges_switched_off_the_approval_stays_exact(self):
        cfg = {"merge_gate": {"approval_survives_base_merges": True, "accept_base_merges": False}}
        self.assertEqual(gate(self.conflict_merge(), config=cfg)[0], mg.EXIT_NOT_READY)


class OverrideTests(unittest.TestCase):
    def blocked(self, *comments):
        return state(comments=[verdict(sha=HEAD, text="CHANGES REQUESTED"), *comments])

    def test_an_annotated_override_by_the_operator_lets_the_pr_merge_and_says_so(self):
        code, out = gate(self.blocked(override(f"/merge-override {HEAD[:7]} the finding is a false positive, see thread")))
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
        self.assertIn("missing", out)   # the gaps stay listed
        self.assertIn("overridden by @operator: the finding is a false positive, see thread", out)

    def test_an_override_without_a_reason_is_ignored(self):
        code, out = gate(self.blocked(override("/merge-override")))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("override ignored", out)
        self.assertIn("no reason", out)

    def test_an_override_by_someone_below_the_required_permission_is_ignored(self):
        code, out = gate(self.blocked(override(f"/merge-override {HEAD[:7]} ship it", login="dev")))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("@dev has write", out)

    def test_the_required_permission_comes_from_the_config(self):
        code, out = gate(self.blocked(override(f"/merge-override {HEAD[:7]} ship it", login="dev")),
                         config={"merge_gate": {"override_permission": "write"}})
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)

    def test_an_override_naming_another_head_is_ignored(self):
        code, out = gate(self.blocked(override(f"/merge-override {OLD[:7]} ship it")))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("names " + OLD[:7], out)

    def test_an_override_naming_the_head_is_accepted(self):
        code, out = gate(self.blocked(override(f"/merge-override {HEAD[:7]} ship it")))
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)

    def test_an_override_without_a_sha_is_ignored_and_says_to_name_it(self):
        # no time-based guess: a status can be posted on a sha before it is pushed, a branch can go back to an old head
        code, out = gate(self.blocked(override("/merge-override ship it")))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn(f"/merge-override {HEAD[:7]} <reason>", out)

    def test_a_sha_alone_is_not_a_reason(self):
        code, out = gate(self.blocked(override(f"/merge-override {HEAD[:7]}")))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("no reason", out)

    def test_maintain_is_read_from_role_name(self):
        s = self.blocked(override(f"/merge-override {HEAD[:7]} ship it", login="lead"))
        s["perms"]["lead"] = "maintain"
        code, out = gate(s, config={"merge_gate": {"override_permission": "maintain"}})
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)

    def test_a_hex_looking_word_without_a_digit_is_not_a_sha(self):
        code, out = gate(self.blocked(override("/merge-override defaced banner is fixed in the next PR")))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("no sha", out)

    def test_no_override_no_line(self):
        code, out = gate(self.blocked())
        self.assertNotIn("override", out)


class OwnStatusAndMergedTests(unittest.TestCase):
    def test_only_ci_still_running_is_waiting_not_failing(self):
        s = state(comments=[verdict(sha=HEAD)])
        s["check_runs"] = [{"name": "tests", "status": "in_progress", "conclusion": None, "head_sha": HEAD}]
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_WAITING, out)

    def test_waiting_only_when_nothing_else_is_missing(self):
        s = state(comments=[verdict(sha=HEAD, text="CHANGES REQUESTED")])
        s["check_runs"] = [{"name": "tests", "status": "in_progress", "conclusion": None, "head_sha": HEAD}]
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)

    def test_the_gate_own_check_run_is_ignored(self):
        s = state(comments=[verdict(sha=HEAD)])
        s["check_runs"] = s["check_runs"] + [{"name": "gate / Merge gate", "status": "in_progress", "conclusion": None}]
        code, out = gate(s, args=["--ignore-check", "gate / Merge gate"])
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)

    def test_only_the_exact_name_is_ignored(self):
        s = state(comments=[verdict(sha=HEAD)])
        s["check_runs"] = s["check_runs"] + [{"name": "Merge gate lookalike", "status": "completed", "conclusion": "failure"}]
        code, out = gate(s, args=["--ignore-check", "gate / Merge gate"])
        self.assertEqual(code, mg.EXIT_NOT_READY, out)

    def test_the_gate_own_status_is_not_read_as_ci(self):
        s = state(comments=[verdict(sha=HEAD)])
        s["status"] = {"statuses": [{"context": "merge-gate", "state": "failure"}]}
        code, out = gate(s)
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)

    def test_merged_mode_reads_a_merged_pr_without_the_open_lines(self):
        s = state(comments=[verdict(sha=HEAD)])
        s["pull"] = dict(s["pull"], state="closed", merged=True, mergeable=None)
        code, out = gate(s, args=["--merged"])
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
        self.assertIsNone(base.line(out, "PR open"))
        self.assertIsNone(base.line(out, "mergeable"))

    def test_merged_mode_reports_a_merge_without_the_gate(self):
        s = state()
        s["pull"] = dict(s["pull"], state="closed", merged=True, mergeable=None)
        code, out = gate(s, args=["--merged"])
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("stale approval", out)


if __name__ == "__main__":
    unittest.main()
