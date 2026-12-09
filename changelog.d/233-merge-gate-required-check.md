- **Merge gate as a required check, with an annotated operator override** (#233): the reusable workflow
  `merge-gate.yml` sets the commit status `merge-gate` on each PR head (re-run on each PR comment) and records a merge
  made without the gate with a comment asking for the reason. `merge-gate.py` keeps an approval across a merge of the
  base and across `nits:` commits the verdict asked for (bounded), and accepts `/merge-override [<sha>] <reason>` from
  the operator (reason mandatory). The dashboard counts overrides and merges without the gate.
  **Action**: in `.github/workflows/harness.yml`, add the `issue_comment` trigger (and `workflow_run` on your CI
  workflows) and the `gate` job from `templates/.github/workflows/harness.yml` (`ref:` your integration branch if it is
  not the default branch); then add `merge-gate` to the required checks of the integration branch, source GitHub
  Actions, if every merge must go through it. Commit nits as `nits: …`. An override without a sha now needs the head to
  carry a commit status. Off: `.harness/config.json` › merge_gate.status_check: false.
