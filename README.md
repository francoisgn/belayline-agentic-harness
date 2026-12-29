<p align="center">
  <img src="docs/assets/banner.png" width="100%" alt="Belayline, &quot;Keep coding agents on track&quot;: a compass whose needle holds its heading while a dashed agent trajectory crosses its rings from one waypoint to the next; intent, TDD, review, merge">
</p>

<h1 align="center">Belayline</h1>

<p align="center">
  <strong>The open harness for agentic development: one method, guardrails and checks for any GitHub repository, any coding agent (Claude Code, Codex, Cursor, Gemini CLI, Copilot, Aider…) and any team.</strong><br>
  <sub>intent and TDD · issues → lots → PRs · adversarial reviews · pluggable compliance · stewards · FinOps and a flow dashboard</sub>
</p>

<p align="center"><sub>license <a href="LICENSE">MIT</a></sub></p>

<p align="center">
  <a href="https://github.com/francoisgn/belayline-agentic-harness/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/francoisgn/belayline-agentic-harness/actions/workflows/ci.yml/badge.svg"></a>
  <a href="scripts/"><img alt="Python 3, standard library only" src="https://img.shields.io/badge/Python-3_stdlib-3776AB?logo=python&logoColor=white"></a>
  <a href=".github/workflows/ci.yml"><img alt="Bash, ShellCheck in CI" src="https://img.shields.io/badge/Bash-ShellCheck-4EAA25?logo=gnubash&logoColor=white"></a>
  <a href=".github/workflows/"><img alt="GitHub Actions, reusable workflows" src="https://img.shields.io/badge/GitHub_Actions-reusable_workflows-2088FF?logo=githubactions&logoColor=white"></a>
  <a href=".claude-plugin/marketplace.json"><img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude_Code-plugin-D97757?logo=claude&logoColor=white"></a>
  <a href="templates/AGENTS.md.block"><img alt="AGENTS.md, any agent" src="https://img.shields.io/badge/AGENTS.md-any_agent-111111"></a>
  <a href="docs/diagrams/"><img alt="Excalidraw diagrams" src="https://img.shields.io/badge/Excalidraw-diagrams-6965DB?logo=excalidraw&logoColor=white"></a>
</p>

**TL;DR**: agents write fast, but without a harness they drift (lost context, review loops, CI that burns minutes,
uneven quality). The harness gives every project **the same method, the same guardrails, the same lessons and the
same checks**, fetched at a given version and updated by PR. The context lives in the repository, not in the agent.
The operator talks to a single orchestrator, which delegates the sizeable tasks to the right model tier and has
every change reviewed by another model. Each building block can be kept, replaced or extended.

![The mechanisms: the operator talks to one orchestrator, which delegates to lot agents, stewards and reviewers that read and write the repository; ready PRs go to CI and code review, a dashboard reads both and reports drift back, the versioned harness enters by a sync PR, under bounded guardrails](docs/diagrams/mechanisms.svg)

## What it changes, concretely

| Without a harness | With it |
|---|---|
| The agent guesses the intent | Each issue carries a user story, error behaviours and a definition of done (`/intent`) |
| Tests written afterwards, sometimes green without the change | TDD: test seen red, then green; proven in the PR |
| The author reviews their own work | Adversarial review by another model, verdicts recorded on the PR |
| One push per idea, one expensive CI run per push | Frequent pushes on a draft without the expensive CI, full CI on the switch to "Ready", one commit per review cycle, loops counted: the merge gate warns past 3 correction cycles without the operator's go, the dashboard past 6 tested pushes |
| Compliance forgotten or manual | Reviewers for GDPR, AI Act, NIS2, ISO 27001, SOC 2, TISAX, PCI, HDS, or your own, run only when the diff concerns them |
| A stale README, with no diagram and no progress | README maintained at the end of each lot: badges, Excalidraw diagram, lot table, checked in CI (`/readme-update`) |
| "Where are we?" | Daily dashboard: milestones, bottlenecks, stalled work, loops, **ratio of PRs with a problem**, cost |
| The same mistakes from one project to the next | 86 sourced lessons, extended through "Lesson" issues |

