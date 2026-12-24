"""Tests of the correction cycle count (#325) and of the findings a `nits:` commit names (#316): the counter shared by
merge-gate.py and orch-state.py (flow-metrics.py), what the gate prints, and that it never blocks on a cycle.

Run: python3 -m unittest discover -s scripts/tests -p 'test_*.py'
"""
import importlib.util
import json
import pathlib
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


over = load("test_merge_gate_override_shared", HERE / "test_merge_gate_override.py")
base, mg, flow = over.base, over.mg, over.mg.flow
HEAD, OLD, REPO = base.HEAD, base.OLD, base.REPO
APPROVAL = over.APPROVAL


def sha(short):
    return short.ljust(40, "0")


def commits(*rows):
    """`"abc1234 subject"`, or `"abc1234 M subject"` for a merge."""
    out = []
    for row in rows:
        short, subject = row.split(" ", 1)
        parents = [sha("aaaaaaa")] + ([sha("bbbbbbb")] if subject.startswith("M ") else [])
        out.append({"sha": sha(short), "parents": [{"sha": p} for p in parents], "commit": {"message": subject}})
    return out


def says(short, text="CHANGES REQUESTED", extra="1. **Low**: a finding.", kind="Adversarial", at="2026-12-01T10:00:00Z",
         association="OWNER", user="User"):
    return {"body": f"**{kind} review (model-b): {text}** — head {short}\n\n{extra}", "created_at": at,
            "author_association": association, "user": {"login": "operator", "type": user}}


def inline(short, reply=None, login="reviewbot[bot]", user="Bot", association="NONE"):
    return {"id": 1, "original_commit_id": sha(short), "in_reply_to_id": reply, "body": "finding",
            "author_association": association, "user": {"login": login, "type": user}}


def count(commit_rows, comments=(), reviews=(), review_comments=()):
    return flow.review_cycles(commits(*commit_rows), list(reviews), list(comments), list(review_comments), "operator")


