- **Merge-gate opt-out and harness-sync edge cases** (#299)
  `merge_gate.status_check: false` now switches the `merge-gate` status off: `merge-gate.yml` read it with jq's `//`,
  which treats `false` as missing. In the `harness-sync.yml` template, only a PR from a branch of this repository counts
  as the sync PR of a tag (a fork's PR from a same-named branch no longer stops the sync); only an open PR acknowledges
  a tag for good: a merged PR whose tag is no longer in `.harness/VERSION` (reverted) is offered again, and a PR closed
  without merge stays quiet for the weekly schedule but is offered again by a manual run of the workflow, both from a
  fresh `chore/harness-sync-<tag>-<run id>` branch; when the branch exists without a PR, the PR body says an earlier
  run built it and no longer claims this run's log. The `CLAUDE.md` block lists `/compliance-review` only when the
  skill is vendored (`compliance` is not `[]`).
  **Action**: for the template `harness-sync.yml`, and for the `merge-gate.yml@vX.Y.Z` pin in `harness.yml` that
  carries the opt-out fix, no action under a pinned version: run `harness-sync.sh` with `HARNESS_SYNC_WORKFLOWS=true`
  (it updates both files under `.github/workflows/`, or copy them) to get the changes. For the `CLAUDE.md` block, run
  `harness-sync.sh`: the block is rewritten. A project that set `merge_gate.status_check: false` and saw the status
  anyway will now see it off. If that project also lists `merge-gate` in the required checks of its ruleset or branch
  protection, **every merge will be blocked** (the required status is no longer posted): remove `merge-gate` from the
  required checks, or set the key back to `true`.
