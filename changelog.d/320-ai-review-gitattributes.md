- **AI review: a PR can no longer hide its diff from the `claude-code` engine** (#320). `ai-review.yml` overrides the
  PR's `.gitattributes` in the runner's clone, gives the agent the base by its full ref name, keeps a submodule that
  `.gitmodules` says to ignore in the diff (also with `engine: api`), and asks for the changes it could not see under
  "Unverified"; what can still be missing is listed in [REVIEW-SERVICE](docs/REVIEW-SERVICE.md) §4.
  **Action**: none beyond moving the `ai-review.yml` pin; switch-off: keep the previous pin, or remove the `review` job
  (label `review: skip` for one PR).
