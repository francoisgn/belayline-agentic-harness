"""A caller job must never skip itself on an action of `pull_request` (#313).

GitHub judges a required context against the LATEST run of the workflow that produces it, and every run is a new
check suite. What is lost on a metadata event is NOT the work: it is the check run. Measured on GitHub Actions on
2026-12-21 (run 50803878670 of this repository, a caller workflow calling a reusable one):

    caller job runs, the called workflow skips its own job  →  `callerruns / Inner scan`  conclusion `skipped`
    the caller job itself is skipped                        →  `callerskipped` only, no `callerskipped / Inner scan`

A `skipped` conclusion is successful for a required check ("Successful check statuses are `success`, `skipped`, and
`neutral`", GitHub docs, Troubleshooting required status checks, read 2026-12-21) and costs no runner time, so the
first shape is free and harmless. The second is the bug: the required `docs / …` and `security / …` contexts have no
check run at all on that head, read "Expected — waiting for status to be reported", and the PR stays `blocked` with
everything green.

Hence the invariant below, which does not depend on what a project requires: in a workflow triggered by an action of
`pull_request`, a job that CALLS a reusable workflow must not guard itself against that action. The guard belongs in
the called workflow, on the job that does the work. Only the negative shapes are recognised — `!contains(fromJSON(
'["edited", …]'), github.event.action)` and `github.event.action != 'x'` — so a job that runs ONLY on one action
(the opt-in `steward`, `closed` + merged, never a required check) is not reported.

The second test adds the settings: a job that produces a context listed in a `repo-settings.json` must not be
guarded that way. Both sides are derived from the files — the required contexts from the `rulesets`, the contexts a
job can produce from its `name:` (not its key: the harness's own required context is `Scripts, workflows, tests`,
the `name:` of the `check` job of `ci.yml`) and from the `name:` of the jobs of the workflow it calls. For the
adopter's template that test is vacuous today, `templates/.github/repo-settings.json` requiring no check: the first
test is what protects the template, which is why it is written without settings.
"""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HARNESS_WORKFLOWS = ROOT / ".github" / "workflows"
# (workflow directory, repository settings) of the adopter's template, then of the harness itself.
PAIRS = (
    (ROOT / "templates" / ".github" / "workflows", ROOT / "templates" / ".github" / "repo-settings.json"),
    (HARNESS_WORKFLOWS, ROOT / ".github" / "repo-settings.json"),
)

# Actions of `pull_request` that move no code: a run started by one of them has nothing to re-check.
ACTIONS = ("edited", "labeled", "unlabeled", "closed")
# Without `types:`, GitHub runs a `pull_request` workflow on these three only.
DEFAULT_PR_TYPES = frozenset({"opened", "synchronize", "reopened"})

# A job key sits at indent 2, commented or not. At most ONE space after `#`, so that a commented PROPERTY of a
# job (`  #   permissions:`, three spaces) is not read as the next job and does not truncate the block.
JOB_KEY = re.compile(r"^  (?:# ?)?([A-Za-z_][\w-]*):\s*(?:#.*)?$")
NOT_IN_LIST = re.compile(r"!\s*contains\(\s*fromJSON\(\s*'(\[[^']*\])'\s*\)\s*,\s*github\.event\.action\s*\)")
NOT_EQUAL = re.compile(r"github\.event\.action\s*!=\s*'([^']+)'")
USES = re.compile(r"^\s*uses:\s*(\S+)\s*$", re.M)
NAME = re.compile(r"^\s{0,6}name:\s*(.+?)\s*$", re.M)


class UnreadableTypes(ValueError):
    """A `types:` the parser cannot read. Never silently treated as the default (fail closed)."""


def _uncomment(line):
    """`  # security:` → `  security:`; a line that is not commented is returned as it is."""
    m = re.match(r"^(\s*)#\s?(.*)$", line)
    return m.group(1) + m.group(2) if m else line


