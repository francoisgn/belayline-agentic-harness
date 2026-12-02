"""Tests of the ledger check embedded in .github/workflows/pr-hygiene.yml (CONVENTIONS.md §Ledger).

The `script:` of the github-script step is extracted from the workflow and run under Node with stubs of `core`,
`context` and `github` (no network); Node is already present wherever CI runs markdownlint. Skipped without Node.
"""
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "pr-hygiene.yml"
NODE = shutil.which("node")
CORPUS = json.loads((pathlib.Path(__file__).resolve().parent / "fixtures" / "pr-issue-line" / "bodies.json")
                    .read_text(encoding="utf-8"))["bodies"]   # shared with test_pr_issue_line.py (#148)

HARNESS = """
const core = { failed: null, warnings: [], notices: [], infos: [],
  setFailed(m) { this.failed = m; }, warning(m) { this.warnings.push(m); },
  notice(m) { this.notices.push(m); }, info(m) { this.infos.push(m); } };
const pr = JSON.parse(process.env.TEST_PR);
const context = { payload: { pull_request: pr }, repo: { owner: 'o', repo: 'r' } };
const files = JSON.parse(process.env.TEST_FILES || '[]');   // [{filename, status, text}]
const github = { paginate: async () => { if (process.env.TEST_LIST_ERROR) throw new Error('403'); return files; }, rest: { pulls: { listFiles: null },
  issues: { addLabels: async () => ({}) },
  repos: { getContent: async ({ path }) => {
    const f = files.find((x) => x.filename === path);
    if (!f || f.text === undefined) { const e = new Error('Not Found'); e.status = 404; throw e; }
    return { data: { content: Buffer.from(f.text).toString('base64'), encoding: 'base64' } };
  } } } };
// As actions/github-script v9 runs it: the script is the body of an async function whose parameters are the injected
// names (dist/index.js callAsyncFunction), so redeclaring one with const/let is a SyntaxError, as on a real runner.
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const fn = new AsyncFunction(%s, %s);
fn(require, require, github, github, () => { throw new Error('getOctokit stub'); }, context, core, {}, {}, {})
  .then(() => console.log(JSON.stringify(core)), (e) => { console.error(e); process.exit(3); });
"""

# Parameters actions/github-script@v9.0.0 passes to the script, in its order: the object given to callAsyncFunction in
# https://github.com/actions/github-script/blob/3a2844b7e9c422d3c10d287c895573f7108da1b3/dist/index.js (lines
# 65100-65111). The README list ("This action") omits `octokit` and `__original_require__`: the code is the source.
INJECTED = ["require", "__original_require__", "github", "octokit", "getOctokit", "context", "core", "exec", "glob",
            "io"]


def embedded_script():
    """The body of the `script: |` block, dedented."""
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "script: |")
    indent = len(lines[start]) - len(lines[start].lstrip()) + 2
    out = []
    for line in lines[start + 1:]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        out.append(line[indent:])
    return "\n".join(out)


def ledger_body(*lines, docs="Docs: none (tests only)"):
    return "Closes #1\n\n### Ledger\n\n" + "\n".join(lines) + f"\n{docs}\n\n### Tests\n\nunit\n"


