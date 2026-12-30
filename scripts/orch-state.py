#!/usr/bin/env python3
"""Orchestrator State: rewrites ONE comment of the memory issue from the facts (ORCHESTRATION.md §8).

The State is the only thing a resuming session must read; the rest of the memory issue is a log. The comment is the
one whose first line is MARKER; the script creates it on the first run, then rewrites it in place. Sections:
  Rules in force   a pointer: the harness rules, then `docs/DECISIONS.md` and the scope keys of its rows `in force`
                   (never the text of a rule; read with decisions-check.py, vendored next to this script)
  Open PRs         stage and head sha: draft · CI red · waiting for CI · waiting for review · waiting for merge
                   (approved on the head: the latest adversarial verdict is APPROVED and names that sha, parsed
                   by flow-metrics.py's `verdict_matches` and `HEAD_RE`, vendored next to this script, as
                   merge-gate.py and the dashboard do);
                   correction cycles answered so far, of `merge_gate.max_cycles` (flow-metrics.py's `read_cycles`, #325;
                   drafts included; nothing at 0; "not counted" when one PR's cannot be read; the PRs past MAX_ITEMS
                   are counted in the "older" line, without theirs): read it before starting a round;
                   link to the report (a PR comment carrying `<!-- harness:report -->`). The merge gate decides.
  Children         who holds what. Source, and the only one: `/claim <id>` comments on open issues labelled
                   `status: claimed` (replayed: members only, first claim wins, `/release` or `/unclaim` hands it back) and the
                   `Claim: <id>` lines of open PRs. Not known here: whether a session is alive, its link, its last
                   activity (the orchestrator's session tools know).
  Decisions waiting  open issues labelled `status: needs-decision`, age since that label was set
  Status counts    open issues per `status:` label
Carries its write time and the script version. A section with nothing in it says "none recorded"; one that could not
be read stops the write, so nothing stale or partial is published. Size bound: MAX_ITEMS lines per list, MAX_CHARS
for the whole State (fewer lines per list until it fits); the oldest lines are replaced by a link to the full list.
Text from GitHub is written with `@` defused, so the State never mentions a person or a bot.

Leftovers (`--leftovers`, #341): a separate, read-only mode (GETs only: it writes no comment and deletes nothing).
It lists the remote branches whose PR is merged or closed at exactly the branch's head, never the default,
integration or protected branches (`protected_branches` read as by guard-git.py, branch protection, any active rule of
a ruleset), nor the head or base of an open PR (asked again for each branch just before listing it), and reports a live `delete_branch_on_merge` that differs from `.github/repo-settings.json`. At most
MAX_PAGES pages per list and MAX_LEFTOVERS branches. A list it cannot read whole gives a note, never a partial
guess. Off: `.harness/config.json` › `leftovers_check: false`.

Hand edits: the comment carries the SHA-256 of what the script wrote; a comment that no longer matches is not
overwritten (the difference is printed) unless --force.

Usage: orch-state.py [--issue N] [--repo owner/name] [--root .] [--decisions docs/DECISIONS.md] [--print] [--force]
  --issue  memory issue (default: `.harness/config.json` › `orchestration.memory_issue`)
  --print  writes nothing, prints the comment it would write
  --leftovers  prints the leftovers instead of the State; needs no memory issue
Exit codes: 0 written (or printed with --print or --leftovers); 1 refused: the State was edited by hand; 2 not written: no token,
no repository, no memory issue, network or API error (the State is printed so the session can still work; with
--leftovers, a note says what could not be read).
Token: GH_TOKEN (or GITHUB_TOKEN): read issues, pull requests, checks and statuses; write issue comments.
API (REST, 2022-11-28): GET /repos/{o}/{r}/issues, /pulls, /issues/{n}/comments, /issues/{n}/events,
/pulls/{n}/reviews, /commits/{sha}/check-runs, /commits/{sha}/status; POST /issues/{n}/comments, PATCH
/issues/comments/{id} (docs.github.com/en/rest/issues/comments, /rest/issues/events, /rest/pulls,
/rest/checks/runs, /rest/commits/statuses). Standard library only.
"""
import argparse
import datetime
import difflib
import fnmatch
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True   # the modules loaded below must leave no __pycache__ in a project (#341)

