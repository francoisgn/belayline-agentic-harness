- **Merge gate: a verdict identifies one commit, and a review re-runs the gate** (#233). 🔴 v0.4.0 to v1.2.1 accepted
  an approval or an override whose short sha is the start of the head's sha, so a PR author who already held a genuine
  approval could keep it on code no reviewer read (merging still needs write access). A short sha now counts only when
  GitHub resolves it to that very commit and no branch or tag has that name; write all 40 characters. An approval whose
  review was dismissed no longer approves. The `gate` job runs on PR reviews (not on a fork's PR) and after the `pr`
  job. A cancelled check stays red and the gate says what to do. The docs now say that pinning the `merge-gate` status
  to GitHub Actions does not stop a workflow of the repository from posting it.
  **Action**: run `harness-sync.sh`. In `.github/workflows/harness-pr.yml`, which the sync never rewrites, add under
  `on:`

  ```yaml
    pull_request_review:
      types: [submitted, edited, dismissed]
  ```

  and give the `gate` job these two lines in place of its `if:` (without a `pr` job in that file, leave out `needs:`):

  ```yaml
      needs: pr
      if: ${{ !cancelled() && (github.event_name == 'pull_request' || (github.event_name == 'pull_request_review' && github.event.pull_request.head.repo.full_name == github.repository) || (github.event_name == 'issue_comment' && github.event.issue.pull_request) || github.event_name == 'workflow_run') }}
  ```

  If `pr / Flow, issue, changelog` is a required check, remove it from the ruleset: a review starts that workflow without
  its `pr` job, and the PR could wait for the check forever.
