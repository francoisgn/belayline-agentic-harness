- **Compliance reviews: security-finding details have a defined place** (#283)
  The nine `compliance-*` agents answered "GAPS — security finding, detail sent privately" without saying where the
  detail went, so it could be lost or end up in the public verdict. They now wrap the verdict between
  `=====BEGIN VERDICT=====` and `=====END VERDICT=====` and put the detail after the end marker under
  "Private details", as `adversarial-reviewer` does; `/compliance-review` posts only the verdict block and hands the
  private details to the operator, never to the PR, an issue or a commit. `docs/REVIEW-ROUNDS.md` §Traceability holds
  the rule for both paths, and a test fails if an agent or the skill loses the markers or the private section.
  **Action**: run `scripts/harness-sync.sh`; a project that overrides a compliance agent adds the markers and the
  "Private details" section to its copy.
