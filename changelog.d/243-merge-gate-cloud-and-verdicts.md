- **Merge gate: works without GraphQL, reads two-part verdicts, opt-in approval through conflict merges** (#243).
  When GraphQL is refused (sandboxed cloud sessions: HTTP 401/403/404/405/407 or a connection failure that is not a
  timeout), `merge-gate.py` reads the review threads from REST: a thread counts as answered when the PR's author
  opened or replied in it, a security thread stays open; before, the line stayed `unchecked` and no PR could pass.
  Known limit: such a thread stays answered after the reviewer writes again, when the author opened it, or when
  "security" appears only in a reply. The "may merge" line also prints the REST merge call, with the method of the
  new key `merge_gate.merge_method` (merge, squash or rebase; unset, `MERGE_METHOD` to replace). Verdicts (gate, dashboard, `orch-state.py`) may be a heading
  `**Adversarial review (<model>, <id>, round <n>)**` (the parenthesis is required) followed by a final line
  `APPROVED — head <sha>` or `APPROVED, with nits — head <sha>`; a heading without a readable final line is
  UNREADABLE and blocks; lines inside code fences no longer count, in either form (a fence closes only on a matching
  one; an indented code block without a fence is not recognised).
  New key `merge_gate.approval_survives_base_merges` (default false): a two-parent merge whose merged parent is on the
  base branch keeps the approval; nothing inside that merge commit is reviewed (a conflict resolution, a file added in
  it), and an octopus merge still needs a new verdict.
  **Action**: none. A project that kept a local copy of the gate for these (cloud sessions, two-part verdicts) can
  return to the vendored one; set `approval_survives_base_merges: true` only if conflict resolutions need no review.
