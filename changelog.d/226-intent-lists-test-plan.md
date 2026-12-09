- **The intent lists the Test plan (TDD) everywhere** (#226): the issue steward, STEWARDS.md, ESSENTIALS.md and
  METHODOLOGY.md name the test plan among the parts of the intent, and the steward comments on an issue that lacks one
  (an issue created with `gh` or the API skips the form). The `task` form requires the field too, as `feature` and
  `bug` do (`Not applicable (<reason>)` stays allowed there). The test of #220 now reads the forms as YAML (unique
  ids, field position) with a narrow standard-library reader instead of a regex.
  **Action**: none.
