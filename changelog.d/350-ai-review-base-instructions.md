- **AI review: the `claude-code` engine takes its instructions from the base branch** (#350). Security fix.
  Affected: repositories that use `ai-review.yml` with `engine: claude-code` (the default), v0.4.0 to v1.1.0;
  `engine: api` is not concerned, and a fork PR never ran this job.
  Impact: a PR from a branch of the repository (not a fork) could change what its own reviewer was told and loaded,
  through `prompt-file`, the harness docs, `.harness/config.json`, imported or nested rule files. `ai-review.yml`
  now gives the agent a copy of the base branch as its only instructions and loads no project or local setting from the
  checkout; the submodule override also handles names that are not UTF-8. Detail and limits: `docs/REVIEW-SERVICE.md` §4.
  **Action** (this one covers the four AI review entries of this release, #350 and #320):
  - Move the `ai-review.yml` pin **and** run the harness sync in the same PR, promptly, first where people or agents you
    do not fully trust can comment on a PR or push a branch. The script that posts is read on the base branch: without
    the new one there is no review, only a warning, so that upgrade PR itself gets none. With your own `script` input,
    point it at the synced copy. With `engine: api`, moving the pin is enough.
  - If people you do not trust could comment on your PRs or push branches (any public repository), also replace the
    credential the review used (`ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN`; with keyless federation, check its
    usage), and look through past review comments of `claude[bot]` for anything that is not a review.
  - A PR that changes a rule is now reviewed under the old one. The project's `.claude/` settings (hooks, permissions,
    skills, plugins) and `.mcp.json` no longer apply to the CI review: put what the reviewer must know in `prompt-file`
    or `CLAUDE.md`, merged first.
  - Reviews are now posted by `github-actions[bot]`: the first one on an open PR reads the full diff again. The reviewer
    no longer sees PR comments, the PR's title and body, or runs `git`.
  - Files the project marks `-diff` or `binary` (lockfiles, generated text) now appear in full in both engines' diff:
    with large ones, check `max-turns` (`claude-code`) and the "unverified" count of the review (`api`, whose diff is
    capped).
  - No switch-off: an older pin keeps the flaws. To stop the review, remove the `review` job (label `review: skip` for
    one PR).
