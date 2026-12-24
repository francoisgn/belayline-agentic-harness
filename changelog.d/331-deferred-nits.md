- **Deferred review fixes** (#292, #314, #326, #331, #345, #348)
  The three claim readers (flow report, orchestrator state, status reconcile) read a comment's first line the same
  way: leading blank lines are ignored. `issue-reconcile.py` now reads it from `flow-metrics.py`, vendored next to it.
  **Action**: run `harness-sync.sh`; a project that excludes `.harness/scripts/flow-metrics.py` removes that
  exclusion to keep the reconcile job.
