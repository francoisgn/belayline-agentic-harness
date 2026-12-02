# Contributing to Belayline

The harness is a toolbox, not a doctrine: each building block must be possible to keep, replace or switch off.
A contribution that adds a rule also says how to disable it.

## In short

1. **An issue first**, with its intent: the failure observed in a real project, what the building block changes, how
   we will know it is done. A lesson born in your project: "Lesson" form.
2. **A branch** from an up-to-date `master`; atomic commits, in English, in the style of `git log`.
3. **Local checks**: `scripts/local-check.sh` runs the steps of `ci.yml` (`--quick`: only those whose files
   changed). It ends with OK, FAILED or INCOMPLETE (a tool is missing: install it, or say in the PR which steps did
   not run); a test fails if the script and `ci.yml` drift apart, so a CI step changes in both.
4. **A draft PR**, then "Ready for review" when everything is done and reviewed by a model other than the author.
   Nothing runs in CI on a draft. The body carries a `Docs:` line: the doc files the change makes untrue, or
   `Docs: none (<reason>)` (`docs/CONVENTIONS.md` §Ledger).

## Working in a fork

Changed Belayline in your fork? Open a **Fork change** issue here with the intent, the change and the failure it
answers, even if you do not plan a PR: it is triaged here and may come back upstream. Coding agents in a fork do it
for you, with your OK: see [AGENTS.md](AGENTS.md) › Working in a fork.
Maintainers triage them from `is:issue is:open "Fork change:" in:title`, labelled as `/feedback-triage` does
(an issue opened with `gh` by someone without rights here gets `status: needs-triage` from `issue-hygiene.yml`).

## What a PR keeps true

| You touch | Update in the same PR |
|---|---|
| A skill, an agent | `name` = folder or file, `description`; the count and the table in the README; `templates/CLAUDE.md.block` |
| A vendored file | `harness.manifest`; a test in `scripts/tests/test-harness-sync.sh` if the mode is new |
| A script | Standard library only; a test `scripts/tests/test_*.py` seen failing without the change |
| A diagram | `docs/diagrams/<name>.json`, then `scripts/diagrams/render.py`; commit `.json`, `.svg`, `.excalidraw` |
| A label | `templates/.github/labels.json` (unique name, axis); `docs/METHODOLOGY.md` |
| A rule loaded in every session | `docs/ESSENTIALS.md`; keep it short |
| A behaviour visible to a project | A fragment `changelog.d/<issue>-<slug>.md` (one CHANGELOG bullet with its "Action" line; never `CHANGELOG.md` itself, [changelog.d/README.md](changelog.d/README.md)), folded at release; `VERSION` and `plugin.json` already carry the next `X.Y.Z-dev` (the first change after a release sets it; CI fails otherwise, [BRANCHING-RELEASE](docs/BRANCHING-RELEASE.md)) |

## Size limits

`scripts/check-framework.py` fails on a file that grows without limit, because every loaded line costs context. Body
size in characters, after the frontmatter (constants at the top of the script, with the reason for each value):

| File | Limit | Why |
|---|---|---|
| `SKILL.md` | 5000 | Largest skill today is 4.2 kB, plus about 20 % |
| Agent file | 5500 | Largest agent today is 4.4 kB (compliance agents have six mandatory sections), plus about 25 % |
| `docs/ESSENTIALS.md` | 5600 | Tighter: loaded in every session; 5.2 kB today, plus about 7 % |

The report names the file, its size and the limit; nothing is truncated. Shorten the file; a file that legitimately
needs more is listed in `SIZE_EXCEPTIONS` with its reason, the global limit is not raised. The same check fails when a
skill or agent links a `.harness/docs/` or `${CLAUDE_PLUGIN_ROOT}/docs/` file that does not exist, or when the counts
in the README or the skill list of `templates/CLAUDE.md.block` differ from `plugins/harness/`.

A skill or agent `description` is capped at 350 characters, on one line (longest today 325, plus about 8 %), because
every description loads in every session of an adopted project: state the trigger, drop the rest. No exception list
applies to it.

## What does not go in

- A rule with no observed failure behind it, or one that cannot be switched off.
- A dependency (Python package, third-party action not pinned by SHA, mandatory third-party account).
- The name of a person, a client or a private project; a secret, even a fake but plausible one.

## Conduct

Everyone, and every agent run here, follows the [code of conduct](CODE_OF_CONDUCT.md).

## Reporting a vulnerability

Never in a public issue: use the **Security** tab › *Report a vulnerability* of the repository.
