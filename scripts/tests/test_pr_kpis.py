"""Tests of scripts/pr-kpis.py: the friction KPI block of a PR and the bottleneck report (no network, fixed clock).

Run: python3 -m unittest discover -s scripts/tests -p 'test_*.py'
"""
import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


kp = load("pr_kpis", "pr-kpis.py")
fm = load("flow_metrics_for_kpis", "flow-metrics.py")

NOW = "2026-11-20T12:00:00Z"
BLOCK = "```kpis\nreview_rounds: 2\nrelaunches: 1\ntokens: 1800000\ncost_usd: 6.40\n```"


def body(block=BLOCK):
    return f"Closes #1\nClaim: p.o.lot.x\n\n**Problem**: …\n\n{block}\n\nAuthor model: A · reviewer: B\n"


def merged_pull(n, block=BLOCK, ref=None, created="2026-11-18T08:00:00Z", merged="2026-11-19T20:00:00Z",
                ready=None, comments=(), reviews=()):
    return {"number": n, "title": f"PR {n}", "state": "closed", "draft": False, "head": {"ref": ref or f"lot/{n}"},
            "body": body(block) if block is not None else "Closes #1\n", "created_at": created, "merged_at": merged,
            "updated_at": merged, "html_url": f"https://github.com/o/r/pull/{n}",
            "events": [{"event": "ready_for_review", "created_at": ready}] if ready else [],
            "comments": [{"body": c, "created_at": "2026-11-19T10:00:00Z", "user": {"login": "x"}} for c in comments],
            "reviews": list(reviews)}


def run(branch, sha, attempt=1, conclusion="success", event="pull_request"):
    return {"head_branch": branch, "head_sha": sha, "run_attempt": attempt, "conclusion": conclusion, "event": event,
            "workflow_id": 1, "id": hash((branch, sha, attempt)) % 10**6}


VERDICT = "**Adversarial review (sonnet): {}** — head abc1234"


class Parse(unittest.TestCase):
    def test_block_values(self):
        self.assertEqual(kp.parse_block(body()),
                         {"review_rounds": 2, "relaunches": 1, "tokens": 1800000, "cost_usd": 6.4})

    def test_no_block(self):
        self.assertIsNone(kp.parse_block("Closes #1\nno block here"))

    def test_minimal_block(self):
        self.assertEqual(kp.parse_block("```kpis\nreview_rounds: 1\nrelaunches: 0\n```"),
                         {"review_rounds": 1, "relaunches": 0})

    def test_unknown_key_refused(self):
        with self.assertRaisesRegex(ValueError, "unknown key"):
            kp.parse_block("```kpis\nreview_rounds: 1\nrelaunches: 0\nreruns: 2\n```")

    def test_missing_required_key_refused(self):
        with self.assertRaisesRegex(ValueError, "relaunches"):
            kp.parse_block("```kpis\nreview_rounds: 1\n```")

    def test_bad_values_refused(self):
        for line in ("relaunches: -1", "relaunches: two", "relaunches: 1.5", "relaunches: true", "cost_usd: -2",
                     "cost_usd: nan", "tokens: 1e6"):
            fields = {"review_rounds": "1", "relaunches": "0"}
            key, value = line.split(": ")
            fields[key] = value
            block = "```kpis\n" + "".join(f"{k}: {v}\n" for k, v in fields.items()) + "```"
            with self.subTest(line=line), self.assertRaises(ValueError):
                kp.parse_block(block)

    def test_duplicate_key_and_two_blocks_refused(self):
        with self.assertRaisesRegex(ValueError, "twice"):
            kp.parse_block("```kpis\nreview_rounds: 1\nreview_rounds: 2\nrelaunches: 0\n```")
        with self.assertRaisesRegex(ValueError, "several"):
            kp.parse_block(BLOCK + "\n\n" + BLOCK)

    def test_unclosed_block_refused(self):
        with self.assertRaisesRegex(ValueError, "not closed"):
            kp.parse_block("```kpis\nreview_rounds: 1\nrelaunches: 0\n")

    def test_block_inside_html_comment_ignored(self):
        """The commented example of the PR template is not a block: an unfilled template never counts."""
        self.assertIsNone(kp.parse_block("<!-- example:\n" + BLOCK + "\n-->"))

    def test_crlf_and_comment_lines(self):
        self.assertEqual(kp.parse_block("```kpis\r\n# from /cost\r\nreview_rounds: 1\r\nrelaunches: 0\r\n```"),
                         {"review_rounds": 1, "relaunches": 0})


class Reuse(unittest.TestCase):
    def test_tested_pushes_is_flow_metrics_rule(self):
        """CI-tested pushes come from flow-metrics.py: distinct SHAs of non-skipped, non-cancelled PR runs."""
        runs = [run("a", "s1"), run("a", "s1"), run("a", "s2", conclusion="cancelled"), run("a", "s3", event="push"),
                run("b", "t1", conclusion="skipped"), run("a", "s4", conclusion="failure")]
        self.assertEqual(fm.tested_pushes(runs), {"a": {"s1", "s4"}})
        self.assertEqual(kp.flow.tested_pushes(runs), fm.tested_pushes(runs))


