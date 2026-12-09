- **CI-BUDGET: the move to "Ready" can no longer lose its run** (#231): the §2 snippet puts the draft state in the
  concurrency group (`ci-<PR>-<draft>`). Before, a last push then "Ready" within seconds could start the draft run
  second, which cancelled the "Ready" run and left the macOS job skipped on a green head. Pushes still cancel each
  other within a state.
  **Action**: if the project's `ci.yml` follows the §2 snippet (one `concurrency` group per PR with
  `cancel-in-progress` and `ready_for_review` in the types), add `-${{ github.event.pull_request.draft || false }}`
  to its group key.
