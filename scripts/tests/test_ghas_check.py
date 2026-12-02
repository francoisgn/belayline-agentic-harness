"""Tests of scripts/ghas-check.py: a private repository must not call GitHub Advanced Security actions without the
licence (LESSONS L52, #129).

- `github/codeql-action/*` and `actions/dependency-review-action` in a workflow of a private or internal repository
  fail (exit 1), with workflow, line and the action; the same on a public repository passes (exit 0);
- `.harness/config.json` › `ghas.licensed: true` says the licence is bought: nothing is reported;
- comments, block scalars (a `run:` that mentions the action) and other actions are not matches; quoting and case
  are read; a `uses:` of a reusable workflow of another repository is not a match;
- the visibility comes from `--visibility` or `REPO_VISIBILITY`; unknown while an affected action is used is
  "could not check" (exit 2), never OK; unknown with no such action is OK (nothing to decide);
- an unreadable config or a wrong type is "could not check" (exit 2).
"""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ghas_check", ROOT / "scripts" / "ghas-check.py")
gc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gc)

CODEQL = """name: CodeQL
on: [push]
jobs:
  analyze:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@abc # v7
      - uses: github/codeql-action/init@abc # v4
      - uses: github/codeql-action/analyze@abc # v4
"""
DEPREVIEW = """name: Deps
on: [pull_request]
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: "actions/dependency-review-action@abc" # v4
"""
CLEAN = """name: CI
on: [push]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@abc
      - run: echo "uses: github/codeql-action/init@abc is a GHAS action"
      - run: echo "{a: 1, uses: github/codeql-action/init@abc}"
      - run: echo ${{ github.sha }}, uses: actions/dependency-review-action@abc
      - run: |
          # uses: actions/dependency-review-action@abc
          echo hi
"""


class Repo:
    """A temporary repository with workflow files and an optional config."""

    live = []

    def __init__(self, files, config=None, raw_config=None):
        self.tmp = tempfile.TemporaryDirectory()
        Repo.live.append(self.tmp)
        self.root = pathlib.Path(self.tmp.name)
        wf = self.root / ".github" / "workflows"
        wf.mkdir(parents=True)
        for name, text in files.items():
            (wf / name).write_text(text, encoding="utf-8")
        if config is not None or raw_config is not None:
            (self.root / ".harness").mkdir()
            (self.root / ".harness" / "config.json").write_text(
                raw_config if raw_config is not None else json.dumps(config), encoding="utf-8")

    def run(self, *args, env=None):
        out = io.StringIO()
        old = os.environ.pop("REPO_VISIBILITY", None)
        if env is not None:
            os.environ["REPO_VISIBILITY"] = env
        try:
            with contextlib.redirect_stdout(out):
                code = gc.main(["--root", str(self.root), *args])
        finally:
            os.environ.pop("REPO_VISIBILITY", None)
            if old is not None:
                os.environ["REPO_VISIBILITY"] = old
        return code, out.getvalue()


