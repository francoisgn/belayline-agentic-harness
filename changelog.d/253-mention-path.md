- **LESSONS L46: a `@mention` posted with `gh api` from a cloud session was seen to arrive intact** (#253, one
  test). The alteration depends on the posting path, not on the cloud: agents read the stored comment back and hand the request to the
  operator only when the mention came out altered. CodeRabbit ignored a request posted with `GITHUB_TOKEN`
  (`github-actions[bot]`). `review-round` step 7, REVIEW-ROUNDS, REVIEW-SERVICE §5 and CONVENTIONS updated.
  **Action**: none.
