"""No required check may be decided by a PR's text, its labels or its close (#313).

GitHub judges a required context against the LATEST check suite of the workflow that produces it, and every run is a
new check suite. Measured on GitHub Actions on 2026-12-21 (run 50803878670 of this repository, a caller workflow
calling a reusable one):

    caller job runs, the called workflow skips its own job  →  `callerruns / Inner scan`  conclusion `skipped`
    the caller job itself is skipped                        →  `callerskipped` only, no `callerskipped / Inner scan`

A `skipped` conclusion is successful for a required check ("Successful check statuses are `success`, `skipped`, and
`neutral`", GitHub docs, Troubleshooting required status checks, read 2026-12-21). Put the two together and a
workflow that both runs on `edited` / `labeled` / `unlabeled` / `closed` AND produces a required context is unsafe
whichever way it is written:

    caller skipped on the action   →  the context has no check run: "Expected — waiting for status to be reported",
                                      the PR is blocked with everything green (the #313 symptom);
    caller runs, callee skips      →  the context is published GREEN in a newer suite, superseding a red or still
                                      running scan on the same head (fail OPEN: a label is enough to clear a red
                                      security scan).

The harness refuses the second for its own gate (`scripts/flow-metrics.py`, `latest_runs`: a `skipped` run never
supersedes a run that ran, #249/#280); GitHub's native required checks have no such rule. So the fix is structural,
not a better guard: the actions that move no code live in a workflow that owns no required check
(`templates/.github/workflows/harness-pr.yml`), and the workflow that owns the required checks
(`templates/.github/workflows/harness.yml`, `.github/workflows/ci.yml`) is started only by a change of code.

Three invariants, all derived from the files, none from a hand-written list:

I1  No required context (from a `repo-settings.json` ruleset) is produced by a job whose workflow is triggered by a
    metadata action of `pull_request`, when that job calls a reusable workflow; and no such job's condition mentions
    `github.event.action` at all, caller or not. No exemption: a job that produces a required context has no reason
    to read the action.
I2  A caller job in any `pull_request`-triggered workflow must not mention the action in its condition — its own or,
    through `needs:`, that of a job it waits for — unless the condition is METADATA-ONLY: positive, with every
    action it names among the four that move no code. Such a job (the opt-in `steward`, `closed` + merged) runs
    after the fact and can never be a check. Every other shape is reported, negative or positive, whatever it is
    written with: the parser does not enumerate guard shapes, it refuses any mention it cannot prove harmless.
I3  The shape of the template is pinned: `harness.yml` carries no metadata action — on `pull_request` or on
    `pull_request_target` — and its events are an ALLOW-list of the five it has (`push`, `issues`, `schedule`,
    `pull_request`, `workflow_dispatch`), so any other event, PR-reachable or not, fails closed; the two template
    files share no job key (CONVENTIONS.md § Pull requests), and each caller is in the file that matches its trigger needs.
    This is also the cost lock: with no metadata run of `harness.yml` there is no scan and no paid AI review to pay
    for on a label.

`pull_request_types()` fails closed: a `types:` in a form it cannot read raises instead of falling back to the
default three, including the flow-mapping form `pull_request: {types: [...]}`. It reads EVERY `pull_request` and
`pull_request_target` block and returns the union — reading only the first was hole X1 of review round 3 — and the
action is recognised through any index form, `github['event']['action']` included (X10).

Known reach, stated rather than implied: a guard written through `toJSON(github.event)` or on
`github.event.pull_request.state` is not recognised as reading the action (X3, X4 of round 3). Both are harmless
while I3 holds, since no metadata event starts the workflow that owns the required contexts.
"""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HARNESS_WORKFLOWS = ROOT / ".github" / "workflows"
TEMPLATE_WORKFLOWS = ROOT / "templates" / ".github" / "workflows"
# (workflow directory, repository settings) of the adopter's template, then of the harness itself.
PAIRS = (
    (TEMPLATE_WORKFLOWS, ROOT / "templates" / ".github" / "repo-settings.json"),
    (HARNESS_WORKFLOWS, ROOT / ".github" / "repo-settings.json"),
)

# Actions of `pull_request` that move no code: a run started by one of them has nothing to re-check.
ACTIONS = frozenset({"edited", "labeled", "unlabeled", "closed"})
# Without `types:`, GitHub runs a `pull_request` workflow on these three only.
DEFAULT_PR_TYPES = frozenset({"opened", "synchronize", "reopened"})

