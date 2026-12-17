- **Keyless Claude auth (workload identity federation) in `ai-review.yml` and `doc-steward.yml`** (#259)
  Optional inputs `anthropic_federation_rule_id`, `anthropic_organization_id` and `anthropic_workspace_id` (default
  empty): with the rule and organization set, the job exchanges its GitHub OIDC token for a short-lived Anthropic
  token and the `ANTHROPIC_API_KEY` / `CLAUDE_CODE_OAUTH_TOKEN` secrets are not passed to the action (a static
  credential would win over federation); only one of the two set, the job fails. The credentials check counts
  federation; `ai-review.yml` now skips with a notice when no credential is set instead of failing in the action, and
  the doc steward skips a merged fork PR whatever the credential. Setup: REVIEW-SERVICE.md §Keyless auth (WIF).
  **Action**: none. To go keyless, create the federation rule, set the repository variables
  `ANTHROPIC_FEDERATION_RULE_ID` and `ANTHROPIC_ORGANIZATION_ID`, and pass them to the `review` and `steward` jobs,
  which keep `id-token: write`.
