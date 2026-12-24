"""Tests of `orch-state.py --leftovers` (#341): read-only, offline (the HTTP function is injected)."""
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("orch_state", ROOT / "scripts" / "orch-state.py")
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)

REPO = "acme/app"
ENV = {"GH_TOKEN": "test-token", "GITHUB_REPOSITORY": REPO}


def sha(n):
    return f"{n:07x}" + "0" * 33


def branch(name, n, protected=False):
    return {"name": name, "commit": {"sha": sha(n)}, "protected": protected}


def pull(number, ref, n, merged=True, base="master", repo=REPO):
    return {"number": number, "merged_at": "2026-01-01T00:00:00Z" if merged else None,
            "head": {"ref": ref, "sha": sha(n), "repo": {"full_name": repo} if repo else None},
            "base": {"ref": base}}


class Fake:
    def __init__(self, branches=(), closed=(), opened=(), live=True, rules=None, fail=(), late=(), answers=None,
                 full_name=REPO, error="HTTP 500", repository=None):
        self.late, self.answers, self.full_name, self.error = list(late), answers or {}, full_name, error
        self.repository = repository
        self.data = {"branches": list(branches), "closed": list(closed), "open": list(opened)}
        self.live, self.rules, self.fail, self.calls = live, rules or {}, fail, []

    def __call__(self, path, method="GET", payload=None):
        assert method == "GET", f"the check wrote: {method} {path}"
        self.calls.append(path)
        for part in self.fail:
            if part in path:
                raise st.FetchError(f"GET {path}: {self.error}")
        for part, answer in self.answers.items():
            if part in path:
                return answer
        if path == f"/repos/{REPO}" and self.repository:
            return self.repository
        if path == f"/repos/{REPO}":
            info = {"full_name": self.full_name, "default_branch": "master"}
            if self.live is not None:
                info["delete_branch_on_merge"] = self.live
            return info
        if "/rules/branches/" in path:
            name = path.split("/rules/branches/")[1].split("?")[0]
            return [{"type": t} for t in self.rules.get(name, [])]
        query = urllib.parse.parse_qs(path.partition("?")[2])
        if "head" in query:   # one branch asked: `late` are the open PRs the paged list missed
            owner, _, ref = query["head"][0].partition(":")
            return [p for p in self.data["open"] + self.late if p["head"]["ref"] == ref and p["head"]["repo"]
                    and p["head"]["repo"]["full_name"].split("/")[0].lower() == owner.lower()]
        if "base" in query:
            return [p for p in self.data["open"] + self.late if p["base"]["ref"] == query["base"][0]]
        kind = "branches" if "/branches?" in path else "closed" if "state=closed" in path else "open"
        page = int(path.rsplit("&page=", 1)[1])
        return self.data[kind][(page - 1) * 100:page * 100]


