- **Executable bit recorded in git's index under `core.fileMode=false`** (#258)
  In a clone with `core.fileMode=false` (the Windows default, also set by some Git GUIs), `chmod +x` never reaches
  git's index, so a vendored script was committed 100644 and pre-commit's `check-shebang-scripts-are-executable` still
  failed. `harness-sync.sh` now records 100755 in the index for the scripts it vendors: the mode only for a tracked file
  (its staged content is kept), `git add --chmod=+x` for a file it has just created; nothing else is staged, and an
  unmerged, skip-worktree, assume-unchanged or intent-to-add entry is left alone, and so is an entry another git
  client changed during the sync (re-read just before the write); a locked index is a conflict (exit 3) whose line gives the command to run
  once the index is writable. Review the update with `git status` and `git diff HEAD`: plain `git diff` leaves out
  these staged entries (`docs/ADOPTION.md`, `/harness-update`).
  `--check` reports a vendored script whose index mode is 100644 as `(executable bit in the git index)`. Seeds keep
  the mode the project gives them.
  **Action**: on a `core.fileMode=false` clone, run `scripts/harness-sync.sh` and commit: it fixes the index mode of
  the scripts already vendored. Elsewhere, none.
