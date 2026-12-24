"""The CodeRabbit settings the harness seeds, and its own, keep the bot out of the PR description (#336)."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
FILES = ("templates/.coderabbit.yaml", ".coderabbit.yaml")


def reviews_block(rel):
    """The lines of the top-level `reviews:` mapping."""
    text = (ROOT / rel).read_text(encoding="utf-8")
    m = re.search(r"^reviews:[ \t]*\n((?:(?:[ \t]+.*)?\n)*)", text, re.M)
    return m.group(1) if m else ""


class CodeRabbitConfigTests(unittest.TestCase):
    def test_the_summary_is_not_written_into_the_pr_description(self):
        for rel in FILES:
            with self.subTest(rel):
                self.assertRegex(reviews_block(rel), r"(?m)^  high_level_summary: false\b")

    def test_no_labels_are_applied_by_the_bot(self):
        for rel in FILES:
            with self.subTest(rel):
                self.assertNotRegex(reviews_block(rel), r"(?m)^\s*auto_apply_labels:\s*true\b")


if __name__ == "__main__":
    unittest.main()
