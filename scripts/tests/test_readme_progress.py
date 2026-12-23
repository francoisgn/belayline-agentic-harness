"""Tests of scripts/readme-progress.py on recorded API fixtures (offline: the HTTP function is injected)."""
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("readme_progress", ROOT / "scripts" / "readme-progress.py")
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)
rc_spec = importlib.util.spec_from_file_location("readme_check", ROOT / "scripts" / "readme-check.py")
rc = importlib.util.module_from_spec(rc_spec)
rc_spec.loader.exec_module(rc)

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures" / "readme-progress"
R = "https://github.com/acme/app"
ENV = {"GH_TOKEN": "test-token", "GITHUB_REPOSITORY": "acme/app"}


def fake_http(name):
    """HTTP function answering from a fixture file; an unknown path fails the test loudly."""
    responses = json.loads((FIXTURES / name).read_text(encoding="utf-8"))["responses"]

    def http(path):
        if path not in responses:
            raise AssertionError(f"unexpected request {path}")
        return responses[path]
    return http


def offline(_path):
    raise rp.FetchError("network unreachable")


README = """# App

Intro text that must stay.

<!-- harness:begin progress -->
| Lot | State | Done | Issue / PR |
|---|---|---|---|
| LOT-001 Calculation engine | 🔵 in progress | 1/2 | #1 |
<!-- harness:end progress -->

## Getting started

Untouched too.
"""
CORPUS = json.loads((pathlib.Path(__file__).resolve().parent / "fixtures" / "pr-issue-line" / "bodies.json")
                    .read_text(encoding="utf-8"))["bodies"]   # shared with test_pr_issue_line.py (#148)



class IssueLineTest(unittest.TestCase):
    def test_linked_issues_reads_the_shared_bodies_as_pr_issue_line_does(self):
        for case in CORPUS:
            with self.subTest(case["name"]):
                self.assertEqual(rp.linked_issues(case["body"]), set(case["closes"]) | set(case["refs"]))


class RowsTests(unittest.TestCase):
    def setUp(self):
        kind, self.rows = rp.collect("acme/app", fake_http("epics.json"))
        self.assertEqual(kind, "lot")
        self.by_issue = {r["issue"]: r for r in self.rows}

    def test_one_row_per_epic_pull_requests_skipped(self):
        self.assertEqual([r["issue"] for r in self.rows], [1, 2, 3, 4, 5, 6, 7, 8])

    def test_all_sub_issues_closed_is_shipped(self):
        row = self.by_issue[1]
        self.assertEqual((row["state"], row["done"], row["total"]), ("🟢 shipped", 2, 2))
        self.assertEqual(row["pulls"], [(31, f"{R}/pull/31")])

    def test_open_ready_pull_request_is_in_review(self):
        row = self.by_issue[2]
        self.assertEqual((row["state"], row["done"], row["total"]), ("🟠 in review", 1, 2))
        self.assertEqual(row["pulls"], [(32, f"{R}/pull/32")])

    def test_claimed_with_draft_pull_request_is_in_progress(self):
        self.assertEqual(self.by_issue[3]["state"], "🔵 in progress")
        self.assertEqual(self.by_issue[3]["pulls"], [(33, f"{R}/pull/33")])

    def test_blocked_and_needs_decision_are_blocked(self):
        self.assertEqual(self.by_issue[4]["state"], "🔴 blocked")
        self.assertEqual(self.by_issue[5]["state"], "🔴 blocked")

    def test_otherwise_to_do_and_closed_unmerged_pull_request_not_linked(self):
        self.assertEqual(self.by_issue[6]["state"], "⚪ to do")
        self.assertEqual(self.by_issue[6]["pulls"], [])

    def test_epic_without_sub_issue_is_a_leaf_lot_with_its_own_state(self):
        row = self.by_issue[7]   # open, `status: ready`
        self.assertEqual((row["state"], row["done"], row["total"]), ("⚪ to do", 0, 1))

    def test_missing_or_several_status_labels_are_flagged_and_ignored(self):
        # #20 carries `status: claimed` and `status: blocked`: neither is used, the row stays ⚪
        self.assertEqual(self.by_issue[8]["state"], "⚪ to do ⚠ #19: no status label; #20: 2 status labels")

    def test_markdown_rows(self):
        table = rp.render(self.rows, "lot")
        lines = table.splitlines()
        self.assertEqual(lines[0], "| Lot | State | Done | Issue / PR |")
        self.assertIn(f"| LOT-001 Calculation engine | 🟢 shipped | 2/2 | [#1]({R}/issues/1) · [#31]({R}/pull/31) |",
                      lines)
        self.assertIn(f"| LOT-003 Export \\| share | 🔵 in progress | 0/1 | [#3]({R}/issues/3) · [#33]({R}/pull/33) |",
                      lines)

    def test_milestones_when_there_is_no_epic(self):
        kind, rows = rp.collect("acme/app", fake_http("milestones.json"))
        self.assertEqual(kind, "milestone")
        got = [(r["title"], r["state"], r["done"], r["total"]) for r in rows]
        self.assertEqual(got, [("v1.0", "🟢 shipped", 3, 3), ("v1.1", "🔵 in progress", 1, 4),
                               ("v2.0", "⚪ to do", 0, 2), ("Someday", "⚠ no issue", 0, 0)])
        table = rp.render(rows, "milestone")
        self.assertTrue(table.startswith("| Milestone | State | Closed | Link |"))
        self.assertIn(f"| v1.1 | 🔵 in progress | 1/4 | [milestone]({R}/milestone/2) |", table)

    def test_pagination_reads_every_page(self):
        calls = []

        def http(path):
            calls.append(path)
            return [{"n": i} for i in range(100)] if path.endswith("page=1") else [{"n": 100}]
        self.assertEqual(len(rp.paged(http, "/x?per_page=100")), 101)
        self.assertEqual(calls, ["/x?per_page=100&page=1", "/x?per_page=100&page=2"])


