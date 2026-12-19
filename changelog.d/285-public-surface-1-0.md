- **Small fixes on the public surface before 1.0.0** (#285)
  `harness-sync.sh --help` prints the whole header comment block, the exit codes (3 and 4) included, instead of its first
  29 lines. The `repo-settings.yml` input is now `require-token`, like every other workflow input; `require_token` stays
  as a deprecated alias (false from either input is effective; nothing breaks). `issue-reconcile.py` anchors `/claim`
  and `/release` on the comment's first line with `^`, as `flow-metrics.py` and `orch-state.py` do (CONVENTIONS
  §GitHub comments); a claim whose first line carries more words after the id now counts there too, as in the two
  others. The `git update-index --cacheinfo` remedy printed by `harness-sync.sh` when the index is locked quotes its
  argument, so a path with a space can be pasted. `docs/ADOPTION.md` and the #258 entry list the index entries
  left alone as "unmerged, skip-worktree, assume-unchanged or intent-to-add".
  **Action**: for the `settings` job of `harness.yml`, write `require-token: false` instead of `require_token: false`
  once the pinned harness version is the release that lists this entry (an older pin does not know the new input and
  fails on it); until then `require_token` keeps working, and still does afterwards, deprecated.
