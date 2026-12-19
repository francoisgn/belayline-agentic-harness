"""Security-finding details of a compliance review have a defined place (#283), as for the adversarial reviewer: the
verdict between the markers is published, the detail goes after the end marker under "Private details", and
`compliance-review` posts only the verdict block. A test fails if an agent or the skill loses one of these."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
AGENTS = ["compliance-" + n for n in
          ("reviewer", "gdpr", "soc2", "eu-ai-act", "nis2", "pci", "iso27001", "tisax", "hds")]
BEGIN, END, PRIVATE = "=====BEGIN VERDICT=====", "=====END VERDICT=====", '"Private details"'


def read(path):
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


class CompliancePrivateDetailsTests(unittest.TestCase):
    def test_every_compliance_agent_is_listed(self):
        found = sorted(p.stem for p in (ROOT / "plugins/harness/agents").glob("compliance-*.md"))
        self.assertEqual(found, sorted(AGENTS))

    def test_agents_wrap_the_verdict_and_keep_details_private(self):
        for name in AGENTS + ["adversarial-reviewer"]:
            with self.subTest(name=name):
                text = read(f"plugins/harness/agents/{name}.md")
                for needle in (BEGIN, END, PRIVATE, "only that text is published",
                               f"the detail **after** `{END}`, under {PRIVATE}, never between the markers"):
                    self.assertIn(needle, text)

    def test_compliance_review_posts_only_the_verdict_block(self):
        text = read("plugins/harness/skills/compliance-review/SKILL.md")
        for needle in (BEGIN, END, PRIVATE, "only the text between", "never in the PR"):
            self.assertIn(needle, text)

    def test_review_rounds_is_the_single_rule(self):
        text = read("docs/REVIEW-ROUNDS.md")
        for needle in (BEGIN, END, PRIVATE, "the author posts only the text between the markers"):
            self.assertIn(needle, text)
        self.assertIn("REVIEW-ROUNDS §Traceability", read("plugins/harness/skills/compliance-review/SKILL.md"))


if __name__ == "__main__":
    unittest.main()
