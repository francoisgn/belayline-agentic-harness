"""Tests of the `require-token` input of .github/workflows/repo-settings.yml (#285): `require-token` is the documented
name, `require_token` a deprecated alias; either set to false turns the missing token into a warning. The run block is
extracted and run with a stub `python3` that prints its arguments."""
import os
import pathlib
import shutil
import subprocess
import re
import tempfile
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "repo-settings.yml"
BASH = shutil.which("bash")


def indent(line):
    return len(line) - len(line.lstrip(" "))


def block(lines, header):
    """Lines nested under the first line equal to `header` (stripped), without the header."""
    for i, line in enumerate(lines):
        if line.strip() == header:
            base, out = indent(line), []
            for nxt in lines[i + 1:]:
                if nxt.strip() and indent(nxt) <= base:
                    break
                out.append(nxt)
            return out
    raise AssertionError(f"{header!r} not found in {WORKFLOW.name}")


def mapping(lines):
    """Direct `key: value` children of a block (values stripped, quotes removed)."""
    if not lines:
        return {}
    base = min(indent(x) for x in lines if x.strip())
    out = {}
    for x in lines:
        m = re.match(r"^(\S[^:]*):\s*(.*)$", x[base:]) if x.strip() and indent(x) == base else None
        if m:
            out[m.group(1)] = m.group(2).strip().strip('"')
    return out


def step_lines():
    """The lines of the step whose `env:` declares REQUIRE_TOKEN."""
    lines = WORKFLOW.read_text().splitlines()
    starts = [i for i, x in enumerate(lines) if x.lstrip().startswith("- ")]
    for a, b in zip(starts, starts[1:] + [len(lines)]):
        if any(x.strip().startswith("REQUIRE_TOKEN:") for x in lines[a:b]):
            return lines[a:b]
    raise AssertionError("no step declares REQUIRE_TOKEN")


class InputTests(unittest.TestCase):
    def test_both_inputs_are_declared_booleans_defaulting_to_true(self):
        inputs = block(WORKFLOW.read_text().splitlines(), "inputs:")
        for name in ("require-token", "require_token"):
            decl = mapping(block(inputs, name + ":"))
            self.assertEqual(decl["type"], "boolean", name)
            self.assertEqual(decl["default"], "true", name)
        self.assertIn("deprecated", mapping(block(inputs, "require_token:"))["description"].lower())

    def test_template_and_docs_name_the_kebab_case_input(self):
        for rel in ("templates/.github/workflows/harness.yml", "docs/ADOPTION.md"):
            text = (ROOT / rel).read_text()
            self.assertIn("require-token: false", text, rel)


class AliasLogicTests(unittest.TestCase):
    def effective(self, new, old):
        step = step_lines()
        env = mapping(block(step, "env:"))
        run = "\n".join(block(step, "run: |"))
        self.assertEqual(env["REQUIRE_TOKEN"], "${{ inputs.require-token }}")
        self.assertEqual(env["REQUIRE_TOKEN_DEPRECATED"], "${{ inputs.require_token }}")
        with tempfile.TemporaryDirectory() as d:
            stub = pathlib.Path(d, "python3")
            stub.write_text('#!/bin/sh\necho "ARGS: $*"\n')
            stub.chmod(0o755)
            e = {"PATH": d + os.pathsep + os.environ["PATH"], "GITHUB_REPOSITORY": "o/r", "APPLY": "false",
                 "FILE": "f.json", "SCRIPT": "s.py", "REQUIRE_TOKEN": new, "REQUIRE_TOKEN_DEPRECATED": old}
            r = subprocess.run([BASH, "-e", "-c", textwrap.dedent(run)], env=e, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.split("--require-token ")[1].split()[0]

    def test_default_is_true(self):
        self.assertEqual(self.effective("true", "true"), "true")

    def test_either_false_is_effective(self):
        self.assertEqual(self.effective("false", "true"), "false")
        self.assertEqual(self.effective("true", "false"), "false")
        self.assertEqual(self.effective("false", "false"), "false")


if __name__ == "__main__":
    unittest.main()
