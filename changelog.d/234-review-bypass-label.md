- **Label `review: bypass` for human-docs-only PRs** (#234): the merge gate accepts a PR without an adversarial verdict
  when every changed file (and a renamed file's former name) is a human doc (`merge_gate.no_review_paths`: README,
  `docs/*.md`, images under `docs/`) and none an agent or CI instruction (`review_required_paths`, any case); the
  `merge-gate.yml` workflow records the bypass on the PR, once per head; the dashboard counts these PRs apart.
  **Action**: none (the label arrives with the labels sync). Off: `.harness/config.json` › merge_gate.no_review_paths: [].
