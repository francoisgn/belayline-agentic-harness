- **Reviewer prompts no longer cap the verdict's size** (#266)
  A prompt audit flagged fixed output sizes as undersized budgets: on a large diff a cap ("under 300 words" in
  `adversarial-reviewer`, "under 400 words" in the nine `compliance-*` agents, "report in 5 lines" in `/lot-start`)
  pushes the model to merge or drop findings. The caps are gone; each finding gets what the author needs to act on it
  and no more, sized by that, never by a count, and the verdict keeps its format. `docs/USAGE.md` §6 documents how to
  run `/doctor prompt-audit` on the harness (path, read-only flags, git version), and a test fails if a word cap comes
  back.
  **Action**: none; wording only. A project that wants a size limit sets it in its own reviewer override.