VERSION = "1"
API = "https://api.github.com"
MARKER = "<!-- harness:state -->"
REPORT_MARKER = "<!-- harness:report -->"   # same marker as merge-gate.py's report
HASH_RE = re.compile(r"^<!-- harness:state-sha256 ([0-9a-f]{64}) -->$")
PER_PAGE = 100
MAX_PAGES = 50    # a bound, so a misbehaving API cannot loop forever
MAX_ITEMS = 20    # lines per list before the oldest are linked
MAX_CHARS = 6000  # the whole State: about 1.5 k tokens to read when resuming
TITLE_CHARS = 60
MAX_LEFTOVERS = 100   # leftover candidates re-checked (rulesets, open PRs), so listed at most, in one run
PLAIN_REF_RE = re.compile(r"(?!-)[A-Za-z0-9._/@+-]+")   # printable as is: no Markdown or shell meaning
STATUS_PREFIX = "status: "
CLAIMED, NEEDS_DECISION = "status: claimed", "status: needs-decision"
CI_OK = ("success", "neutral", "skipped")
STAGES = ("waiting for merge", "waiting for review", "waiting for CI", "CI red", "draft")
CLAIM_LINE_RE = re.compile(r"^Claim:[ \t]*(\S+)", re.M)


def _load_flow():
    """flow-metrics.py, vendored in the same folder: the single parser of verdict and claim lines."""
    path = pathlib.Path(__file__).resolve().with_name("flow-metrics.py")
    spec = importlib.util.spec_from_file_location("flow_metrics_shared", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


flow = _load_flow()
# The claim commands are read by flow-metrics.py only (#292)
CLAIM_RE, RELEASE_RE, claim_holder = flow.CLAIM_RE, flow.RELEASE_RE, flow.claim_replay


class FetchError(Exception):
    """The API could not be read or written (network, HTTP error, invalid JSON): nothing is written."""


def github(token):
    """HTTP function `http(path, method="GET", payload=None) -> JSON` (the tests inject their own)."""
    def http(path, method="GET", payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "belayline-orch-state"}
        if data is not None:  # urllib would send a form type, which an agent proxy refuses (415)
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(API + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read() or b"null")
        except urllib.error.HTTPError as e:
            raise FetchError(f"{method} {path}: HTTP {e.code} {e.read().decode(errors='replace')[:300]}") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise FetchError(f"{method} {path}: {e}") from None
    return http


def paged(http, path, key=None):
    """Every item of a paginated list (`per_page` already in `path`); `key` for an object such as check runs."""
    items = []
    for page in range(1, MAX_PAGES + 1):
        batch = http(f"{path}&page={page}")
        if key is not None:
            batch = batch.get(key) if isinstance(batch, dict) else None
        if not isinstance(batch, list):
            raise FetchError(f"GET {path}: a list was expected")
        items += batch
        if len(batch) < PER_PAGE:
            break
    return items


def _labels(item):
    return [lb["name"] if isinstance(lb, dict) else lb for lb in item.get("labels", [])]


def ci_state(runs, combined):
    """green, red, pending or none, from the check runs and the combined commit status of one sha. Only the runs that
    decide are judged, as by the merge gate: a run superseded by a later run of the same check is not (#249, #280)."""
    red = pending = False
    for r in flow.latest_runs(runs):
        if r.get("status") != "completed":
            pending = True
        elif r.get("conclusion") not in CI_OK:
            red = True
    statuses = (combined or {}).get("statuses") or []
    if statuses:   # with no status at all, the combined state is "pending": not a signal
        state = combined.get("state")
        red = red or state in ("failure", "error")
        pending = pending or state == "pending"
    return "red" if red else "pending" if pending else "green" if runs or statuses else "none"


def approved_on(head, reviews, comments):
    """True when the latest adversarial verdict (reviews and comments, by time) is APPROVED and names `head`.

    Same parsing as merge-gate.py's approval line: verdict lines through flow.verdict_matches, the sha through
    flow.HEAD_RE; a GitHub approval without a harness verdict line does not count. Unlike the gate, the author's
    permission is not read and a short sha is not resolved (no API call): the stage is a hint, the merge gate decides.
    """
    items = [(r.get("body") or "", r["submitted_at"], r.get("state") == "DISMISSED") for r in reviews if r.get("submitted_at")]
    items += [(c.get("body") or "", c.get("created_at") or "", False) for c in comments]
    verdicts = []
    for body, at, dismissed in items:
        for m in flow.verdict_matches(body):
            if m.group(1) == "Adversarial":
                named = flow.HEAD_RE.search(m.string[m.end():])
                verdict = "DISMISSED" if dismissed and m.group(2) == "APPROVED" else m.group(2)
                verdicts.append((at, verdict, named.group(1).lower() if named else None))
    if not verdicts:
        return False
    _, verdict, named = sorted(verdicts, key=lambda v: v[0])[-1]
    return verdict == "APPROVED" and bool(named) and head.lower().startswith(named)


def pull_cycles(repo, http, p, have=None):
    """Correction cycles of an open PR (#325), counted as by the merge gate; None when they cannot be: what is written on
    one PR, or its answers, never stops the State of the others."""
    try:
        if have:
            have = (paged(http, f"/repos/{repo}/pulls/{p['number']}/commits?per_page={PER_PAGE}"), *have)
        found = flow.read_cycles(http, lambda path: paged(http, path), repo, p, have)
        return None if found["unread"] else found["count"]   # a pull request it replaces not read: a partial count
    except Exception:
        return None


def pull_facts(repo, http, p, bound=flow.MAX_CYCLES):
    head = (p.get("head") or {}).get("sha") or ""
    fact = {"number": p["number"], "title": p.get("title", ""), "url": p.get("html_url", ""), "head": head,
            "created": p.get("created_at") or "", "ci": None, "report": None, "cycles": 0, "bound": bound,
            "claims": CLAIM_LINE_RE.findall((p.get("body") or "").replace("\r", ""))}
    if p.get("draft"):
        fact["stage"] = "draft"
        fact["cycles"] = pull_cycles(repo, http, p) if bound else 0   # adversarial rounds run on the draft
        return fact
    runs = paged(http, f"/repos/{repo}/commits/{head}/check-runs?per_page={PER_PAGE}", key="check_runs")
    combined = http(f"/repos/{repo}/commits/{head}/status")
    reviews = paged(http, f"/repos/{repo}/pulls/{p['number']}/reviews?per_page={PER_PAGE}")
    comments = paged(http, f"/repos/{repo}/issues/{p['number']}/comments?per_page={PER_PAGE}")
    if bound:
        fact["cycles"] = pull_cycles(repo, http, p, (reviews, comments))
    reports = [c for c in comments if REPORT_MARKER in (c.get("body") or "")]
    fact["report"] = reports[-1].get("html_url") if reports else None
    fact["ci"] = ci_state(runs, combined if isinstance(combined, dict) else {})
    if fact["ci"] == "red":
        fact["stage"] = "CI red"
    elif fact["ci"] == "pending":
        fact["stage"] = "waiting for CI"
    elif approved_on(head, reviews, comments):
        fact["stage"] = "waiting for merge"
    else:
        fact["stage"] = "waiting for review"
    return fact


def collect(repo, http, bound=flow.MAX_CYCLES):
    """The facts of the State, read from GitHub. Raises FetchError."""
    issues = [i for i in paged(http, f"/repos/{repo}/issues?state=open&per_page={PER_PAGE}")
              if "pull_request" not in i]
    pulls = paged(http, f"/repos/{repo}/pulls?state=open&per_page={PER_PAGE}")
    # The State lists the newest MAX_ITEMS: the cycles of the others are not read (a few requests per pull request)
    listed = set(sorted((p["number"] for p in pulls), reverse=True)[:MAX_ITEMS])
    pulls = [pull_facts(repo, http, p, bound if p["number"] in listed else 0) for p in pulls]

    holders = {}
    for issue in issues:
        if CLAIMED not in _labels(issue):
            continue
        held = claim_holder(paged(http, f"/repos/{repo}/issues/{issue['number']}/comments?per_page={PER_PAGE}"))
        if held:
            h = holders.setdefault(held[0], {"id": held[0], "issues": [], "pulls": [], "latest": ""})
            h["issues"].append((issue["number"], issue.get("title", ""), held[1]))
            h["latest"] = max(h["latest"], held[1])
    for p in pulls:
        for cid in p["claims"]:
            h = holders.setdefault(cid, {"id": cid, "issues": [], "pulls": [], "latest": ""})
            h["pulls"].append(p)
            h["latest"] = max(h["latest"], p["created"])

    waiting = []
    for issue in issues:
        if NEEDS_DECISION not in _labels(issue):
            continue
        events = paged(http, f"/repos/{repo}/issues/{issue['number']}/events?per_page={PER_PAGE}")
        set_at = [e.get("created_at") or "" for e in events
                  if e.get("event") == "labeled" and (e.get("label") or {}).get("name") == NEEDS_DECISION]
        waiting.append({"number": issue["number"], "title": issue.get("title", ""), "url": issue.get("html_url", ""),
                        "since": set_at[-1] if set_at else issue.get("created_at") or ""})

    counts = {}
    for issue in issues:
        statuses = [lb for lb in _labels(issue) if lb.startswith(STATUS_PREFIX)] or ["no status"]
        for s in statuses:
            counts[s] = counts.get(s, 0) + 1
    return {"pulls": pulls, "holders": list(holders.values()), "waiting": waiting, "counts": counts}


def rules_in_force(path):
    """(scope keys in force, None) / (None, "absent") / (None, reason) for the decisions file."""
    if not path.is_file():
        return None, "absent"
    module = pathlib.Path(__file__).resolve().with_name("decisions-check.py")
    try:
        spec = importlib.util.spec_from_file_location("decisions_check_shared", module)
        dc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dc)
        rows = dc.table_rows(path.read_text(encoding="utf-8"))
    except (OSError, ImportError, SyntaxError, AttributeError) as e:
        return None, f"unreadable ({e.__class__.__name__}: needs decisions-check.py next to this script)"
    keys = []
    for _, cells in rows:
        if len(cells) >= 5 and cells[4].strip().lower() == "in force" and cells[1] and cells[1] not in keys:
            keys.append(cells[1])
    return keys, None


