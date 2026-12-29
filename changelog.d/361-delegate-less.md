- **Agents are no longer told to delegate early** (#361)
  ESSENTIALS, loaded in every session, FINOPS and ORCHESTRATION now say: delegate only sizeable, independent pieces,
  one precise brief each; do single-file or sequential work directly. Recent models already delegate readily, and
  subagents were 73–81 % of the usage measured in two Mac projects (#147). The independent review by another model
  stays required.
  **Action**: run `harness-sync.sh`. A project that wants another rule writes it in the "Harness overrides" section of
  its `AGENTS.md`.
