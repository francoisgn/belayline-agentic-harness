# Changelog fragments

A PR that changes a behaviour visible to a project adds **one file here** instead of editing `CHANGELOG.md`, so
parallel PRs never conflict on `## Unreleased` (#202). `CHANGELOG.md` keeps an empty `## Unreleased` between releases.

- **Name**: `<issue>-<slug>.md`, e.g. `202-changelog-fragments.md`.
- **Content**: one bullet in the CHANGELOG style: starts with `- **<title>** (#<issue>)`, continuation lines indented
  by two spaces, and its `**Action**` line (`**Action**: none.` when a project has nothing to do). No heading, no
  second bullet.
- **Check**: `python3 scripts/changelog-release.py --check` (run by the unit tests, so `local-check.sh` and CI fail on
  a malformed fragment).
- **Release**: `python3 scripts/changelog-release.py X.Y.Z [--date YYYY-MM-DD]` moves every fragment under
  `## X.Y.Z — <date>` (highest issue number first), deletes them and drops the `-dev` mark of `VERSION` and
  `plugin.json` ([BRANCHING-RELEASE](../docs/BRANCHING-RELEASE.md) §Versions and tags).

This README is not a fragment.
