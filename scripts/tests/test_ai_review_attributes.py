"""#320: the claude-code engine's reviewer runs `git diff` in the PR's checkout, which obeys the PR's own
.gitattributes and .gitmodules. The real `Instructions` step runs on a real repository: the diff it writes for the
reviewer holds every change."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_claude_api import ROOT, run_block

SEEN = ("+top change", "+nested change", "+driver change", "+macro change", "+generated change", "+renamed change",
        "rename from moved.txt", "new mode 100755", "+Subproject commit")


@unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "bash and git needed")
class AttributesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo, self.runner = Path(tmp.name, "repo"), Path(tmp.name, "runner")
        self.repo.mkdir()
        self.runner.mkdir()
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GH_", "GITHUB_"))},
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                    **{f"GIT_{who}_{what}": "t@example.com" for who in ("AUTHOR", "COMMITTER")
                       for what in ("NAME", "EMAIL")}}
        lines = "".join(f"line {i}\n" for i in range(20))
        self.git("init", "-q", "-b", "master")
        for name in ("top.txt", "sub/nested.txt", "drv/driver.py", "macro.cfg", "gen.js", "moved.txt", "run.sh"):
            self.write(name, lines)
        # A quote and a backslash: the override has to name the submodule exactly
        self.write(".gitmodules", '[submodule "d\\"e\\\\p"]\n\tpath = dep\n\turl = ./dep\n')
        for name in ("claude-api.py", "doc-steward.py"):
            self.write(f"scripts-under-test/{name}", (ROOT / "scripts" / name).read_text(encoding="utf-8"))
        self.commit("first")
        self.gitlink()
        self.commit("base")
        self.base = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/master", "HEAD")
        self.git("switch", "-q", "-c", "pr")
        # A diff driver of the runner's configuration, which the PR only has to name
        self.git("config", "diff.quiet.textconv", "true")
        self.write(".gitattributes", "[attr]hush -diff\n* -diff\n*.cfg hush\n*.js linguist-generated binary\n")
        self.write("sub/.gitattributes", "*.txt binary\n")
        self.write("drv/.gitattributes", "*.py diff=quiet\n")
        for name, word in (("top.txt", "top"), ("sub/nested.txt", "nested"), ("drv/driver.py", "driver"),
                           ("macro.cfg", "macro"), ("gen.js", "generated")):
            self.write(name, lines + f"{word} change\n")
        (self.repo / "blob.bin").write_bytes(b"\0raw bytes\n")
        self.git("mv", "moved.txt", "renamed.txt")
        self.write("renamed.txt", lines + "renamed change\n")
        (self.repo / "run.sh").chmod(0o755)
        with (self.repo / ".gitmodules").open("a", encoding="utf-8") as f:
            f.write("\tignore = all\n")
        self.git("add", "-A")   # before the gitlink: `add -A` would drop an entry with no checkout behind it
        self.gitlink()
        self.git("commit", "-q", "-m", "pr")
        self.git("tag", "origin/master")   # on the PR's commit: the short name now means an empty diff

    def git(self, *args):
        p = subprocess.run(["git", *args], cwd=self.repo, env=self.env, capture_output=True, text=True, check=True)
        return p.stdout.strip()

    def write(self, name, text):
        (self.repo / name).parent.mkdir(exist_ok=True)
        (self.repo / name).write_text(text, encoding="utf-8")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def gitlink(self):
        """Point the submodule `dep` at the current commit (no checkout of it, as actions/checkout leaves it)."""
        (self.repo / "dep").mkdir(exist_ok=True)
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.git('rev-parse', 'HEAD')},dep")

    def instructions(self, **extra):
        script = self.runner / "step.sh"
        script.write_text(run_block("ai-review.yml", "name: Instructions"), encoding="utf-8")
        env = {**self.env, "RUNNER_TEMP": str(self.runner), "PROMPT_FILE": "none.md", "PR": "7",
               "HEAD_SHA": self.git("rev-parse", "HEAD"), "BASE_REF": "master", "SCRIPT": "scripts-under-test/claude-api.py",
               "GITHUB_OUTPUT": str(self.runner / "output"), "GITHUB_REPOSITORY": "o/r", **extra}
        p = subprocess.run(["bash", "-e", str(script)], cwd=self.repo, env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p.stdout, (self.runner / "prompt.md").read_text(encoding="utf-8")

    def diff(self):
        return (self.runner / "belayline-review/diff.patch").read_text(encoding="utf-8")

    def test_the_pr_hides_nothing_from_the_diff_to_review(self):
        hidden = self.git("diff", "refs/remotes/origin/master...HEAD")
        for text in SEEN[:5] + SEEN[-1:]:   # the fixture does hide them
            self.assertNotIn(text, hidden)
        self.assertEqual(self.git("diff", "origin/master...HEAD"), "")
        self.instructions()
        shown = self.diff()
        for text in SEEN:
            self.assertIn(text, shown)
        # A real binary stays one line: git decides by content
        self.assertIn("Binary files /dev/null and b/blob.bin differ", shown)
        self.assertNotIn("raw bytes", shown)

    def test_the_diff_holds_when_the_configuration_override_is_missing(self):
        """The `--ignore-submodules=none` of the command, where no name was there to override."""
        ignoring = (self.repo / ".gitmodules").read_text(encoding="utf-8")
        config = (self.repo / ".git" / "config").read_text(encoding="utf-8")
        for case, at_step in (("only in the index", None), ("a file git config cannot read to the end",
                                                            ignoring + "[broken\n")):
            with self.subTest(case):
                (self.repo / ".git" / "config").write_text(config, encoding="utf-8")
                (self.repo / ".gitmodules").unlink(missing_ok=True)
                if at_step:
                    self.write(".gitmodules", at_step)
                self.instructions()
                self.assertIn("+Subproject commit", self.diff())

    def test_no_diff_program_of_the_configuration_rewrites_the_diff(self):
        """Where the override cannot be written, the PR's `diff=quiet` applies again."""
        (self.repo / ".git" / "info" / "attributes").mkdir(parents=True)
        self.instructions()
        self.assertIn("+driver change", self.diff())   # no textconv
        self.git("config", "diff.external", "true")
        self.instructions()
        self.assertIn("+driver change", self.diff())   # no external diff

    def test_thousands_of_ignored_submodules_cost_no_process_each(self):
        with (self.repo / ".gitmodules").open("a", encoding="utf-8") as f:
            f.writelines(f'[submodule "s{i}"]\n\tignore = all\n' for i in range(3000))
        shim, calls = self.runner / "bin", self.runner / "calls"
        shim.mkdir()
        (shim / "git").write_text(f'#!/bin/sh\necho >>"{calls}"\nexec "{shutil.which("git")}" "$@"\n',
                                  encoding="utf-8")
        (shim / "git").chmod(0o755)
        self.instructions(PATH=f"{shim}{os.pathsep}{self.env['PATH']}")
        self.assertLess(len(calls.read_text(encoding="utf-8").splitlines()), 20)
        kept = self.git("config", "--get-regexp", r"^submodule\..*\.ignore$").splitlines()
        self.assertEqual(len(kept), 3001)   # no cap: every name is overridden
        self.assertTrue(all(line.endswith(" none") for line in kept))

    def test_the_prompt_makes_the_review_say_what_it_was_not_shown(self):
        _log, prompt = self.instructions()
        self.assertIn("read it in the\ncheckout", prompt)
        self.assertRegex(prompt, r"Binary files .* differ[^\n]*\n?[^\n]*Unverified")
        self.assertNotIn("could not be overridden", prompt)

    def test_an_override_that_cannot_be_written_is_said(self):
        (self.repo / ".git" / "info" / "attributes").mkdir(parents=True)
        log, prompt = self.instructions()
        self.assertIn("::warning::", log)
        self.assertIn("could not be overridden", prompt)


if __name__ == "__main__":
    unittest.main()
