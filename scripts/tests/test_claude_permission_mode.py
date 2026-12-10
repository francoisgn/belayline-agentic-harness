"""Every `anthropics/claude-code-action` step pins Claude Code's permission mode (#246).

The action runs Claude in auto mode by default (docs/usage.md of the action: "Opt out if your workflow relies on
`--allowedTools` as a strict list, because auto mode can run other tool calls when the review passes"). A workflow
that relies on its `--allowedTools` list must therefore pass `--permission-mode` explicitly in `claude_args`.
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def action_steps():
    """Yield (workflow name, step text) for each step using anthropics/claude-code-action."""
    for path in WORKFLOWS:
        text = path.read_text(encoding="utf-8")
        for step in re.split(r"(?m)^      - ", text)[1:]:
            if re.search(r"(?m)^\s+uses: anthropics/claude-code-action@", step):
                yield path.name, step


class PermissionModeTest(unittest.TestCase):
    def test_the_action_is_used(self):
        self.assertTrue(list(action_steps()), "no claude-code-action step found: the test checks nothing")

    def test_every_step_pins_the_permission_mode(self):
        for name, step in action_steps():
            args = re.search(r"(?m)^\s+claude_args: [>|]-?\n((?:\s{12,}.*\n?)+)", step)
            self.assertTrue(args, "%s: no claude_args block" % name)
            self.assertRegex(args.group(1), r"--permission-mode (default|acceptEdits|plan)\b",
                             "%s: claude_args has no explicit --permission-mode" % name)


if __name__ == "__main__":
    unittest.main()
