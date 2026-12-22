- **A refused AI review is a warning with its cause, not a red check** (#329)
  With `engine: claude-code` (the default), a run that failed (billing, credential, rate limit, overload, outage) ended
  `ai-review.yml` red with no cause in the log. It now ends with a `::warning::` and a job summary line that name the
  head as not reviewed and give the error text of the action's execution file (bounded, escaped, credentials redacted,
  never the prompt); a billing refusal points to `engine: api`. Every failure of that step is treated so, a turn limit
  and what the action refuses before calling Claude (a permission of the caller, a bot actor) included: their cause
  stays in the step's error annotation. The verdict is the review comment: a green check without one is not a review.
  `doc-steward.yml` is unchanged.
  **Action**: none. A project that read a red `AI review` check as "the review did not run" now finds the warning on
  the run instead.