# ---------------------------------------------------------------- leftovers (read-only)

def _whole(http, path):
    """Every item of a list, or FetchError: a list cut at MAX_PAGES must not pass for a whole one."""
    items = paged(http, path)
    if len(items) >= MAX_PAGES * PER_PAGE:
        raise FetchError(f"GET {path}: too many items to read ({len(items)} or more)")
    return items


def _ref(name):
    """A branch name in a code span; an unusual one is percent-encoded, so it injects neither Markdown nor shell."""
    if PLAIN_REF_RE.fullmatch(name):
        return f"`{name}`"
    encoded = urllib.parse.quote(name, safe="/")
    if encoded.startswith("-"):
        encoded = "%2D" + encoded[1:]
    return f"`{encoded}` (unusual name, percent-encoded)"


def _protected_patterns(config):
    """`protected_branches` by guard-git.py's own rule (an empty or malformed list: its defaults); the names written in
    a malformed list are kept too. guard-git.py: ../hooks/ when vendored, ../plugins/harness/scripts/ in the harness."""
    here = pathlib.Path(__file__).resolve().parent
    paths = (here.parent / "hooks" / "guard-git.py", here.parent / "plugins" / "harness" / "scripts" / "guard-git.py")
    try:
        spec = importlib.util.spec_from_file_location("guard_git_shared", next(p for p in paths if p.is_file()))
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        value = config.get("protected_branches")
        patterns = guard._string_list(value, guard.DEFAULT_PROTECTED)
    except (StopIteration, OSError, ImportError, SyntaxError, AttributeError) as e:
        raise FetchError(f"protected branches unknown: guard-git.py not loaded ({e.__class__.__name__})") from None
    return patterns + [x for x in value if isinstance(x, str)] if isinstance(value, list) else patterns


