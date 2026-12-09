- **Repo settings: `merge-gate` as a required check, source pinned to GitHub Actions** (#236): when a ruleset of
  `.github/repo-settings.json` lists `{ "context": "merge-gate" }` in its `required_status_checks`,
  `repo-settings.py` sends it with `integration_id` 15368 (GitHub Actions), so a status of that name posted by
  someone with write access does not satisfy the check; a pin removed by hand is reported as drift. An
  `integration_id` written in the file is kept, other checks are sent as written, and a file without the entry gives
  the same plan as before.
  **Action**: none. To opt in, once the `gate` job sets the status on your PRs, add the entry shown in
  [ADOPTION](docs/ADOPTION.md) §Repository settings "as code" (after updating the harness, so the vendored
  `repo-settings.py` pins it). Off: leave the entry out.
