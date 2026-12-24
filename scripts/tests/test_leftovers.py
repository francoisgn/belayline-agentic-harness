"""Tests of `orch-state.py --leftovers` (#341): read-only, offline (the HTTP function is injected)."""
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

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
    def __init__(self, branches=(), closed=(), opened=(), live=True, rules=None, fail=()):
        self.data = {"branches": list(branches), "closed": list(closed), "open": list(opened)}
        self.live, self.rules, self.fail, self.calls = live, rules or {}, fail, []

    def __call__(self, path, method="GET", payload=None):
        assert method == "GET", f"the check wrote: {method} {path}"
        self.calls.append(path)
        for part in self.fail:
            if part in path:
                raise st.FetchError(f"GET {path}: HTTP 500")
        if path == f"/repos/{REPO}":
            info = {"full_name": REPO, "default_branch": "master"}
            if self.live is not None:
                info["delete_branch_on_merge"] = self.live
            return info
        if "/rules/branches/" in path:
            name = path.split("/rules/branches/")[1].split("?")[0]
            return [{"type": t} for t in self.rules.get(name, [])]
        kind = "branches" if "/branches?" in path else "closed" if "state=closed" in path else "open"
        page = int(path.rsplit("&page=", 1)[1])
        return self.data[kind][(page - 1) * 100:page * 100]


class LeftoverTests(unittest.TestCase):
    def check(self, http, config=None, declared=True, env=ENV):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            if config is not None:
                (root / ".harness").mkdir()
                text = config if isinstance(config, str) else json.dumps(config)
                (root / ".harness" / "config.json").write_text(text, encoding="utf-8")
            if declared is not None:
                (root / ".github").mkdir()
                (root / ".github" / "repo-settings.json").write_text(
                    json.dumps({"repository": {"delete_branch_on_merge": declared}}), encoding="utf-8")
            out = io.StringIO()
            code = st.run(["--leftovers", "--root", str(root)], http=http, env=env, out=out)
        return code, out.getvalue()

    def listed(self, out):
        return [line for line in out.splitlines() if line.startswith("- `")]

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
