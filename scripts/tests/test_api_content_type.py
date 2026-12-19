"""A script that sends a JSON body declares `Content-Type: application/json` (#274).

Without it urllib sends `application/x-www-form-urlencoded`, which the agent proxy of a cloud session refuses with
HTTP 415. The scripts' tests inject their own HTTP function, so this one builds the real `Request` and captures it
by patching `urllib.request.urlopen` (offline).
"""
import importlib.util
import json
import pathlib
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Resp:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b"{}"


# script -> (call without a body, call with a body) on the script's own `http` function
CALLS = {
    "doc-steward": (lambda h: h("/x"), lambda h: h("/x", {"a": 1})),
    "issue-reconcile": (lambda h: h("/x"), lambda h: h("/x", "POST", {"a": 1})),
    "merge-gate": (lambda h: h("/x"), lambda h: h("/x", {"a": 1})),
    "orch-state": (lambda h: h("/x"), lambda h: h("/x", "POST", {"a": 1})),
    "repo-settings": (lambda h: h("GET", "/x"), lambda h: h("POST", "/x", {"a": 1})),
}


class ContentTypeTest(unittest.TestCase):
    def capture(self, name, call):
        http = load(name).github("tok")
        seen = []

        def urlopen(req, timeout=None):
            seen.append(req)
            return Resp()

        with mock.patch("urllib.request.urlopen", urlopen):
            call(http)
        self.assertEqual(len(seen), 1)
        return seen[0]

    def check(self, name):
        no_body, with_body = CALLS[name]
        req = self.capture(name, with_body)
        self.assertEqual(json.loads(req.data), {"a": 1})
        self.assertEqual(req.get_header("Content-type"), "application/json")
        req = self.capture(name, no_body)
        self.assertIsNone(req.data)
        self.assertFalse(req.has_header("Content-type"))

    def test_doc_steward(self):
        self.check("doc-steward")

    def test_issue_reconcile(self):
        self.check("issue-reconcile")

    def test_merge_gate(self):
        self.check("merge-gate")

    def test_orch_state(self):
        self.check("orch-state")

    def test_repo_settings(self):
        self.check("repo-settings")


if __name__ == "__main__":
    unittest.main()