class StartedLotTests(unittest.TestCase):
    """A lot with closed sub-issues and nobody on the rest is started, never "to do" (#324)."""
    def row(self, *open_labels, closed=1, epic_status="status: ready"):
        epic = {"number": 60, "title": "M1 Engine", "state": "open", "html_url": f"{R}/issues/60",
                "labels": [{"name": "type: epic"}, {"name": epic_status}]}
        subs = [{"number": 61 + i, "title": f"LOT-{i:03}", "state": "closed", "labels": []} for i in range(closed)]
        subs += [{"number": 80 + i, "title": f"LOT-1{i:02}", "state": "open", "labels": [{"name": label}]}
                 for i, label in enumerate(open_labels)]
        return rp.lot_row(epic, subs, [])["state"]

    def test_closed_sub_issue_and_nobody_on_the_rest_is_in_progress(self):
        self.assertEqual(self.row("status: ready", "status: ready", closed=10), "🔵 in progress")

    def test_waiting_count_is_kept(self):
        self.assertEqual(self.row("status: ready", "status: blocked"), "🔵 in progress (1 waiting)")

    def test_earlier_rules_still_win(self):
        self.assertEqual(self.row("status: blocked"), "🔴 blocked")
        self.assertEqual(self.row("status: ready", epic_status="status: blocked"), "🔴 blocked")
        self.assertEqual(self.row("status: ready", epic_status="status: on-hold"), "⏸ on hold")

    def test_nothing_closed_stays_to_do(self):
        self.assertEqual(self.row("status: ready", closed=0), "⚪ to do")