# A job key sits at indent 2, commented or not. At most ONE space after `#`, so that a commented PROPERTY of a
# job (`  #   permissions:`, three spaces) is not read as the next job and does not truncate the block.
JOB_KEY = re.compile(r"^  (?:# ?)?([A-Za-z_][\w-]*):\s*(?:#.*)?$")
USES = re.compile(r"^\s*uses:\s*(\S+)\s*$", re.M)
# Any way of naming the action in an expression: `github.event.action`, `github.event['action']`,
# `github['event'].action`, `github['event']['action']` — the index form of either step (X10 of review round 3).
_ACTION = (r"github\s*(?:\.event\b|\[\s*['\"]event['\"]\s*\])"
           r"\s*(?:\.action\b|\[\s*['\"]action['\"]\s*\])")
ACTION_REF = re.compile(_ACTION)
EQ_ACTION = re.compile(_ACTION + r"""\s*==\s*['"]([^'"]+)['"]"""
                       + r"""|['"]([^'"]+)['"]\s*==\s*""" + _ACTION)
NE_ACTION = re.compile(_ACTION + r"\s*!=")
# `contains(<anything>, <the action>)`, with the `!` before it if there is one.
CONTAINS_ACTION = re.compile(
    r"""(!\s*)?contains\(\s*(?:fromJSON\(\s*(?P<json>'[^']*'|"[^"]*")\s*\)|(?P<bare>\[[^]]*\]))\s*,\s*"""
    + _ACTION + r"""\s*\)(?P<cmp>\s*[!=]=\s*(?:true|false))?"""
)


class UnreadableTypes(ValueError):
    """A trigger the parser cannot read. Never silently treated as the default (fail closed)."""


class DuplicateJob(ValueError):
    """Two job blocks under one key. GitHub refuses the workflow, and merging them would hide a guard."""


def _uncomment(line):
    """`  # security:` → `  security:`; a line that is not commented is returned as it is."""
    m = re.match(r"^(\s*)#\s?(.*)$", line)
    return m.group(1) + m.group(2) if m else line


def _split_top_level(text, sep=","):
    """Split on `sep`, ignoring separators inside (), [], {} or quotes."""
    out, depth, quote, buf = [], 0, None, ""
    for ch in text:
        if quote:
            buf += ch
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote, buf = ch, buf + ch
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == sep and depth == 0:
            out.append(buf)
            buf = ""
            continue
        buf += ch
    out.append(buf)
    return out


def _flow_list(text):
    """`[a, b]` → {"a", "b"}. Anything else raises."""
    text = text.strip()
    if not (text.startswith("[") and text.endswith("]")):
        raise UnreadableTypes(text)
    out = {item.strip().strip("\"'") for item in _split_top_level(text[1:-1]) if item.strip()}
    if not out:
        raise UnreadableTypes(f"empty list: {text!r}")
    return out


def _on_block(text):
    """The lines of the `on:` mapping, or the inline value when it is written on one line.

    Returns (inline, lines): exactly one of the two is meaningful. Commented lines never count — a commented
    trigger starts nothing.
    """
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]
    for i, line in enumerate(lines):
        m = re.match(r"^(?:on|['\"]on['\"]|True):\s*(.*?)\s*(?:#.*)?$", line)
        if not m:
            continue
        if m.group(1):
            return m.group(1), []
        body = []
        for nxt in lines[i + 1:]:
            if nxt.strip() and not nxt.startswith(" "):
                break
            body.append(nxt)
        return None, body
    raise UnreadableTypes("no `on:` trigger")


def trigger_names(text):
    """The event names of the `on:` trigger, commented lines excluded (a commented trigger starts nothing)."""
    inline, body = _on_block(text)
    if inline is not None:
        if inline.startswith("["):
            return _flow_list(inline)
        if re.fullmatch(r"[a-z_]+", inline):
            return {inline}
        raise UnreadableTypes(f"on: {inline!r}")
    indents = [len(ln) - len(ln.lstrip(" ")) for ln in body if ln.strip()]
    if not indents:
        raise UnreadableTypes("empty `on:` mapping")
    top = min(indents)
    out = set()
    for line in body:
        if not line.strip() or len(line) - len(line.lstrip(" ")) != top:
            continue
        # A line at the indent of the event names IS an event name. One this cannot read (`? check_suite`, a complex
        # key, a wrapped flow mapping) is refused, never skipped: skipping it would hide a trigger. A space before
        # the colon is valid YAML (`merge_group :`).
        m = re.match(r"^\s*['\"]?([a-z_]+)['\"]?\s*:", line)
        if not m:
            raise UnreadableTypes(f"event under `on:`: {line.strip()!r}")
        out.add(m.group(1))
    if not out:
        raise UnreadableTypes("no event under `on:`")
    return out


