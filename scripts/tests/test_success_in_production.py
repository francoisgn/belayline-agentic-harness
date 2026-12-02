"""Tests of the "Success in production" field and of the opt-in post-merge verification (#167, METHODOLOGY.md §2 bis):
the field is in every place an intent is written; the setting ships off, is documented, and the PR template and
gates keep `Closes #n` as the default while accepting `Refs #n` for the opt-in."""
import importlib.util
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class FieldTests(unittest.TestCase):
    def test_intent_skill_writes_the_field_with_not_applicable(self):
        skill = read("plugins/harness/skills/intent/SKILL.md")
        self.assertIn("### Success in production", skill)
        self.assertIn("Not applicable", skill)

    def test_methodology_lists_the_field_in_the_intent_table(self):
        methodology = read("docs/METHODOLOGY.md")
        section = methodology.split("## 2 bis.", 1)[1].split("## 2 ter.", 1)[0]
        self.assertRegex(section, r"\| `### Success in production` \|")

    def test_issue_forms_carry_the_field(self):
        for form in ("feature.yml", "bug.yml", "task.yml"):
            text = read(f"templates/.github/ISSUE_TEMPLATE/{form}")
            self.assertIn("label: Success in production", text, form)
            self.assertIn("Not applicable", text, form)


class OptInTests(unittest.TestCase):
    def test_setting_ships_off(self):
        config = json.loads(read("templates/.harness/config.json"))
        self.assertIs(config["post_merge_verification"]["enabled"], False)
        self.assertIsInstance(config["post_merge_verification"]["max_checks"], int)

    def test_setting_is_documented_with_its_defaults(self):
        adoption = read("docs/ADOPTION.md")
        row = next((line for line in adoption.splitlines() if line.startswith("| `post_merge_verification.")), "")
        self.assertIn("`false`", row)
        self.assertIn("§2 bis", row)

    def test_methodology_describes_the_opt_in_steps(self):
        section = read("docs/METHODOLOGY.md").split("## 2 bis.", 1)[1].split("## 2 ter.", 1)[0]
        for needle in ("post_merge_verification", "Observability:", "Refs #n", "max_checks", "never a secret"):
            self.assertIn(needle, section, needle)

    def test_agents_template_offers_the_observability_line(self):
        self.assertIn("Observability:", read("templates/AGENTS.md.template"))

    def test_lot_finish_points_to_the_opt_in(self):
        self.assertIn("post_merge_verification", read("plugins/harness/skills/lot-finish/SKILL.md"))

    def test_default_stays_closes_and_refs_passes_the_gates(self):
        self.assertRegex(read("templates/.github/pull_request_template.md"), r"(?m)^Closes #")
        spec = importlib.util.spec_from_file_location("pr_issue_line", ROOT / "scripts" / "pr-issue-line.py")
        issue_line = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(issue_line)
        self.assertEqual(issue_line.issue("Refs #167 — left: success in production"), 167)


if __name__ == "__main__":
    unittest.main()
