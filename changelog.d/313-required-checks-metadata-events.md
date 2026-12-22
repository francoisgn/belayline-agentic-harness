- **A PR's text or labels no longer decide its required checks** (#313)
  Editing the title, the body or the labels of a ready PR started a `harness.yml` run where the `docs`, `security`,
  `rules` and `review` **caller** jobs skipped themselves; a skipped caller publishes no `caller / called` check run,
  and that run, being the latest check suite of the workflow, superseded the green one: `security / …` and
  `docs / …` fell back to "Expected — waiting for status to be reported" and the PR stayed `blocked` with everything
  green. Moving the guard into the reusable workflows was tried and **rejected**: a job skipped there still
  publishes its check run, with conclusion `skipped`, which GitHub counts as successful — so a label on a PR whose
  `security / SAST · SCA · secrets` was red or still running would have published that context green in a newer
  suite and satisfied the ruleset. That is fail-open on a security scan, triggerable by anyone who can add a label,
  and the harness already refuses it for its own gate (`flow-metrics.py`, `latest_runs`: a `skipped` run never
  supersedes a run that ran, #249/#280).
  The fix is the split. `templates/.github/workflows/harness.yml` keeps the jobs that produce required contexts
  (`docs`, `security`, `rules`, `review`) and its `pull_request` trigger now lists **code actions only**
  (`opened`, `reopened`, `synchronize`, `ready_for_review`): no run of it exists for a label or a body edit, so
  nothing can supersede anything, and nothing is paid either. A new seeded
  `templates/.github/workflows/harness-pr.yml` takes the full `pull_request` list, `issue_comment` and the weekly
  `schedule`, and holds the three jobs that must see those actions — `pr` (ledger label, body lines), `gate`
  (`review: bypass` label, post-merge record) and the opt-in `steward` (`closed` + merged, weekly audit). It owns no
  required check. No job key is in both files, so no two workflows publish the same check name
  (CONVENTIONS.md §Pull requests), and no context changes name: `docs / …`, `security / …`, `pr / …`, `gate / …`
  and the `merge-gate` status are all as they were.
  Measured on run `50803878670` of this repository, 2026-12-21: a job with steps reports `skipped` in 0 s while a
  skipped caller publishes nothing at all. The reusable workflows are back to their 1.0.0 conditions, except
  `pr-hygiene.yml` and `merge-gate.yml`, whose open-PR and merged-only guards moved off the caller so that
  `pr / …` and `gate / …` stay published on every PR event — which is also why ADOPTION.md now says **not** to
  require those two contexts; require the `merge-gate` status instead.
  `scripts/tests/test_required_checks_metadata.py` fails if a required context is produced by a workflow a metadata
  action can start, if a caller job reads `github.event.action` at all (through a `needs:` chain included) unless it
  runs only after the fact, or if the two template files drift back together. It reads `types:` in all three YAML
  forms — including `pull_request: {types: [...]}` — and raises rather than assuming the default.
  ADOPTION.md states the rule, the measurement and the promotion-PR exposure; CONVENTIONS.md §Pull requests reads
  `blocked` with every check green as a missing context rather than a missing approval; BRANCHING-RELEASE.md records
  that which seeded file a job sits in is part of the stable surface.
  🔴 **This MINOR asks you for manual work, which a MINOR normally does not.** Moving jobs between seeded
  workflow files is a MAJOR under BRANCHING-RELEASE.md; this release does it anyway, on purpose, and that
  deviation is recorded there under § Recorded deviations with its reason.
  **Action**: two steps, in this order, both in the same PR. Neither is optional if you require `docs / …`,
  `security / …` or `rules / …`; doing neither leaves you exactly where 1.0.0 left you, bug included.
  1. Bring the `@vX.Y.Z` references of your `.github/workflows/harness.yml` to this release, and **copy
     `templates/.github/workflows/harness-pr.yml` from the harness to `.github/workflows/harness-pr.yml`
     yourself**. No automatic sync creates that file: the weekly `harness-sync.yml` always calls
     `harness-sync.sh --skip-seed`, and it has to — seed mode is all-or-nothing and would also re-create every
     other project file you deleted or never took (`README.md`, `CONTRIBUTING.md`, `docs/DECISIONS.md`, the
     architecture diagrams, `.github/repo-settings.json`…). The repository variable `HARNESS_SYNC_WORKFLOWS` only
     lets that sync rewrite the `@vX.Y.Z` references of the workflow files you already have.
     **Your next sync PR says so**, even on a 1.0.0 `harness-sync.yml`: that workflow clones the harness at the
     new tag and runs **that release's** `harness-sync.sh`, then pastes its log into the PR body — and the script
     names the missing `harness-pr.yml` on its stdout, in both states of `HARNESS_SYNC_WORKFLOWS`. It is a line
     inside the log's code fence, not a bold paragraph: the 🟠 notes outside the fence are printed by your own copy
     of the workflow, so those appear only once that copy comes from 1.1.0 or later.
     To have the script do the copy, run it yourself, from a clone of the harness:
     `<clone>/scripts/harness-sync.sh --target .` (or `--ref v1.1.0`), with no `--skip-seed` — that is the same
     run as `/harness-update` and as ADOPTION's manual update, and it also re-creates **every** other seeded file
     you deleted or never took, with the same all-or-nothing cost. To keep those out, list them under `exclude` in
     `.harness/config.json` before the run. Check that `.github/workflows/harness-pr.yml` exists before you start
     step 2.
  2. In your own `harness.yml` — a seeded project file the sync never rewrites:
     - remove `edited`, `labeled`, `unlabeled` and `closed` from the `types:` of its `pull_request` trigger,
       leaving `[opened, reopened, synchronize, ready_for_review]`, and remove the `issue_comment` and
       `workflow_run` triggers if you had them;
     - delete the `pr`, `gate` and `steward` jobs from it — they are now in `harness-pr.yml`, with the same keys,
       the same inputs and the same check names; copy your own `with:` values across (`flow`, `ledger-label`,
       `lanes`, `batch-prefix`, `ref`, the steward's model and secrets);
     - delete `&& !contains(fromJSON('["edited", "labeled", "unlabeled", "closed"]'), github.event.action)` from
       the `if:` of each job you enabled among `docs`, `security`, `rules` and `review`, leaving
       `if: github.event_name == 'pull_request'` (`security` keeps its weekly `schedule` clause).
  Do not stop between the two steps. With `harness-pr.yml` in place and `harness.yml` not yet cut down, `pr` and
  `gate` run twice on every PR: two `pr / Flow, issue, changelog` check runs, and the two `gate` jobs share
  `merge-gate.yml`'s concurrency group with `cancel-in-progress`, so one of them shows up cancelled. The copied
  `pr` also carries the template's model-A `flow` value, not yours, until you bring your `with:` across.
  Step 1 without the file copy (references only) changes nothing you can see: your `harness.yml` still carries the
  metadata actions, so the bug stays exactly as it was — your sync PR goes on naming the missing file, and the
  separate note on a `types:` still carrying the metadata actions needs a `harness-sync.yml` of 1.1.0. Step 2
  without the file is the worst of the three: no PR hygiene and no merge gate run at all, so no
  `merge-gate` status is posted on any PR and, where you made that status a required check, every merge is blocked.
