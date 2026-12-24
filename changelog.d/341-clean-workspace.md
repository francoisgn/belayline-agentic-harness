- **The agent leaves a clean workspace** (#341)
  New rule in ESSENTIALS, detailed in ORCHESTRATION §5: whoever creates a branch, worktree, clone or temporary file
  removes it once its PR is merged or closed, and at the end of the session; the operator never cleans up after an agent.
  `/lot-finish` ends with that step, and with a look at the CI of the integration branch after the merge.
  **Action**: run `harness-sync.sh`. Turn on "Automatically delete head branches" in the repository's settings, or apply
  `.github/repo-settings.json`, whose template already sets it. A project that wants another rule writes it in the
  "Harness overrides" section of its `AGENTS.md`.