class LeafLotTests(unittest.TestCase):
    """An epic with no sub-issue is a lot tracked as one issue (#256)."""
    def lot(self, state="open", labels=("type: epic",), pulls=()):
        epic = {"number": 50, "title": "LOT-050 Solo", "state": state, "html_url": f"{R}/issues/50",
                "labels": [{"name": n} for n in labels]}
        return rp.lot_row(epic, [], list(pulls))

    def test_closed_leaf_is_shipped_one_of_one_without_warning(self):
        row = self.lot("closed")
        self.assertEqual((row["state"], row["done"], row["total"]), ("🟢 shipped", 1, 1))

    def test_open_leaf_takes_its_state_from_its_labels(self):
        for label, state in [("status: claimed", "🔵 in progress"), ("status: blocked", "🔴 blocked"),
                             ("status: needs-decision", "🔴 blocked"), ("status: on-hold", "⏸ on hold"),
                             ("status: ready", "⚪ to do")]:
            with self.subTest(label):
                row = self.lot(labels=("type: epic", label))
                self.assertEqual((row["state"], row["done"], row["total"]), (state, 0, 1))

    def test_open_leaf_without_status_label_is_flagged(self):
        self.assertEqual(self.lot()["state"], "⚪ to do ⚠ #50: no status label")

    def test_open_leaf_with_ready_pull_request_is_in_review(self):
        pr = {"number": 60, "state": "open", "draft": False, "html_url": f"{R}/pull/60", "body": "Closes #50"}
        self.assertEqual(self.lot(labels=("type: epic", "status: claimed"), pulls=[pr])["state"], "🟠 in review")

    def collect_rows(self, epics, subs):
        responses = {"/repos/acme/app/issues?labels=type%3A%20epic&state=all&per_page=100&page=1": epics,
                     "/repos/acme/app/pulls?state=all&per_page=100&page=1": []}
        for n in [e["number"] for e in epics]:
            responses[f"/repos/acme/app/issues/{n}/sub_issues?per_page=100&page=1"] = subs.get(n, [])
        return rp.collect("acme/app", lambda path: responses[path])[1]

    @staticmethod
    def mk(n, title="LOT-0 x", state="open", labels=("type: epic",), reason=None):
        return {"number": n, "title": title, "state": state, "state_reason": reason, "html_url": f"{R}/issues/{n}",
                "labels": [{"name": x} for x in labels]}

    def test_leaf_closed_not_planned_or_duplicate_is_not_a_row_but_completed_is_shipped(self):
        epics = [self.mk(1, state="closed", reason="not_planned"), self.mk(2, state="closed", reason="duplicate"),
                 self.mk(3, state="closed", reason="completed")]
        rows = self.collect_rows(epics, {})
        self.assertEqual([(r["issue"], r["state"]) for r in rows], [(3, "🟢 shipped")])

    def test_mixed_epic_with_epic_and_plain_sub_issues_stays_a_row(self):
        lot, plain = self.mk(2, "LOT-002 A"), self.mk(3, "task", labels=("status: ready",))
        rows = self.collect_rows([self.mk(1, "Mixed"), lot], {1: [lot, plain]})
        self.assertEqual([r["issue"] for r in rows], [1, 2])

    def test_nested_umbrellas_are_skipped_down_to_the_lots(self):
        top, mid, lot = self.mk(1, "Top"), self.mk(2, "Mid"), self.mk(3, "LOT-003 A", labels=("type: epic", "status: ready"))
        rows = self.collect_rows([top, mid, lot], {1: [mid], 2: [lot]})
        self.assertEqual([r["issue"] for r in rows], [3])

    def test_umbrella_epic_is_not_a_row_but_its_lot_epics_are(self):
        def issue(n, title, labels):
            return {"number": n, "title": title, "state": "open", "html_url": f"{R}/issues/{n}",
                    "labels": [{"name": x} for x in labels]}
        umbrella = issue(1, "Umbrella", ["type: epic"])
        lot = issue(2, "LOT-002 A", ["type: epic", "status: ready"])
        responses = {
            "/repos/acme/app/issues?labels=type%3A%20epic&state=all&per_page=100&page=1": [umbrella, lot],
            "/repos/acme/app/pulls?state=all&per_page=100&page=1": [],
            "/repos/acme/app/issues/1/sub_issues?per_page=100&page=1": [lot],
            "/repos/acme/app/issues/2/sub_issues?per_page=100&page=1": [],
        }
        kind, rows = rp.collect("acme/app", lambda path: responses[path])
        self.assertEqual((kind, [r["issue"] for r in rows]), ("lot", [2]))