def _left_out_because(repo, http, name, upstreams=()):
    """Why a candidate is not listed, or None. Asked just before listing it: an open PR can slip between two pages of
    the whole list. Anything unreadable leaves the branch out."""
    unread = "its rulesets or pull requests could not be read"
    owner = repo.split("/")[0]
    asked = [(repo, "head", f"{owner}:{name}"), (repo, "base", name)]
    if upstreams is None:
        return "this fork's parent or root repository is not said, so its open pull requests cannot be checked"
    # a fork's branch can be the head of a pull request in the parent or root repository (#348)
    asked += [(up, "head", f"{owner}:{name}") for up in upstreams]
    try:
        for where, side, value in asked:
            query = f"state=open&{side}={urllib.parse.quote(value, safe='')}&per_page={PER_PAGE}"
            opened = http(f"/repos/{where}/pulls?{query}")
            if not isinstance(opened, list):
                return unread
            if opened:
                return "an open pull request uses it"
    except FetchError:
        return unread
    try:
        rules = http(f"/repos/{repo}/rules/branches/{urllib.parse.quote(name, safe='/')}?per_page={PER_PAGE}")
    except FetchError as e:
        return None if "Upgrade to GitHub" in str(e) else unread   # a plan without rulesets has none to apply
    if not isinstance(rules, list):
        return unread
    return "a ruleset applies" if rules else None


