"""A required check must never come from a workflow that a PR metadata event triggers (#313).

GitHub judges a required context against the LATEST run of the workflow that produces it. A `pull_request` run of
types `edited`, `labeled` or `unlabeled` is a new check suite on the same head: a caller job skipped there creates no
nested check run, so the context reads "Expected — waiting for status to be reported" and the PR stays `blocked`
although the earlier run was green. Both sides are derived from the files, never hard-coded:

- the required contexts: the `rulesets` › rules `required_status_checks` of `templates/.github/repo-settings.json`
  (what an adopter starts from) and of `.github/repo-settings.json` (the harness itself, which requires
  "Scripts, workflows, tests");
- the contexts a workflow can produce: the job keys of `templates/.github/workflows/*.yml` (a commented-out job
  counts: an adopter enables it by uncommenting) and, for a job calling a reusable workflow, `<job> / <nested job>`;
- the events: the `types:` of the `pull_request` trigger of each workflow.

`test_metadata_guarded_job_…` is the invariant that fails on the shape of the bug itself, whatever the project
requires: a job guarded against the metadata actions (`!contains(fromJSON('["edited", …]'), github.event.action)`)
has nothing to do in a workflow those actions trigger — the guard turns each such event into a run with holes that
supersedes the green one.
"""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
# (workflow directory, repository settings) of the adopter's template, then of the harness itself.
PAIRS = (
    (ROOT / "templates" / ".github" / "workflows", ROOT / "templates" / ".github" / "repo-settings.json"),
    (ROOT / ".github" / "workflows", ROOT / ".github" / "repo-settings.json"),
)

# Actions that change only a PR's text or labels: they must never start a workflow that produces a required check.
METADATA_ACTIONS = {"edited", "labeled", "unlabeled"}
# Without `types:`, GitHub runs a `pull_request` workflow on these three only.
DEFAULT_PR_TYPES = {"opened", "synchronize", "reopened"}

JOB_KEY = re.compile(r"^  (?:#\s*)?([A-Za-z_][\w-]*):\s*(?:#.*)?$")
GUARD = re.compile(r"github\.event\.action")


def _uncomment(line):
    """`  # security:` → `  security:`; a line that is not commented is returned as it is."""
    m = re.match(r"^(\s*)#\s?(.*)$", line)
    return m.group(1) + m.group(2) if m else line


def pull_request_types(text):
    """The `pull_request` types of a workflow, or None when it has no `pull_request` trigger.

    Commented lines are ignored: a commented trigger starts nothing.
    """
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]
    on = []
    for i, line in enumerate(lines):
        if re.match(r"^on:\s*$", line):
            for nxt in lines[i + 1:]:
                if nxt.strip() and not nxt.startswith(" "):
                    break
                on.append(nxt)
            break
    for i, line in enumerate(on):
        if re.match(r"^  pull_request(_target)?:\s*(#.*)?$", line):
            body = []
            for nxt in on[i + 1:]:
                if nxt.strip() and len(nxt) - len(nxt.lstrip(" ")) <= 2:
                    break
                body.append(nxt)
            for b in body:
                m = re.match(r"^\s*types:\s*\[(.*)\]", b)
                if m:
                    return {t.strip().strip("\"'") for t in m.group(1).split(",") if t.strip()}
            return set(DEFAULT_PR_TYPES)
    return None


def jobs(text):
    """Job keys of a workflow, commented-out ones included (an adopter enables them by uncommenting)."""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if re.match(r"^jobs:\s*$", ln)), None)
    if start is None:
        return []
    out = []
    for line in lines[start + 1:]:
        m = JOB_KEY.match(line)
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def produces(job, context):
    """Does job `job` of a workflow produce the check context `context`?

    A job that calls a reusable workflow produces `<job> / <name of the called job>`; a job with steps produces its
    own name, which defaults to its key.
    """
    return context == job or context.startswith(job + " / ")


def required_contexts(settings):
    out = set()
    for ruleset in settings.get("rulesets", []):
        for rule in ruleset.get("rules", []):
            if rule.get("type") == "required_status_checks":
                for check in rule.get("parameters", {}).get("required_status_checks", []):
                    if check.get("context"):
                        out.add(check["context"])
    return out


