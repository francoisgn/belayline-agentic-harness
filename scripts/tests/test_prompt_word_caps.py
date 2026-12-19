"""No fixed output size in the reviewer prompts (#266): a word cap makes a model on a large diff merge or drop findings
to fit. The verdict's shape is set by its format; each finding takes one or two lines. Same for the lot-start report."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
AGENTS = ["adversarial-reviewer"] + [
    "compliance-" + n for n in
    ("reviewer", "gdpr", "soc2", "eu-ai-act", "nis2", "pci", "iso27001", "tisax", "hds")]
SIZE = "One or two lines per finding; do not restate the diff."


def read(path):
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


class PromptWordCapTests(unittest.TestCase):
    def test_no_word_cap_in_reviewer_agents(self):
        for name in AGENTS:
            text = read(f"plugins/harness/agents/{name}.md")
            self.assertIsNone(re.search(r"\b\d+ words\b", text), name)

    def test_reviewers_size_by_finding(self):
        for name in AGENTS:
            self.assertIn(SIZE, read(f"plugins/harness/agents/{name}.md"), name)

    def test_lot_start_report_has_no_line_count(self):
        text = read("plugins/harness/skills/lot-start/SKILL.md")
        self.assertNotRegex(text, r"Report in \d+ lines")
        self.assertIn("Report: issues claimed, branch, plan, tier used", text)

    def test_adversarial_reviewer_keeps_entry_point_rule(self):
        self.assertIn("real entry point", read("plugins/harness/agents/adversarial-reviewer.md"))

    def test_usage_documents_the_prompt_audit(self):
        text = read("docs/USAGE.md")
        self.assertIn("/doctor prompt-audit plugins/harness", text)
        self.assertIn("--permission-mode plan", text)


if __name__ == "__main__":
    unittest.main()
