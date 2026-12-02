"""Tests of scripts/pr-issue-line.py, the one parser of a PR's issue line (CONVENTIONS.md §Pull requests).

The bodies live in fixtures/pr-issue-line/bodies.json, shared with the consumers' tests (merge gate, README
progress, pr-hygiene.yml), so a body one of them accepts is a body all of them read the same way.
"""
import importlib.util
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("pr_issue_line", ROOT / "scripts" / "pr-issue-line.py")
pil = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pil)

BODIES = json.loads((pathlib.Path(__file__).resolve().parent / "fixtures" / "pr-issue-line" / "bodies.json")
                    .read_text(encoding="utf-8"))["bodies"]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class ParseTest(unittest.TestCase):
    def test_shared_bodies(self):
        for case in BODIES:
            with self.subTest(case["name"]):
                self.assertEqual(pil.parse(case["body"]), {"closes": case["closes"], "refs": case["refs"]})

    def test_none_body(self):
        self.assertEqual(pil.parse(None), {"closes": [], "refs": []})

    def test_crlf_body(self):
        self.assertEqual(pil.parse("Refs #1\r\nCloses #2\r\n"), {"closes": [2], "refs": [1]})

    def test_issue_is_the_first_closes_then_the_first_refs(self):
        self.assertEqual(pil.issue("Refs #893 for the context\nCloses #50\n"), 50)
        self.assertEqual(pil.issue("Refs #7, left: docs\n"), 7)
        self.assertIsNone(pil.issue("Direct-PR: typo\n"))

    def test_linked(self):
        self.assertEqual(pil.linked("Refs #893\nCloses #50\nCloses #893\n"), {50, 893})
        self.assertEqual(pil.linked(""), set())

    def test_direct_pr(self):
        self.assertTrue(pil.direct_pr("Direct-PR: typo in README\n"))
        self.assertTrue(pil.direct_pr("text\ndirect-pr:\tsmall fix\n"))
        self.assertFalse(pil.direct_pr("Direct-PR:\n"))
        self.assertFalse(pil.direct_pr("<!-- Direct-PR: <reason> -->\n"))
        self.assertFalse(pil.direct_pr("see Direct-PR: x\n"))


class OneGrammarTest(unittest.TestCase):
    """Every reader of the issue line in the harness uses this module; pr-hygiene.yml (JavaScript) carries the same
    pattern, checked here character for character."""

    def test_no_other_grammar_in_the_scripts(self):
        keywords = re.compile(r"close\[sd\]|\(\?:closes?\||\bcloses\|refs|refs\?\)")
        owners = sorted(p.name for p in (ROOT / "scripts").glob("*.py") if keywords.search(p.read_text(encoding="utf-8")))
        self.assertEqual(owners, ["pr-issue-line.py"])

    def test_pr_hygiene_carries_the_same_pattern(self):
        workflow = read(".github/workflows/pr-hygiene.yml")
        self.assertIn(f"/{pil.PATTERN}/i.test(body)", workflow)
        self.assertIn(f"/{pil.DIRECT_PR_PATTERN}/im.test(body)", workflow)
        self.assertIn(f".replace(/{pil.COMMENT_PATTERN}/g, '')", workflow)

    def test_consumers_load_the_module(self):
        for rel in ("scripts/merge-gate.py", "scripts/readme-progress.py"):
            self.assertIn('"pr-issue-line.py"', read(rel), rel)

    def test_vendored_next_to_its_consumers(self):
        self.assertRegex(read("harness.manifest"),
                         r"(?m)^copy +scripts/pr-issue-line\.py +\.harness/scripts/pr-issue-line\.py *$")

    def test_grammar_stated_in_the_docs(self):
        self.assertIn("pr-issue-line.py", read("docs/CONVENTIONS.md"))
        self.assertIn("CONVENTIONS.md §Pull requests", read("docs/ESSENTIALS.md"))


if __name__ == "__main__":
    unittest.main()
