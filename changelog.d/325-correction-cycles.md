- **Merge gate: the correction cycle a PR is on, and a warning past the bound** (#325)
  The bound of 3 cycles lived in prose only, and this repository passed it unnoticed. `merge-gate.py` now prints
  `correction cycles: N of 3`, counted from the reviewed heads, and warns from the 4th cycle until a PR comment
  `/cycle-go <cycle> <reason>` (permission: `merge_gate.override_permission`) records the operator's go. Never a block:
  answer, exit code and status are unchanged. `orch-state.py` shows the count of each open PR, drafts included, and
  `/review-round` reads it before starting. `Replaces #n` in a PR body carries the count over.
  **Action**: none. Another bound: `merge_gate.max_cycles`; `0` switches it off.
