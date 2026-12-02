"""Tests of scripts/toolchain-parity.py: the cloud setup script pins the CI's versions (#128, retires L59).

- a `<TOOL>_VERSION=` pin of the setup script equal to the CI's `<tool>-version:` / `<TOOL>_VERSION:` passes (exit 0);
- a different version fails, naming the tool, both versions and the lines (exit 1); so do two CI pins that disagree;
- a pin the CI does not show, or shows only as an expression or a matrix list, says "could not check" (exit 2);
- `.harness/config.json` › `toolchain_parity` declares a pattern where the pin cannot be parsed, or ignores a tool
  with a reason (no reason: refused);
- no setup script at the default path: nothing checked (exit 0); a configured path that is missing: exit 2.
"""
import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("toolchain_parity", ROOT / "scripts" / "toolchain-parity.py")
tp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tp)

SETUP = """#!/usr/bin/env bash
set -euo pipefail
SWIFT_VERSION="6.2.1"
export SWIFTLINT_VERSION=${SWIFTLINT_VERSION:-0.59.1}
curl -fsSL "https://download.swift.org/swift-${SWIFT_VERSION}-release/ubuntu2404/swift.tar.gz" -o /tmp/s.tgz
"""

CI = """name: CI
on: [push]
env:
  SWIFTLINT_VERSION: "0.59.1"   # same as the cloud
jobs:
  test:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: swift-actions/setup-swift@0000000000000000000000000000000000000000 # v2
        with:
          swift-version: '6.2.1'
"""


