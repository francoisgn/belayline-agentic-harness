"""The seeded workflows pass the adopter's own docs job: `zizmor --min-severity low` (#299).

zizmor's `dangerous-triggers` audit flags every `issue_comment` and `workflow_run` trigger, commented-out ones once a
project uncomments them. Each such trigger line of a template carries the reasoned ignore. The second test runs zizmor
itself when it is installed (CI installs it for its own step only, so it is skipped there).
"""
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

WORKFLOWS = pathlib.Path(__file__).resolve().parents[2] / "templates" / ".github" / "workflows"
TRIGGER_RE = re.compile(r"^  (?:# )?(issue_comment|workflow_run|pull_request_target):")
IGNORE = "# zizmor: ignore[dangerous-triggers]"


class TemplateZizmorTest(unittest.TestCase):
    def test_every_dangerous_trigger_line_carries_its_reasoned_ignore(self):
        seen = []
        for path in sorted(WORKFLOWS.glob("*.yml")):
            lines = path.read_text(encoding="utf-8").splitlines()
            for n, line in enumerate(lines):
                if TRIGGER_RE.match(line):
                    seen.append(f"{path.name}:{n + 1}")
                    self.assertIn(IGNORE, line, f"{path.name}:{n + 1}")
                    self.assertRegex(lines[n - 1], r"^\s*#", f"{path.name}:{n + 1}: no reason above the ignore")
        self.assertTrue(seen)

    @unittest.skipUnless(shutil.which("zizmor"), "zizmor not installed")
    def test_zizmor_passes_on_the_templates_with_the_merge_gate_follow_up_uncommented(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / ".github" / "workflows"
            target.mkdir(parents=True)
            for path in WORKFLOWS.glob("*.yml"):
                text = path.read_text(encoding="utf-8")
                # The adopter's refbump pins by SHA; the template's tags would be reported as unpinned-uses
                text = re.sub(r"(belayline-agentic-harness/\.github/workflows/[\w.-]+)@v[\w.-]+",
                              r"\1@" + "0" * 40, text)
                if path.name == "harness-pr.yml":
                    text = re.sub(r"(?m)^  # (workflow_run:.*|  workflows: .*|  types: \[completed\])$", r"  \1", text)
                    self.assertRegex(text, r"(?m)^  workflow_run:")
                (target / path.name).write_text(text, encoding="utf-8")
            done = subprocess.run(["zizmor", "--offline", "--min-severity", "low", str(target)],
                                  capture_output=True, text=True, check=False, timeout=60)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
