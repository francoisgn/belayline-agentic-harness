- **Deferred review fixes** (#292, #314, #326, #331, #345, #348)
  The three claim readers (flow report, orchestrator state, status reconcile) read a comment's first line the same
  way: leading blank lines are ignored. `issue-reconcile.py` now reads it from `flow-metrics.py`, vendored next to it.
  `readme-check.py` reads a README as GitHub renders it: code spans of several backticks, escaped backslashes, and a
  fence or comment opening a line and never closed, which now hides the rest of the file (its images and its banner).
  The missing-`harness-pr.yml` note now says to sync after a copy by hand, and the bold one of the `harness-sync.yml`
  template follows the script, so `exclude` silences both (absent too without a `harness.yml`); copy the template
  again to get that. Known limit of the `types:` note: a `pull_request` flow mapping nested under `with:` adds it too.
  **Action**: run `harness-sync.sh`; a project that excludes `.harness/scripts/flow-metrics.py` removes that
  exclusion to keep the reconcile job.