def _merged_into(p):
    """The base a merged PR went into ("unknown" if not said), None for a PR not merged."""
    return ((p.get("base") or {}).get("ref") or "unknown") if p.get("merged_at") else None


def branch_leftovers(repo, http, default, config, upstreams=()):
    """Lines of the branch part: the leftovers, then what was left out or only counted. Raises FetchError."""
    base = f"/repos/{repo}"
    branches = _whole(http, f"{base}/branches?per_page={PER_PAGE}")
    # Closed before open: a PR reopened while the lists are read is then seen as open
    closed = paged(http, f"{base}/pulls?state=closed&per_page={PER_PAGE}")
    opened = _whole(http, f"{base}/pulls?state=open&per_page={PER_PAGE}")

    def own(p):
        head_repo = (p.get("head") or {}).get("repo") or {}
        return (head_repo.get("full_name") or "").lower() == repo.lower()

    kept = {default, config.get("integration_branch")} | {(p.get("base") or {}).get("ref") for p in opened}
    kept |= {p["head"]["ref"] for p in opened if own(p)}
    patterns = _protected_patterns(config)
    integration = config.get("integration_branch") or default
    heads = {}
    for p in closed:
        if own(p):
            heads.setdefault(p["head"]["ref"], []).append(p)

    found, orphans = [], 0
    for b in branches:
        name, head = b["name"], b["commit"]["sha"]
        if name in kept or b.get("protected") or any(fnmatch.fnmatchcase(name, x) for x in patterns):
            continue
        orphans += name not in heads   # a branch of an open PR is already kept
        same = [p for p in heads.get(name, []) if p["head"]["sha"] == head]   # another sha: reused since
        if same:
            last = max(same, key=lambda p: (_merged_into(p) == integration, bool(p.get("merged_at")), p["number"]))
            state, into = "closed without merge", _merged_into(last)
            if into is not None:
                state = "merged" if into == integration else f"merged into {_ref(into)}"
            found.append((last["number"], name, head, state))

    lines, left = [], {}
    for number, name, head, state in sorted(found)[:MAX_LEFTOVERS]:
        why = _left_out_because(repo, http, name, upstreams)
        if why:
            left[why] = left.get(why, 0) + 1
        else:
            lines.append(f"- {_ref(name)} `{head[:7]}` PR #{number} {state}")

    listed, unchecked, cut = bool(lines), len(found) - MAX_LEFTOVERS, len(closed) >= MAX_PAGES * PER_PAGE
    if listed:
        lines += ["", "Delete only your own branches, unless the operator asked for all of them. Before deleting one, "
                      "check that its head is still that sha and that no open PR uses it; a PR closed without a merge only when superseded or "
                      "abandoned on record (ORCHESTRATION.md §5)."]
    else:
        partial = left or unchecked > 0 or cut
        lines = ["No branch confirmed as leftover (see below)." if partial else "No leftover branch found."]
    lines += [f"{n} branch{'es' if n > 1 else ''} left out: {why}." for why, n in sorted(left.items())]
    if unchecked > 0:
        again = ": run again after deleting these" if listed else ""
        lines.append(f"… and {unchecked} more, not checked (at most {MAX_LEFTOVERS} a run){again}.")
    if cut:
        lines.append("Closed pull requests: too many to read all, so older leftovers may be missing.")
    elif orphans:
        lines.append(f"For information: {orphans} branch{'es' if orphans > 1 else ''} without a pull request.")
    return lines