def pull_request_types(text):
    """The `pull_request` types of a workflow, or None when it has no `pull_request` trigger.

    Both YAML forms are read: `types: [a, b]` and a block list under `types:`. A `types:` in neither form raises
    UnreadableTypes rather than falling back to the default three, which would hide the very bug this file is about.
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
            for j, b in enumerate(body):
                m = re.match(r"^(\s*)types:\s*(.*?)\s*(?:#.*)?$", b)
                if not m:
                    continue
                indent, inline = len(m.group(1)), m.group(2)
                if inline.startswith("[") and inline.endswith("]"):
                    return {t.strip().strip("\"'") for t in inline[1:-1].split(",") if t.strip()}
                if inline:
                    raise UnreadableTypes(f"types: {inline!r}")
                out = set()
                for nxt in body[j + 1:]:
                    if not nxt.strip():
                        continue
                    if len(nxt) - len(nxt.lstrip(" ")) <= indent:
                        break
                    item = re.match(r"^\s*-\s*(.+?)\s*(?:#.*)?$", nxt)
                    if not item:
                        raise UnreadableTypes(nxt)
                    out.add(item.group(1).strip("\"'"))
                if not out:
                    raise UnreadableTypes("empty types:")
                return out
            return set(DEFAULT_PR_TYPES)
    return None


def job_blocks(text):
    """Job key → its block, commented-out jobs uncommented (an adopter enables them by uncommenting)."""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if re.match(r"^jobs:\s*$", ln)), None)
    if start is None:
        return {}
    out, current = {}, None
    for line in lines[start + 1:]:
        m = JOB_KEY.match(line)
        if m:
            current = m.group(1)
            out.setdefault(current, "")
            continue
        bare = _uncomment(line)
        if current and (not line.strip() or len(bare) - len(bare.lstrip(" ")) > 2):
            out[current] += bare + "\n"
    return out


def jobs(text):
    """Job keys of a workflow, in order."""
    return list(job_blocks(text))


def display_name(key, body):
    """The name a job's check run carries: its `name:`, or its key."""
    for line in body.splitlines():
        m = re.match(r"^\s{0,6}name:\s*(.+?)\s*$", line)
        if m and len(line) - len(line.lstrip(" ")) <= 6:
            return m.group(1).strip("\"'")
        if line.strip() in ("steps:", "with:", "secrets:", "permissions:"):
            break
    return key


def called_job_names(body):
    """Names of the jobs of the reusable workflow this job calls, or None when it calls none (or an unknown one)."""
    m = USES.search(body)
    if not m:
        return None
    path = m.group(1).split("@")[0]
    called = HARNESS_WORKFLOWS / pathlib.PurePosixPath(path).name
    if not called.is_file():
        return set()   # unknown callee: any suffix may be produced
    blocks = job_blocks(called.read_text(encoding="utf-8"))
    return {display_name(k, b) for k, b in blocks.items()}


def produces(key, body, context):
    """Does this job publish the check run named `context`?

    A job with steps publishes its own name; a job calling a reusable workflow publishes `<its name> / <name of each
    job of the called workflow>`. An unknown callee matches any suffix (fail closed).
    """
    name = display_name(key, body)
    nested = called_job_names(body)
    if nested is None:
        return context == name
    if not context.startswith(name + " / "):
        return False
    return not nested or context[len(name) + 3:] in nested


def guarded_against(body):
    """Actions of `pull_request` this job skips itself on, read from the negative shapes only."""
    out = set()
    for listed in NOT_IN_LIST.findall(body):
        try:
            out |= {str(x) for x in json.loads(listed)}
        except ValueError:
            out |= {t.strip().strip("\"' ") for t in listed.strip("[]").split(",") if t.strip()}
    out |= set(NOT_EQUAL.findall(body))
    return out


def is_caller(body):
    return bool(USES.search(body))


def offending(workflow_texts, wanted=None):
    """(workflow, job, action, context) for every caller job that skips itself on an action that starts its workflow.

    `wanted` None: every caller job is looked at (the shape itself is the bug). A set of contexts: only the jobs that
    produce one of them.
    """
    bad = []
    for name, text in sorted(workflow_texts.items()):
        types = pull_request_types(text)
        if not types:
            continue
        for key, body in job_blocks(text).items():
            if not is_caller(body):
                continue   # a job with steps publishes its check run even when it is skipped
            for action in sorted(guarded_against(body) & types & set(ACTIONS)):
                if wanted is None:
                    bad.append((name, key, action, None))
                    continue
                for context in sorted(c for c in wanted if produces(key, body, c)):
                    bad.append((name, key, action, context))
    return bad


def required_contexts(settings):
    out = set()
    for ruleset in settings.get("rulesets", []):
        for rule in ruleset.get("rules", []):
            if rule.get("type") == "required_status_checks":
                for check in rule.get("parameters", {}).get("required_status_checks", []):
                    if check.get("context"):
                        out.add(check["context"])
    return out


def texts(directory):
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(directory.glob("*.yml"))}


