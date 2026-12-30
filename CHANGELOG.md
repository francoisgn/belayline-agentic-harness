# Changelog

Format: one section per version (semver), from newest to oldest. "Action" = what a consumer project must do when
moving to this version.
Pending changes are fragments in [`changelog.d/`](changelog.d/README.md), moved here at release by
`scripts/changelog-release.py`; a PR does not edit this file.

## Unreleased

## 1.2.2 — 2026-12-30

🔴 **Security, low severity: the merge gate** (v0.4.0 to v1.2.1) accepted a verdict or an override by the start of a sha
(#233). From 1.2.0 or 1.2.1:

1. Sync from a clean clone of the harness at `v1.2.2`: `<clone>/scripts/harness-sync.sh --target . --skip-seed`. This
   brings the fix.
2. If you use the `gate` job, add the lines of the #233 entry below to `.github/workflows/harness-pr.yml`: without them,
   a verdict posted as a PR review does not refresh the `merge-gate` status. Do it on the branch your PRs target, and on
   the default branch if it is another one. An open PR gets them once it has that branch's changes. The sync says when
   they are missing.
3. A `review` job in a workflow file of your own (not `harness*.yml`): move its pin by hand (1.2.0, step 1).

From 1.1.0 or earlier: 1.2.0 fixes security flaws of the AI review. Read its notice and follow its steps below, with
`v1.2.2` instead of `v1.2.0`, then step 2 above.

- **Deferred review nits** (#345, #332, #354). `/lot-finish` gives the merge gate's path and says which fix needs no
  `/cycle-go`; the AI review asks for each finding numbered once, and reads `unverified: 003` as 3; the CodeRabbit notes
  say that a `@coderabbitai summary` comment also edits the PR description; the harness's frontmatter check is stricter.
  **Action**: none. An existing `.coderabbit.yaml` is never rewritten: do not post that comment on a ready PR.

- **Merge gate: a verdict identifies one commit, and a review re-runs the gate** (#233). 🔴 v0.4.0 to v1.2.1 accepted
  an approval or an override whose short sha is the start of the head's sha, so a PR author who already held a genuine
  approval could keep it on code no reviewer read (merging still needs write access). A short sha now counts only when
  GitHub resolves it to that very commit and no branch or tag has that name; write all 40 characters. An approval whose
  review was dismissed no longer approves. The `gate` job runs on PR reviews (not on a fork's PR) and after the `pr`
  job. A cancelled check stays red and the gate says what to do. The docs now say that pinning the `merge-gate` status
  to GitHub Actions does not stop a workflow of the repository from posting it.
  **Action**: run `harness-sync.sh`. In `.github/workflows/harness-pr.yml`, which the sync never rewrites, add under
  `on:`

  ```yaml
    pull_request_review:
      types: [submitted, edited, dismissed]
  ```

  and give the `gate` job these two lines in place of its `if:` (without a `pr` job in that file, leave out `needs:`):

  ```yaml
      needs: pr
      if: ${{ !cancelled() && (github.event_name == 'pull_request' || (github.event_name == 'pull_request_review' && github.event.pull_request.head.repo.full_name == github.repository) || (github.event_name == 'issue_comment' && github.event.issue.pull_request) || github.event_name == 'workflow_run') }}
  ```

  If `pr / Flow, issue, changelog` is a required check, remove it from the ruleset: a review starts that workflow without
  its `pr` job, and the PR could wait for the check forever.

## 1.2.1 — 2026-12-29

From 1.2.0: one sync, from a clean clone of the harness at `v1.2.1` (`<clone>/scripts/harness-sync.sh --target .
--skip-seed`); nothing else to do, except a `review` job in a workflow file of your
own (not `harness*.yml`), whose pin is moved by hand (1.2.0, step 1).

🔴 From 1.1.0 or earlier: 1.2.0 fixes security flaws of the AI review. Read its notice and follow its steps below, with
`v1.2.1` instead of `v1.2.0`.

- **Agents are no longer told to delegate early** (#361)
  ESSENTIALS, loaded in every session, FINOPS and ORCHESTRATION now say to delegate only sizeable, independent pieces;
  FINOPS §2 has the detail: one precise brief each, single-file or sequential work done directly. An orchestrator may
  therefore write a small change itself. Recent models already delegate readily, and
  subagents were 73–81 % of the usage measured in two Mac projects (#147). The independent review by another model
  stays required.
  **Action**: run `harness-sync.sh`. A project that wants another rule writes it in the "Harness overrides" section of
  its `AGENTS.md`.

- **The managed blocks name only the skills and docs the project has** (#359): whatever `exclude` or `compliance`
  leaves out is no longer listed in the blocks of `CLAUDE.md` and `AGENTS.md`, and `ESSENTIALS.md` says to skip a
  cited file or skill the project lacks.
  **Action**: none, the next sync rewrites the blocks (`--check` reports the drift until then).

## 1.2.0 — 2026-12-24

🔴 **Security: update promptly if you use the AI review** (`ai-review.yml` with `engine: claude-code`, the default, v0.4.0
to v1.1.0). A text it read, a comment on a PR included, could make it publish credentials of the run or skip commits,
and a PR could change its reviewer's instructions (#320, #350). On a public repository, replace the review's credential
too. If you cannot update now, remove the `review` job. The review is off unless you added that job; `engine: api` is
not concerned by these flaws.

Coming from 1.0.0 or earlier, follow the steps of 1.1.0 below first, with `v1.2.0` instead of `v1.1.0`. From 1.1.0, in
one PR:

1. Sync from a clean clone of the harness at `v1.2.0`: `<clone>/scripts/harness-sync.sh --target . --skip-seed`. It
   moves the pins of `harness.yml`, `harness-pr.yml` and `harness-relay.yml` too; check that they show a commit SHA.
   🔴 A `review` job in **another** workflow file keeps its old pin, and the flaws: move it by hand to the same SHA
   (`grep -rn 'ai-review.yml@' .github/workflows`). The review needs both the pin and the synced script: this PR itself
   gets no review (#350).
2. If you have a `.coderabbit.yaml`, add `high_level_summary: false` under `reviews:` (#296).
3. Check that `.github/repo-settings.json` has `"delete_branch_on_merge": true` and that the setting is live:
   `.harness/scripts/orch-state.py --leftovers --repo <owner/name>` reports a difference, and the branches left
   behind (#341).
4. Run `python3 .harness/scripts/readme-check.py`: a progress table written by hand now gives a warning (#324).
5. On a self-hosted runner, the security scan now needs Python 3.12 (#270).
6. Only if one applies to you: the AI review with your own `script` input, point it at the synced copy (#350); Semgrep
   rules given as `../src/rules`, write `/src/rules` (#270); `flow-metrics.py` in `exclude`, take it out (#331); a page
   of yours that shows `.harness/docs/diagrams/cycle.svg`, copy the image first (#338).
7. Optional: copy `templates/.github/workflows/harness-sync.yml` again, the sync never rewrites it (#331).

- **AI review: the `claude-code` engine takes its instructions from the base branch** (#350). Security fix.
  Affected: repositories that use `ai-review.yml` with `engine: claude-code` (the default), v0.4.0 to v1.1.0;
  `engine: api` is not concerned, and a fork PR never ran this job.
  Impact: a PR from a branch of the repository (not a fork) could change what its own reviewer was told and loaded,
  through `prompt-file`, the harness docs, `.harness/config.json`, imported or nested rule files. `ai-review.yml`
  now gives the agent a copy of the base branch as its only instructions and loads no project or local setting from the
  checkout; the submodule override also handles names that are not UTF-8. Detail and limits: `docs/REVIEW-SERVICE.md` §4.
  **Action** (this one covers the four AI review entries of this release, #350 and #320):
  - Move the `ai-review.yml` pin **and** run the harness sync in the same PR, promptly, first where people or agents you
    do not fully trust can comment on a PR or push a branch. The script that posts is read on the base branch: without
    the new one there is no review, only a warning, so that upgrade PR itself gets none. With your own `script` input,
    point it at the synced copy. With `engine: api`, moving the pin is enough.
  - If people you do not trust could comment on your PRs or push branches (any public repository), also replace the
    credential the review used (`ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN`; with keyless federation, check its
    usage), and look through past review comments of `claude[bot]` for anything that is not a review.
  - A PR that changes a rule is now reviewed under the old one. The project's `.claude/` settings (hooks, permissions,
    skills, plugins) and `.mcp.json` no longer apply to the CI review: put what the reviewer must know in `prompt-file`
    or `CLAUDE.md`, merged first.
  - Reviews are now posted by `github-actions[bot]`: the first one on an open PR reads the full diff again. The reviewer
    no longer sees PR comments, the PR's title and body, or runs `git`.
  - Files the project marks `-diff` or `binary` (lockfiles, generated text) now appear in full in both engines' diff:
    with large ones, check `max-turns` (`claude-code`) and the "unverified" count of the review (`api`, whose diff is
    capped).
  - No switch-off: an older pin keeps the flaws. To stop the review, remove the `review` job (label `review: skip` for
    one PR).

- **AI review: the `claude-code` agent can only read, and the workflow posts its answer** (#350). Security fix.
  Affected: repositories that use `ai-review.yml` with `engine: claude-code` (the default), v0.4.0 to v1.1.0;
  `engine: api` is not concerned, and a fork PR never ran this job.
  Who: anyone whose text the reviewer read, which includes anyone able to comment on a PR of a branch of the repository.
  Impact: such text could lead the reviewer to publish in a PR comment what a file of the runner holds, the run's
  credentials included, or to write a file there. The agent now has `Read`, `Grep` and `Glob` only, on the checkout
  without `.git/` and on a folder holding the diff and the base branch's rules; a later step checks its answer and posts
  it: an approval must be its first line, a quoted harness marker is posted inert, credential shapes are
  replaced before the checks. Detail and limits: `docs/REVIEW-SERVICE.md` §4.
  **Action**: the one of "the `claude-code` engine takes its instructions from the base branch" (#350), nothing more.

- **The agent leaves a clean workspace** (#341)
  New rule in ESSENTIALS, detailed in ORCHESTRATION §5: whoever creates a branch, worktree, clone or temporary file
  removes it once its PR is merged or closed, and at the end of the session; the operator never cleans up after an agent.
  `/lot-finish` ends with that step, and with a look at the CI of the integration branch after the merge.
  **Action**: run `harness-sync.sh`. Check that your `.github/repo-settings.json` has `"delete_branch_on_merge": true`: new
  projects are seeded with it, the sync never rewrites your file. Change it by a PR, and let the `settings` job apply it;
  without that job, turn on "Automatically delete head branches" in the repository's settings as well. A project that
  wants another rule writes it in the "Harness overrides" section of its `AGENTS.md`.

- **A read-only check lists the leftover branches** (#341)
  `orch-state.py --leftovers` lists the remote branches whose PR is merged or closed at exactly their head, with sha,
  PR number and state, and reports a live `delete_branch_on_merge` that differs from `.github/repo-settings.json`.
  It only reads: it deletes nothing and writes no comment. The default, integration and protected branches, the head
  or base of an open PR, a branch reused since and a branch without a PR are never listed; protected means
  `protected_branches` (`guard-git`'s defaults when empty), branch protection or any active ruleset rule. What is left
  out or not checked is counted, with the reason. `/lot-finish` runs it at clean-up.
  **Action**: run `harness-sync.sh`. To switch it off: `"leftovers_check": false` in `.harness/config.json`.

- **The README banner is `docs/assets/banner.png`** (#340)
  The template, the docs and the checks name `banner.*` (source `banner.svg`) instead of `header.*`, which is still
  accepted; the `header` configuration key keeps its name.
  **Action**: none.

- **README: a functional and an architecture diagram, light and dark** (#338): from an idea to the merge with what can
  stop a change, and what the harness is made of. They live in `communication/diagrams/`, so projects do not receive
  them. `docs/diagrams/cycle.*`, which the first one replaces, is gone: the next sync removes the unmodified copy
  from `.harness/docs/diagrams/`.
  **Action**: none, unless one of your own pages shows `.harness/docs/diagrams/cycle.svg`: copy it first.

- **Deferred review fixes** (#292, #326, #331, #345, #348)
  The three claim readers (flow report, orchestrator state, status reconcile) read a comment's first line the same
  way: leading blank lines are ignored. `issue-reconcile.py` now reads it from `flow-metrics.py`, vendored next to it,
  and exits 2, saying so, when that file is absent, older or broken.
  The missing-`harness-pr.yml` note now says to sync after a copy by hand, and the bold one of the `harness-sync.yml`
  template follows the script, so `exclude` silences both (absent too without a `harness.yml`); copy the template
  again to get that. Known limit of the `types:` note: a `pull_request` flow mapping nested under `with:` adds it too.
  Merge gate: the out-of-scope `pending` status says how to unblock it. Since 1.1.0, a project without
  `integration_branch` in `.harness/config.json` has the status scoped by the workflow's `ref` input, then the default
  branch: a failing gate on a PR to another branch publishes no red, so check that key. The `flow` note reads block
  scalars and quoted keys, honours `exclude` and names an unknown `branch_model`.
  Correction cycles: a negative review of an approved head answered by `nits:` counts; `/cycle-go` takes a whole
  number; a title such as "Details of what I verified" is not a findings section. Known limits: an all-bold line closes
  the findings section; the State prints `not counted` where the gate prints a partial count.
  Leftovers check: in a fork, a branch with an open PR in the parent or root repository is not listed, nor any branch
  when one of the two is not said. It needs the vendored `.harness/hooks/guard-git.py`.
  **Action**: run `harness-sync.sh`; a project that excludes `.harness/scripts/flow-metrics.py` removes that
  exclusion to keep the reconcile job.

- **Merge gate: the correction cycle a PR is on, and a warning past the bound** (#325)
  The bound of 3 cycles lived in prose only, and this repository passed it unnoticed. `merge-gate.py` now prints
  `correction cycles: N of 3`, counted from the reviewed heads, and warns from the 4th cycle until a PR comment
  `/cycle-go <cycle> <reason>` (permission: `merge_gate.override_permission`) records the operator's go. Never a block:
  answer, exit code and status are unchanged. `orch-state.py` shows the count of the 20 newest open PRs, drafts
  included; `/lot-finish` and `/review-round` read it before a fix. A go covers
  the one cycle it names. `Replaces #n` in a PR body carries the count over.
  A number too long to be one, in a PR body or a comment, no longer stops the gate, the State or the dashboard.
  Command and key are not covered by the stability promise yet.
  **Action**: none. Another bound: `merge_gate.max_cycles`; `0` switches it off.

- **README check: a hand-written progress block is reported** (#324)
  `readme-check.py` accepted any table between the `harness:` markers, so a table typed by hand could contradict the
  issues unseen. It now warns, without failing, when the block does not have the shape `readme-progress.py` writes. New
  value `"readme": {"progress": "manual"}` for a table that is written by hand on purpose:
  `readme-progress.py` neither rewrites it nor compares it (so neither do the doc steward and the weekly audit). Any other value than `true`,
  `"manual"` or `false` is refused. The seeded README template uses the generator's columns.
  **Action**: on the warning, run `readme-progress.py`; a project that tracks its lots outside GitHub issues sets
  `"progress": "manual"`.

- **README progress: a started lot is never "to do"** (#324)
  `readme-progress.py` showed `⚪ to do` on a lot with closed sub-issues when nobody was on the remaining ones (10 of
  12 closed read as not started). Such a lot is now `🔵 in progress`, the rule milestones already followed; the
  `(n waiting)` count is kept, and in review, blocked and on hold still come first.
  **Action**: none; the next run of `readme-progress.py` may rewrite some rows, and `--check` reports them until then.

- **AI review: a PR can no longer hide its diff from the `claude-code` engine** (#320). `ai-review.yml` overrides the
  PR's `.gitattributes` in the runner's clone, gives the agent the base by its full ref name, keeps a submodule that
  `.gitmodules` says to ignore in the diff (also with `engine: api`), and asks for the changes it could not see under
  "Unverified"; what can still be missing is listed in `docs/REVIEW-SERVICE.md` §4.
  **Action**: the one of "the `claude-code` engine takes its instructions from the base branch" (#350), nothing more.

- **AI review: a comment can no longer choose where the `claude-code` review starts** (#320). Security fix. Affected:
  repositories that use `ai-review.yml` with `engine: claude-code` (the default), v0.4.0 to v1.1.0; `engine: api` is not
  concerned. The agent took the last reviewed commit from any PR comment, so anyone able to comment could make the
  advisory review skip commits. The merge gate is not affected: it asks for the adversarial verdict, not this one. The
  workflow now chooses the starting point, from a review comment of `github-actions[bot]` that was never edited, and
  never from the review of a diff that `engine: api` had truncated; what stays possible is in `docs/REVIEW-SERVICE.md`
  §4.
  **Action**: the one of "the `claude-code` engine takes its instructions from the base branch" (#350), nothing more.

- **Merge gate: a `nits:` commit names the findings it answers** (#316)
  Only the size of a `nits:` commit was checked, so an unrelated small change could ride on an approval. Write
  `nits: [1, 3] <what>`, with the numbers of the approving verdict: the gate checks that each exists there. A bare
  `nits:` commit still keeps the approval, with a warning; the bounds (3 files, 20 lines) do not change.
  Reviewers number each finding once, in one Findings list or table (REVIEW-ROUNDS §Traceability). The key is not
  covered by the stability promise yet.
  **Action**: none. `merge_gate.nit_findings`: `"require"` refuses a commit that names no finding of the verdict,
  `"off"` returns to the size-only check.

- **Skill and agent frontmatter is strict YAML, and the seeded CodeRabbit settings leave the PR description alone** (#296)
  Eight descriptions are quoted, words unchanged, so that a strict parser reads them; `lot-start` writes `ID` and
  `TYPE/SHORT-NAME` instead of angle brackets; `check-framework.py` refuses a regression. The seeded
  `.coderabbit.yaml` sets `reviews.high_level_summary: false` (#336): the bot's summary no longer edits a ready PR.
  **Action**: run `harness-sync.sh`. A `.coderabbit.yaml` you already have is never rewritten: add
  `high_level_summary: false` under `reviews:`. To keep the summary in the description, set it to `true`; the
  frontmatter fix has no switch.

- **The security workflow no longer pulls from Docker Hub: Semgrep from PyPI, Trivy from ghcr.io** (#270)
  `security.yml` pulled `semgrep/semgrep` and `aquasec/trivy` anonymously from Docker Hub, which answers
  `429 Too Many Requests` on GitHub-hosted runners, so the check could fail before scanning anything. Trivy 0.62.1 is
  now the same image from `ghcr.io`, pinned by digest. Semgrep 1.122.0 is installed from PyPI, in the runner's own
  Python 3.12 (no new action), with a hash lock of the image's package set (rpds-py raised past a yanked version). A
  failed download or digest, or no Python 3.12, is a red job that says nothing was scanned; findings, exit codes,
  inputs and the job name are unchanged, local rules paths under `/src` included (write `/src/rules`, not
  `../src/rules`, which now fails), and `semgrep: false` or
  `trivy: false` still switch a scan off. Also: actionlint's version and sha256 are written once, in
  `docs-security.yml`, which `scripts/actionlint.sh` reads (#271); `local-check.sh` accepts `<tool>>=<version>` and
  the harness's own requires `shellcheck>=0.11` (#335).
  **Action**: run `/harness-update` to the release that carries this change; it moves your pin of the reusable
  workflows. A self-hosted runner also needs Python 3.12 (`docs/CI-BUDGET.md` §3). An existing
  `scripts/local-check.sh` is not rewritten: copy the new engine part to use versioned tools.

- **Workflows lint without anonymous Docker Hub pulls: `docs-security.yml` installs the actionlint release binary** (#268)
  The reusable `docs-security.yml` ran actionlint from the Docker Hub image `rhysd/actionlint`; anonymous pulls from
  GitHub-hosted runners fail with `429 Too Many Requests`, so the check of every calling project could fail before
  linting. It now downloads the pinned actionlint 1.7.7 release binary from GitHub Releases and verifies its SHA-256
  before running it (the `run:` blocks are checked with the runner's shellcheck). `scripts/actionlint.sh` does the
  same for this repository's CI; `scripts/local-check.sh` uses an `actionlint` and a `shellcheck` on PATH and reports
  INCOMPLETE without either, never green.
  **Action**: run `/harness-update` to the release that carries this change; it moves your pin of the reusable
  workflows. Only if the 429s block you before that release, pin `docs-security.yml` by hand to a `master` commit with
  the change. A project with its own `local-check.sh` that runs actionlint through docker can install the `actionlint`
  binary and run it directly.

## 1.1.0 — 2026-12-22

🔴 **Updating from 1.0.0 or earlier takes manual work**, which a MINOR normally does not. The PR jobs move to a new
workflow file so that a label or a text edit no longer blocks a ready PR (#313), and the README header is now checked
by default (#322). Both are recorded in
[BRANCHING-RELEASE §Recorded deviations](docs/BRANCHING-RELEASE.md#recorded-deviations).

**Before you start**: if `.harness/config.json` sets `merge_gate.status_check: false`, take `merge-gate` out of your
required checks. The setting now works, and a required status that is never posted blocks every merge (#299).

Then, in one PR (the weekly sync's PR will do), in this order; the entries below have the details:

1. Copy `templates/.github/workflows/harness-pr.yml` from the harness at `v1.1.0` to `.github/workflows/`, with your own
   `with:` values. On branch model B, set `flow: ""` in its `pr` job. If your `harness.yml` has an active
   `workflow_run` trigger, uncomment it in the copy with your own CI workflow names (#313, #312).
2. **Then** sync, from a clean clone of the harness at `v1.1.0`: `<clone>/scripts/harness-sync.sh --target . --skip-seed`.
   It pins the references of both workflow files to the release's commit; check that they show a commit SHA, not
   `@v1.1.0` (a clone with local changes, or a file listed under `exclude`, is not pinned). Run it again if you copy
   the file after a sync: an unpinned copy turns the `docs` job red.
3. In your `harness.yml`, delete the `pr`, `gate` and `steward` jobs and cut the triggers down (#313).
4. Run `python3 .harness/scripts/readme-check.py`. A README created from the 1.0.0 template fails it, and the `docs` job
   with it, until its header follows the new template or `"readme": {"header": false}` is set (#322). An unknown
   `readme.architecture` value is refused too (#303).
5. Optional: copy `templates/.github/workflows/harness-sync.yml` over yours to get the fixes of the weekly sync; no sync
   updates that file (#299).

**Check afterwards**: `integration_branch` in `.harness/config.json` names your real integration branch, or a failing
merge gate may post no status (#312); and a green `AI review` check no longer means that a review ran (#329).

- **A refused AI review is a warning with its cause, not a red check** (#329)
  With `engine: claude-code` (the default), a run that failed (billing, credential, rate limit, overload, outage) ended
  `ai-review.yml` red with no cause in the log. It now ends with a `::warning::` and a job summary line that say no
  complete review is confirmed for the head and give the error text of the action's execution file (bounded, escaped, credentials redacted,
  never the prompt); a billing refusal points to `engine: api`. Every failure of that step is treated so, a turn limit
  and what the action refuses before calling Claude (a permission of the caller, a bot actor) included: their cause
  stays in the step's error annotation. A run cancelled by the job's 20-minute timeout gets no warning.
  `doc-steward.yml` is unchanged.
  The merge gate is affected: its CI line judges every check run on the head, so such a failure used to make it say
  "not ready" and no longer does (`orch-state.py` and `flow-metrics.py` see it as passed too), and none of its lines reports the missing code review. The adversarial review
  verdict on the head is asked for as before. The verdict of the AI review is its comment: a green check without one
  is not a review.
  **Action**: if you relied on the red `AI review` check to hold a merge (the gate's CI line, or a ruleset that
  requires the check, which REVIEW-SERVICE.md advises against), look for the `**AI review (…)**` comment naming the head
  before merging, and for the warning on the run: with the warning, the comment does not prove a complete review, so get
  one that completes.

- **`readme-check.py` checks the header's shape; Belayline's README follows it** (#322)
  A new `header` check (on by default) reports, each as its own rule: a title that is not a centred `<h1>` (`title`),
  the banner `docs/assets/header.*` or `banner.*` placed after the title (`banner`), a header without a link to the
  licence file or a licence badge (`licence`), a badge outside a centred block, row or table (`row`), a badge outside
  a link to its evidence (`links`), more than 8 badges on one row (`max`). README-STANDARD §1-2 stated these rules
  and nothing checked them. This repository's README now has that header; its banner is `docs/assets/header.png` (was
  `banner.png`), its "Contents" section is a `## Source map` with the house-style markers, and the cycle and Overflow
  diagrams are followed by the same facts in text.
  **Action**: on update, a consumer README with a bare `# Title`, its banner under the title, bare or unlinked badges,
  no licence line or more than 8 badges on a row gets errors from `readme-check.py` until its header follows
  `templates/README.md.template`. To keep a rule off, set it in `.harness/config.json`: `"readme": {"header":
  {"licence": false}}` (a repository without a licence), or `"header": false` for all six.

- **A PR's text or labels no longer decide its required checks** (#313)
  Editing the title, the body or the labels of a ready PR started a `harness.yml` run where the `docs`, `security`,
  `rules` and `review` **caller** jobs skipped themselves; a skipped caller publishes no `caller / called` check run,
  and that run, being the latest check suite of the workflow, superseded the green one: `security / …` and
  `docs / …` fell back to "Expected — waiting for status to be reported" and the PR stayed `blocked` with everything
  green. Moving the guard into the reusable workflows was tried and **rejected**: a job skipped there still
  publishes its check run, with conclusion `skipped`, which GitHub counts as successful — so a label on a PR whose
  `security / SAST · SCA · secrets` was red or still running would have published that context green in a newer
  suite and satisfied the ruleset. That is fail-open on a security scan, triggerable by anyone who can add a label,
  and the harness already refuses it for its own gate (`flow-metrics.py`, `latest_runs`: a `skipped` run never
  supersedes a run that ran, #249/#280).
  The fix is the split. `templates/.github/workflows/harness.yml` keeps the jobs that produce required contexts
  (`docs`, `security`, `rules`, `review`) and its `pull_request` trigger now lists **code actions only**
  (`opened`, `reopened`, `synchronize`, `ready_for_review`): no run of it exists for a label or a body edit, so
  nothing can supersede anything, and nothing is paid either. A new seeded
  `templates/.github/workflows/harness-pr.yml` takes the full `pull_request` list, `issue_comment` and the weekly
  `schedule`, and holds the three jobs that must see those actions — `pr` (ledger label, body lines), `gate`
  (`review: bypass` label, post-merge record) and the opt-in `steward` (`closed` + merged, weekly audit). It owns no
  required check. No job key is in both files, so no two workflows publish the same check name
  (CONVENTIONS.md §Pull requests), and no context changes name: `docs / …`, `security / …`, `pr / …`, `gate / …`
  and the `merge-gate` status are all as they were.
  Measured on run `50803878670` of this repository, 2026-12-21: a job with steps reports `skipped` in 0 s while a
  skipped caller publishes nothing at all. The reusable workflows are back to their 1.0.0 conditions, except
  `pr-hygiene.yml` and `merge-gate.yml`, whose open-PR and merged-only guards moved off the caller so that
  `pr / …` and `gate / …` stay published on every PR event — which is also why ADOPTION.md now says **not** to
  require those two contexts; require the `merge-gate` status instead.
  `scripts/tests/test_required_checks_metadata.py` fails if a required context is produced by a workflow a metadata
  action can start, if a caller job reads `github.event.action` at all (through a `needs:` chain included) unless it
  runs only after the fact, or if the two template files drift back together. It reads `types:` in all three YAML
  forms — including `pull_request: {types: [...]}` — and raises rather than assuming the default.
  ADOPTION.md states the rule, the measurement and the promotion-PR exposure; CONVENTIONS.md §Pull requests reads
  `blocked` with every check green as a missing context rather than a missing approval; BRANCHING-RELEASE.md records
  that which seeded file a job sits in is part of the stable surface.
  🔴 **This MINOR asks you for manual work, which a MINOR normally does not.** Moving jobs between seeded
  workflow files is a MAJOR under BRANCHING-RELEASE.md; this release does it anyway, on purpose, and that
  deviation is recorded there under § Recorded deviations with its reason.
  **Action**: two steps, in this order, both in the same PR. Neither is optional if you require `docs / …`,
  `security / …` or `rules / …`; doing neither leaves you exactly where 1.0.0 left you, bug included.
  1. Bring the `@vX.Y.Z` references of your `.github/workflows/harness.yml` to this release, and **copy
     `templates/.github/workflows/harness-pr.yml` from the harness to `.github/workflows/harness-pr.yml`
     yourself**. No automatic sync creates that file: the weekly `harness-sync.yml` always calls
     `harness-sync.sh --skip-seed`, and it has to — seed mode is all-or-nothing and would also re-create every
     other project file you deleted or never took (`README.md`, `CONTRIBUTING.md`, `docs/DECISIONS.md`, the
     architecture diagrams, `.github/repo-settings.json`…). The repository variable `HARNESS_SYNC_WORKFLOWS` only
     lets that sync rewrite the `@vX.Y.Z` references of the workflow files you already have.
     **Your next sync PR says so**, even on a 1.0.0 `harness-sync.yml`: that workflow clones the harness at the
     new tag and runs **that release's** `harness-sync.sh`, then pastes its log into the PR body — and the script
     names the missing `harness-pr.yml` on its stdout, in both states of `HARNESS_SYNC_WORKFLOWS`. It is a line
     inside the log's code fence, not a bold paragraph: the 🟠 notes outside the fence are printed by your own copy
     of the workflow, so those appear only once that copy comes from 1.1.0 or later.
     To have the script do the copy, run it yourself, from a clone of the harness:
     `<clone>/scripts/harness-sync.sh --target .` (or `--ref v1.1.0`), with no `--skip-seed` — that is the same
     run as `/harness-update` and as ADOPTION's manual update, and it also re-creates **every** other seeded file
     you deleted or never took, with the same all-or-nothing cost. To keep those out, list them under `exclude` in
     `.harness/config.json` before the run. Check that `.github/workflows/harness-pr.yml` exists before you start
     step 2. After a copy by hand, run the sync (`--skip-seed`): it pins the copy's references to the commit, which
     the `docs` job (zizmor `unpinned-uses`) requires.
  2. In your own `harness.yml` — a seeded project file the sync never rewrites:
     - remove `edited`, `labeled`, `unlabeled` and `closed` from the `types:` of its `pull_request` trigger,
       leaving `[opened, reopened, synchronize, ready_for_review]`, and remove the `issue_comment` and
       `workflow_run` triggers if you had them. `workflow_run` is commented out in the new file: enable it there first,
       with your CI workflow names, or a required `merge-gate` stays `pending` after CI until the next PR comment;
     - delete the `pr`, `gate` and `steward` jobs from it — they are now in `harness-pr.yml`, with the same keys,
       the same inputs and the same check names; copy your own `with:` values across (`flow`, `ledger-label`,
       `lanes`, `batch-prefix`, `ref`, the steward's model and secrets). `steward` is commented out there: uncomment
       it if you had it enabled. A job of your own that runs on a removed event moves to that file too, or it stops
       running without a word;
     - delete `&& !contains(fromJSON('["edited", "labeled", "unlabeled", "closed"]'), github.event.action)` from
       the `if:` of each job you enabled among `docs`, `security`, `rules` and `review`, leaving
       `if: github.event_name == 'pull_request'` (`security` keeps its weekly `schedule` clause).
  Do not stop between the two steps. With `harness-pr.yml` in place and `harness.yml` not yet cut down, `pr` and
  `gate` run twice on every PR: two `pr / Flow, issue, changelog` check runs, and the two `gate` jobs share
  `merge-gate.yml`'s concurrency group with `cancel-in-progress`, so one of them shows up cancelled. The copied
  `pr` also carries the template's model-A `flow` value, not yours, until you bring your `with:` across.
  Step 1 without the file copy (references only) changes nothing you can see: your `harness.yml` still carries the
  metadata actions, so the bug stays exactly as it was — your sync PR goes on naming the missing file, and the
  separate note on a `types:` still carrying the metadata actions needs a `harness-sync.yml` of 1.1.0. Step 2
  without the file is the worst of the three: no PR hygiene and no merge gate run at all, so no
  `merge-gate` status is posted on any PR and, where you made that status a required check, every merge is blocked.

- **Model B projects get no model A branch flow; a comment no longer turns a promotion PR red** (#312)
  The seeded `harness-pr.yml` carried the model A `flow` whatever the project's `branch_model`, so on model B the
  `pr / Flow, issue, changelog` check refused PRs to `master` or `main` as `forbidden flow`. `harness-sync.sh` now
  empties `flow` when it creates that file on `branch_model` B (model A: unchanged). Every run of the sync also names,
  in `harness-pr.yml` or in an older `harness.yml` that still holds the `pr` job, a `flow` that contradicts
  `branch_model` (model A pairs on B, an empty flow on A), without changing its exit code, and the failing check says
  what to edit. From #299: the template's `issue_comment` and `workflow_run` triggers carry a reasoned
  `zizmor: ignore[dangerous-triggers]`, so a first sync no longer turns the docs job red. The `merge-gate` status is
  now scoped to PRs into the integration branch, `hotfix/*` PRs and batch slices: on any other PR, a `develop → beta`
  promotion for one, only a real green is published, never a red status (a status already on the head becomes
  `pending`); where `merge-gate` is required on such a branch, the merge still waits for a green or a
  `/merge-override`.
  **Action**: on branch model B (`.harness/config.json` › `branch_model` is `B`), open a PR that sets `flow: ""` in the
  `with:` of the `pr` job: in `.github/workflows/harness-pr.yml`, or in `.github/workflows/harness.yml` if your `pr`
  job is still there (before the #313 move). The sync never rewrites that value. If you copy
  `templates/.github/workflows/harness-pr.yml` by hand, set it to `""` in the copy. On model A, nothing to change.
  Check that `integration_branch` in `.harness/config.json` names your real integration branch: the merge gate reads
  its scope from it. If `zizmor` fails on your own `harness-pr.yml` or `harness.yml` at the `issue_comment:` line, add
  `# zizmor: ignore[dangerous-triggers]` at the end of that line, with the reason in a comment above. The pin bump of
  `merge-gate.yml` and `pr-hygiene.yml` brings the rest.

- **README template in the house style; unknown `readme.architecture` value refused** (#303)
  The seeded `README.md` gets a commented banner slot, a centred title and tagline, one centred row of badges linked
  to their evidence, `## How it works` with the diagram and the same facts as text, and a `## Source map`.
  `readme-check.py` ignores images inside HTML comments and refuses an unknown `architecture` value (such as
  `"ascii"`, which was silently checked as `"excalidraw"`). The banner is `docs/assets/header.png`; `banner.svg` and
  `banner.png` stay accepted (CONVENTIONS §Repository identity, doc steward, `check-framework.py`).
  **Action**: a project whose `.harness/config.json` sets `"readme": {"architecture": "ascii"}` (or any value other
  than `"excalidraw"`, `true`, `"any"`, `false`, such as `null` or `""`) gets an error until it picks one: `"excalidraw"`,
  `"any"` (any image or a Mermaid block) or `false` (an ASCII diagram in a code block is not checked). The seeded
  template applies only to new READMEs; its CI badge links to the workflow's runs page through a `WORKFLOW_FILE`
  placeholder.

- **Merge-gate opt-out and harness-sync edge cases** (#299)
  `merge_gate.status_check: false` now switches the `merge-gate` status off: `merge-gate.yml` read it with jq's `//`,
  which treats `false` as missing. In the `harness-sync.yml` template, only a PR from a branch of this repository counts
  as the sync PR of a tag (a fork's PR from a same-named branch no longer stops the sync); only an open PR acknowledges
  a tag for good: a merged PR whose tag is no longer in `.harness/VERSION` (reverted) is offered again, and a PR closed
  without merge stays quiet for the weekly schedule but is offered again by a manual run of the workflow, both from a
  fresh `chore/harness-sync-<tag>-<run id>` branch; when the branch exists without a PR, the PR body says an earlier
  run built it and no longer claims this run's log. The `CLAUDE.md` block lists `/compliance-review` only when the
  skill is vendored (`compliance` is not `[]`).
  **Action**: the opt-out fix comes with the `merge-gate.yml` reference, in `harness-pr.yml` since #313 (in `harness.yml`
  before): `harness-sync.sh` moves it, or the weekly sync when the repository variable `HARNESS_SYNC_WORKFLOWS` is
  `true`. The fixes of `harness-sync.yml` come only by copying `templates/.github/workflows/harness-sync.yml` over your
  own: it is a seeded file, which no sync rewrites. For the `CLAUDE.md` block, run `harness-sync.sh`: the block is
  rewritten. A project that set `merge_gate.status_check: false` and saw the status
  anyway will now see it off. If that project also lists `merge-gate` in the required checks of its ruleset or branch
  protection, **every merge will be blocked** (the required status is no longer posted): remove `merge-gate` from the
  required checks, or set the key back to `true`.

- **`engine: api` for the doc steward and the AI review: the Messages API instead of Claude Code** (#272)
  Some Anthropic credit (a promotional "API credit") pays for the API but not for Claude Code: `doc-steward.yml` and
  `ai-review.yml` then failed with `billing_error`. Both take a new input `engine` (default `claude-code`, unchanged);
  `api` calls `POST /v1/messages` directly through the new vendored `.harness/scripts/claude-api.py`, with
  `ANTHROPIC_API_KEY` or keyless federation, its token renewed during a long pass (not
  `CLAUDE_CODE_OAUTH_TOKEN`). Steward: one call per file a `Docs:`
  line names, the reply (whole file, `NO_CHANGE` or `UNPLACED`) parsed and written to that Markdown file only, with
  caps on files, size, tokens and time. Review: one call over the diff, rules and script read from the base branch,
  one comment per head. A failure is a warning, never a red run; the steward lists what it did not update as
  unplaced.
  **Action**: none (opt-in). To use it: sync the harness (the script is vendored), then add `engine: api` to the
  `review` job of `harness.yml` and to the `steward` job of `harness-pr.yml` (REVIEW-SERVICE.md §4).

## 1.0.0 — 2026-12-19

First stable release: from now on, a change to the stable list that makes a project do more than move its pin and
run `harness-sync.sh` needs 2.0.0. What is stable and what is not covered:
[BRANCHING-RELEASE §Stability from 1.0.0](docs/BRANCHING-RELEASE.md#stability-from-100).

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
  once the pinned harness version is 1.0.0 (an older pin does not know the new input and
  fails on it); until then `require_token` keeps working, and still does afterwards, deprecated.

- **The adoption guide matches the surface 1.0.0 freezes** (#284)
  `docs/ADOPTION.md` now lists every `.harness/config.json` key a vendored script reads (`merge_gate.accept_nits`,
  `status_check`, `override_permission`, `verdict_permission`, `bypass_label`, `no_review_paths`,
  `review_required_paths`, `ci_health`, `readme`, `compliance`), says that `branch_model` and `language` are read by
  prose and agents only, and lists `compliance-plan.py`, `readme-check.py`, `diagrams-render.py`, `doc-links.py`,
  `tests-ran.py` and `repo-settings.py` among what the project receives, with every seeded file. The label reconcile is no longer said "not
  shipped": `issue-reconcile.yml` ships; the relay carries a commented `reconcile` job (`schedule`, `workflow_dispatch`). The adoption and update
  commits read `Belayline: adopt <tag>` and `Belayline: update to <tag>`. `SECURITY.md` supports the latest 1.x. A test
  fails when a config key read by a script or workflow is missing from the guide.
  **Action**: none.

- **Reviews: security-finding details have a defined place, and the strip fails closed** (#283)
  The nine `compliance-*` agents answered "GAPS — security finding, detail sent privately" without saying where the
  detail went, so it could be lost or end up in the public verdict. They now wrap the verdict, `Agent:` line
  included, between `=====BEGIN VERDICT=====` and `=====END VERDICT=====` and put the detail after the end marker
  under "Private details", as `adversarial-reviewer` does; the other findings stay in the block. `/compliance-review`
  posts only the verdict block, posts nothing from an output missing a marker and asks again, and hands the private
  details to the operator (or SECURITY.md), never to the PR, an issue, a commit or a log; with neither, it stops and
  writes the detail in no artefact. `docs/REVIEW-ROUNDS.md` §Traceability holds the rule for both paths: the standard
  adversarial instruction (`docs/ORCHESTRATION.md` §3), `/lot-finish` and `docs/COMPLIANCE.md` (company agents)
  follow it, and the AI review workflow no longer claims a detail was "sent". A test pins each of these.
  **Action**: run `scripts/harness-sync.sh`; a project that overrides a compliance agent, or has a company agent,
  adds the markers and the "Private details" section to it.

- **Merge gate and orchestrator state: overlapping runs, unordered runs, loose verdict headings, indented fences**
  (#280). Follow-ups of the round-2 review of #273, all on the side that could answer "may merge" too early.
  A run now supersedes a run of another check suite only when it started after that run ended: two workflows with a
  job of the same name, fired together, overlap and are both judged (a draft failure, then "Ready", still passes,
  #249); when a completed run has no `started_at`, every run that ran is judged, in any order. `orch-state.py` judges
  the same runs as the gate (the rule is shared in `flow-metrics.py`): before, any old failed run showed "CI red" on a
  PR the gate let through. A verdict heading of another shape (`**Adversarial review — round 2**`, a colon or text
  after the parenthesis) is read when a line of its block starts with a verdict word (UNREADABLE when the final line
  is not readable); a bare `**Adversarial review**` label alone is still no verdict. A fence indented 4 spaces or
  more at top level is an indented code block, as on GitHub (CommonMark), so it no longer hides what follows.
  `merge_gate.merge_method` stays out of the template's `config.json` (the method is the repository's choice; see
  ADOPTION).
  **Action**: give each job that runs on PRs a unique name across workflows (CONVENTIONS §Pull requests); otherwise
  none.

- **Scripts that write to GitHub declare their JSON body** (#274)
  `issue-reconcile.py`, `doc-steward.py`, `merge-gate.py`, `orch-state.py` and `repo-settings.py` sent a JSON body
  without a `Content-Type`, so urllib declared a form type. github.com tolerates it, the agent proxy of a cloud
  session answers `415 Request bodies must declare Content-Type: application/json`: `issue-reconcile.py --apply`
  stopped after 68 of 71 changes. They now set `Content-Type: application/json` when, and only when, they send a
  body. A test builds each script's real request and checks the header with and without a body.
  **Action**: none (run `scripts/harness-sync.sh` at the next sync to receive the five scripts).

- **The Xcode handoff line is printed only for a project with an Apple target** (#267)
  The session-start hook printed "Cloud session (Linux): no Xcode build here… handoff to the Mac" in every cloud
  session, noise for a project with no Apple target. It now prints it only when an `*.xcodeproj`, `*.xcworkspace`,
  `Package.swift` or `project.yml` exists at the repository root or one level below. A test covers both cases.
  **Action**: none for a project with an Apple target; a project without one stops seeing the line at the next
  `scripts/harness-sync.sh` (vendored copy).

- **Reviewer prompts no longer cap the verdict's size** (#266)
  A prompt audit flagged fixed output sizes as undersized budgets: on a large diff a cap ("under 300 words" in
  `adversarial-reviewer`, "under 400 words" in the nine `compliance-*` agents, "report in 5 lines" in `/lot-start`)
  pushes the model to merge or drop findings. The caps are gone; each finding gets what the author needs to act on it
  and no more, sized by that, never by a count, and the verdict keeps its format. `docs/USAGE.md` §6 documents how to
  run `/doctor prompt-audit` on the harness (path, read-only flags, git version), and a test fails if a word cap comes
  back.
  **Action**: none; wording only. A project that wants a size limit sets it in its own reviewer override.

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

- **`readme-progress.py` handles lots tracked as one issue** (#256)
  An epic with no sub-issue used to render as `⚠ no sub-issue` 0/0, so a project with one `type: epic` issue per lot
  got a useless table. Such an epic is now a leaf lot: its state comes from the issue itself (labels, linked PRs,
  closed = 🟢 shipped), its progress shows 1/1 or 0/1, and closed lot epics stay listed. An umbrella epic whose
  sub-issues are all `type: epic` is no longer a row. Epics that have sub-issues are unchanged.
  **Action**: run `scripts/harness-sync.sh` at the next sync, then `readme-progress.py` to regenerate the block;
  a project that relied on the `⚠ no sub-issue` row will see its state instead.

- **A user-facing change must be reachable from the product's real entry point** (#250)
  Three screens of a consumer project passed TDD, two reviews and the merge gate yet could be opened only through a
  Debug launch argument; an engine test stood in for the UI criterion. METHODOLOGY §2 bis and §2 ter, `/intent`, the
  feature and task forms and `adversarial-reviewer` now require, for a change to what a user sees or does, a criterion
  that starts from the real entry point (release build, no debug flag or fixture), a test at each criterion's own
  level, and "reachable from the real entry point" in the definition of done. A screen and its entry point ship in the
  same issue; the reviewer reports a missing entry point; before asking the operator to act on a device, the
  orchestrator checks the path exists on the integration branch (ORCHESTRATION §4). New lesson L93. No UI automation is
  added to core.
  **Action**: none for a project with a user interface beyond running the next sync; a project without one writes
  "Not applicable (<reason>)" in the entry-point criterion, and one that disagrees records the override in its
  `AGENTS.md` "Harness overrides" section.

- **Merge gate: the latest run of each check decides** (#249). `merge-gate.py` read every check run on the head and
  reported CI red when any had failed, even when a later run of the same check on the same head had passed. A project
  whose CI fails a job on purpose while the PR is a draft (CI-BUDGET: no macOS run for a draft) stayed blocked after
  "Ready". Now a run superseded by a later one of the same check (same app and name; later `started_at`, then higher
  id) is not judged, cancelled runs included. A `skipped` or `neutral` run never supersedes a run that ran, a run that
  is not completed is always judged (CI not finished), and a run without `started_at` counts as the latest.
  Known gap: two workflows with a job of the same name are one check; the later run of the two decides.
  **Action**: none; a project that kept a local copy of the gate for this can return to the vendored one.

- **Merge gate: works without GraphQL, reads two-part verdicts, opt-in approval through conflict merges** (#243).
  When GraphQL is refused (sandboxed cloud sessions: HTTP 401/403/404/405/407 or a connection failure that is not a
  timeout), `merge-gate.py` reads the review threads from REST: a thread counts as answered when the PR's author
  opened or replied in it, a security thread stays open; before, the line stayed `unchecked` and no PR could pass.
  Known limit: such a thread stays answered after the reviewer writes again, when the author opened it, or when
  "security" appears only in a reply. The "may merge" line also prints the REST merge call, with the method of the
  new key `merge_gate.merge_method` (merge, squash or rebase; unset, `MERGE_METHOD` to replace). Verdicts (gate, dashboard, `orch-state.py`) may be a heading
  `**Adversarial review (<model>, <id>, round <n>)**` (the parenthesis is required) followed by a final line
  `APPROVED — head <sha>` or `APPROVED, with nits — head <sha>`; a heading without a readable final line is
  UNREADABLE and blocks; lines inside code fences no longer count, in either form (a fence closes only on a matching
  one; an indented code block without a fence is not recognised).
  New key `merge_gate.approval_survives_base_merges` (default false): a two-parent merge whose merged parent is on the
  base branch keeps the approval; nothing inside that merge commit is reviewed (a conflict resolution, a file added in
  it), and an octopus merge still needs a new verdict.
  **Action**: none. A project that kept a local copy of the gate for these (cloud sessions, two-part verdicts) can
  return to the vendored one; set `approval_survives_base_merges: true` only if conflict resolutions need no review.

- **Vendored scripts keep their executable bit** (#223)
  Six scripts of the harness were stored without the executable bit in git, so a project that synced them failed
  pre-commit's `check-shebang-scripts-are-executable` and could not run `./script.py`. They are now mode 100755, and
  `harness-sync.sh` makes a vendored file executable when its source is, or starts with `#!`, even if the source lost
  its modes (archive, `core.fileMode false`), whatever the umask. A test fails when a tracked file with a shebang is
  not 100755.
  **Action**: run `scripts/harness-sync.sh` at the next sync: it restores the bit on the scripts already vendored
  (`--check` lists them as `(executable bit)`); the lock does not change.

## 0.11.0 — 2026-12-17

- **Internal (harness repository only): CodeRabbit review requested once per ready PR** (#261)
  Under 10 stars CodeRabbit skips every automatic review. `.github/workflows/coderabbit-trigger.yml` posts
  `@coderabbitai review` once when a PR becomes ready (opened ready, marked ready, reopened), never on later pushes,
  with the owner's token `CODERABBIT_TRIGGER_TOKEN` (CodeRabbit ignores `github-actions[bot]`); without the secret it
  prints a notice, and it never fails. Drafts, forks and Dependabot are skipped. The harness repository also gets a
  root `.coderabbit.yaml` from `templates/.coderabbit.yaml`. This workflow is not vendored: the opt-in workflow for
  adopting projects stays #251. Nothing changes for a project.
  **Action**: none.

- **Keyless Claude auth (workload identity federation) in `ai-review.yml` and `doc-steward.yml`** (#259)
  Optional inputs `anthropic_federation_rule_id`, `anthropic_organization_id` and `anthropic_workspace_id` (default
  empty): with the rule and organization set, the job exchanges its GitHub OIDC token for a short-lived Anthropic
  token and the `ANTHROPIC_API_KEY` / `CLAUDE_CODE_OAUTH_TOKEN` secrets are not passed to the action (a static
  credential would win over federation); only one of the two set, the job fails. The credentials check counts
  federation; `ai-review.yml` now skips with a notice when no credential is set instead of failing in the action, and
  the doc steward skips a merged fork PR whatever the credential. Setup: REVIEW-SERVICE.md §Keyless auth (WIF).
  **Action**: none. To go keyless, create the federation rule, set the repository variables
  `ANTHROPIC_FEDERATION_RULE_ID` and `ANTHROPIC_ORGANIZATION_ID`, and pass them to the `review` and `steward` jobs,
  which keep `id-token: write`.

- **`/unclaim` is a synonym of `/release` for claims** (#255)
  An agent proxy can rewrite a line-start `/release` in a comment, so a cloud session could not hand a claim back.
  `issue-reconcile.py`, `orch-state.py` and `flow-metrics.py` now replay `/unclaim [<id>]` like `/release [<id>]`
  (bare, or with the holder's id; another id is ignored); the docs, the `lot-start` and `lot-finish` skills and the
  label description name both. Nothing changes for projects that keep using `/release`.
  **Action**: none. A project with its own claim bot adds `unclaim` to its command pattern; one that does not want it
  removes `unclaim` from the one alternation of each `RELEASE_RE`.

- **LESSONS L46: a `@mention` posted with `gh api` from a cloud session was seen to arrive intact** (#253, one
  test). The alteration depends on the posting path, not on the cloud: agents read the stored comment back and hand the request to the
  operator only when the mention came out altered. CodeRabbit ignored a request posted with `GITHUB_TOKEN`
  (`github-actions[bot]`). `review-round` step 7, REVIEW-ROUNDS, REVIEW-SERVICE §5 and CONVENTIONS updated.
  **Action**: none.

## 0.10.1 — 2026-12-10

- **`ai-review.yml` and `doc-steward.yml` pin Claude Code's permission mode** (#246): `claude_args` now passes
  `--permission-mode default`. `anthropics/claude-code-action` runs Claude in auto mode by default, where
  `--allowedTools` is no longer a strict list (the action's `docs/usage.md`: "Opt out if your workflow relies on
  `--allowedTools` as a strict list"); the doc steward, which has `contents: write`, is the one that matters
  most. A test (`scripts/tests/test_claude_permission_mode.py`) fails when a `claude-code-action` step has no
  explicit `--permission-mode`. **Action**: none (the workflows are reused by tag).

- **Repo settings: `merge-gate` as a required check, source pinned to GitHub Actions** (#236): when a ruleset of
  `.github/repo-settings.json` lists `{ "context": "merge-gate" }` in its `required_status_checks`,
  `repo-settings.py` sends it with `integration_id` 15368 (GitHub Actions), so a status of that name posted by
  someone with write access does not satisfy the check; a pin removed by hand is reported as drift. An
  `integration_id` written in the file is kept, other checks are sent as written, and a file without the entry gives
  the same plan as before.
  **Action**: none. To opt in, once the `gate` job sets the status on your PRs, add the entry shown in
  `docs/ADOPTION.md` §Repository settings "as code" (after updating the harness, so the vendored
  `repo-settings.py` pins it). Off: leave the entry out.

- **`security.yml`: Trivy reads a dated list of accepted advisories** (#229): new input `trivy-ignorefile` (path of
  a file of the repository, from its root; default empty: behaviour unchanged). When set, the SCA step runs Trivy
  with `--ignorefile /src/<path>`: Trivy runs in a container with the repository mounted at `/src`, so a
  `.trivyignore` at the root was never read. The step fails on a path outside the repository or a file that does
  not exist (Trivy skips a missing ignore file without a word). The file holds one advisory id per line, with a
  dated comment, the removal condition and an expiry `exp:YYYY-MM-DD`, and lists the same advisories as the
  project's audit exception (`docs/CI-BUDGET.md` §3). **Action**: none (a project whose security job is
  red on an accepted advisory may add the file and set `trivy-ignorefile`).

- **The intent lists the Test plan (TDD) everywhere** (#226): the issue steward, STEWARDS.md, ESSENTIALS.md and
  METHODOLOGY.md name the test plan among the parts of the intent, and the steward comments on an issue that lacks one
  (an issue created with `gh` or the API skips the form). The `task` form requires the field too, as `feature` and
  `bug` do (`Not applicable (<reason>)` stays allowed there). The test of #220 now reads the forms as YAML (unique
  ids, field position) with a narrow standard-library reader instead of a regex.
  **Action**: none.

- **Security: the merge gate trusts only verdicts and reports by a repository collaborator** (GHSA-4gq6-qgjg-rjxg):
  an adversarial verdict (review or comment) or a report comment now counts only when its author has at least
  `merge_gate.verdict_permission` on the repository (default `write`, read as the `/merge-override` permission is;
  a custom organisation role falls back to its base role); others are printed as ignored, and an author whose
  permission cannot be read, on the newest verdict or report, leaves that line `unchecked`. Affects 0.4.0 to 0.10.0.
  **Action**: update the harness (`/harness-update`). Optional: `.harness/config.json` ›
  merge_gate.verdict_permission (none, read, triage, write, maintain, admin; below `write`, on a public repository,
  anyone's verdict counts again).

## 0.10.0 — 2026-12-09

The merge becomes the place where the method is enforced: the merge gate runs as a commit status, keeps an approval across base merges and declared nits, and leaves the operator a bypass that is always recorded (`/merge-override <sha> <reason>`, `review: bypass` for human docs). Why: on 393 PRs of the projects that use
the harness, 8 % merged on a CHANGES REQUESTED and 7 % on a stale approval (measure in the comments of #230, step 1).
1.0 follows once this version has run in those projects for a while.

- **Label `review: bypass` for human-docs-only PRs** (#234): the merge gate accepts a PR without an adversarial verdict
  when every changed file (and a renamed file's former name) is a human doc (`merge_gate.no_review_paths`: README,
  `docs/*.md`, images under `docs/`) and none an agent or CI instruction (`review_required_paths`, any case); the
  `merge-gate.yml` workflow records the bypass on the PR, once per head; the dashboard counts these PRs apart.
  **Action**: none (the label arrives with the labels sync). Off: `.harness/config.json` ›
  merge_gate.no_review_paths: [].

- **Merge gate as a required check, with an annotated operator override** (#233): the reusable workflow
  `merge-gate.yml` sets the commit status `merge-gate` on each PR head (re-run on each PR comment) and records a merge
  made without the gate with a comment asking for the reason. `merge-gate.py` keeps an approval across a merge of the
  base and across `nits:` commits the verdict asked for (bounded), and accepts `/merge-override <sha> <reason>` from
  the operator (reason mandatory). The dashboard counts overrides and merges without the gate.
  **Action**: in `.github/workflows/harness.yml`, add the `issue_comment` trigger and the `gate` job from
  `templates/.github/workflows/harness.yml` (`ref:` your integration branch if it is not the default branch).
  Optional but advised: the `workflow_run` trigger on your CI workflows, so the status leaves "pending" when CI
  finishes instead of at the next comment. Then add `merge-gate` to the required checks of the integration branch,
  source GitHub Actions, if every merge must go through it. Commit nits as `nits: …`; an override names the head's
  sha. Off: `.harness/config.json` › merge_gate.status_check: false.

- **CI-BUDGET: the move to "Ready" can no longer lose its run** (#231): the §2 snippet puts the draft state in the
  concurrency group (`ci-<PR>-<draft>`). Before, a last push then "Ready" within seconds could start the draft run
  second, which cancelled the "Ready" run and left the macOS job skipped on a green head. Pushes still cancel each
  other within a state.
  **Action**: if the project's `ci.yml` follows the §2 snippet (one `concurrency` group per PR with
  `cancel-in-progress` and `ready_for_review` in the types), add `-${{ github.event.pull_request.draft || false }}`
  to its group key.

- **Optional Overflow integration** (#221): a public project can have its issues worked through Overflow (mutual-credit
  exchange of spare LLM capacity) with nothing changed in the harness. `docs/integrations/overflow.md` explains how an
  Overflow claim stays an ordinary claim, and `docs/integrations/overflow.labels.json` holds the label catalogs.
  **Action**: none.

- **Issue forms: an explicit Test plan (TDD) section** (#220): the `feature`, `bug` and `task` forms and `/intent`
  carry a `Test plan (TDD)` section between the acceptance criteria and the definition of done: the tests written
  before the code, their level and fixture, and why each is red today (`Not applicable (<reason>)` for a docs or
  settings task). METHODOLOGY.md lists it in the intent table.
  **Action**: none (`harness-sync.sh` brings the forms; issues already open keep their text).

## 0.9.0 — 2026-12-02

Large projects (epic #102), every part opt-in and off by default: lanes, drift brief and milestone gates (#206),
friction KPIs per PR (#208), batches by intent (#209), blast-radius guidance (#210), agent telemetry docs (#207).
Also: the repository-identity images rule is clarified (#166), and `/harness-update` and `/status-report` are
started by the operator only (#134). Read the **Action** lines below.

- **Blast radius and module boundaries, opt-in guidance** (#210): CONVENTIONS.md §Blast radius says how a project
  declares and checks module boundaries with its own tool (no new checker), the optional `Radius:` / `Size:` lines
  of a lot, how a large-by-nature change (decoder, migration, tree-wide rename) is cut, reviewed and merged (with
  batches when useful), and what to do when two green lots collide. No maximum size, no new label or check; the
  forward link left by §Batches now points to it. Docs only.
  **Action**: none.

- **Batches by intent, opt-in** (#209): one roadmap row (or epic) is delivered as small slices into a `batch/<key>`
  branch, then gets one intent review, one full CI and one merge into the integration branch. CONVENTIONS.md
  §Batches gives the procedure, the merge order inside a batch, what to do when two green slices break each other
  (freeze, the last merged slice's author fixes in a new slice, revert past the bound) and size and age as guidance,
  not caps. `pr-hygiene.yml` with `batch-prefix` names slices and batch PRs and, with `lanes`, lets a slice inherit
  `roadmap <key>` and fails one of another intent; `merge-gate.py` with `batches.enabled` accepts a slice with no
  adversarial verdict and asks the batch PR for no open slice. Off by default: nothing changes.
  **Action**: none; to turn it on, ADOPTION.md §Optional: batches by intent.

- **Friction KPIs per PR, opt-in** (#208): with `.harness/config.json` › `pr_kpis.enabled`, `/lot-finish` writes one
  `kpis` block in the PR body with what GitHub cannot infer (review rounds, agent relaunches, tokens and cost when the
  tool reports them), checked by `pr-kpis.py --check`. `pr-kpis.py --repo` reports the KPIs of the merged PRs (CI-tested
  pushes, re-runs and ready-to-merge time derived from the API through `flow-metrics.py`) and ranks the bottlenecks;
  the orchestrator runs it on demand, nothing is posted (FINOPS.md §4). Off by default: no block, no check.
  **Action**: none; to turn it on, `"pr_kpis": { "enabled": true }` in `.harness/config.json` (ADOPTION.md).

- **Agent telemetry page in the factory guide** (#207): `docs/factory/agent-telemetry.md` (part 7) says how to see
  what a fleet spends without a proxy: Claude Code's native OpenTelemetry export (enabling variables, metrics,
  attributes, privacy and cardinality switches) and GitHub Actions usage and performance metrics, each name checked
  against its vendor page on 2026-12-02, plus a harness convention to tag telemetry with the agent id, issue and lot
  through `OTEL_RESOURCE_ATTRIBUTES`. Linked from `docs/FINOPS.md` §4, the factory index and its spawn-economics part. Docs only; the harness
  still collects no usage itself. **Action**: none.

- **Lanes, drift brief and milestone gates, opt-in** (#206): a ready PR names its lane on a `Lane:` line
  (`roadmap <id>`, `improvement`, `nice-to-have`, `drift`); `pr-hygiene.yml` with `lanes: true` checks it, finds a
  roadmap id in `roadmap-file` (default `docs/ROADMAP.md`) on the base, and asks a drift PR for its `### Drift brief`
  (user story, serves, cost, delays, if refused). `labels-sync.yml` with `lanes: true` creates the `lane:` labels.
  `.harness/lanes/` holds the labels, a drift issue form and a roadmap example with stages and measured gates
  (CONVENTIONS.md §Lanes). Off by default: nothing changes for a project that does not turn it on.
  **Action**: none; to turn it on, ADOPTION.md §Optional: lanes, drift brief, milestone gates.

- **Repository identity: the images rule is clarified** (#166)
  "No third-party trademark" now means no third-party logo or brand mark: naming a product in text is fine when the
  project integrates with it. The banner and social preview may carry one sentence of intent or one sentence plus up
  to three short capability chips, and a stylised mock-up (not a screenshot). Legibility at 400×200 is the hard requirement.
  **Action**: none; a project with a "Harness overrides" entry for this can drop it if it now fits.

- **`/harness-update` and `/status-report` are started by the operator only** (#134): both skills now carry
  `disable-model-invocation: true`, so their descriptions leave the model's context (~132 tokens per session) and
  Claude no longer starts them from a plain-language request; the operator types `/harness-update` or
  `/status-report`. Neither can be preloaded into a subagent or fired as the prompt of a session-scoped scheduled
  task any more. `/feedback-triage` stays invocable by the model. **Action**: re-run `harness-sync.sh` to vendor
  the flag (a project that wants the model to start one of them removes the line from its copy).

## 0.8.0 — 2026-12-02

New checks for adopting projects (each can be switched off): xcodebuild signing in CI (#27), GitHub Advanced Security
actions in private repositories (#129), toolchain pin parity between CI and the cloud setup (#128), default-branch-only
files changed on another base (warning, #127); one parser for a PR's issue line (#148); compliance agents vendored only
when enabled (#132); binary artefacts kept out of git (#112). The harness now takes changelog fragments (#202). Read
the **Action** lines below.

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

- **Check: no xcodebuild that signs in CI or in a script** (#27, retires L75): `xcodebuild-signing.py` (vendored as
  `.harness/scripts/xcodebuild-signing.py`, standard library only, static text analysis) reads the workflows and
  composite actions of `.github/`, shell scripts, Makefiles and justfiles, and lists with file and line every
  `xcodebuild` call that has `-allowProvisioningUpdates` or `-allowProvisioningDeviceRegistration`, or builds, tests,
  archives or analyzes without `CODE_SIGNING_ALLOWED=NO` (argument, `CODE_SIGNING_ALLOWED: NO` env key, `export`, or
  an `-xcconfig` file). `-version`, `-list`, `-exportArchive`, `test-without-building` and mere mentions are not
  findings; flags that come from a variable or an expression, and a substitution inside double quotes, are not read. Runs in the docs job of
  `docs-security.yml` (input `xcodebuild-signing`, default on, passes at once in a project without xcodebuild).
  `.harness/config.json` › `xcodebuild_signing`: `enabled: false` switches it off; `allow` lists a signed release
  build by path glob with a required reason (shown as accepted in the output). L75 moves to the archive as enforced;
  a project that switched the check off reads it again from the archive.
  **Action**: none for a project without Xcode; an iOS project lists its signed release workflow or script in
  `xcodebuild_signing.allow` (or fixes the call) before the next sync.

- **Private repository calling GitHub Advanced Security actions without the licence fails** (#129, retires L52): new
  vendored `.harness/scripts/ghas-check.py` and a `docs-security.yml` step (input `ghas`, default on): a workflow that
  calls `github/codeql-action/*` or `actions/dependency-review-action` in a **private or internal** repository fails
  (they need a licence there; GitHub's documentation, read 2026-12-02, is cited in the script header; that the jobs
  then fail on every run is field experience, L52),
  naming file, line and action. Visibility comes from `github.event.repository.visibility`, else `gh api repos/$GITHUB_REPOSITORY` (a `schedule` event has no repository payload); unknown while such an action
  is used is "could not check" (exit 2), never OK; a public repository passes. `.harness/config.json` ›
  `ghas.licensed: true` declares the licence. L52 moves to the archive as enforced (secret scanning, a repository
  setting, is not checked). **Action**: a project that has such an action on a private repository either buys the
  licence and sets `ghas.licensed`, removes the action, or sets the input `ghas: false`; others: none.

- **Documented: a user-scope plugin lists the harness skills and agents twice in an adopted project** (#135): checked
  in a real session (Claude Code 2.1.334), both the skills and the agents appear bare and as `belayline:<name>`
  (~1,900 tokens per session: 12 skill and 13 agent descriptions). ADOPTION §Optional: the plugin for local sessions now says so and gives the per-project
  switch-off (`enabledPlugins` `false` in `.claude/settings.local.json` or `.claude/settings.json`). No code change.
  **Action**: an operator with the plugin at user scope adds that line to their adopted projects.

- **Code Mode documented as an option for local sessions, `guard-git` tested on its commands** (#142): `docs/FINOPS.md`
  §3 and `docs/factory/spawn-economics.md` describe Claude Code's experimental Code Mode (fewer tokens on tasks with
  many related tool calls, per the vendor doc read 2026-12-02): terminal sessions only, never cloud sessions, enabled
  by the user, how rules and hooks apply; a measurement protocol with an empty results table. No rule, nothing turned
  on. `test_guard_git.py` gains `test_code_mode_command_forms` (`cd 'app' && git push …` forms, seen failing when the
  hook stops splitting compound commands). **Action**: none.

- **github-script compile test: extractor hardened** (#159): `scripts/tests/test_github_script.py` took the first
  `script:` of a step (an `env:` key named `script` won), read only the first line of a multi-line inline scalar,
  merged a step opened by a bare `-` into the previous one, and ignored an explicit indentation indicator
  (`script: >2`), so a script could be compiled as other text than github-script runs while the test stayed green.
  `script:` is now read only as a child of the step's `with:`, a bare `-` opens a step, `|N`/`>N` set the content
  indentation to the key's plus N, and a multi-line, unterminated or `#`-commented plain inline scalar is reported as an unextracted
  step (the test fails). Test-only; no switch needed. **Action**: none.

- **Shorter skill and agent descriptions, capped** (#133): `compliance-review`, `readme-update`, `local-check`,
  `lot-finish` and `doc-steward` descriptions cut to 258-325 characters with their trigger conditions kept (319 characters,
  ~80 tokens per session saved in an adopted project). `check-framework.py` now fails a skill or agent `description` over 350
  characters (`DESCRIPTION_LIMIT`). **Action**: none.

- **Seeded `docs/DECISIONS.md` names the checker that runs** (#162): the template said `scripts/decisions-check.py`,
  a path that exists in the harness repository only; in an adopting project the vendored copy is
  `.harness/scripts/decisions-check.py` (`harness.manifest`; what `docs-security.yml` runs).
  The template now names it. A test pins it. **Action**: none; a project that already seeded the file may fix
  the one line by hand (the sync never overwrites a seeded file).

- **Fix: `pr-issue-line.py` warned on every run** (#189 follow-up): its docstring held `\d` in a non-raw string
  (`SyntaxWarning: invalid escape sequence`, an error in a later Python). Raw docstring; a test now compiles every
  `scripts/*.py` with warnings as errors. **Action**: none (the sync brings the script).

- **Binary delivery artefacts: a release asset plus off-git storage, never in git** (#112): store visuals, videos,
  signed builds and PDFs in git (even with LFS) weigh on every clone and spend a quota for no useful diff.
  BRANCHING-RELEASE gains §Binary artefacts (six points, the public-repository warning: release assets are public
  there). New vendored `.harness/scripts/archive-artifact.py <name> <version> <files…>`: reproducible zip with
  `SHA256SUMS`, manifest and explicit order, plus `.sha256`; attached to the existing release `v<version>`, removed
  from the previous release only once the upload is listed; refused in a release for an artefact declared
  `sensitive`, or not declared `publishable` in a public repository; copied to
  `<storage root>/<repo>/<artefact>/<version>/` (`HARNESS_ARTIFACT_STORAGE` or `artifacts.storage_root`), reported
  "not done" (exit 3, with the `--no-release` command for a machine that reaches it) when the root is unset or
  unreachable. `/lot-finish` runs `archive-artifact.py --check` (the project's `artifacts.production_check` per
  artefact), skipped when none is declared. New `.harness/config.json` key `artifacts` (seed and ADOPTION table).
  **Action**: none unless the project ships binary artefacts; then declare them in `.harness/config.json` ›
  `artifacts.items` (the seed is never rewritten: add the key by hand), set `HARNESS_ARTIFACT_STORAGE` on the machine
  that reaches the storage, and, for the end-of-lot check, an `artifacts.production_check` command.

- **One parser for a PR's issue line** (#148): pr-hygiene.yml, the merge gate and the README progress / status sweep
  (`readme-progress.py`, `issue-reconcile.py`) each carried their own `Closes/Refs #n` pattern, so a body one check
  accepted could be one another ignored (`- Closes #12`, `**Closes #12**`, `LOT-012 · Closes #12` passed
  pr-hygiene but failed the merge gate's line-start rule). New `scripts/pr-issue-line.py` (vendored to
  `.harness/scripts/`) holds the one grammar, stated in CONVENTIONS §Pull requests: a GitHub closing keyword or
  `Refs`, an optional `:`, `#n` of this repository, anywhere in a line, never in an HTML comment; it returns
  `closes` and `refs`, and the PR's issue is the first `Closes`, else the first `Refs`. The merge gate and
  `readme-progress.py` import it; pr-hygiene.yml carries its pattern verbatim (checked by a test). Changes: the
  merge gate now accepts decorated lines; pr-hygiene no longer counts `Closes owner/repo#n` (another repository's
  issue) as this PR's issue line; the README progress block ignores issue lines inside HTML comments; everywhere, the keyword
  and `#n` must share a line (`Closes\n#4` no longer counts) and `#n` must end on a word boundary (`Closes #4abc` no longer
  counts).
  **Action**: update the harness (`pr-issue-line.py` arrives next to `merge-gate.py`). A project with its own
  issue-line regex (claim check, sweep, ledger) can load `.harness/scripts/pr-issue-line.py` by path and call
  `parse`, `issue` or `linked` instead.

- **Compliance agents vendored only when enabled** (#132): `harness-sync.sh` vendored the whole agents folder, so the
  descriptions of the 9 compliance agents and of `/compliance-review` (~750 tokens, chars/4) loaded in every session
  of an adopted project, whatever `.harness/config.json` › `compliance` said. The sync now vendors
  `.claude/agents/compliance-<id>.md` only for an enabled built-in id, `compliance-reviewer.md` only for an enabled
  `spec` entry, and `.claude/skills/compliance-review/` only if an entry is enabled; a company `agent` or
  `"enabled": false` vendors nothing. A disabled one already vendored is removed if unmodified, otherwise reported
  (exit 3) and left as a project file. A `compliance` value that is not a list stops the sync (exit 2).
  **Action**: a project that uses compliance keeps it as long as its frameworks are listed in `compliance`
  (`["gdpr"]`, `{"id": …, "spec": …}`): check that list before the next sync, since a framework missing from it is
  removed. The `exclude` lines for `.claude/agents/compliance-*.md` are no longer needed (harmless if kept).

- **Agent naming: a code-review role, the context in the claim, the agent in the stall row** (#55): ORCHESTRATION §7
  adds the role `rev-code` (code reviewer; `rev` stays the adversarial one) and says a reviewer of another kind is
  another role, never a `.2` rank; the claim carries a `Context: branch <b> · worktree <w> · session <link>` line
  (`/lot-start` writes it); the regex accepts `rev-code`; the flow dashboard's *Stalled* table gains an **Agent**
  column, the id of the issue's active `/claim` (one extra API call per idle claimed issue). **Action**: none; a project's own tooling that
  validates ids with the old regex should accept `rev-code`.

- **Warning for default-branch-only files changed on another base** (#127, retires L50): `pr-hygiene.yml` now warns
  (never fails, drafts included) when a PR's base is not the repository default branch and it adds or changes a
  workflow triggered by `issues`, `issue_comment`, `schedule`, `workflow_dispatch` or `pull_request_target`, an issue
  form (`.github/ISSUE_TEMPLATE/`) or `dependabot.yml`: GitHub runs them from the default branch only, so they stay
  inert until promoted. The warning lists the files. LESSONS L50 moves to the archive as enforced.
  **Action**: none (the check needs no input; it reads the default branch from the event).

- **Toolchain pin parity: the cloud setup script installs the CI's versions** (#128, retires L59):
  `toolchain-parity.py` (vendored as `.harness/scripts/toolchain-parity.py`, standard library only) reads each
  `<TOOL>_VERSION=` pin of `scripts/cloud-setup.sh` (`export`, quotes, `${VAR:-x}` default) and the workflows'
  `<tool>-version:` / `<TOOL>_VERSION:` keys (`swift-version` and `SWIFT_VERSION` are one tool); versions are compared
  as written (`1.22` is not `1.22.0`, only a leading `v` is ignored); a different version,
  or two CI pins that disagree, fails; a computed value, an expression, a matrix list or a tool the CI does not show
  says "could not check", never OK. No setup script: nothing checked. `.harness/config.json` › `toolchain_parity`
  takes another `setup_script` path (`""` switches it off), `tools` regexes (one group) for other pin forms, and
  `ignore` entries with a reason. Runs in the docs job of `docs-security.yml` (input `toolchain-parity`, on by
  default). L59 moves to the archive as enforced. **Action**: update the harness; a project with a cloud setup
  script runs `python3 .harness/scripts/toolchain-parity.py` once and aligns the versions, declares the pins it
  cannot read, or sets `toolchain-parity: false` on its `docs` job.

## 0.7.0 — 2026-12-02

New guards and checks for adopting projects: a filtered test run that executes no test fails (`tests-ran.py`, #126);
guard-git refuses branch-moving commands from reviewer subagents and commits on a detached HEAD (#125, #4); `/intent`
asks for "Success in production" (#167, the check after the merge stays opt-in); the README progress block and its
check agree (#178). Read the **Action** lines below: some are seeds to copy by hand (`harness.yml`).

- **The harness repository runs its own issue hygiene** (#156): `issue-hygiene.yml` had no caller here, so an issue
  opened with `gh` by someone without rights (labels dropped by GitHub) stayed without `status:`. The file now has
  its own `issues` (opened, edited, labeled, unlabeled, reopened, closed) and `workflow_dispatch` triggers, as
  `labels-sync.yml` has a `push` one: a local `uses: ./…` caller is flagged by zizmor (audit self-repository), and
  a caller pinned to a SHA would run an older copy. Under a direct event the inputs are empty, so each env value
  takes its default (only when `github.workflow_ref` names this file, so a caller passing an empty value still gets
  it), with the taxonomy read from `templates/.github/labels.json`. Projects calling the workflow are unchanged.
  **Action**: none.

- **Bot review rounds and CodeRabbit's free tier** (#163): REVIEW-ROUNDS now says a round is one fix commit whatever
  reviewer triggered it, that minor bot findings after round 3 go to the next needed push or a follow-up issue, and
  that a 4th round for a real defect needs the operator (asked once on the PR, no stalling). New outcome tag `[deferred: #n]` for a minor finding carried past the bound
  (REVIEW-ROUNDS §Convergence, both PR templates, FINOPS §5 search). `/review-round` batches CodeRabbit threads (one summary comment, resolve, reply in a thread only to decline or ask for a decision). The seeded
  `.coderabbit.yaml` gains `reviews.path_filters` excluding `.harness/**`, `.claude/skills/**`, `.claude/agents/**`.
  REVIEW-SERVICE §5 documents the free-tier limits with sources read 2026-12-02. **Action**: update the harness; the
  seed is never rewritten, so in an existing `.coderabbit.yaml` add the `path_filters` block under `reviews:` (every project that
  vendors `.harness/` wants it; narrow the `.claude/` globs if it has its own skills or agents).

- **Fix: README progress block and its check agree; an epic is no longer 🔴 for one blocked sub-issue** (#178):
  `readme-progress.py` wrote one row per epic while `readme-check.py` requires every `LOT-…` id of `docs/LOTS.md` in
  the block, so a project with one epic per milestone failed the check right after regenerating. The block now gets
  a **Lots** column with the `LOT-…` ids at the start of the sub-issues' titles (absent when none has one, so a
  project with one epic per lot sees no change). An epic reads 🔴 only when it is itself blocked, or its open
  sub-issues are blocked and none is `status: ready` or claimed; otherwise "⚪ to do (N waiting)" / "🔵 in progress
  (N waiting)". `readme-check.py` only warns (⚠, exit 0) about ids of `docs/LOTS.md` missing from a block that has a
  Lots column (lots without issue yet). **Action**: regenerate the block (`/readme-update`, or `readme-progress.py`) after updating; name
  each lot issue `LOT-… title` so its id can be read.

- **Success in production** (#167): `/intent`, METHODOLOGY §2 bis and the issue forms (feature: required; bug,
  task: optional) gain a `Success in production` field: the signal that shows the change works for users and the
  expected noise; "Not applicable (<reason>)" is valid. Merge = issue closed stays the default. Opt-in, off by
  default (teams with SLOs and metrics an agent can read): `.harness/config.json` ›
  `post_merge_verification.enabled: true` (`max_checks`, default 3) with an `Observability:` line in `AGENTS.md`;
  the PR then says `Refs #n`, the agent schedules its own checks after the merge, posts the evidence on the issue
  and closes it once verified, or leaves it to a human (`status: needs-decision`). No deploy or monitoring
  integration in the harness. **Action**: none (the issue forms are seeds: copy the new field by hand if you want
  it; to turn the opt-in on, add the key, METHODOLOGY §2 bis).

- **Fix: `local-check.sh --quick` missed renamed files** (#161): `git diff --name-only` lists only the destination of a
  rename (`diff.renames` is on by default), so renaming a file did not select the checks of its old path and quick
  mode could report OK on an unchecked change. Now `--no-renames`: both paths are listed. **Action**: in your
  `scripts/local-check.sh`, add `--no-renames` to the `git diff --name-only` of the quick-mode block.

- **Fix: guard-git bypasses on a line that changes branch** (#4): on a protected branch, `git checkout -b fix/y &&
  git checkout - && git push` (also `switch -`, `@{-N}`) and `git switch -c fix/y; git push` (also `||`, `&`, when
  the switch may have failed) passed; `git push origin 'refs/*:refs/*'` passed; `git switch -c fix/y && bash -c
  'git push'` was refused by mistake. Now `-` / `@{-N}` re-read the repository's branch, a switch counts alone only
  while `&&` chains it to the push or commit (otherwise the branch before it is checked too), a nested `bash -c` /
  `eval` sees the branch chosen earlier on the line, and a wildcard under `refs/` covers `refs/heads/<protected>`.
  `&>file` is now read as a redirection, not `&`. New refusal on a protected branch: `git switch -c fix/y; git push`
  (chain with `&&`). The `harness.yml` template's `pr` job now runs on open PRs only (a label set on a merged PR,
  such as the steward's `ledger: done`, ran the PR hygiene again). **Action**: update the harness (the plugin, or
  `.harness/hooks/guard-git.py` through the sync); in your `harness.yml` (a seed the sync does not rewrite), add
  `&& github.event.pull_request.state == 'open'` to the `if:` of the `pr` job.

- **Zero-tests guard** (#126): a filtered test run whose filter matches nothing (`swift test --filter`, `cargo test`
  with a wrong name, a Swift Testing name without its `()`) exited 0 with no test run. New vendored
  `.harness/scripts/tests-ran.py <xcodebuild|swift|pytest|cargo> -- <test command>` runs the command and fails
  (exit 1) when its runner's counter says zero tests ran; another runner, or an output without a counter, is
  "could not check" (exit 2). The skeleton's example and CI-BASELINE §3 use it; LESSONS L72 moves to the Archive
  (enforced), L01's last clause points at it. Not yet verified on a Mac: the `xcodebuild` counters are those of
  `swift test` (XCTest, Swift Testing); an `xcodebuild` output without them gives "could not check", never a pass.
  **Action**: in `scripts/local-check.sh` and the workflow step it
  replays, prefix each test command with `python3 .harness/scripts/tests-ran.py <runner> --` (same line in both);
  to opt out, leave the command as it is.

- **guard-git: reviewer subagents and detached-HEAD commits** (#125, retires L83): the hook now refuses `git
  checkout`, `switch`, `reset` and `stash` (but `stash list|show`) when the hook input's `agent_type` names a
  reviewer (`review` in the name, or `compliance-…`; plugin scope ignored) and the command targets the project's
  checkout, with a message pointing to `git worktree add`; and `git commit` on a detached HEAD (except during a
  rebase), for every caller. Claude Code passes `agent_type` to hooks fired inside a subagent
  ([hooks reference](https://code.claude.com/docs/en/hooks), read 2026-12-01). A reviewer launched as
  `general-purpose` is not recognised. L83 moves to the LESSONS archive. **Action**: update the harness (the plugin,
  or `.harness/hooks/guard-git.py` through the sync); launch reviewers with their own agent (`adversarial-reviewer`,
  `compliance-*`) and commit only from a branch.

## 0.6.0 — 2026-12-01

Two defaults change for adopting projects (hence a minor version): the merge gate now requires a PR line naming the
author and reviewer models and refuses equal ones (#136), and the settings job fails when `.github/repo-settings.json`
exists without `REPO_ADMIN_TOKEN` (#165). Both can be switched off. The `harness-sync.yml` template fix (#160) is a
seed: copy its two steps by hand.

- **Fix: a missing `REPO_ADMIN_TOKEN` left the settings job green** (#165): `repo-settings.yml` (and the harness's own
  `settings.yml`) warned and exited 0, so a description, topics and ruleset could stay unapplied unnoticed, the Monday
  drift check included. Now the job fails when `.github/repo-settings.json` exists and the token is missing; new
  input `require_token` (default `true`) to opt out. **Action**: create the `REPO_ADMIN_TOKEN` secret (fine-grained,
  this repository only, "Administration: write"), or, if you apply settings by hand, set `require_token: false` in
  the `settings` job of your `harness.yml` after updating the harness. Update the `repo-settings.yml` pin through the sync (`/harness-update`), not by hand:
  the synced `.harness/scripts/repo-settings.py` must be the version that has `--require-token`.

- **Fix: a pinned reviewer model could equal the author's** (#136): `adversarial-reviewer` and the compliance agents
  pinned `model: opus`, so an Opus-authored PR reviewed without an explicit `model` was reviewed by Opus. The pin is
  gone (`check-framework.py` now refuses one on these agents); the launcher passes `model` explicitly
  (ORCHESTRATION §3, `/lot-finish`). The merge gate's new `models` body line fails a PR with no
  `Author model: … · reviewer: …` line or with equal models (self-reported, [L84](docs/lessons-inventory.md)).
  **Action**: update the harness; launch reviewers with an explicit `model`; PRs must carry the `Author model:` line
  (already in the PR template); to opt out, drop `"models"` from `merge_gate.body_lines` in `.harness/config.json`.

- **Fix: `harness-sync.yml` template lost updates with conflicts or a failed PR creation** (#160): the "Sync" step ran
  as `bash -e`, so the documented conflict status 3 of `harness-sync.sh` ended the step before it was read and no
  draft PR (nor its conflict report) appeared; and a run that pushed the branch but failed on `gh pr create` left the
  branch with no PR forever. Now errexit is off around the pipeline only (status 0 and 3 go on; 2, a clone failure
  and a `tee` failure fail the step), and the PR step looks for a PR from the branch in any state: open, closed or
  merged = no-op; branch without PR = the PR is created without a new push. Tested with stubs
  (`scripts/tests/test_harness_sync_workflow.py`). **Action**: the template is a seed, never rewritten by the sync:
  copy the new `Sync` and `Open the draft PR` steps of `templates/.github/workflows/harness-sync.yml` into your
  `.github/workflows/harness-sync.yml`.

## 0.5.0 — 2026-11-28

Carries the fix of `pr-hygiene.yml`, which failed on every run since its pin moved to `actions/github-script` v9
(#157): every project that calls it should update. The other changes need no action; the optional `rules` job is
off until a project enables it.

- **Fix: `pr-hygiene.yml` crashed on every run** (#157): its github-script v9 step redeclared the injected `glob`
  (`SyntaxError: Identifier 'glob' has already been declared`), so no PR check ran. Helper renamed; a test now
  compiles every `actions/github-script` block of the harness workflows with the injected parameters, and the
  pr-hygiene tests run the script the way github-script does. **Action**: update the harness (`/harness-update`) to
  the release that carries the fix.
- **Forks report upstream** ([AGENTS.md](AGENTS.md), [CONTRIBUTING](CONTRIBUTING.md#working-in-a-fork), #154): a root
  `AGENTS.md` (and a `CLAUDE.md` importing it) asks agents working in a fork to open a "Fork change" issue here, with
  the owner's OK, when the fork changes a building block; a new issue form; triaged here from the title prefix.
  Not vendored: adopting projects are unchanged. **Action**: none.
- **The cache at API prices** ([FINOPS](docs/FINOPS.md) §1): one intensive day of Claude Code billed per token
  (anonymised): cache writes 45 % of the cost, cache reads 43 %, output 12 %, about $250; 95 % of the tokens were
  re-reads; with a 5-minute cache each longer pause rewrites the context. **Action**: none.
- **Rule checker in CI, optional** ([`rules-check.yml`](.github/workflows/rules-check.yml),
  [ADOPTION](docs/ADOPTION.md#plugging-a-step-before-or-after-the-loop), [POSITIONING §3](docs/POSITIONING.md), #150):
  a project that writes its mechanical rules in `stele.md` gets them checked on each PR by
  [stele](https://github.com/lictor-ai/stele), built from source at a pinned version; without `stele.md`, the job
  says so and passes. stele added to the projects looked at. **Action**: none; to use it, uncomment the `rules` job
  of `harness.yml` and add a `stele.md` (`stele init`).
- **The prompt cache as a cost lever** ([FINOPS](docs/FINOPS.md) §1, §3, §4, #146): most of a session's tokens are
  its context re-read; the price jumps when the cache has expired. Three measures: rebuilds after a wait longer
  than the cache are 30–34 % of usage on a cloud orchestrator (79 waits over 1 h, its own container only) and under
  6 % on a Mac orchestrator whose waits end inside its 1-hour cache; there, subagents are 73 % of usage (#147). A
  public study's ratios are cited as orders of magnitude, not facts. Scheduled wake-ups land inside the cache
  lifetime, else the orchestrator resumes from its State comment in a fresh context, tool output stays
  short, subagents keep their cache 5 minutes, and a local usage analyser is cited as an operator option (the
  out-of-scope note on token accounting updated, decision unchanged). **Action**: none.
- **Spec Kit and Superpowers, discovery and UI checks placed** ([POSITIONING §3](docs/POSITIONING.md),
  [ADOPTION](docs/ADOPTION.md#plugging-a-step-before-or-after-the-loop), [METHODOLOGY](docs/METHODOLOGY.md) §2 ter.6,
  #143, #144, #145): Spec Kit added to the peers; the Superpowers row corrected after a second read (specs and plans in
  the repository, a PR but no issue, CI or verdict layer, reviewer model chosen by risk). Discovery and an agent-run UI
  check stay out of the core (`SCOPE.md`, two `.out-of-scope/` files) and get one place to plug in, before `/intent` and
  after green tests. **Action**: none.
- **Identity, direction A** ([communication/identity.md](communication/identity.md)): the navy brand signs (banner,
  social preview, first and last carousel pages), the white page explains; Inter for both; rules of use and a carousel
  template. Banner and social preview: small capitals enlarged, halo lightened. Post ready: Belayline 0.4.0.
  **Action**: none.
- **Communication** ([communication/](communication/README.md)): posts and identity in one folder. Each post keeps
  its text, carousel, visuals, the sources of its figures, its results and a short review: the launch post (published)
  and the software factory post (draft). `identity.md` records the brand register (navy, Inter, compass) and the
  diagram register (white, Excalifont, one colour per meaning), and what to update together when the identity
  changes. **Action**: none.

## 0.4.0 — 2026-11-15

First release under the name **Belayline** (repository `francoisgn/belayline-agentic-harness`). Before 1.0.0 a MINOR
may break: read the **Action** lines below. The main ones when moving from 0.3.0:

- point `uses:` references and the clone URL at the new repository name (the sync rewrites them);
- after the sync, the docs job fails on any workflow job without `timeout-minutes` (`job-timeout.py`);
- the sync adds `**/.claude/settings.local.json` to `.gitignore` and seeds `.coderabbit.yaml` (set its `language`);
- run the label sync to create `status: on-hold` and move the issues held by an outside cause.

Also in this version: the ledger and doc steward, the merge gate, the orchestrator state comment, CI health signals
in the dashboard, rules for slow suites, the lessons exit rule (86 rows), and the factory guide (seven parts, with
the motorway picture).

- **Lessons: first pass of the exit rule** ([docs/LESSONS.md](docs/LESSONS.md), #114): L07 and L53 archived (enforced by
  markdownlint and zizmor); L25, L45, L60 and L87 merged into L24, L20, L59 and L86. 86 rows left in the table; the
  archived ids still resolve and are never reused. **Action**: none.
- **Lessons: exit rule and archive** ([docs/LESSONS.md](docs/LESSONS.md), #114): a row leaves the table for the
  new Archive section (id kept, never reused, still citable) when a check enforces it, when it duplicates or is a
  special case of another row (merged), or when it is `one-off`; a `judgment` row uncited for six months is only a
  candidate. `/lessons-check` lists the candidates; `test_lesson_ids.py` checks ids across both sections. No row
  moved yet: the operator decides on the first pass. **Action**: none.
- **Docs: Cloudflare's security-audit skill and five peer projects** ([review-and-scanning §2.3](docs/factory/review-and-scanning.md#23-your-own-agent),
  [POSITIONING §3](docs/POSITIONING.md), #117): the map, hunt, disprove, three-list pattern and how it relates to the
  adversarial reviewer; one line per peer, each read on its own page on 2026-11-15, no star counts.
- **Lessons to checks, context cost** ([docs/lessons-inventory.md](docs/lessons-inventory.md), #115): the 89
  `judgment` lessons sorted by whether a script could enforce them (7 yes, 41 partly, 41 no), and the measured
  per-session load of the harness in Claude Code (~3,900 tokens, of which ~650 for compliance agents loaded even when
  not enabled), with proposals. No lesson changed. **Action**: none.
- **CodeRabbit: one review per ready head** ([REVIEW-SERVICE](docs/REVIEW-SERVICE.md#5-coderabbit-in-a-harness-project)
  §5, #116): the sync seeds `.coderabbit.yaml` when it is missing (drafts not reviewed, no review per push, auto-pause
  after 2 reviewed commits; keys quoted from CodeRabbit's reference read on 2026-11-15), never rewritten. New
  `.harness/config.json` key `coderabbit.agent_requests_review` (default `false`): on, `/review-round` posts
  `@coderabbitai review` itself, once per ready head the bot has not reviewed, never on a draft; off, it asks the
  operator as before. Whether CodeRabbit reviews on draft to ready is still to verify (three-step test in §5).
  **Action**: set `language` in the seeded `.coderabbit.yaml`; add `"coderabbit": { "agent_requests_review": true }`
  where agents may post the request.
- **CI budget, billing units** ([docs/CI-BUDGET.md](docs/CI-BUDGET.md) §1, #96): GitHub states the included usage in
  dollars and a price per minute by runner; the two rules (macOS about ten times Linux, every job rounded up) are
  unchanged. Sourced and dated.
- **`timeout-minutes` on every job is now checked** ([CI-BASELINE](docs/CI-BASELINE.md#2-the-six-invariants-of-every-workflow)
  §2 invariant 4, #99): `job-timeout.py` (vendored as `.harness/scripts/job-timeout.py`, standard library only) lists
  each job of `.github/workflows/` that runs steps without `timeout-minutes` (exit 1), skips reusable-workflow calls,
  warns above a ceiling (default 120) and answers "could not check" (exit 2) on a layout it does not read (flow
  mappings, anchors); exceptions with a reason in `.harness/config.json` › `job_timeout`. Runs in `ci.yml`,
  `scripts/local-check.sh` and the docs job of `docs-security.yml` (input `job-timeout`, on by default). zizmor and
  actionlint never checked this invariant. **Action**: see below.
- **Slow suites: timeouts, per-test limits, waits on events** ([CI-BUDGET §6](docs/CI-BUDGET.md#6-slow-suites-job-timeouts-test-time-limits-waits-on-events),
  #100, from HFRnow #801): set `timeout-minutes` from measured green runs, on the job and on the step at risk; a time
  limit per test so a hung test fails alone with its name, with the iOS switches (`xcodebuild` test timeouts, Swift
  Testing `.timeLimit(_:)`) quoted from Apple's and Swift's pages read on 2026-11-12, and what they leave to verify;
  waits on events, every one bounded; the slow class in its own job, with its cost; what is not allowed. Lessons L85
  to L90. **Action**: none.
- **Dashboard: CI health** ([FINOPS](docs/FINOPS.md) §4, `flow-metrics.py`, #101): jobs that passed only on a re-run
  (red then green on the same commit), the red rate per job on the integration branch, jobs running too long (🔴 on
  the integration branch) and runs `queued` with zero jobs, from the Actions API with at most 3 + `max_job_requests`
  extra requests; "could not check" rather than "nothing" when the API fails. Thresholds in `.harness/config.json` ›
  `ci_health`. Playbook for a red base and a stuck run in [REVIEW-ROUNDS](docs/REVIEW-ROUNDS.md), LESSONS L91–L92.
- **Claude Code's local settings kept out of git, secret scan before the commit** ([CI-BUDGET](docs/CI-BUDGET.md#3-security-baseline)
  §3, #113): `harness-sync.sh` adds `**/.claude/settings.local.json` (where Claude Code stores approved commands, a key
  included) once to the project's `.gitignore`, never reordering or removing a line; a tracked file or a `!` line is
  reported, never `git rm`-ed. Optional git pre-commit hook `.harness/hooks/pre-commit-secrets.sh`: gitleaks on the
  staged changes when installed, says so when it is not. **Action**: review the `.gitignore` line the sync adds; check
  `/permissions` and revoke any secret already pushed; install the hook if wanted.
- **Community files**: a [code of conduct](CODE_OF_CONDUCT.md) and the repository's own pull request template
  (`.github/pull_request_template.md`, the one the harness gives projects) (#105).
- **Factory guide: the motorway picture** (`docs/diagrams/factory-motorway.*`, shown in
  [docs/factory/README.md](docs/factory/README.md), #103): signs set by a human, on-ramp, lanes, toll, convoy, exit, a
  drift exit, and radar, police and upkeep beside the road; it says where the road slows.
- **AI stack diagram: the execution split** (`docs/diagrams/ai-stack.*`): three columns (chatbot, agent in a vendor's
  cloud, agent on your machine); the chatbot has none of your files, the cloud agent a copy of the repository and only
  what it was given, the local agent your files, tools, network and credentials (#88).
- **Factory guide, part 3: review and scanning** ([docs/factory/review-and-scanning.md](docs/factory/review-and-scanning.md),
  #84): the nine review and scanning steps a change goes through, each provided by the platform, an independent tool
  or your own agent, with the GitHub and GitLab features, plans and preview status as their documentation states
  them on 2026-11-12, when each step runs in the harness, and the overlaps and loops to avoid at agent pace. Research
  notes with every quote kept in `docs/factory/sources/`. **Action**: none.
- **The version number tells the gap** ([BRANCHING-RELEASE](docs/BRANCHING-RELEASE.md#versions-and-tags),
  [CONTRIBUTING](CONTRIBUTING.md)): `VERSION` and the plugin manifest on `master` are the next version with a `-dev`
  mark (`0.4.0-dev`) until the release, which removes it. The "Valid JSON and consistent versions" step fails on a
  non-empty `## Unreleased` under a released number. `harness-sync.sh --check` and the session-start hook print
  "vendored X (commit) · harness now Y, N commits ahead, see CHANGELOG Actions" when a harness clone is at hand
  (`HARNESS_CLONE`, or `../belayline`), and "could not compare" when not; offline. A `-dev` version is a harness
  state, not a tag: a sync from a clone of `master` pins workflow references as `@<sha> # v0.4.0-dev`.
  **Action**: none.

- **Factory guide, part 4: run only when needed** ([`docs/factory/run-when-needed.md`](docs/factory/run-when-needed.md),
  #85): the seven sources of CI runs and how to cut each, the loops and their bounds, and the edge (local check,
  platform builds on a Mac, larger and self-hosted runners) with GitHub's billing and its self-hosted security
  warning quoted, read on 2026-11-12; diagram `docs/diagrams/run-where.svg`; research notes kept in
  `docs/factory/sources/`. **Action**: none.
- **Factory guide, part 2: the CI choices of the harness, explained** ([`docs/factory/ci-choices.md`](docs/factory/ci-choices.md),
  #83): each CI choice of [CI-BASELINE](docs/CI-BASELINE.md) and [CI-BUDGET](docs/CI-BUDGET.md) with what it does, why,
  what it costs and what else is reasonable; the GitHub facts it rests on, sourced and dated; what we got wrong first
  (#10 then #67, #12, #57); a diagram of the five tiers and when each runs (`docs/diagrams/ci-tiers.svg`). **Action**: none.
- **Factory guide, part 1: the pace** ([`docs/factory/pace.md`](docs/factory/pace.md), #82, umbrella #80): why agent
  volume strains a factory sized for people, from Anthropic's own account of redesigning its source control (quoted
  from the primary page, figure shown by reference, notes in `docs/factory/sources/`) and from this repository's and
  the first consumer's numbers; one section per thing that breaks, each with the harness file that answers it, and
  where the harness has no answer. **Action**: none.
- **Factory guide, part 6: the economics of spawning agents**
  ([`docs/factory/spawn-economics.md`](docs/factory/spawn-economics.md), #87): what a spawn costs in the terms of
  FINOPS (context at start, model tier, rounds), the taxes sized per human that every spawn pays, what the dashboard
  measures and what it does not (token spend per lot), and the harness's rules of thumb with their files.
- **Factory guide, part 5: identity and credentials for a fleet of agents** ([`docs/factory/identity.md`](docs/factory/identity.md),
  #86): which credential an agent can hold on GitHub, GitLab, Jira and Confluence (reach, end, audit trail, cost, each
  sourced and dated), how a cloud agent's proxy keeps the token out of the session, what the harness traces and that
  it issues and revokes no credential, a decision table and a diagram; research notes in `docs/factory/sources/`.
  **Action**: none.
- **Factory guide: index page** ([`docs/factory/`](docs/factory/README.md)), the frame of a stream in parts on the
  software factory rethought for agents (#81, umbrella #80): the six parts with question, audience and status, and the
  six words every part uses. **Action**: none.
- **AI layers guide: a picture of the four layers** on its index page (`docs/diagrams/ai-stack.svg`), drawn in
  Excalidraw from the scene of the coding-agent diagram, so both share one font, stroke and colour code (#76).
  **Scene-only diagrams**: a diagram may have no `.json`; `<name>.excalidraw` is then the source and `<name>.svg`
  its stamped Excalidraw export; `render.py --check` verifies the pair and `--stamp` stamps it
  ([README-STANDARD](docs/README-STANDARD.md) §4).
- **Integration branch that is not the default branch: the first adoption stops, and a relay workflow**
  ([ADOPTION](docs/ADOPTION.md#integration-branch-that-is-not-the-default-branch), [CI-BASELINE](docs/CI-BASELINE.md)
  §6): on a first adoption (no `.harness/lock`), `harness-sync.sh` exits with code 4 before writing anything when
  `integration_branch` is not the default branch, names the `issues` / `issue_comment` / `schedule` jobs that would
  never run, and gives the two ways out: make it the default branch, or commit the new
  `templates/.github/workflows/harness-relay.yml` on the default branch (issue hygiene and dashboard run from there
  on the integration branch's files; label reconcile left disabled until #62). Never seeded; `refbump` pins a copy kept
  on the integration branch. `issue-hygiene.yml` and `flow-report.yml` take a new optional `ref` input. Later syncs
  keep the warning, which now names the relay; `"default_branch_check": false` still silences everything.
  **Action** (projects already adopted whose integration branch is not the default branch): install the relay on the
  default branch once this version is synced, or make the integration branch the default; to keep two branches by
  hand on purpose, set `"default_branch_check": false`.

- **`status:` labels kept true without any workflow** ([METHODOLOGY](docs/METHODOLOGY.md) §4,
  [ORCHESTRATION](docs/ORCHESTRATION.md) §1): `issue-reconcile.py` (vendored as `.harness/scripts/issue-reconcile.py`,
  standard library) removes the status of closed issues, sets `claimed` on an issue with an open linked PR or a live
  `/claim`, moves a `blocked` issue whose cited blockers are all closed to `ready`, and reports what it cannot decide
  (stale claims, several or no `status:`, no `type:`, blocked without blocker); `needs-decision` and `on-hold` are
  never moved. Dry run by default, `--apply` to change, a `summary:` line with the count per status; a dry run costs
  one API call per 100 issues and PRs plus the comment pages. Offered by the session-start hook, run after each merge
  by `/lot-finish`, and callable on `schedule` / `workflow_dispatch` through the reusable `issue-reconcile.yml`.
  **Action**: none required; an orchestrator runs it at session start (`--apply` once the dry run looks right).
- **Ledger: one folder at a time, and a rule for a contested place** ([CONVENTIONS](docs/CONVENTIONS.md) §Ledger,
  #61): only the steward folds, on its one branch (`docs/steward`); `doc-steward.py fold-guard` (exit 0 free, 1
  refused with the open PR's link, 2 could not check) refuses a second fold while a PR from that branch is open, in
  `doc-steward.yml` (before deciding and before pushing; the open PR is no longer rebuilt) and for a fold run by hand.
  `STEWARD_LEDGER_PRS` comes in merge order; two entries on the same place: the first merged wins, the fold command
  writes the other to `$STEWARD_CONTESTED` and the docs PR quotes both under "Contested entries", apart from
  "Unplaced entries". New harness entry type `note` (text outside the tables, `<file> § <heading>` then the text),
  folded without waiting for an operator, with the helper `doc-steward.py note`.
  **Action** (projects that keep a ledger): make the fold command honour the contract (report contested places to
  `$STEWARD_CONTESTED`, fold `note` entries) and merge or close an open steward PR before the next pass.
- **Operator decisions live in a versioned file, not in comments** ([ORCHESTRATION](docs/ORCHESTRATION.md) §4,
  [ESSENTIALS](docs/ESSENTIALS.md)): seeded `docs/DECISIONS.md` (date, scope key, decision, source, status; only rows
  `in force` bind) and `decisions-check.py` (vendored as `.harness/scripts/decisions-check.py`), run in the docs job of
  `docs-security.yml` (input `decisions`): at most one `in force` row per scope key, a date and a source on every row.
  Off when the file is absent. A decision received in a comment or chat is recorded in the next commit.
  **Action**: none required; a project that wants the rule keeps the seeded `docs/DECISIONS.md` after the sync, one
  that does not deletes it (or `decisions: false`).
- **`status: on-hold` apart from `status: blocked`; a blocked issue names its blocker**
  ([METHODOLOGY](docs/METHODOLOGY.md) §4, [ADR 0003](docs/adr/0003-labels-readable-by-axis.md) amendment):
  - new base label `status: on-hold` (held by a decision, not a dependency), shown apart by `flow-metrics.py` (an
    "On hold" section, not a bottleneck) and `readme-progress.py` (`⏸ on hold`);
  - a `status: blocked` issue carries a `### Blocked by` section, one line per blocker (`#n` or free text); the task
    form has the field (formerly "Depends on"); `issue-hygiene` reports a blocked issue without it and never
    relabels it (input `blocked-label`).
  **Action**: run the label sync (`labels-sync`) to create `status: on-hold`, then move the issues held by a
  decision from `status: blocked` to `status: on-hold` and give each remaining blocked issue a `### Blocked by`
  section.
- **Merge gate** (`scripts/merge-gate.py <pr>`, vendored to `.harness/scripts/`, [CONVENTIONS](docs/CONVENTIONS.md)
  §Pull requests): read-only, one `ok` / `missing` line per check (draft, mergeable, CI green on the head sha,
  adversarial APPROVED naming the head, a "stale approval" otherwise, open review threads read through GraphQL, the
  `Open questions` of the report marked `<!-- harness:report -->`, required and security labels, PR body lines);
  "may merge" prints the head sha to merge with, "could not check" exits 2. Settings: `.harness/config.json` ›
  `merge_gate` (`required_labels` default empty). The verdict parsing is shared with `flow-metrics.py`.

- **Orchestrator memory: one State comment, rewritten by script; the thread is a log**
  ([ORCHESTRATION](docs/ORCHESTRATION.md) §8): `scripts/orch-state.py` (vendored as `.harness/scripts/orch-state.py`)
  rewrites the comment marked `<!-- harness:state -->` on the memory issue (`--issue` or `.harness/config.json` ›
  `orchestration.memory_issue`): decisions in force by scope key, open PRs by stage with their head, children from
  `/claim` comments and `Claim:` lines (verdicts parsed as the merge gate parses them), decisions waiting with their age, counts per `status:` label; bounded to
  6,000 characters, refuses a hand-edited State unless `--force`, prints it when it cannot write. Child reports go on
  the child's PR in `.harness/templates/child-report.md` (`<!-- harness:report -->`, `Open questions`); resuming
  starts from the State.

- **What reviews are worth, readable without a metric**, and **lot size as a recommendation**
  ([FINOPS](docs/FINOPS.md) §2 and §5, [REVIEW-ROUNDS](docs/REVIEW-ROUNDS.md), [METHODOLOGY](docs/METHODOLOGY.md)
  §5 and §6):
  - each settled finding listed in a PR starts with `[fixed]`, `[declined: false positive]` or
    `[declined: not worth it]`; a bug found after a merge carries `Introduced by #NNN`; FINOPS §5 gives the GitHub API
    queries to read them. The harness computes nothing: lowering the reviewer tier as models improve stays the
    operator's decision;
  - no cap on lot size (recorded in `.out-of-scope/`): split as much as possible, an issue (the lot's epic, or an
    umbrella over related lots) heads the work, never a long-lived agent; a disposable `plan` agent splits; a lot
    that stays big says why in its PR. The bug template and the PR template ask for the new lines.

- **Review rounds tightened from what the reviews of this release showed**
  ([REVIEW-ROUNDS](docs/REVIEW-ROUNDS.md), [ORCHESTRATION](docs/ORCHESTRATION.md) §3):
  - a verdict lists the claims the reviewer could not check under **Unverified**, its first line ends with
    `· unverified: N`, and each point is verified or accepted before the merge; the dashboard counts merged PRs whose
    last verdict still carries unverified points (`flow-metrics.py`);
  - every reviewer states the model it actually ran on; an adversarial verdict on the author's model does not count;
  - after an APPROVED, a form-only delta gets a short confirmation on the delta, any other delta a full re-review;
  - when the review service skips the repository or never reviews the head, the code review falls back to the
    `review` job or a fresh sub-agent of another model on the diff only;
  - a reviewer works only in its own worktree, never in the author's checkout. Lessons L83 and L84.

- **Plugin renamed `belay` → `belayline`** ([ADR 0004](docs/adr/0004-plugin-named-belayline.md)): `belay` is also the
  command name of other 2026 agent-safety tools. Install with `claude plugin install belayline@belayline`; skills
  are `/belayline:<skill>`. Landscape decisions recorded in `.out-of-scope/`: guard hooks stay fail-open, no runtime
  guardrail building block.

  **Action** (plugin users only; the vendored copy is not affected): `claude plugin uninstall belay@belayline`, then
  `claude plugin marketplace update belayline` (third-party marketplaces do not refresh by default), then
  `claude plugin install belayline@belayline`. In `.claude/settings.json`, replace `"belay@belayline"` with
  `"belayline@belayline"` under `enabledPlugins`; under `extraKnownMarketplaces`, rename the key `Belayline` to
  `belayline` and set `ref` to this release's tag or later. In your own notes and scripts, replace `/belay:<skill>`
  with `/belayline:<skill>`.

- **Orchestration: wait on events, not in memory** ([ORCHESTRATION](docs/ORCHESTRATION.md) §4): subscribe the
  session to a PR's activity where the tool allows it, with one late checkpoint as a safety net.

- **Positioning** ([POSITIONING](docs/POSITIONING.md)): where Belayline sits among agent harnesses. Runtime harnesses
  gate, sandbox or replay each action; Belayline governs the process around them (intent, TDD, two traced reviews,
  bounded loops, metrics, versioned rules). Compared with Google's Elephant–Goldfish Model, which makes the same
  author / fresh-reviewer split: plan, progress and decisions in the repository rather than a long-lived agent, briefs
  instead of cold context, a reviewer of another model, the whole change rather than the spec; earlier use of these
  rules in the author's projects dated from commits (SwiftHFR, 2026-10-24). Six audited projects and one paper,
  sourced and dated (read 2026-11-10); the ideas taken are tracked in the "Landscape audit" umbrella issue.

- **No dependency left: the Node exporter of the diagrams is gone** (#57): `scripts/diagrams/package.json`, its
  3 300-line lockfile and `export-svg.cjs` (Excalidraw, React, esbuild, Playwright) are removed, with the security
  overrides they had already needed. The repository holds no dependency, as `SCOPE.md` and `CONTRIBUTING.md` say,
  and `check-framework.py` now reports any tracked dependency manifest or lockfile (`package.json`, `requirements*.txt`,
  `pyproject.toml`, `go.mod`, `Cargo.toml`…) outside `templates/`. An Excalidraw look now comes from a manual export
  (excalidraw.com → Export image → SVG, or an Excalidraw MCP) stamped by `render.py --stamp <name>`, which verifies
  the file and writes the same scene and body hashes as before: the committed SVGs are unchanged and still pass
  `--check`. The stamp records which scene the author exported from, not that the image matches it. A stale export
  is never overwritten silently: the rendering fails and names both ways out (export and stamp again, or
  `--engine builtin <name>`); `--engine excalidraw` is removed ([README-STANDARD](docs/README-STANDARD.md) §4).

- **Guide: the layers of AI** ([`docs/ai-layers/`](docs/ai-layers/README.md)), a series by audience; first part
  [apps and CLIs](docs/ai-layers/obo-agents.md): chatbot vs agent working on your behalf, four layers (presentation,
  agent, execution, inference), the contract that governs your data by plan type and platform, a tools matrix
  (Claude Code, Codex, Antigravity, Gemini CLI, Gemini Code Assist, Copilot, Cursor), what does not combine, and why
  "we approved tool X" needs one answer per layer. Two Excalidraw diagrams. Every product fact is sourced and dated
  (read 2026-11-10). Vendored with the other docs into `.harness/docs/ai-layers/`.

- **Ledger: the section alone is the entry, no label asked of the author** (#60,
  [CONVENTIONS](docs/CONVENTIONS.md) §Ledger): child and cloud sessions often cannot set labels. `pr-hygiene.yml` no
  longer fails on "entry blocks without the `ledger` label" nor on "label without a section": a stale label is one
  notice. It fails a malformed section instead (block without a type, block not closed, `None` without a reason),
  quoting the entry and the expected format; `None (<reason>)` is the one spelling of an empty section.
  `doc-steward.py pending` finds the PRs to fold from their `### Ledger` section (the label is only read as a hint),
  keeps the entries a pass did not fold pending, and lists malformed entries in the docs PR; the fold pass writes
  `ledger: done`, the only label the harness sets.

  **Action** (projects that keep a ledger): stop asking authors for the `ledger` label; a project CI check that
  requires it must drop that rule. Keep `ledger: done` in `.github/labels.local.json`.

- **README diagrams redrawn, exported by Excalidraw** (`docs/diagrams/`): mechanisms, cycle and adoption diagrams
  checked against the docs (two reviews: intent before "Ready", code on the ready PR; the dashboard reads the
  repository and CI; the harness enters the repository by a sync PR; loops bounded to 3 review rounds and 6 CI-tested
  pushes, one clean round ends the loop; four short callouts instead of one long note), one grid and one palette.
  `render.py` writes scenes in Excalifont; the SVGs are exported by Excalidraw itself (hand-drawn strokes, hachure
  fills, embedded font subset) and `--check` verifies the two hashes they carry (their scene, their own body), in
  Python (stamping: see the entry above). Vendored projects keep the built-in renderer. The overflow estimate now
  uses the Excalifont width (0.58 em per character instead of 0.52).

- **Doc steward at merge, weekly safety net** ([STEWARDS](docs/STEWARDS.md) §2): new reusable `doc-steward.yml`, opt-in
  `steward` job in `harness.yml` (it adds `closed` to the `pull_request` types; the `pr` job skips it). After each
  merge into the integration branch, `doc-steward.py pending` (vendored in `.harness/scripts/`) decides without any
  agent: merged PRs still labelled `ledger`, or `Docs:` lines naming files since the last steward PR; nothing → one
  short job. Otherwise `ledger.fold_command` folds the ledger (its own reproducible commit), `readme-progress.py`
  refreshes the progress block, a Claude agent with a read-only token edits only the declared docs, and a job
  without an agent opens or updates ONE draft PR from `docs/steward` (never a protected branch; entries it cannot
  place are listed in it). Several merges queue in one concurrency group. Monday: audit only (README, links,
  diagrams, progress block), one `type: docs` issue per gap. Merge pass skipped with a notice without
  `ANTHROPIC_API_KEY` / `CLAUDE_CODE_OAUTH_TOKEN`; never required.
- **README progress generated from the issues**: `readme-progress.py` (vendored in `.harness/scripts/`) rewrites the
  block between the `progress` markers: one row per `type: epic` lot (state, closed/total sub-issues, issue and PR
  links), otherwise one per milestone; ⚠ on an epic without sub-issue or an issue with zero or several `status:`
  labels; `--check` exits 1 on drift. `/readme-update` uses it instead of hand-written rows; `flow-report.yml` input
  `readme-progress` reports drift in the job summary (README-STANDARD §3).
- **Doc impact per PR** ([CONVENTIONS](docs/CONVENTIONS.md) §Ledger): every PR carries a `Docs:` line (doc files it
  makes untrue, or `Docs: none (<reason>)`), in the `### Ledger` section with a ledger, otherwise in the body; the PR
  template asks for it. `pr-hygiene.yml` warns (never fails) when a ready PR changes code paths without it (new input
  `docs-code-paths`, empty = off) or names a missing file; a ledger section with only this line no longer needs the
  label. New `doc-links.py` (vendored as `.harness/scripts/doc-links.py`): relative links and cross-file anchors in
  Markdown resolve, run in the docs job of `docs-security.yml` (input `doc-links`) and in the harness CI. STEWARDS §2
  describes three levels: per PR, at merge, weekly safety net.
- **Local check = the CI** ([CI-BASELINE](docs/CI-BASELINE.md) §3): skill `/local-check` writes
  `scripts/local-check.sh` from the project's workflows (`--quick` for what changed, full by default), seeded as a
  skeleton that reports INCOMPLETE until it has steps; summary and result OK / FAILED / INCOMPLETE (exit 0 / 1 / 2),
  a missing tool or another host is never green. `/lot-finish` step 1 runs it. The harness's own script replays
  `ci.yml` (drift tested).
- **Lesson classes**: `/lesson-propose` classifies each item as mechanical (proposed check as an issue, no line),
  judgment (a lesson line) or one-off (nothing); the "Lesson" form asks for the class and the check; header of
  `docs/LESSONS.md` explains them.
- **Lessons sorted** (#18): a **Class** column in `docs/LESSONS.md`; ids unchanged. 79 rows judgment, L07 enforced
  by markdownlint MD056, L53 by zizmor, L75 `mechanical, check to write` (issue to come). `/lessons-check` reads only
  the judgment rows and those whose check is still to write: 80 rows instead of 82. A test checks that every
  `L<nn>` cited in docs, skills, agents, templates and workflows exists.
- **Two explicit reviews** ([REVIEW-ROUNDS](docs/REVIEW-ROUNDS.md) §The two reviews): the adversarial review
  (intent: issue + diff + lessons, isolated fresh sub-agent that refuses to give a verdict if it cannot be isolated)
  and the code review (diff only, by the review service) are named separately; one clean round on the current head
  ends the loop (within 3 cycles) and settled findings are listed in the PR, not reopened without new evidence.
- **Renamed to Belayline** (formerly agentic-harness): repository `francoisgn/belayline-agentic-harness`, plugin
  `belay` in marketplace `belayline` (`claude plugin install belay@belayline`). The vendored folder `.harness/`,
  `harness-sync.sh`, `harness.yml` and the `harness:` markers keep their names.
- **English**: the whole harness is now in English; `i18n/` removed; files renamed (ESSENTIEL → ESSENTIALS,
  UTILISATION → USAGE, diagram and ADR names, issue forms `lesson.yml`, `task.yml`); managed block id `cadre` →
  `harness`; README progress markers `avancement` → `progress`.
- **Labels** ([ADR 0003](docs/adr/0003-labels-readable-by-axis.md), accepted): `axis: value` names (`status:`,
  `type:`, `priority:`, `difficulty:`, `needs:`); new states `status: needs-triage` and `status: ready`; old names
  kept as aliases.
- **Living README, by default** ([README-STANDARD](docs/README-STANDARD.md)): agents maintain the project README as a
  deliverable: technology badges in the header, image, Excalidraw architecture diagram, lot progress table, quick
  start, Contributing section. Skill `/readme-update` (called by `/lot-finish`), `readme-check.py` and
  `diagrams-render.py` vendored, templates `README.md`, `CONTRIBUTING.md` and `docs/diagrams/architecture.*` created
  if missing; check in `docs-security.yml` (input `readme`). Each point can be switched off in
  `.harness/config.json` › `readme`.
- **Default branch alert** (#10): the session-start hook and `harness-sync.sh` (also `--check`, exit code unchanged)
  print a 🟠 line when `integration_branch` is not the repository's default branch (workflows triggered by issues,
  comments and schedules would never run), or "could not check" when it is unknown; `pr-hygiene.yml` emits a
  `::warning::` (new input `integration-branch`). Silence with `"default_branch_check": false` in
  `.harness/config.json`.
- **Tiered CI baseline** ([CI-BASELINE](docs/CI-BASELINE.md)): hygiene, quality (one local command = the CI),
  expensive, heavy security, process; six workflow invariants; survey of three real projects.
- **Anti-bloat checks** (`check-framework.py`): size limits on skills, agents and `docs/ESSENTIALS.md` (listed
  exceptions only), skill and agent doc links must resolve, README counts and the `CLAUDE.md.block` skill list must
  match `plugins/harness/` ([CONTRIBUTING](CONTRIBUTING.md) §Size limits).
- The harness applies its own standard: README with badges and progress block, `CONTRIBUTING.md`, checked in CI.
- `scripts/diagrams/render.py`: `--dir` option.
- **Repository identity** (CONVENTIONS §Repository identity): every repository that follows the harness carries a
  description (one sentence), topics (5 to 15), a banner at the top of the README (`docs/assets/banner.svg`) and a
  social preview (`docs/assets/social-preview.png`, 1280×640, text in English, uploaded by hand by the operator). The
  doc steward checks all four (STEWARDS §2, agent `doc-steward`), ADOPTION plans for it.
- `repo-settings.py`: warns (without blocking) if the description or the topics are missing or malformed; a
  description left as the template's (`<…>`) is no longer sent to GitHub.
- The harness applies the rule to itself: description rewritten (any coding agent, no longer only Claude Code),
  topics widened to the agents covered, banner and social preview added; `check-framework.py` checks description,
  topics and images.
- **New banner and social preview** (compass motif, "Keep coding agents on track."): the README shows
  `docs/assets/banner.png`, rendered from `banner.svg` so the typeface does not depend on the reader's fonts;
  `check-framework.py` accepts a banner in `.svg` or `.png`.
- **MIT licence** (`LICENSE`): the harness had none; `harness-sync.sh` copies it into `.harness/LICENSE` with the
  vendored files.
- **`SECURITY.md`**: versions covered, private report (never a public issue), response times, scope; direct link
  from the issue template chooser.
- **Declined ideas recorded** (`.out-of-scope/`): skills invoked only by the human (`disable-model-invocation`) and one source compiled into per-tool skill formats (Cursor, Codex, Gemini CLI), each with the change that would reopen it (#19).

**Action**: point `uses:` references and the clone URL at `francoisgn/belayline-agentic-harness` (the sync rewrites
`harness.yml`); reinstall the plugin as `belay@belayline`. Then run `harness-sync.sh` again; rename the markers `harness:begin cadre`/`harness:end cadre` to `harness`,
and `avancement` to `progress` in README; run the label sync once with `apply-aliases: true`;
`.harness/docs/ESSENTIEL.md` import in CLAUDE.md becomes `.harness/docs/ESSENTIALS.md` (rewritten by the sync).
An existing README is not touched: `python3 .harness/scripts/readme-check.py` lists the gaps; to switch it off,
`"readme": false` in `.harness/config.json`. The `docs` job of `harness.yml`, if enabled, now checks the README
(`readme: false` to avoid it).
Fill in the description and the topics in `.github/repo-settings.json`, add the two images (an issue is enough to
start); the operator uploads the social preview in the repository settings. The next sync adds `.harness/LICENSE`.
Add a `Docs:` line to `.github/pull_request_template.md` (a project file, not rewritten; see the template's). The
`docs` job, if enabled, now checks relative links and cross-file anchors once the sync vendors `doc-links.py`: fix
what it lists, or `doc-links: false`; `docs-code-paths: ""` in the `pr` job silences the doc impact warning.
The next sync also seeds `scripts/local-check.sh`, which reports INCOMPLETE until `/local-check` fills in its steps
(a project with its own command names it in `CLAUDE.md` and adds `scripts/local-check.sh` to `exclude`).
After the sync, run `python3 .harness/scripts/diagrams-render.py` and commit the regenerated `docs/diagrams/*.excalidraw`
(their texts move to Excalifont); until then `diagrams-render.py --check` reports them stale. A label it now reports
as overflowing (Excalifont is wider): shorten it or widen its shape.
After the sync, the `docs` job, if enabled, fails on every workflow job without `timeout-minutes`: add one sized to
the job (`python3 .harness/scripts/job-timeout.py` lists them, file and line), or an exception with its reason in
`.harness/config.json` › `job_timeout`, or `job-timeout: false`.

## 0.3.0 — 2026-11-09

Feedback from the first consumer project: a neutral harness, rules that no longer contradict each other. **Breaking
convention change** (before 1.0.0, a MINOR may break): branches, claims and PR bodies change.

- **Neutral**: no more reference to the maintainer's other projects (names, decision numbers, measured costs,
  anecdotes); their lessons stay, reworded to hold everywhere (source "field" in LESSONS).
- **Push often, pay at "Ready"** (CI-BUDGET §2): replaces "one push per lot, no trial push". Push early and often on
  a draft PR (backup, visibility); the expensive CI only runs on the switch to "Ready" or on an explicit label
  (workflow pattern provided); one commit per review cycle; never a push "to see" on a ready PR. The dashboard no
  longer counts skipped or cancelled runs as tested pushes.
- **Claim** = comment `/claim <id>` (first line), replayed in order: the first claim wins, only repository members
  count, `/release [<id>]` gives it back; the PR carries `Claim: <id>`. Replaces "Claimed: branch …" (ESSENTIALS,
  METHODOLOGY, CONVENTIONS, ORCHESTRATION, skills, label, session-start).
- **Configurable label axes**: `.harness/config.json` → `labels.model_prefixes`, `labels.size_prefixes`;
  `/lot-start` no longer stops on a missing tier or size label (deduced from the text and the routing, stated in the
  claim).
- **Ledger**, optional building block (CONVENTIONS §Ledger): PRs no longer touch the shared logs, their entries go
  in a `### Ledger` section of the body (label `ledger`), which a steward folds after the merge into a docs PR
  reproduced by the project's script. `pr-hygiene.yml`: input `ledger-label` (section ↔ label check). `/lot-finish`
  and the PR template: issue line, `Claim:`, lot, problem / cause / change / tests, `### Ledger` only if the project
  keeps one, instead of `## Changelog`.
- **Branches** `<type>/<short-name>` (`lot`, `fix`, `feat`, `chore`, `docs`; `branch_types` in `config.json`)
  instead of `claude/<lot>`, everywhere (skills, docs, templates, sync workflow, hook message). The dashboard
  recognises an agent PR by its `Claim:` line or its generation footer.
- **guard-git** hardened: grouped options (`-fu`, `-uf`, `-nm`), abbreviations, `--force-with-lease`, `+refspec`,
  `--mirror`, `--all`, deletion of a protected branch (`--delete`, `-d`, `:branch`), `git -C`, `git -c`,
  wrappers (`env`, `command`, `exec`, `sudo`, `xargs`, `eval`, `bash -c`, `sh -c`…), subshells, groups,
  substitutions, here-documents, every separator; bare `git push`, `git push origin` and `HEAD` resolved against the
  current branch (`rev-parse`, or the branch chosen earlier on the line by `git switch` / `git checkout`), `@` as
  `HEAD`, `--tags` alone allowed, wildcard refspecs covering a protected branch refused; falls back to a cautious
  expression if the command cannot be split. Lets through `--dry-run`, `--force-if-includes` alone and unprotected
  branches; stays open on unreadable input. The server-side ruleset remains the real protection (BRANCHING-RELEASE
  §Common rules). Tests: `scripts/tests/test_guard_git.py`.
- **Managed blocks** of `CLAUDE.md` / `AGENTS.md`: `harness-sync.sh` lives in the harness repository (how to run it
  from a project); explicit precedence, project deviations in a "Harness overrides" section of its `AGENTS.md`
  (added to the template).

**Action**:
- `/harness-update` to v0.3.0; the update PR shows the new managed blocks.
- Create the "Harness overrides" section in `AGENTS.md` and write there what the project keeps its own way
  (branches, labels, claims, merge policy).
- `.harness/config.json` (project file, not rewritten): add as needed `branch_types`, `labels`
  (`model_prefixes`, `size_prefixes`; `[]` if the axis does not exist), `ledger` (`enabled`, `label`,
  `fold_command`).
- Branches and claims: move to `<type>/<short-name>` and `/claim <id>` (or record the deviation).
- `harness.yml`: remove `require-changelog: true` from the `pr` job (the PR template no longer has a "Changelog"
  section); set `ledger-label: ledger` if the project keeps a ledger, and create the labels `ledger` and
  `ledger: done` in `.github/labels.local.json`. `.github/pull_request_template.md` (project file): take over the
  new template as needed.
- Project CI: apply the pattern of CI-BUDGET §2 (expensive jobs skipped on a draft, unless an explicit label).

## 0.2.0 — 2026-11-07

Intent, TDD, FinOps, stewards, compliance, security and flow measurement.

- **Open to all**: no more reference by name to the creator (roles: maintainer, operator; plugin author
  "Belayline contributors"); the harness applies to any coding agent (Claude Code, Codex CLI, Cursor, Gemini
  CLI, Copilot, Aider…; loaded through `AGENTS.md`, natively or to be enabled depending on the tool: ADOPTION
  §Connect your coding agent), Claude Code remaining the adapter provided (plugin, hooks, `.claude/`); comment footer
  naming the agent; model tiers per provider (ORCHESTRATION §2).
- **Method**: mandatory intent for issues (user story, error behaviours, Given / When / Then criteria, definition of
  done: METHODOLOGY §2 bis) and TDD (§2 ter); richer issue forms; ESSENTIALS (French, English).
- **Docs**: FINOPS (SPOC orchestrator as the only long-lived agent, context in the repository, model routing, quotas
  and resuming, bounded loops, drift signals), STEWARDS (upkeep roles, non-technical report), REVIEW-SERVICE
  (in-house review service), COMPLIANCE (compliance reviewers), USAGE (step-by-step guide, SwiftHFR example),
  ADR 0002; CI-BUDGET §3 (secrets and variables) and §5 (agentic volume); ORCHESTRATION §7 (**agent naming**
  `<project>.<orchestrator>.<role>.<target>`, checked in CI); LESSONS: lessons reported through issues.
- **Agents** (vendored into `.claude/agents/`): `adversarial-reviewer`, `issue-steward`, `doc-steward`,
  `flow-monitor`, `compliance-gdpr`, `-eu-ai-act`, `-nis2`, `-iso27001`, `-soc2`, `-tisax`, `-pci` (DSS, PIN, P2PE),
  `-hds`, and the generic reviewer `compliance-reviewer`. Requirement identifiers not verified against the official
  text are marked "(to verify)".
- **Pluggable compliance** (COMPLIANCE §2): per compliance framework, built-in agent, company agent, or spec only
  (`docs/compliance/<id>.md`, template provided) applied by the generic reviewer; scope decided without tokens by
  `paths` / `keywords`; resolution and validation by `compliance-plan.py` (vendored, tested).
- **First-pass quality**: the dashboard measures the ratio of PRs with a problem (finding in adversarial, AI,
  compliance, CodeRabbit or human review), agents / humans, and the correction effort (commits after the first
  finding, time to merge); traceability rule for each verdict (REVIEW-ROUNDS §Traceability).
- **Repository settings "as code"**: `.github/repo-settings.json` (description, topics, rulesets) applied on merge
  by `repo-settings.yml` / `repo-settings.py` (secret `REPO_ADMIN_TOKEN`), drift checked every week; the harness
  uses it for itself (`settings.yml`). Required checks verified against the real job names.
- **Diagrams**: README illustrated with three diagrams (mechanisms, cycle of a change, leveraging the harness),
  source `docs/diagrams/*.json`, editable `.excalidraw` scene and SVGs rendered by `scripts/diagrams/render.py`
  (checked in CI).
- **Extension points** (ADOPTION §Replace or extend a building block): each building block of the harness can be
  kept, replaced by the company's own, or extended.
- **Skills**: `/intent`, `/lesson-propose`, `/status-report`, `/compliance-review`; `/lot-start` sets the agent
  identifier.
- **Reusable workflows**: `security.yml` (Semgrep CE, Trivy, gitleaks), `flow-report.yml` ("Project dashboard"
  issue), `ai-review.yml` (AI review, pinned claude-code-action, never required).
- **Script** `flow-metrics.py` (vendored into `.harness/scripts/`): milestones, bottlenecks, stalled work, CI and
  review loops, agents / humans ratio, time to merge, CI minutes; unit tests.
- **Labels**: `leçon`, `tableau de bord`, `revue: aucune`, `conformité` (names at that version; renamed since, see
  Unreleased). `.harness/config.json`: `compliance` key.
- **Harness CI**: consistency check (`check-framework.py`: skills, agents, manifest, labels, naming), Python tests,
  gitleaks; Dependabot for actions; "Lesson" issue form.

Additional action: create the `REPO_ADMIN_TOKEN` secret so that the `settings` job applies
`.github/repo-settings.json` (otherwise it only warns).

Fix: the harness CI listened to `main`, the default branch is `master`.

Action: `/harness-update` to v0.2.0. In `harness.yml` (project file, not rewritten): add the `schedule` trigger and
the `flow` job (see the template), enable `security` and `review` as needed. Fill in `compliance` in
`.harness/config.json` and exclude the compliance agents you do not need.

## 0.1.0 — 2026-11-07

First version, distilled from HFRnow (`dev-swift`) and another project.

- Docs (French): ESSENTIALS (rules loaded in every session), METHODOLOGY, CONVENTIONS, LESSONS (82 scoped lessons,
  sources cited), ORCHESTRATION, REVIEW-ROUNDS, BRANCHING-RELEASE, CI-BUDGET, MAC-HANDOFF, ADOPTION, ADR 0001 and
  ADR template. English edition of ESSENTIALS and of the `CLAUDE.md`/`AGENTS.md` blocks (`i18n/en/`).
- Canonical label taxonomy (type, priority, model, size, status, host) with `axis` and `aliases`.
- Templates: `CLAUDE.md`/`AGENTS.md` block, issue forms (test feedback, bug, feature, task), PR, lot, markdownlint,
  `.harness/config.json`, calling workflows `harness.yml` and `harness-sync.yml`.
- `scripts/harness-sync.sh`: idempotent vendoring (modes copy, tree, block, seed, jsonmerge, refbump), lock with
  fingerprints, `--check`, `--dry-run`, `--force`, `--skip-workflows`, `--skip-seed`, per-project language and
  exclusions.
- Plugin `harness` (marketplace `Belayline`): six skills, `guard-git` hook (force push, push to a protected
  branch, `--no-verify`), reminder hook at session start.
- Reusable workflows: `labels-sync`, `issue-hygiene`, `pr-hygiene`, `docs-security`.

Action: adoption, see docs/ADOPTION.md.