## How it works

### The cycle of a change

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="communication/diagrams/functional-dark.svg">
  <img src="communication/diagrams/functional.svg" width="100%" alt="How an idea reaches a safe merge, top to bottom: operator, issue, lot agent, test first on a draft PR, adversarial reviewer, ready PR with CI and code review, merge gate, merge, flow dashboard read by the operator; at four steps a red box says what stops the change, and the reviewer sends findings back to the lot">
</picture>

In text, the same steps; a gap is settled at the step where it appears:

| Step | What happens | What can stop it |
|---|---|---|
| 1. Operator | brings an idea, a bug or a lesson | |
| 2. Issue (`/intent`) | user story, error behaviours, acceptance criteria, test plan, definition of done; labels, duplicates | a product decision is missing: `status: needs-decision`, no coding |
| 3. Lot agent (`/lot-start`) | `/claim` on the issue, then its own branch | the issue is claimed by another or blocked: the agent stops |
| 4. Test first | red test, code, green; pushed often to a draft PR, where the costly CI does not run | a test green without the change is refused; the `guard-git` hook refuses a push to a protected branch, a force-push and `--no-verify` |
| 5. Adversarial reviewer | self-review against LESSONS, then another model than the author's, verdict on the PR; compliance reviewers if enabled | changes requested: back to the lot, one commit per round, at most 3 rounds, a clean round ends it |
| 6. Ready PR | the project's tests and security scans, PR hygiene, review of the diff | CI or review loop: stop, diagnose, reassign |
| 7. Merge gate (`merge-gate.py`) | says "may merge", or what is missing | red CI, stale approval, open thread: the agent does not merge |
| 8. Merge | by the project's policy; the issue closes | |
| 9. Flow dashboard | stalls, loops, problem PRs, effort, cost; read by the operator, who decides what to change next | |

### What it is made of

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="communication/diagrams/architecture-dark.svg">
  <img src="communication/diagrams/architecture.svg" width="100%" alt="What Belayline is made of: docs, plugin, scripts and templates go through harness-sync.sh into a project that adopts it, as .harness, .claude, a block in CLAUDE.md and AGENTS.md, and seeded files; that project's workflows call the reusable workflows of this repository, pinned to a commit; a coding agent follows the rules, the workflows act on GitHub and, optionally, on the Claude API">
</picture>

In text:

| Part of this repository | Becomes, in a project that adopts it |
|---|---|
| `docs/`: rules, guides, decisions, lessons | `.harness/docs/` |
| `plugins/harness/`: skills, agents, hooks | `.claude/skills/`, `.claude/agents/`, `.harness/hooks/` (or installed as a Claude Code plugin) |
| `scripts/`: merge gate, checks, dashboard | `.harness/scripts/` |
| `templates/`: blocks, labels, forms, config, workflows | one managed block in `CLAUDE.md` and `AGENTS.md`, hook settings in `.claude/settings.json`, the labels in `.harness/`; the rest is created once, then the project's own |
| `.github/workflows/`: reusable workflows | called by the project's `harness.yml` and `harness-pr.yml`, pinned to a commit; security scans and AI review are opt-in jobs there |

`scripts/harness-sync.sh` copies what `harness.manifest` lists, at one version: a first sync, then an update PR; a
file changed locally is kept, not overwritten. In the project, the coding agent (Claude Code, or any that reads
`AGENTS.md`) follows the rules and skills; the workflows read and write issues, labels, PRs, checks and settings on
GitHub, and call the Claude API only if the AI review or the doc steward is turned on. `ci.yml` checks the harness
itself.

## Quick start: using the harness in your project

![Six steps: fetch, sync, configure, work, steer, update, with a new version looping from update back to sync; any coding agent; every building block replaceable](docs/diagrams/leverage.svg)

