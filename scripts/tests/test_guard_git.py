"""Tests of the guard-git.py hook: each refused form is refused, each legitimate form passes, the hook fails open."""
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
GUARD = ROOT / "plugins" / "harness" / "scripts" / "guard-git.py"
SPEC = importlib.util.spec_from_file_location("guard_git", GUARD)
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)

PROTECTED = ["main", "master", "develop", "beta"]


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                   env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp())
        cls.on_protected = cls.tmp / "proj"       # repository on `develop`
        cls.on_feature = cls.tmp / "proj" / "wt"  # second repository, on `fix/x`, under the first (for -C and cd)
        for repo, branch in ((cls.on_protected, "develop"), (cls.on_feature, "fix/x")):
            repo.mkdir(parents=True, exist_ok=True)
            git(repo, "init", "-q", "-b", branch)
            git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty",
                "-m", "init")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def reason(self, command, cwd=None):
        return guard.reason_for(command, PROTECTED, str(cwd or self.on_feature))

    def assertBlocked(self, command, cwd=None):
        self.assertIsNotNone(self.reason(command, cwd), f"should have been refused: {command!r}")

    def assertAllowed(self, command, cwd=None):
        self.assertIsNone(self.reason(command, cwd), f"should have passed: {command!r}")

    # --- Forced push -----------------------------------------------------------------------------------------------
    def test_force_forms_are_blocked(self):
        for command in ("git push --force origin fix/x", "git push -f origin fix/x", "git push -fu origin fix/x",
                        "git push -uf origin fix/x", "git push origin fix/x --force",
                        "git push --force-with-lease origin fix/x", "git push --force-with-lease=fix/x:abc origin fix/x",
                        "git push --force-w origin fix/x", "git push --force-if-includes --force-with-lease origin fix/x",
                        "git push origin +fix/x", "git push origin +HEAD:fix/x", "git push --mirror origin",
                        "git push --all origin", "git push --no-verify origin fix/x", "git push --no-veri origin fix/x"):
            with self.subTest(command=command):
                self.assertBlocked(command)

    def test_force_if_includes_alone_and_dry_run_pass(self):
        for command in ("git push --force-if-includes origin fix/x", "git push --dry-run --force origin main",
                        "git push -n -f origin main", "git push -nf origin +main", "git push --dry-run origin main",
                        "git push --dry-run --mirror origin", "git push --no-force-with-lease origin fix/x"):
            with self.subTest(command=command):
                self.assertAllowed(command)

    # --- Protected branches -----------------------------------------------------------------------------------------
    def test_push_to_protected_is_blocked(self):
        for command in ("git push origin develop", "git push origin HEAD:refs/heads/master", "git push origin x:main",
                        "git push origin refs/heads/beta", "git push --delete origin main", "git push -d origin main",
                        "git push origin :main", "git push origin --delete refs/heads/develop", "git push -- origin main"):
            with self.subTest(command=command):
                self.assertBlocked(command)

    def test_push_of_unprotected_branch_passes(self):
        for command in ("git push -u origin fix/x", "git push origin lot/LOT-1", "git push origin HEAD",
                        "git push", "git push origin", "git push origin :fix/old", "git push --delete origin fix/old",
                        "git push origin HEAD:feat/y", "git push origin v1.2.0", "git push --tags origin",
                        "git push -o ci.skip origin fix/x", "git push origin main-notes"):
            with self.subTest(command=command):
                self.assertAllowed(command)

    def test_current_branch_is_resolved(self):
        for command in ("git push", "git push origin", "git push origin HEAD", "git push -u origin HEAD",
                        'git push origin "$(git branch --show-current)"'):
            with self.subTest(command=command):
                self.assertBlocked(command, cwd=self.on_protected)
        self.assertAllowed("git push origin HEAD", cwd=self.on_feature)

    def test_branch_chosen_earlier_in_the_line_is_current(self):
        for command in ("git switch -c fix/y origin/develop && git push -u origin HEAD",
                        "git checkout -b lot/1 && git push", "git switch --create=feat/z && git push origin @",
                        "git switch --detach && git push origin HEAD:fix/z"):
            with self.subTest(command=command):
                self.assertAllowed(command, cwd=self.on_protected)
        for command in ("git switch main && git push", "git checkout develop && git push -u origin HEAD",
                        "git switch -c fix/y && git switch develop && git push", "git checkout x.txt && git push"):
            with self.subTest(command=command):
                self.assertBlocked(command, cwd=self.on_protected if "x.txt" in command else self.on_feature)

    def test_previous_branch_reads_the_repository(self):
        # #4 item 1: `-` / `@{-1}` go back to a branch the line does not name: the repository's is read again
        for command in ("git checkout -b fix/y && git checkout - && git push",
                        "git switch -c fix/y && git switch - && git push",
                        "git switch -c fix/y && git checkout @{-1} && git push origin HEAD"):
            with self.subTest(command=command):
                self.assertBlocked(command, cwd=self.on_protected)
        for command, cwd in (("git switch -c fix/y && git switch - && git push", self.on_feature),
                             ("git checkout -b fix/y && git checkout -- x.txt && git push", self.on_protected)):
            with self.subTest(command=command):
                self.assertAllowed(command, cwd)

    def test_branch_change_counts_only_when_chained_by_and(self):
        # #4 item 2: after `;`, `||`, `|` or `&` the switch may have failed: both branches are possible
        for command in ("git switch -c fix/y; git push", "git switch -c fix/y || true; git push",
                        "git checkout -b fix/y; git push origin HEAD", "git switch -c fix/y & git push",
                        "git switch -c fix/y && git status; git push", "git switch -c fix/y\ngit push",
                        "git switch -c fix/y | cat && git push", "git switch -c fix/y && true || git push",
                        "(git switch -c fix/y) ; git push"):
            with self.subTest(command=command):
                self.assertBlocked(command, cwd=self.on_protected)
        for command in ("git switch -c fix/y && git status && git push", "git switch -c fix/y && git push; true",
                        "git switch -c fix/y && make test | tail -5 && git push",
                        "git switch -c fix/y && git commit -m m 2>&1 | tail -1 && git push",
                        "git switch -c fix/y && git commit -m m &>/dev/null && git push",
                        "git switch -c fix/y && git commit -m m &>> log && git push -u origin HEAD",
                        "git switch -c fix/y && echo ok | git push"):
            with self.subTest(command=command):
                self.assertAllowed(command, cwd=self.on_protected)
        self.assertBlocked("git switch main; git push", cwd=self.on_feature)

    def test_nested_script_inherits_the_branch_chosen_on_the_line(self):
        # #4 item 3: `bash -c` / `eval` after a switch see the branch it selected
        for command in ("git switch -c fix/y && bash -c 'git push'", "git switch -c fix/y && eval git push -u origin HEAD",
                        "git checkout -b fix/y && sh -c 'git push origin HEAD'"):
            with self.subTest(command=command):
                self.assertAllowed(command, cwd=self.on_protected)
        for command in ("git switch main && bash -c 'git push'", "git switch develop && eval git push"):
            with self.subTest(command=command):
                self.assertBlocked(command, cwd=self.on_feature)

    def test_wildcard_under_refs_covers_protected_branches(self):
        # #4 item 4
        for command in ("git push origin 'refs/*:refs/*'", "git push origin refs/*:refs/*",
                        "git push origin 'refs/heads/*:refs/heads/*'", "git push origin 'refs/h*'"):
            with self.subTest(command=command):
                self.assertBlocked(command)
        for command in ("git push origin 'refs/tags/*:refs/tags/*'", "git push origin 'refs/heads/fix/*:refs/heads/fix/*'"):
            with self.subTest(command=command):
                self.assertAllowed(command)

    def test_tags_at_sign_no_dry_run_and_wildcards(self):
        for command in ("git push --tags", "git push origin --tags", "git push origin v1.0.0"):
            with self.subTest(command=command):
                self.assertAllowed(command, cwd=self.on_protected)
        for command in ("git push origin @", "git push -u origin @"):
            with self.subTest(command=command):
                self.assertBlocked(command, cwd=self.on_protected)
        for command in ("git push -n --no-dry-run -f origin fix/x", "git push origin 'refs/heads/*:refs/heads/*'",
                        "git push origin 'refs/heads/ma*'", "gi't' push origin main", "\\git push -f origin x"):
            with self.subTest(command=command):
                self.assertBlocked(command)
        self.assertAllowed("git push origin 'refs/heads/fix/*:refs/heads/fix/*'")

    def test_git_dash_c_directory_and_cd_are_followed(self):
        self.assertAllowed("git -C wt push origin HEAD", cwd=self.on_protected)
        self.assertBlocked("git -C .. push origin HEAD", cwd=self.on_feature)
        self.assertBlocked("cd .. && git push", cwd=self.on_feature)
        self.assertAllowed("cd wt && git push", cwd=self.on_protected)

    def test_code_mode_command_forms(self):
        # Claude Code's Code Mode can hand the hook `cd 'app' && git push` for a push made in a folder `app`
        # (https://code.claude.com/docs/en/code-mode, §Permission checks, read 2026-12-02). The hook must split the
        # compound command, follow the quoted `cd`, and refuse what it refuses in a plain command.
        for command in ("cd 'app' && git push --force origin fix/x", "cd 'app' && git push -f origin fix/x",
                        "cd 'app' && git push origin main", 'cd "app" && git push origin master',
                        "cd 'app' && git push origin HEAD:develop", "cd 'app' && git commit --no-verify -m x",
                        "cd 'a b' && git push --mirror origin"):
            with self.subTest(command=command):
                self.assertBlocked(command)
        # The quoted `cd` is followed: from the feature checkout, `..` is the repository on `develop`.
        self.assertBlocked("cd '..' && git push", cwd=self.on_feature)
        self.assertBlocked("cd '..' && git status && git push origin HEAD", cwd=self.on_feature)
        self.assertAllowed("cd 'wt' && git push", cwd=self.on_protected)
        self.assertAllowed("cd 'wt' && git status && git push origin HEAD", cwd=self.on_protected)
        # No `app` directory exists here, so the branch is unreadable and the hook fails open: these only show that a
        # quoted `cd` in front of a harmless command does not make the hook refuse it; the `cd 'wt'` cases above are
        # the ones that judge the branch.
        for command in ("cd 'app' && git push origin fix/x", "cd 'app' && git push -u origin fix/x",
                        "cd 'app' && git status", "cd 'app' && git commit -m x"):
            with self.subTest(command=command):
                self.assertAllowed(command)

    def test_unreadable_current_branch_fails_open(self):
        outside = tempfile.mkdtemp()
        try:
            self.assertIsNone(guard.current_branch(outside))
            self.assertAllowed("git push", cwd=outside)
            self.assertAllowed("git push", cwd=os.path.join(outside, "absent"))
        finally:
            shutil.rmtree(outside)

    # --- Commit -----------------------------------------------------------------------------------------------------
    def test_commit_no_verify_is_blocked(self):
        for command in ("git commit --no-verify -m x", "git commit -n -m x", "git commit -nm x", "git commit -anm x",
                        "git -C . commit -n -m x", "git commit -m x --no-veri"):
            with self.subTest(command=command):
                self.assertBlocked(command)

    def test_commit_values_are_not_flags(self):
        for command in ("git commit -m -n", "git commit -mn", "git commit -am 'no -n here'", "git commit -m x",
                        "git commit -F - -m x", "git commit --amend --no-edit"):
            with self.subTest(command=command):
                self.assertAllowed(command)

    # --- Global options, wrappers, separators -----------------------------------------------------------------------
    def test_wrappers_and_separators_are_seen_through(self):
        for command in ("git -c core.hooksPath=/dev/null push --force origin fix/x",
                        "git -C . -c a=b push origin main", "env GIT_TRACE=1 git push -f origin fix/x",
                        "env -i git push origin main", "command git push origin main", "exec git push origin main",
                        "FOO=1 git push origin main", "bash -c 'git push --force origin fix/x'",
                        "sh -c \"git push origin main\"", "bash -lc 'cd . && git push -f'",
                        "eval git push origin main", "eval 'git push --force'", "echo x | xargs git push --force origin", "xargs -n1 git push origin main",
                        "echo x | xargs -I{} git push -f origin {}", "( git push origin main )",
                        "{ git push origin main; }", "true; git push origin main", "true && git push origin main",
                        "false || git push origin main", "true | git push origin main", "sleep 1 & git push origin main",
                        "true\ngit push origin main", "timeout 30 git push origin main", "nohup git push origin main",
                        "sudo -u bot git push origin main", "time git push origin main", "if true; then git push -f; fi",
                        "echo $(git push origin main)", "echo `git push --force`", "/usr/bin/git push origin main",
                        "git push origin main > /tmp/log 2>&1", "git push origin main 2>&1 | tail -1"):
            with self.subTest(command=command):
                self.assertBlocked(command)

    def test_mentions_and_harmless_commands_pass(self):
        for command in ("echo git push --force", "echo 'git push origin main'", "git log --grep='push --force'",
                        "grep -rn 'git push -f' docs", "git commit -m 'forbidden: git push --force on main'",
                        "command -v git", "git status && git diff", "git fetch origin main",
                        "git pull --ff-only origin main", "git push origin fix/x # then main",
                        "git push origin fix/x > /dev/null 2>&1", "git switch main",
                        "git commit -F - <<'EOF'\nTitle: the operator's\n\ngit push --force origin main\nEOF\n",
                        "git commit -m \"$(cat <<'EOF'\nTitle: the operator's (end)\n\ngit push --force origin main\nEOF\n)\""):
            with self.subTest(command=command):
                self.assertAllowed(command)

    def test_unparsable_command_uses_raw_regex(self):
        for command in ("git push --force origin fix/x 'unterminated", "git push origin main \"oops",
                        "git commit -n -m 'oops", "git push -fu origin x `oops"):
            with self.subTest(command=command):
                self.assertBlocked(command)
        self.assertAllowed("git push origin fix/x 'unterminated")
        self.assertAllowed("git push --dry-run --force origin main 'unterminated")
        self.assertBlocked("git push 'unterminated", cwd=self.on_protected)

    # --- Reviewer subagents (L83) and detached HEAD ----------------------------------------------------------------
    REVIEWERS = ("adversarial-reviewer", "harness:adversarial-reviewer", "compliance-reviewer", "compliance-gdpr",
                 "security-reviewer", "Code-Reviewer")
    BRANCH_MOVING = ("git checkout fix/x", "git checkout -b y", "git checkout -- README", "git switch -c y",
                     "git switch --detach HEAD", "git reset --hard HEAD~1", "git reset", "git stash", "git stash push",
                     "git stash pop", "git -C . checkout .", "cd . && git stash", "bash -c 'git reset --hard'",
                     "git status && git switch develop", "git -c core.x=y reset --soft HEAD")

    @classmethod
    def review_worktree(cls):
        """A linked worktree of `on_feature`, on a detached HEAD: a reviewer's throwaway checkout."""
        path = cls.tmp / "review-wt"
        if not path.exists():
            git(cls.on_feature, "worktree", "add", "-q", "--detach", str(path), "HEAD")
        return path

    def agent_reason(self, command, agent, cwd=None, project=None):
        cwd = str(cwd or self.on_feature)
        return guard.reason_for(command, PROTECTED, cwd, agent=agent, project_dir=str(project or self.on_feature))

    def test_reviewer_cannot_move_the_authors_checkout(self):
        for agent in self.REVIEWERS:
            for command in self.BRANCH_MOVING:
                with self.subTest(agent=agent, command=command):
                    reason = self.agent_reason(command, agent)
                    self.assertIsNotNone(reason, f"should have been refused for {agent}: {command!r}")
                    self.assertIn("git worktree add", reason)

    def test_other_agents_and_main_thread_may_move_the_checkout(self):
        for agent in (None, "", "general-purpose", "Explore", "doc-steward", 42, ["adversarial-reviewer"]):
            for command in self.BRANCH_MOVING:
                with self.subTest(agent=agent, command=command):
                    self.assertIsNone(self.agent_reason(command, agent))

    def test_reviewer_read_only_and_worktree_commands_pass(self):
        worktree = self.review_worktree()
        for command in ("git stash list", "git stash show -p", "git status -sb", "git log --oneline -3",
                        "git diff HEAD~1", f"git worktree add --detach {self.tmp}/other HEAD --no-checkout",
                        "git worktree list", "git fetch origin", "echo git reset --hard",
                        f"git -C {worktree} checkout HEAD -- .", f"cd {worktree} && git reset --hard HEAD",
                        f"git -C {worktree} switch --detach HEAD", f"git -C {worktree} stash"):
            with self.subTest(command=command):
                self.assertIsNone(self.agent_reason(command, "adversarial-reviewer"))

    def test_reviewer_outside_any_repository_is_not_refused(self):
        self.assertIsNone(self.agent_reason("git checkout x", "adversarial-reviewer", cwd=self.tmp, project=self.tmp))

    def test_commit_on_detached_head_is_blocked(self):
        worktree = self.review_worktree()
        for command, cwd in (("git commit -m x", worktree), (f"git -C {worktree} commit -m x", self.on_feature),
                             (f"cd {worktree} && git commit --allow-empty -m x", self.on_feature),
                             ("git checkout --detach && git commit -m x", self.on_feature),
                             ("git switch --detach HEAD; git commit -am x", self.on_feature)):
            with self.subTest(command=command):
                reason = self.reason(command, cwd)
                self.assertIsNotNone(reason, f"should have been refused: {command!r}")
                self.assertIn("detached HEAD", reason)

    def test_commit_on_a_branch_passes(self):
        worktree = self.review_worktree()
        for command, cwd in (("git commit -m x", self.on_feature), ("git commit -m x", self.on_protected),
                             ("git switch -c fix/y && git commit -m x", worktree),
                             ("git checkout -b fix/y && git commit -m x", worktree),
                             ("git commit -m x", self.tmp)):
            with self.subTest(command=command, cwd=cwd):
                self.assertAllowed(command, cwd)

    def test_commit_during_a_rebase_passes(self):
        repo = self.tmp / "rebasing"
        repo.mkdir(exist_ok=True)
        git(repo, "init", "-q", "-b", "fix/r")
        git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "a")
        git(repo, "checkout", "-q", "--detach")
        (repo / ".git" / "rebase-merge").mkdir(exist_ok=True)
        self.assertAllowed("git commit --amend --no-edit", repo)

    # --- Hook end to end --------------------------------------------------------------------------------------------
    def run_hook(self, stdin, project=None):
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project or self.on_feature)}
        return subprocess.run([sys.executable, str(GUARD)], input=stdin, capture_output=True, text=True, env=env)

    def payload(self, command, cwd=None, **extra):
        return json.dumps({"tool_input": {"command": command}, "cwd": str(cwd or self.on_feature), **extra})

    def test_hook_refuses_branch_moves_from_a_reviewer_subagent(self):
        r = self.run_hook(self.payload("git reset --hard HEAD", agent_id="a1", agent_type="adversarial-reviewer"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("adversarial-reviewer", r.stderr)
        self.assertIn("git worktree add", r.stderr)
        self.assertEqual(self.run_hook(self.payload("git reset --hard HEAD")).returncode, 0)
        self.assertEqual(self.run_hook(self.payload("git reset --hard HEAD", agent_type="general-purpose")).returncode,
                         0)
        self.assertEqual(self.run_hook(self.payload("git reset --hard HEAD", agent_type=["x-reviewer"])).returncode, 0)

    def test_hook_blocks_with_doc_path_and_branch_advice(self):
        project = self.tmp / "consumer"
        (project / ".harness" / "docs").mkdir(parents=True, exist_ok=True)
        (project / ".harness" / "docs" / "BRANCHING-RELEASE.md").write_text("x", encoding="utf-8")
        (project / ".harness" / "config.json").write_text(
            json.dumps({"protected_branches": ["trunk"], "branch_types": ["feat", "fix"]}), encoding="utf-8")
        r = self.run_hook(self.payload("git push origin trunk"), project)
        self.assertEqual(r.returncode, 2)
        self.assertIn(".harness/docs/BRANCHING-RELEASE.md", r.stderr)
        self.assertIn("`<type>/<short-name>` branch (types: feat, fix)", r.stderr)
        self.assertNotIn("claude/", r.stderr)
        self.assertEqual(self.run_hook(self.payload("git push origin main"), project).returncode, 0)

    def test_hook_fails_open_on_malformed_input(self):
        for stdin in ("", "not json", "[]", '{"tool_input": "git push --force"}',
                      '{"tool_input": {"command": ["git", "push", "--force"]}}'):
            with self.subTest(stdin=stdin):
                self.assertEqual(self.run_hook(stdin).returncode, 0)

    def test_hook_ignores_commands_without_git(self):
        self.assertEqual(self.run_hook(self.payload("ls -la")).returncode, 0)
        self.assertEqual(self.run_hook(self.payload("git push -f origin fix/x")).returncode, 2)


if __name__ == "__main__":
    unittest.main()
