- **AI review: a comment can no longer choose where the `claude-code` review starts** (#320). Concerns repositories that
  use `ai-review.yml` with `engine: claude-code` (the default): the agent took the last reviewed commit from any PR
  comment, so anyone able to comment could make the advisory review skip commits. The merge gate is not affected: it
  asks for the adversarial verdict, not this one. The workflow now chooses the starting point, from a comment of
  `claude[bot]` only; what stays possible is in `docs/REVIEW-SERVICE.md` §4.
  **Action**: move the `ai-review.yml` pin **and** run the harness sync on the base branch (the script that chooses is
  read there; until then every review is full, at the cost of turns). With your own `script` input, point it at the
  synced copy. Switch-off: as above.
