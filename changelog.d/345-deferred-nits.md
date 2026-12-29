- **Deferred review nits** (#345, #332, #354). `/lot-finish` gives the merge gate's path and says which fix needs no
  `/cycle-go`; the AI review asks for each finding numbered once, and reads `unverified: 003` as 3; the CodeRabbit notes
  say that a `@coderabbitai summary` comment also edits the PR description; the harness's frontmatter check is stricter.
  **Action**: none. An existing `.coderabbit.yaml` is never rewritten: do not post that comment on a ready PR.
