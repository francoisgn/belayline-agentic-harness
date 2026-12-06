- **Issue forms: an explicit Test plan (TDD) section** (#220): the `feature`, `bug` and `task` forms and `/intent`
  carry a `Test plan (TDD)` section between the acceptance criteria and the definition of done: the tests written
  before the code, their level and fixture, and why each is red today (`Not applicable (<reason>)` for a docs or
  settings task). METHODOLOGY.md lists it in the intent table.
  **Action**: none (`harness-sync.sh` brings the forms; issues already open keep their text).
