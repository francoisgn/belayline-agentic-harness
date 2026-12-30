"""Tests of the triggers and job conditions of templates/.github/workflows/harness-pr.yml: the merge gate runs on
every event that can change its answer, after the hygiene job, and on a review only for a PR of the same repository.

The `on:` block and the `if:`/`needs:` of the jobs are read as by test_required_checks_metadata.py; each condition is
then evaluated for one event at a time.
"""
import importlib.util
import pathlib
import re
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("required_checks_shared", HERE / "test_required_checks_metadata.py")
meta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(meta)

ROOT = HERE.parents[1]
TEMPLATE = (ROOT / "templates" / ".github" / "workflows" / "harness-pr.yml").read_text(encoding="utf-8")


def evaluate(expression, event_name, payload=None, repository="o/r", cancelled=False):
    """A GitHub `if:` with `==`, `&&`, `||`, `!`, `cancelled()` and `github.*` paths (a missing one is null)."""
    def lookup(match):
        value = {"event_name": event_name, "repository": repository, "event": payload or {}}
        for part in match.group(0).split(".")[1:]:
            value = value.get(part) if isinstance(value, dict) else None
        return repr(value)
    text = re.sub(r"^\$\{\{(.*)\}\}$", r"\1", expression.strip())
    text = re.sub(r"\bgithub(?:\.\w+)+", lookup, text)
    text = text.replace("&&", " and ").replace("||", " or ")
    text = re.sub(r"!(?!=)", " not ", text)
    return bool(eval(text.strip(), {"__builtins__": {}}, {"cancelled": lambda: cancelled}))   # noqa: S307


SAME = {"pull_request": {"head": {"repo": {"full_name": "o/r"}}}}
FORK = {"pull_request": {"head": {"repo": {"full_name": "someone/r"}}}}
EVENTS = (("pull_request", dict(SAME, action="synchronize")), ("pull_request", dict(SAME, action="closed")),
          ("issue_comment", {"issue": {"pull_request": {"url": "u"}}}), ("workflow_run", {}),
          ("pull_request_review", dict(SAME, action="submitted")))


class HarnessPrGateTest(unittest.TestCase):
    def setUp(self):
        self.jobs = meta.job_blocks(TEMPLATE)

    def gate(self, *args, **kwargs):
        return evaluate(meta.condition(self.jobs["gate"]), *args, **kwargs)

    def test_a_review_triggers_the_workflow(self):
        self.assertIn("pull_request_review", meta.trigger_names(TEMPLATE))
        _, body = meta._on_block(TEMPLATE)
        i = next(i for i, line in enumerate(body) if line.startswith("  pull_request_review:"))
        self.assertEqual(body[i + 1].strip(), "types: [submitted, edited, dismissed]")

    def test_the_gate_runs_for_each_event(self):
        for name, payload in EVENTS:
            with self.subTest(event=name, action=payload.get("action")):
                self.assertTrue(self.gate(name, payload))

    def test_the_gate_skips_a_review_of_a_fork_and_other_events(self):
        self.assertFalse(self.gate("pull_request_review", FORK))
        self.assertFalse(self.gate("issue_comment", {"issue": {}}))
        self.assertFalse(self.gate("schedule"))
        self.assertFalse(self.gate("workflow_dispatch"))

    def test_the_gate_waits_for_the_hygiene_job_and_runs_when_it_is_skipped_or_failed(self):
        self.assertEqual(meta.needs(self.jobs["gate"]), {"pr"})
        # Without a status function GitHub adds success(), which skips the job when `pr` is skipped or failed
        self.assertIn("!cancelled()", meta.condition(self.jobs["gate"]))
        self.assertFalse(self.gate("pull_request", SAME, cancelled=True))
        for name, payload in EVENTS[2:]:
            self.assertFalse(evaluate(meta.condition(self.jobs["pr"]), name, payload), name)


if __name__ == "__main__":
    unittest.main()
