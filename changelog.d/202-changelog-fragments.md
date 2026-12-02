- **Changelog fragments: one file per PR, assembled at release** (#202): a PR no longer edits `CHANGELOG.md`; it adds
  `changelog.d/<issue>-<slug>.md` (one bullet with its **Action** line), so parallel PRs stop conflicting on
  `## Unreleased`. `scripts/changelog-release.py X.Y.Z [--date YYYY-MM-DD]` (standard library only) moves the
  fragments, highest issue number first, then any text already under `## Unreleased`, into `## X.Y.Z — <date>`,
  deletes them and drops the `-dev` mark of `VERSION` and `plugin.json`; it refuses with no fragment, a malformed
  one, or a version already released. `--check` validates the fragments (run by the unit tests). The version step of
  `ci.yml` and `local-check.sh` fails a released `VERSION` with a pending fragment. `pr-hygiene.yml` gains the input
  `changelog-fragments` (folder, default empty): with `require-changelog`, a PR that adds a fragment there passes
  without the "Changelog" section; default behaviour unchanged. **Action**: none (a project that uses
  `require-changelog` may set `changelog-fragments: changelog.d` to take the same scheme).
