- **A user-facing change must be reachable from the product's real entry point** (#250)
  Three screens of a consumer project passed TDD, two reviews and the merge gate yet could be opened only through a
  Debug launch argument; an engine test stood in for the UI criterion. METHODOLOGY §2 bis and §2 ter, `/intent`, the
  feature and task forms and `adversarial-reviewer` now require, for a change to what a user sees or does, a criterion
  that starts from the real entry point (release build, no debug flag or fixture), a test at each criterion's own
  level, and "reachable from the real entry point" in the definition of done. A screen and its entry point ship in the
  same issue; the reviewer reports a missing entry point; before asking the operator to act on a device, the
  orchestrator checks the path exists on the integration branch (ORCHESTRATION §4). New lesson L93. No UI automation is
  added to core.
  **Action**: none for a project with a user interface beyond running the next sync; a project without one writes
  "Not applicable (<reason>)" in the entry-point criterion, and one that disagrees records the override in its
  `AGENTS.md` "Harness overrides" section.