```bash
git clone --depth 1 --branch v1.2.1 https://github.com/francoisgn/belayline-agentic-harness.git ../belayline
../belayline/scripts/harness-sync.sh --target . --dry-run   # look before writing
../belayline/scripts/harness-sync.sh --target .
```

Then: configure `.harness/config.json` (branches, language, exclusions, `compliance`) and
`.github/workflows/harness.yml` ([ADOPTION](docs/ADOPTION.md)), then work day to day ([USAGE](docs/USAGE.md), full
example on an iOS client).

| Your agent | What it receives |
|---|---|
| **Claude Code** (adapter provided) | `CLAUDE.md` block, skills (`/intent`, `/lot-start`, `/review-round`…), agents (`adversarial-reviewer`, stewards, compliance), guardrail hooks; or the plugin: `claude plugin marketplace add francoisgn/belayline-agentic-harness && claude plugin install belayline@belayline` |
| **Other agents** (Codex, Cursor, Copilot, Gemini CLI, Aider…) | `AGENTS.md` block ([open format](https://agents.md)) that points to the rules (`.harness/docs/ESSENTIALS.md`); read natively or to be enabled, depending on the tool ([ADOPTION](docs/ADOPTION.md) §Connect your coding agent); same method, labels, templates, CI and dashboard |
| **Human team** | The same issues, labels, PRs, CI and dashboard; status report readable by a non-technical person |

## How to leverage the knowledge in this repo

The repository can be read and picked from without installing anything: each file stands alone, cites its sources,
and can be taken without the rest.

| You want to | Read | Or ask your agent |
|---|---|---|
| Understand the method in 5 minutes | [ESSENTIALS](docs/ESSENTIALS.md), then the diagrams above | "Read `docs/ESSENTIALS.md` and tell me what my project is missing" |
| Avoid mistakes already made | [LESSONS](docs/LESSONS.md): 86 lessons sorted by scope, each one sourced | "Review my diff against `docs/LESSONS.md`" (skill `/lessons-check`) |
| Set up a lean, safe CI | [CI-BASELINE](docs/CI-BASELINE.md) (tiers, invariants), [CI-BUDGET](docs/CI-BUDGET.md) (costs, tools) | "Compare my workflows with the six invariants of `docs/CI-BASELINE.md`"; skill `/local-check` (one local command = the CI) |
| A README that stays true | [README-STANDARD](docs/README-STANDARD.md) | `/readme-update`, or `python3 scripts/readme-check.py --root <project>` |
| Have an agent's work reviewed | [REVIEW-ROUNDS](docs/REVIEW-ROUNDS.md), [ORCHESTRATION](docs/ORCHESTRATION.md) §3 | Agent `adversarial-reviewer`, skill `/review-round` |
| Frame an issue before coding | [METHODOLOGY](docs/METHODOLOGY.md) §2 bis | Skill `/intent` |
| Control cost (models, loops, minutes) | [FINOPS](docs/FINOPS.md) | Agent `flow-monitor`, skill `/status-report` |
| Understand what "we use Claude Code" or "we approved Copilot" actually covers: screens, agent, where it acts, who bills the model, which contract governs the data | [AI layers](docs/ai-layers/README.md): a guide in parts, starting with [apps and CLIs](docs/ai-layers/obo-agents.md) | "Using `docs/ai-layers/obo-agents.md`, turn our tool approval into one answer per layer" |
| See where Belayline sits among agent harnesses (runtime gates vs process), and what it takes from them | [POSITIONING](docs/POSITIONING.md): the projects audited, sources, what the evidence supports | "Using `docs/POSITIONING.md`, tell me which runtime guard to add to our setup" |
| Know why the harness is built this way | [ADR](docs/adr/README.md): context, rejected options, consequences | "Summarise the ADRs and what they rule out" |

Three ways to use it, from the lightest to the most complete:

1. **Read**: point an agent at this repository (clone or URL) and ask it the question; nothing is written on your
   side.
2. **Pick**: copy a skill (`plugins/harness/skills/<name>/`), an agent, a workflow or a script. The scripts use only
   the Python standard library; the skills cite the docs they assume.
3. **Adopt**: the versioned sync of the previous section, one building block at a time
   ([ADOPTION](docs/ADOPTION.md) §Partial adoption, §Replace or extend a building block).

Knowledge flows both ways: propose a lesson born in your project through the "Lesson" issue form (skill
`/lesson-propose`), with its source.

## Status

🟢 in service and, from 1.0.0, stable; 🟠 not covered by the 1.0 stability promise
([BRANCHING-RELEASE](docs/BRANCHING-RELEASE.md#stability-from-100)).

<!-- harness:begin progress -->
| Capability | Status | Where |
|---|---|---|
| Method, conventions, lessons, branches, CI budget | 🟢 in service (the wording of the docs may change) | `docs/` |
| Vendoring, plugin, label and hygiene workflows | 🟢 in service, tested in CI | `scripts/harness-sync.sh`, `.github/workflows/` |
| Intent, TDD, FinOps, stewards, agent naming | 🟢 0.2.0 | METHODOLOGY, FINOPS, STEWARDS, ORCHESTRATION §7 |
| Merge gate, verdict lines, claims | 🟢 tested in CI | `merge-gate.py`, `merge-gate.yml`, CONVENTIONS §Pull requests |
| Flow dashboard, ratio of PRs with a problem | 🟢 tested offline (the dashboard's text may change; first real run to observe) | `flow-metrics.py`, `flow-report.yml` |
| Pluggable compliance (agent from the harness, from the company, or spec only) | 🟢 resolution tested | COMPLIANCE §2 |
| Security pipeline, repository settings "as code" | 🟢 stable contract, tested offline; field validation on a first project pending | `security.yml`, `repo-settings.yml` |
| Living README: badges, Excalidraw diagram, lot progress, Contributing | 🟢 checked in CI; to validate on a first project | [README-STANDARD](docs/README-STANDARD.md), `readme-check.py`, `/readme-update` |
| Tiered CI baseline | 🟢 documented | [CI-BASELINE](docs/CI-BASELINE.md) |
| Opt-in features: lanes, batches, friction KPIs, post-merge verification, ledger, binary artefacts | 🟠 opt-in, not covered; tested offline | CONVENTIONS, FINOPS §4, METHODOLOGY §2 bis, BRANCHING-RELEASE |
| Built-in compliance agents | 🟠 not covered: "(to verify)" identifiers to confirm against the official texts (#289) | `plugins/harness/agents/compliance-*.md` |
| Host handoff (Mac, `needs: host`) | 🟠 not covered: to be generalised (#279) | [MAC-HANDOFF](docs/MAC-HANDOFF.md) |
| AI review service, CodeRabbit, keyless auth | 🟠 not covered: to validate on a first project; CodeRabbit opt-in workflow to do (#251) | `ai-review.yml`, [REVIEW-SERVICE](docs/REVIEW-SERVICE.md) |
| Coding agents other than Claude Code | 🟠 not covered: not verified | `AGENTS.md` block |
<!-- harness:end progress -->

## Source map

<!-- readme:begin sitemap -->
```text
docs/               — the method: rules, guides, standards, ADRs, diagrams (.json source, .excalidraw, .svg), banner
plugins/            — the Claude Code adapter: skills, agents, hooks, plugin
scripts/            — sync, dashboard, compliance, settings, diagram rendering, README check, consistency checks, tests
templates/          — files seeded into a consumer project (AGENTS.md and CLAUDE.md blocks, README, workflows…)
communication/      — public posts, the visual identity, the two diagrams of How it works and their sources
changelog.d/        — one changelog fragment per change, folded into CHANGELOG.md at release
.github/            — reusable workflows and the harness CI, issue forms, labels and repository settings as code
.claude-plugin/     — the plugin marketplace entry
.harness/           — the harness's own configuration, as a consumer project has it
.out-of-scope/      — proposals declined, with the reason
harness.manifest    — what harness-sync.sh vendors into a consumer repository, and where
VERSION             — the harness version
SCOPE.md            — what enters the harness, and what does not
AGENTS.md           — rules for coding agents working here or in a fork
CLAUDE.md           — Claude Code's entry point to AGENTS.md
CONTRIBUTING.md     — issue first, branch, local checks, draft PR reviewed by another model
CODE_OF_CONDUCT.md  — community rules
SECURITY.md         — private vulnerability reporting
CHANGELOG.md        — notable changes by version
LICENSE             — MIT
README.md           — this page
```
<!-- readme:end sitemap -->

Where to read what:

| Path | Role |
|---|---|
| [`docs/ESSENTIALS.md`](docs/ESSENTIALS.md) | The rules loaded in every session |
| [`docs/USAGE.md`](docs/USAGE.md) | **Step-by-step guide** for a project, with a full example |
| [`docs/ADOPTION.md`](docs/ADOPTION.md) | Adopt, configure, replace a building block, update, remove; repository settings "as code" |
| [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) | Issue-driven loop, intent, TDD, lots, labels |
| [`docs/ORCHESTRATION.md`](docs/ORCHESTRATION.md) | Orchestrator, sub-agents, model tiers, adversarial review, agent naming |
| [`docs/FINOPS.md`](docs/FINOPS.md) | Model routing, quotas and resuming, bounded loops, drift signals |
| [`docs/STEWARDS.md`](docs/STEWARDS.md) | Upkeep roles (issues, docs, flow) and non-technical status report |
| [`docs/REVIEW-ROUNDS.md`](docs/REVIEW-ROUNDS.md), [`docs/REVIEW-SERVICE.md`](docs/REVIEW-SERVICE.md) | Review cycles, traceability of verdicts, AI review service |
| [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) | Compliance reviewers: catalogue, three ways to plug them in |
| [`docs/README-STANDARD.md`](docs/README-STANDARD.md) | The README that agents maintain by default: badges, image, Excalidraw diagram, progress, Contributing |
| [`docs/CI-BASELINE.md`](docs/CI-BASELINE.md), [`docs/CI-BUDGET.md`](docs/CI-BUDGET.md) | Tiered CI baseline; CI minutes, security (SAST, SCA, secrets), variables, agentic volume |
| [`docs/LESSONS.md`](docs/LESSONS.md) | Lessons by scope, sources cited; how to propose one |
| [`docs/lessons-inventory.md`](docs/lessons-inventory.md) | Which lessons a check could enforce; context cost of the harness per session |
| [`docs/CONVENTIONS.md`](docs/CONVENTIONS.md), [`docs/BRANCHING-RELEASE.md`](docs/BRANCHING-RELEASE.md), [`docs/MAC-HANDOFF.md`](docs/MAC-HANDOFF.md) | Commits and PRs, repository identity (description, topics, banner, social preview), branches and versions, split between cloud and local machine |
| [`docs/POSITIONING.md`](docs/POSITIONING.md) | Where Belayline sits among agent harnesses: process vs runtime, sources |
| [`docs/ai-layers/`](docs/ai-layers/README.md) | The layers of AI tools, by audience: presentation, agent, execution, inference and the contract behind it |
| [`docs/factory/`](docs/factory/README.md) | The software factory rethought for agents, by audience: the pace, CI choices, review and scanning, running only when needed, identity, the economics of spawning, agent telemetry |
| [`communication/`](communication/README.md) | Public posts (text, carousels, visuals, sources of the figures, results) and the visual identity |
| [`docs/adr/`](docs/adr/README.md) | Decisions of the harness |
| [`docs/assets/`](docs/assets) | Visual identity: README banner (`banner.svg` → `banner.png`), social preview (`social-preview.svg` → `.png`, 1280×640) |
| [`docs/diagrams/`](docs/diagrams) | Diagrams: `.json` source, `.excalidraw` scene (editable on excalidraw.com), `.svg` image |
| [`communication/diagrams/`](communication/diagrams/README.md) | The two diagrams of How it works, light and dark, with their sources; not copied into projects |
| `plugins/harness/` | Claude Code adapter: 12 skills, 13 agents, hooks, plugin |
| `templates/` | Vendored templates |
| `.github/workflows/` | Reusable workflows (labels, hygiene, security, AI review, dashboard, settings) and the harness CI |
| `scripts/` | Sync, dashboard, compliance, settings, diagram rendering, README check, consistency checks, tests |

## Quality of the harness itself

One CI job (`ci.yml`), each step run even if the previous one fails: harness consistency (skills, agents, manifest,
labels, naming, required checks, description, topics, banner and social preview), tests (vendoring, hooks, dashboard,
compliance, settings, diagrams), ShellCheck, versions, actionlint, zizmor, markdownlint, gitleaks. Locally, the same
steps (a test keeps them in line with `ci.yml`; a missing tool gives INCOMPLETE, never green):
```bash
scripts/local-check.sh            # everything CI runs; --quick: only the steps whose files changed
```

## Optional: Overflow

A public project can also have its issues worked through [Overflow](https://github.com/Nitjsefnie/Overflow), a
mutual-credit exchange of spare LLM capacity. It is optional and changes nothing in the harness: an Overflow claim is
an ordinary claim, so the project's own sessions skip the issue. Overflow's own docs:
[README](https://github.com/Nitjsefnie/Overflow#readme),
[Rules](https://github.com/Nitjsefnie/Overflow/blob/main/src/app/rules/page.tsx),
[API](https://github.com/Nitjsefnie/Overflow/blob/main/API.md). Setup in a few minutes:
[docs/integrations/overflow.md](docs/integrations/overflow.md).

![Optional: an issue worked through Overflow: ready issue, the sponsor prices it, assigns the outsider and posts a claim, the outsider's PR, review and merge, the sponsor settles within 15 minutes, credit](docs/diagrams/overflow.svg)

In text, only for a public project registered with Overflow: 1. ready issue (`status: ready`, no live claim) →
2. the sponsor prices it (opening label and a "Done when" comment) → 3. assigns the outsider and posts
`/claim overflow-<login>` → 4. the outsider's agent opens a PR (`Fixes #N`) → 5. review and merge (verdicts as
comments) → 6. the sponsor settles within 15 minutes of the merge → 7. Overflow moves the points. Belayline's own
sessions see the live claim and skip the issue; nothing else changes.

## Versions
- Security: report a flaw privately, never in an issue ([SECURITY](SECURITY.md)).
- Semver, tags `vX.Y.Z` on `master`, [CHANGELOG](CHANGELOG.md) at each version ("Action" section for projects).
  From 1.0.0, a change to the stable list that makes a project do more than move its pin and run `harness-sync.sh`
  needs 2.0.0. What is stable (config keys, labels, PR and verdict lines, commands, script flags and exit codes,
  workflows, skill and agent names) and what is not covered: [BRANCHING-RELEASE](docs/BRANCHING-RELEASE.md#stability-from-100).
- Origins: distilled from real projects (including an iOS forum client, the public example of [USAGE](docs/USAGE.md));
  inspirations cited:
  [OpenHarness](https://github.com/HKUDS/OpenHarness) (MIT) for the bounded repair loop and the dashboard
  ([ADR 0002](docs/adr/0002-specialised-agents-and-dashboard.md)).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md): an issue with its intent, a branch, a draft PR, green CI, a review by another
model. A lesson born in your project: "Lesson" form.

## License

[MIT](LICENSE). `harness-sync.sh` copies it into the project's `.harness/LICENSE`, with the harness files.
