- **Batches by intent, opt-in** (#209): one roadmap row (or epic) is delivered as small slices into a `batch/<key>`
  branch, then gets one intent review, one full CI and one merge into the integration branch. CONVENTIONS.md
  §Batches gives the procedure, the merge order inside a batch, what to do when two green slices break each other
  (freeze, the last merged slice's author fixes in a new slice, revert past the bound) and size and age as guidance,
  not caps. `pr-hygiene.yml` with `batch-prefix` names slices and batch PRs and, with `lanes`, lets a slice inherit
  `roadmap <key>` and fails one of another intent; `merge-gate.py` with `batches.enabled` accepts a slice with no
  adversarial verdict and asks the batch PR for no open slice. Off by default: nothing changes.
  **Action**: none; to turn it on, ADOPTION.md §Optional: batches by intent.
