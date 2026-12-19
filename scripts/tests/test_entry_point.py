"""Tests of the entry-point rule (#250): a user-facing change is reachable from the product's real entry point, each
criterion is tested at its own level, a screen ships with its entry point, and the reviewer reports a missing one.
The rules are prose, so these tests only check that the wording is present where an agent reads it."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
FORMS = "templates/.github/ISSUE_TEMPLATE"


def read(path):
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


class EntryPointWordingTests(unittest.TestCase):
    def test_methodology_defines_the_entry_point_criterion_and_done(self):
        text = read("docs/METHODOLOGY.md")
        section = text.split("## 2 bis.", 1)[1].split("## 2 ter.", 1)[0]
        self.assertIn("real entry point", section)
        self.assertIn("reachable from the product's real entry point", section)
        self.assertIn("same issue, or in the same lot or batch", section)
        self.assertIn("wire it later", section)

    def test_methodology_tests_each_criterion_at_its_own_level(self):
        section = read("docs/METHODOLOGY.md").split("## 2 ter.", 1)[1].split("## 3.", 1)[0]
        self.assertIn("at its own level", section)
        self.assertIn("never counts for a user-path criterion", section)

    def test_methodology_keeps_screen_and_entry_point_in_one_lot(self):
        lots = read("docs/METHODOLOGY.md").split("## 5. Lots", 1)[1].split("## 6.", 1)[0]
        self.assertIn("Screen and entry point** reach the integration branch together (§2 bis)", lots)

    def test_intent_skill_carries_the_rules(self):
        skill = read("plugins/harness/skills/intent/SKILL.md")
        for phrase in ("real entry point", "own level", "reachable from the product's real entry point", "wire it later",
                       "same lot or batch"):
            self.assertIn(phrase, skill)

    def test_forms_carry_the_rules(self):
        for form in ("feature.yml", "task.yml"):
            text = read(f"{FORMS}/{form}")
            self.assertIn("real entry point", text, form)
            self.assertIn("own level", text, form)
        self.assertIn("reachable from the product's real entry point", read(f"{FORMS}/feature.yml"))
        self.assertIn("reachable from it when done", read(f"{FORMS}/task.yml"))

    def test_inventory_count_check_matches_the_summary(self):
        text = (ROOT / "docs/lessons-inventory.md").read_text(encoding="utf-8")
        rows = len(re.findall(r"^\| L\d+ \|", text.split("## 1.", 1)[1].split("Count check", 1)[0], re.M))
        total = re.search(r"Count check:.*total (\d+)", text).group(1)
        self.assertEqual(int(total), rows)
        self.assertIn(f"**{rows} `judgment` rows**", text)

    def test_reviewer_reports_a_missing_entry_point(self):
        text = read("plugins/harness/agents/adversarial-reviewer.md")
        self.assertIn("how the user reaches it", text)
        self.assertIn("missing entry point is a finding", text)

    def test_orchestration_checks_the_path_before_asking_the_operator(self):
        text = read("docs/ORCHESTRATION.md")
        self.assertIn("Before asking the operator to act on a device or in production", text)
        self.assertIn("exact path", text)

    def test_lessons_record_the_class(self):
        text = read("docs/LESSONS.md")
        self.assertIn("entry point that exposes it", text)
        self.assertIn("never stands for a user-path criterion", text)


if __name__ == "__main__":
    unittest.main()
