- **Merge gate: the latest run of each check decides** (#249). `merge-gate.py` read every check run on the head and
  reported CI red when any had failed, even when a later run of the same check on the same head had passed. A project
  whose CI fails a job on purpose while the PR is a draft (CI-BUDGET: no macOS run for a draft) stayed blocked after
  "Ready". Now a run superseded by a later one of the same check (same app and name; later `started_at`, then higher
  id) is not judged, cancelled runs included. A `skipped` or `neutral` run never supersedes a run that ran, a run that
  is not completed is always judged (CI not finished), and a run without `started_at` counts as the latest.
  Known gap: two workflows with a job of the same name are one check; the later run of the two decides.
  **Action**: none; a project that kept a local copy of the gate for this can return to the vendored one.
