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

    def test_a_nits_commit_is_free_only_while_the_approval_covers_the_commit_before_it(self):
        rows = ["1111111 feat", "2222222 more", "3333333 nits: the bot's finding"]
        clean = says("1111111", "APPROVED", "No finding.")
        self.assertEqual(count(rows, [clean], review_comments=[inline("2222222")]), (1, ""))
        self.assertEqual(count([rows[0], rows[2]], [clean], review_comments=[inline("1111111")]), (0, ""))
        self.assertEqual(count([rows[0], "2222222 M Merge main", rows[2]], [clean],
                               review_comments=[inline("2222222")]), (0, ""))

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
        found = flow.read_cycles(read, lambda path: lists.get(path, []), REPO, pull, have)
        self.assertEqual((found["count"], found["replaced"], found["unread"]), (2, [330], []))

    def test_an_unreadable_replaced_pull_request_is_said_not_fatal(self):
        def read(path):
            raise OSError("404")
        pull = {"number": 2, "user": {"login": "operator"}, "body": "Replaces #1"}
        for read in (read, lambda path: None, lambda path: []):   # refused, or an answer that is no pull request
            found = flow.read_cycles(read, lambda path: [], REPO, pull)
            self.assertEqual((found["count"], found["unread"]), (0, [1]))

    def replaced(self, body, bodies=None, comments=None):
        """(what read_cycles finds, the pull requests it read) for PR #9 with `body`; every other one has a cycle."""
        asked = []

        def read(path):
            n = int(path.rsplit("/", 1)[1])
            asked.append(n)
            return {"number": n, "body": (bodies or {}).get(n, ""), "user": {"login": "operator"}}

        def read_list(path):
            if "/pulls/9/" in path or "/issues/9/" in path:
                return []
            if "/commits" in path:
                return commits("1111111 feat", "2222222 fix")
            return (comments or [says("1111111")]) if "/issues/" in path else []
        return flow.read_cycles(read, read_list, REPO, {"number": 9, "body": body, "user": {"login": "operator"}}), asked

    def test_the_replaces_lines_that_are_followed(self):
        for body, asked in (("Replaces #1", [1]), ("Supersedes #1", [1]), ("**replaces #1** x", [1]),
                            ("Closes #5\r\nReplaces #1\r\n", [1]), ("This replaces #1", []), ("- Replaces #1", []),
                            ("Replaces #9\nReplaces #1\nReplaces #1", [1]),   # itself, and one named twice
                            ("\n".join(f"Replaces #{n}" for n in range(11, 30)), [11, 12, 13, 14, 15])):
            found, got = self.replaced(body)
            self.assertEqual((got, found["replaced"], found["count"]), (asked, asked, len(asked)), body)
        found, got = self.replaced("Replaces #1", {1: "Replaces #2", 2: "Replaces #1"})   # a chain, then a loop
        self.assertEqual((got, found["count"]), ([1, 2], 2))

    def test_findings_left_open_on_the_replaced_pull_request_are_answered_by_this_one(self):
        self.assertEqual(self.replaced("Replaces #1", comments=[says("1111111"), says("2222222")])[0]["count"], 2)
        nits = [says("1111111"), says("2222222", "APPROVED, with nits")]
        self.assertEqual(self.replaced("Replaces #1", comments=nits)[0]["count"], 1)

    def test_a_number_too_long_to_be_one_names_no_pull_request(self):   # int() refuses more than 4300 digits
        for digits in ("9" * 5000, "9" * 10):
            found, asked = self.replaced(f"Replaces #{digits}\nReplaces #1")
            self.assertEqual((asked, found["count"]), ([1], 1))

    def test_several_adversarial_verdicts_on_one_head_the_latest_by_time_decides(self):
        rows = ["1111111 feat", "2222222 nits: x"]
        no, yes = says("1111111", at="2026-12-01T10:00:00Z"), says("1111111", "APPROVED, with nits", at="2026-12-01T11:00:00Z")
        for order in ([no, yes], [yes, no]):   # the order of the list says nothing
            self.assertEqual(count(rows[:1], order), (0, "nits"))
            self.assertEqual(count(rows, order), (0, ""))
        no["created_at"] = "2026-12-01T12:00:00Z"
        self.assertEqual(count(rows[:1], [no, yes]), (0, "fix"))
        self.assertEqual(count(rows, [no, yes])[0], 1)

    def test_a_clean_approval_clears_what_waited_and_only_an_adversarial_one_approves(self):
        merged = ["1111111 feat", "2222222 M Merge main"]
        self.assertEqual(count(merged, [says("1111111"), says("2222222", "APPROVED", "No finding.")]), (0, ""))
        self.assertEqual(count(["1111111 feat", "2222222 nits: x"], [says("1111111", "APPROVED, with nits", kind="AI")])[0], 1)

    def test_review_comments_on_an_approved_head_leave_no_fix_waiting(self):   # #323 merged with six of them
        ok = says("1111111", "APPROVED", "No finding.")
        bot = [inline("1111111")]
        self.assertEqual(count(["1111111 feat"], [ok], review_comments=bot), (0, "nits"))
        self.assertEqual(count(["1111111 feat"], [], review_comments=bot), (0, "fix"))
        self.assertEqual(count(["1111111 feat", "2222222 fix"], [ok], review_comments=bot)[0], 1)   # still a cycle
        nits = ["1111111 feat", "2222222 nits: x", "3333333 M Merge main"]   # the approval carries over
        for i in (2, 3):
            self.assertEqual(count(nits[:i], [ok], review_comments=[inline(nits[i - 1][:7])]), (0, "nits"))
        moved = ["1111111 feat", "2222222 more code"]   # it does not
        self.assertEqual(count(moved, [ok], review_comments=[inline("2222222")]), (0, "fix"))
        asked = {"state": "CHANGES_REQUESTED", "commit_id": sha("1111111"), "submitted_at": "x", "body": "",
                 "author_association": "MEMBER", "user": {"login": "human", "type": "User"}}
        self.assertEqual(count(["1111111 feat"], [ok], reviews=[asked]), (0, "fix"))   # an explicit no stays one

    def test_what_is_not_a_review_with_findings(self):
        rows = ["1111111 feat", "2222222 more"]
        self.assertEqual(count(rows, [says("9999999", "APPROVED, with nits")])[0], 0)   # an approval that was rewritten
        self.assertEqual(count(rows, [says("1111111", "OUT OF SCOPE", kind="Compliance")])[0], 0)
        self.assertEqual(count(rows, review_comments=[inline("1111111", reply=1)])[0], 0)
        self.assertEqual(count(rows, review_comments=[inline("1111111", login="operator", user="User",
                                                             association="OWNER")])[0], 0)

    def test_where_a_review_is_placed_and_what_it_asks(self):
        rv = {"state": "CHANGES_REQUESTED", "commit_id": sha("1111111"), "submitted_at": "x", "body": "",
              "author_association": "MEMBER", "user": {"login": "human", "type": "User"}}
        self.assertEqual(count(["1111111 feat"], reviews=[rv])[1], "fix")
        no_head = dict(rv, state="COMMENTED", body="**Adversarial review (model-b): CHANGES REQUESTED**\n\n1. x")
        self.assertEqual(count(["1111111 feat", "2222222 fix"], reviews=[no_head])[0], 1)   # on the review's commit
        self.assertEqual(count(["1111111 feat"], [says("1111111", "APPROVED, with nits", "A name.")])[1], "nits")


