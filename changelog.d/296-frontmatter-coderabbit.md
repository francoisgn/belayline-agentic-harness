- **Skill and agent frontmatter is strict YAML, and the seeded CodeRabbit settings leave the PR description alone** (#296)
  Eight descriptions are quoted, words unchanged, so that a strict parser reads them; `lot-start` writes `ID` and
  `TYPE/SHORT-NAME` instead of angle brackets; `check-framework.py` refuses a regression. The seeded
  `.coderabbit.yaml` sets `reviews.high_level_summary: false` (#336): the bot's summary no longer edits a ready PR.
  **Action**: run `harness-sync.sh`. A `.coderabbit.yaml` you already have is never rewritten: add
  `high_level_summary: false` under `reviews:`. To keep the summary in the description, set it to `true`; the
  frontmatter fix has no switch.
