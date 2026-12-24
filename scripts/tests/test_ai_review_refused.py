"""ai-review.yml, engine claude-code: a run that fails (refused API call, ...) is a warning with its cause, not a red
check, and never looks like a review (#329). Runs the real `run:` block under `bash -e`, as Actions does.

The execution file is the JSON array of the SDK messages the pinned claude-code-action writes to
$RUNNER_TEMP/claude-execution-output.json, also on failure (base-action/src/execution-file.ts, run-claude-sdk.ts)."""
import importlib.util
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

from test_claude_api import ROOT, run_block

WORKFLOW = (ROOT / ".github/workflows/ai-review.yml").read_text(encoding="utf-8")
MARKER = "(engine claude-code, not run)"
PROMPT = "SECRET-PROMPT you are the review service"
spec = importlib.util.spec_from_file_location("flow_metrics", ROOT / "scripts/flow-metrics.py")
flow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flow)


def refused(text="Credit balance is too low", kind="billing_error", status=400):
    """The messages of a refused call: subtype success with is_error (the log of #329)."""
    return [{"type": "system", "subtype": "init", "session_id": "s"},
            {"type": "user", "message": {"content": PROMPT}},
            {"type": "assistant", "error": kind, "message": {"content": [{"type": "text", "text": text}]}},
            {"type": "result", "subtype": "success", "is_error": True, "api_error_status": status, "result": text}]


