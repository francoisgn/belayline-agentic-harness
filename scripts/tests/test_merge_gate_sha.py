"""Tests of scripts/merge-gate.py: the commit a verdict or an override names (a full sha, or a short one GitHub
resolves to that commit alone), a dismissed review, a cancelled check (offline, injected HTTP).

Run: python3 -m unittest discover -s scripts/tests -p 'test_*.py'
"""
import importlib.util
import io
import pathlib
import unittest

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("test_merge_gate_override_shared", HERE / "test_merge_gate_override.py")
ov = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ov)
base, mg = ov.base, ov.mg
HEAD, OLD, BASE_SHA, MAIN, REPO = ov.HEAD, ov.OLD, ov.BASE_SHA, ov.MAIN, ov.REPO
TWIN = HEAD[:7] + "f" * 33   # another commit with the head's first seven characters
SHORT = HEAD[:7]
LOOKUP = f"/repos/{REPO}/commits/"


def approval(named, verdict="APPROVED"):
    return {"body": f"**Adversarial review (model-b): {verdict}** — head {named}\n\nNo finding.",
            "created_at": "2026-11-10T10:00:00Z", "user": {"login": "operator"}}


def run(s, fail=()):
    """(exit code, output, lookups of a sha) of the gate on PR #12."""
    out, lookups = io.StringIO(), []
    s.setdefault("perms", {"operator": "admin", "reviewer": "write"})
    s.setdefault("commits", [])
    inner = ov.fake_http(s, fail)

    def http(path, payload=None):
        if path.startswith(LOOKUP) and "/" not in path[len(LOOKUP):]:
            lookups.append(path[len(LOOKUP):])
        return inner(path, payload)
    code = mg.run(["12", "--config", "/nonexistent/config.json"], http=http, env=base.ENV, out=out)
    return code, out.getvalue(), lookups


def approved(named, **over):
    return base.state(comments=[approval(named)], **over)


def row(out):
    return base.line(out, "adversarial review")


class VerdictShaTests(unittest.TestCase):
    def test_a_full_sha_needs_no_lookup(self):
        code, out, lookups = run(approved(HEAD))
        self.assertEqual((code, lookups), (mg.EXIT_MAY_MERGE, []), out)

    def test_a_short_sha_that_resolves_to_the_head_is_accepted(self):
        code, out, lookups = run(approved(SHORT))
        self.assertEqual((code, lookups), (mg.EXIT_MAY_MERGE, [SHORT]), out)

    def test_a_short_sha_github_cannot_resolve_is_missing_and_asks_for_the_full_one(self):
        code, out, _ = run(approved(SHORT, resolve={SHORT: 422}))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertTrue(row(out).startswith("missing") and "full 40-character sha" in row(out), out)

    def test_a_short_sha_that_resolves_to_another_commit_is_missing(self):
        code, out, _ = run(approved(SHORT, resolve={SHORT: TWIN}))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("full 40-character sha", row(out))

    def test_a_lookup_that_fails_is_unchecked_never_ok(self):
        for status in (403, 404, 500, 503):
            with self.subTest(status=status):
                code, out, _ = run(approved(SHORT, resolve={SHORT: status}))
                self.assertEqual(code, mg.EXIT_COULD_NOT_CHECK, out)
                self.assertTrue(row(out).startswith("unchecked"), out)
                self.assertNotIn("may merge:", out)

    def test_an_answer_without_a_sha_is_unchecked(self):
        code, out, _ = run(approved(SHORT, resolve={SHORT: ""}))
        self.assertEqual(code, mg.EXIT_COULD_NOT_CHECK, out)

    def test_a_replaced_head_that_starts_like_the_approved_one_is_not_approved(self):
        # Force push: the approved commit is gone from the PR, GitHub still knows both, so the prefix names neither
        s = approved(SHORT, resolve={SHORT: 422})
        s["commits"] = [ov.commit(HEAD, [BASE_SHA], "feat: other code")]
        self.assertEqual(run(s)[0], mg.EXIT_NOT_READY)

    def test_a_short_sha_that_is_also_a_branch_or_a_tag_is_missing(self):
        # GitHub resolves a ref name before a sha: the answer would say nothing of the commit reviewed
        for kind in ("heads", "tags"):
            with self.subTest(kind):
                code, out, _ = run(approved(SHORT, refs=[f"refs/{kind}/{SHORT}"]))
                self.assertEqual(code, 1, out)
                self.assertIn("write the full 40-character sha", out)
        code, out, _ = run(approved(SHORT, refs=[f"refs/heads/{SHORT}-fix"]))   # a longer name is another ref
        self.assertEqual(code, 0, out)

    def test_refs_that_cannot_be_read_leave_the_approval_unchecked(self):
        code, out, _ = run(approved(SHORT, refs=500))
        self.assertEqual(code, 2, out)

    def test_another_prefix_is_stale_without_a_lookup(self):
        code, out, lookups = run(approved(OLD[:7]))
        self.assertEqual((code, lookups), (mg.EXIT_NOT_READY, []), out)
        self.assertIn("stale approval", row(out))