class LeftoverTests(unittest.TestCase):
    def check(self, http, config=None, declared=True, env=ENV, settings=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            if config is not None:
                (root / ".harness").mkdir()
                text = config if isinstance(config, str) else json.dumps(config)
                (root / ".harness" / "config.json").write_text(text, encoding="utf-8")
            if declared is not None:
                (root / ".github").mkdir()
                text = settings or json.dumps({"repository": {"delete_branch_on_merge": declared}})
                (root / ".github" / "repo-settings.json").write_text(text, encoding="utf-8")
            out = io.StringIO()
            code = st.run(["--leftovers", "--root", str(root)], http=http, env=env, out=out)
        return code, out.getvalue()

    def listed(self, out):
        return [line for line in out.splitlines() if line.startswith("- `")]

    def one(self, **kw):
        """`fix/a`, merged by PR 7 at its head."""
        return Fake([branch("fix/a", 2)], [pull(7, "fix/a", 2)], **kw)

    def test_any_ruleset_rule_leaves_the_branch_out_and_is_counted(self):
        for rule in ("pull_request", "update", "non_fast_forward", "required_status_checks"):
            code, out = self.check(self.one(rules={"fix/a": [rule]}))
            self.assertEqual((code, self.listed(out)), (0, []), out)
            self.assertIn("1 branch left out: a ruleset applies", out)
            self.assertNotIn("No leftover", out)

    def test_protected_branches_falls_back_as_guard_git_does(self):
        http = Fake([branch("beta", 2)], [pull(7, "beta", 2)])
        for value in ([], [1], "prod", None):
            self.assertEqual(self.listed(self.check(http, config={"protected_branches": value})[1]), [], value)
        self.assertEqual(self.listed(self.check(http)[1]), [])
        mixed = Fake([branch("beta", 2), branch("prod", 3)], [pull(7, "beta", 2), pull(8, "prod", 3)])
        self.assertEqual(self.listed(self.check(mixed, config={"protected_branches": ["prod", 1]})[1]), [])

    def test_open_pull_request_missed_by_the_paged_list_is_found_before_listing(self):
        for late in (pull(9, "fix/a", 2), pull(9, "other", 4, base="fix/a"),
                     pull(9, "other", 4, base="fix/a", repo="someone/app")):
            _, out = self.check(self.one(late=[late]))
            self.assertEqual(self.listed(out), [], out)
            self.assertIn("1 branch left out: an open pull request uses it", out)
            self.assertNotIn("No leftover", out)

    def test_unreadable_recheck_leaves_the_branch_out(self):
        for part in ("&head=", "&base=", "/rules/"):
            for http in (self.one(fail=(part,)), self.one(answers={part: {"message": "x"}}),
                         self.one(answers={part: None})):
                _, out = self.check(http)
                self.assertEqual(self.listed(out), [], out)
                self.assertIn("1 branch left out: its rulesets or pull requests could not be read", out)
                self.assertNotIn("No leftover", out)

    def test_in_a_fork_a_branch_with_an_open_pull_request_upstream_is_left_out(self):   # #348
        upstream = "/repos/up/app/pulls?state=open&head=acme%3Afix%2Fa&"
        repo = {"full_name": REPO, "default_branch": "master", "fork": True, "parent": {"full_name": "up/app"},
                "source": {"full_name": "up/app"}}
        _, out = self.check(self.one(answers={upstream: [pull(9, "fix/a", 2)]}), declared=None)
        self.assertEqual(len(self.listed(out)), 1, out)   # not a fork: the parent is not asked
        for answer, why in (([pull(9, "fix/a", 2)], "an open pull request uses it"),
                            ({"message": "Not Found"}, "its rulesets or pull requests could not be read")):
            http = self.one(answers={upstream: answer}, repository=repo)
            _, out = self.check(http)
            self.assertEqual(self.listed(out), [], out)
            self.assertIn(f"1 branch left out: {why}", out)
        http = self.one(answers={upstream: []}, repository=repo)
        self.assertEqual(len(self.listed(self.check(http)[1])), 1)
        _, out = self.check(self.one(repository={"full_name": REPO, "default_branch": "master", "fork": True}))
        self.assertEqual(self.listed(out), [], out)
        self.assertIn("1 branch left out: this fork's parent or root repository is not said", out)
        _, out = self.check(self.one(answers={"/repos/up/app/pulls?": []}, repository={   # the root is not said
            "full_name": REPO, "default_branch": "master", "fork": True, "parent": {"full_name": "up/app"}}))
        self.assertEqual(self.listed(out), [], out)

    def test_in_a_fork_of_a_fork_the_root_repository_is_asked_too(self):   # #348
        root = "/repos/root/app/pulls?state=open&head=acme%3Afix%2Fa&"
        repo = {"full_name": REPO, "default_branch": "master", "fork": True, "parent": {"full_name": "up/app"},
                "source": {"full_name": "root/app"}}
        empty = {"/repos/up/app/pulls?": []}
        for answer, why in (([pull(9, "fix/a", 2)], "an open pull request uses it"),
                            (None, "its rulesets or pull requests could not be read")):
            _, out = self.check(self.one(answers={root: answer, **empty}, repository=repo))
            self.assertEqual(self.listed(out), [], out)
            self.assertIn(f"1 branch left out: {why}", out)
        http = self.one(answers={root: [], **empty}, repository=repo)
        self.assertEqual(len(self.listed(self.check(http)[1])), 1)
        same = self.one(answers=empty, repository=dict(repo, source={"full_name": "up/app"}))
        self.check(same)
        self.assertEqual(len([c for c in same.calls if c.startswith("/repos/up/app/")]), 1, same.calls)

    def test_a_repository_that_is_not_a_fork_asks_no_parent(self):
        http = self.one(repository={"full_name": REPO, "default_branch": "master", "fork": False,
                                    "parent": {"full_name": "up/app"}, "source": {"full_name": "up/app"}})
        self.assertEqual(len(self.listed(self.check(http)[1])), 1)
        self.assertFalse([c for c in http.calls if "up/app" in c], http.calls)

    def test_guard_git_not_loadable_lists_nothing(self):
        real = st.__file__
        with tempfile.TemporaryDirectory() as tmp:
            st.__file__ = str(pathlib.Path(tmp) / "scripts" / "orch-state.py")   # no hooks/ next to it
            try:
                code, out = self.check(self.one())
            finally:
                st.__file__ = real
        self.assertEqual((code, self.listed(out)), (2, []), out)
        self.assertIn("guard-git.py not loaded", out)

    def test_a_branch_name_is_percent_encoded_in_every_query(self):
        name = "fix/a&b#c%d"
        http = Fake([branch(name, 2)], [pull(7, name, 2)])
        self.assertEqual(len(self.listed(self.check(http)[1])), 1)
        self.assertTrue(any("&head=acme%3Afix%2Fa%26b%23c%25d&" in c for c in http.calls), http.calls)
        self.assertTrue(any("&base=fix%2Fa%26b%23c%25d&" in c for c in http.calls), http.calls)
        self.assertTrue(any("/rules/branches/fix/a%26b%23c%25d?" in c for c in http.calls), http.calls)

    def test_the_base_of_an_open_pull_request_is_not_even_a_candidate(self):
        http = Fake([branch("fix/a", 2)], [pull(7, "fix/a", 2)], [pull(9, "other", 4, base="fix/a")])
        _, out = self.check(http)
        self.assertEqual(self.listed(out), [], out)
        self.assertNotIn("left out", out)

    def test_what_the_report_says_about_the_list(self):   # #348
        http = Fake([branch("fix/a", 2), branch("orphan", 3)],
                    [pull(8, "fix/a", 2, base="develop"), pull(7, "fix/a", 2, base="develop")])
        _, out = self.check(http)
        self.assertEqual(self.listed(out), ["- `fix/a` `0000002` PR #8 merged into `develop`"], out)
        self.assertIn("a PR closed without a merge only when", out)
        self.assertIn("1 branch without a pull request", out)
        names = [f"b{i}" for i in range(101)]
        heads = [pull(i + 1, n, i + 1) for i, n in enumerate(names)]
        self.assertIn("run again after deleting these", self.check(Fake([branch(n, i + 1) for i, n in enumerate(names)],
                                                                         heads))[1])

    def test_candidates_past_the_limit_are_said_not_checked(self):
        names = [f"b{i}" for i in range(150)]
        http = Fake([branch(n, i + 1) for i, n in enumerate(names)],
                    [pull(i + 1, n, i + 1) for i, n in enumerate(names)], rules={n: ["update"] for n in names})
        _, out = self.check(http)
        self.assertNotIn("No leftover", out)
        self.assertNotIn("after deleting", out)
        self.assertIn("100 branches left out: a ruleset applies", out)
        self.assertIn("50 more, not checked", out)

    def test_output_says_whose_branches_to_delete_and_what_to_check_first(self):
        _, out = self.check(self.one())
        self.assertIn("Delete only your own branches, unless the operator asked for all of them", out)
        self.assertIn("head is still that sha and that no open PR uses it", out)

    def test_a_run_leaves_no_bytecode_behind(self):   # a temporary file in every adopting project otherwise
        self.assertTrue(st.sys.dont_write_bytecode)

    def test_merged_into_another_branch_says_which(self):
        http = Fake([branch("fix/a", 2)], [pull(7, "fix/a", 2, base="batch/x")])
        self.assertEqual(self.listed(self.check(http)[1]), ["- `fix/a` `0000002` PR #7 merged into `batch/x`"])
        self.assertIn("PR #7 merged into `master`", self.check(self.one(), config={"integration_branch": "dev"})[1])
        http = Fake([branch("fix/a", 2)], [pull(7, "fix/a", 2, base="dev")])
        self.assertEqual(self.listed(self.check(http, config={"integration_branch": "dev"})[1]),
                         ["- `fix/a` `0000002` PR #7 merged"])

    def test_of_several_pull_requests_the_merge_into_the_integration_branch_is_named(self):
        closed = [pull(7, "fix/a", 2), pull(9, "fix/a", 2, merged=False), pull(11, "fix/a", 2, base="batch/x")]
        _, out = self.check(Fake([branch("fix/a", 2)], closed))
        self.assertEqual(self.listed(out), ["- `fix/a` `0000002` PR #7 merged"])
        closed = [pull(11, "fix/a", 2, base="batch/x"), pull(13, "fix/a", 2, merged=False)]
        _, out = self.check(Fake([branch("fix/a", 2)], closed))
        self.assertIn("PR #11 merged into `batch/x`", out)

    def test_cut_branch_list_gives_no_list(self):
        branches = [branch(f"b{i}", i + 1) for i in range(st.MAX_PAGES * 100)]
        code, out = self.check(Fake(branches, [pull(1, "b0", 1)]))
        self.assertEqual((code, self.listed(out)), (2, []), out)
        self.assertIn("too many", out)

    def test_cut_closed_list_is_said(self):
        closed = [pull(i + 1, f"c{i}", i + 1) for i in range(st.MAX_PAGES * 100)]
        _, out = self.check(Fake([branch("wip", 2)], closed))
        self.assertIn("older leftovers may be missing", out)
        self.assertNotIn("No leftover", out)
        self.assertNotIn("without a pull request", out)

    def test_closed_pull_requests_are_read_before_open_ones(self):
        http = self.one()
        self.check(http)
        lists = [c for c in http.calls if "/pulls?" in c and "head=" not in c and "base=" not in c]
        self.assertIn("state=closed", lists[0])
        self.assertIn("state=open", lists[-1])

    def test_a_plan_without_rulesets_has_none_to_apply(self):
        http = self.one(fail=("/rules/",), error="HTTP 403 Upgrade to GitHub Pro to enable this feature.")
        self.assertEqual(len(self.listed(self.check(http)[1])), 1)

    def test_unreadable_repository_exits_2_with_a_cut_and_defused_error(self):
        for part in (f"/repos/{REPO}", "/branches?"):
            code, out = self.check(self.one(fail=(part,), error="@someone " + "x" * 900))
            self.assertEqual(code, 2, out)
            self.assertNotIn("@someone", out)
            self.assertNotIn("x" * 400, out)

    def test_malformed_api_item_gives_a_note(self):
        code, out = self.check(Fake([{"name": "fix/a"}]))
        self.assertEqual(code, 2)
        self.assertIn("Branches not listed", out)

    def test_config_or_settings_file_that_is_not_an_object(self):
        code, out = self.check(self.one(), config="[]")
        self.assertEqual((code, self.listed(out)), (2, []), out)
        code, out = self.check(self.one(), settings="[]")
        self.assertEqual(code, 0)
        self.assertIn("Setting not compared", out)

    def test_repository_name_is_the_canonical_one_in_any_case(self):
        http = Fake([branch("fix/a", 2)], [pull(7, "fix/a", 2, repo="NEW/App")], full_name="new/app",
                    answers={"/repos/new/app/branches?": [branch("fix/a", 2)],
                             "/repos/new/app/pulls?state=closed": [pull(7, "fix/a", 2, repo="NEW/App")],
                             "/repos/new/app/pulls?state=open": [], "/repos/new/app/rules/": []})
        _, out = self.check(http)
        self.assertEqual(len(self.listed(out)), 1, out)
        self.assertTrue(all("/repos/new/app/" in c for c in http.calls[1:]), http.calls)

    def test_a_forks_open_pull_request_does_not_keep_our_branch(self):
        _, out = self.check(self.one(opened=[pull(9, "fix/a", 5, repo="someone/app")]))
        self.assertEqual(len(self.listed(out)), 1, out)

    def test_open_pull_request_is_not_counted_as_without_one(self):
        _, out = self.check(Fake([branch("fix/a", 2)], [], [pull(9, "fix/a", 2)]))
        self.assertNotIn("without a pull request", out)

    def test_merged_or_closed_at_the_same_head_is_listed_with_sha_number_and_state(self):
        code, out = self.check(Fake([branch("master", 1), branch("fix/a", 2), branch("fix/b", 3)],
                                    [pull(7, "fix/a", 2), pull(8, "fix/b", 3, merged=False)]))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.listed(out), ["- `fix/a` `0000002` PR #7 merged",
                                            "- `fix/b` `0000003` PR #8 closed without merge"])

    def test_branch_reused_after_its_merge_is_not_listed(self):
        _, out = self.check(Fake([branch("fix/a", 9)], [pull(7, "fix/a", 2)]))
        self.assertEqual(self.listed(out), [])

    def test_head_or_base_of_an_open_pull_request_is_not_listed(self):
        _, out = self.check(Fake([branch("fix/a", 2), branch("batch/x", 3)],
                                 [pull(7, "fix/a", 2), pull(8, "batch/x", 3)],
                                 [pull(9, "fix/a", 2), pull(10, "other", 4, base="batch/x")]))
        self.assertEqual(self.listed(out), [])

    def test_default_integration_and_protected_branches_are_not_listed(self):
        names = ["master", "trunk", "release/1", "kept", "ruled"]
        http = Fake([branch(n, i + 1, protected=n == "kept") for i, n in enumerate(names)],
                    [pull(i + 1, n, i + 1) for i, n in enumerate(names)], rules={"ruled": ["deletion"]})
        _, out = self.check(http, config={"integration_branch": "trunk", "protected_branches": ["release/*"]})
        self.assertEqual(self.listed(out), [])

    def test_branch_without_pull_request_is_counted_not_listed(self):
        _, out = self.check(Fake([branch("wip", 2), branch("fork-name", 3)],
                                 [pull(7, "fork-name", 3, repo="someone/app")]))
        self.assertEqual(self.listed(out), [])
        self.assertIn("2 branches without a pull request", out)

    def test_pages_are_followed(self):
        branches = [branch(f"b{i}", i + 1) for i in range(150)]
        closed = [pull(i + 1, f"b{i}", i + 1) for i in range(150)]
        _, out = self.check(Fake(branches, closed))
        self.assertEqual(len(self.listed(out)), st.MAX_LEFTOVERS)
        self.assertIn(f"{150 - st.MAX_LEFTOVERS} more", out)

    def test_api_calls_are_bounded_and_a_cut_open_list_gives_no_list(self):
        many = [pull(i + 1, f"o{i}", i + 1) for i in range(st.MAX_PAGES * 100)]
        _, out = self.check(Fake([branch("fix/a", 2)], [pull(7, "fix/a", 2)], many))
        self.assertEqual(self.listed(out), [])
        self.assertIn("too many", out)

    def test_unreadable_pull_requests_give_a_note_and_no_list(self):
        for part in ("state=open", "state=closed", "/branches?"):
            code, out = self.check(Fake([branch("fix/a", 2)], [pull(7, "fix/a", 2)], fail=(part,)))
            self.assertEqual((code, self.listed(out)), (2, []), out)
            self.assertIn("Branches not listed", out)

    def test_unreadable_rules_leave_the_branch_out(self):
        _, out = self.check(Fake([branch("fix/a", 2)], [pull(7, "fix/a", 2)], fail=("/rules/",)))
        self.assertEqual(self.listed(out), [])
        self.assertIn("1 branch left out", out)

    def test_unreadable_config_gives_no_list(self):
        code, out = self.check(Fake([branch("fix/a", 2)], [pull(7, "fix/a", 2)]), config="{")
        self.assertEqual((code, self.listed(out)), (2, []), out)

    def test_hostile_names_are_encoded(self):
        name = "x`;$(id)|<b>"
        _, out = self.check(Fake([branch(name, 2), branch("-rf", 3)], [pull(7, name, 2), pull(8, "-rf", 3)]))
        for bad in (name, "$(", "<b>", "`-rf`"):
            self.assertNotIn(bad, out)
        self.assertIn("x%60%3B%24%28id%29%7C%3Cb%3E", out)
        self.assertIn("%2Drf", out)

    def test_live_setting_against_the_declared_one(self):
        _, out = self.check(Fake(live=False))
        self.assertIn("`delete_branch_on_merge` is `false` live, `true` in", out)
        for http, declared in ((Fake(live=True), True), (Fake(live=False), None)):
            self.assertNotIn("live,", self.check(http, declared=declared)[1])
        self.assertIn("not readable", self.check(Fake(live=None))[1])

    def test_switched_off_in_the_config(self):
        http = Fake([branch("fix/a", 2)], [pull(7, "fix/a", 2)])
        code, out = self.check(http, config={"leftovers_check": False})
        self.assertEqual((code, http.calls), (0, []))
        self.assertIn("off", out)

    def test_no_token_is_a_note(self):
        code, out = self.check(Fake(), env={"GITHUB_REPOSITORY": REPO})
        self.assertEqual(code, 2)
        self.assertIn("no token", out)


if __name__ == "__main__":
    unittest.main()
