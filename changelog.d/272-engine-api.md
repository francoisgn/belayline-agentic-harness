- **`engine: api` for the doc steward and the AI review: the Messages API instead of Claude Code** (#272)
  Some Anthropic credit (a promotional "API credit") pays for the API but not for Claude Code: `doc-steward.yml` and
  `ai-review.yml` then failed with `billing_error`. Both take a new input `engine` (default `claude-code`, unchanged);
  `api` calls `POST /v1/messages` directly through the new vendored `.harness/scripts/claude-api.py`, with
  `ANTHROPIC_API_KEY` or keyless federation, its token renewed during a long pass (not
  `CLAUDE_CODE_OAUTH_TOKEN`). Steward: one call per file a `Docs:`
  line names, the reply (whole file, `NO_CHANGE` or `UNPLACED`) parsed and written to that Markdown file only, with
  caps on files, size, tokens and time. Review: one call over the diff, rules and script read from the base branch,
  one comment per head. A failure is a warning, never a red run; the steward lists what it did not update as
  unplaced.
  **Action**: none (opt-in). To use it: sync the harness (the script is vendored), then add `engine: api` to the
  `review` and `steward` jobs of `harness.yml` (REVIEW-SERVICE.md §4).
