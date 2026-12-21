- **A PR's text or labels no longer take its required checks away** (#313)
  Editing the title, the body or the labels of a ready PR started a `harness.yml` run where the `docs`, `security`,
  `rules` and `review` **caller** jobs skipped themselves; a skipped caller publishes no `caller / called` check run,
  and that run, being the latest of the workflow, superseded the green one: `security / …` and `docs / …` fell back to
  "Expected — waiting for status to be reported" and the PR stayed `blocked` with everything green. The fix inverts
  where the skip happens, rather than splitting the triggers: `templates/.github/workflows/harness.yml` keeps its
  whole `pull_request` trigger list and its caller jobs are guarded by `github.event_name` only, while the reusable
  workflows (`docs-security.yml`, `security.yml`, `rules-check.yml`, `ai-review.yml`, `pr-hygiene.yml`,
  `merge-gate.yml`) skip **their own** job on `edited`, `labeled`, `unlabeled` and `closed`. A job skipped that way
  still publishes its check run with conclusion `skipped`, which GitHub counts as successful, and allocates no runner:
  measured on run `50803878670` of this repository, 2026-12-21, the nested job reports `skipped` in 0 s while a
  skipped caller publishes nothing at all. No workflow is added, no job and no context changes name (`docs / …`,
  `security / …`, `pr / …`, `gate / …`, `merge-gate`), and `closed` is covered by the same rule as the three metadata
  actions. `scripts/tests/test_required_checks_metadata.py` fails if a caller job that can produce a required context
  is guarded against an action its workflow is triggered by, reading each job's `name:` and both YAML forms of
  `types:`. ADOPTION.md states the rule and the measurement, CONVENTIONS.md §Pull requests reads `blocked` with every
  check green as a missing context rather than a missing approval, BRANCHING-RELEASE.md records that the job names of
  the reusable workflows are stable because they are half of a required context.
  **Action**: two steps, in this order, both in the same PR.
  1. Bring the `@vX.Y.Z` references of your `.github/workflows/harness.yml` to this release — that is where the fix
     lives. The weekly `harness-sync.yml` runs with `--skip-workflows` unless the repository variable
     `HARNESS_SYNC_WORKFLOWS` is `true`, and then touches nothing under `.github/workflows/`; its PR says so (🟠
     note) and you bump the references by hand, or you set the variable once and the sync does it.
  2. In that same `harness.yml` — a seeded project file the sync never rewrites — delete
     `&& !contains(fromJSON('["edited", "labeled", "unlabeled", "closed"]'), github.event.action)` from the `if:` of
     each job you enabled among `docs`, `security`, `rules` and `review`, leaving
     `if: github.event_name == 'pull_request'` (`security` keeps its weekly `schedule` clause). Optionally do the
     same for `pr` and `gate`, whose `closed` and open-PR guards also moved into `pr-hygiene.yml` and
     `merge-gate.yml`. If you had removed `edited`, `labeled` and `unlabeled` from the `types:` of your
     `pull_request` trigger as a workaround, put them back: the ledger check on a label and the hygiene re-run on a
     body edit come back with them.

  Order matters: step 2 without step 1 makes those jobs run in full on every title, body or label edit (they are
  green, but you pay for them); step 1 without step 2 changes nothing and the bug stays. Doing neither breaks
  nothing. A PR already stuck: convert it to draft, then "Ready for review" again — re-running the workflow does not
  help, the metadata run stays the latest.
