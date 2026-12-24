- **AI review: a comment can no longer choose where the `claude-code` review starts** (#320). Security fix. Affected:
  repositories that use `ai-review.yml` with `engine: claude-code` (the default), v0.4.0 to v1.1.0; `engine: api` is not
  concerned. The agent took the last reviewed commit from any PR comment, so anyone able to comment could make the
  advisory review skip commits. The merge gate is not affected: it asks for the adversarial verdict, not this one. The
  workflow now chooses the starting point, from a review comment of `github-actions[bot]` that was never edited, and
  never from the review of a diff that `engine: api` had truncated; what stays possible is in `docs/REVIEW-SERVICE.md`
  §4.
  **Action**: the one of "the `claude-code` engine takes its instructions from the base branch" (#350), nothing more.