class CountTests(unittest.TestCase):
    """The shapes are those of real PRs of this repository (#315, #334, #328)."""

    def test_pr_315_five_cycles_whatever_the_number_of_pushes_between_two_verdicts(self):
        rows = ["18c283f feat", "76b3225 round 1", "e5691eb M Merge origin/master", "eb7339b round 2", "22f9c25 tests",
                "fbf8758 docs", "152eeda tests", "93a2ad7 round 3", "1ddee6d round 4", "7d849e5 round 5"]
        verdicts = [says(s) for s in ("18c283f", "76b3225", "fbf8758", "93a2ad7", "1ddee6d")]
        self.assertEqual(count(rows, verdicts + [says("7d849e5", "APPROVED, with nits")]), (5, "nits"))
        self.assertEqual(count(rows[:9], verdicts), (4, "fix"))   # before the go: findings open on the head

    def test_pr_334_bot_findings_count_and_declared_nits_do_not(self):
        rows = ["d8fb295 Release", "50099fe fix", "44a2f95 nits: one line", "6d7b1e7 fix", "98d79e5 nits: two lines"]
        verdicts = [says("d8fb295"), says("50099fe", "APPROVED, with nits"), says("6d7b1e7", "APPROVED, with nits")]
        bot = [inline("44a2f95"), inline("44a2f95"), inline("44a2f95", reply=1, login="operator", user="User")]
        self.assertEqual(count(rows, verdicts, review_comments=bot), (2, ""))

    def test_pr_328_a_first_approval_costs_no_cycle(self):
        self.assertEqual(count(["92d57bf feat"], [says("92d57bf", "APPROVED, with nits")])[0], 0)

    def test_a_commit_after_a_clean_approval_answers_no_review(self):
        self.assertEqual(count(["1111111 feat", "2222222 more"], [says("1111111", "APPROVED", "No finding.")]), (0, ""))

    def test_a_plain_commit_after_an_approval_with_findings_is_a_cycle(self):
        self.assertEqual(count(["1111111 feat", "2222222 more"], [says("1111111", "APPROVED")])[0], 1)

    def test_a_base_merge_alone_is_no_cycle_and_leaves_the_findings_open(self):
        rows = ["1111111 feat", "2222222 M Merge main"]
        self.assertEqual(count(rows, [says("1111111")]), (0, "fix"))
        self.assertEqual(count(rows + ["3333333 fix"], [says("1111111")]), (1, ""))

    def test_a_nits_commit_after_changes_requested_is_a_fix(self):
        self.assertEqual(count(["1111111 feat", "2222222 nits: all of it"], [says("1111111")])[0], 1)

    def test_two_reviews_of_one_head_are_one_cycle(self):
        self.assertEqual(count(["1111111 feat", "2222222 fix"], [says("1111111"), says("1111111", kind="AI")],
                               review_comments=[inline("1111111")])[0], 1)

    def test_a_force_push_does_not_erase_the_cycles(self):
        # 1111111 and 2222222 were reviewed, then rewritten; 3333333 is what is left
        verdicts = [says("1111111"), says("2222222"), says("2222222", kind="AI"), says("3333333")]
        self.assertEqual(count(["3333333 feat", "4444444 fix"], verdicts)[0], 3)

    def test_a_github_review_requesting_changes_counts_on_its_commit(self):
        rv = {"state": "CHANGES_REQUESTED", "commit_id": sha("1111111"), "submitted_at": "x", "body": "",
              "author_association": "MEMBER", "user": {"login": "human", "type": "User"}}
        self.assertEqual(count(["1111111 feat", "2222222 fix"], reviews=[rv])[0], 1)
        self.assertEqual(count(["1111111 feat", "2222222 fix"], reviews=[dict(rv, author_association="NONE")])[0], 0)

    def test_a_stranger_does_not_move_the_count(self):
        stranger = says("1111111", association="NONE")
        self.assertEqual(count(["1111111 feat", "2222222 fix"], [stranger],
                               review_comments=[inline("1111111", login="x", user="User")])[0], 0)

    def test_a_replaced_pull_request_carries_its_cycles_over(self):   # #333 replaces #330
        lists = {"/repos/acme/app/pulls/330/commits?per_page=100": commits("296f6db feat", "a54ee01 fix"),
                 "/repos/acme/app/issues/330/comments?per_page=100": [says("296f6db"), says("a54ee01", "APPROVED, with nits")]}
        pull = {"number": 333, "user": {"login": "operator"}, "body": "Closes #1\n\n**Replaces #330** — same tree."}
        read = lambda path: {"number": 330, "body": "", "user": {"login": "operator"}}   # noqa: E731
        have = (commits("abb2c06 feat", "5654d03 fix"), [], [says("abb2c06", "APPROVED, with nits")])
        found = flow.read_cycles(read, lambda path: lists.get(path, []), REPO, pull, OSError, have)
        self.assertEqual((found["count"], found["replaced"], found["unread"]), (2, [330], []))

    def test_an_unreadable_replaced_pull_request_is_said_not_fatal(self):
        def read(path):
            raise OSError("404")
        pull = {"number": 2, "user": {"login": "operator"}, "body": "Replaces #1"}
        found = flow.read_cycles(read, lambda path: [], REPO, pull, OSError)
        self.assertEqual((found["count"], found["unread"]), (0, [1]))


def cycled(n, **more):
    """A PR past `n` correction cycles, approved on its head."""
    shorts = [f"{i}{i}{i}{i}{i}{i}{i}" for i in range(1, n + 1)]
    s = over.state(comments=[says(x) for x in shorts] + [over.verdict(HEAD, at="2026-12-02T10:00:00Z")], **more)
    s["commits"] = commits(*[f"{x} work" for x in shorts]) + [over.commit(HEAD, [sha("1111111")], "last fix")]
    return s


def rows(out, start):
    return [x for x in out.splitlines() if x.startswith(start)]


