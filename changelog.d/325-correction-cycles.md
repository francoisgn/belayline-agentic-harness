- **Merge gate: the correction cycle a PR is on, and a warning past the bound** (#325)
  The bound of 3 cycles lived in prose only, and this repository passed it unnoticed. `merge-gate.py` now prints
  `correction cycles: N of 3`, counted from the reviewed heads, and warns from the 4th cycle until a PR comment
  `/cycle-go <cycle> <reason>` (permission: `merge_gate.override_permission`) records the operator's go. Never a block:
  answer, exit code and status are unchanged. `orch-state.py` shows the count of the 20 newest open PRs, drafts
  included; `/lot-finish` and `/review-round` read it before a fix. A go covers
  the one cycle it names. `Replaces #n` in a PR body carries the count over.
  A number too long to be one, in a PR body or a comment, no longer stops the gate, the State or the dashboard.
  Command and key are not covered by the stability promise yet.
  **Action**: none. Another bound: `merge_gate.max_cycles`; `0` switches it off.
