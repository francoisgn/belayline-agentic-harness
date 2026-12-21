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
  1. Bring the `@vX.Y.Z` references of your `.github/workflows/harness.yml` to this release, and let the sync seed
     `.github/workflows/harness-pr.yml`. The weekly `harness-sync.yml` touches nothing under `.github/workflows/`
     unless the repository variable `HARNESS_SYNC_WORKFLOWS` is `true`; its PR says so (🟠 note) and names the files
     it left alone, so set that variable once or copy the new file and bump the references by hand.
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
  Step 1 alone changes nothing you can see: your `harness.yml` still carries the metadata actions, so the bug stays
  and nothing warns you — the sync PR's 🟠 note is what tells you step 2 is still owed. Step 2 alone, without the
  new file, loses the ledger check on a label, the gate's post-merge record and the doc steward.