def leftovers(repo, http, root):
    """(exit code, text) of `--leftovers`. GETs only."""
    title = ["## Leftovers (read-only: nothing is deleted)", ""]
    path, config, broken = root / ".harness" / "config.json", {}, None
    if path.is_file():
        try:
            config = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(config, dict):
                raise ValueError("not an object")
        except (OSError, ValueError) as e:
            config, broken = {}, f"unreadable {path}: {e}"
    if config.get("leftovers_check") is False:
        return 0, "Leftovers check off (`leftovers_check: false` in .harness/config.json)."
    if http is None:
        return 2, "\n".join(title + ["Not checked: no token (GH_TOKEN or GITHUB_TOKEN) or no repository (--repo)."])
    try:
        info = http(f"/repos/{repo}")
        repo, default = info["full_name"], info["default_branch"]
    except (FetchError, KeyError, TypeError) as e:
        return 2, "\n".join(title + [f"Not checked: the repository cannot be read ({_text(e, 300)})."])

    code, lines = 0, []
    try:
        if broken:
            raise FetchError(broken)
        upstreams = []   # of a fork: its parent, and the root of the network when that is another one
        if info.get("fork"):
            parent, root_repo = ((info.get(k) or {}).get("full_name") for k in ("parent", "source"))
            upstreams = list(dict.fromkeys(x for x in (parent, root_repo) if x)) if parent and root_repo else None
        lines = branch_leftovers(repo, http, default, config, upstreams)
    except (FetchError, KeyError, TypeError, AttributeError) as e:
        code, lines = 2, [f"Branches not listed: {_text(e, 300)}"]

    name = ".github/repo-settings.json"
    declared_file = root / name
    if declared_file.is_file():
        try:
            declared = (json.loads(declared_file.read_text(encoding="utf-8")).get("repository") or {}).get(
                "delete_branch_on_merge")
        except (OSError, ValueError, AttributeError) as e:
            declared = None
            lines += ["", f"Setting not compared: unreadable {name} ({e.__class__.__name__})."]
        live = info.get("delete_branch_on_merge")
        if isinstance(declared, bool) and not isinstance(live, bool):
            lines += ["", "Setting not compared: the live `delete_branch_on_merge` is not readable with this token."]
        elif isinstance(declared, bool) and live != declared:
            lines += ["", f"Setting differs: `delete_branch_on_merge` is `{json.dumps(live)}` live, "
                          f"`{json.dumps(declared)}` in `{name}` (ADOPTION.md §Repository settings)."]
    return code, "\n".join(title + lines)


# ---------------------------------------------------------------- rendering

def _text(value, limit=None):
    """One line, `@` defused (no mention of a person or a bot), cut to `limit` characters."""
    text = " ".join(str(value).split())
    if limit and len(text) > limit:
        text = text[:limit - 1] + "…"
    return text.replace("@", "@\u200b")  # zero-width space: GitHub sees no mention


def _days(since, now):
    try:
        then = datetime.datetime.fromisoformat(since.replace("Z", "+00:00"))
    except ValueError:
        return "since an unknown date"
    days = (now - then).days
    return "less than a day" if days < 1 else f"{days} day" + ("s" if days != 1 else "")


def _bounded(lines, cap, link, what, lost=""):
    """The newest `cap` lines (lines are newest first), the older ones replaced by one link that says what is `lost`."""
    if not lines:
        return ["none recorded"]
    shown = lines[:cap]
    if len(lines) > len(shown):
        shown.append(f"- … and {len(lines) - len(shown)} older{lost}: [{what}]({link})")
    return shown


def _pull_line(p):
    parts = [p["stage"], f"head `{p['head'][:7]}`"]
    if p["ci"] and p["ci"] != "red":
        parts.append(f"CI {p['ci']}")
    if p["stage"] == "waiting for merge":
        parts.append("approved on head")
    if p["cycles"] is None:
        parts.append("correction cycles not counted")
    elif p["cycles"]:
        n, bound = p["cycles"], p["bound"]
        parts.append(f"cycle {n} of {bound}" + (": the next one needs the operator's go" if n == bound else "") if n <= bound
                     else f"cycle {n}, past the bound of {bound}: each one needs the operator's go")
    if p["report"]:
        parts.append(f"[report]({p['report']})")
    return f"- #{p['number']} [{_text(p['title'], TITLE_CHARS)}]({p['url']}) — " + " · ".join(parts)


def _holder_line(h):
    held = [f"#{n} {_text(t, TITLE_CHARS)} (since {since[:10]})" for n, t, since in h["issues"]]
    line = f"- `{_text(h['id'])}`" + (" holds " + ", ".join(held) if held else "")
    for p in h["pulls"]:
        line += f" · PR #{p['number']} {p['stage']}"
    return line