def steps():
    return re.split(r"(?m)^      - ", WORKFLOW)[1:]


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "bash and jq needed")
class NotRunStepTests(unittest.TestCase):
    def run_step(self, content, output_set=True):
        """(exit code, log, job summary); `content`: the execution file (list, raw str or None for no file)."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            path = tmp / "claude-execution-output.json"
            if content is not None:
                path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
            (tmp / "step.sh").write_text(run_block("ai-review.yml", MARKER), encoding="utf-8")
            env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "RUNNER_TEMP": str(tmp), "HEAD_SHA": "abc1234",
                   "EXECUTION_FILE": str(path) if output_set else "", "GITHUB_STEP_SUMMARY": str(tmp / "summary.md")}
            p = subprocess.run(["bash", "-e", str(tmp / "step.sh")], cwd=tmp, env=env, capture_output=True,
                               text=True, timeout=30)
            summary = (tmp / "summary.md").read_text(encoding="utf-8") if (tmp / "summary.md").exists() else ""
            return p.returncode, p.stdout + p.stderr, summary

    def warning(self, content, **kw):
        code, log, summary = self.run_step(content, **kw)
        self.assertEqual(code, 0, log)
        lines = [line for line in log.splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, log)
        self.assertTrue(lines[0].startswith("::warning::AI review (engine claude-code): "), log)
        self.assertIn("abc1234", lines[0])
        self.assertIn("no complete review is confirmed for head abc1234", lines[0])
        self.assertIn("no complete review confirmed for head `abc1234`", summary.splitlines()[0])
        self.assertNotIn("not reviewed", log + summary)
        self.assertIn("no review comment is posted for this run", summary)
        self.assertNotIn("SECRET-PROMPT", log + summary)
        self.assertEqual(flow.verdict_matches(summary), [])
        return lines[0], summary

    def test_billing_error_names_the_cause_and_the_api_engine(self):
        line, summary = self.warning(refused())
        for text in (line, summary):
            for part in ("billing_error", "HTTP 400", "Credit balance is too low", "engine: api"):
                self.assertIn(part, text)

    def test_billing_message_without_the_error_kind_still_points_to_the_api_engine(self):
        line, _ = self.warning([{"type": "result", "subtype": "success", "is_error": True,
                                 "result": "Credit balance is too low"}])
        self.assertIn("engine: api", line)

    def test_other_causes_have_no_billing_hint(self):
        for kind, status in (("authentication_failed", 401), ("rate_limit", 429), ("overloaded", 529),
                             ("unknown", None)):
            with self.subTest(kind):
                line, _ = self.warning(refused("API Error: something odd", kind, status))
                self.assertIn(kind, line)
                self.assertIn("something odd", line)
                self.assertNotIn("engine: api", line)

    def test_error_subtype_and_errors_are_reported(self):
        line, _ = self.warning([{"type": "result", "subtype": "error_max_turns", "is_error": True,
                                 "errors": ["Reached maximum number of turns (30)"]}])
        self.assertIn("error_max_turns", line)
        self.assertIn("maximum number of turns (30)", line)

    def test_path_from_the_action_source_when_the_output_is_empty(self):
        line, _ = self.warning(refused(), output_set=False)
        self.assertIn("billing_error", line)

    def test_no_or_unreadable_execution_file_is_a_generic_warning(self):
        for name, content in (("missing", None), ("not json", "{oops"), ("empty", ""), ("object", "{}"),
                              ("strings", '["a"]'), ("no error", [{"type": "system", "subtype": "init"}])):
            with self.subTest(name):
                line, _ = self.warning(content)
                self.assertIn("no error text", line)
                self.assertIn("missing input or permission", line)

    def test_a_successful_result_text_is_not_printed(self):
        line, summary = self.warning([{"type": "result", "subtype": "success", "is_error": False,
                                       "result": "model words"}])
        self.assertNotIn("model words", line + summary)

    def test_untrusted_text_cannot_issue_a_command_or_leave_its_block(self):
        text = "a%0A::error::x\r\n::error::y\n##[error]z ::::\x1b[31m\n```\n## forged\n<img src=x>"
        line, summary = self.warning(refused(text, "unknown", None))
        self.assertIn("a%250A: :error: :x", line)
        self.assertNotIn("::", line[len("::warning::"):])
        self.assertNotIn("##[", line)
        self.assertNotIn("\x1b", line + summary)
        quoted = [row for row in summary.splitlines() if "forged" in row]
        self.assertEqual(len(quoted), 1, summary)
        self.assertTrue(quoted[0].startswith("    "), summary)   # an indented code block, one line
        self.assertRegex(summary, r"\n\n    \S")

    def test_billing_kind_alone_points_to_the_api_engine(self):
        line, _ = self.warning(refused("refused", "billing_error"))
        self.assertIn("engine: api", line)

    def test_the_success_subtype_is_not_printed(self):
        line, _ = self.warning(refused())
        self.assertNotIn("success", line)

    def test_the_last_result_and_the_last_assistant_message_are_read(self):
        line, _ = self.warning(refused("first refusal", "rate_limit", 429) + refused("final refusal", "overloaded", 529))
        for part in ("overloaded", "HTTP 529", "final refusal"):
            self.assertIn(part, line)
        for part in ("rate_limit", "HTTP 429", "first refusal"):
            self.assertNotIn(part, line)

    def test_a_recovered_error_is_not_printed_as_the_cause(self):
        line, _ = self.warning([
            {"type": "assistant", "error": "rate_limit", "message": {"content": []}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "back at work"}]}},
            {"type": "result", "subtype": "error_max_turns", "is_error": True,
             "errors": ["Reached maximum number of turns (30)"]}])
        self.assertIn("error_max_turns", line)
        self.assertNotIn("rate_limit", line)

    def test_an_element_that_is_not_a_message_is_skipped(self):
        line, _ = self.warning(["a", 1, None, *refused()])
        self.assertIn("billing_error", line)

    def test_credentials_are_redacted(self):
        for text, secret in (
                ("sk-ant-api03-AAAA_bbbb-1", None), ("eyJhbGciOi.eyJzdWIi.sig-_1", None),
                ("ghp_ABCdef123", None), ("gho_ABCdef123", None), ("ghu_ABCdef123", None), ("ghs_ABCdef123", None),
                ("ghr_ABCdef123", None), ("github_pat_11AA_zz", None),
                ("Authorization: Bearer opaque-value", "opaque-value"),
                ("Authorization: Bearer\topaque-value", "opaque-value"),
                ("Authorization: Basic b3BhcXVlOnZhbHVl", "b3BhcXVlOnZhbHVl"),
                ("x-api-key: opaque-value", "opaque-value"), ("?token=opaque-value&a=1", "opaque-value"),
                ('{"access_token": "opaque-value"}', "opaque-value")):
            with self.subTest(text):
                line, summary = self.warning(refused(f"bad {text} end", "unknown", None))
                self.assertNotIn(secret or text, line + summary)
                self.assertIn("***", line)

    def test_redaction_stops_at_a_separator_and_passes_every_space(self):
        line, _ = self.warning(refused("?token=opaque-value&page=2 token=other-value,next=3 Bearer  spaced-value",
                                       "unknown", None))
        for kept in ("&page=2", ",next=3"):
            self.assertIn(kept, line)
        for secret in ("opaque-value", "other-value", "spaced-value"):
            self.assertNotIn(secret, line)

    def test_the_bound_applies_to_the_redacted_text(self):
        _, summary = self.warning(refused("Bearer " + "x" * 200 + " " + "y" * 500, "unknown", None))
        quoted = [row for row in summary.splitlines() if row.startswith("    ")]
        self.assertEqual(len(quoted[0]) - 4, 300)

    def test_a_delimiter_across_the_bound_is_still_broken_up(self):
        for delimiter in ("::", "##["):
            for before in range(296, 301):
                with self.subTest(delimiter=delimiter, before=before):
                    line, _ = self.warning([{"type": "result", "subtype": "success", "is_error": True,
                                             "result": "y" * before + delimiter + "tail"}])
                    self.assertNotIn(delimiter, line[len("::warning::"):])

    def test_a_billing_message_past_the_bound_still_gives_the_hint(self):
        line, _ = self.warning(refused("y" * 400 + " Credit balance is too low", "unknown", None))
        self.assertIn("engine: api", line)

    def test_a_token_named_in_prose_is_not_redacted(self):
        line, _ = self.warning(refused("OIDC token exchange failed", "unknown", None))
        self.assertIn("OIDC token exchange failed", line)

    def test_the_cause_is_bounded_to_300_characters(self):
        _, summary = self.warning(refused("y" * 5000, "unknown", None))
        quoted = [row for row in summary.splitlines() if row.startswith("    ")]
        self.assertEqual(len(quoted), 1, summary)
        self.assertEqual(len(quoted[0]) - 4, 300)

    def test_the_bound_holds_after_the_delimiters_are_broken_up(self):
        for text in (":" * 400, "##[" * 200):
            with self.subTest(text[:3]):
                _, summary = self.warning([{"type": "result", "subtype": "success", "is_error": True, "result": text}])
                quoted = [row for row in summary.splitlines() if row.startswith("    ")]
                self.assertLessEqual(len(quoted[0]) - 4, 300)


class WiringTests(unittest.TestCase):
    def test_no_plain_step_name_breaks_the_yaml(self):
        """`: ` or ` #` in an unquoted name makes the workflow unparsable (no YAML parser in the standard library)."""
        for name in re.findall(r"(?m)^(?:      - |        )name: (.*)$", WORKFLOW):
            if name[0] not in "'\"":
                self.assertNotRegex(name, r": | #", name)

    def test_only_a_failed_claude_code_run_reaches_the_warning(self):
        action = [s for s in steps() if "uses: anthropics/claude-code-action@" in s]
        self.assertEqual(len(action), 1)
        self.assertIn("\n        id: review\n", action[0])
        self.assertIn("\n        continue-on-error: true", action[0])
        warn = [s for s in steps() if MARKER in s]
        self.assertEqual(len(warn), 1)
        self.assertIn("if: steps.review.outcome == 'failure'\n", warn[0])
        self.assertIn("EXECUTION_FILE: ${{ steps.review.outputs.execution_file }}", warn[0])
        self.assertNotIn("${{", warn[0].split("run: |", 1)[1])
        self.assertEqual(WORKFLOW.count("continue-on-error:"), 1)   # no other step may fail silently


if __name__ == "__main__":
    unittest.main()
