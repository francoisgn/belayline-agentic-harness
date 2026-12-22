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
  repos: { getContent: async ({ path, ref }) => {
    const f = files.find((x) => x.filename === path && (!x.ref || x.ref === ref));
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
                  head="feat/x", **extra_env):
        pr = {"number": 7, "draft": draft, "body": body, "user": {"login": "someone"},
              "base": {"ref": base, "sha": "base0"}, "head": {"ref": head, "sha": "abc"},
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


class ModelBFlowHintTests(CheckCase):
    """#312: a model A flow on a model B project refuses every PR; the failure says what to edit."""

    ENV = {"FLOW": "beta:develop beta:hotfix/* master:beta master:hotfix/*", "FLOW_BASES": "beta master main"}

    def failed(self, model, ref="base0", **env):
        files = [{"filename": ".harness/config.json", "ref": ref, "text": json.dumps({"branch_model": model})}]
        return self.run_check("Closes #1\nDocs: none (x)\n", base="master", head="feat/x", files=files,
                              **dict(self.ENV, **env))["failed"] or ""

    def test_model_b_failure_names_the_flow_to_empty(self):
        out = self.failed("B")
        self.assertIn("forbidden flow", out)
        self.assertIn('set flow: ""', out)

    def test_no_hint_on_model_a_without_a_config_or_for_a_flow_of_the_project(self):
        self.assertNotIn("set flow", self.failed("A"))
        self.assertNotIn("set flow", self.failed("B", ref="head-only"))   # read on the base, never on the head
        own = self.failed("B", FLOW="master:release/*")
        self.assertIn("forbidden flow", own)
        self.assertNotIn("set flow", own)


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


DRIFT_BRIEF = ("### Drift brief\n\n- **User story**: as a reader I want X\n- **Serves**: #12\n"
               "- **Cost**: two days\n- **Delays**: R-4 by two days\n- **If refused**: readers keep doing Y\n")
ROADMAP = {"filename": "docs/ROADMAP.md", "ref": "base0",
           "text": "# Roadmap\n\n## Stage 1\n\n| Id | Row |\n|---|---|\n| R-4 | export |\n| `G9.b` | parity |\n"}


class LaneTests(CheckCase):
    """Lanes (#206, CONVENTIONS.md §Lanes): opt-in; off, nothing changes."""
    BODY = "Closes #1\n\nDocs: none (x)\n"

    def lanes(self, body, labels=(), files=(ROADMAP,), **env):
        env = {"LANES": "true", "ROADMAP_FILE": "docs/ROADMAP.md", "DRIFT_HEADING": "### Drift brief", **env}
        return self.run_check(body, labels=labels, files=files, **env)

    def test_off_by_default_nothing_changes(self):
        for env in ({}, {"LANES": "false"}, {"LANES": ""}):
            for body in (self.BODY, self.BODY + "Lane: bogus\n", self.BODY + "Lane: roadmap NOPE\n",
                         self.BODY + "Lane: drift\n"):
                core = self.run_check(body, labels=["lane: drift"], **env)
                self.assertIsNone(core["failed"], (env, body))
                self.assertEqual(core["warnings"] + core["notices"], [], (env, body))

    def test_on_a_pr_without_a_lane_fails(self):
        core = self.lanes(self.BODY)
        self.assertIn("no lane", core["failed"] or "")
        self.assertIn("Lane: roadmap <id>", core["failed"])

    def test_the_three_plain_lanes_pass(self):
        for lane in ("improvement", "nice-to-have", "Nice-To-Have", "- **Lane**: improvement"):
            line = lane if "Lane" in lane else f"Lane: {lane}"
            self.assertIsNone(self.lanes(self.BODY + line + "\n")["failed"], lane)

    def test_unknown_lane_and_two_lanes_fail(self):
        self.assertIn("unknown lane", self.lanes(self.BODY + "Lane: someday\n")["failed"] or "")
        self.assertIn("one `Lane:` line",
                      self.lanes(self.BODY + "Lane: improvement\nLane: nice-to-have\n")["failed"] or "")

    def test_a_lane_in_a_comment_does_not_count(self):
        self.assertIn("no lane", self.lanes(self.BODY + "<!-- Lane: improvement -->\n")["failed"] or "")

    def test_roadmap_id_must_exist_in_the_roadmap_on_the_base(self):
        for ok in ("R-4", "`R-4`", "G9.b"):
            self.assertIsNone(self.lanes(self.BODY + f"Lane: roadmap {ok}\n")["failed"], ok)
        for bad in ("R-40", "R", "G9", "export4"):
            core = self.lanes(self.BODY + f"Lane: roadmap {bad}\n")
            self.assertIn("not found in docs/ROADMAP.md", core["failed"] or "", bad)
        self.assertIn("roadmap id", self.lanes(self.BODY + "Lane: roadmap\n")["failed"] or "")

    def test_trailing_punctuation_and_bold_forms(self):
        for line in ("Lane: roadmap R-4.", "Lane: roadmap `R-4`.", "**Lane:** roadmap R-4", "Lane: improvement.",
                     "Lane: roadmap G9.b."):
            self.assertIsNone(self.lanes(self.BODY + line + "\n")["failed"], line)

    def test_template_placeholders_are_not_values(self):
        core = self.lanes(self.BODY + "Lane: drift\n\n" + DRIFT_BRIEF.replace("R-4 by two days", "<roadmap ids that wait>"))
        self.assertIn("Delays", core["failed"] or "")

    def test_a_roadmap_path_that_is_not_a_file_fails_with_the_reason(self):
        core = self.lanes(self.BODY + "Lane: roadmap R-4\n", files=[dict(ROADMAP, text="")])
        self.assertIn("not found", core["failed"] or "")

    def test_an_id_added_by_the_pr_itself_does_not_count(self):
        head = dict(ROADMAP, ref="abc", text=ROADMAP["text"] + "| R-99 | new |\n")
        core = self.lanes(self.BODY + "Lane: roadmap R-99\n", files=[ROADMAP, head])
        self.assertIn("not found", core["failed"] or "")

    def test_missing_roadmap_file_and_custom_path(self):
        core = self.lanes(self.BODY + "Lane: roadmap R-4\n", files=[])
        self.assertIn("docs/ROADMAP.md", core["failed"] or "")
        moved = dict(ROADMAP, filename="plan/gaps.md")
        self.assertIsNone(self.lanes(self.BODY + "Lane: roadmap R-4\n", files=[moved],
                                     ROADMAP_FILE="plan/gaps.md")["failed"])

    def test_a_lane_label_stands_in_for_the_line_and_must_agree_with_it(self):
        self.assertIsNone(self.lanes(self.BODY, labels=["lane: improvement"])["failed"])
        core = self.lanes(self.BODY + "Lane: improvement\n", labels=["lane: nice-to-have"])
        self.assertIn("disagree", core["failed"] or "")
        self.assertIn("several lane labels", self.lanes(self.BODY, labels=["lane: improvement", "lane: drift"])["failed"] or "")
        core = self.lanes(self.BODY, labels=["lane: roadmap"])   # the id lives in the body only
        self.assertIn("roadmap id", core["failed"] or "")

    def test_drift_needs_its_brief(self):
        self.assertIsNone(self.lanes(self.BODY + "Lane: drift\n\n" + DRIFT_BRIEF)["failed"])
        core = self.lanes(self.BODY + "Lane: drift\n")
        self.assertIn("Drift brief", core["failed"] or "")
        for field in ("User story", "Serves", "Cost", "Delays", "If refused"):
            emptied = DRIFT_BRIEF.replace(DRIFT_BRIEF.split(f"**{field}**: ")[1].split("\n")[0], "")
            core = self.lanes(self.BODY + "Lane: drift\n\n" + emptied)
            self.assertIn(field, core["failed"] or "", field)
        self.assertIsNone(self.lanes(self.BODY + "\n" + DRIFT_BRIEF, labels=["lane: drift"])["failed"])

    def test_brief_values_may_continue_on_the_next_lines(self):
        brief = DRIFT_BRIEF.replace("- **Cost**: two days", "Cost:\n  two days, one review")
        self.assertIsNone(self.lanes(self.BODY + "Lane: drift\n\n" + brief)["failed"])

    def test_drafts_promotions_and_exempt_authors_are_not_checked(self):
        self.assertIsNone(self.lanes(self.BODY, draft=True)["failed"])
        self.assertIsNone(self.lanes(self.BODY, PROMOTION_HEADS="feat/x")["failed"])


class BatchTests(CheckCase):
    """Batches by intent (#209, CONVENTIONS.md §Batches): opt-in through `batch-prefix`; off, nothing changes."""
    BODY = "Closes #1\n\nDocs: none (x)\n"

    def batch(self, body, base="develop", head="feat/x", lanes=True, **env):
        env = {"BATCH_PREFIX": "batch/", "ROADMAP_FILE": "docs/ROADMAP.md", "DRIFT_HEADING": "### Drift brief",
               "LANES": "true" if lanes else "false", **env}
        return self.run_check(body, base=base, head=head, files=(ROADMAP,), **env)

    def test_off_by_default_nothing_changes(self):
        for prefix in ({}, {"BATCH_PREFIX": ""}):
            # a slice without a lane still fails the lane check, and nothing mentions a batch
            core = self.run_check(self.BODY, base="batch/R-4", files=(ROADMAP,), LANES="true",
                                  ROADMAP_FILE="docs/ROADMAP.md", **prefix)
            self.assertIn("no lane", core["failed"] or "", prefix)
            core = self.run_check(self.BODY, base="batch/R-4", head="batch/x", **prefix)
            self.assertIsNone(core["failed"], prefix)
            self.assertEqual(core["warnings"] + core["notices"], [], prefix)

    def test_a_slice_is_named_and_its_intent_review_deferred(self):
        core = self.batch(self.BODY, base="batch/R-4", lanes=False)
        self.assertIsNone(core["failed"])
        self.assertEqual(len(core["notices"]), 1, core)
        self.assertIn("batch R-4", core["notices"][0])
        self.assertIn("intent review", core["notices"][0])

    def test_a_slice_inherits_the_batch_lane(self):
        self.assertIsNone(self.batch(self.BODY, base="batch/R-4")["failed"])
        self.assertIsNone(self.batch(self.BODY + "Lane: roadmap R-4\n", base="batch/R-4")["failed"])
        self.assertIsNone(self.batch(self.BODY, base="batch/G9.b")["failed"])

    def test_a_slice_of_another_intent_fails(self):
        for line in ("Lane: roadmap G9.b", "Lane: improvement", "Lane: drift"):
            core = self.batch(self.BODY + line + "\n", base="batch/R-4")
            self.assertIn("batch R-4", core["failed"] or "", line)

    def test_the_batch_pr_names_its_roadmap_id(self):
        self.assertIsNone(self.batch(self.BODY + "Lane: roadmap R-4\n", head="batch/R-4")["failed"])
        self.assertIn("no lane", self.batch(self.BODY, head="batch/R-4")["failed"] or "")
        core = self.batch(self.BODY + "Lane: roadmap G9.b\n", head="batch/R-4")
        self.assertIn("batch R-4", core["failed"] or "")
        core = self.batch(self.BODY + "Lane: roadmap R-99\n", head="batch/R-99")
        self.assertIn("not found in docs/ROADMAP.md", core["failed"] or "")

    def test_without_lanes_the_batch_pr_is_only_named(self):
        core = self.batch(self.BODY, head="batch/i102", lanes=False)
        self.assertIsNone(core["failed"])
        self.assertEqual(len(core["notices"]), 1, core)
        self.assertIn("batch i102", core["notices"][0])

    def test_the_bare_prefix_is_not_a_batch(self):
        core = self.batch(self.BODY, base="batch/", lanes=False)
        self.assertEqual(core["notices"], [])


class LaneFilesTests(unittest.TestCase):
    """The lane building blocks are vendored inert: nothing is created or required until a project opts in (#206)."""

    def test_lane_labels_are_apart_from_the_taxonomy_every_project_syncs(self):
        lanes = json.loads((ROOT / "templates/lanes/labels.json").read_text(encoding="utf-8"))
        self.assertEqual([x["name"] for x in lanes],
                         ["lane: roadmap", "lane: improvement", "lane: nice-to-have", "lane: drift"])
        self.assertEqual({x["axis"] for x in lanes}, {"lane"})
        taxonomy = (ROOT / "templates/.github/labels.json").read_text(encoding="utf-8")
        self.assertNotIn("lane:", taxonomy)

    def test_vendored_under_harness_never_into_github(self):
        manifest = (ROOT / "harness.manifest").read_text(encoding="utf-8")
        self.assertRegex(manifest, r"(?m)^tree\s+templates/lanes\s+\.harness/lanes$")
        self.assertNotRegex(manifest, r"(?m)^\S+\s+templates/lanes\S*\s+\.github/")

    def test_options_are_off_by_default(self):
        import re
        for wf_name, inp in (("pr-hygiene.yml", "lanes"), ("labels-sync.yml", "lanes")):
            text = (ROOT / ".github/workflows" / wf_name).read_text(encoding="utf-8")
            block = re.search(rf"(?m)^      {inp}:\n((?:        .*\n)+)", text)
            self.assertIsNotNone(block, wf_name)
            self.assertIn("type: boolean", block.group(1), wf_name)
            self.assertIn("default: false", block.group(1), wf_name)
        block = re.search(r"(?m)^      batch-prefix:\n((?:        .*\n)+)", (ROOT / ".github/workflows/pr-hygiene.yml")
                          .read_text(encoding="utf-8"))
        self.assertIsNotNone(block, "batch-prefix")
        self.assertIn('default: ""', block.group(1))
        sync = (ROOT / ".github/workflows/labels-sync.yml").read_text(encoding="utf-8")
        self.assertIn("LANES_LABELS_FILE: ${{ inputs.lanes && inputs.lanes-labels-file || '' }}", sync)

    def test_drift_form_asks_the_five_fields_of_the_check(self):
        form = (ROOT / "templates/lanes/drift.yml").read_text(encoding="utf-8")
        for field in ("User story", "Serves", "Cost", "Delays", "If refused"):
            self.assertIn(f"label: {field}", form)
        self.assertIn("status: needs-decision", form)


if __name__ == "__main__":
    unittest.main()
