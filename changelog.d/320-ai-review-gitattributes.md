- **AI review: a PR can no longer hide its diff from the `claude-code` engine** (#320). `ai-review.yml` overrides the
  PR's `.gitattributes` in the runner's clone, gives the agent the base by its full ref name, keeps a submodule that
  `.gitmodules` says to ignore in the diff (also with `engine: api`), and asks for the changes it could not see under
  "Unverified"; what can still be missing is listed in `docs/REVIEW-SERVICE.md` §4.
  **Action**: move the `ai-review.yml` pin. Files the project marks `-diff` or `binary` on purpose (lockfiles,
  generated text) now appear in full in both engines' diff: with large ones, check `max-turns` (`claude-code`) and the
  "unverified" count of the review (`api`, whose diff is capped). Switch-off: keep the previous pin, or remove the `review` job
  (label `review: skip` for one PR).
- **AI review: a comment can no longer choose where the `claude-code` review starts** (#320). Concerns repositories that
  use `ai-review.yml` with `engine: claude-code` (the default): the agent took the last reviewed commit from any PR
  comment, so anyone able to comment could make the advisory review skip commits. The merge gate is not affected: it
  asks for the adversarial verdict, not this one. The workflow now chooses the starting point, from a comment of
  `claude[bot]` only; what stays possible is in `docs/REVIEW-SERVICE.md` §4.
  **Action**: move the `ai-review.yml` pin **and** run the harness sync on the base branch (the script that chooses is
  read there; until then every review is full, at the cost of turns). With your own `script` input, point it at the
  synced copy. Switch-off: as above.