def _render(repo, rules, facts, reason, now, cap, decisions_name):
    web = f"https://github.com/{repo}" if repo else ""
    out = [
        "## State", "",
        f"_Written {now.strftime('%Y-%m-%d %H:%M')} UTC by orch-state.py {VERSION}. The only comment to read when "
        "resuming; rewritten by the script, hand edits are refused. The rest of this thread is a log._", "",
        "### Rules in force", "",
    ]
    keys, problem = rules
    where = f"[`{decisions_name}`]({web}/blob/HEAD/{decisions_name})" if web else f"`{decisions_name}`"
    if problem == "absent":
        decisions = f"no `{decisions_name}` (no standing decision recorded)"
    elif problem:
        decisions = f"{where}: {problem}"
    else:
        decisions = f"{where}, in force: " + (", ".join(f"`{_text(k)}`" for k in keys) or "none recorded")
    out += ["Harness rules: `.harness/docs/ESSENTIALS.md`, then the project's `AGENTS.md` / `CLAUDE.md`. "
            f"Operator decisions: {decisions}.", ""]

    def section(title, lines):
        out.extend([f"### {title}", "", *lines, ""])

    if facts is None:
        missing = [f"unavailable: {_text(reason)}"]
        for title in ("Open PRs", "Children (claims)", "Decisions waiting for the operator",
                      "Status counts (open issues)"):
            section(title, missing)
        return "\n".join(out)

    newest = sorted(facts["pulls"], key=lambda p: -p["number"])
    shown = sorted(newest[:cap], key=lambda p: (STAGES.index(p["stage"]), -p["number"]))
    pull_lines = [_pull_line(p) for p in shown] + [_pull_line(p) for p in newest[cap:]]
    section("Open PRs", _bounded(pull_lines, cap, f"{web}/pulls?q=is%3Apr+is%3Aopen", "open PRs",
                                  ", their correction cycles not shown"))

    holders = sorted(facts["holders"], key=lambda h: h["latest"], reverse=True)
    lines = _bounded([_holder_line(h) for h in holders], cap,
                     f"{web}/issues?q=is%3Aopen+label%3A%22status%3A+claimed%22", "claimed issues")
    section("Children (claims)", lines + ["", "_From `/claim` comments on open `status: claimed` issues and `Claim:` "
                                          "lines of open PRs; whether a session is alive is not known here._"])

    waiting = sorted(facts["waiting"], key=lambda w: w["since"], reverse=True)
    section("Decisions waiting for the operator", _bounded(
        [f"- #{w['number']} [{_text(w['title'], TITLE_CHARS)}]({w['url']}) — waiting {_days(w['since'], now)}"
         for w in waiting], cap, f"{web}/issues?q=is%3Aopen+label%3A%22status%3A+needs-decision%22",
        "needs-decision issues"))

    counts = facts["counts"]
    names = sorted(k for k in counts if k != "no status") + (["no status"] if "no status" in counts else [])
    section("Status counts (open issues)",
            [" · ".join((f"`{_text(k)}` " if k != "no status" else "no status ") + str(counts[k]) for k in names)
             or "none recorded"])
    return "\n".join(out)


def render(repo, rules, facts, reason, now, decisions_name="docs/DECISIONS.md"):
    """The State's Markdown, at most MAX_CHARS: fewer lines per list until it fits."""
    text = ""
    for cap in (MAX_ITEMS, 10, 5, 2, 0):
        text = _render(repo, rules, facts, reason, now, cap, decisions_name)
        if len(text) <= MAX_CHARS:
            return text
    return text[:MAX_CHARS - 40] + "\n\n_… cut at the size limit._"


# ---------------------------------------------------------------- the comment

def _norm(text):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").strip().split("\n")
    return "\n".join(line.rstrip() for line in lines)


def _digest(content):
    return hashlib.sha256(_norm(content).encode("utf-8")).hexdigest()


def comment_body(content):
    """The comment as written: marker, hash of the content, content."""
    return f"{MARKER}\n<!-- harness:state-sha256 {_digest(content)} -->\n{_norm(content)}\n"


