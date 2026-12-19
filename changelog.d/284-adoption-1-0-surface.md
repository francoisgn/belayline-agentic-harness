- **The adoption guide matches the surface 1.0.0 freezes** (#284)
  `docs/ADOPTION.md` now lists every `.harness/config.json` key a vendored script reads (`merge_gate.accept_nits`,
  `status_check`, `override_permission`, `verdict_permission`, `bypass_label`, `no_review_paths`,
  `review_required_paths`, `ci_health`, `readme`, `compliance`), says that `branch_model` and `language` are read by
  prose and agents only, and lists `compliance-plan.py`, `readme-check.py`, `diagrams-render.py`, `doc-links.py`,
  `tests-ran.py` and `repo-settings.py` among what the project receives, with every seeded file.  The label reconcile is no longer said "not
  shipped": `issue-reconcile.yml` ships; the relay carries a commented `reconcile` job (`schedule`, `workflow_dispatch`). The adoption and update
  commits read `Belayline: adopt <tag>` and `Belayline: update to <tag>`. `SECURITY.md` supports the latest 1.x. A test
  fails when a config key read by a script or workflow is missing from the guide.
  **Action**: none.
