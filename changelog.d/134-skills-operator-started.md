- **`/harness-update` and `/status-report` are started by the operator only** (#134): both skills now carry
  `disable-model-invocation: true`, so their descriptions leave the model's context (~130 tokens per session) and
  Claude no longer starts them from a plain-language request; the operator types `/harness-update` or
  `/status-report`. Neither can be preloaded into a subagent or fired as the prompt of a session-scoped scheduled
  task any more. `/feedback-triage` stays invocable by the model. **Action**: none (re-run `harness-sync.sh` to vendor
  the flag; a project that wants the model to start one of them removes the line from its copy).