class GhasCheckTests(unittest.TestCase):
    def setUp(self):
        # No test reaches the real GitHub API, whatever GITHUB_REPOSITORY and `gh` the CI runner has.
        self._which = gc.shutil.which
        gc.shutil.which = lambda name: None

    def tearDown(self):
        gc.shutil.which = self._which
        while Repo.live:
            Repo.live.pop().cleanup()

    def test_private_repository_with_codeql_fails(self):
        code, out = Repo({"codeql.yml": CODEQL}).run("--visibility", "private")
        self.assertEqual(code, 1, out)
        self.assertIn(".github/workflows/codeql.yml:8", out)
        self.assertIn(".github/workflows/codeql.yml:9", out)
        self.assertIn("github/codeql-action/init", out)
        self.assertIn("ghas", out)  # names the switch

    def test_private_repository_with_dependency_review_fails(self):
        code, out = Repo({"deps.yml": DEPREVIEW}).run("--visibility", "private")
        self.assertEqual(code, 1, out)
        self.assertIn("deps.yml:7", out)
        self.assertIn("actions/dependency-review-action", out)

    def test_internal_repository_fails_like_private(self):
        self.assertEqual(Repo({"codeql.yml": CODEQL}).run("--visibility", "internal")[0], 1)

    def test_public_repository_passes(self):
        code, out = Repo({"codeql.yml": CODEQL, "deps.yml": DEPREVIEW}).run("--visibility", "public")
        self.assertEqual(code, 0, out)
        self.assertIn("public", out)

    def test_licence_switch_passes_a_private_repository(self):
        repo = Repo({"codeql.yml": CODEQL}, config={"ghas": {"licensed": True}})
        code, out = repo.run("--visibility", "private")
        self.assertEqual(code, 0, out)
        self.assertIn("licensed", out)

    def test_licence_switch_false_still_fails(self):
        repo = Repo({"codeql.yml": CODEQL}, config={"ghas": {"licensed": False}})
        self.assertEqual(repo.run("--visibility", "private")[0], 1)

    def test_other_actions_comments_and_block_scalars_are_not_matches(self):
        code, out = Repo({"ci.yml": CLEAN}).run("--visibility", "private")
        self.assertEqual(code, 0, out)

    def test_commented_uses_is_not_a_match(self):
        text = CODEQL.replace("      - uses: github/codeql-action", "      # - uses: github/codeql-action")
        self.assertEqual(Repo({"c.yml": text}).run("--visibility", "private")[0], 0)

    def test_quotes_and_case_are_read(self):
        text = DEPREVIEW.replace('"actions/dependency-review-action@abc"', "'Actions/Dependency-Review-Action@abc'")
        self.assertEqual(Repo({"d.yml": text}).run("--visibility", "private")[0], 1)

    def test_reusable_workflow_of_another_repository_is_not_a_match(self):
        text = "jobs:\n  a:\n    uses: someone/github/.github/workflows/codeql-action.yml@abc\n"
        self.assertEqual(Repo({"r.yml": text}).run("--visibility", "private")[0], 0)

    def test_flow_quoted_and_spaced_forms_are_matches(self):
        for line in ("      - {uses: github/codeql-action/init@abc}",
                     '      - "uses": github/codeql-action/init@abc',
                     "      - uses   : actions/dependency-review-action@abc",
                     "      - {name: x, uses: actions/dependency-review-action@abc}",
                     "    steps: [{name: x, uses: actions/dependency-review-action@abc}]"):
            text = "jobs:\n  a:\n    steps:\n" + line + "\n"
            code, out = Repo({"f.yml": text}).run("--visibility", "private")
            self.assertEqual(code, 1, line + out)

    def test_composite_action_folder_is_scanned(self):
        repo = Repo({"ci.yml": CLEAN})
        action = repo.root / ".github" / "actions" / "scan"
        action.mkdir(parents=True)
        (action / "action.yml").write_text("runs:\n  using: composite\n  steps:\n"
                                           "    - uses: github/codeql-action/init@abc\n", encoding="utf-8")
        code, out = repo.run("--visibility", "private")
        self.assertEqual(code, 1, out)
        self.assertIn(".github/actions/scan/action.yml:4", out)

    def test_sequence_item_block_scalar_is_skipped(self):
        text = ("jobs:\n  a:\n    steps:\n      - uses: actions/checkout@abc\n        with:\n          args:\n"
                "            - |\n              uses: github/codeql-action/init@abc\n            - >-\n"
                "              uses: actions/dependency-review-action@abc\n")
        code, out = Repo({"x.yml": text}).run("--visibility", "private")
        self.assertEqual(code, 0, out)

    def test_visibility_from_environment(self):
        repo = Repo({"codeql.yml": CODEQL})
        self.assertEqual(repo.run(env="private")[0], 1)
        self.assertEqual(repo.run(env="public")[0], 0)

    def test_flag_wins_over_environment(self):
        self.assertEqual(Repo({"codeql.yml": CODEQL}).run("--visibility", "public", env="private")[0], 0)

    def test_unknown_visibility_with_an_affected_action_is_could_not_check(self):
        code, out = Repo({"codeql.yml": CODEQL}).run()
        self.assertEqual(code, 2, out)
        self.assertIn("could not check", out)

    def test_visibility_falls_back_to_the_api(self):
        class Run:
            returncode, stdout = 0, "private\n"
        calls = []
        real_run, real_which, real_env = gc.subprocess.run, self._which, os.environ.get("GITHUB_REPOSITORY")
        gc.subprocess.run = lambda cmd, **kw: calls.append(cmd) or Run()
        gc.shutil.which = lambda name: "/usr/bin/gh"
        os.environ["GITHUB_REPOSITORY"] = "o/r"
        try:
            self.assertEqual(Repo({"codeql.yml": CODEQL}).run()[0], 1)
            self.assertEqual(calls[0][1:3], ["api", "repos/o/r"])
            calls.clear()
            self.assertEqual(Repo({"ci.yml": CLEAN}).run()[0], 0)  # nothing affected: no API call
            self.assertEqual(calls, [])
            Run.returncode = 1  # API refused: could not check, never OK
            self.assertEqual(Repo({"codeql.yml": CODEQL}).run()[0], 2)
        finally:
            gc.subprocess.run = real_run
            if real_env is None:
                os.environ.pop("GITHUB_REPOSITORY", None)
            else:
                os.environ["GITHUB_REPOSITORY"] = real_env

    def test_invalid_visibility_is_could_not_check(self):
        self.assertEqual(Repo({"codeql.yml": CODEQL}).run("--visibility", "secret")[0], 2)

    def test_unknown_visibility_without_an_affected_action_is_ok(self):
        code, out = Repo({"ci.yml": CLEAN}).run()
        self.assertEqual(code, 0, out)

    def test_no_workflow_folder_is_nothing_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(gc.main(["--root", tmp, "--visibility", "private"]), 0)
            self.assertIn("nothing checked", out.getvalue())

    def test_bad_config_is_could_not_check(self):
        for config in ({"ghas": []}, {"ghas": {"licensed": "yes"}}):
            self.assertEqual(Repo({"c.yml": CODEQL}, config=config).run("--visibility", "private")[0], 2, config)
        self.assertEqual(Repo({"c.yml": CODEQL}, raw_config="{").run("--visibility", "private")[0], 2)

    def test_the_harness_own_workflows_pass_on_a_private_repository(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(gc.main(["--root", str(ROOT), "--visibility", "private"]), 0, out.getvalue())
            self.assertEqual(gc.main(["--root", str(ROOT), "--dir", "templates/.github/workflows",
                                      "--visibility", "private"]), 0, out.getvalue())


if __name__ == "__main__":
    unittest.main()
