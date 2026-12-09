- **Label `review: bypass` for doc-only PRs** (#234): the merge gate accepts a PR without an adversarial verdict when
  every changed file is a doc file (`merge_gate.no_review_paths`) and none an agent instruction (`AGENTS.md`,
  `CLAUDE.md`, `.harness/`, `.claude/`); the `merge-gate.yml` workflow records the bypass on the PR, once per head; the
  review service skips the PR; the dashboard counts these PRs apart.
  **Action**: none (the label arrives with the labels sync). Off: `.harness/config.json` › merge_gate.no_review_paths: [].