class Repo:
    """A throwaway repository: setup script, workflows, optional config."""

    def __init__(self, setup=SETUP, workflows=None, config=None, setup_path="scripts/cloud-setup.sh"):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        if setup is not None:
            (self.root / setup_path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / setup_path).write_text(setup)
        wf = self.root / ".github" / "workflows"
        wf.mkdir(parents=True)
        for name, text in (workflows if workflows is not None else {"ci.yml": CI}).items():
            (wf / name).write_text(text)
        if config is not None:
            (self.root / ".harness").mkdir()
            (self.root / ".harness" / "config.json").write_text(json.dumps(config))

    def run(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tp.main(["--root", str(self.root), *extra])
        self.tmp.cleanup()
        return code, out.getvalue()


class ParityTests(unittest.TestCase):
    def test_same_versions_pass(self):
        code, out = Repo().run()
        self.assertEqual(code, 0, out)
        self.assertIn("OK", out)
        self.assertIn("swift 6.2.1", out)
        self.assertIn("swiftlint 0.59.1", out)

    def test_different_version_fails_with_both_lines(self):
        code, out = Repo(setup=SETUP.replace('"6.2.1"', '"6.1.0"')).run()
        self.assertEqual(code, 1, out)
        self.assertIn("swift", out)
        self.assertIn("6.1.0", out)
        self.assertIn("6.2.1", out)
        self.assertIn("scripts/cloud-setup.sh:3", out)
        self.assertIn(".github/workflows/ci.yml:12", out)

    def test_linter_mismatch_fails(self):
        code, out = Repo(workflows={"ci.yml": CI.replace('"0.59.1"', '"0.60.0"')}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("swiftlint", out)

    def test_leading_v_is_not_a_difference(self):
        code, out = Repo(workflows={"ci.yml": CI.replace("'6.2.1'", "v6.2.1")}).run()
        self.assertEqual(code, 0, out)

    def test_two_ci_pins_that_disagree_fail(self):
        other = CI.replace("'6.2.1'", "'6.0.3'").replace('"0.59.1"', '"0.59.1"')
        code, out = Repo(workflows={"ci.yml": CI, "nightly.yml": other}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("6.0.3", out)
        self.assertIn("nightly.yml", out)

    def test_pin_absent_from_ci_could_not_check(self):
        code, out = Repo(workflows={"ci.yml": CI.replace("swift-version: '6.2.1'", "foo: bar")}).run()
        self.assertEqual(code, 2, out)
        self.assertIn("could not check", out)
        self.assertIn("swift", out)

    def test_expression_or_matrix_in_ci_could_not_check(self):
        for value in ("${{ matrix.swift }}", "['6.1', '6.2.1']"):
            with self.subTest(value=value):
                code, out = Repo(workflows={"ci.yml": CI.replace("'6.2.1'", value)}).run()
                self.assertEqual(code, 2, out)
                self.assertIn("could not check", out)

    def test_computed_setup_value_could_not_check(self):
        code, out = Repo(setup=SETUP.replace('"6.2.1"', '"$(cat .swift-version)"')).run()
        self.assertEqual(code, 2, out)
        self.assertIn("could not check", out)

    def test_setup_without_any_pin_could_not_check(self):
        code, out = Repo(setup="#!/bin/sh\napt-get install -y jq\n").run()
        self.assertEqual(code, 2, out)
        self.assertIn("could not check", out)

    def test_declared_patterns_read_unparseable_pins(self):
        setup = "#!/bin/sh\ncurl -LO https://example.org/swift-6.2.1-RELEASE-ubuntu.tar.gz\n"
        ci = CI.replace("swift-version: '6.2.1'", "foo: bar") + "    container: swift:6.2.1-noble\n"
        cfg = {"toolchain_parity": {
            "tools": [{"name": "swift", "setup": r"swift-([0-9.]+)-RELEASE", "ci": r"container: swift:([0-9.]+)"}],
            "ignore": [{"name": "swiftlint", "reason": "not installed in the cloud"}],
        }}
        code, out = Repo(setup=setup, workflows={"ci.yml": ci}, config=cfg).run()
        self.assertEqual(code, 0, out)
        code, out = Repo(setup=setup, workflows={"ci.yml": ci.replace("swift:6.2.1", "swift:6.2.0")}, config=cfg).run()
        self.assertEqual(code, 1, out)

    def test_declared_pattern_that_finds_nothing_could_not_check(self):
        cfg = {"toolchain_parity": {"tools": [{"name": "swift", "ci": r"container: swift:([0-9.]+)"}]}}
        code, out = Repo(config=cfg).run()
        self.assertEqual(code, 2, out)
        self.assertIn("could not check", out)

    def test_ignored_tool_needs_a_reason(self):
        setup = SETUP + 'XCBEAUTIFY_VERSION="2.0.0"\n'
        code, out = Repo(setup=setup, config={"toolchain_parity": {"ignore": [{"name": "xcbeautify", "reason": "cloud only"}]}}).run()
        self.assertEqual(code, 0, out)
        code, out = Repo(setup=setup, config={"toolchain_parity": {"ignore": [{"name": "xcbeautify"}]}}).run()
        self.assertEqual(code, 2, out)
        self.assertIn("reason", out)

    def test_bad_pattern_is_refused(self):
        cfg = {"toolchain_parity": {"tools": [{"name": "swift", "ci": r"no group here"}]}}
        code, out = Repo(config=cfg).run()
        self.assertEqual(code, 2, out)
        self.assertIn("group", out)

    def test_no_setup_script_nothing_checked(self):
        code, out = Repo(setup=None).run()
        self.assertEqual(code, 0, out)
        self.assertIn("nothing checked", out)

    def test_configured_setup_script_missing_could_not_check(self):
        code, out = Repo(setup=None, config={"toolchain_parity": {"setup_script": "ops/setup.sh"}}).run()
        self.assertEqual(code, 2, out)
        self.assertIn("ops/setup.sh", out)

    def test_configured_setup_script_path_is_read(self):
        code, out = Repo(setup_path="ops/setup.sh", config={"toolchain_parity": {"setup_script": "ops/setup.sh"}}).run()
        self.assertEqual(code, 0, out)

    def test_setup_script_can_be_switched_off(self):
        code, out = Repo(setup=SETUP.replace('"6.2.1"', '"6.1.0"'), config={"toolchain_parity": {"setup_script": ""}}).run()
        self.assertEqual(code, 0, out)
        self.assertIn("nothing checked", out)

    def test_commented_pins_are_not_read(self):
        setup = SETUP + '# SWIFT_VERSION="5.10"\n'
        ci = CI + "# swift-version: '5.10'\n"
        code, out = Repo(setup=setup, workflows={"ci.yml": ci}).run()
        self.assertEqual(code, 0, out)

    def test_byte_order_mark_does_not_hide_the_first_pin(self):
        setup = "﻿PYTHON_VERSION=3.11\nNODE_VERSION=20\n"
        ci = CI.replace("swift-version: '6.2.1'", "python-version: '3.12'\n          node-version: 20")
        code, out = Repo(setup=setup, workflows={"ci.yml": "﻿" + ci.replace('  SWIFTLINT_VERSION: "0.59.1"   # same as the cloud\n', "")}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("python 3.11", out)

    def test_empty_group_of_a_declared_pattern_could_not_check(self):
        setup = SETUP + "MYTOOL_PIN=\n"
        ci = CI + "# x\n    container: mytool:\n"
        cfg = {"toolchain_parity": {"tools": [{"name": "mytool", "setup": r"MYTOOL_PIN=([0-9.]*)", "ci": r"mytool:([0-9.]*)"}]}}
        code, out = Repo(setup=setup, workflows={"ci.yml": ci}, config=cfg).run()
        self.assertEqual(code, 2, out)
        self.assertIn("could not check", out)

    def test_continuation_or_chained_command_could_not_check(self):
        for line in ('SWIFT_VERSION=\\\n  6.2.1', "SWIFT_VERSION=6.2.1&&echo", "SWIFT_VERSION=6.2.1|tee x"):
            with self.subTest(line=line):
                code, out = Repo(setup=SETUP.replace('SWIFT_VERSION="6.2.1"', line)).run()
                self.assertEqual(code, 2, out)
                self.assertIn("could not check", out)

    def test_versions_are_compared_as_written(self):
        code, out = Repo(workflows={"ci.yml": CI.replace("'6.2.1'", "'6.2'")}).run()
        self.assertEqual(code, 1, out)

    def test_yaml_extension_and_crlf_are_read(self):
        code, out = Repo(setup=SETUP.replace("\n", "\r\n"), workflows={"ci.yaml": CI.replace("\n", "\r\n")}).run()
        self.assertEqual(code, 0, out)

    def test_unreadable_config_could_not_check(self):
        repo = Repo()
        (repo.root / ".harness").mkdir()
        (repo.root / ".harness" / "config.json").write_text("{ not json")
        code, out = repo.run()
        self.assertEqual(code, 2, out)


if __name__ == "__main__":
    unittest.main()
