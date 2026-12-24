- **AI review: the `claude-code` agent can only read, and the workflow posts its answer** (#350). Security fix.
  Affected: repositories that use `ai-review.yml` with `engine: claude-code` (the default), v0.4.0 to v1.1.0;
  `engine: api` is not concerned, and a fork PR never ran this job.
  Who: anyone whose text the reviewer read, which includes anyone able to comment on a PR of a branch of the repository.
  Impact: such text could lead the reviewer to publish in a PR comment what a file of the runner holds, the run's
  credentials included, or to write a file there. The agent now has `Read`, `Grep` and `Glob` only, on the checkout
  without `.git/` and on a folder holding the diff and the base branch's rules; a later step checks its answer and posts
  it: an approval must be its first line, a quoted harness marker is posted inert, credential shapes are
  replaced before the checks. Detail and limits: `docs/REVIEW-SERVICE.md` §4.
  **Action**: the one of "the `claude-code` engine takes its instructions from the base branch" (#350), nothing more.
