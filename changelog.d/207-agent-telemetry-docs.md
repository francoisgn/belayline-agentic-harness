- **Agent telemetry page in the factory guide** (#207): `docs/factory/agent-telemetry.md` (part 7) says how to see
  what a fleet spends without a proxy: Claude Code's native OpenTelemetry export (enabling variables, metrics,
  attributes, privacy and cardinality switches) and GitHub Actions usage and performance metrics, each name checked
  against its vendor page on 2026-12-02, plus a harness convention to tag telemetry with the agent id, issue and lot
  through `OTEL_RESOURCE_ATTRIBUTES`. Linked from `docs/FINOPS.md` §4, the factory index and its spawn-economics part. Docs only; the harness
  still collects no usage itself. **Action**: none.
