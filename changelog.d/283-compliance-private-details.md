- **Reviews: security-finding details have a defined place, and the strip fails closed** (#283)
  The nine `compliance-*` agents answered "GAPS — security finding, detail sent privately" without saying where the
  detail went, so it could be lost or end up in the public verdict. They now wrap the verdict, `Agent:` line
  included, between `=====BEGIN VERDICT=====` and `=====END VERDICT=====` and put the detail after the end marker
  under "Private details", as `adversarial-reviewer` does; the other findings stay in the block. `/compliance-review`
  posts only the verdict block, posts nothing from an output missing a marker and asks again, and hands the private
  details to the operator (or SECURITY.md), never to the PR, an issue, a commit or a log; with neither, it stops and
  writes the detail in no artefact. `docs/REVIEW-ROUNDS.md` §Traceability holds the rule for both paths: the standard
  adversarial instruction (`docs/ORCHESTRATION.md` §3), `/lot-finish` and `docs/COMPLIANCE.md` (company agents)
  follow it, and the AI review workflow no longer claims a detail was "sent". A test pins each of these.
  **Action**: run `scripts/harness-sync.sh`; a project that overrides a compliance agent, or has a company agent,
  adds the markers and the "Private details" section to it.
