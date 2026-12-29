# Review service: the in-house equivalent of CodeRabbit

Definition of the harness's automatic PR review service: the **code** review ("is the code correct and clean?",
input = the diff). It **complements** the session's adversarial review, the **intent** review
([ORCHESTRATION](ORCHESTRATION.md) §3, [REVIEW-ROUNDS](REVIEW-ROUNDS.md) §The two reviews), and does not replace it. Implementation: reusable workflow
`.github/workflows/ai-review.yml` (action `anthropics/claude-code-action`, pinned by SHA; or, with `engine: api`, one
direct Messages API call, [§4](#credit-that-does-not-cover-claude-code-engine-api)).

## 1. Service contract

| Item | Definition |
|---|---|
| Trigger | **Ready** PR (`ready_for_review`, then `synchronize`); never a draft; project-local label `review: skip` → skipped |
| Inputs | Diff `base...head`, `CLAUDE.md`, `ESSENTIALS.md`, `LESSONS.md`, project instructions (`.harness/review-instructions.md`); the issue intent is the adversarial review's input, not this one's |
| Output | **One** review comment per head: verdict `APPROVED` / `CHANGES REQUESTED`, numbered findings (High / Medium / Low / Nit, `file:line`, failure scenario, fix), "Verified" list |
| Rights | Read the code. With `claude-code` the agent has no tool but reading ([below](#what-the-reviewer-can-do)); the workflow posts its answer as a PR **comment**, never a GitHub review: it cannot approve, even under prompt injection. No commit, no push, no merge |
| Model | Tier ≥ the issue's, **other** than the author if possible; default: solid; frontier for risky flows |
| Secrets | `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` (repository or organisation secret), or none with keyless workload identity federation ([§4](#keyless-auth-wif)); no credential → skipped with a notice. `engine: api`: the key or federation only |
| Forks | Job skipped by its head repository, whatever the credential (a fork has no secret either); this is why the check is **never required** in the ruleset |
| Cost | 1 Linux job + the tokens of one review; cancelled by a new push (`concurrency`); bounded turns |

## 2. What sets it apart from a generic bot
- It judges against **our** rules: lessons (`L..`), conventions, definition of done, cited sources, CI budget.
- It does not comment on style that a linter catches, and groups the cases of one class (fewer rounds).
- An exploitable flaw is never detailed publicly.
- Its findings follow [REVIEW-ROUNDS](REVIEW-ROUNDS.md) like CodeRabbit's: a claim to verify, one commit
  per round, one reply per thread.

## 3. Optimising rounds (agentic volume)
A repository where agents push most of the commits multiplies reviews. Levers, from most to least effective:
1. **Prevent**: `/lessons-check` and the adversarial review **before** "Ready"; the service must find only what
   escaped both. A finding already in LESSONS = the self-review needs tightening.
2. **One review per ready head**, not per push: frequent pushes to the draft while working (no review), one push per
   round once it is ready. CodeRabbit's defaults review every push: the harness seeds settings that do not
   ([§5](#5-coderabbit-in-a-harness-project)).
3. **Incremental review**: on the next round, instruct it to review only `last-reviewed-sha...head` (the service reads
   its previous review).
4. **Bound**: a round with no finding on the current head ends the loop; beyond 3 rounds, minor findings are deferred and a real defect needs
   the operator's go ([REVIEW-ROUNDS](REVIEW-ROUNDS.md) §Convergence, [FINOPS](FINOPS.md) §3). Settled findings are listed in the PR and not reopened without new evidence.
5. **Grade**: project-local label `review: skip` for trivial PRs (patch Dependabot, typo), frontier model only
   on the labels `type: security`, `difficulty: medium` or `difficulty: hard`.

## 4. Setting it up in a project
1. Secret `ANTHROPIC_API_KEY` (or Claude Code OAuth token), or keyless auth (below); Claude GitHub app installed by
   the owner (L57).
2. In `.github/workflows/harness.yml`, enable the `review` job (commented template).
3. Optional: `.harness/review-instructions.md` (rules per directory, like CodeRabbit's `path_instructions`).
4. If CodeRabbit stays installed: keep both for a while, compare the relevant findings over 10 PRs, then
   keep only one (do not pay twice).

### Keyless auth (WIF)

Optional, for `ai-review.yml` and `doc-steward.yml`: the job exchanges its GitHub OIDC token for a short-lived
Anthropic token (workload identity federation), so no API key is stored in GitHub. The inputs and the precedence are
those of `anthropics/claude-code-action`
([setup.md](https://github.com/anthropics/claude-code-action/blob/main/docs/setup.md#workload-identity-federation),
[WIF docs](https://platform.claude.com/docs/en/manage-claude/workload-identity-federation)).

1. **Claude Console** › Settings › Workload identity (organisation admin): an issuer
   `https://token.actions.githubusercontent.com`, a service account, and a federation rule targeting it. Keep the rule
   as narrow as the two workflows need
   ([GitHub Actions guide](https://platform.claude.com/docs/en/manage-claude/wif-providers/github-actions#restrict-which-workflows-can-authenticate)):
   - **Claims**: `repository` **and** `repository_id` of the one repository that calls the workflows (the id survives
     a rename or a re-created repository). Owner-wide (`repository_owner` + `repository_owner_id`) is the looser
     trade-off: every repository of the owner can then mint a token, and without a `ref` constraint so can a
     `pull_request` run from a fork when that run is given an OIDC token (Anthropic's guide warns about exactly this).
   - **Condition** (CEL): `claims.event_name in ["pull_request", "workflow_dispatch"]`, the only events on which an
     agent job runs (review: `pull_request`; steward: `pull_request` closed, `workflow_dispatch`; the weekly audit has
     no agent). Never `push`, never `pull_request_target` (it runs with the base repository's rights on a fork's PR).
     Add `&& claims.job_workflow_ref.startsWith("francoisgn/belayline-agentic-harness/.github/workflows/")` so that
     only the harness workflows can authenticate, not any other workflow of the repository (`job_workflow_ref` is the
     reusable workflow that runs the job, [GitHub OIDC reference](https://docs.github.com/en/actions/reference/security/oidc#custom-claims-provided-by-github);
     use your fork's path if you call a fork).
   - **Workspace**: enable the rule for **one dedicated workspace** with a spend limit, so a leaked or misused token is
     bounded. A rule enabled for several workspaces needs the `anthropic_workspace_id` input as well, otherwise every
     exchange fails with an opaque 401; Console › authentication history shows the reason (`workspace_id_required`)
     ([WIF reference](https://platform.claude.com/docs/en/manage-claude/wif-reference#token-exchange-request)).
2. **Repository variables** (not secrets, these are identifiers): `ANTHROPIC_FEDERATION_RULE_ID` (`fdrl_…`),
   `ANTHROPIC_ORGANIZATION_ID` (organisation UUID), and `ANTHROPIC_WORKSPACE_ID` (`wrkspc_…`) only for a
   multi-workspace rule.
3. **Caller job**: harness **0.11.0** or later (the release whose CHANGELOG lists #259; on an older pin an unknown
   `with:` input invalidates the whole caller workflow, every job of `harness.yml`), `id-token: write` in its
   `permissions` (a reusable workflow gets no more than its caller grants), and the inputs:

   ```yaml
   permissions:
     contents: read
     pull-requests: write
     issues: read
     id-token: write
   uses: francoisgn/belayline-agentic-harness/.github/workflows/ai-review.yml@v1.2.1   # or later; sync the harness to the same release first (§4)
   with:
     anthropic_federation_rule_id: ${{ vars.ANTHROPIC_FEDERATION_RULE_ID }}
     anthropic_organization_id: ${{ vars.ANTHROPIC_ORGANIZATION_ID }}
     # anthropic_workspace_id: ${{ vars.ANTHROPIC_WORKSPACE_ID }}   # multi-workspace rule only
   ```

Rule and organization inputs set: the workflow does **not** pass `ANTHROPIC_API_KEY` / `CLAUDE_CODE_OAUTH_TOKEN` to
the action (a static credential would win over federation), so a secret left in place is ignored. Only one of the two
set: the job fails. Neither: the secrets, as before. The action's `classify_inline_comments` needs an API key and is
skipped under federation; the review service posts one PR comment and no inline comment, so nothing changes here.
**Forks**: a PR from a fork never reaches the agent, whatever the credential: `ai-review.yml` skips it by its head
repository, and `doc-steward.yml` skips a merged fork PR the same way (the next pass folds it). This guard is explicit
because the OIDC token alone does not stop a fork: a fork's `pull_request` run gets a read-only `GITHUB_TOKEN`, but a
private repository can send write tokens to fork PRs
([GitHub: workflows for forks of private repositories](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository#enabling-workflows-for-forks-of-private-repositories)).
Switch-off: empty the variables (or drop the inputs).

### Credit that does not cover Claude Code: `engine: api`

Both workflows run Claude **Code** by default (`anthropics/claude-code-action`). Some Anthropic credit pays for the
Claude API but not for Claude Code, e.g. a promotional "API credit" valid for the Agent SDK, the API, Batch, the
Playground and managed agents: with it, the action fails with `400 billing_error` ("Credit balance is too low") while a
plain Messages call with the same key or federated token succeeds (observed on 2026-12-17 on an organisation holding such credit; the credit's own terms list the products it
covers). For that case both workflows take the input `engine: api` (default
`claude-code`, unchanged), which replaces Claude Code (harness 1.1.0 or later) by direct calls to `POST /v1/messages`
(`.harness/scripts/claude-api.py`, standard library, `anthropic-version: 2026-10-21`,
[API versions](https://platform.claude.com/docs/en/api/versioning)):

| | `claude-code` (default) | `api` |
|---|---|---|
| Credentials | `ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN` or federation | `ANTHROPIC_API_KEY` (`x-api-key`) or federation (the script exchanges a GitHub OIDC token itself and renews before expiry or once on a 401, always from a new OIDC token, so a pass may outlast one token, [token exchange](https://platform.claude.com/docs/en/manage-claude/wif-reference#token-exchange-request); both tokens masked, never on a command line). `CLAUDE_CODE_OAUTH_TOKEN` alone → skipped with a notice |
| Review | an agent that reads the repository, [instructions from the base branch](#what-the-reviewer-obeys), incremental after its first review ([starting point](#where-an-incremental-review-starts)) | one call over the diff (`base...head`, truncated past 150 kB and then said so), the rules (`CLAUDE.md`, `AGENTS.md`, `ESSENTIALS.md`, `LESSONS.md`, project instructions) and the script **read from the base branch**, never from the PR head; one comment per head (hidden marker `belayline-ai-review head=<sha>`, a re-run posts nothing), same format; the workflow writes the verdict line itself (model the API reports, reviewed head), refuses an approval with other text before it or on its line, drops one plain line before CHANGES REQUESTED, posts a quoted harness marker inert (`<! --`) and refuses a reply holding a second verdict (by design also a reply line that quotes the verdict format, or starts with a verdict word and holds "head": no comment, a warning). The PR's `.gitattributes` cannot hide a change (overridden in the runner's clone); the comment lists what the model was not shown (each binary file, the diff past the cap) and the workflow adds it to the verdict line's `unverified: N`, on top of the model's own count |
| Doc steward | an agent edits the named files | one call per file a `Docs:` line names (at most 10 per pass, 48 kB each): the file, then per PR its title, body and diff excerpt (truncated). The reply is `NO_CHANGE`, `UNPLACED: <reason>` or the whole file between two marker lines carrying a per-run nonce; it is written to that path only (relative, `.md`, existing regular file, no symlink, never `.github/`, `.harness/`, `.git/`) and never run. A truncated reply, any other text, or a file shrunk by more than half is not applied. The summary gives the lines added and removed per file; an update that removes many (over 20 % of the file and at least 5, or 20 more than it adds) is applied and listed to be checked. CRLF files stay CRLF, a file that mixes line endings is left alone |
| Failure | review: a warning and a job summary line, not a red run ([below](#when-the-review-cannot-run)); doc steward: the step fails | a warning, never a red run: no review comment; the steward lists every file not updated as unplaced in its docs PR or, when the pass changed nothing and opens none, in the job summary. A refusal (billing, credential, permission, model, a redirect, never followed) or an outage after one retry stops the pass |
| Cost | turns of the agent | tokens of the calls, with two thresholds for the steward, 400k tokens and 18 minutes per pass, checked before each call: the call under way may go past them (the job itself stops at 30 minutes); each call's `usage` in the job summary |

#### What the reviewer obeys

Both engines take their instructions from the base branch, so a PR that changes a rule is reviewed under the old one;
the change is still in the diff to review. A file that only the PR has is not an instruction; a file missing on the
base does not stop the review.

| | Read from | By |
|---|---|---|
| `api`: script, `CLAUDE.md`, `AGENTS.md`, `ESSENTIALS.md`, `LESSONS.md`, `prompt-file`, language | base | `git show`, named files only: no `@` import, no nested file |
| `claude-code`: `prompt-file` (in the prompt), language, `CLAUDE.md`, `AGENTS.md`, their imports, per-folder rules, `ESSENTIALS.md`, `LESSONS.md` | a copy of the whole base tree in `belayline-review/base/` of the runner's temporary folder, outside the checkout | the prompt names that copy as the only instructions, and the checkout (`.claude-pr/` included) as data under review |
| `claude-code`: what Claude Code loads by itself (`CLAUDE.md` and imports, `CLAUDE.local.md`, nested ones, `.claude/` settings, hooks, rules, agents, skills, commands, `.mcp.json`) | nothing from the checkout | `claude_args`: `--setting-sources user --strict-mcp-config` |

For the last line, the pinned action
([restore-config.ts](https://github.com/anthropics/claude-code-action/blob/d305b0f28abc435c6c13fb5a49abec683fbfc74f/src/github/operations/restore-config.ts#L31-L41))
already takes `.claude/`, `.mcp.json`, `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md` and a few others from the base
branch, **at the repository root only**, and keeps the PR's version in `.claude-pr/`. It does not cover nested or
imported files, hence the switch above. Checked on 2026-12-24 with
Claude Code 2.1.337, the version that pin installs: with these two arguments, a repository holding each file above
sent none of their content to the model and ran no hook or server. Re-check it when the pin moves. A project's
`.claude/` settings (permissions, hooks, skills, plugins, MCP servers) therefore do not apply to the CI review.

**What stays possible**: the diff, the PR text and every file of the checkout are untrusted input, and "never follow"
is an instruction to a model, not a barrier; under `pull_request`, GitHub runs the workflow files of the PR itself, so
a PR from a branch of the repository can change the caller job (its pin, its inputs). The review stays advisory.

#### What the reviewer can do

With `claude-code`, the agent's tools are `Read`, `Grep` and `Glob` (`--tools`): no shell, so no `git` and no `gh`, no
write, no network, no MCP server, no subagent. It reads the checkout, but not `.git/` (which holds the action's token),
and one folder the workflow prepares: `diff.patch` (with git's external diff and textconv off), `log.txt` (commit
subjects), `base/` and `previous-review.md`. It does not see PR comments, nor the PR's title and body.

Its final answer is the review. A later step, which runs no agent, reads it from the action's execution file and runs
`claude-api.py post-review` from the base branch: same checks as `engine: api`. Credential shapes are replaced by `***`
and quoted harness markers made inert (`<! --`) first; then: one verdict line, first (one plain line before
CHANGES REQUESTED is dropped; before APPROVED, or a longer lead, a line naming a verdict, a quote or a code fence, the
reply is refused), no other verdict, 60,000 characters at
most, one comment per head.
The workflow writes the verdict line itself (model, reviewed head). An answer that is missing or fails a check is a
warning and no comment, never an approval. The step posts with the job's `GITHUB_TOKEN` (`pull-requests: write`, which
the job already had); the action has revoked its GitHub App token by then.

The paths `Read` may open are enforced by Claude Code, not by the workflow. Checked with Claude Code 2.1.337 and the
pinned action's argument parser against a local stand-in for the API: `.git/config`, files outside the checkout and the
folder, and symbolic links to either were refused. Re-check it when the pin moves.

#### Where an incremental review starts

With `claude-code`, the workflow chooses it before the agent runs (`claude-api.py last-reviewed`, read from the base
branch); the agent is told never to take it, or its previous findings, from a PR comment. The sha goes into the prompt
only when all of this holds, otherwise the prompt asks for the full diff:
- the API says `github-actions[bot]` wrote the comment, the account of the job's `GITHUB_TOKEN`. Reviews that earlier
  versions posted as `claude[bot]` are no longer believed: the first run after the upgrade reviews the full diff;
- the comment was never edited, its first line is the engine's hidden marker and its second the verdict line (a quote
  or a code block is not read). Only the
  latest such comment counts: when it is refused, no older one is taken;
- it is not the review of a diff that `engine: api` truncated (the comment lists what was cut): after a switch of
  engine, what that review did not see is read again;
- it names one commit (7 to 40 characters) of the PR: an ancestor of the head, not the head, not already in the base.
  A force-push or a rebase therefore gives a full review;
- every page of comments was read (2,000 at most). An API error gives a full review. A base branch without the script,
  or with one that cannot post (run the harness sync), gives no review and a warning.

The previous review is handed to the agent as a file in the prepared folder. The `api` engine is not concerned: it
always reads the whole diff.

**What stays possible**, so the incremental review is advisory, never proof that every commit was read:
- the reviewer can be made to write the line. It reads untrusted text: an injection in the diff or a file can make it
  answer a verdict it should not, such as an approval of code it did not read. The head in the line is written by the
  workflow, so it cannot name a commit that was not there;
- anything else that posts as `github-actions[bot]` with the marker first is believed too: another workflow of the
  repository that starts a comment with text someone else chose;
- after the PR's base branch is changed, commits that the old base held and the new one does not are not re-read if
  they precede the last reviewed head.

A user, another bot or a lookalike account cannot choose the starting point. For a full review again, delete the
review comments of `github-actions[bot]` on the PR, then re-run the job.

**What a PR cannot hide from either engine.** `.gitattributes` (`binary`, `-diff`, `linguist-generated`, a diff
driver, in any folder) is overridden in the runner's clone; a submodule that `.gitmodules` says to ignore stays in the
diff; the base is read by its full ref name, so a tag named `origin/<base>` changes nothing. This also undoes the
marks a project sets on purpose, such as `-diff` on a lockfile: text files now appear in full, at the cost of turns
(`claude-code`) or of room under the diff cap (`api`). The base branch's `.gitattributes` is not read back.

**What can still be missing**, so a green review is not proof that every line was read:
- a file git detects as binary from its content (a NUL byte is enough in a source file). `api` lists each one;
  `claude-code` is told to read such a file in the checkout if it should be text and to name what it did not see under
  "Unverified";
- the content of a submodule or of a Git LFS file: the diff shows only the commit a submodule moved to, or the LFS
  pointer;
- `claude-code` is an agent: reading the whole diff and filling the "Unverified" list are instructions in its prompt,
  and nothing checks that it did.

PR text and diffs are untrusted data in both engines; the model's answer is text, which the workflow checks
and never executes. It can still hold what the agent read, such as a file of a private repository, in a comment that
those who see the repository can read; the redaction only knows the shapes of credentials. Switch-off: drop `engine: api`.

### When the review cannot run

With either engine, `ai-review.yml` does not end red when the review could not run (call refused: billing,
authentication, rate limit, overload; outage): a red check would point at the PR. The verdict is the review comment,
never the colour of the check: a green `AI review` with no comment on the head means **not reviewed**.

**The merge gate no longer stops on such a run.** Its CI line (`merge-gate.py`) judges every check run on the head,
this one included: a failed `claude-code` run, a turn limit that the PR's size caused included, used to be red there
and is now green. The gate has no line for the code review, so none of its lines reports that it is missing. Its
approval line is unchanged: the adversarial review verdict on the head is asked for as before, with the same
exceptions ([CONVENTIONS](CONVENTIONS.md) §Pull requests). Before merging, look for the `**AI review (…)**` comment
naming the head: without it, the head is not reviewed, and the `AI review` run's warning says why. Re-run the job, or
have the head reviewed another way.

One case has no warning: a run still going at the job's `timeout-minutes` (20), such as a call that hangs, is
cancelled. The check is then not green.

- `claude-code` (default): a `::warning::` and a job summary line saying that no complete review is confirmed for the
  head (no comment is posted), with the error fields of the action's execution file (error kind of the last answer, HTTP
  status, message: 300 characters, credentials redacted; never the prompt). A billing refusal points to `engine: api`.
  The same applies to what the action refuses before it calls Claude (a permission of the caller, a bot actor, its
  installation): no error text then, and the cause is in the error annotation of the `Review` step, which the run keeps.
  A turn limit (`max-turns`) is reported the same way.
- `claude-code`, run ended well but its answer fails a check or cannot be posted: a `::warning::`, no comment.
- `api`: a `::warning::` naming the likely causes; the script's message is in the log.
- Both: an invalid `engine` input or half a federation pair still fails the `Credentials` step.

`doc-steward.yml` with `claude-code` still ends red when the call is refused.

## 5. CodeRabbit in a harness project
CodeRabbit's defaults break "one review per ready head": `reviews.auto_review.auto_incremental_review` defaults to
`true` ("Re-run the review on each push") and `auto_pause_after_reviewed_commits` to `5`. Below 10 stars it does not
review on its own at all ("does not receive automatic reviews because it has fewer than 10 stars", ezzz/HFRnow#906);
a `@coderabbitai review` comment starts one.

**Seeded settings.** The sync creates `.coderabbit.yaml` from `templates/.coderabbit.yaml` when it is missing and
never rewrites it (`seed` in `harness.manifest`). Keys, as the
[configuration reference](https://docs.coderabbit.ai/reference/configuration) states them (read 2026-11-15; the
`high_level_summary` row on 2026-12-24):

| Key | CodeRabbit default | Seeded | Meaning (quoted) |
|---|---|---|---|
| `language` | `en-US` | `en-US` | "Set the language for reviews by using the corresponding ISO language code." Set the project's |
| `reviews.high_level_summary` | `true` | `false` | "Generate a high-level summary of the changes in the PR description or walkthrough." Off: the bot does not edit the description |
| `reviews.path_filters` | `[]` | `!.harness/**`, `!.claude/skills/**`, `!.claude/agents/**` | "Specify file patterns to include or exclude in a review using glob patterns (e.g., `!dist/**`, `src/**`)." Excludes the vendored harness |
| `reviews.auto_review.enabled` | `true` | `true` | "Review PRs automatically." |
| `reviews.auto_review.drafts` | `false` | `false` | "Include draft PRs." |
| `reviews.auto_review.auto_incremental_review` | `true` | `false` | "Re-run the review on each push." |
| `reviews.auto_review.auto_pause_after_reviewed_commits` | `5` | `2` | "Pause automatic reviews after this many reviewed commits since the last pause. Set to 0 to disable." A backstop if incremental review is turned back on |

`@coderabbitai review` "Reviews the commits pushed since CodeRabbit's last review of the pull request" and "Works
whether or not automatic reviews are enabled for the repository"
([review commands](https://docs.coderabbit.ai/reference/review-commands), read 2026-11-15).

**A review bot comments; it does not edit a ready PR's title, description or labels.** This holds for CodeRabbit and
any other bot a project adds. An edit is a `pull_request: edited` event: it restarts the workflows that listen to it,
and rewrites a body its author had finished. CodeRabbit writes outside its comments in these cases
(reference read 2026-12-24; the comment command 2026-12-29):
- `reviews.high_level_summary` left at `true`: the summary goes into the description;
- `reviews.high_level_summary_placeholder` (default `@coderabbitai summary`) written in a description: "If
  `high_level_summary` is false, the summary is still generated when this placeholder is present";
- `@coderabbitai summary` posted as a comment: "CodeRabbit updates the summary text to the description"
  ([commands guide](https://docs.coderabbit.ai/guides/commands));
- `reviews.auto_title_placeholder` (default `@coderabbitai`) written in a title: "Add this keyword to the PR title to
  auto-generate a title";
- `reviews.auto_apply_labels` turned on (default `false`): "Automatically apply suggested labels to the PR."

So write neither placeholder in a PR, nor that command in a comment. **A project that already has a `.coderabbit.yaml` changes nothing by updating**:
the sync never rewrites it. Add `high_level_summary: false` under its `reviews:` key. To keep a summary, its own choice,
replace that line, under the same `reviews:` key, with `high_level_summary_in_walkthrough: true`, "Include the high-level summary in the
walkthrough comment", and leave `high_level_summary` at `true`: `false` is documented "to stop CodeRabbit from writing a
summary" ([PR summaries](https://docs.coderabbit.ai/pr-reviews/summaries), read 2026-12-29; not tested here).

**What is left of #313 since 1.1.0.** The template's `harness.yml` no longer listens to `edited`, so a bot edit starts
`harness-pr.yml` only, which owns no required check. A PR can still end `blocked` with every check green where the
project's `harness.yml` was not split yet ([ADOPTION](ADOPTION.md), the #313 upgrade), or where a workflow of its own
listens to `edited` and carries a required check. In that case compare the last two runs of that workflow on the head
and their triggering actor before suspecting the ruleset; the workaround is in
[CONVENTIONS](CONVENTIONS.md#pull-requests) (draft, then "Ready for review" again).

**Who asks for the review of a later head.** `.harness/config.json` › `coderabbit.agent_requests_review`, default
`false`; an operator turns it on for the repositories where agents may post the request themselves (operator
decision, 2026-11-15). On, `/review-round` posts `@coderabbitai review` followed by `Head: <sha>` itself, and only
when all hold: the PR is ready (never a draft); CodeRabbit has no review of that head; no comment already asks for
that head. At most one request per head SHA: if the bot stays silent after it, the round falls back as
[REVIEW-ROUNDS](REVIEW-ROUNDS.md) §The two reviews says, and never posts again for that head (no loop). Post it
with `gh api`, then read the stored body back (`gh api repos/<o>/<r>/issues/comments/<id> --jq .body`): a request
whose mention came out altered (LESSONS L46) does not count; delete it and the operator posts it. CodeRabbit ignored
a request posted with `GITHUB_TOKEN` (`github-actions[bot]`) in one test (2026-12-14, #251). Off, the agent asks the
operator to post it, as before.

**Free-tier limits** (CodeRabbit docs, read 2026-12-02):
- Reviews: the Free plan allows "1 (Summary only)" PR review per hour per developer, and "150" files per review
  ([plans, Rate limits](https://docs.coderabbit.ai/management/plans#rate-limits)); review limits are "enforced per
  developer over rolling time windows". A rate-limited push gets a comment and a passing check "Review rate limited"
  ([rate limits](https://docs.coderabbit.ai/management/rate-limits)). Its review footers say the same (about 1 review
  per hour): the allowance, like the chat-message limit, is shared by all repositories of the same owner/account, and
  a request over it is dropped, not queued; ask again with `@coderabbitai review` after the time CodeRabbit gives.
- Chat: "CodeRabbit limits how many chat messages each person can send in an hour", the number "comes from the plan of
  the organization or account that owns the repository", the window is fixed, one hour, and about 20 messages in
  10 seconds in one repository pause chat there for about a minute
  ([chat](https://docs.coderabbit.ai/guide/chat#chat-rate-limits)). The plans page lists the Free plan's Chat as
  "N/A": the number is **not stated** there. Issue #163 cites 25 messages per hour per owner and a 100-file free limit (25 per hour from the chat docs URL; the 100 files
  without a source); what the first adopter observed was "Rate Limit Exceeded … wait 22 minutes" after 18 thread replies
  plus follow-ups. The docs read today say Chat "N/A" and 150 files: not reconciled. "Summary only" on the Free plan
  may mean a review without inline findings. Chat counts while `chat.auto_reply` is on and CodeRabbit started the
  thread, a lever not tested here.
- Automatic reviews: "For public repositories with less than 10 stars, CodeRabbit requires reviews to be triggered
  manually" (plans page): `coderabbit.agent_requests_review` must be on, or the operator posts `@coderabbitai review`.
  The harness's own repository posts it from `.github/workflows/coderabbit-trigger.yml`, once per ready PR, with a
  user's token, not `GITHUB_TOKEN` (CodeRabbit ignores `github-actions[bot]`, tested on #252): secret
  `CODERABBIT_TRIGGER_TOKEN`, a fine-grained PAT limited to the repositories that use the trigger ("Pull requests:
  read and write" only); the opt-in workflow for projects is still to do (#251).
- Consequence for the rounds: batch the replies on CodeRabbit threads ([REVIEW-ROUNDS](REVIEW-ROUNDS.md) §CodeRabbit
  threads), and the seeded `path_filters` exclude the vendored harness (`.harness/**`, `.claude/skills/**`,
  `.claude/agents/**`) so a PR that updates it stays under the file cap; the project's own skills and agents there are
  excluded too, so narrow the globs if it has some. Limits change: read the pages before relying
  on a number.

**Draft to ready: to verify.** Neither page above says whether CodeRabbit reviews a PR when it moves from draft to
ready with these settings, and CodeRabbit skips this harness's repository, so it was not tested here. Test it once
on a real PR of a project with the seeded `.coderabbit.yaml` and write the result here:
1. Open a PR as a draft and push one commit: CodeRabbit must not review (`drafts: false`).
2. Mark it "Ready for review" without pushing, wait 10 minutes: note whether CodeRabbit reviews that head.
3. Push one more commit to the ready PR, wait 10 minutes: note whether it reviews it (expected: no, incremental
   review off). If step 2 gave no review, `@coderabbitai review` is the way to get the first one, as for later heads.