def offending(workflow_texts, settings):
    """(workflow, job, context) for every required context produced by a metadata-triggered workflow."""
    wanted = required_contexts(settings)
    bad = []
    for name, text in sorted(workflow_texts.items()):
        types = pull_request_types(text)
        if not types or not (types & METADATA_ACTIONS):
            continue
        for job in jobs(text):
            for context in sorted(wanted):
                if produces(job, context):
                    bad.append((name, job, context))
    return bad


def texts(directory):
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(directory.glob("*.yml"))}


class RequiredChecksMetadata(unittest.TestCase):
    def test_no_required_context_comes_from_a_metadata_triggered_workflow(self):
        for workflows, settings_file in PAIRS:
            with self.subTest(workflows=workflows.relative_to(ROOT).as_posix()):
                settings = json.loads(settings_file.read_text(encoding="utf-8"))
                bad = offending(texts(workflows), settings)
                self.assertEqual(bad, [], "required contexts produced by a workflow that "
                                          "`edited`/`labeled`/`unlabeled` triggers: a metadata event supersedes the "
                                          "green run (#313)")

    def test_metadata_guarded_job_is_not_in_a_metadata_triggered_workflow(self):
        every = {f"{d.relative_to(ROOT).as_posix()}/{n}": x for d, _ in PAIRS for n, x in texts(d).items()}
        for name, text in sorted(every.items()):
            types = pull_request_types(text)
            if not types or not (types & METADATA_ACTIONS):
                continue
            guarded = [
                job for job, body in _job_bodies(text).items()
                if GUARD.search(body) and any(a in body for a in METADATA_ACTIONS)
            ]
            self.assertEqual(guarded, [], f"{name} is triggered by {sorted(types & METADATA_ACTIONS)} while "
                                          f"{guarded} skip themselves on those actions: each such event starts a run "
                                          "with holes that supersedes the green one (#313)")

    def test_default_types_are_not_metadata(self):
        self.assertFalse(pull_request_types("on:\n  pull_request:\n\njobs:\n") & METADATA_ACTIONS)
        self.assertIsNone(pull_request_types("on:\n  push:\n    branches: [main]\n"))
        self.assertEqual(
            pull_request_types("on:\n  pull_request:\n    types: [opened, edited]   # a comment\n"),
            {"opened", "edited"},
        )

    def test_a_commented_job_counts(self):
        text = "on:\n  pull_request:\n    types: [opened, edited]\n\njobs:\n  pr:\n    uses: x\n  # security:\n  #   uses: y\n"
        self.assertEqual(jobs(text), ["pr", "security"])

    def test_the_check_catches_the_bug_it_is_about(self):
        """The shape #313 describes: `security / …` required, produced by a workflow `edited` triggers."""
        settings = {"rulesets": [{"rules": [
            {"type": "deletion"},
            {"type": "required_status_checks", "parameters": {"required_status_checks": [
                {"context": "security / SAST · SCA · secrets"}, {"context": "merge-gate"}]}},
        ]}]}
        bug = "on:\n  pull_request:\n    types: [opened, edited]\n\njobs:\n  security:\n    uses: a/b/.github/workflows/security.yml@v1\n"
        fixed = bug.replace("[opened, edited]", "[opened, synchronize]")
        self.assertEqual(
            offending({"harness.yml": bug}, settings),
            [("harness.yml", "security", "security / SAST · SCA · secrets")],
        )
        self.assertEqual(offending({"harness.yml": fixed}, settings), [])
        # `merge-gate` is a commit status, not a job context: no job produces it, nothing is reported.
        self.assertEqual(offending({"harness.yml": bug.replace("security", "gate")}, settings), [])


def _job_bodies(text):
    """Job key → its block, commented-out jobs uncommented so their `if:` can be read."""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if re.match(r"^jobs:\s*$", ln)), None)
    if start is None:
        return {}
    out, current = {}, None
    for line in lines[start + 1:]:
        m = JOB_KEY.match(line)
        if m:
            current = m.group(1)
            out[current] = ""
            continue
        bare = _uncomment(line)
        if current and (not line.strip() or len(bare) - len(bare.lstrip(" ")) > 2):
            out[current] += bare + "\n"
    return out


if __name__ == "__main__":
    unittest.main()
