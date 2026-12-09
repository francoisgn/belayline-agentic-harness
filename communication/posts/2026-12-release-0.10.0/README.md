# LinkedIn, December 2026: Belayline 0.10.0, the last stop before 1.0

Status: **ready to publish**. Author: the operator. Carousel in [direction A](../../identity.md).
LinkedIn document title: `Belayline 0.10.0: before 1.0` (28 characters).

| File | What |
|---|---|
| [`carousel.pdf`](carousel.pdf) | Carousel, 8 pages, 1080 × 1350: navy cover and close, white pages in between |
| [`carousel-cover.png`](carousel-cover.png) | Page 1, as a preview |
| [`carousel.py`](carousel.py) | The generator: `python3 carousel.py out.html docs/assets/social-preview.svg [inter-font-dir]`, then print `out.html` to PDF at 1080 × 1350 with a headless browser (Inter from `@fontsource/inter`, OFL, for the render only) |

## The post (paste as is)

```text
Belayline 0.10.0 is out, the last stop before 1.0.

Before writing it, I measured where coding agents actually slip. 15 repositories that use the harness, 725 pull requests merged since each adopted it, 393 left once chores, docs-only, tests-only and CI-only changes are set aside.

The steps of the work hold: only 2% went "ready" before any review.

The merge leaks:
- 8% were merged on a last verdict that asked for changes
- 7% were merged on an approval given before the base branch was merged in
- 20% got code commits after the last verdict, many of them the small fixes the reviewer had asked for

So 0.10.0 puts the rules where the work ends:
- the merge gate becomes a status on every pull request, which you can make a required check; it is read from the integration branch, so a pull request cannot change the gate that judges it
- the operator keeps the last word, and it is always written down: "/merge-override <sha> <reason>", and a merge that skipped the gate gets a comment asking why
- no review round wasted: an approval survives a merge of the base and the nits the reviewer asked for; a README-only change can skip the review with a label, while agent instructions (AGENTS.md, CLAUDE.md, skills) are always reviewed

1.0 comes once 0.10 has run in those projects for a while. Then I measure again.

Where do your agents slip: in the work, or at the merge?

github.com/francoisgn/belayline-agentic-harness

#AgenticAI #OpenSource #PlatformEngineering
```

## The first comment (paste as is)

```text
What changed in 0.10.0, and what each project has to do: https://github.com/francoisgn/belayline-agentic-harness/blob/v0.10.0/CHANGELOG.md
The measure, method and limits: https://github.com/francoisgn/belayline-agentic-harness/issues/230
```

## French version (secondary, same content)

```text
Belayline 0.10.0 est sortie, dernière étape avant la 1.0.

Avant de l'écrire, j'ai mesuré où les agents de code dérapent vraiment. 15 repositories qui utilisent le harness, 725 pull requests mergées depuis leur adoption, 393 une fois mis de côté les chores, la doc seule, les tests seuls et la CI seule.

Les étapes du travail tiennent : 2 % seulement sont passées en "ready" avant toute review.

C'est le merge qui fuit :
- 8 % mergées sur un dernier verdict qui demandait des changements
- 7 % mergées sur une approbation donnée avant que la branche de base y soit fusionnée
- 20 % ont reçu des commits de code après le dernier verdict, dont beaucoup sont les petites corrections demandées par le reviewer

La 0.10.0 met donc les règles là où le travail se termine :
- le merge gate devient un statut sur chaque pull request, que vous pouvez rendre obligatoire ; il est lu depuis la branche d'intégration : une pull request ne peut pas changer le gate qui la juge
- l'opérateur garde le dernier mot, toujours écrit : "/merge-override <sha> <raison>", et un merge qui a sauté le gate reçoit un commentaire qui demande pourquoi
- aucun round de review gaspillé : une approbation survit à un merge de la base et aux nits demandés ; un changement de README seul peut sauter la review avec un label, mais les instructions d'agents (AGENTS.md, CLAUDE.md, skills) sont toujours relues

La 1.0 viendra quand la 0.10 aura tourné un moment dans ces projets. Et je mesure à nouveau.

Où dérapent vos agents : dans le travail, ou au merge ?

github.com/francoisgn/belayline-agentic-harness

#AgenticAI #OpenSource #PlatformEngineering
```

## The carousel, page by page

The post and the carousel tell the same story in the same order.

1. (navy) The last stop before 1.0: enforced at the merge. We measured where coding agents slip; not in the steps,
   at the merge. Contents, numbered (no figure on the navy layer).
2. Measured: 15 repositories, 725 PRs merged since adoption, 393 counted (real code changes); what was left out;
   read-only through the GitHub API; one operator's projects, most PRs written by agents.
3. The loop holds, the merge leaks: 2 % ready before any verdict, 8 % merged on CHANGES REQUESTED, 7 % on a stale
   approval, 20 % with code commits after the last verdict (many of them nits).
4. Fix 1, the merge gate as a required check: a `merge-gate` status on every head, read from the integration branch,
   what it checks; making it required is the project's choice.
5. Fix 2, the operator keeps the last word: `/merge-override <sha> <reason>`, always possible, always annotated; a
   merge that skipped the gate gets a comment; the dashboard counts it.
6. Fix 3, no review round wasted: base merges and declared nits keep the approval; `review: bypass` for human docs
   only; agent and CI instructions never bypassed.
7. The road to 1.0: now 0.10.0; next, the same measure on the next merged PRs; then 1.0 once 0.10 has run for a while.
   Before 1.0 a minor may still break; the CHANGELOG says what to do.
8. (navy) Where do your agents slip? The one-prompt start; link.

No third-party name or logo; no project is named.

## Figures and claims

| Claim | Source |
|---|---|
| 15 repositories that use the harness | Repositories with a vendored `.harness/lock`, listed with `gh api` on 2026-12-09 (names withheld: the operator's projects) |
| 725 merged, 393 counted, 332 left out and why | Measure of 2026-12-09, merged PRs since each repository's first `.harness/lock` commit; exclusions by issue labels (`type: chore`, `type: docs`) and changed paths (docs, tests, CI only), ledger folds, `Direct-PR`, dependency bots ([#230](https://github.com/francoisgn/belayline-agentic-harness/issues/230), multi-project comment) |
| 2 % ready before any verdict | 9 / 393 (#230) |
| 8 % merged on CHANGES REQUESTED; 7 % on a stale approval; 20 % code commits after the last verdict | 33, 28 and 80 / 393 (#230) |
| Many commits after the verdict are nits | PRs sampled by hand during the measure (e.g. "APPROVED, with nits" then a fix commit); not counted |
| Most PRs written by agents | The operator's projects; agent claims and generation footers on the PRs |
| The gate, the override, the bypass; the required check is the project's choice | `CHANGELOG.md` 0.10.0 (#233, #234), tag `v0.10.0` |
| 1.0 after 0.10 has run in those projects | The operator's decision, 2026-12-09 |