class GateCycleTests(unittest.TestCase):
    def test_the_gate_shows_the_cycle(self):
        code, out = over.gate(cycled(2))
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
        self.assertIn("correction cycles: 2 of 3", out)
        self.assertEqual(rows(out, "warning"), [])

    def test_past_the_bound_without_a_go_it_warns_and_never_blocks(self):
        code, out = over.gate(cycled(4))
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
        self.assertEqual(len(rows(out, "warning")), 1, out)
        self.assertIn("/cycle-go 4 <reason>", rows(out, "warning")[0])

    def test_at_the_bound_with_open_findings_the_next_cycle_is_announced(self):
        s = cycled(3)
        s["comments"][-1] = says(HEAD[:7], at="2026-12-02T10:00:00Z")
        code, out = over.gate(s)
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("the next fix is cycle 4", rows(out, "warning")[0])
        s["comments"].append(over.override("/cycle-go 4 a real defect"))
        self.assertEqual(rows(over.gate(s)[1], "warning"), [])

    def test_the_go_of_an_admin_for_that_cycle_clears_the_warning_and_is_shown(self):
        s = cycled(4)
        s["comments"].append(over.override("/cycle-go 4 the fail-open is real\n\nmore"))
        code, out = over.gate(s)
        self.assertEqual((code, rows(out, "warning")), (mg.EXIT_MAY_MERGE, []), out)
        self.assertIn("@operator: the fail-open is real", out)

    def test_a_go_that_does_not_count_is_said_with_why(self):
        for text, login, why in (("/cycle-go 4 ok", "dev", "`admin` is needed"), ("/cycle-go 4", "operator", "no reason"),
                                 ("/cycle-go go on", "operator", "no cycle number"),
                                 ("/cycle-go 4 ok", "operator", None)):
            s = cycled(5 if why is None else 4)
            s["comments"].append(over.override(text, login=login))
            out = over.gate(s)[1]
            self.assertEqual(len(rows(out, "warning")), 1, (text, out))
            self.assertIn(why or "covers up to cycle 4", out)

    def test_the_bound_is_a_setting_and_zero_switches_the_count_off(self):
        self.assertEqual(rows(over.gate(cycled(4), {"merge_gate": {"max_cycles": 5}})[1], "warning"), [])
        for off in (0, False):
            self.assertNotIn("cycle", over.gate(cycled(4), {"merge_gate": {"max_cycles": off}})[1])
        for bad in ("3", True, -1, None):
            self.assertEqual(over.gate(cycled(1), {"merge_gate": {"max_cycles": bad}})[0], mg.EXIT_COULD_NOT_CHECK, bad)

    def test_a_count_that_cannot_be_read_changes_nothing_else(self):
        code, out = base.gate(fail=("/pulls/12/commits",))
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
        self.assertIn("correction cycles not counted", out)


NUMBERED = "1. **Low, `a.py:3`**: wording.\n2. **Low**: a name.\n\n**Unverified**\n7. the macOS build"


def nitted(message, extra=NUMBERED):
    s = over.state(comments=[over.verdict(text="APPROVED, with nits", extra=extra)])
    s["commits"][1] = over.commit(HEAD, [OLD], message)
    s["compare"][f"{OLD}...{HEAD}"] = [over.pr_file("app/a.py", adds=1)]
    return s