def _block_types(body, i, indent, rest):
    """The types declared by ONE `pull_request:` / `pull_request_target:` block, default three when it declares none."""
    if rest:
        if not (rest.startswith("{") and rest.endswith("}")):
            raise UnreadableTypes(f"pull_request: {rest!r}")
        for pair in _split_top_level(rest[1:-1]):
            if not pair.strip():
                continue
            key, sep, value = pair.partition(":")
            if not sep:
                raise UnreadableTypes(f"pull_request: {rest!r}")
            if key.strip().strip("\"'") == "types":
                return _flow_list(value)
        return set(DEFAULT_PR_TYPES)
    inner = []
    for nxt in body[i + 1:]:
        if nxt.strip() and len(nxt) - len(nxt.lstrip(" ")) <= indent:
            break
        inner.append(nxt)
    for j, b in enumerate(inner):
        m = re.match(r"^(\s*)['\"]?types['\"]?\s*:\s*(.*?)\s*(?:#.*)?$", b)
        if not m:
            continue
        tindent, value = len(m.group(1)), m.group(2)
        if value:
            return _flow_list(value)
        out = set()
        for nxt in inner[j + 1:]:
            if not nxt.strip():
                continue
            if len(nxt) - len(nxt.lstrip(" ")) <= tindent:
                break
            item = re.match(r"^\s*-\s*(.+?)\s*(?:#.*)?$", nxt)
            if not item:
                raise UnreadableTypes(nxt)
            out.add(item.group(1).strip().strip("\"'"))
        if not out:
            raise UnreadableTypes("empty types:")
        return out
    return set(DEFAULT_PR_TYPES)


def pull_request_types(text):
    """The union of the `pull_request` AND `pull_request_target` types, or None when the workflow has neither.

    Both are on GitHub's list of events evaluated for a PR, and a workflow may declare the two: the union is what
    can start it on a PR. Reading only the first block was the hole X1 of review round 3 — a
    `pull_request_target: types: [labeled, edited]` added next to a clean `pull_request:` went unseen.
    Reads `types: [a, b]`, a block list under `types:`, and the flow mapping `pull_request: {types: [a, b]}`.
    Anything else raises UnreadableTypes rather than falling back to the default three, which would hide the very
    bug this file is about: the flow form used to return None and the whole workflow was skipped in silence.
    """
    inline, body = _on_block(text)
    if inline is not None:
        if inline.startswith("["):
            return set(DEFAULT_PR_TYPES) if _flow_list(inline) & {"pull_request", "pull_request_target"} else None
        if inline in ("pull_request", "pull_request_target"):
            return set(DEFAULT_PR_TYPES)
        if re.fullmatch(r"[a-z_]+", inline):
            return None
        raise UnreadableTypes(f"on: {inline!r}")

    found = None
    for i, line in enumerate(body):
        m = re.match(r"^(\s+)['\"]?pull_request(?:_target)?['\"]?\s*:\s*(.*?)\s*(?:#.*)?$", line)
        if not m:
            continue
        types = _block_types(body, i, len(m.group(1)), m.group(2))
        found = types if found is None else found | types
    return found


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
            if current in out:
                raise DuplicateJob(current)   # two blocks under one key: the second would silently inherit the first's `if:`
            out[current] = ""
            continue
        bare = _uncomment(line)
        if current and (not line.strip() or len(bare) - len(bare.lstrip(" ")) > 2):
            out[current] += bare + "\n"
    return out


def jobs(text):
    """Job keys of a workflow, in order."""
    return list(job_blocks(text))


def condition(body):
    """The `if:` of a job, folded onto one line (`>-`, `|` and plain continuations alike); "" when it has none."""
    lines = body.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)if:\s*(.*?)\s*$", line)
        if not m:
            continue
        indent, head = len(m.group(1)), m.group(2)
        parts = [] if head in (">-", ">", "|", "|-") else [head]
        for nxt in lines[i + 1:]:
            if not nxt.strip():
                continue
            if len(nxt) - len(nxt.lstrip(" ")) <= indent:
                break
            parts.append(nxt.strip())
        return " ".join(parts)
    return ""