@unittest.skipUnless(NODE, "node not installed")
class CheckCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.js = pathlib.Path(cls.tmp.name) / "run.js"
        cls.js.write_text(HARNESS % (", ".join(json.dumps(n) for n in INJECTED), json.dumps(embedded_script())),
                          encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_check(self, body, labels=(), base="develop", default="develop", files=(), draft=False, list_error=False,
                  **extra_env):
        pr = {"number": 7, "draft": draft, "body": body, "user": {"login": "someone"},
              "base": {"ref": base}, "head": {"ref": "feat/x", "sha": "abc"},
              "labels": [{"name": n} for n in labels]}
        env = dict(os.environ, TEST_PR=json.dumps(pr), TEST_FILES=json.dumps(list(files)), TEST_LIST_ERROR="1" if list_error else "", FLOW="", FLOW_BASES="", REQUIRE_ISSUE="true",
                   LEDGER_LABEL="ledger", LEDGER_HEADING="### Ledger", REQUIRE_CHANGELOG="false",
                   CHANGELOG_HEADING="## Changelog", PROMOTION_HEADS="develop beta", EXEMPT_AUTHORS="",
                   DOCS_CODE_PATHS="", INTEGRATION_BRANCH="", DEFAULT_BRANCH=default,
                   CHANGELOG_FRAGMENTS="")
        env.update(extra_env)
        run = subprocess.run([NODE, str(self.js)], env=env, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout.strip().splitlines()[-1])


class IssueLineTests(CheckCase):
    def test_issue_line_reads_the_shared_bodies_as_pr_issue_line_does(self):
        for case in CORPUS:
            with self.subTest(case["name"]):
                core = self.run_check(case["body"] + "\nDocs: none (x)\n")
                accepted = bool(case["closes"] or case["refs"]) or "\nDirect-PR: " in "\n" + case["body"]
                self.assertEqual("no linked issue" not in (core["failed"] or ""), accepted, core["failed"])


class LedgerCheckTests(CheckCase):
    def test_entries_are_valid_with_or_without_the_label(self):
        for labels in ((), ("ledger",)):
            core = self.run_check(ledger_body("```changelog", "Added X", "```"), labels=labels)
            self.assertIsNone(core["failed"], labels)
            self.assertEqual(core["warnings"] + core["notices"], [], labels)

    def test_label_without_entries_is_one_stale_label_note(self):
        for body in ("Closes #1\n\nDocs: none (x)\n", ledger_body("None (tests only)")):
            core = self.run_check(body, labels=["ledger"])
            self.assertIsNone(core["failed"], body)
            self.assertEqual(len(core["notices"]), 1, body)
            self.assertIn("stale label", core["notices"][0].lower())
            self.assertEqual(core["warnings"], [])
        core = self.run_check("Closes #1\n\nDocs: none (x)\n")   # no section, no label: nothing to say
        self.assertIsNone(core["failed"])
        self.assertEqual(core["notices"], [])

    def test_explicit_empty_section_has_one_spelling(self):
        core = self.run_check(ledger_body("None (tests only)"))
        self.assertIsNone(core["failed"])
        self.assertEqual(core["notices"], [])
        core = self.run_check(ledger_body("None"))
        self.assertIn("None (<reason>)", core["failed"] or "")

    def test_untyped_block_fails_with_the_entry_and_the_format(self):
        core = self.run_check(ledger_body("```", "Added X without a type", "```"))
        self.assertIn("Added X without a type", core["failed"] or "")
        self.assertIn("expected", core["failed"])

    def test_unclosed_block_fails(self):
        core = self.run_check("Closes #1\n\n### Ledger\n\n```changelog\nAdded Y\n")
        self.assertIn("not closed", core["failed"] or "")


class ChangelogTests(CheckCase):
    """`require-changelog`: a "Changelog" section in the body, or (input `changelog-fragments`, #202) a new fragment."""
    BODY = "Closes #1\n\nDocs: none (x)\n"

    def check(self, body, files=(), fragments=""):
        return self.run_check(body, files=files, REQUIRE_CHANGELOG="true", CHANGELOG_FRAGMENTS=fragments)

    def test_default_unchanged_section_required(self):
        self.assertIn("Changelog", self.check(self.BODY)["failed"] or "")
        self.assertIsNone(self.check(self.BODY + "\n## Changelog\n\n- Added X\n")["failed"])
        added = [{"filename": "changelog.d/1-x.md", "status": "added"}]
        self.assertIn("Changelog", self.check(self.BODY, files=added)["failed"] or "")   # input off: file ignored

    def test_a_new_fragment_satisfies_the_check(self):
        for path in ("changelog.d", "changelog.d/", "./changelog.d"):
            core = self.check(self.BODY, files=[{"filename": "changelog.d/1-x.md", "status": "added"}], fragments=path)
            self.assertIsNone(core["failed"], path)

    def test_a_section_still_satisfies_it_with_fragments_on(self):
        self.assertIsNone(self.check(self.BODY + "\n## Changelog\n\nNone\n", fragments="changelog.d")["failed"])

    def test_what_is_not_a_new_fragment(self):
        for f in ({"filename": "changelog.d/1-x.md", "status": "modified"},
                  {"filename": "changelog.d/1-x.md", "status": "removed"},
                  {"filename": "changelog.d/README.md", "status": "added"},
                  {"filename": "changelog.d/sub/1-x.md", "status": "added"},
                  {"filename": "changelog.d/1-x.txt", "status": "added"},
                  {"filename": "other/changelog.d/1-x.md", "status": "added"}):
            core = self.check(self.BODY, files=[f], fragments="changelog.d")
            self.assertIn("fragment", core["failed"] or "", f)

    def test_a_listing_error_fails_with_the_reason(self):
        core = self.run_check(self.BODY, list_error=True, REQUIRE_CHANGELOG="true", CHANGELOG_FRAGMENTS="changelog.d")
        self.assertIn("could not list", core["failed"] or "")


def wf(name, on_block):
    return {"filename": f".github/workflows/{name}", "status": "modified", "text": f"name: x\non:\n{on_block}\njobs: {{}}\n"}


class DefaultBranchOnlyTests(CheckCase):
    """A PR to a base that is not the default branch: files that only act from the default branch (LESSONS L50)."""
    BODY = "Closes #1\n\n### Ledger\n\nNone (x)\n"

    def inert(self, files, **kw):
        core = self.run_check(self.BODY, files=files, base="beta", default="master", **kw)
        self.assertIsNone(core["failed"])
        return [w for w in core["warnings"] if "default branch" in w and "inert" in w]

    def test_default_branch_only_triggers_warn_with_the_file_list(self):
        files = [wf("a.yml", "  issues:\n    types: [opened]"), wf("b.yml", "  schedule:\n    - cron: '0 0 * * 1'"),
                 wf("c.yml", "  workflow_dispatch:"), wf("d.yml", "  pull_request_target:"),
                 wf("e.yml", "  issue_comment:")]
        got = self.inert(files)
        self.assertEqual(len(got), 1, got)
        for name in "abcde":
            self.assertIn(f".github/workflows/{name}.yml", got[0])
        self.assertIn("master", got[0])
        self.assertIn("beta", got[0])

    def test_issue_forms_and_dependabot_warn(self):
        files = [{"filename": ".github/ISSUE_TEMPLATE/bug.yml", "status": "added"},
                 {"filename": ".github/ISSUE_TEMPLATE/config.yml", "status": "modified"},
                 {"filename": ".github/dependabot.yml", "status": "modified"},
                 {"filename": ".github/dependabot.yaml", "status": "added"}]
        got = self.inert(files)
        self.assertEqual(len(got), 1, got)
        for path in (f["filename"] for f in files):
            self.assertIn(path, got[0])

    def test_inline_and_scalar_triggers(self):
        for on in ("on: [push, issues]", "on: schedule", "on: workflow_dispatch", "on: ['push', 'issues']",
                   'on: "schedule"', "on: {issues: {types: [opened]}}", "on: { push: {}, schedule: [{cron: x}] }",
                   "on:\n  push:\n# weekly\n  schedule:\n    - cron: x", 'on:\n    "issues":\n      types: [opened]',
                   "on:\n  - push\n  - issue_comment", '"on":\n  pull_request_target:', "on: # c\n  issues:"):
            f = {"filename": ".github/workflows/x.yml", "status": "added", "text": f"name: x\n{on}\njobs: {{}}\n"}
            self.assertEqual(len(self.inert([f])), 1, on)

    def test_nothing_to_say_when_the_files_work_on_this_base(self):
        files = [wf("ci.yml", "  push:\n  pull_request:\n  workflow_call:"),
                 {"filename": ".github/workflows/gone.yml", "status": "removed"},
                 {"filename": "README.md", "status": "modified"},
                 {"filename": ".github/workflows/notes.md", "status": "modified"}]
        self.assertEqual(self.inert(files), [])

    def test_text_mentioning_a_trigger_is_not_a_trigger(self):
        f = {"filename": ".github/workflows/x.yml", "status": "modified",
             "text": "name: x\non:\n  push:\n# issues: no\njobs:\n  a:\n    env:\n      schedule: weekly\n"}
        self.assertEqual(self.inert([f]), [])

    def test_a_branch_named_like_a_trigger_is_not_a_trigger(self):
        f = {"filename": ".github/workflows/x.yml", "status": "modified",
             "text": "on:\n  push:\n    branches:\n    - issues\n    - schedule\n  pull_request:\n"}
        self.assertEqual(self.inert([f]), [])

    def test_a_listing_error_is_not_a_failure(self):
        core = self.run_check(self.BODY, base="beta", default="master", files=[wf("a.yml", "  issues:")],
                              list_error=True)
        self.assertIsNone(core["failed"])

    def test_silent_on_the_default_branch_and_without_default_branch_info(self):
        files = [wf("a.yml", "  issues:")]
        core = self.run_check(self.BODY, files=files, base="master", default="master")
        self.assertEqual(core["warnings"], [])
        core = self.run_check(self.BODY, files=files, base="beta", default="")
        self.assertEqual(core["warnings"], [])

    def test_a_draft_is_warned_too(self):
        self.assertEqual(len(self.inert([wf("a.yml", "  issues:")], draft=True)), 1)

    def test_a_workflow_that_cannot_be_read_is_not_listed(self):
        f = {"filename": ".github/workflows/a.yml", "status": "added"}   # no content: getContent 404s
        self.assertEqual(self.inert([f]), [])


if __name__ == "__main__":
    unittest.main()
