- **Merge gate and orchestrator state: overlapping runs, unordered runs, loose verdict headings, indented fences**
  (#280). Follow-ups of the round-2 review of #273, all on the side that could answer "may merge" too early.
  A run now supersedes a run of another check suite only when it started after that run ended: two workflows with a
  job of the same name, fired together, overlap and are both judged (a draft failure, then "Ready", still passes,
  #249); when a completed run has no `started_at`, every run that ran is judged, in any order. `orch-state.py` judges
  the same runs as the gate (the rule is shared in `flow-metrics.py`): before, any old failed run showed "CI red" on a
  PR the gate let through. A verdict heading of another shape (`**Adversarial review — round 2**`, a colon or text
  after the parenthesis) is read when a line of its block starts with a verdict word (UNREADABLE when the final line
  is not readable); a bare `**Adversarial review**` label alone is still no verdict. A fence indented 4 spaces or
  more at top level is an indented code block, as on GitHub (CommonMark), so it no longer hides what follows.
  `merge_gate.merge_method` stays out of the template's `config.json` (the method is the repository's choice; see
  ADOPTION).
  **Action**: give each job that runs on PRs a unique name across workflows (CONVENTIONS §Pull requests); otherwise
  none.