def cycled(n, **more):
    """A PR past `n` correction cycles, approved on its head."""
    shorts = [f"{i}{i}{i}{i}{i}{i}{i}" for i in range(1, n + 1)]
    approval = dict(over.verdict(HEAD, at="2026-12-02T10:00:00Z"), author_association="OWNER")
    s = over.state(comments=[says(x) for x in shorts] + [approval], **more)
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

    def test_at_the_bound_with_nothing_open_or_only_nits_it_does_not_warn(self):
        for last in (None, says(HEAD[:7], "APPROVED, with nits", at="2026-12-02T10:00:00Z")):
            s = cycled(3)
            s["comments"][-1] = last or s["comments"][-1]
            self.assertEqual(rows(over.gate(s)[1], "warning"), [])

    def test_an_approved_head_with_bot_comments_at_the_bound_does_not_warn(self):
        code, out = over.gate(cycled(3, review_comments=[inline(HEAD)]))
        self.assertEqual((code, rows(out, "warning")), (mg.EXIT_MAY_MERGE, []), out)

    def test_a_hostile_number_in_the_body_changes_nothing(self):
        for line in ("Replaces #", "Refs #"):
            s = cycled(2)
            s["pull"] = dict(s["pull"], body=f"{s['pull']['body']}\n{line}{'9' * 5000}\n")
            code, out = over.gate(s)
            self.assertEqual(code, mg.EXIT_MAY_MERGE, out[:300])
            self.assertIn("correction cycles: 2 of 3", out)

    def test_an_unforeseen_error_of_the_count_is_a_note(self):
        s = cycled(2, review_comments=[None])
        code, out = over.gate(s)
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
        self.assertIn("correction cycles not counted", out)

    def test_the_replaced_pull_requests_are_said_read_or_not(self):
        s = cycled(1)
        s["pull"] = dict(s["pull"], body=s["pull"]["body"] + "\nReplaces #7\nReplaces #8\n")
        inner = over.fake_http(s)

        def http(path, payload=None):
            if path.endswith("/pulls/7"):
                return {"number": 7, "body": ""}
            if "/pulls/7/" in path or "/issues/7/" in path:
                return []
            if path.endswith("/pulls/8"):
                raise mg.FetchError("404")
            return inner(path, payload)
        notes, _ = mg.check_cycles(http, REPO, dict(s["pull"], number=12), lambda: (s["commits"], [], s["comments"]),
                                   mg.DEFAULTS, lambda login: "admin")
        self.assertIn("(#7, replaced by this PR, included)", notes[0])
        self.assertIn("(#8 unreadable, not included)", notes[0])

    def test_the_count_and_the_warning_are_there_after_the_merge_too(self):
        s = cycled(4)
        s["pull"] = dict(s["pull"], merged=True, state="closed")
        code, out = over.gate(s, args=("--merged",))
        self.assertEqual((code, len(rows(out, "warning"))), (mg.EXIT_MAY_MERGE, 1), out)
        self.assertIn("correction cycles: 4 of 3", out)

    def test_a_go_covers_the_cycle_it_names_and_no_other(self):
        for n in (3, 5, 999):
            s = cycled(4)
            s["comments"].append(over.override(f"/cycle-go {n} go on"))
            out = over.gate(s)[1]
            self.assertEqual(len(rows(out, "warning")), 1, (n, out))
            self.assertIn(f"names cycle {n}, the one to cover is 4 (`/cycle-go 4 <reason>`)", out)
        s["comments"].append(over.override(f"/cycle-go {'9' * 5000} go on"))
        self.assertIn("no cycle number", over.gate(s)[1])

    def test_the_first_line_decides_in_any_case_and_the_latest_go_is_shown(self):
        s = cycled(4)
        s["comments"].append(over.override("Agreed.\n/cycle-go 4 second line"))
        self.assertEqual(len(rows(over.gate(s)[1], "warning")), 1)
        s["comments"] += [over.override("/Cycle-Go 4 the later one", at="2026-12-05T10:00:00Z"),
                          over.override("/cycle-go 4 the first one", at="2026-12-04T10:00:00Z")]
        out = over.gate(s)[1]
        self.assertEqual(rows(out, "warning"), [])
        self.assertIn("the later one", out)

    def test_a_go_whose_author_cannot_be_judged_does_not_count(self):
        go = over.override("/cycle-go 4 go on")

        def unread(login):
            raise mg.FetchError("HTTP 503")
        go, ignored = mg.find_cycle_go([go], 4, mg.DEFAULTS, unread)
        self.assertIsNone(go)
        self.assertIn("permission unreadable", ignored[0])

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
            self.assertIn(why or "names cycle 4, the one to cover is 5", out)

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

    def test_a_list_of_names_with_a_word_in_it_names_nothing(self):
        self.check("nits: [1, docs] wording", "require", mg.EXIT_NOT_READY, 0)

    def test_the_prefix_is_read_in_any_case(self):
        self.check("Nits: [1] wording", "require", mg.EXIT_MAY_MERGE, 0)

    def test_findings_numbered_in_a_table_can_be_named(self):
        table = "## Findings\n\n| # | Finding |\n|---|---|\n| 1 | a name |\n| **2** | wording |\n"
        self.check("nits: [1, 2] wording", "require", mg.EXIT_MAY_MERGE, 0, extra=table)
        self.check("nits: [3] wording", "require", mg.EXIT_NOT_READY, 0, extra=table)
        self.check("nits: wording", "require", mg.EXIT_NOT_READY, 0, extra=table)

    def test_a_number_of_another_list_is_refused_with_the_numbers_that_exist(self):   # the shape of PR #334
        extra = "## Findings\n1. **Nit**: a\n2. **Nit**: b\n\n## The six earlier findings\n1. Closed.\n5. Closed."
        out = self.check("nits: [5] wording", "require", mg.EXIT_NOT_READY, 0, extra=extra)
        self.assertIn("names 5, not a finding of the verdict (it numbers 1, 2)", out)

    def test_a_list_that_restarts_among_the_findings_is_refused_with_the_format(self):
        extra = "## Findings\n1. a\n2. b\n\nEarlier:\n\n1. c\n2. d\n3. e"
        out = self.check("nits: [3] wording", "require", mg.EXIT_NOT_READY, 0, extra=extra)
        self.assertIn("numbers 1 twice", out)
        self.assertIn("REVIEW-ROUNDS.md §Traceability", out)
        self.check("nits: [3] wording", None, mg.EXIT_MAY_MERGE, 1, extra=extra)

    def test_the_file_of_a_named_finding_is_not_checked(self):   # option 1 of #316: the named finding only
        s = nitted("nits: [1] wording")
        s["compare"][f"{OLD}...{HEAD}"] = [over.pr_file("docs/x.md", adds=1)]
        self.assertEqual(over.gate(s, {"merge_gate": {"nit_findings": "require"}})[0], mg.EXIT_MAY_MERGE)

    def test_an_unknown_mode_is_an_unreadable_config(self):
        self.assertEqual(over.gate(nitted("nits: x"), {"merge_gate": {"nit_findings": "yes"}})[0], mg.EXIT_COULD_NOT_CHECK)

    def test_the_ways_verdicts_number_their_findings(self):
        body = ("**1. Deferrable: a.**\n2. **Low** b\n- **N5**: c\n### 4 — High\n**6.** d\n**8 (Low)** e\nNit 9: f\n"
                "> 18. quoted\n```\n19. code\n```\n   3. a step of finding 2\n1.0.0 is stable\n2026-12-01: a date\n"
                "3 files changed (see above)\n3 — not a list\nv2: a version\nPR-12: a branch\n")
        self.assertEqual(flow.finding_numbers(body), ["1", "2", "n5", "4", "6", "8", "9"])

    def test_only_the_findings_sections_count_when_there_is_one(self):
        verdict = "**Adversarial review (model-b, a.b.c, round 2)**\n\n"
        for title in ("## Findings", "**Findings (none blocking)**", "### New findings", "Nits:", "**Details**", "## Low",
                      "**Deferrable findings:**"):
            body = f"{verdict}1. read the diff\n\n{title}\n\n1. a\n2. b\n\n## Round 1\n1. closed\n7. closed"
            self.assertEqual(flow.finding_numbers(body), ["1", "2"], title)
        body = verdict + "### High\n1. a\n### Low\n2. b\n\nAPPROVED, with nits — head 1111111"
        self.assertEqual(flow.finding_numbers(body), ["1", "2"])

    def test_without_one_the_numbers_before_the_first_other_section_count(self):
        verdict = "**Adversarial review (model-b, a.b.c, round 2)**\n\n1. a\n2. b\n\n"
        for title in ("## Verified", "**What I verified**", "**Verification**", "**Checks**", "Unverified:", "Not verified:",
                      "**Verified**: ran it", "**Checks on 1111111**: ran it"):
            self.assertEqual(flow.finding_numbers(f"{verdict}{title}\n3. ran"), ["1", "2"], title)

    def test_this_repository_requires_them(self):
        config = json.loads((ROOT / ".harness" / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["merge_gate"]["nit_findings"], "require")


class DeferredNitTests(unittest.TestCase):
    """The points deferred from the review of #344 (#345)."""

    ROWS = ("1111111 work", "2222222 nits: wording")

    def test_a_review_comment_on_a_head_removed_by_force_push_counts(self):
        self.assertEqual(count(["1111111 work"], review_comments=[inline("9999999")])[0], 1)

    def test_the_nits_prefix_is_read_with_its_colon(self):
        approval = [says("1111111", "APPROVED, with nits")]
        self.assertEqual(count(["1111111 work", "2222222 nitsfile: rename"], approval)[0], 1)

    def test_no_nits_is_not_an_invitation(self):
        approval = [says("1111111", "APPROVED", extra="no nits: clean.")]
        self.assertEqual(count(["1111111 work", "2222222 more"], approval)[0], 0)

    def test_request_changes_on_a_covered_head_answered_by_nits_is_a_cycle(self):
        approval = [says("1111111", "APPROVED, with nits")]
        review = {"state": "CHANGES_REQUESTED", "commit_id": sha("1111111"), "author_association": "OWNER",
                  "user": {"login": "maintainer", "type": "User"}, "submitted_at": "2026-12-01T11:00:00Z", "body": ""}
        self.assertEqual(count(self.ROWS, approval)[0], 0)
        self.assertEqual(count(self.ROWS, approval, reviews=[review])[0], 1)
        bot = says("1111111", kind="AI", association="NONE", user="Bot", at="2026-12-01T11:00:00Z")
        self.assertEqual(count(self.ROWS, approval + [bot])[0], 1)

    def test_leading_zeros_do_not_turn_a_count_into_zero(self):
        items = [{"body": "**Adversarial review (m): APPROVED** — head 1111111 · unverified: 0000000003"}]
        self.assertEqual(flow.review_events({"comments": items})[0]["unverified"], 3)

    def test_a_section_about_what_was_verified_is_not_a_findings_section(self):
        for title in ("## Details of what I verified", "## High-level checks", "**Details: what I have checked**",
                      "## Low-level checks"):
            body = f"## Findings\n1. a\n\n{title}\n3. ran"
            self.assertEqual(flow.finding_numbers(body), ["1"], title)
        for title in ("## Findings (each verified)", "## Findings I verified",
                      "## Findings (reproduced; I checked each)"):
            self.assertEqual(flow.finding_numbers(f"{title}\n1. a\n2. b"), ["1", "2"], title)

    def test_cycle_go_takes_a_whole_number_only(self):
        for text, ok in (("/cycle-go 4.0 ok", False), ("/cycle-go 4x ok", False), ("/cycle-go 4 ok", True),
                         ("/cycle-go 4\tok", True), ("/cycle-go 4: ok", True), ("/cycle-go 4, ok", True),
                         ("/cycle-go 4:ok", True), ("/cycle-go 4,5 ok", False), ("/cycle-go 4. ok", True), ("/cycle-go 4; ok", True),
                         ("/cycle-go 4) ok", True), ("/cycle-go 4-ok", True), ("/cycle-go 4.5 ok", False),
                         ("/cycle-go 4-5 ok", False), ("/cycle-go 4.", False)):
            go, _ = mg.find_cycle_go([over.override(text)], 4, mg.DEFAULTS, lambda login: "admin")
            self.assertEqual(go is not None, ok, text)
            if ok:
                self.assertEqual(go[2], "ok", text)

    def test_the_hint_is_about_the_verdict_when_the_verdict_is_what_is_wrong(self):
        restarts = "## Findings\n1. a\n\nEarlier:\n\n1. c"
        for message, verdict in (("nits: wording", restarts), ("nits: [1] wording", "Nits: wording.")):
            self.assertEqual(mg.nit_gap(message, verdict)[1], mg.VERDICT_HINT, message)


class HugeNumberTests(unittest.TestCase):
    """The same class of failure elsewhere: int() raises on more than 4300 digits, whoever wrote them."""

    def test_no_script_fails_on_a_number_written_in_a_body(self):
        huge = "9" * 5000
        for name, call, expected in (
                ("pr-issue-line", lambda m: m.parse(f"Closes #{huge}\nRefs #7"), {"closes": [], "refs": [7]}),
                ("doc-steward", lambda m: m.markers(f"Folded: #{huge} #8\n")[1], [8]),
                ("issue-reconcile", lambda m: m.REF_RE.findall(f"#{huge} #9"), ["9"])):
            self.assertEqual(call(load(name.replace("-", "_") + "_huge", ROOT / "scripts" / f"{name}.py")), expected, name)

    def test_the_dashboard_keeps_a_huge_count_as_a_large_one(self):
        huge = "9" * 5000
        items = [{"body": f"**Adversarial review (m): APPROVED** — head 1111111 · unverified: {huge}"},
                 {"body": f"Actionable comments posted: {huge}", "user": {"login": "coderabbitai[bot]"}}]
        events = flow.review_events({"comments": items})
        self.assertEqual([events[0]["unverified"], events[1]["problem"]], [999999999, True])


class OrchStateCycleTests(unittest.TestCase):
    def state(self, change=None, config=None, argv=("--issue", "100", "--print")):
        orch = load("test_orch_state_shared", HERE / "test_orch_state.py")
        http = orch.FakeGitHub()
        if change:
            change(http)
        with tempfile.TemporaryDirectory() as tmp:
            if config:
                (pathlib.Path(tmp) / ".harness").mkdir()
                (pathlib.Path(tmp) / ".harness" / "config.json").write_text(config, encoding="utf-8")
            return orch.run(["--root", tmp, *argv], http)

    def test_one_pull_request_that_cannot_be_counted_does_not_stop_the_others(self):
        pulls = "/repos/acme/app/pulls?state=open&per_page=100&page=1"

        def hostile(http):
            p = next(p for p in http.responses[pulls] if p["number"] == 40)
            p["body"] = (p.get("body") or "") + "\nReplaces #" + "9" * 5000

        def broken(http):
            http.responses["/repos/acme/app/pulls/40/comments?per_page=100&page=1"] = [None]
        for change, note in ((hostile, False), (broken, True)):
            code, out = self.state(change)
            self.assertEqual(code, 0, out[-300:])
            lines = [x for x in out.splitlines() if x.startswith("- #4")]
            self.assertEqual(len(lines), 5, out)
            self.assertEqual(["correction cycles not counted" in x for x in lines],
                             [note and x.startswith("- #40 ") for x in lines], out)

    def test_commits_that_cannot_be_read_do_not_stop_the_state(self):
        def change(http):   # #44 is ready: its reviews are read first, then its commits for the count
            http.responses["/repos/acme/app/pulls/44/commits?per_page=100&page=1"] = {"message": "Server Error"}
        code, out = self.state(change)
        self.assertEqual(code, 0, out[-300:])
        self.assertEqual([x[:6] for x in out.splitlines() if "correction cycles not counted" in x], ["- #44 "], out)

    def test_a_replaced_pull_request_that_cannot_be_read_is_not_a_partial_count(self):
        def change(http):
            p = next(p for p in http.responses["/repos/acme/app/pulls?state=open&per_page=100&page=1"] if p["number"] == 40)
            p["body"] = (p.get("body") or "") + "\nReplaces #987654"
        code, out = self.state(change)
        self.assertEqual(code, 0, out[-300:])
        self.assertEqual([x[:6] for x in out.splitlines() if "correction cycles not counted" in x], ["- #40 "], out)

    def test_the_pull_requests_left_out_are_counted_and_not_read(self):
        read = []

        def many(http):
            drafts = [{"number": n, "title": "t", "draft": True, "body": "", "created_at": "2026-11-01T09:00:00Z",
                       "html_url": "u", "head": {"sha": f"{n:040d}"}} for n in range(201, 226)]
            http.responses["/repos/acme/app/pulls?state=open&per_page=100&page=1"] = drafts
            inner = http.responses

            class Log(dict):
                def __contains__(self, path):
                    read.append(path)
                    return True

                def __getitem__(self, path):
                    return inner.get(path, [])
            http.responses = Log()
        code, out = self.state(many)
        self.assertEqual(code, 0, out)
        self.assertIn("- … and 5 older, their correction cycles not shown: [open PRs]", out)
        numbers = {int(p.split("/pulls/")[1].split("/")[0]) for p in read if "/pulls/" in p}
        self.assertEqual(numbers, set(range(206, 226)))

    def test_an_unreadable_config_does_not_stop_a_state_whose_issue_is_given(self):
        self.assertEqual(self.state(config="{")[0], 0)
        code, out = self.state(config="{", argv=("--print",))
        self.assertEqual(code, 2)
        self.assertIn("unreadable", out)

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
