- **Scripts that write to GitHub declare their JSON body** (#274)
  `issue-reconcile.py`, `doc-steward.py`, `merge-gate.py`, `orch-state.py` and `repo-settings.py` sent a JSON body
  without a `Content-Type`, so urllib declared a form type. github.com tolerates it, the agent proxy of a cloud
  session answers `415 Request bodies must declare Content-Type: application/json`: `issue-reconcile.py --apply`
  stopped after 68 of 71 changes. They now set `Content-Type: application/json` when, and only when, they send a
  body. A test builds each script's real request and checks the header with and without a body.
  **Action**: none (run `scripts/harness-sync.sh` at the next sync to receive the five scripts).
