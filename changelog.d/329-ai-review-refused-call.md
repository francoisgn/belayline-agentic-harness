- **A refused AI review is a warning with its cause, not a red check** (#329)
  With `engine: claude-code` (the default), a run that failed (billing, credential, rate limit, overload, outage) ended
  `ai-review.yml` red with no cause in the log. It now ends with a `::warning::` and a job summary line that say no
  complete review is confirmed for the head and give the error text of the action's execution file (bounded, escaped, credentials redacted,
  never the prompt); a billing refusal points to `engine: api`. Every failure of that step is treated so, a turn limit
  and what the action refuses before calling Claude (a permission of the caller, a bot actor) included: their cause
  stays in the step's error annotation. A run cancelled by the job's 20-minute timeout gets no warning.
  `doc-steward.yml` is unchanged.
  The merge gate is affected: its CI line judges every check run on the head, so such a failure used to make it say
  "not ready" and no longer does (`orch-state.py` and `flow-metrics.py` see it as passed too), and none of its lines reports the missing code review. The adversarial review
  verdict on the head is asked for as before. The verdict of the AI review is its comment: a green check without one
  is not a review.
  **Action**: if you relied on the red `AI review` check to hold a merge (the gate's CI line, or a ruleset that
  requires the check, which REVIEW-SERVICE.md advises against), look for the `**AI review (…)**` comment naming the head
  before merging, and for the warning on the run: with the warning, the comment does not prove a complete review, so get
  one that completes.
