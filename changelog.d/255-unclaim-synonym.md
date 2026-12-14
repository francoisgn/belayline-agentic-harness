- **`/unclaim` is a synonym of `/release` for claims** (#255)
  An agent proxy can rewrite a line-start `/release` in a comment, so a cloud session could not hand a claim back.
  `issue-reconcile.py`, `orch-state.py` and `flow-metrics.py` now replay `/unclaim [<id>]` like `/release [<id>]`
  (bare, or with the holder's id; another id is ignored); the docs, the `lot-start` and `lot-finish` skills and the
  label description name both. Nothing changes for projects that keep using `/release`.
  **Action**: none. A project with its own claim bot adds `unclaim` to its command pattern; one that does not want it
  removes `unclaim` from the one alternation of each `RELEASE_RE`.