class OnHoldTests(unittest.TestCase):
    EPIC = {"number": 1, "title": "LOT-1", "state": "open", "html_url": f"{R}/issues/1", "labels": [{"name": "type: epic"}]}

    def row(self, *sub_status):
        subs = [{"number": 10 + n, "title": "s", "state": "open", "html_url": "", "labels": [{"name": s}]}
                for n, s in enumerate(sub_status)]
        return rp.lot_row(self.EPIC | {"labels": [{"name": "status: ready"}]}, subs, [])["state"]

    def test_on_hold_is_its_own_state_not_blocked_not_to_do(self):
        self.assertEqual(self.row("status: on-hold"), "⏸ on hold")

    def test_blocked_and_claimed_win_over_on_hold(self):
        self.assertEqual(self.row("status: on-hold", "status: blocked"), "🔴 blocked")
        self.assertEqual(self.row("status: on-hold", "status: claimed"), "🔵 in progress")


class EpicStateTests(unittest.TestCase):
    """An epic is 🔴 only when no open sub-issue can move; blocked siblings of a ready lot are counted, not alarmed."""
    def row(self, *sub_status, epic_status="status: ready"):
        epic = {"number": 1, "title": "M1", "state": "open", "html_url": f"{R}/issues/1",
                "labels": [{"name": "type: epic"}, {"name": epic_status}]}
        subs = [{"number": 10 + n, "title": f"LOT-{n + 1:03d} x", "state": "open", "html_url": "",
                 "labels": [{"name": s}]} for n, s in enumerate(sub_status)]
        return rp.lot_row(epic, subs, [])

    def test_ready_lots_next_to_blocked_ones_is_to_do_with_a_waiting_count(self):
        row = self.row("status: ready", "status: blocked", "status: blocked")
        self.assertEqual(row["state"], "⚪ to do (2 waiting)")

    def test_needs_decision_counts_as_waiting_too(self):
        self.assertEqual(self.row("status: ready", "status: needs-decision")["state"], "⚪ to do (1 waiting)")

    def test_claimed_next_to_blocked_stays_in_progress_with_the_count(self):
        self.assertEqual(self.row("status: claimed", "status: blocked")["state"], "🔵 in progress (1 waiting)")

    def test_no_ready_sub_issue_left_is_blocked(self):
        self.assertEqual(self.row("status: blocked", "status: blocked")["state"], "🔴 blocked")
        self.assertEqual(self.row("status: blocked", "status: on-hold")["state"], "🔴 blocked")

    def test_a_blocked_epic_is_blocked_even_with_a_ready_sub_issue(self):
        self.assertEqual(self.row("status: ready", epic_status="status: blocked")["state"], "🔴 blocked")

    def test_a_sub_issue_without_status_label_is_not_ready(self):
        # `status: ready` is the explicit signal: an unlabelled sub-issue is flagged, never counted as startable
        self.assertTrue(self.row("status: blocked", "status: blocked", "status: ready")["state"].startswith("⚪"))
        self.assertTrue(self.row("status: blocked", "")["state"].startswith("🔴"))


class EpicStateEdgeTests(unittest.TestCase):
    row = EpicStateTests.row
    def test_several_status_labels_on_the_epic_never_choose_the_state(self):
        epic = {"number": 1, "title": "M1", "state": "open", "html_url": "", "labels": [
            {"name": "status: ready"}, {"name": "status: blocked"}]}
        subs = [{"number": 2, "title": "s", "state": "open", "html_url": "", "labels": [{"name": "status: ready"}]}]
        self.assertTrue(rp.lot_row(epic, subs, [])["state"].startswith("⚪ to do ⚠"))

    def test_on_hold_epic_stays_on_hold_next_to_blocked_and_ready_sub_issues(self):
        row = self.row("status: ready", "status: blocked", epic_status="status: on-hold")
        self.assertEqual(row["state"], "⏸ on hold")