class NitFindingsTests(unittest.TestCase):
    def check(self, message, mode, code, warnings, extra=NUMBERED):
        got, out = over.gate(nitted(message, extra), mode and {"merge_gate": {"nit_findings": mode}})
        self.assertEqual((got, len(rows(out, "warning"))), (code, warnings), (message, mode, out))
        return out

    def test_named_findings_of_the_verdict_keep_the_approval(self):
        for mode in (None, "require"):
            for names in ("[1]", "[1, 2]", "[1 2]", "[#2]"):
                self.check(f"nits: {names} wording", mode, mg.EXIT_MAY_MERGE, 0)

    def test_a_bare_nits_commit_warns_by_default_and_is_refused_when_required(self):
        self.check("nits: wording", None, mg.EXIT_MAY_MERGE, 1)
        self.check("nits: [docs] wording", None, mg.EXIT_MAY_MERGE, 1)
        self.check("nits: wording", "off", mg.EXIT_MAY_MERGE, 0)
        out = self.check("nits: wording", "require", mg.EXIT_NOT_READY, 0)
        self.assertIn("names no finding", base.line(out, APPROVAL))
        self.assertIn("nits: [1, 3] <what>", base.line(out, APPROVAL))

    def test_a_finding_absent_from_the_verdict_warns_by_default_and_is_refused_when_required(self):
        self.check("nits: [1, 4] wording", None, mg.EXIT_MAY_MERGE, 1)
        out = self.check("nits: [1, 4] wording", "require", mg.EXIT_NOT_READY, 0)
        self.assertIn("names 4", base.line(out, APPROVAL))
        # a number of the Unverified list is not a finding
        self.assertIn("names 7", self.check("nits: [7] wording", "require", mg.EXIT_NOT_READY, 0))

    def test_a_verdict_without_numbers_has_nothing_to_name(self):
        out = self.check("nits: wording", "require", mg.EXIT_MAY_MERGE, 1, extra="Nits: wording, a name.")
        self.assertIn("numbers no finding", out)
        self.check("nits: [1] wording", "require", mg.EXIT_NOT_READY, 0, extra="Nits: wording, a name.")

    def test_the_file_of_a_named_finding_is_not_checked(self):   # option 1 of #316: the named finding only
        s = nitted("nits: [1] wording")
        s["compare"][f"{OLD}...{HEAD}"] = [over.pr_file("docs/x.md", adds=1)]
        self.assertEqual(over.gate(s, {"merge_gate": {"nit_findings": "require"}})[0], mg.EXIT_MAY_MERGE)

    def test_an_unknown_mode_is_an_unreadable_config(self):
        self.assertEqual(over.gate(nitted("nits: x"), {"merge_gate": {"nit_findings": "yes"}})[0], mg.EXIT_COULD_NOT_CHECK)

    def test_the_ways_verdicts_number_their_findings(self):
        body = ("**1. Deferrable: a.**\n2. **Low** b\n- **N5**: c\n### 4 — High\n**6.** d\n> 8. quoted\n```\n9. code\n```\n"
                "1.0.0 is stable\n2026-12-01: a date\n\n## Verified\n10. ran\n\n## Nits\n11) e")
        self.assertEqual(flow.finding_ids(body), {"1", "2", "n5", "4", "6", "11"})

    def test_this_repository_requires_them(self):
        config = json.loads((ROOT / ".harness" / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["merge_gate"]["nit_findings"], "require")


class OrchStateCycleTests(unittest.TestCase):
    def line(self, n, draft, config=None):
        orch = load("test_orch_state_shared", HERE / "test_orch_state.py")
        shorts = [f"{i}{i}{i}{i}{i}{i}{i}" for i in range(1, n + 2)]
        http = orch.FakeGitHub()
        number = 40 if draft else 44
        http.responses[f"/repos/acme/app/pulls/{number}/commits?per_page=100&page=1"] = commits(*[f"{x} w" for x in shorts])
        http.responses[f"/repos/acme/app/issues/{number}/comments?per_page=100&page=1"] = [says(x) for x in shorts[:n]]
        with tempfile.TemporaryDirectory() as tmp:
            if config:
                (pathlib.Path(tmp) / ".harness").mkdir()
                (pathlib.Path(tmp) / ".harness" / "config.json").write_text(json.dumps(config), encoding="utf-8")
            code, out = orch.run(["--root", tmp, "--issue", "100", "--print"], http)
        self.assertEqual(code, 0, out)
        return next(x for x in out.splitlines() if x.startswith(f"- #{number} "))

    def test_the_state_shows_the_cycle_of_a_draft_and_of_a_ready_pr(self):
        for draft in (True, False):
            self.assertIn("cycle 2 of 3", self.line(2, draft))

    def test_at_the_bound_the_next_one_needs_the_go(self):
        self.assertIn("the next one needs the operator's go", self.line(3, True))
        self.assertIn("past the bound of 3", self.line(4, True))

    def test_switched_off(self):
        self.assertNotIn("cycle", self.line(4, True, {"merge_gate": {"max_cycles": 0}}))


if __name__ == "__main__":
    unittest.main()