def split_body(body):
    """(stored hash or None, content) of a State comment."""
    lines = _norm(body).split("\n")
    if len(lines) > 1:
        m = HASH_RE.match(lines[1].strip())
        if m:
            return m.group(1), "\n".join(lines[2:])
    return None, "\n".join(lines[1:])


def hand_edited(body):
    stored, content = split_body(body)
    return stored is None or stored != _digest(content)


def find_state(comments):
    return next((c for c in comments if (c.get("body") or "").lstrip().startswith(MARKER)), None)


def run(argv=None, http=None, env=None, out=sys.stdout, now=None):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--issue", type=int, help="memory issue (default: .harness/config.json › orchestration.memory_issue)")
    ap.add_argument("--repo", default=env.get("GITHUB_REPOSITORY"))
    ap.add_argument("--root", default=".", help="repository checkout (default: current folder)")
    ap.add_argument("--decisions", default="docs/DECISIONS.md", help="decisions file, relative to the root")
    ap.add_argument("--print", action="store_true", help="write nothing, print the comment")
    ap.add_argument("--force", action="store_true", help="overwrite a State edited by hand")
    ap.add_argument("--leftovers", action="store_true", help="read-only: list leftover branches, write nothing")
    a = ap.parse_args(argv)
    now = now or datetime.datetime.now(datetime.timezone.utc)
    root = pathlib.Path(a.root)

    def say(line):
        print(line, file=out)

    if a.leftovers:
        token = env.get("GH_TOKEN") or env.get("GITHUB_TOKEN")
        code, text = leftovers(a.repo, (http or github(token)) if token and a.repo else None, root)
        say(text)
        return code

    reason, issue, bound = None, a.issue, flow.MAX_CYCLES
    config = root / ".harness" / "config.json"
    if config.is_file():
        try:
            data = json.loads(config.read_text(encoding="utf-8"))
            if issue is None:
                issue = (data.get("orchestration") or {}).get("memory_issue")
        except (OSError, ValueError, AttributeError) as e:
            data = {}
            reason = f"unreadable {config}: {e}" if a.issue is None else None
        try:
            bound = flow.cycle_bound(data.get("merge_gate") or {})
        except (ValueError, AttributeError):
            pass   # the default bound; the merge gate reports the bad value
    token = env.get("GH_TOKEN") or env.get("GITHUB_TOKEN")
    facts = None
    if not token:
        reason = reason or "no token (GH_TOKEN or GITHUB_TOKEN)"
    elif not a.repo:
        reason = reason or "no repository (--repo owner/name or GITHUB_REPOSITORY)"
    else:
        try:
            facts = collect(a.repo, http or github(token), bound)
        except FetchError as e:
            reason = reason or str(e)
    content = render(a.repo, rules_in_force(root / a.decisions), facts, reason, now, a.decisions)
    body = comment_body(content)
    if reason is None and not a.print and not isinstance(issue, int):
        reason = "no memory issue (--issue N or .harness/config.json › orchestration.memory_issue)"
    if reason:
        out.write(body)
        say(f"✘ State not written: {reason}")
        return 2
    if a.print:
        out.write(body)
        return 0

    http = http or github(token)
    try:
        existing = find_state(paged(http, f"/repos/{a.repo}/issues/{issue}/comments?per_page={PER_PAGE}"))
        if existing and hand_edited(existing.get("body") or "") and not a.force:
            _, current = split_body(existing.get("body") or "")
            say(f"✘ State not written: comment {existing.get('html_url') or existing.get('id')} was edited by hand "
                "since the script wrote it. Move what matters to an issue or docs/DECISIONS.md, then rerun with "
                "--force. Difference (edited → generated):")
            out.writelines(difflib.unified_diff(current.splitlines(True), _norm(content).splitlines(True),
                                                "edited", "generated"))
            out.write("\n")
            return 1
        if existing:
            written = http(f"/repos/{a.repo}/issues/comments/{existing['id']}", "PATCH", {"body": body})
        else:
            written = http(f"/repos/{a.repo}/issues/{issue}/comments", "POST", {"body": body})
    except FetchError as e:
        out.write(body)
        say(f"✘ State not written: {e}")
        return 2
    say(f"🟢 State written: {(written or {}).get('html_url') or f'issue #{issue}'} ({len(body)} characters)")
    return 0


if __name__ == "__main__":
    sys.exit(run())
