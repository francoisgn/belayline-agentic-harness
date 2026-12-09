"""Tests of scripts/merge-gate.py, #234: the `review: bypass` label, bounded to doc-only diffs (offline, injected HTTP).

Run: python3 -m unittest discover -s scripts/tests -p 'test_*.py'
"""
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("test_merge_gate_shared_bypass", HERE / "test_merge_gate.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
mg, REPO, HEAD = base.mg, base.REPO, base.HEAD
APPROVAL = "adversarial review APPROVED on the head"
BODY = base.BODY.replace("reviewer: opus (app.orc.rev.7)", "reviewer: none (review: bypass)")


def state(files, labels=("review: bypass",), comments=(), changed=None, **over):
    s = base.state(comments=list(comments), **over)
    entries = [f if isinstance(f, dict) else {"filename": f} for f in files]
    s["pull"] = dict(s["pull"], labels=[{"name": n} for n in labels], body=BODY,
                     changed_files=len(entries) if changed is None else changed)
    s["files"] = entries
    return s


def fake_http(s):
    inner = base.fake_http(s)

    def http(path, payload=None):
        if path.startswith(f"/repos/{REPO}/pulls/12/files?"):
            return s["files"] if path.endswith("page=1") else []
        return inner(path, payload)
    return http


def gate(s, config=None):
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        cfg = pathlib.Path(tmp) / "config.json"
        if config is not None:
            cfg.write_text(json.dumps(config), encoding="utf-8")
        code = mg.run(["12", "--config", str(cfg)], http=fake_http(s), env=base.ENV, out=out)
    return code, out.getvalue()


class BypassTests(unittest.TestCase):
    def test_a_readme_only_pr_with_the_label_may_merge_without_a_verdict(self):
        code, out = gate(state(["README.md", "docs/usage/setup.md", "docs/img/flow.png", "app/README.md"]))
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
        self.assertIn("review bypassed (label review: bypass)", base.line(out, APPROVAL))
        self.assertIn("\nbypass    ", out)   # the line the workflow reads to record the bypass

    def test_without_the_label_a_doc_only_pr_still_needs_a_verdict(self):
        code, out = gate(state(["README.md"], labels=()))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)

    def test_the_label_does_not_cover_code(self):
        code, out = gate(state(["README.md", "app/main.py"]))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("app/main.py", base.line(out, APPROVAL))
        self.assertIn("/merge-override", base.line(out, APPROVAL))

    def test_agent_instructions_are_always_reviewed(self):
        for path in ("CLAUDE.md", "AGENTS.md", "app/CLAUDE.md", ".claude/skills/x/SKILL.md", ".harness/docs/ESSENTIALS.md",
                     "agents.md", "Claude.md", "docs/CLAUDE.local.md", "GEMINI.md", "plugins/harness/skills/x/SKILL.md",
                     "plugins/harness/agents/reviewer.md", ".github/ISSUE_TEMPLATE/bug.md", ".github/copilot-instructions.md",
                     ".cursor/rules/a.md", "templates/AGENTS.md.block", "docs/SKILL.md"):
            with self.subTest(path=path):
                code, out = gate(state(["README.md", path]))
                self.assertEqual(code, mg.EXIT_NOT_READY, out)
                self.assertIn(path, base.line(out, APPROVAL))

    def test_only_human_docs_by_default(self):
        for path in ("docs/run.sh", "docs/x/deploy.py", "docs/logo.svg", "CONTRIBUTING.md", "notes.md"):
            with self.subTest(path=path):
                code, out = gate(state(["README.md", path]))
                self.assertEqual(code, mg.EXIT_NOT_READY, out)

    def test_a_rename_is_judged_on_its_former_name_too(self):
        for former in ("app.py", "AGENTS.md"):
            with self.subTest(former=former):
                code, out = gate(state([{"filename": "docs/notes.md", "previous_filename": former, "status": "renamed"}]))
                self.assertEqual(code, mg.EXIT_NOT_READY, out)
                self.assertIn(former, base.line(out, APPROVAL))

    def test_a_truncated_file_list_is_not_judged(self):
        code, out = gate(state(["README.md"], changed=3500))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("1 of 3500", base.line(out, APPROVAL))

    def test_a_stale_approval_with_the_label_is_still_stale(self):
        code, out = gate(state(["README.md"], comments=[base.approval(sha=base.OLD)]))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertNotIn("\nbypass    ", out)

    def test_a_security_label_still_blocks(self):
        code, out = gate(state(["README.md"], labels=("review: bypass", "type: security")))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("missing   no security label", out)

    def test_a_changes_requested_verdict_is_not_bypassed(self):
        code, out = gate(state(["README.md"], comments=[base.approval(verdict="CHANGES REQUESTED")]))
        self.assertEqual(code, mg.EXIT_NOT_READY, out)
        self.assertIn("CHANGES REQUESTED", base.line(out, APPROVAL))

    def test_the_paths_come_from_the_config_and_an_empty_list_switches_it_off(self):
        code, out = gate(state(["Notes/Plan.txt"]), config={"merge_gate": {"no_review_paths": ["notes/*"]}})
        self.assertEqual(code, mg.EXIT_MAY_MERGE, out)
        code, out = gate(state(["README.md"]), config={"merge_gate": {"no_review_paths": []}})
        self.assertEqual(code, mg.EXIT_NOT_READY, out)

    def test_an_unreadable_file_list_is_unchecked_not_bypassed(self):
        s = state(["README.md"])
        http = fake_http(s)

        def failing(path, payload=None):
            if "/pulls/12/files?" in path:
                raise mg.FetchError(f"{path}: HTTP 503")
            return http(path, payload)
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            code = mg.run(["12", "--config", str(pathlib.Path(tmp) / "c.json")], http=failing, env=base.ENV, out=out)
        self.assertEqual(code, mg.EXIT_COULD_NOT_CHECK, out.getvalue())


if __name__ == "__main__":
    unittest.main()
