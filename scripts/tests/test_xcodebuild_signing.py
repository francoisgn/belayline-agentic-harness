"""Tests of scripts/xcodebuild-signing.py: no xcodebuild that signs in CI or in a script (#27, retires L75).

Fixtures are synthetic text (no Mac, no Xcode); the check is static.
- `-allowProvisioningUpdates` (or `-allowProvisioningDeviceRegistration`) on any xcodebuild call fails, with file and line;
- a build, test, archive or analyze call (or no action at all) without `CODE_SIGNING_ALLOWED=NO` fails; the setting
  may sit in the command, a job `env:` key, an `export` or an `-xcconfig` file of the repository;
- other calls (`-version`, `-showsdks`, `test-without-building`, `-exportArchive`…) and mentions that are not a call
  (comment, `which`, `echo`) are not findings; a line continuation or a `run: >` block is one command;
- no xcodebuild anywhere: OK; `.harness/config.json` › `xcodebuild_signing`: `enabled: false` switches it off,
  `allow` lists a signed build by path with a reason (no reason: refused);
- an unreadable config or file: exit 2, never OK.
"""
import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("xcodebuild_signing", ROOT / "scripts" / "xcodebuild-signing.py")
xs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(xs)

WORKFLOW = """name: CI
on: [push]
jobs:
  app:
    runs-on: macos-15
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@0000000000000000000000000000000000000000 # v4
      - name: Build
        run: |
          set -euo pipefail
          xcodebuild -scheme App -destination 'generic/platform=iOS Simulator' build CODE_SIGNING_ALLOWED=NO
"""