class AfterApprovalShaTests(unittest.TestCase):
    def after(self, named, message="nits: typo", parents=(OLD,), resolve=None, **over):
        s = ov.state(comments=[approval(named, "APPROVED, with nits" if message.startswith("nits:") else "APPROVED")])
        s["commits"] = [ov.commit(OLD, [BASE_SHA], "feat: the change"), ov.commit(HEAD, list(parents), message)]
        s["compare"].update({f"{OLD}...{HEAD}": [ov.pr_file("app/a.py")], f"{OLD}...{MAIN}": [ov.pr_file("app/b.py")]})
        if len(parents) > 1:
            s["compare"][f"{OLD}...{HEAD}"] = s["compare"][f"{OLD}...{MAIN}"]
        if resolve is not None:
            s["resolve"] = {named: resolve}
        s.update(over)
        return run(s)

    CASES = ({"message": "nits: typo"}, {"message": "Merge main", "parents": (OLD, MAIN)})

    def test_a_short_or_full_sha_keeps_the_approval_across_nits_and_base_merges(self):
        for case in self.CASES:
            for named, asked in ((OLD[:7], [OLD[:7]]), (OLD, [])):
                with self.subTest(case=case, named=len(named)):
                    code, out, lookups = self.after(named, **case)
                    self.assertEqual((code, lookups), (mg.EXIT_MAY_MERGE, asked), out)

    def test_an_unresolved_short_sha_does_not_keep_the_approval(self):
        for case in self.CASES:
            for answer in (422, OLD[:7] + "0" * 33):
                with self.subTest(case=case, answer=answer):
                    code, out, _ = self.after(OLD[:7], resolve=answer, **case)
                    self.assertEqual(code, mg.EXIT_NOT_READY, out)
                    self.assertIn("full 40-character sha", row(out))

    def test_a_lookup_that_fails_after_the_approval_is_unchecked(self):
        for case in self.CASES:
            with self.subTest(case=case):
                code, out, _ = self.after(OLD[:7], resolve=500, **case)
                self.assertEqual(code, mg.EXIT_COULD_NOT_CHECK, out)
                self.assertTrue(row(out).startswith("unchecked"), out)


class OverrideShaTests(unittest.TestCase):
    def over(self, named, login="operator", resolve=None):
        s = ov.state(comments=[ov.override(f"/merge-override {named} hotfix, reviewed by hand", login=login)])
        if resolve is not None:
            s["resolve"] = {named: resolve}
        return run(s)

    def test_a_full_or_resolved_short_sha_overrides(self):
        for named, asked in ((HEAD, []), (SHORT, [SHORT])):
            code, out, lookups = self.over(named)
            self.assertEqual((code, lookups), (mg.EXIT_MAY_MERGE, asked), out)
            self.assertIn("overridden by @operator", out)

    def test_an_override_whose_sha_is_not_resolved_is_ignored_with_the_reason(self):
        for answer in (422, TWIN, 500):
            with self.subTest(answer=answer):
                code, out, _ = self.over(SHORT, resolve=answer)
                self.assertEqual(code, mg.EXIT_NOT_READY, out)
                self.assertRegex(out, rf"override ignored: @operator.*{SHORT}.*full 40-character sha")

    def test_no_lookup_for_an_author_without_the_permission(self):
        code, out, lookups = self.over(SHORT, login="dev")
        self.assertEqual((code, lookups), (mg.EXIT_NOT_READY, []), out)

    def test_the_hint_for_a_missing_sha_gives_the_full_one(self):
        s = ov.state(comments=[ov.override("/merge-override because")])
        self.assertIn(f"/merge-override {HEAD} <reason>", run(s)[1])


class DismissedReviewTests(unittest.TestCase):
    def review(self, verdict, state):
        return {"body": f"**Adversarial review (model-b): {verdict}** — head {HEAD}", "state": state,
                "submitted_at": "2026-11-10T12:00:00Z", "user": {"login": "operator"}}

    def test_a_dismissed_approval_no_longer_approves(self):
        code, out, _ = run(base.state(comments=[], reviews=[self.review("APPROVED", "DISMISSED")]))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("dismissed", row(out))

    def test_a_dismissed_negative_verdict_still_counts(self):
        code, out, _ = run(base.state(comments=[approval(HEAD)],
                                      reviews=[self.review("CHANGES REQUESTED", "DISMISSED")]))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("CHANGES REQUESTED", row(out))


class CancelledCheckTests(unittest.TestCase):
    def test_a_cancelled_check_stays_red_and_says_what_to_do(self):
        runs = [{"name": "tests", "status": "completed", "conclusion": "cancelled", "head_sha": HEAD}]
        code, out, _ = run(base.state(check_runs=runs))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        ci = base.line(out, "CI green")
        self.assertIn("red: tests (cancelled)", ci)
        self.assertIn("re-run it, or update the branch", ci)

    def test_a_failure_gets_no_such_advice(self):
        runs = [{"name": "tests", "status": "completed", "conclusion": "failure", "head_sha": HEAD}]
        self.assertNotIn("re-run", run(base.state(check_runs=runs))[1])


class StateTests(unittest.TestCase):
    def test_a_dismissed_approval_is_not_waiting_for_a_merge(self):   # orch-state.py reads verdicts as the gate does
        spec = importlib.util.spec_from_file_location("orch_state_sha", HERE.parent / "orch-state.py")
        st = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(st)
        review = {"body": approval(HEAD)["body"], "submitted_at": "2026-11-10T11:00:00Z", "state": "COMMENTED"}
        self.assertTrue(st.approved_on(HEAD, [review], []))
        older = approval(HEAD)   # not a fallback on an older approval either
        self.assertFalse(st.approved_on(HEAD, [dict(review, state="DISMISSED")], [older]))


if __name__ == "__main__":
    unittest.main()
