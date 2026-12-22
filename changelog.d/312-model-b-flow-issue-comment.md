- **Model B projects get no model A branch flow; a comment no longer turns a promotion PR red** (#312)
  The seeded `harness-pr.yml` carried the model A `flow` whatever the project's `branch_model`, so on model B the
  `pr / Flow, issue, changelog` check refused PRs to `master` or `main` as `forbidden flow`. `harness-sync.sh` now
  empties `flow` when it creates that file on `branch_model` B (model A: unchanged). Every run of the sync also names,
  in `harness-pr.yml` or in an older `harness.yml` that still holds the `pr` job, a `flow` that contradicts
  `branch_model` (model A pairs on B, an empty flow on A), without changing its exit code, and the failing check says
  what to edit. From #299: the template's `issue_comment` and `workflow_run` triggers carry a reasoned
  `zizmor: ignore[dangerous-triggers]`, so a first sync no longer turns the docs job red. The `merge-gate` status is
  now scoped to PRs into the integration branch, `hotfix/*` PRs and batch slices: on any other PR, a `develop → beta`
  promotion for one, only a real green is published, never a red status (a status already on the head becomes
  `pending`); where `merge-gate` is required on such a branch, the merge still waits for a green or a
  `/merge-override`.
  **Action**: on branch model B (`.harness/config.json` › `branch_model` is `B`), open a PR that sets `flow: ""` in the
  `with:` of the `pr` job: in `.github/workflows/harness-pr.yml`, or in `.github/workflows/harness.yml` if your `pr`
  job is still there (before the #313 move). The sync never rewrites that value. If you copy
  `templates/.github/workflows/harness-pr.yml` by hand, set it to `""` in the copy. On model A, nothing to change.
  Check that `integration_branch` in `.harness/config.json` names your real integration branch: the merge gate reads
  its scope from it. If `zizmor` fails on your own `harness-pr.yml` or `harness.yml` at the `issue_comment:` line, add
  `# zizmor: ignore[dangerous-triggers]` at the end of that line, with the reason in a comment above. The pin bump of
  `merge-gate.yml` and `pr-hygiene.yml` brings the rest.