class Analyse(unittest.TestCase):
    def data(self):
        return {
            "pulls": [
                # Block, re-run, ready event: waited 12 h from ready to merge
                merged_pull(1, ready="2026-11-19T08:00:00Z"),
                # No block: rounds from the traced verdicts (2), wait from creation (never a draft)
                merged_pull(2, block=None, created="2026-11-17T00:00:00Z", merged="2026-11-19T00:00:00Z",
                            comments=[VERDICT.format("CHANGES REQUESTED"), VERDICT.format("APPROVED")]),
                # Loop: 5 rounds, 8 tested pushes, 2 relaunches
                merged_pull(3, block="```kpis\nreview_rounds: 5\nrelaunches: 2\ntokens: 200000\n```",
                            ready="2026-11-19T18:00:00Z"),
                # Merged before the window: left out
                merged_pull(4, merged="2026-10-01T00:00:00Z", created="2026-09-30T00:00:00Z"),
                # Open PR: left out
                {**merged_pull(5), "state": "open", "merged_at": None},
                # Malformed block: reported, counted as no block
                merged_pull(6, block="```kpis\nrelaunches: x\n```", ready="2026-11-19T08:00:00Z"),
            ],
            "runs": [run("lot/1", "a1"), run("lot/1", "a2", attempt=3)]
                    + [run("lot/3", f"c{i}") for i in range(8)],
        }

    def report(self, enabled=True, **kw):
        return kp.analyse(self.data(), fm.parse_time(NOW), enabled=enabled, **kw)

    def test_per_pr_values_and_sources(self):
        r = self.report()
        rows = {p["number"]: p for p in r["prs"]}
        self.assertEqual(sorted(rows), [1, 2, 3, 6])
        self.assertEqual(rows[1]["review_rounds"], {"value": 2, "source": "block"})
        self.assertEqual(rows[1]["ci_pushes"], 2)
        self.assertEqual(rows[1]["reruns"], 2)
        self.assertEqual(rows[1]["ready_to_merge_hours"], 12.0)
        self.assertEqual(rows[1]["tokens"], 1800000)
        self.assertEqual(rows[2]["review_rounds"], {"value": 2, "source": "verdicts"})
        self.assertIsNone(rows[2]["relaunches"])
        self.assertEqual(rows[2]["ready_to_merge_hours"], 48.0)
        self.assertEqual(rows[3]["ci_pushes"], 8)
        self.assertIn("relaunches", rows[6]["block_error"])
        self.assertFalse(rows[6]["block"])

    def test_totals(self):
        r = self.report()
        t = r["totals"]
        self.assertEqual(t["prs"], 4)
        self.assertEqual(t["with_block"], 2)
        self.assertEqual(t["relaunches"], 3)
        self.assertEqual(t["tokens"], 2000000)
        self.assertEqual(t["tokens_prs"], 2)
        self.assertEqual(t["cost_usd"], 6.4)
        self.assertEqual(t["tokens_on_relaunched_percent"], 100)

    def test_bottlenecks_ranked(self):
        r = self.report()
        by = {b["signal"]: b for b in r["bottlenecks"]}
        self.assertEqual(by["review_rounds"]["prs"], [3])
        self.assertEqual(by["ci_pushes"]["prs"], [3])
        self.assertEqual(by["reruns"]["prs"], [1])
        self.assertEqual(by["relaunches"]["prs"], [3])
        self.assertEqual(by["ready_to_merge"]["prs"], [2])
        self.assertEqual(sorted(by["no_block"]["prs"]), [2, 6])
        self.assertEqual(r["bottlenecks"][0]["signal"], "no_block")   # most PRs first
        self.assertEqual(r["status"], "🔴")   # half the PRs or more on one signal (from 3 PRs)

    def test_off_no_block_is_not_a_bottleneck(self):
        """Option off: blocks are not expected, so their absence is not reported; derived KPIs still are."""
        r = self.report(enabled=False)
        signals = {b["signal"] for b in r["bottlenecks"]}
        self.assertNotIn("no_block", signals)
        self.assertIn("ci_pushes", signals)
        self.assertFalse(r["enabled"])

    def test_green_when_nothing(self):
        data = {"pulls": [merged_pull(1, merged="2026-11-19T20:00:00Z", ready="2026-11-19T19:00:00Z",
                                      block="```kpis\nreview_rounds: 1\nrelaunches: 0\n```")],
                "runs": [run("lot/1", "a1")]}
        r = kp.analyse(data, fm.parse_time(NOW), enabled=True)
        self.assertEqual(r["bottlenecks"], [])
        self.assertEqual(r["status"], "🟢")

    def test_last_ready_event_before_merge(self):
        p = merged_pull(1, ready="2026-11-19T08:00:00Z")
        p["events"] = [{"event": "ready_for_review", "created_at": "2026-11-18T09:00:00Z"},
                       {"event": "convert_to_draft", "created_at": "2026-11-18T10:00:00Z"},
                       {"event": "ready_for_review", "created_at": "2026-11-19T08:00:00Z"}]
        r = kp.analyse({"pulls": [p], "runs": []}, fm.parse_time(NOW), enabled=True)
        self.assertEqual(r["prs"][0]["ready_to_merge_hours"], 12.0)

    def test_markdown_names_sources(self):
        md = kp.render_markdown(self.report(), "o/r")
        self.assertIn("# Friction KPIs: o/r", md)
        for needle in ("block", "verdicts", "#3", "Ready → merge", "flow-metrics.py"):
            self.assertIn(needle, md)


