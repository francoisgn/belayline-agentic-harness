- **A read-only check lists the leftover branches** (#341)
  `orch-state.py --leftovers` lists the remote branches whose PR is merged or closed at exactly their head, with sha,
  PR number and state, and reports a live `delete_branch_on_merge` that differs from `.github/repo-settings.json`.
  It only reads: it deletes nothing and writes no comment. The default, integration and protected branches, the head
  or base of an open PR, a branch reused since and a branch without a PR are never listed. `/lot-finish` runs it at
  clean-up.
  **Action**: run `harness-sync.sh`. To switch it off: `"leftovers_check": false` in `.harness/config.json`.