class Repo:
    """A throwaway repository with the given files ({path: text}) and an optional config."""

    def __init__(self, files=None, config=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        for name, text in (files or {}).items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        if config is not None:
            (self.root / ".harness").mkdir(exist_ok=True)
            (self.root / ".harness" / "config.json").write_text(
                config if isinstance(config, str) else json.dumps({"xcodebuild_signing": config}))

    def run(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = xs.main(["--root", str(self.root), *extra])
        self.tmp.cleanup()
        return code, out.getvalue()


def wf(run, env=""):
    """A workflow whose one step runs `run` (a shell block), with an optional job-level env block."""
    body = "".join(f"          {line}\n" for line in run.strip("\n").split("\n"))
    return (f"name: CI\non: [push]\njobs:\n  app:\n    runs-on: macos-15\n{env}    steps:\n"
            f"      - name: Build\n        run: |\n{body}")


class FindingTests(unittest.TestCase):
    def test_unsigned_build_passes(self):
        code, out = Repo({".github/workflows/ci.yml": WORKFLOW}).run()
        self.assertEqual(code, 0, out)
        self.assertIn("OK", out)

    def test_allow_provisioning_updates_fails_with_file_and_line(self):
        text = WORKFLOW.replace("build CODE_SIGNING_ALLOWED=NO",
                                "-allowProvisioningUpdates build CODE_SIGNING_ALLOWED=NO")
        code, out = Repo({".github/workflows/ci.yml": text}).run()
        self.assertEqual(code, 1, out)
        self.assertIn(".github/workflows/ci.yml:12", out)
        self.assertIn("allowProvisioningUpdates", out)

    def test_device_registration_flag_fails(self):
        text = WORKFLOW.replace("build CODE_SIGNING_ALLOWED=NO",
                                "-allowProvisioningDeviceRegistration build CODE_SIGNING_ALLOWED=NO")
        code, out = Repo({".github/workflows/ci.yml": text}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("allowProvisioningDeviceRegistration", out)

    def test_build_without_the_setting_fails(self):
        text = WORKFLOW.replace(" CODE_SIGNING_ALLOWED=NO", "")
        code, out = Repo({".github/workflows/ci.yml": text}).run()
        self.assertEqual(code, 1, out)
        self.assertIn(".github/workflows/ci.yml:12", out)
        self.assertIn("CODE_SIGNING_ALLOWED=NO", out)

    def test_test_action_without_the_setting_fails(self):
        code, out = Repo({"scripts/test.sh": "#!/bin/bash\nxcodebuild test -scheme App -destination 'x'\n"}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("scripts/test.sh:2", out)

    def test_no_action_is_a_build(self):
        code, out = Repo({"scripts/b.sh": "xcodebuild -scheme App\n"}).run()
        self.assertEqual(code, 1, out)

    def test_archive_and_analyze_count(self):
        for action in ("archive", "analyze", "build-for-testing", "install"):
            code, out = Repo({"scripts/b.sh": f"xcodebuild {action} -scheme App\n"}).run()
            self.assertEqual(code, 1, f"{action}: {out}")

    def test_setting_set_to_yes_fails(self):
        code, out = Repo({"scripts/b.sh": "xcodebuild build -scheme App CODE_SIGNING_ALLOWED=YES\n"}).run()
        self.assertEqual(code, 1, out)

    def test_every_finding_is_listed(self):
        script = "xcodebuild build -scheme A\nxcodebuild test -scheme B\nxcodebuild build -scheme C CODE_SIGNING_ALLOWED=NO\n"
        code, out = Repo({"scripts/b.sh": script}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("scripts/b.sh:1", out)
        self.assertIn("scripts/b.sh:2", out)
        self.assertNotIn("scripts/b.sh:3", out)


class CommandReadingTests(unittest.TestCase):
    def test_setting_quoted_in_the_command_passes(self):
        for quoted in ('"CODE_SIGNING_ALLOWED=NO"', "'CODE_SIGNING_ALLOWED=NO'", 'CODE_SIGNING_ALLOWED="NO"'):
            code, out = Repo({"scripts/b.sh": f"xcodebuild build -scheme App {quoted}\n"}).run()
            self.assertEqual(code, 0, f"{quoted}: {out}")

    def test_continuation_lines_are_one_command(self):
        script = "xcodebuild build \\\n  -scheme App \\\n  CODE_SIGNING_ALLOWED=NO\n"
        code, out = Repo({"scripts/b.sh": script}).run()
        self.assertEqual(code, 0, out)
        code, out = Repo({"scripts/b.sh": "xcodebuild build \\\n  -scheme App \\\n  -allowProvisioningUpdates\n"}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("scripts/b.sh:1", out)  # reported at the line where the command starts

    def test_folded_yaml_block_is_one_command(self):
        text = ("jobs:\n  a:\n    steps:\n      - run: >\n          xcodebuild build -scheme App\n"
                "          CODE_SIGNING_ALLOWED=NO\n")
        code, out = Repo({".github/workflows/ci.yml": text}).run()
        self.assertEqual(code, 0, out)

    def test_job_env_key_sets_it_for_the_file(self):
        env = '    env:\n      CODE_SIGNING_ALLOWED: "NO"\n'
        code, out = Repo({".github/workflows/ci.yml": wf("xcodebuild build -scheme App", env)}).run()
        self.assertEqual(code, 0, out)

    def test_export_sets_it_for_the_file(self):
        script = "export CODE_SIGNING_ALLOWED=NO\nxcodebuild build -scheme App\n"
        code, out = Repo({"scripts/b.sh": script}).run()
        self.assertEqual(code, 0, out)

    def test_env_key_set_to_yes_is_not_a_setting(self):
        env = '    env:\n      CODE_SIGNING_ALLOWED: "YES"\n'
        code, out = Repo({".github/workflows/ci.yml": wf("xcodebuild build -scheme App", env)}).run()
        self.assertEqual(code, 1, out)

    def test_xcconfig_of_the_repository_counts(self):
        files = {"scripts/b.sh": "xcodebuild build -scheme App -xcconfig ci.xcconfig\n",
                 "ci.xcconfig": "CODE_SIGNING_ALLOWED = NO\n"}
        code, out = Repo(files).run()
        self.assertEqual(code, 0, out)
        files["ci.xcconfig"] = "SWIFT_VERSION = 6\n"
        code, out = Repo(files).run()
        self.assertEqual(code, 1, out)

    def test_not_a_build_is_not_a_finding(self):
        script = "\n".join([
            "xcodebuild -version", "xcodebuild -showsdks", "xcodebuild -list -project App.xcodeproj",
            "xcodebuild -showBuildSettings -scheme App", "xcodebuild -resolvePackageDependencies",
            "xcodebuild test-without-building -xctestrun x.xctestrun",
            "xcodebuild -exportArchive -archivePath a -exportPath e -exportOptionsPlist o.plist", ""])
        code, out = Repo({"scripts/info.sh": script}).run()
        self.assertEqual(code, 0, out)

    def test_mentions_are_not_calls(self):
        script = "\n".join([
            "# xcodebuild build -allowProvisioningUpdates is forbidden",
            "which xcodebuild", "command -v xcodebuild >/dev/null", 'echo "run xcodebuild build later"',
            "xcodebuild_log=build.log", "echo done # xcodebuild build", ""])
        code, out = Repo({"scripts/m.sh": script}).run()
        self.assertEqual(code, 0, out)

    def test_calls_behind_prefixes_and_separators_are_read(self):
        for line in ("sudo xcodebuild build -scheme A", "DEVELOPER_DIR=/x xcodebuild build -scheme A",
                     "xcrun xcodebuild build -scheme A", "if ! xcodebuild build -scheme A; then exit 1; fi",
                     "cd App && xcodebuild build -scheme A", "set -e; xcodebuild build -scheme A | xcbeautify",
                     "bash -c 'xcodebuild build -scheme A'", "time /usr/bin/xcodebuild build -scheme A"):
            code, out = Repo({"scripts/b.sh": line + "\n"}).run()
            self.assertEqual(code, 1, f"{line}: {out}")

    def test_signed_call_after_a_separator_is_its_own_command(self):
        # the setting belongs to the first command, not to the one after `&&`
        line = "xcodebuild build -scheme A CODE_SIGNING_ALLOWED=NO && xcodebuild test -scheme A\n"
        code, out = Repo({"scripts/b.sh": line}).run()
        self.assertEqual(code, 1, out)

    def test_makefile_and_composite_action_are_scanned(self):
        code, out = Repo({"Makefile": "build:\n\txcodebuild build -scheme A\n"}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("Makefile:2", out)
        action = "runs:\n  using: composite\n  steps:\n    - shell: bash\n      run: xcodebuild test -scheme A\n"
        code, out = Repo({".github/actions/t/action.yml": action}).run()
        self.assertEqual(code, 1, out)
        self.assertIn(".github/actions/t/action.yml:5", out)

    def test_vendored_and_build_folders_are_not_scanned(self):
        files = {f"{d}/b.sh": "xcodebuild build -scheme A\n" for d in (".harness/scripts", "node_modules/x", ".build/y", "Pods/z")}
        code, out = Repo(files).run()
        self.assertEqual(code, 0, out)

    def test_markdown_and_other_files_are_not_scanned(self):
        code, out = Repo({"README.md": "xcodebuild build -allowProvisioningUpdates\n",
                          "notes.txt": "xcodebuild build\n"}).run()
        self.assertEqual(code, 0, out)


class SettingsTests(unittest.TestCase):
    BAD = {"scripts/release.sh": "xcodebuild archive -scheme App -allowProvisioningUpdates\n",
           "scripts/test.sh": "xcodebuild test -scheme App\n"}

    def test_no_xcodebuild_passes_silently(self):
        code, out = Repo({"scripts/a.sh": "echo hi\n", ".github/workflows/ci.yml": "name: CI\non: [push]\n"}).run()
        self.assertEqual(code, 0, out)
        self.assertNotIn("error", out.lower())

    def test_empty_repository_passes(self):
        code, out = Repo().run()
        self.assertEqual(code, 0, out)

    def test_switched_off(self):
        code, out = Repo(self.BAD, {"enabled": False}).run()
        self.assertEqual(code, 0, out)
        self.assertIn("switched off", out)

    def test_allow_lists_a_signed_build_with_a_reason(self):
        config = {"allow": [{"path": "scripts/release.sh", "reason": "signed release build on the maintainer's Mac"}]}
        code, out = Repo(self.BAD, config).run()
        self.assertEqual(code, 1, out)  # scripts/test.sh is still a finding
        self.assertNotIn("release.sh", out.split("accepted")[0])
        self.assertIn("accepted", out)
        self.assertIn("maintainer's Mac", out)
        only = {k: v for k, v in self.BAD.items() if k == "scripts/release.sh"}
        code, out = Repo(only, config).run()
        self.assertEqual(code, 0, out)

    def test_allow_takes_a_glob(self):
        files = {".github/workflows/release.yml": wf("xcodebuild archive -scheme A -allowProvisioningUpdates")}
        code, out = Repo(files, {"allow": [{"path": ".github/workflows/release*.yml", "reason": "release"}]}).run()
        self.assertEqual(code, 0, out)

    def test_allow_without_a_reason_is_refused(self):
        code, out = Repo(self.BAD, {"allow": [{"path": "scripts/release.sh"}]}).run()
        self.assertEqual(code, 2, out)
        self.assertIn("reason", out)

    def test_bad_settings_are_not_ok(self):
        for config in ('{"xcodebuild_signing": []}', '{"xcodebuild_signing": {"enabled": "no"}}',
                       '{"xcodebuild_signing": {"allow": {}}}', "not json"):
            code, out = Repo(self.BAD, config).run()
            self.assertEqual(code, 2, f"{config}: {out}")
            self.assertIn("could not check", out)

    def test_unreadable_file_is_not_ok(self):
        tmp = Repo({})
        (tmp.root / "scripts").mkdir()
        (tmp.root / "scripts" / "b.sh").write_bytes(b"xcodebuild build \xff\xfe\n")
        code, out = tmp.run()
        self.assertEqual(code, 2, out)
        self.assertIn("scripts/b.sh", out)


class ReviewRound1Tests(unittest.TestCase):
    """Findings of the adversarial review of #197 (head 81dba32)."""

    def test_quoted_run_scalar_is_read(self):
        for q in ('"', "'"):
            text = f"jobs:\n  a:\n    steps:\n      - run: {q}xcodebuild -scheme A build -allowProvisioningUpdates{q}\n"
            code, out = Repo({".github/workflows/ci.yml": text}).run()
            self.assertEqual(code, 1, out)
            self.assertIn(".github/workflows/ci.yml:4", out)
        text = "jobs:\n  a:\n    steps:\n      - run: \"xcodebuild -scheme A build CODE_SIGNING_ALLOWED=NO\"\n"
        code, out = Repo({".github/workflows/ci.yml": text}).run()
        self.assertEqual(code, 0, out)

    def test_missing_root_is_not_ok(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = xs.main(["--root", "/nonexistent-root-for-test"])
        self.assertEqual(code, 2, out.getvalue())
        self.assertIn("could not check", out.getvalue())

    def test_explicit_missing_config_is_not_ok_and_named(self):
        tmp = Repo({"scripts/a.sh": "echo hi\n"})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = xs.main(["--root", str(tmp.root), "--config", str(tmp.root / "other.json")])
        tmp.tmp.cleanup()
        self.assertEqual(code, 2, out.getvalue())
        self.assertIn("other.json", out.getvalue())

    def test_env_of_another_job_does_not_cover_this_one(self):
        text = ('jobs:\n  a:\n    env:\n      CODE_SIGNING_ALLOWED: "NO"\n    steps:\n      - run: xcodebuild build -scheme A\n'
                '  b:\n    steps:\n      - run: xcodebuild archive -scheme A\n')
        code, out = Repo({".github/workflows/ci.yml": text}).run()
        self.assertEqual(code, 1, out)
        self.assertIn(".github/workflows/ci.yml:9", out)
        self.assertNotIn("ci.yml:6", out)

    def test_step_env_and_top_level_env_cover_their_scope(self):
        step = ('jobs:\n  a:\n    steps:\n      - name: B\n        env:\n          CODE_SIGNING_ALLOWED: NO\n'
                '        run: xcodebuild build -scheme A\n      - run: xcodebuild test -scheme A\n')
        code, out = Repo({".github/workflows/ci.yml": step}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("ci.yml:8", out)
        self.assertNotIn("ci.yml:7", out)
        top = 'env:\n  CODE_SIGNING_ALLOWED: "NO"\njobs:\n  a:\n    steps:\n      - run: xcodebuild build -scheme A\n'
        code, out = Repo({".github/workflows/ci.yml": top}).run()
        self.assertEqual(code, 0, out)

    def test_plain_variable_is_not_exported(self):
        code, out = Repo({"scripts/b.sh": "CODE_SIGNING_ALLOWED=NO\nxcodebuild build -scheme A\n"}).run()
        self.assertEqual(code, 1, out)

    def test_export_counts_only_from_its_line(self):
        code, out = Repo({"scripts/b.sh": "xcodebuild build -scheme A\nexport CODE_SIGNING_ALLOWED=NO\n"}).run()
        self.assertEqual(code, 1, out)

    def test_command_substitution_subshell_and_timeout_are_read(self):
        for line in ("OUT=$(xcodebuild -scheme A build)", "(xcodebuild -scheme A build)",
                     "timeout 600 xcodebuild -scheme A build", "gtimeout 5m xcodebuild -scheme A build",
                     "x=`xcodebuild -scheme A build`"):
            code, out = Repo({"scripts/b.sh": line + "\n"}).run()
            self.assertEqual(code, 1, f"{line}: {out}")

    def test_extensionless_script_with_a_shebang_is_scanned(self):
        code, out = Repo({"scripts/build": "#!/usr/bin/env bash\nxcodebuild -scheme A build\n"}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("scripts/build:2", out)
        code, out = Repo({"scripts/build": "#!/usr/bin/env python3\nprint('xcodebuild build')\n"}).run()
        self.assertEqual(code, 0, out)

    def test_env_prefix_form_is_a_setting(self):
        code, out = Repo({"scripts/b.sh": "CODE_SIGNING_ALLOWED=NO xcodebuild -scheme A build\n"}).run()
        self.assertEqual(code, 0, out)
        code, out = Repo({"scripts/b.sh": "CODE_SIGNING_ALLOWED=YES xcodebuild -scheme A build\n"}).run()
        self.assertEqual(code, 1, out)


class ReviewRound2Tests(unittest.TestCase):
    """Findings of the confirmation review of #197 (head 46fb642)."""

    def test_closing_parenthesis_is_not_part_of_an_argument(self):
        for line in ("V=$(xcodebuild -version)", "S=$(xcodebuild -project A.xcodeproj -showBuildSettings)",
                     "(xcodebuild -scheme A test-without-building)",
                     "O=$(xcodebuild -scheme A build CODE_SIGNING_ALLOWED=NO)"):
            code, out = Repo({"scripts/b.sh": line + "\n"}).run()
            self.assertEqual(code, 0, f"{line}: {out}")
        line = "export CODE_SIGNING_ALLOWED=NO\nO=$(xcodebuild -scheme A archive -allowProvisioningUpdates)\n"
        code, out = Repo({"scripts/b.sh": line}).run()
        self.assertEqual(code, 1, out)

    def test_step_whose_first_key_is_env_covers_only_that_step(self):
        text = ('jobs:\n  a:\n    steps:\n      - env:\n          CODE_SIGNING_ALLOWED: NO\n        run: xcodebuild build -scheme A\n'
                '      - run: xcodebuild archive -scheme A\n')
        code, out = Repo({".github/workflows/ci.yml": text}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("ci.yml:7", out)
        self.assertNotIn("ci.yml:6", out)

    def test_export_in_a_step_does_not_cover_the_next_step_or_job(self):
        text = ("jobs:\n  a:\n    steps:\n      - run: |\n          export CODE_SIGNING_ALLOWED=NO\n"
                "          xcodebuild build -scheme A\n      - run: xcodebuild archive -scheme A\n"
                "  b:\n    steps:\n      - run: xcodebuild test -scheme A\n")
        code, out = Repo({".github/workflows/ci.yml": text}).run()
        self.assertEqual(code, 1, out)
        self.assertIn("ci.yml:7", out)
        self.assertIn("ci.yml:10", out)
        self.assertNotIn("ci.yml:6", out)

    def test_makefile_export_in_a_recipe_covers_only_its_line(self):
        recipe = "a:\n\texport CODE_SIGNING_ALLOWED=NO\n\txcodebuild build -scheme A\n"
        code, out = Repo({"Makefile": recipe}).run()
        self.assertEqual(code, 1, out)
        code, out = Repo({"Makefile": "export CODE_SIGNING_ALLOWED = NO\na:\n\txcodebuild build -scheme A\n"}).run()
        self.assertEqual(code, 0, out)
        code, out = Repo({"Makefile": "a:\n\texport CODE_SIGNING_ALLOWED=NO && xcodebuild build -scheme A\n"}).run()
        self.assertEqual(code, 0, out)


class ReviewRound3Tests(unittest.TestCase):
    def test_tab_indented_shell_script_export_covers_the_rest(self):
        script = "if true; then\n\texport CODE_SIGNING_ALLOWED=NO\n\txcodebuild build\nfi\nxcodebuild test\n"
        code, out = Repo({"scripts/b.sh": script}).run()
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
