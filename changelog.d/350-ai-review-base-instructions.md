- **AI review: the `claude-code` engine takes its instructions from the base branch** (#350). Security fix.
  Affected: repositories that use `ai-review.yml` with `engine: claude-code` (the default), v0.4.0 to v1.1.0;
  `engine: api` is not concerned, and a fork PR never ran this job.
  Impact: a PR from a branch of the repository (not a fork) could change what its own reviewer was told and loaded,
  through `prompt-file`, the harness docs, `.harness/config.json`, imported or nested rule files. `ai-review.yml`
  now gives the agent a copy of the base branch as its only instructions and loads no project or local setting from the
  checkout; the submodule override also handles names that are not UTF-8. Detail and limits: `docs/REVIEW-SERVICE.md` §4.
  **Action**: move the `ai-review.yml` pin promptly, first where people or agents you do not fully trust can push a
  branch. A PR that changes a rule is now reviewed under the old one. The project's
  `.claude/` settings (hooks, permissions, skills, plugins) and `.mcp.json` no longer apply to the CI review: put what
  the reviewer must know in `prompt-file` or `CLAUDE.md`, merged first. No switch-off: an older pin keeps the
  flaw. To stop the review, remove the `review` job (label `review: skip` for one PR).
