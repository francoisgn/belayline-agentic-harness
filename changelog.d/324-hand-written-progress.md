- **README check: a hand-written progress block is reported** (#324)
  `readme-check.py` accepted any table between the `harness:` markers, so a table typed by hand could contradict the
  issues unseen. It now warns, without failing, when the block does not have the shape `readme-progress.py` writes. New
  value `"readme": {"progress": "manual"}` for a table that is written by hand on purpose:
  `readme-progress.py` neither rewrites it nor compares it (so neither do the doc steward and the weekly audit). Any other value than `true`,
  `"manual"` or `false` is refused. The seeded README template uses the generator's columns.
  **Action**: on the warning, run `readme-progress.py`; a project that tracks its lots outside GitHub issues sets
  `"progress": "manual"`.
