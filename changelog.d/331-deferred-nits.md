- **Deferred review fixes** (#292, #314, #326, #331, #345, #348)
  The three claim readers (flow report, orchestrator state, status reconcile) read a comment's first line the same
  way: leading blank lines are ignored. `issue-reconcile.py` now reads it from `flow-metrics.py`, vendored next to it,
  and exits 2, saying so, when that file is absent or older.
  `readme-check.py` reads a README as GitHub renders it: code spans of several backticks, escaped backslashes, and a
  fence or comment opening a line and never closed, which now hides the rest of the file (its images and its banner).
  The missing-`harness-pr.yml` note now says to sync after a copy by hand, and the bold one of the `harness-sync.yml`
  template follows the script, so `exclude` silences both (absent too without a `harness.yml`); copy the template
  again to get that. Known limit of the `types:` note: a `pull_request` flow mapping nested under `with:` adds it too.
  Merge gate: the out-of-scope `pending` status says how to unblock it. Since 1.1.0, a project without
  `integration_branch` in `.harness/config.json` has the status scoped by the workflow's `ref` input, then the default
  branch: a failing gate on a PR to another branch publishes no red, so check that key. The `flow` note reads block
  scalars and quoted keys, honours `exclude` and names an unknown `branch_model`.
  Correction cycles: a negative review of an approved head answered by `nits:` counts; `/cycle-go` takes a whole
  number; a title such as "Details of what I verified" is not a findings section. Known limits: an all-bold line closes
  the findings section; the State prints `not counted` where the gate prints a partial count.
  Leftovers check: in a fork, a branch with an open PR in the parent or root repository is not listed, nor any branch when the parent is not said. It needs the vendored
  `.harness/hooks/guard-git.py`.
  **Action**: run `harness-sync.sh`; a project that excludes `.harness/scripts/flow-metrics.py` removes that
  exclusion to keep the reconcile job.