class RequiredChecksMetadata(unittest.TestCase):
    def test_no_caller_job_skips_itself_on_an_action_that_starts_its_workflow(self):
        """The shape of the bug, whatever the project requires (#313)."""
        every = {f"{d.relative_to(ROOT).as_posix()}/{n}": x for d, _ in PAIRS for n, x in texts(d).items()}
        bad = [(w, j, a) for w, j, a, _ in offending(every)]
        self.assertEqual(bad, [], "a job calling a reusable workflow skips itself on an action its workflow is "
                                  "triggered by: that run publishes no `caller / called` check run and, being the "
                                  "latest of the workflow, takes the context away (#313). Guard the job inside the "
                                  "called workflow instead.")

    def test_no_required_context_is_lost_on_a_pr_action(self):
        for workflows, settings_file in PAIRS:
            with self.subTest(workflows=workflows.relative_to(ROOT).as_posix()):
                wanted = required_contexts(json.loads(settings_file.read_text(encoding="utf-8")))
                self.assertEqual(offending(texts(workflows), wanted), [])

    def test_the_check_catches_the_bug_it_is_about(self):
        """The shape #313 describes: `security / …` required, its caller skipped on `edited`."""
        wanted = {"security / SAST · SCA · secrets", "merge-gate"}
        guard = ("    if: github.event_name == 'pull_request' "
                 """&& !contains(fromJSON('["edited"]'), github.event.action)\n""")
        bug = ("on:\n  pull_request:\n    types: [opened, edited]\n\njobs:\n  security:\n"
               + guard + "    uses: a/b/.github/workflows/security.yml@v1\n")
        self.assertEqual(
            offending({"harness.yml": bug}, wanted),
            [("harness.yml", "security", "edited", "security / SAST · SCA · secrets")],
        )
        # The fix: the caller runs on every action, security.yml skips its own job.
        self.assertEqual(offending({"harness.yml": bug.replace(guard, "")}, wanted), [])
        # Dropping the trigger instead also works, and is what an adopter may already have done.
        self.assertEqual(offending({"harness.yml": bug.replace("[opened, edited]", "[opened, synchronize]")}, wanted), [])
        # `merge-gate` is a commit status, not a job context: no job produces it.
        self.assertEqual(offending({"harness.yml": bug.replace("security", "gate")}, {"merge-gate"}), [])

    def test_a_job_with_steps_is_not_reported(self):
        """A skipped job that has steps still publishes its check run (`skipped` = successful): no bug."""
        text = ("on:\n  pull_request:\n    types: [opened, edited]\n\njobs:\n  check:\n"
                "    name: Scripts, workflows, tests\n"
                "    if: github.event.action != 'edited'\n    runs-on: ubuntu-latest\n    steps:\n      - run: x\n")
        self.assertEqual(offending({"ci.yml": text}), [])
        self.assertEqual(offending({"ci.yml": text}, {"Scripts, workflows, tests"}), [])

    def test_produces_reads_the_job_name_not_its_key(self):
        body = job_blocks("jobs:\n  check:\n    name: Scripts, workflows, tests\n    runs-on: x\n")["check"]
        self.assertEqual(display_name("check", body), "Scripts, workflows, tests")
        self.assertTrue(produces("check", body, "Scripts, workflows, tests"))
        self.assertFalse(produces("check", body, "check"))
        caller = job_blocks("jobs:\n  docs:\n    uses: a/b/.github/workflows/docs-security.yml@v1\n")["docs"]
        self.assertIn("Docs · gitleaks · workflows", called_job_names(caller))
        self.assertTrue(produces("docs", caller, "docs / Docs · gitleaks · workflows"))
        self.assertFalse(produces("docs", caller, "docs / Nothing of the sort"))

    def test_types_in_both_yaml_forms(self):
        self.assertFalse(pull_request_types("on:\n  pull_request:\n\njobs:\n") & set(ACTIONS))
        self.assertIsNone(pull_request_types("on:\n  push:\n    branches: [main]\n"))
        self.assertEqual(
            pull_request_types("on:\n  pull_request:\n    types: [opened, edited]   # a comment\n"),
            {"opened", "edited"},
        )
        self.assertEqual(
            pull_request_types("on:\n  pull_request:\n    types:\n      - opened\n      - edited   # a comment\n"),
            {"opened", "edited"},
        )
        with self.assertRaises(UnreadableTypes):
            pull_request_types("on:\n  pull_request:\n    types: ${{ env.TYPES }}\n")

    def test_a_commented_job_counts_with_its_whole_block(self):
        """An adopter enables a commented job by uncommenting it; its properties must not be read as new jobs."""
        text = ("on:\n  pull_request:\n    types: [opened, edited]\n\njobs:\n  pr:\n    uses: x\n"
                "  # security:\n  #   if: github.event.action != 'edited'\n  #   permissions:\n"
                "  #     contents: read\n  #   uses: a/b/.github/workflows/security.yml@v1\n")
        self.assertEqual(jobs(text), ["pr", "security"])
        body = job_blocks(text)["security"]
        self.assertTrue(is_caller(body), "a commented `permissions:` must not truncate the block")
        self.assertEqual(guarded_against(body), {"edited"})
        self.assertEqual(offending({"harness.yml": text}), [("harness.yml", "security", "edited", None)])

    def test_guarded_against_reads_the_negative_shapes_only(self):
        self.assertEqual(guarded_against("if: github.event.action != 'closed'\n"), {"closed"})
        self.assertEqual(
            guarded_against("""if: !contains(fromJSON('["edited", "labeled"]'), github.event.action)\n"""),
            {"edited", "labeled"},
        )
        # Positive: the job runs ONLY on that action (the opt-in `steward`), never a required check.
        self.assertEqual(guarded_against("if: github.event.action == 'closed'\n"), set())


if __name__ == "__main__":
    unittest.main()
