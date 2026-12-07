"""Tests of the "Test plan (TDD)" field (#220): every place an intent is written carries an explicit test plan,
written before the code, required on feature and bug forms, "Not applicable (<reason>)" allowed on a task."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def field_block(form_text, field_id):
    match = re.search(rf"(?ms)^  - type: textarea\n    id: {field_id}\n(.*?)(?=^  - type:|\Z)", form_text)
    return match.group(1) if match else ""


class TestPlanFieldTests(unittest.TestCase):
    def test_issue_forms_carry_the_field(self):
        for form in ("feature.yml", "bug.yml", "task.yml"):
            block = field_block(read(f"templates/.github/ISSUE_TEMPLATE/{form}"), "tests")
            self.assertIn("label: Test plan (TDD)", block, form)

    def test_field_is_required_on_feature_and_bug(self):
        for form in ("feature.yml", "bug.yml"):
            block = field_block(read(f"templates/.github/ISSUE_TEMPLATE/{form}"), "tests")
            self.assertIn("required: true", block, form)

    def test_task_allows_not_applicable(self):
        block = field_block(read("templates/.github/ISSUE_TEMPLATE/task.yml"), "tests")
        self.assertIn("Not applicable", block)

    def test_intent_skill_writes_the_section(self):
        skill = read("plugins/harness/skills/intent/SKILL.md")
        self.assertIn("### Test plan (TDD)", skill)
        self.assertLess(skill.index("### Acceptance criteria"), skill.index("### Test plan (TDD)"))
        self.assertLess(skill.index("### Test plan (TDD)"), skill.index("### Definition of done"))

    def test_methodology_lists_the_section(self):
        self.assertIn("`### Test plan (TDD)`", read("docs/METHODOLOGY.md"))


if __name__ == "__main__":
    unittest.main()