class LotsColumnTests(unittest.TestCase):
    """The lot ids of the sub-issues appear in the row, so the generated block satisfies readme-check.py."""
    EPIC = {"number": 1, "title": "M1 Foundations", "state": "open", "html_url": f"{R}/issues/1",
            "labels": [{"name": "type: epic"}, {"name": "status: ready"}]}

    def subs(self, *titles):
        return [{"number": 10 + n, "title": t, "state": "open", "html_url": "", "labels": [{"name": "status: ready"}]}
                for n, t in enumerate(titles)]

    def test_row_lists_the_lot_ids_of_its_sub_issues_once_in_order(self):
        row = rp.lot_row(self.EPIC, self.subs("LOT-002 Screen", "No prefix", "LOT-001 Engine", "LOT-002 again"), [])
        self.assertEqual(row["lots"], ["LOT-002", "LOT-001"])

    def test_column_present_only_when_some_row_names_a_lot(self):
        row = rp.lot_row(self.EPIC, self.subs("LOT-001 Engine", "LOT-003 Sync"), [])
        lines = rp.render([row], "lot").splitlines()
        self.assertEqual(lines[0], "| Lot | State | Done | Lots | Issue / PR |")
        self.assertIn(f"| M1 Foundations | ⚪ to do | 0/2 | LOT-001 · LOT-003 | [#1]({R}/issues/1) |", lines)
        plain = rp.lot_row(self.EPIC, self.subs("Engine"), [])
        self.assertEqual(rp.render([plain], "lot").splitlines()[0], "| Lot | State | Done | Issue / PR |")

    def test_generated_block_passes_readme_check_and_progress_check(self):
        epics = [dict(self.EPIC, number=n, title=f"M{n}", html_url=f"{R}/issues/{n}") for n in (1, 2)]
        subs = {1: self.subs("LOT-001 Engine", "LOT-002 Screen"), 2: self.subs("LOT-003 Sync")}
        responses = {f"/repos/acme/app/issues?labels=type%3A%20epic&state=all&per_page=100&page=1": epics,
                     "/repos/acme/app/pulls?state=all&per_page=100&page=1": []}
        for n in (1, 2):
            responses[f"/repos/acme/app/issues/{n}/sub_issues?per_page=100&page=1"] = subs[n]
        http = responses.__getitem__
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "docs").mkdir()
            (root / "docs/LOTS.md").write_text("| LOT-001 | a |\n| LOT-002 | b |\n| LOT-003 | c |\n", encoding="utf-8")
            (root / "README.md").write_text("# App\n\n<!-- harness:begin progress -->\n| x |\n"
                                            "<!-- harness:end progress -->\n", encoding="utf-8")
            out = io.StringIO()
            self.assertEqual(rp.run(["--readme", str(root / "README.md")], http=http, env=ENV, out=out), 0)
            self.assertEqual(rp.run(["--readme", str(root / "README.md"), "--check"], http=http, env=ENV, out=out), 0)
            gaps = [e for e in rc.check(root) if "progress" in e or "LOTS.md" in e]
            self.assertEqual(gaps, [])


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.readme = pathlib.Path(self.tmp.name) / "README.md"
        self.readme.write_text(README, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, *args, http=None, env=ENV):
        out = io.StringIO()
        code = rp.run(["--readme", str(self.readme), *args], http=http, env=env, out=out)
        return code, out.getvalue()

    def test_write_replaces_only_the_block(self):
        code, _ = self.run_cmd(http=fake_http("epics.json"))
        self.assertEqual(code, 0)
        text = self.readme.read_text(encoding="utf-8")
        before, rest = text.split("<!-- harness:begin progress -->")
        block, after = rest.split("<!-- harness:end progress -->")
        self.assertEqual(before, README.split("<!-- harness:begin progress -->")[0])
        self.assertEqual(after, README.split("<!-- harness:end progress -->")[1])
        self.assertIn("🟢 shipped | 2/2", block)
        self.assertNotIn("🔵 in progress | 1/2", block)

    def test_check_exits_1_on_drift_then_0_once_written(self):
        code, out = self.run_cmd("--check", http=fake_http("epics.json"))
        self.assertEqual(code, 1)
        self.assertIn("🟢 shipped", out)
        self.assertEqual(self.readme.read_text(encoding="utf-8"), README)   # --check never writes
        self.run_cmd(http=fake_http("epics.json"))
        code, out = self.run_cmd("--check", http=fake_http("epics.json"))
        self.assertEqual(code, 0)
        self.assertIn("up to date", out)

    def test_no_token_changes_nothing_and_check_says_could_not_check(self):
        for args in ((), ("--check",)):
            code, out = self.run_cmd(*args, http=fake_http("epics.json"), env={"GITHUB_REPOSITORY": "acme/app"})
            self.assertEqual(code, 2, args)
            self.assertIn("token", out)
            self.assertNotIn("up to date", out)
            self.assertEqual(self.readme.read_text(encoding="utf-8"), README)
        self.assertIn("could not check", out)

    def test_no_network_changes_nothing_and_check_says_could_not_check(self):
        for args in ((), ("--check",)):
            code, out = self.run_cmd(*args, http=offline)
            self.assertEqual(code, 2, args)
            self.assertIn("network unreachable", out)
            self.assertNotIn("up to date", out)
            self.assertEqual(self.readme.read_text(encoding="utf-8"), README)
        self.assertIn("could not check", out)

    def config(self, text):
        path = self.readme.parent / ".harness/config.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_manual_block_is_neither_rewritten_nor_compared(self):
        def http(path):
            self.fail("no request in manual mode")
        self.config('{"readme": {"progress": "manual"}}')
        for args in ((), ("--check",)):
            code, out = self.run_cmd(*args, http=http, env={})
            self.assertEqual(code, 0, args)
            self.assertIn("manual", out)
            self.assertEqual(self.readme.read_text(encoding="utf-8"), README)

    def test_unreadable_config_or_unknown_value_changes_nothing(self):
        # A typo of "manual" must not cost the project its table
        for text in ("{", '{"readme": {"progress": "Manual"}}', '{"readme": {"progress": null}}'):
            with self.subTest(text):
                self.config(text)
                code, out = self.run_cmd(http=fake_http("epics.json"))
                self.assertEqual(code, 2)
                self.assertIn("config.json", out)
                self.assertEqual(self.readme.read_text(encoding="utf-8"), README)

    def test_manual_is_read_from_the_root_for_a_readme_in_a_folder(self):
        self.config('{"readme": {"progress": "manual"}}')
        nested = self.readme.parent / "docs/README.md"
        nested.parent.mkdir()
        nested.write_text(README, encoding="utf-8")
        code = rp.run(["--readme", str(nested)], http=fake_http("epics.json"), env=ENV, out=io.StringIO())
        self.assertEqual((code, nested.read_text(encoding="utf-8")), (0, README))

    def test_other_settings_keep_the_generation(self):
        for text in ('{"readme": {"progress": true}}', '{"readme": false}', "{}"):
            with self.subTest(text):
                self.config(text)
                self.readme.write_text(README, encoding="utf-8")
                self.assertEqual(self.run_cmd(http=fake_http("epics.json"))[0], 0)
                self.assertNotEqual(self.readme.read_text(encoding="utf-8"), README)

    def test_refuses_to_write_without_markers(self):
        text = "# App\n\nNo markers here.\n"
        self.readme.write_text(text, encoding="utf-8")
        for args in ((), ("--check",)):
            code, out = self.run_cmd(*args, http=fake_http("epics.json"))
            self.assertEqual(code, 2, args)
            self.assertIn("harness:begin progress", out)
            self.assertEqual(self.readme.read_text(encoding="utf-8"), text)


if __name__ == "__main__":
    unittest.main()
