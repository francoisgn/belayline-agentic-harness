- **Merge gate: a `nits:` commit names the findings it answers** (#316)
  Only the size of a `nits:` commit was checked, so an unrelated small change could ride on an approval. Write
  `nits: [1, 3] <what>`, with the numbers of the approving verdict: the gate checks that each exists there. A bare
  `nits:` commit still keeps the approval, with a warning; the bounds (3 files, 20 lines) do not change.
  Reviewers number each finding once, in one Findings list or table (REVIEW-ROUNDS §Traceability). The key is not
  covered by the stability promise yet.
  **Action**: none. `merge_gate.nit_findings`: `"require"` refuses a commit that names no finding of the verdict,
  `"off"` returns to the size-only check.
