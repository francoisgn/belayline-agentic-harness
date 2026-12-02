- **Lanes, drift brief and milestone gates, opt-in** (#206): a ready PR names its lane on a `Lane:` line
  (`roadmap <id>`, `improvement`, `nice-to-have`, `drift`); `pr-hygiene.yml` with `lanes: true` checks it, finds a
  roadmap id in `roadmap-file` (default `docs/ROADMAP.md`) on the base, and asks a drift PR for its `### Drift brief`
  (user story, serves, cost, delays, if refused). `labels-sync.yml` with `lanes: true` creates the `lane:` labels.
  `.harness/lanes/` holds the labels, a drift issue form and a roadmap example with stages and measured gates
  (CONVENTIONS.md §Lanes). Off by default: nothing changes for a project that does not turn it on.
  **Action**: none; to turn it on, ADOPTION.md §Optional: lanes, drift brief, milestone gates.
