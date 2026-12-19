"""Security-finding details of a compliance review have a defined place (#283), as for the adversarial reviewer: the
verdict between the markers is published, the detail goes after the end marker under "Private details", and
`compliance-review` posts only the verdict block. Output missing a marker is not posted (fail closed), and a run with no
operator writes the detail nowhere. The adversarial path (ORCHESTRATION §3, lot-finish, the AI review workflow) follows
the same rule. A test fails if an agent, a skill or a doc loses one of these."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
AGENTS = ["compliance-" + n for n in
          ("reviewer", "gdpr", "soc2", "eu-ai-act", "nis2", "pci", "iso27001", "tisax", "hds")]
BEGIN, END, PRIVATE = "=====BEGIN VERDICT=====", "=====END VERDICT=====", '"Private details"'
FAIL_CLOSED = "if either marker is missing, post nothing from that output and ask the reviewer to answer again"
NO_OPERATOR = ("keep the detail out of every written artefact (child report, handoff, commit message) and return only "
               '"security finding, detail withheld"')
STEP4 = (f"Post each verdict on the PR: only the text between `{BEGIN}` and `{END}`, stripped of anything after it; "
         f"{FAIL_CLOSED}. The {PRIVATE} of a security finding go to the operator (or the project's SECURITY.md "
         "channel), never in the PR, an issue, a commit or a log; without either, stop, " + NO_OPERATOR
         + " (REVIEW-ROUNDS §Traceability).")
STEP5 = "for the owner's decision (accepted risk = ADR); a security finding: no issue, the operator decides."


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
                               f"the `Agent:` line included, between the lines `{BEGIN}` and `{END}`",
                               f"the detail **after** `{END}`, under {PRIVATE}, never between the markers; "
                               "the other findings stay between the markers"):
                    self.assertIn(needle, text)

    def test_compliance_review_posts_only_the_verdict_block(self):
        text = read("plugins/harness/skills/compliance-review/SKILL.md")
        for needle in (STEP4, STEP5):
            self.assertIn(needle, text)

    def test_review_rounds_is_the_single_rule(self):
        text = read("docs/REVIEW-ROUNDS.md")
        for needle in (BEGIN, END, PRIVATE, "the author posts only the text between the markers", NO_OPERATOR,
                       "operator in the session (or through the project's SECURITY.md channel), never in a PR, an issue, "
                       "a commit or a log.",
                       "word for word (the text between the verdict markers, see the security point below)"):
            self.assertIn(needle, text)
        self.assertIn(FAIL_CLOSED, text.lower())
        self.assertIn("REVIEW-ROUNDS §Traceability", read("plugins/harness/skills/compliance-review/SKILL.md"))

    def test_company_agents_keep_the_markers(self):
        text = read("docs/COMPLIANCE.md")
        self.assertIn(f"Keep the response format of §3, the verdict markers and the {PRIVATE} section included,", text)
        self.assertIn(f"Each agent wraps its verdict between `{BEGIN}` and `{END}`; only that text is posted.", text)
        self.assertIn("output missing a marker is not posted (REVIEW-ROUNDS §Traceability)", text)

    def test_adversarial_path_follows_the_same_rule(self):
        orch = read("docs/ORCHESTRATION.md").replace("> ", "")
        self.assertIn(f"Wrap the verdict between the lines `{BEGIN}` and `{END}`; only that text is published.", orch)
        self.assertIn(f"the detail after `{END}`, under {PRIVATE}, never between the markers; the other findings stay "
                      "between the markers.", orch)
        finish = read("plugins/harness/skills/lot-finish/SKILL.md")
        self.assertIn("Post on the PR only its verdict block, nothing if a marker is missing (REVIEW-ROUNDS "
                      "§Traceability).", finish)
        ci = read(".github/workflows/ai-review.yml")
        self.assertIn('detail withheld; re-run the review in a session', ci)
        self.assertNotIn("sent privately", ci)
        self.assertNotIn("details sent", ci)


if __name__ == "__main__":
    unittest.main()