def needs(body):
    """The jobs this one waits for: `needs: a`, `needs: [a, b]` and the block list."""
    lines = body.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)needs:\s*(.*?)\s*(?:#.*)?$", line)
        if not m:
            continue
        indent, value = len(m.group(1)), m.group(2)
        if value.startswith("["):
            return _flow_list(value)
        if value:
            return {value.strip().strip("\"'")}
        out = set()
        for nxt in lines[i + 1:]:
            if not nxt.strip():
                continue
            if len(nxt) - len(nxt.lstrip(" ")) <= indent:
                break
            item = re.match(r"^\s*-\s*(.+?)\s*(?:#.*)?$", nxt)
            if not item:
                raise UnreadableTypes(nxt)
            out.add(item.group(1).strip().strip("\"'"))
        return out
    return set()


def effective_condition(key, blocks, seen=None):
    """A job's own `if:` plus that of every job it waits for: a needed job that skips skips this one too."""
    seen = seen if seen is not None else set()
    if key in seen or key not in blocks:
        return ""
    seen.add(key)
    parts = [condition(blocks[key])]
    for upstream in sorted(needs(blocks[key])):
        parts.append(effective_condition(upstream, blocks, seen))
    return " && ".join(p for p in parts if p)


def mentions_action(expression):
    return bool(ACTION_REF.search(expression))


def metadata_only(expression):
    """Is this condition provably true only on actions that move no code?

    True only for a POSITIVE test naming actions all taken from ACTIONS: `github.event.action == 'closed'`, or a
    `contains(fromJSON('["closed"]'), github.event.action)`. Any negation of an action test, any `!( … )` around
    one, any comparison of a `contains(…)` to a boolean, and any action outside ACTIONS make it False: a job whose
    condition is false on a code action is exactly the bug, and a shape the parser cannot classify is never waved
    through (fail closed).
    """
    if not mentions_action(expression):
        return False
    if NE_ACTION.search(expression):
        return False
    if re.search(r"!\s*\(", expression):
        return False   # `!( … action … )`: a negation the parser will not try to resolve
    named = set()
    for m in CONTAINS_ACTION.finditer(expression):
        if m.group(1) or m.group("cmp"):
            return False   # `!contains(…)` or `contains(…) == false`
        listed = m.group("json") or m.group("bare")
        if m.group("json"):
            listed = listed[1:-1]
            try:
                named |= {str(x) for x in json.loads(listed)}
            except ValueError:
                named |= _flow_list(listed)
        else:
            named |= _flow_list(listed)
    for m in EQ_ACTION.finditer(expression):
        named.add(m.group(1) or m.group(2))
    if not named:
        return False   # the action is read in a shape this parser does not know
    return named <= ACTIONS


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


def is_caller(body):
    return bool(USES.search(body))


def offending_shapes(workflow_texts):
    """I2: (workflow, job, reason) for every caller whose condition reads the action without being metadata-only."""
    bad = []
    for name, text in sorted(workflow_texts.items()):
        if pull_request_types(text) is None:
            continue
        blocks = job_blocks(text)
        for key, body in blocks.items():
            if not is_caller(body):
                continue   # a job with steps publishes its check run even when it is skipped
            expression = effective_condition(key, blocks)
            if mentions_action(expression) and not metadata_only(expression):
                reason = "reads github.event.action" if mentions_action(condition(body)) else "needs: a job that does"
                bad.append((name, key, reason))
    return bad


def offending_required(workflow_texts, wanted):
    """I1: (workflow, job, context, reason) for every required context a PR's metadata can decide."""
    bad = []
    for name, text in sorted(workflow_texts.items()):
        types = pull_request_types(text)
        if types is None:
            continue
        blocks = job_blocks(text)
        for key, body in blocks.items():
            contexts = sorted(c for c in wanted if produces(key, body, c))
            if not contexts:
                continue
            expression = effective_condition(key, blocks)
            metadata = sorted(types & ACTIONS)
            for context in contexts:
                if is_caller(body) and metadata:
                    bad.append((name, key, context, f"triggered by {', '.join(metadata)}"))
                elif mentions_action(expression):
                    bad.append((name, key, context, "reads github.event.action"))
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


def every_workflow():
    return {f"{d.relative_to(ROOT).as_posix()}/{n}": x for d, _ in PAIRS for n, x in texts(d).items()}


class RequiredChecksMetadata(unittest.TestCase):
    def test_no_required_context_can_be_decided_by_a_pr_s_metadata(self):
        """I1, on the template and on the harness's own settings.

        Honest about its reach, over the real files: the template half is VACUOUS — `templates/.github/
        repo-settings.json` ships no `required_status_checks` at all, on purpose (an adopter chooses its own), so
        `wanted` is empty and nothing can be reported; the harness half has one required context
        (`Scripts, workflows, tests`) produced by one job with steps, so it can only fail on an action guard
        appearing in `ci.yml`. What really exercises I1 is the synthetic cases below
        (`test_i1_the_bug_of_313_in_both_directions`, `test_e9_…`, `test_x1_…`). I3 is what pins the template's
        shape; this test is the regression net for the day a project's `repo-settings.json` does require a context.
        """
        for workflows, settings_file in PAIRS:
            with self.subTest(workflows=workflows.relative_to(ROOT).as_posix()):
                wanted = required_contexts(json.loads(settings_file.read_text(encoding="utf-8")))
                self.assertEqual(
                    offending_required(texts(workflows), wanted), [],
                    "a required context is produced by a workflow a PR's text, labels or close can start: that run "
                    "either takes the context away or publishes it GREEN over a red one (#313). Move the job to a "
                    "workflow with code actions only.")

    def test_no_caller_reads_the_action_unless_it_runs_only_after_the_fact(self):
        """I2, over the template and the harness's own workflows."""
        self.assertEqual(
            offending_shapes(every_workflow()), [],
            "a job calling a reusable workflow decides on `github.event.action`: skipped, it publishes no "
            "`caller / called` check run at all (#313). Only a condition that is positive and names nothing but "
            f"{sorted(ACTIONS)} is allowed, for a job that runs after the fact and can never be a check.")

    def test_the_template_keeps_the_two_files_apart(self):
        """I3: the shape of the fix, and the cost lock — no metadata run of `harness.yml` to pay for."""
        harness = (TEMPLATE_WORKFLOWS / "harness.yml").read_text(encoding="utf-8")
        harness_pr = (TEMPLATE_WORKFLOWS / "harness-pr.yml").read_text(encoding="utf-8")
        self.assertEqual(pull_request_types(harness) & ACTIONS, set(),
                         "harness.yml owns the required checks: no metadata action in its `pull_request` types, or "
                         "a label pays for a full scan and a paid AI review, and decides them (#313). "
                         "`pull_request_target` counts: its types are read and unioned in.")
        # X5 of review round 3, tightened in round 4 (finding 6): an ALLOW-list, not a deny-list of three. Any
        # event not named here is a new check suite of the workflow that owns the required contexts, published
        # with the caller jobs skipped by their own `github.event_name == 'pull_request'` — so it can take a
        # context away or hand it a green `skipped`. A deny-list let `pull_request_review`,
        # `pull_request_review_comment`, `deployment_status` and `check_suite` through, all of them reachable
        # from a PR. These five are what the template has, and they are the budget too: `pull_request` with code
        # actions only (asserted above), `push` on the labels/settings paths, `issues` (the `issue` job, what the
        # file is for), `schedule` and `workflow_dispatch`. Adding a sixth is a deliberate act: state why here.
        self.assertLessEqual(
            trigger_names(harness), {"push", "issues", "schedule", "pull_request", "workflow_dispatch"},
            "harness.yml owns the required checks and is started by code only (#313): every other event — "
            "`issue_comment`, `workflow_run`, `pull_request_target`, `pull_request_review`, `deployment_status`, "
            "`check_suite` … — opens a check suite of this workflow that a PR's metadata can reach. Put the job "
            "in harness-pr.yml, which produces no required context.")
        self.assertIn("issue_comment", trigger_names(harness_pr),
                      "the merge gate is re-run by a verdict comment: that trigger lives in harness-pr.yml")
        self.assertTrue(ACTIONS <= pull_request_types(harness_pr),
                        "harness-pr.yml is where the metadata actions live")
        self.assertEqual(set(jobs(harness)) & set(jobs(harness_pr)), set(),
                         "two workflows must not publish the same check name (CONVENTIONS.md § Pull requests)")
        called = {w: {pathlib.PurePosixPath(USES.search(b).group(1).split("@")[0]).name
                      for b in job_blocks(t).values() if is_caller(b)}
                  for w, t in (("harness.yml", harness), ("harness-pr.yml", harness_pr))}
        self.assertEqual(called["harness.yml"] & {"pr-hygiene.yml", "merge-gate.yml", "doc-steward.yml"}, set(),
                         "those three need `edited`, `labeled`, `unlabeled` or `closed`: they belong to harness-pr.yml")
        self.assertEqual(
            called["harness-pr.yml"] & {"docs-security.yml", "security.yml", "rules-check.yml", "ai-review.yml"},
            set(), "the scans produce the required contexts: they belong to harness.yml, which no label can start")

    # --- the checks catch what they are about ------------------------------------------------------------------

    def _bug(self, guard, types="[opened, edited]", key="security", callee="security.yml", extra=""):
        return (f"on:\n  pull_request:\n    types: {types}\n\njobs:\n  {key}:\n"
                + (f"    if: {guard}\n" if guard else "") + extra
                + f"    uses: a/b/.github/workflows/{callee}@v1\n")

    SECURITY = "security / SAST · SCA · secrets"

    def test_i1_the_bug_of_313_in_both_directions(self):
        wanted = {self.SECURITY, "merge-gate"}
        # The old symptom: the caller is skipped, the context vanishes.
        self.assertEqual(
            offending_required({"harness.yml": self._bug(
                """github.event_name == 'pull_request' && !contains(fromJSON('["edited"]'), github.event.action)""")},
                wanted),
            [("harness.yml", "security", self.SECURITY, "triggered by edited")])
        # The fail-OPEN this PR had to answer: the caller runs, the callee skips, the context goes green.
        self.assertEqual(
            offending_required({"harness.yml": self._bug("github.event_name == 'pull_request'")}, wanted),
            [("harness.yml", "security", self.SECURITY, "triggered by edited")])
        # The fix: the metadata action is not in the trigger at all.
        self.assertEqual(
            offending_required({"harness.yml": self._bug("github.event_name == 'pull_request'",
                                                         types="[opened, synchronize]")}, wanted), [])
        # A job with STEPS that reads the action is reported too: skipped, it publishes a green check run.
        direct = ("on:\n  pull_request:\n    types: [opened, edited]\n\njobs:\n  check:\n"
                  "    name: Scripts, workflows, tests\n    if: github.event.action != 'edited'\n"
                  "    runs-on: ubuntu-latest\n    steps:\n      - run: x\n")
        self.assertEqual(offending_required({"ci.yml": direct}, {"Scripts, workflows, tests"}),
                         [("ci.yml", "check", "Scripts, workflows, tests", "reads github.event.action")])
        # Unguarded, it really runs: nothing to report.
        self.assertEqual(
            offending_required({"ci.yml": direct.replace("    if: github.event.action != 'edited'\n", "")},
                               {"Scripts, workflows, tests"}), [])
        # `merge-gate` is a commit STATUS, not a job context: no job produces it.
        self.assertEqual(offending_required({"harness.yml": self._bug("", key="gate", callee="merge-gate.yml")},
                                            {"merge-gate"}), [])

    def test_i2_reports_every_shape_that_reads_the_action(self):
        """The mutations of the round-2 review (E2, E4–E7), whatever they are written with."""
        shapes = {
            "E2 positive code action": "github.event.action == 'synchronize'",
            "E4 negated group": """!(github.event_name == 'pull_request'"""
                                """ && contains(fromJSON('["edited", "labeled"]'), github.event.action))""",
            "E5 contains == false": """contains(fromJSON('["edited"]'), github.event.action) == false""",
            "E6 positive list": """contains(fromJSON('["opened", "synchronize"]'), github.event.action)""",
            "E7 index syntax": """github.event['action'] != 'edited'""",
            "E1 reordered array": """!contains(fromJSON('["closed", "edited"]'), github.event.action)""",
            "A negative four": """!contains(fromJSON('["edited", "labeled", "unlabeled", "closed"]'),"""
                               """ github.event.action)""",
        }
        for label, guard in shapes.items():
            with self.subTest(shape=label):
                self.assertEqual(offending_shapes({"harness.yml": self._bug(guard)}),
                                 [("harness.yml", "security", "reads github.event.action")])
        # The one allowed shape: positive, metadata actions only — a job that runs after the fact.
        for guard in ("""github.event.action == 'closed' && github.event.pull_request.merged""",
                      """contains(fromJSON('["closed", "edited"]'), github.event.action)""",
                      """github.event_name == 'workflow_dispatch' || (github.event_name == 'pull_request'"""
                      """ && github.event.action == 'closed')"""):
            with self.subTest(allowed=guard):
                self.assertEqual(offending_shapes({"harness.yml": self._bug(guard, key="steward",
                                                                            callee="doc-steward.yml")}), [])
        # A caller that never reads the action is fine, guard or no guard.
        self.assertEqual(offending_shapes({"harness.yml": self._bug("github.event_name == 'pull_request'")}), [])

    def test_i2_follows_a_needs_chain(self):
        """E8: the caller is clean, the job it waits for is not — skipped upstream, skipped here."""
        text = ("on:\n  pull_request:\n    types: [opened, edited]\n\njobs:\n"
                "  guard:\n    if: github.event.action != 'edited'\n    runs-on: ubuntu-latest\n"
                "    steps:\n      - run: x\n"
                "  security:\n    needs: guard\n    uses: a/b/.github/workflows/security.yml@v1\n")
        self.assertEqual(offending_shapes({"harness.yml": text}),
                         [("harness.yml", "security", "needs: a job that does")])
        for form in ("    needs: [guard, other]\n", "    needs:\n      - guard\n      - other\n"):
            with self.subTest(form=form.strip()):
                self.assertEqual(offending_shapes({"harness.yml": text.replace("    needs: guard\n", form)}),
                                 [("harness.yml", "security", "needs: a job that does")])

    def test_i2_reads_a_folded_condition(self):
        """E3: the guard spread over several lines under `>-` is one expression."""
        text = ("on:\n  pull_request:\n    types: [opened, edited]\n\njobs:\n  security:\n"
                "    if: >-\n      github.event.pull_request.draft != true\n"
                """      && !contains(fromJSON('["edited"]'),\n      github.event.action)\n"""
                "    uses: a/b/.github/workflows/security.yml@v1\n")
        self.assertEqual(offending_shapes({"harness.yml": text}),
                         [("harness.yml", "security", "reads github.event.action")])

    def test_a_commented_job_counts_with_its_whole_block(self):
        """An adopter enables a commented job by uncommenting it; its properties must not be read as new jobs."""
        text = ("on:\n  pull_request:\n    types: [opened, edited]\n\njobs:\n  pr:\n    uses: x\n"
                "  # security:\n  #   if: github.event.action != 'edited'\n  #   permissions:\n"
                "  #     contents: read\n  #   uses: a/b/.github/workflows/security.yml@v1\n")
        self.assertEqual(jobs(text), ["pr", "security"])
        body = job_blocks(text)["security"]
        self.assertTrue(is_caller(body), "a commented `permissions:` must not truncate the block")
        self.assertEqual(offending_shapes({"harness.yml": text}),
                         [("harness.yml", "security", "reads github.event.action")])

    def test_produces_reads_the_job_name_not_its_key(self):
        body = job_blocks("jobs:\n  check:\n    name: Scripts, workflows, tests\n    runs-on: x\n")["check"]
        self.assertEqual(display_name("check", body), "Scripts, workflows, tests")
        self.assertTrue(produces("check", body, "Scripts, workflows, tests"))
        self.assertFalse(produces("check", body, "check"))
        caller = job_blocks("jobs:\n  docs:\n    uses: a/b/.github/workflows/docs-security.yml@v1\n")["docs"]
        self.assertIn("Docs · gitleaks · workflows", called_job_names(caller))
        self.assertTrue(produces("docs", caller, "docs / Docs · gitleaks · workflows"))
        self.assertFalse(produces("docs", caller, "docs / Nothing of the sort"))

    def test_types_in_every_form_or_fail_closed(self):
        self.assertFalse(pull_request_types("on:\n  pull_request:\n\njobs:\n") & ACTIONS)
        self.assertIsNone(pull_request_types("on:\n  push:\n    branches: [main]\n"))
        self.assertIsNone(pull_request_types("on: push\n"))
        self.assertEqual(pull_request_types("on: [push, pull_request]\n"), set(DEFAULT_PR_TYPES))
        self.assertEqual(pull_request_types("on:\n  pull_request:\n    types: [opened, edited]   # a comment\n"),
                         {"opened", "edited"})
        self.assertEqual(pull_request_types("on:\n  pull_request:\n    types:\n      - opened\n      - edited   # c\n"),
                         {"opened", "edited"})
        # E9: the flow mapping used to return None and the whole workflow was skipped in silence.
        self.assertEqual(pull_request_types("on:\n  pull_request: {types: [edited, labeled]}\n"), {"edited", "labeled"})
        self.assertEqual(pull_request_types("on:\n  pull_request: {branches: [main], types: [edited]}\n"), {"edited"})
        self.assertEqual(pull_request_types("on:\n  pull_request: {branches: [main]}\n"), set(DEFAULT_PR_TYPES))
        # A space before the colon is valid YAML (round 5, finding 4): read, not skipped in silence.
        self.assertEqual(pull_request_types("on:\n  pull_request :\n    types : [opened, edited]\n"),
                         {"opened", "edited"})
        self.assertEqual(pull_request_types("on:\n  pull_request:\n    types: [opened]\n"
                                            "  pull_request_target :\n    types: [labeled]\n"),
                         {"opened", "labeled"})
        # A quoted key, and an `on:` block indented by 4 (X12 of round 3): read, not skipped in silence.
        self.assertEqual(pull_request_types('on:\n    "pull_request":\n        "types": [opened, edited]\n'),
                         {"opened", "edited"})
        for unreadable in ("on:\n  pull_request:\n    types: ${{ env.TYPES }}\n",
                           "on:\n  pull_request: ${{ env.ON }}\n",
                           "on:\n  pull_request:\n    types: []\n",
                           "on: ${{ env.ON }}\n"):
            with self.subTest(unreadable=unreadable.strip()):
                with self.assertRaises(UnreadableTypes):
                    pull_request_types(unreadable)
        with self.assertRaises(UnreadableTypes):
            pull_request_types("jobs:\n  a:\n    runs-on: x\n")

    def test_e9_the_flow_form_is_checked_like_any_other(self):
        text = ("on:\n  pull_request: {types: [edited, labeled]}\n\njobs:\n  security:\n"
                """    if: !contains(fromJSON('["edited"]'), github.event.action)\n"""
                "    uses: a/b/.github/workflows/security.yml@v1\n")
        self.assertEqual(offending_shapes({"harness.yml": text}),
                         [("harness.yml", "security", "reads github.event.action")])
        self.assertEqual(offending_required({"harness.yml": text}, {self.SECURITY}),
                         [("harness.yml", "security", self.SECURITY, "triggered by edited, labeled")])

    def test_x1_a_second_pull_request_trigger_is_read_too(self):
        """Round 3, X1: metadata types on `pull_request_target`, next to a clean `pull_request:`, used to be unseen."""
        text = ("on:\n  pull_request:\n    types: [opened, synchronize]\n"
                "  pull_request_target:\n    types: [labeled, edited]\n\njobs:\n  security:\n"
                "    if: github.event_name == 'pull_request'\n"
                "    uses: a/b/.github/workflows/security.yml@v1\n")
        self.assertEqual(pull_request_types(text), {"opened", "synchronize", "labeled", "edited"})
        self.assertEqual(offending_required({"harness.yml": text}, {self.SECURITY}),
                         [("harness.yml", "security", self.SECURITY, "triggered by edited, labeled")])
        # The other order, and the flow form, read the same.
        flow = "on:\n  pull_request_target: {types: [labeled]}\n  pull_request:\n    types: [opened]\n"
        self.assertEqual(pull_request_types(flow), {"opened", "labeled"})

    def test_x10_the_action_read_through_an_index(self):
        """Round 3, X10: `github['event']['action']` is the same read as `github.event.action`."""
        for guard in ("""github['event']['action'] != 'edited'""",
                      """github['event'].action != 'edited'""",
                      """github.event['action'] != 'edited'""",
                      """contains(fromJSON('["edited"]'), github['event']['action']) == false"""):
            with self.subTest(guard=guard):
                self.assertEqual(offending_shapes({"harness.yml": self._bug(guard)}),
                                 [("harness.yml", "security", "reads github.event.action")])
        self.assertTrue(metadata_only("""github['event']['action'] == 'closed'"""))

    def test_trigger_names_in_every_form(self):
        """The event list I3 locks `issue_comment` and `workflow_run` out of `harness.yml` with."""
        self.assertEqual(trigger_names("on: [push, pull_request]\n"), {"push", "pull_request"})
        self.assertEqual(trigger_names("on: push\n"), {"push"})
        self.assertEqual(trigger_names("on:\n  pull_request:\n    types: [opened]\n  issue_comment:\n"),
                         {"pull_request", "issue_comment"})
        # A commented trigger starts nothing, and a key of a block is not a trigger.
        self.assertEqual(trigger_names("on:\n  pull_request:\n    types: [opened]\n  # workflow_run:\n"),
                         {"pull_request"})
        with self.assertRaises(UnreadableTypes):
            trigger_names("on: ${{ env.ON }}\n")
        # Round 5, finding 4: a space before the colon is valid YAML, and the ALLOW-list above must see the event.
        self.assertEqual(trigger_names("on:\n  pull_request:\n    types: [opened]\n  merge_group :\n"),
                         {"pull_request", "merge_group"})
        self.assertEqual(trigger_names("on:\n  pull_request_target :\n    types: [labeled]\n"),
                         {"pull_request_target"})
        # A line at the indent of the event names that this cannot read is refused, never skipped: skipping it
        # would let an unlisted event through the ALLOW-list in silence.
        for unreadable in ("on:\n  pull_request:\n    types: [opened]\n  ? check_suite\n",
                           "on:\n  pull_request:\n    types: [opened]\n  - push\n"):
            with self.subTest(unreadable=unreadable.strip()):
                with self.assertRaises(UnreadableTypes):
                    trigger_names(unreadable)

    def test_a_duplicate_job_key_is_refused(self):
        """Merging two blocks under one key would let the first job's `if:` hide the second's guard."""
        text = ("on:\n  pull_request:\n    types: [opened, edited]\n\njobs:\n"
                "  # docs:\n  #   if: github.event_name == 'pull_request'\n"
                "  #   uses: a/b/.github/workflows/docs-security.yml@v1\n"
                "  docs:\n    if: github.event.action != 'edited'\n"
                "    uses: a/b/.github/workflows/docs-security.yml@v1\n")
        with self.assertRaises(DuplicateJob):
            job_blocks(text)

    def test_every_workflow_in_scope_is_readable(self):
        """No workflow of the harness or of the template may defeat the parser in silence."""
        for name, text in every_workflow().items():
            with self.subTest(workflow=name):
                pull_request_types(text)   # raises UnreadableTypes rather than returning a default
                job_blocks(text)           # raises DuplicateJob rather than merging two blocks


if __name__ == "__main__":
    unittest.main()
