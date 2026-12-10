- **`ai-review.yml` and `doc-steward.yml` pin Claude Code's permission mode** (#246): `claude_args` now passes
  `--permission-mode default`. `anthropics/claude-code-action` runs Claude in auto mode by default, where
  `--allowedTools` is no longer a strict list (the action's `docs/usage.md`: "Opt out if your workflow relies on
  `--allowedTools` as a strict list"); the doc steward, which has `contents: write`, is the one that matters
  most. A test (`scripts/tests/test_claude_permission_mode.py`) fails when a `claude-code-action` step has no
  explicit `--permission-mode`. **Action**: none (the workflows are reused by tag).
