- **`readme-progress.py` handles lots tracked as one issue** (#256)
  An epic with no sub-issue used to render as `⚠ no sub-issue` 0/0, so a project with one `type: epic` issue per lot
  got a useless table. Such an epic is now a leaf lot: its state comes from the issue itself (labels, linked PRs,
  closed = 🟢 shipped), its progress shows 1/1 or 0/1, and closed lot epics stay listed. An umbrella epic whose
  sub-issues are all `type: epic` is no longer a row. Epics that have sub-issues are unchanged.
  **Action**: run `scripts/harness-sync.sh` at the next sync, then `readme-progress.py` to regenerate the block;
  a project that relied on the `⚠ no sub-issue` row will see its state instead.
