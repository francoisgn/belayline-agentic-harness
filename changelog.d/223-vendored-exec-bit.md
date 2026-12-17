- **Vendored scripts keep their executable bit** (#223)
  Six scripts of the harness were stored without the executable bit in git, so a project that synced them failed
  pre-commit's `check-shebang-scripts-are-executable` and could not run `./script.py`. They are now mode 100755, and
  `harness-sync.sh` makes a vendored file executable when its source is, or starts with `#!`, even if the source lost
  its modes (archive, `core.fileMode false`), whatever the umask. A test fails when a tracked file with a shebang is
  not 100755.
  **Action**: run `scripts/harness-sync.sh` at the next sync: it restores the bit on the scripts already vendored
  (`--check` lists them as `(executable bit)`); the lock does not change.
