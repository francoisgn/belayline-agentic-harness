- **Security: the merge gate trusts only verdicts and reports by a repository collaborator** (GHSA-4gq6-qgjg-rjxg):
  an adversarial verdict (review or comment) or a report comment now counts only when its author has at least
  `merge_gate.verdict_permission` on the repository (default `write`, read as the `/merge-override` permission is;
  a custom organisation role falls back to its base role); others are printed as ignored, and an author whose
  permission cannot be read, on the newest verdict or report, leaves that line `unchecked`. Affects 0.4.0 to 0.10.0.
  **Action**: update the harness (`/harness-update`). Optional: `.harness/config.json` ›
  merge_gate.verdict_permission (none, read, triage, write, maintain, admin; below `write`, on a public repository,
  anyone's verdict counts again).
