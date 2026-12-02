- **Friction KPIs per PR, opt-in** (#208): with `.harness/config.json` › `pr_kpis.enabled`, `/lot-finish` writes one
  `kpis` block in the PR body with what GitHub cannot infer (review rounds, agent relaunches, tokens and cost when the
  tool reports them), checked by `pr-kpis.py --check`. `pr-kpis.py --repo` reports the KPIs of the merged PRs (CI-tested
  pushes, re-runs and ready-to-merge time derived from the API through `flow-metrics.py`) and ranks the bottlenecks;
  the orchestrator runs it on demand, nothing is posted (FINOPS.md §4). Off by default: no block, no check.
  **Action**: none; to turn it on, `"pr_kpis": { "enabled": true }` in `.harness/config.json` (ADOPTION.md).
