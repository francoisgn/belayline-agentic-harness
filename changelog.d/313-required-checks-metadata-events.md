- **A PR's text or labels no longer take its required checks away** (#313)
  Editing the title, the body or the labels of a ready PR started a `harness.yml` run where the `docs`, `security`,
  `rules` and `review` jobs skip themselves; a skipped caller job creates no nested check run, and that run, being the
  latest of the workflow, superseded the green one: `security / …` and `docs / …` fell back to "Expected — waiting for
  status to be reported" and the PR stayed `blocked` with everything green. The `pull_request` trigger of
  `templates/.github/workflows/harness.yml` keeps the code events only (`opened`, `reopened`, `synchronize`,
  `ready_for_review`, `closed`); the new template `harness-pr-meta.yml`, seeded by the sync beside it, runs the `pr`
  and `gate` jobs on `edited`, `labeled` and `unlabeled`, under the same names, and produces no required check. No
  context changes name (`docs / …`, `security / …`, `merge-gate`), and `scripts/tests/test_required_checks_metadata.py`
  fails if a required context of `templates/.github/repo-settings.json` ever comes back from a metadata-triggered
  workflow. ADOPTION.md states the rule, CONVENTIONS.md §Pull requests reads `blocked` with every check green as a
  missing context rather than a missing approval.
  **Action**: run `scripts/harness-sync.sh` (it creates `.github/workflows/harness-pr-meta.yml`), then, in your own
  `.github/workflows/harness.yml` — a seeded project file the sync never rewrites — delete `edited`, `labeled` and
  `unlabeled` from the `types:` of its `pull_request` trigger, and copy the inputs of your `pr` and `gate` jobs into
  the new file (as for `harness-relay.yml`). Until then nothing breaks, the bug simply stays. A PR already stuck:
  convert it to draft, then "Ready for review" again — re-running the workflow does not help, the metadata run stays
  the latest.