class Config(unittest.TestCase):
    def test_enabled_reads_config(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "config.json"
            self.assertFalse(kp.load_enabled(str(path)))   # missing file: off
            path.write_text(json.dumps({"pr_kpis": {"enabled": True}}))
            self.assertTrue(kp.load_enabled(str(path)))
            path.write_text(json.dumps({"pr_kpis": {"enabled": "yes"}}))
            with self.assertRaises(ValueError):
                kp.load_enabled(str(path))
            path.write_text(json.dumps({"pr_kpis": {"enabled": False, "extra": 1}}))
            with self.assertRaises(ValueError):
                kp.load_enabled(str(path))


class Collect(unittest.TestCase):
    def test_reads_only_merged_prs_in_window(self):
        calls = []
        pulls = [merged_pull(1), merged_pull(4, merged="2026-10-01T00:00:00Z"), {**merged_pull(5), "merged_at": None}]
        for p in pulls:
            for k in ("events", "comments", "reviews"):
                p.pop(k)

        def gh(path):
            calls.append(path)
            if path.startswith("repos/o/r/pulls?"):
                return pulls
            return []
        data = kp.collect("o/r", 14, fm.parse_time(NOW), gh=gh)
        self.assertEqual([p["number"] for p in data["pulls"]], [1])
        self.assertEqual(sorted(c.split("?")[0] for c in calls),
                         sorted(["repos/o/r/pulls", "repos/o/r/actions/runs", "repos/o/r/issues/1/events",
                                 "repos/o/r/issues/1/comments", "repos/o/r/pulls/1/reviews"]))


class Cli(unittest.TestCase):
    def run_main(self, *argv, stdin=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = kp.main(list(argv))
        return code, out.getvalue()

    def test_check(self):
        with tempfile.TemporaryDirectory() as d:
            good, bad, none = (pathlib.Path(d) / n for n in ("good", "bad", "none"))
            good.write_text(body())
            bad.write_text(body("```kpis\nrelaunches: 0\n```"))
            none.write_text("Closes #1\n")
            self.assertEqual(self.run_main("--check", str(good))[0], 0)
            self.assertEqual(self.run_main("--check", str(bad))[0], 1)
            self.assertEqual(self.run_main("--check", str(none))[0], 0)
            self.assertEqual(self.run_main("--check", str(none), "--require")[0], 1)

    def test_report_from_input(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "data.json"
            path.write_text(json.dumps(Analyse().data()))
            code, out = self.run_main("--input", str(path), "--now", NOW, "--format", "json",
                                      "--config", str(pathlib.Path(d) / "missing.json"))
            self.assertEqual(code, 0)
            self.assertFalse(json.loads(out)["enabled"])


class OptIn(unittest.TestCase):
    """Off by default: the seeded config, the PR template and the skills change nothing until a project opts in."""

    def test_seeded_config_off(self):
        config = json.loads((ROOT / "templates" / ".harness" / "config.json").read_text())
        self.assertIs(config["pr_kpis"]["enabled"], False)

    def test_template_block_is_commented(self):
        text = (ROOT / "templates" / ".github" / "pull_request_template.md").read_text()
        self.assertIn("```kpis", text)
        self.assertIsNone(kp.parse_block(text))

    def test_docs_and_skill_point_to_the_option(self):
        self.assertIn("pr_kpis", (ROOT / "plugins/harness/skills/lot-finish/SKILL.md").read_text())
        self.assertIn("pr-kpis.py", (ROOT / "docs/FINOPS.md").read_text())
        self.assertIn("| `pr_kpis.enabled`", (ROOT / "docs/ADOPTION.md").read_text())
        manifest = (ROOT / "harness.manifest").read_text()
        self.assertRegex(manifest, r"copy\s+scripts/pr-kpis\.py\s+\.harness/scripts/pr-kpis\.py")


if __name__ == "__main__":
    unittest.main()
