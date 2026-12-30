#!/usr/bin/env bash
# Tests of scripts/harness-sync.sh and of the hooks, on a throwaway consumer repository. No network.
# Usage: scripts/tests/test-harness-sync.sh   (exits 1 at the first failure)
# Checks on files other than the sync script match stable tokens (paths, ids, exit codes), not prose.
# shellcheck disable=SC2015 # "A && B || fail" intended: fail exits the script, it cannot follow a successful B
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SYNC="$ROOT/scripts/harness-sync.sh"
GUARD="$ROOT/plugins/harness/scripts/guard-git.py"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
PASS=0
fail() { printf '✘ %s\n' "$1"; exit 1; }
ok() { PASS=$((PASS + 1)); printf '✔ %s\n' "$1"; }
run() { "$SYNC" --source "$ROOT" --target "$T" "$@" >"$WORK/out" 2>&1; echo $?; }

# --help prints the whole header comment block, Exit codes included (#285), and stops at the first line of code.
"$SYNC" --help >"$WORK/help.out" 2>&1 || fail "--help must exit 0"
grep -q '^Exit codes: 0 = ok' "$WORK/help.out" && grep -q '^4 = first adoption stopped' "$WORK/help.out" \
  && grep -q '^Exit code 3 also covers' "$WORK/help.out" && grep -q '^Bash 3.2 compatible' "$WORK/help.out" \
  || fail "--help cuts the header: $(tail -3 "$WORK/help.out")"
! grep -q 'set -euo pipefail' "$WORK/help.out" || fail "--help prints code, not only the header"
ok "--help prints the whole header"

T="$WORK/project"
mkdir -p "$T/.claude" && git -C "$T" init -q -b develop
printf '# CLAUDE.md\n\nProject rule to keep.\n' >"$T/CLAUDE.md"
printf '{\n  "permissions": { "allow": ["Bash(swift test:*)"] }\n}\n' >"$T/.claude/settings.json"

[ "$(run)" = 0 ] || fail "first sync: $(cat "$WORK/out")"
grep -q 'Project rule to keep.' "$T/CLAUDE.md" || fail "project text lost"
[ "$(grep -cFx '<!-- harness:begin harness -->' "$T/CLAUDE.md")" = 1 ] \
  && [ "$(grep -cFx '<!-- harness:end harness -->' "$T/CLAUDE.md")" = 1 ] || fail "block missing or duplicated"
grep -q '@.harness/docs/ESSENTIALS.md' "$T/CLAUDE.md" || fail "ESSENTIALS import missing"
[ -f "$T/.harness/docs/ESSENTIALS.md" ] && [ ! -e "$T/.harness/docs/ESSENTIEL.md" ] || fail "ESSENTIALS.md not vendored"
[ -f "$T/.harness/docs/LESSONS.md" ] && [ -f "$T/.claude/skills/lot-start/SKILL.md" ] || fail "docs or skills missing"
[ -x "$T/.harness/hooks/guard-git.py" ] || fail "hook not executable"
[ -f "$T/.claude/agents/adversarial-reviewer.md" ] && [ -f "$T/.claude/agents/issue-steward.md" ] || fail "agents missing"
# No .harness/config.json before the first sync: no compliance entry, so no compliance agent nor skill (#132)
! grep -q . < <(find "$T/.claude/agents" -name 'compliance-*') && [ ! -e "$T/.claude/skills/compliance-review" ] \
  || fail "compliance agents or skill vendored without a compliance entry"
[ -x "$T/scripts/local-check.sh" ] && grep -qF '# >>> steps' "$T/scripts/local-check.sh" || fail "local-check skeleton not seeded executable"
[ -f "$T/.github/ISSUE_TEMPLATE/task.yml" ] && [ ! -e "$T/.github/ISSUE_TEMPLATE/tache.yml" ] || fail "task.yml template"
[ "$(grep -cFx '<!-- harness:begin harness -->' "$T/AGENTS.md")" = 1 ] || fail "AGENTS.md block"
[ -f "$T/.harness/scripts/flow-metrics.py" ] && [ -f "$T/.harness/scripts/compliance-plan.py" ] \
  && cmp -s "$ROOT/LICENSE" "$T/.harness/LICENSE" \
  && [ -f "$T/.harness/scripts/repo-settings.py" ] && [ -f "$T/.github/repo-settings.json" ] \
  && [ -f "$T/.harness/scripts/readme-progress.py" ] && [ -f "$T/.harness/scripts/doc-steward.py" ] || fail "scripts, settings or licence missing"
# The vendored merge gate finds flow-metrics.py next to it (shared verdict parsing)
python3 "$T/.harness/scripts/merge-gate.py" --help >/dev/null 2>&1 || fail "vendored merge-gate.py cannot load flow-metrics.py"
# The vendored friction KPI script finds flow-metrics.py next to it (verdicts, tested pushes)
python3 "$T/.harness/scripts/pr-kpis.py" --help >/dev/null 2>&1 || fail "vendored pr-kpis.py cannot load flow-metrics.py"
[ -f "$T/.harness/scripts/issue-reconcile.py" ] || fail "issue-reconcile.py not vendored next to readme-progress.py (it imports it)"
[ -f "$T/docs/compliance/TEMPLATE.md" ] || fail "spec template missing"
jq -e '.permissions.allow[0] == "Bash(swift test:*)" and (.hooks.PreToolUse | length) == 1' "$T/.claude/settings.json" >/dev/null \
  || fail "settings.json merge"
# The vendored State script finds decisions-check.py and flow-metrics.py next to it and prints the State without a token (exit 2)
env -u GH_TOKEN -u GITHUB_TOKEN python3 "$T/.harness/scripts/orch-state.py" --root "$T" --print >"$WORK/state" 2>&1
[ $? = 2 ] && grep -qF '<!-- harness:state -->' "$WORK/state" && ! grep -q 'unreadable' "$WORK/state" \
  && grep -qF '<!-- harness:report -->' "$T/.harness/templates/child-report.md" || fail "orch-state.py (decisions-check.py, flow-metrics.py next to it) or child report template"
# The vendored timeout check passes on the seeded workflows (harness.yml only calls reusable workflows)
python3 "$T/.harness/scripts/job-timeout.py" --root "$T" >"$WORK/timeout" 2>&1 || fail "job-timeout.py not vendored or failing on the seeded workflows: $(cat "$WORK/timeout")"
# The vendored toolchain check has nothing to compare in a project without a cloud setup script
python3 "$T/.harness/scripts/toolchain-parity.py" --root "$T" >"$WORK/parity" 2>&1 && grep -q 'nothing checked' "$WORK/parity" \
  || fail "toolchain-parity.py not vendored or failing without a setup script: $(cat "$WORK/parity")"
# The vendored signing check passes in a project with no xcodebuild call
python3 "$T/.harness/scripts/xcodebuild-signing.py" --root "$T" >"$WORK/signing" 2>&1 && grep -q 'no xcodebuild call' "$WORK/signing" \
  || fail "xcodebuild-signing.py not vendored or failing without an xcodebuild call: $(cat "$WORK/signing")"
PIN="$(git -C "$ROOT" rev-parse HEAD 2>/dev/null) # v$(cat "$ROOT/VERSION")"
if [ -n "$(git -C "$ROOT" status --porcelain 2>/dev/null)" ] || ! git -C "$ROOT" rev-parse HEAD >/dev/null 2>&1; then PIN="v$(cat "$ROOT/VERSION")"; fi
# Both seeded workflows are refbumped, and every reference the template ships is pinned (counted from the template,
# so moving a job from one file to the other, as #313 did, needs no number changed here).
for W in harness.yml harness-pr.yml; do
  EXPECTED="$(grep -c "belayline-agentic-harness/.github/workflows/.*@v" "$ROOT/templates/.github/workflows/$W")"
  [ "$EXPECTED" -gt 0 ] || fail "no reference to refbump in templates/.github/workflows/$W"
  [ "$(grep -c "belayline-agentic-harness/.github/workflows/.*@$PIN\$" "$T/.github/workflows/$W")" = "$EXPECTED" ] \
    || fail "refbump of $W ($PIN): expected $EXPECTED"
done
[ -f "$T/.github/workflows/harness-pr.yml" ] || fail "harness-pr.yml not seeded (#313)"
ok "first sync: block, docs, skills, hooks, JSON merge, refbump"

[ "$(run)" = 0 ] && grep -q 'Up to date' "$WORK/out" || fail "second sync not idempotent: $(cat "$WORK/out")"
[ "$(run --check)" = 0 ] || fail "--check after sync"
ok "idempotence and --check"

# Executable bit (#223): a vendored file that starts with a shebang is executable, whatever the mode of its source
# (pre-commit's check-shebang-scripts-are-executable fails otherwise). The lock holds content digests only.
shebang() { [ "$(LC_ALL=C head -c 2 "$1" 2>/dev/null | LC_ALL=C tr -d '\000')" = '#!' ]; }
not_exec() {   # $1 = target: vendored files (lock) with a shebang and without the bit, on one line
  awk -F'\t' '$1 == "file" { print $3 }' "$1/.harness/lock" | while IFS= read -r f; do
    if shebang "$1/$f" && [ ! -x "$1/$f" ]; then printf '%s ' "$f"; fi
  done
}
[ "$(awk -F'\t' '$1 == "file" { print $3 }' "$T/.harness/lock" | grep -c '^\.harness/scripts/.*\.py$')" -ge 10 ] \
  || fail "exec bit: the lock lists no vendored script"
[ -z "$(not_exec "$T")" ] || fail "exec bit: vendored with a shebang but not executable: $(not_exec "$T")"
[ -x "$T/.harness/scripts/repo-settings.py" ] && [ -x "$T/.harness/scripts/diagrams-render.py" ] \
  || fail "exec bit: repo-settings.py or diagrams-render.py"
[ ! -x "$T/.harness/docs/ESSENTIALS.md" ] && [ ! -x "$T/.harness/lock" ] && [ ! -x "$T/CLAUDE.md" ] \
  || fail "exec bit: set on a file without a shebang"
# A source that lost its modes (archive, core.fileMode false): the shebang decides.
XS="$WORK/exec-src"
mkdir -p "$XS" && (cd "$ROOT" && git ls-files -z | xargs -0 tar -cf -) | tar -xf - -C "$XS"
find "$XS" -type f -exec chmod a-x {} +
XT="$WORK/exec-target"
mkdir -p "$XT" && git -C "$XT" init -q -b develop
bash "$XS/scripts/harness-sync.sh" --source "$XS" --target "$XT" >"$WORK/exec.out" 2>&1 \
  || fail "exec bit: sync from a source without modes: $(cat "$WORK/exec.out")"
[ -z "$(not_exec "$XT")" ] && [ -x "$XT/.harness/hooks/guard-git.py" ] && [ -x "$XT/scripts/local-check.sh" ] \
  || fail "exec bit: source without modes: $(not_exec "$XT")"
# Same content, bit lost in the project (vendored by an older harness): --check reports it and writes nothing, the
# sync repairs it and leaves the lock as it is.
cp "$T/.harness/lock" "$WORK/exec.lock"
chmod a-x "$T/.harness/scripts/flow-metrics.py"
[ "$(run --check)" = 1 ] && grep -qF '.harness/scripts/flow-metrics.py (executable bit)' "$WORK/out" \
  && [ ! -x "$T/.harness/scripts/flow-metrics.py" ] || fail "exec bit: --check must report a missing bit and write nothing: $(cat "$WORK/out")"
[ "$(run --dry-run)" = 0 ] && [ ! -x "$T/.harness/scripts/flow-metrics.py" ] || fail "exec bit: --dry-run must write nothing"
[ "$(run)" = 0 ] && [ -x "$T/.harness/scripts/flow-metrics.py" ] && cmp -s "$T/.harness/lock" "$WORK/exec.lock" \
  || fail "exec bit: the sync must restore the bit and keep the lock: $(cat "$WORK/out")"
[ "$(run --check)" = 0 ] && grep -q 'Up to date' "$WORK/out" || fail "exec bit: --check after the repair: $(cat "$WORK/out")"
ok "executable bit from the shebang: vendored scripts, source without modes, --check and repair"
# Under a umask that masks the group and other x bits (0011), `chmod +x` sets only the owner's: the sync must set them
# for all (a+x), on a first copy and on a repair. (0111 would also make new directories untraversable for non-root.)
all_x() { [ -n "$(find "$1" -prune -perm -0111)" ]; }   # owner, group and other x bits all set
UT="$WORK/umask-target"
mkdir -p "$UT" && git -C "$UT" init -q -b develop
(umask 0011 && "$SYNC" --source "$ROOT" --target "$UT" >"$WORK/umask.out" 2>&1) \
  || fail "exec bit under umask 0011: first sync: $(cat "$WORK/umask.out")"
all_x "$UT/.harness/hooks/guard-git.py" && all_x "$UT/.harness/scripts/flow-metrics.py" \
  || fail "exec bit under umask 0011: first copy not executable for all"
chmod a-x "$UT/.harness/scripts/flow-metrics.py"
(umask 0011 && "$SYNC" --source "$ROOT" --target "$UT" >"$WORK/umask.out" 2>&1) \
  && all_x "$UT/.harness/scripts/flow-metrics.py" \
  || fail "exec bit under umask 0011: repair reported but not applied for all: $(cat "$WORK/umask.out")"
ok "executable bit for all under umask 0011: first copy and repair"

# core.fileMode=false (Windows default, some Git GUIs): `chmod` never reaches git's index, and pre-commit reads the
# index (#258). The sync records the bit there itself: the index mode only for a tracked script (its staged content is
# kept), `git add --chmod=+x` for a script it just created; nothing else is staged. --check reports a 100644 index mode.
GITC=(git -c user.name=t -c user.email=t@example.invalid)
imode() { git -C "$1" ls-files -s -- "$2" | cut -d' ' -f1; }   # index mode of $2 in repo $1 (empty if untracked)
FM="$WORK/filemode-off"
mkdir -p "$FM" && git -C "$FM" init -q -b develop && git -C "$FM" config core.fileMode false
printf 'project\n' >"$FM/README.md" && git -C "$FM" add README.md && "${GITC[@]}" -C "$FM" commit -q -m base
printf 'changed\n' >>"$FM/README.md" && printf 'untracked\n' >"$FM/notes.txt"
"$SYNC" --source "$ROOT" --target "$FM" >"$WORK/fm.out" 2>&1 || fail "fileMode false: first sync: $(cat "$WORK/fm.out")"
[ "$(imode "$FM" .harness/scripts/flow-metrics.py)" = 100755 ] && [ "$(imode "$FM" .harness/hooks/guard-git.py)" = 100755 ] \
  && [ "$(imode "$FM" scripts/local-check.sh)" = 100755 ] \
  || fail "fileMode false: new vendored scripts not 100755 in the index: $(git -C "$FM" ls-files -s)"
git -C "$FM" diff --cached --name-only >"$WORK/fm.staged"
while IFS= read -r f; do
  shebang "$FM/$f" && [ "$(imode "$FM" "$f")" = 100755 ] || fail "fileMode false: staged something else than a new script: $f"
done <"$WORK/fm.staged"
! grep -qxF -e README.md -e notes.txt -e .harness/lock -e .harness/docs/ESSENTIALS.md "$WORK/fm.staged" \
  || fail "fileMode false: a project file or a file without a shebang was staged: $(cat "$WORK/fm.staged")"
git -C "$FM" add -A && "${GITC[@]}" -C "$FM" commit -q -m sync
[ "$(imode "$FM" .harness/lock)" = 100644 ] || fail "fileMode false: the lock must stay 100644"
# Tracked script committed 100644 by an older harness, content rewritten by this sync: the index gets 100755 for the
# blob it already held (no content staged), --check and --dry-run report it and write nothing.
F=.harness/scripts/flow-metrics.py
printf '#!/usr/bin/env python3\n# older\n' >"$FM/$F"
OLDSHA="$(sha256sum "$FM/$F" 2>/dev/null | cut -d' ' -f1 || shasum -a 256 "$FM/$F" | cut -d' ' -f1)"
awk -F'\t' -v OFS='\t' -v p="$F" -v s="$OLDSHA" '$1 == "file" && $3 == p { $2 = s } { print }' "$FM/.harness/lock" >"$WORK/fm.lock"
cp "$WORK/fm.lock" "$FM/.harness/lock"
git -C "$FM" add -A && git -C "$FM" update-index --chmod=-x -- "$F" && "${GITC[@]}" -C "$FM" commit -q -m older
OLDBLOB="$(git -C "$FM" rev-parse ":$F")"
[ "$(imode "$FM" "$F")" = 100644 ] || fail "fileMode false: setup"
T_SAVE="$T"; T="$FM"
[ "$(run --check)" = 1 ] && [ "$(imode "$FM" "$F")" = 100644 ] || fail "fileMode false: --check on an older script: $(cat "$WORK/out")"
cp "$FM/$F" "$WORK/fm.older"
[ "$(run --dry-run)" = 0 ] && [ "$(imode "$FM" "$F")" = 100644 ] && cmp -s "$FM/$F" "$WORK/fm.older" \
  || fail "fileMode false: --dry-run must write nothing: $(cat "$WORK/out")"
[ "$(run)" = 0 ] && [ "$(imode "$FM" "$F")" = 100755 ] && [ "$(git -C "$FM" rev-parse ":$F")" = "$OLDBLOB" ] \
  && cmp -s "$FM/$F" "$T_SAVE/$F" || fail "fileMode false: tracked script: mode recorded, staged content kept: $(cat "$WORK/out")"
[ "$(git -C "$FM" diff --cached --name-only)" = "$F" ] || fail "fileMode false: staged more than the mode: $(git -C "$FM" diff --cached --name-only)"
git -C "$FM" add -A && "${GITC[@]}" -C "$FM" commit -q -m resync
[ "$(imode "$FM" "$F")" = 100755 ] || fail "fileMode false: git add lost the recorded mode"
# Same content, index mode 100644 (worktree bit present, so only the index tells): --check reports it, the sync fixes it.
git -C "$FM" update-index --chmod=-x -- "$F" && "${GITC[@]}" -C "$FM" commit -q -m lost
[ "$(run --check)" = 1 ] && grep -qF "$F (executable bit in the git index)" "$WORK/out" \
  || fail "fileMode false: --check must report an index mode 100644: $(cat "$WORK/out")"
[ "$(run)" = 0 ] && [ "$(imode "$FM" "$F")" = 100755 ] || fail "fileMode false: index mode not repaired: $(cat "$WORK/out")"
"${GITC[@]}" -C "$FM" commit -q -m fixed
[ "$(run --check)" = 0 ] && grep -q 'Up to date' "$WORK/out" || fail "fileMode false: --check after the repair: $(cat "$WORK/out")"
T="$T_SAVE"
# core.fileMode=true: unchanged, nothing staged (git reads the bit from the work tree).
FT="$WORK/filemode-on"
mkdir -p "$FT" && git -C "$FT" init -q -b develop && git -C "$FT" config core.fileMode true
"$SYNC" --source "$ROOT" --target "$FT" >"$WORK/ft.out" 2>&1 || fail "fileMode true: first sync: $(cat "$WORK/ft.out")"
[ -z "$(git -C "$FT" ls-files)" ] || fail "fileMode true: the sync staged files: $(git -C "$FT" ls-files | head -3)"
git -C "$FT" add -A && [ "$(imode "$FT" .harness/scripts/flow-metrics.py)" = 100755 ] || fail "fileMode true: mode from the work tree"
ok "executable bit in the git index with core.fileMode=false: new and tracked scripts, --check, nothing else staged; fileMode=true unchanged"

# Index entries the sync must not rewrite (#258 review): an unmerged path (stages 1-3 would be replaced by the base
# blob), a skip-worktree or intent-to-add entry (--cacheinfo would drop the flag). A failing update-index (index.lock)
# is a conflict (exit 3), never git's exit 128. A target in a subdirectory of the repository gets the same repair.
FX="$WORK/filemode-off-edge"
mkdir -p "$FX" && git -C "$FX" init -q -b develop && git -C "$FX" config core.fileMode false
"$SYNC" --source "$ROOT" --target "$FX" >"$WORK/fx.out" 2>&1 || fail "index edge: first sync: $(cat "$WORK/fx.out")"
git -C "$FX" add -A && git -C "$FX" update-index --chmod=-x -- "$F" && "${GITC[@]}" -C "$FX" commit -q -m base
T_SAVE="$T"; T="$FX"
git -C "$FX" checkout -q -b side && printf '# side\n' >>"$FX/$F" && git -C "$FX" add -- "$F" && "${GITC[@]}" -C "$FX" commit -q -m side
git -C "$FX" checkout -q develop && printf '# ours\n' >>"$FX/$F" && git -C "$FX" add -- "$F" && "${GITC[@]}" -C "$FX" commit -q -m ours
"${GITC[@]}" -C "$FX" merge -q side >/dev/null 2>&1; cp "$T_SAVE/$F" "$FX/$F"
[ "$(git -C "$FX" ls-files -s -- "$F" | wc -l | tr -d ' ')" = 3 ] || fail "index edge: setup of the unmerged path"
[ "$(run)" = 0 ] && [ "$(git -C "$FX" ls-files -s -- "$F" | wc -l | tr -d ' ')" = 3 ] && grep -qF "$F: unmerged" "$WORK/out" \
  || fail "index edge: an unmerged path must be left alone: $(cat "$WORK/out"; git -C "$FX" ls-files -s -- "$F")"
git -C "$FX" merge --abort && git -C "$FX" checkout -q -- "$F" && cp "$T_SAVE/$F" "$FX/$F"
# skip-worktree and intent-to-add: left alone, flags kept.
git -C "$FX" update-index --skip-worktree -- "$F"
[ "$(run)" = 0 ] && [ "$(git -C "$FX" ls-files -t -- "$F" | cut -c1)" = S ] && [ "$(imode "$FX" "$F")" = 100644 ] \
  || fail "index edge: a skip-worktree entry must be left alone: $(cat "$WORK/out"; git -C "$FX" ls-files -t -s -- "$F")"
git -C "$FX" update-index --no-skip-worktree -- "$F"
git -C "$FX" rm -q --cached -- "$F" && git -C "$FX" add -N -- "$F"
[ "$(run)" = 0 ] && [ "$(git -C "$FX" rev-parse ":$F")" = "$(git hash-object -t blob /dev/null)" ] && [ "$(imode "$FX" "$F")" = 100644 ] \
  && [ -n "$(git -C "$FX" diff-files --name-only --diff-filter=A -- "$F")" ] \
  || fail "index edge: an intent-to-add entry must be left alone: $(cat "$WORK/out"; git -C "$FX" ls-files -s -- "$F")"
git -C "$FX" reset -q -- "$F"
# A locked index: a conflict (exit 3), the rest of the sync done, never git's exit 128.
[ "$(imode "$FX" "$F")" = 100644 ] || fail "index edge: setup of the locked index"
: >"$FX/.git/index.lock"
# The conflict names the manual remedy that keeps the staged content (a re-run says "Up to date" once the file is in place).
[ "$(run)" = 3 ] && grep -qF "$F" "$WORK/out" && [ "$(imode "$FX" "$F")" = 100644 ] \
  && grep -qF "git update-index --cacheinfo \"100755,$(git -C "$FX" rev-parse ":$F"),$F\"" "$WORK/out" \
  || fail "index edge: locked index must be a conflict naming the remedy: $(cat "$WORK/out")"
rm -f "$FX/.git/index.lock"
[ "$(run)" = 0 ] && [ "$(imode "$FX" "$F")" = 100755 ] || fail "index edge: repair once unlocked: $(cat "$WORK/out")"
# Race (#258 review): another git client stages a newer blob between the sync's read of the entry and its write. The
# sync re-reads the entry just before writing and leaves it alone (a conflict), never puts back the earlier blob.
# The shim stages that blob when the sync runs `ls-files -v` on the script, which comes after the first read.
git -C "$FX" update-index --chmod=-x -- "$F" && [ "$(imode "$FX" "$F")" = 100644 ] || fail "index edge: setup of the race"
NEWBLOB="$(printf '#!/bin/sh\n# staged by another client\n' | git -C "$FX" hash-object -w --stdin)"
mkdir -p "$WORK/shim" && REALGIT="$(command -v git)"
cat >"$WORK/shim/git" <<SHIM
#!/usr/bin/env bash
case " \$* " in *" ls-files -v -- \$RACE_PATH "*) "$REALGIT" -C "\$RACE_REPO" update-index --cacheinfo "100644,\$RACE_BLOB,\$RACE_PATH" ;; esac
exec "$REALGIT" "\$@"
SHIM
chmod +x "$WORK/shim/git"
RC="$(export PATH="$WORK/shim:$PATH" RACE_REPO="$FX" RACE_PATH="$F" RACE_BLOB="$NEWBLOB"; run)"
[ "$RC" = 3 ] && [ "$(git -C "$FX" ls-files -s -- "$F" | cut -f1)" = "100644 $NEWBLOB 0" ] && grep -qF "$F: index entry changed" "$WORK/out" \
  || fail "index edge: an entry staged during the sync must be kept: $(cat "$WORK/out"; git -C "$FX" ls-files -s -- "$F")"
git -C "$FX" update-index --chmod=+x -- "$F"
T="$T_SAVE"
# Target in a subdirectory of the repository (paths of --cacheinfo are relative to the repository's root).
FS="$WORK/filemode-off-sub"
mkdir -p "$FS/sub" && git -C "$FS" init -q -b develop && git -C "$FS" config core.fileMode false
"$SYNC" --source "$ROOT" --target "$FS/sub" >"$WORK/fs.out" 2>&1 && [ "$(imode "$FS" "sub/$F")" = 100755 ] \
  || fail "index edge: subdirectory target, first sync: $(cat "$WORK/fs.out")"
git -C "$FS" add -A && git -C "$FS" update-index --chmod=-x -- "sub/$F" && "${GITC[@]}" -C "$FS" commit -q -m base
"$SYNC" --source "$ROOT" --target "$FS/sub" >"$WORK/fs.out" 2>&1 && [ "$(imode "$FS" "sub/$F")" = 100755 ] \
  && [ "$(git -C "$FS" diff --cached --name-only)" = "sub/$F" ] || fail "index edge: subdirectory target, repair: $(cat "$WORK/fs.out")"
# A script created by this run with a locked index: the conflict names `git add --chmod=+x` (a re-run finds the file in
# place, untracked, and says "Up to date").
FL="$WORK/filemode-off-locked"
mkdir -p "$FL" && git -C "$FL" init -q -b develop && git -C "$FL" config core.fileMode false && : >"$FL/.git/index.lock"
"$SYNC" --source "$ROOT" --target "$FL" >"$WORK/fl.out" 2>&1; RC=$?
[ "$RC" = 3 ] && grep -qF 'git add --chmod=+x -- ".harness/hooks/guard-git.py"' "$WORK/fl.out" \
  || fail "index edge: new script, locked index: the conflict must name git add --chmod=+x ($RC): $(cat "$WORK/fl.out")"
ok "index entries left alone (unmerged, skip-worktree, intent-to-add, changed during the sync), locked index a conflict naming the remedy, subdirectory target"

# CodeRabbit template (REVIEW-SERVICE.md §3): seeded once with one review per ready head, never rewritten after.
grep -qE '^ +auto_incremental_review: false' "$T/.coderabbit.yaml" 2>/dev/null \
  && grep -qE '^ +drafts: false' "$T/.coderabbit.yaml" || fail ".coderabbit.yaml not seeded with drafts and incremental review off"
for p in '.harness/**' '.claude/skills/**' '.claude/agents/**'; do
  grep -qF "\"!$p\"" "$T/.coderabbit.yaml" || fail ".coderabbit.yaml seed does not exclude $p"
done
printf 'reviews:\n  profile: assertive\n' >"$T/.coderabbit.yaml"
[ "$(run)" = 0 ] && [ "$(cat "$T/.coderabbit.yaml")" = "$(printf 'reviews:\n  profile: assertive')" ] \
  || fail ".coderabbit.yaml of the project rewritten by the sync"
ok ".coderabbit.yaml seeded once, never rewritten"

# The relay belongs on the default branch: the sync never creates it, but pins the references of a copy kept here.
RELAY_TPL="$ROOT/templates/.github/workflows/harness-relay.yml"
RELAY="$T/.github/workflows/harness-relay.yml"
[ ! -e "$RELAY" ] || fail "the sync must not create the relay"
[ -f "$RELAY_TPL" ] || fail "relay template missing"
REFS="$(grep -c 'belayline-agentic-harness/\.github/workflows/[A-Za-z0-9._-]*@' "$RELAY_TPL")"
[ "$REFS" -ge 2 ] || fail "relay: expected at least two harness references, found $REFS"
sed -E 's|(belayline-agentic-harness/\.github/workflows/[A-Za-z0-9._-]+)@[^ ]+( # v[0-9.]+)?|\1@v0.0.1|' "$RELAY_TPL" >"$RELAY"
[ "$(run)" = 0 ] || fail "sync with a relay copy: $(cat "$WORK/out")"
[ "$(grep -c "belayline-agentic-harness/.github/workflows/.*@$PIN\$" "$RELAY")" = "$REFS" ] || fail "refbump of the relay ($PIN)"
rm -f "$RELAY"
[ "$(run --check)" = 0 ] || fail "--check after removing the relay copy"
ok "relay: never created, references pinned when a copy is kept"

# Security invariants of the relay (CI-BASELINE.md §2): events, permissions, no event data in run:, no persisted token.
EVENTS="$(awk '/^on:/ { on = 1; next } on && /^[^ #]/ { on = 0 } on && /^  [a-z_]+:/ { sub(/^  /, ""); sub(/:.*/, ""); print }' "$RELAY_TPL" | LC_ALL=C sort | tr '\n' ' ')"
[ "$EVENTS" = "issue_comment issues schedule workflow_dispatch " ] || fail "relay events: $EVENTS"
grep -qx 'permissions: {}' "$RELAY_TPL" || fail "relay: top-level permissions must be {}"
[ "$(grep -c 'uses: actions/checkout@' "$RELAY_TPL")" = "$(grep -c 'persist-credentials: false' "$RELAY_TPL")" ] \
  || fail "relay: every checkout needs persist-credentials: false"
grep -vqE '@[0-9a-f]{40} # v' < <(grep -E '^ +uses: actions/' "$RELAY_TPL") && fail "relay: actions must be pinned by SHA"
awk '/^ +run: /{ r = 1; ind = match($0, /[^ ]/); if ($0 ~ /\$\{\{/) bad = 1; next }
     r && NF && match($0, /[^ ]/) <= ind { r = 0 }
     r && /\$\{\{/ { bad = 1 } END { exit bad }' "$RELAY_TPL" || fail "relay: \${{ }} inside a run: block"
awk '/^ +runs-on:/ { n++ } /^ +timeout-minutes:/ { t++ } END { exit !(n > 0 && n == t) }' "$RELAY_TPL" \
  || fail "relay: every job that runs on a runner needs timeout-minutes"
grep -qvE 'env\.INTEGRATION_BRANCH|needs\.config\.outputs\.branch' < <(grep -E '^ +ref:' "$RELAY_TPL") \
  && fail "relay: checks out something other than the integration branch"
grep -qE 'head_ref|pull_request\.head|refs/pull' "$RELAY_TPL" && fail "relay: must never reference PR code"
ok "relay: events, permissions, pinning, no event data in run:, no persisted token"

printf '\nText added after the block.\n' >>"$T/CLAUDE.md"
awk '{ print } $0 == "<!-- harness:begin harness -->" { print "LOCAL EDIT INSIDE THE BLOCK" }' "$T/CLAUDE.md" >"$WORK/edited" \
  && cp "$WORK/edited" "$T/CLAUDE.md"
grep -q 'LOCAL EDIT INSIDE THE BLOCK' "$T/CLAUDE.md" || fail "test setup: block not edited"
[ "$(run --check)" = 1 ] || fail "--check must report the drift of an edited block"
[ "$(run)" = 0 ] || fail "block resync"
grep -q 'Text added after the block.' "$T/CLAUDE.md" && ! grep -q 'LOCAL EDIT' "$T/CLAUDE.md" || fail "block not restored or text lost"
ok "block restored, text outside the block preserved"

# Migration: a consumer file that still carries the former block id `cadre` gets its two marker lines rewritten.
cp "$T/CLAUDE.md" "$WORK/claude.current"
sed -e 's/^<!-- harness:begin harness -->$/<!-- harness:begin cadre -->/' -e 's/^<!-- harness:end harness -->$/<!-- harness:end cadre -->/' \
  "$WORK/claude.current" | awk '{ print } $0 == "<!-- harness:begin cadre -->" { print "OLD BLOCK CONTENT" }' >"$T/CLAUDE.md"
[ "$(grep -c 'harness:begin cadre' "$T/CLAUDE.md")" = 1 ] || fail "test setup: former markers not written"
[ "$(run --check)" = 1 ] || fail "--check must report former markers as drift"
[ "$(run)" = 0 ] || fail "sync with former markers: $(cat "$WORK/out")"
cmp -s "$T/CLAUDE.md" "$WORK/claude.current" || fail "former \"cadre\" markers not migrated in place: $(diff "$WORK/claude.current" "$T/CLAUDE.md")"
! grep -q 'cadre -->' "$T/CLAUDE.md" && ! grep -q 'OLD BLOCK CONTENT' "$T/CLAUDE.md" || fail "former markers or content left behind"
[ "$(grep -c 'harness:begin harness' "$T/CLAUDE.md")" = 1 ] || fail "block duplicated by the migration"
[ "$(run --check)" = 0 ] || fail "--check after migration"
ok "former block id \"cadre\" migrated to \"harness\""

echo "local" >>"$T/.harness/docs/LESSONS.md"
[ "$(run --check)" = 3 ] || fail "--check must report the conflict"
[ "$(run)" = 3 ] && grep -qx local < <(tail -1 "$T/.harness/docs/LESSONS.md") || fail "modified file overwritten without --force"
[ "$(run --force)" = 0 ] && ! grep -qx local "$T/.harness/docs/LESSONS.md" || fail "--force"
ok "local modification detected, kept, --force"

mkdir -p "$T/.claude/skills/review-round" "$WORK/t2"
cp -R "$T/." "$WORK/t2/"
T2="$WORK/t2"; rm -rf "$T2/.harness"; echo "mine" >"$T2/.claude/skills/review-round/SKILL.md"
"$SYNC" --source "$ROOT" --target "$T2" >"$WORK/out" 2>&1; [ $? = 3 ] || fail "pre-existing file outside the harness not reported"
grep -qx 'mine' "$T2/.claude/skills/review-round/SKILL.md" || fail "pre-existing file overwritten"
ok "pre-existing file outside the harness protected"

cat >"$T/.harness/config.json" <<'JSON'
{ "language": "fr", "exclude": [".claude/skills/feedback-triage/*", ".github/ISSUE_TEMPLATE/*"] }
JSON
[ "$(run)" = 0 ] || fail "sync with config: $(cat "$WORK/out")"
[ ! -e "$T/.claude/skills/feedback-triage/SKILL.md" ] || fail "excluded file not removed"
[ -f "$T/.github/ISSUE_TEMPLATE/bug.yml" ] || fail "an excluded seed that was already created stays with the project"
ok "exclusions"

# Compliance agents and /compliance-review are vendored only for the frameworks .harness/config.json enables (#132):
# a built-in id vendors its agent, a `spec` entry the generic reviewer, any enabled entry the skill; a company `agent`
# or `"enabled": false` vendors nothing. A disabled one is removed if unmodified, otherwise reported and kept.
T5="$WORK/compliance"
mkdir -p "$T5/.harness" && git -C "$T5" init -q -b develop
c5() { printf '{ "compliance": %s }\n' "$1" >"$T5/.harness/config.json"; }
run5() { "$SYNC" --source "$ROOT" --target "$T5" "$@" >"$WORK/out" 2>&1; echo $?; }
has5() { [ -f "$T5/.claude/agents/compliance-$1.md" ]; }
skill5() { [ -f "$T5/.claude/skills/compliance-review/SKILL.md" ]; }
c5 '[]'
[ "$(run5)" = 0 ] || fail "compliance: first sync: $(cat "$WORK/out")"
! grep -q . < <(find "$T5/.claude/agents" -name 'compliance-*') && ! skill5 && [ -f "$T5/.claude/agents/adversarial-reviewer.md" ] \
  && [ -f "$T5/.harness/scripts/compliance-plan.py" ] || fail "compliance: [] must vendor no compliance agent nor skill"
! grep -q 'compliance-gdpr' "$T5/.harness/lock" || fail "compliance: a gated agent recorded in the lock"
# The managed block lists /compliance-review only when the skill is vendored (#299).
blk5() { grep -qF "\`/compliance-review\`" "$T5/CLAUDE.md"; }
! blk5 && grep -qF "\`/status-report\`, \`/lesson-propose\`, \`/harness-update\`" "$T5/CLAUDE.md" \
  || fail "compliance: CLAUDE.md block must not list /compliance-review when compliance is []"
c5 '["gdpr", {"id": "pci", "agent": ".claude/agents/acme-pci.md"}, {"id": "nis2", "enabled": false}]'
[ "$(run5)" = 0 ] || fail "compliance: enable gdpr: $(cat "$WORK/out")"
has5 gdpr && skill5 && ! has5 pci && ! has5 nis2 && ! has5 reviewer && ! has5 soc2 \
  || fail "compliance: only gdpr and the skill expected ($(find "$T5/.claude/agents" -name 'compliance-*' | tr '\n' ' '))"
grep -q 'compliance-gdpr.md' "$T5/.harness/lock" || fail "compliance: enabled agent not recorded in the lock"
blk5 && grep -qF "\`/status-report\`, \`/compliance-review\`, \`/lesson-propose\`" "$T5/CLAUDE.md" \
  || fail "compliance: CLAUDE.md block must list /compliance-review once the skill is vendored"
c5 '["gdpr", {"id": "soc2"}, {"id": "dora", "spec": "docs/compliance/dora.md"}]'
[ "$(run5)" = 0 ] && has5 gdpr && has5 soc2 && has5 reviewer || fail "compliance: object id or spec entry not vendored"
[ "$(run5 --check)" = 0 ] || fail "compliance: --check after enabling: $(cat "$WORK/out")"
echo "local change" >>"$T5/.claude/agents/compliance-soc2.md"
c5 '[{"id": "dora", "spec": "docs/compliance/dora.md"}]'
[ "$(run5 --check)" = 3 ] && has5 gdpr || fail "compliance: --check must report the conflict and write nothing"
[ "$(run5)" = 3 ] || fail "compliance: a modified disabled agent must be reported (exit 3): $(cat "$WORK/out")"
! has5 gdpr && grep -q 'local change' "$T5/.claude/agents/compliance-soc2.md" && skill5 && has5 reviewer \
  || fail "compliance: unmodified disabled agent removed, modified one kept, skill and generic reviewer kept"
grep -q 'compliance-soc2.md: .*compliance' "$WORK/out" || fail "compliance: the report must say compliance is not enabled"
c5 '[]'
[ "$(run5)" = 0 ] && ! skill5 && ! has5 reviewer && has5 soc2 || fail "compliance: skill and reviewer not removed, or project copy lost"
! blk5 || fail "compliance: CLAUDE.md block still lists /compliance-review once the skill is removed"
[ "$(run5)" = 0 ] && grep -q 'Up to date' "$WORK/out" || fail "compliance: not idempotent once disabled"
c5 '"gdpr"'
[ "$(run5 --check)" = 2 ] || fail "compliance: a non-list compliance must be a usage error (2)"
ok "compliance agents and skill vendored only when enabled"

# #359: the managed blocks name only the skills and docs that are there after the sync, whatever `exclude` says.
# shellcheck disable=SC2016 # literal backticks (Markdown), nothing to expand in this group
{
T6="$WORK/named"
mkdir -p "$T6/.harness" && git -C "$T6" init -q -b develop
printf 'Project text before: `/status-report`, `.harness/docs/FINOPS.md`.\n' >"$T6/CLAUDE.md"
cp "$T6/CLAUDE.md" "$WORK/own-before"
c6() { printf '{ "exclude": %s }\n' "$1" >"$T6/.harness/config.json"; }
run6() { "$SYNC" --source "$ROOT" --target "$T6" "$@" >"$WORK/out" 2>&1; echo $?; }
blk() { awk '/^<!-- harness:begin harness -->$/ { f = 1 } f; /^<!-- harness:end harness -->$/ { f = 0 }' "$T6/$1"; }
# Skills and docs named in a block of $1, one per line, as paths in the target.
named() {
  blk "$1" | grep -oE '\.harness/docs/[A-Za-z0-9._/-]+\.md|`/[a-z0-9-]+`' | tr -d '`' \
    | sed 's#^/\(.*\)$#.claude/skills/\1/SKILL.md#' | LC_ALL=C sort -u
}
absent() { local f p; for f in CLAUDE.md AGENTS.md; do for p in $(named "$f"); do [ -f "$T6/$p" ] || printf '%s:%s ' "$f" "$p"; done; done; }
names() { grep -qxF "$2" <<<"$(named "$1")"; }
# Nothing excluded: the rendered block is the template without its filtering marks, byte for byte.
plain() {   # $1 = template name
  sed -e "s/{{HARNESS_VERSION}}/$(head -1 "$ROOT/VERSION")/g" -e 's/{{?//g' -e 's/?}}//g' -e 's/{{LIST}}//' \
    -e 's|`/compliance-review`, ||' "$ROOT/templates/$1"
}
same_as_template() {
  local f
  for f in CLAUDE.md AGENTS.md; do
    [ "$(blk "$f" | sed '1d;$d')" = "$(plain "$f.block")" ] || return 1
  done
}
doubled() { blk CLAUDE.md | awk 'p == "" && $0 == "" && NR > 1 { print NR } { p = $0 }'; }   # doubled blank lines
own_kept() { head -1 "$T6/CLAUDE.md" | cmp -s - "$WORK/own-before"; }
c6 '[]'
[ "$(run6)" = 0 ] || fail "block names: first sync: $(cat "$WORK/out")"
[ -z "$(absent)" ] && names CLAUDE.md .claude/skills/status-report/SKILL.md && names CLAUDE.md .harness/docs/ADOPTION.md \
  && same_as_template || fail "block names: nothing excluded: $(absent)$(blk CLAUDE.md)"
# Some names and a glob: --check reports the drift and writes nothing, then the sync corrects both blocks.
c6 '[".claude/skills/lot-*", ".claude/skills/harness-update/*", ".harness/docs/*-*.md", ".harness/docs/ADOPTION.md"]'
cp "$T6/CLAUDE.md" "$WORK/blk.before"
[ "$(run6 --check)" = 1 ] && grep -q '~ CLAUDE.md' "$WORK/out" && grep -q '~ AGENTS.md' "$WORK/out" \
  && cmp -s "$T6/CLAUDE.md" "$WORK/blk.before" || fail "block names: --check after a change of exclude: $(cat "$WORK/out")"
[ "$(run6)" = 0 ] || fail "block names: sync with a glob: $(cat "$WORK/out")"
[ -z "$(absent)" ] && names CLAUDE.md .claude/skills/intent/SKILL.md && names CLAUDE.md .harness/docs/LESSONS.md \
  && ! names CLAUDE.md .claude/skills/lot-start/SKILL.md && own_kept || fail "block names: glob: $(absent)$(blk CLAUDE.md)"
[ "$(run6 --check)" = 0 ] || fail "block names: --check after the sync: $(cat "$WORK/out")"
# One list emptied: its line goes, the other stays.
c6 '[".claude/skills/*"]'
[ "$(run6)" = 0 ] && [ -z "$(absent)" ] && ! grep -q '^Skills:' <<<"$(blk CLAUDE.md)" && grep -q '^Read as ' <<<"$(blk CLAUDE.md)" \
  || fail "block names: every skill excluded: $(cat "$WORK/out")$(blk CLAUDE.md)"
# A paragraph dropped between two others leaves one blank line, not two.
c6 '[".harness/docs/ESSENTIALS.md"]'
[ "$(run6)" = 0 ] && [ -z "$(absent)" ] && ! grep -q ESSENTIALS <<<"$(blk CLAUDE.md)" && [ -z "$(doubled)" ] \
  || fail "block names: ESSENTIALS excluded: $(cat "$WORK/out")$(blk CLAUDE.md)"
# Everything excluded: no name, no empty list line, no leftover mark, no double blank line.
c6 '[".claude/skills/*", ".harness/docs/*"]'
[ "$(run6 --dry-run)" = 0 ] && [ "$(run6)" = 0 ] || fail "block names: everything excluded: $(cat "$WORK/out")"
[ -z "$(named CLAUDE.md)$(named AGENTS.md)" ] && ! grep -qE '^(Skills|Read as )|\{\{|\?\}\}' <<<"$(blk CLAUDE.md)" \
  && ! grep -qE '\{\{|\?\}\}' <<<"$(blk AGENTS.md)" && [ -z "$(doubled)" ] \
  && [ -n "$(blk CLAUDE.md | tail -2 | head -1)" ] \
  && own_kept || fail "block names: everything excluded: $(blk CLAUDE.md)$(blk AGENTS.md)"
[ "$(run6 --check)" = 0 ] || fail "block names: --check with everything excluded: $(cat "$WORK/out")"
# Back to nothing excluded: all named again.
c6 '[]'
[ "$(run6)" = 0 ] && same_as_template && own_kept || fail "block names: exclusions removed: $(cat "$WORK/out")"
# An excluded file that stays (modified locally: kept as a project file) is still named, on this run and the next.
echo "local change" >>"$T6/.claude/skills/status-report/SKILL.md"
c6 '[".claude/skills/status-report/*"]'
# shellcheck disable=SC2333 # two successive runs, the second one finds nothing to report
[ "$(run6)" = 3 ] && names CLAUDE.md .claude/skills/status-report/SKILL.md && [ "$(run6)" = 0 ] \
  && names CLAUDE.md .claude/skills/status-report/SKILL.md && [ -z "$(absent)" ] \
  || fail "block names: kept modified skill: $(cat "$WORK/out")"
# --force removes that excluded file, so it is no longer named.
echo "another change" >>"$T6/.claude/skills/status-report/SKILL.md"
c6 '[]'; run6 --force >/dev/null; echo "local change" >>"$T6/.claude/skills/status-report/SKILL.md"
c6 '[".claude/skills/status-report/*"]'
[ "$(run6 --force)" = 0 ] && [ -z "$(absent)" ] && ! names CLAUDE.md .claude/skills/status-report/SKILL.md \
  || fail "block names: --force on an excluded, modified skill: $(cat "$WORK/out")"
# A harness that no longer ships a file its template still names, and an item naming two docs, the second one absent:
# right on the first run, and a second run changes nothing.
S6="$WORK/src6"; mkdir "$S6"; cp -R "$ROOT"/* "$S6"/   # not the hidden .git and .claude
c6 '[]'; [ "$(run6)" = 0 ] || fail "block names: before the removal: $(cat "$WORK/out")"
rm -r "$S6/plugins/harness/skills/intent" "$S6/docs/LESSONS.md"
sed 's#^{{LIST}}Skills: #{{LIST}}Pairs: both `.harness/docs/FINOPS.md` and `.harness/docs/LESSONS.md`, one `.harness/docs/FINOPS.md`.\
&#' "$ROOT/templates/CLAUDE.md.block" >"$S6/templates/CLAUDE.md.block"
run7() { "$SYNC" --source "$S6" --target "$T6" "$@" >"$WORK/out" 2>&1; echo $?; }
[ "$(run7)" = 0 ] && [ -z "$(absent)" ] && grep -qxF 'Pairs: one `.harness/docs/FINOPS.md`.' <<<"$(blk CLAUDE.md)" \
  && [ "$(run7 --check)" = 0 ] || fail "block names: file gone from the harness: $(absent)$(cat "$WORK/out")$(blk CLAUDE.md)"
# ESSENTIALS is vendored whole: it says what to do with a file or skill that is not there.
grep -qF 'cited file or skill this project lacks' <<<"$(tr '\n' ' ' <"$T6/.harness/docs/ESSENTIALS.md")" || fail "ESSENTIALS: absence not said"
ok "managed blocks name only what is vendored"
}

# "language" is the project's language for agents: it no longer selects the harness sources (English only).
cmp -s "$ROOT/docs/ESSENTIALS.md" "$T/.harness/docs/ESSENTIALS.md" || fail "language must not change the vendored docs"
[ "$(run --check)" = 0 ] || fail "--check with a language set"
ok "language does not select the sources"

echo '{ not json' >"$WORK/config.bad" && cp "$T/.harness/config.json" "$WORK/config.good" && cp "$WORK/config.bad" "$T/.harness/config.json"
[ "$(run --check)" = 2 ] || fail "unreadable config.json must be a usage error (2)"
cp "$WORK/config.good" "$T/.harness/config.json"
ok "unreadable config.json refused"

[ "$(run --skip-workflows --skip-seed)" = 0 ] || fail "--skip-workflows"
ok "--skip-workflows / --skip-seed"

# #313: harness-pr.yml is seeded, so a run with --skip-seed never creates it. The note is on the script's stdout, not
# only in the harness-sync.yml of this release: an adopter whose own harness-sync.yml predates 1.1.0 runs THIS script
# from its weekly sync and pastes this log into the PR body, so that adopter is warned too. The body strips backticks
# (`sed 's/`//g'`), hence none in the note.
NOTE313='harness-pr.yml is missing'
[ "$(run --skip-seed)" = 0 ] && ! grep -q "$NOTE313" "$WORK/out" || fail "#313 note printed while harness-pr.yml is there"
mv "$T/.github/workflows/harness-pr.yml" "$WORK/harness-pr.yml"
[ "$(run --skip-seed --skip-workflows)" = 0 ] && grep -q "$NOTE313" "$WORK/out" || fail "#313: missing harness-pr.yml not reported"
grep -q '`' <<<"$(grep "$NOTE313" "$WORK/out")" && fail "#313 note carries a backtick: the sync PR body strips them"
grep -q -- 'then run harness-sync.sh --skip-seed' <<<"$(grep "$NOTE313" "$WORK/out")" || fail "#326: a copy by hand must be followed by a sync"
# #326: a run that would create the file says nothing, a preview included
[ "$(run --dry-run)" = 0 ] && ! grep -q "$NOTE313" "$WORK/out" || fail "#326: #313 note on a --dry-run without --skip-seed"
[ "$(run --skip-seed)" = 0 ] && grep -q "$NOTE313" "$WORK/out" || fail "#313 note must not depend on --skip-workflows"
mv "$T/.github/workflows/harness.yml" "$WORK/harness.yml"
[ "$(run --skip-seed)" = 0 ] && ! grep -q "$NOTE313" "$WORK/out" || fail "#313 note on a target without harness.yml (first adoption)"
mv "$WORK/harness.yml" "$T/.github/workflows/harness.yml"
python3 -c 'import json,sys; p=sys.argv[1]; c=json.load(open(p)); c.setdefault("exclude",[]).append(".github/workflows/harness-pr.yml"); json.dump(c,open(p,"w"))' "$T/.harness/config.json"
[ "$(run --skip-seed)" = 0 ] && ! grep -q "$NOTE313" "$WORK/out" || fail "#313 note on an excluded harness-pr.yml"
cp "$WORK/config.good" "$T/.harness/config.json"
[ "$(run)" = 0 ] && ! grep -q "$NOTE313" "$WORK/out" || fail "#313 note on a seeding run, which creates the file"
[ -f "$T/.github/workflows/harness-pr.yml" ] || fail "#313: a seeding run must re-create harness-pr.yml"
ok "#313: missing harness-pr.yml named on stdout, only when no run of the sync will create it"

# #233: a harness-pr.yml of the project whose gate job has no pull_request_review trigger is named, never rewritten.
NOTE233='is not run on a PR review'
PR_WF="$T/.github/workflows/harness-pr.yml"
cp "$PR_WF" "$WORK/harness-pr.keep"
[ "$(run --skip-seed)" = 0 ] && ! grep -q "$NOTE233" "$WORK/out" || fail "#233 note on the template's harness-pr.yml"
grep -v -e '^  pull_request_review:' -e 'types: \[submitted, edited, dismissed\]' "$WORK/harness-pr.keep" \
  | sed 's/pull_request_review/removed/g' >"$PR_WF"
printf '  # pull_request_review: a comment is not a trigger\n' >>"$PR_WF"
cp "$PR_WF" "$WORK/harness-pr.old"
[ "$(run --skip-seed)" = 0 ] && grep -q "$NOTE233" "$WORK/out" || fail "#233: missing review trigger not reported"
grep -q '`' <<<"$(grep "$NOTE233" "$WORK/out")" && fail "#233 note carries a backtick: the sync PR body strips them"
cmp -s "$PR_WF" "$WORK/harness-pr.old" || fail "#233: the sync rewrote harness-pr.yml"
sed "s/'pull_request_review'/'other'/" "$WORK/harness-pr.keep" >"$PR_WF"   # the trigger, but not in the job's condition
[ "$(run --skip-seed)" = 0 ] && grep -q "$NOTE233" "$WORK/out" || fail "#233: condition without the review not reported"
grep -v 'merge-gate\.yml@' "$WORK/harness-pr.old" >"$PR_WF"
[ "$(run --skip-seed)" = 0 ] && ! grep -q "$NOTE233" "$WORK/out" || fail "#233 note on a file without a gate job"
cp "$WORK/harness-pr.keep" "$PR_WF"
ok "#233: a gate job without the review trigger is named, the file left as it is"

# #312: branch model B has one integration branch, so the seeded `flow` must be empty; model A keeps the template's.
# The sync also names a `flow` that contradicts `branch_model`, in harness-pr.yml and in a pre-1.1.0 harness.yml that
# still holds the pr job: adopters read that line in the body of their weekly sync PR, which strips backticks.
T_KEEP="$T"
FLOW_A='beta:develop beta:hotfix/* master:beta master:hotfix/*'
NOTE312='contradicts branch_model'
model() { mkdir -p "$T/.harness"; printf '{"integration_branch": "master", "branch_model": "%s"}\n' "$1" >"$T/.harness/config.json"; }
flow_of() { sed -n 's/^      flow: //p' "$1"; }
notes() { grep "$NOTE312" "$WORK/out"; }
T="$WORK/model-b"; git init -q -b master "$T"; model B
[ "$(run)" = 0 ] || fail "#312 model B adoption: $(cat "$WORK/out")"
[ "$(flow_of "$T/.github/workflows/harness-pr.yml")" = '""' ] || fail "#312: model B seed carries flow $(flow_of "$T/.github/workflows/harness-pr.yml")"
! notes || fail "#312: note on a freshly seeded model B project"
[ "$(run --check)" = 0 ] || fail "#312: model B seed is not stable under --check: $(cat "$WORK/out")"
T="$WORK/model-a"; git init -q -b develop "$T"; mkdir -p "$T/.harness"; cp "$ROOT/templates/.harness/config.json" "$T/.harness/config.json"
[ "$(run)" = 0 ] || fail "#312 model A adoption: $(cat "$WORK/out")"
[ "$(flow_of "$T/.github/workflows/harness-pr.yml")" = "\"$FLOW_A\"" ] || fail "#312: model A seed lost its flow"
! notes || fail "#312: note on a model A project that keeps the seed"
W="$T/.github/workflows/harness-pr.yml"; cp "$W" "$WORK/pr.a"
# Model A with the guard emptied
sed 's/^      flow: .*/      flow: ""/' "$WORK/pr.a" >"$W"
[ "$(run --skip-seed)" = 0 ] && grep -q 'harness-pr.yml' <<<"$(notes)" || fail "#312: empty flow on model A not reported: $(cat "$WORK/out")"
# Copied by hand on a model B project: the model A value, reported in every mode, exit codes unchanged
cp "$WORK/pr.a" "$W"; model B
for MODE_FLAG in --skip-seed --dry-run --check; do
  RC="$(run $MODE_FLAG)"
  [ "$RC" = 0 ] && grep -q 'harness-pr.yml' <<<"$(notes)" || fail "#312 $MODE_FLAG (exit $RC): model A flow on model B not reported: $(cat "$WORK/out")"
  ! grep -q '`' <<<"$(notes)" || fail "#312 note carries a backtick: the sync PR body strips them"
done
# A flow of the project's own, naming no model A promotion, is left alone on model B
sed 's|^      flow: .*|      flow: "master:feat/* master:fix/*"|' "$WORK/pr.a" >"$W"
[ "$(run --skip-seed)" = 0 ] && ! notes || fail "#312: project-specific model B flow reported"
# 1.0.0 layout: the pr job is still in harness.yml, with no harness-pr.yml (and no workflow update allowed)
rm "$W"
cat >"$T/.github/workflows/harness.yml" <<'YML'
name: Harness
on:
  pull_request:
jobs:
  pr:
    uses: francoisgn/belayline-agentic-harness/.github/workflows/pr-hygiene.yml@v1.0.0
    with:
      # flow: ""
      flow: 'beta:develop beta:hotfix/* master:beta master:hotfix/*'   # seeded
      ledger-label: ""
YML
[ "$(run --skip-seed --skip-workflows)" = 0 ] && [ "$(notes | wc -l | tr -d ' ')" = 1 ] && grep -q 'workflows/harness.yml' <<<"$(notes)" \
  || fail "#312: model A flow in a 1.0.0 harness.yml not reported: $(cat "$WORK/out")"
sed 's/^      flow: .*/      flow: ""/' "$T/.github/workflows/harness.yml" >"$WORK/h" && cp "$WORK/h" "$T/.github/workflows/harness.yml"
[ "$(run --skip-seed)" = 0 ] && ! notes || fail "#312: note on model B with an empty flow"
# #331: a block scalar and a quoted key are read; an excluded file is not named; an unknown branch_model is said
printf '%s\n' 'jobs:' '  pr:' '    uses: francoisgn/belayline-agentic-harness/.github/workflows/pr-hygiene.yml@v1.1.0' '    with:' \
  '      flow: >-' "        $FLOW_A" '      ledger-label: ""' >"$W"
rm "$T/.github/workflows/harness.yml"
[ "$(run --skip-seed)" = 0 ] && notes >/dev/null || fail "#331: model A pairs in a block scalar not reported on model B"
sed 's/^      flow: >-/      "flow": >-/' "$W" >"$WORK/h" && cp "$WORK/h" "$W"
[ "$(run --skip-seed)" = 0 ] && notes >/dev/null || fail "#331: quoted flow key not read on model B"
model A
[ "$(run --skip-seed)" = 0 ] && ! notes || fail "#331: quoted flow key with a value reported as empty on model A: $(cat "$WORK/out")"
sed 's/"flow": >-/"flow": ""/; /^        /d' "$W" >"$WORK/h" && cp "$WORK/h" "$W"
[ "$(run --skip-seed)" = 0 ] && notes >/dev/null || fail "#331: empty quoted flow not reported on model A"
cp "$T/.harness/config.json" "$WORK/config.a"
printf '{"integration_branch": "master", "branch_model": "A", "exclude": [".github/workflows/harness-pr.yml"]}\n' >"$T/.harness/config.json"
[ "$(run --skip-seed)" = 0 ] && ! notes || fail "#331: flow note on an excluded harness-pr.yml"
# The end of a block scalar is the next line at the key's indent; `|` is one too; a quoted key in an inline mapping
model A
printf '%s\n' 'jobs:' '  pr:' '    uses: francoisgn/belayline-agentic-harness/.github/workflows/pr-hygiene.yml@v1.1.0' '    with:' \
  '      flow: >-' '      ledger-label: ""' >"$W"
[ "$(run --skip-seed)" = 0 ] && notes >/dev/null || fail "#331: an empty block scalar swallowed the next key"
printf '%s\n' 'jobs:' '  pr:' '    uses: francoisgn/belayline-agentic-harness/.github/workflows/pr-hygiene.yml@v1.1.0' \
  '    with: {"flow": "master:feat/*"}' >"$W"
[ "$(run --skip-seed)" = 0 ] && ! notes || fail "#331: quoted flow in an inline mapping reported as empty: $(cat "$WORK/out")"
model B
printf '%s\n' 'jobs:' '  pr:' '    uses: francoisgn/belayline-agentic-harness/.github/workflows/pr-hygiene.yml@v1.1.0' '    with:' \
  '      flow: |' "        $FLOW_A" >"$W"
[ "$(run --skip-seed)" = 0 ] && notes >/dev/null || fail "#331: model A pairs in a | block scalar not reported on model B"
model 'model B'
[ "$(run --skip-seed)" = 0 ] && grep -q 'branch_model .* is neither A nor B' "$WORK/out" || fail "#331: unknown branch_model not said"
model A
[ "$(run --skip-seed)" = 0 ] && ! grep -q 'neither A nor B' "$WORK/out" || fail "#331: known branch_model reported as unknown"
T="$T_KEEP"
ok "#312: flow seeded from branch_model; a contradicting flow is named, exit codes unchanged"

# Claude Code's local settings file stays out of git (#113): .gitignore created, or completed once at its end with the
# project's lines kept in order; a tracked or deliberately un-ignored file is reported and left alone (no git rm).
GE='**/.claude/settings.local.json'
GI="$WORK/gitignore"
gisync() { "$SYNC" --source "$ROOT" --target "$GI" "$@" >"$WORK/gi.out" 2>&1; echo $?; }
mkdir -p "$GI" && git -C "$GI" init -q -b develop
[ "$(gisync)" = 0 ] && [ "$(grep -cFx "$GE" "$GI/.gitignore")" = 1 ] || fail "gitignore: not created with the entry: $(cat "$WORK/gi.out")"
[ -x "$GI/.harness/hooks/pre-commit-secrets.sh" ] || fail "pre-commit secret scan not vendored executable"
printf 'build/\n# keep this order\n*.log' >"$GI/.gitignore"   # no final newline
cp "$GI/.gitignore" "$WORK/gi.before"
[ "$(gisync --check)" = 1 ] && cmp -s "$GI/.gitignore" "$WORK/gi.before" || fail "gitignore: --check must report the missing entry and write nothing"
[ "$(gisync)" = 0 ] || fail "gitignore: sync on an existing file: $(cat "$WORK/gi.out")"
[ "$(head -3 "$GI/.gitignore")" = "$(printf 'build/\n# keep this order\n*.log')" ] || fail "gitignore: project lines changed or reordered"
[ "$(grep -cFx "$GE" "$GI/.gitignore")" = 1 ] && [ "$(tail -1 "$GI/.gitignore")" = "$GE" ] || fail "gitignore: entry not appended once at the end"
cp "$GI/.gitignore" "$WORK/gi.after"
[ "$(gisync)" = 0 ] && grep -q 'Up to date' "$WORK/gi.out" && cmp -s "$GI/.gitignore" "$WORK/gi.after" || fail "gitignore: second sync not idempotent"
printf 'dist/\n.claude/settings.local.json\n' >"$GI/.gitignore"
[ "$(gisync --check)" = 0 ] || fail "gitignore: the root-only spelling counts as present: $(cat "$WORK/gi.out")"
printf 'dist/\n!.claude/settings.local.json\n' >"$GI/.gitignore"
cp "$GI/.gitignore" "$WORK/gi.before"
[ "$(gisync)" = 0 ] && cmp -s "$GI/.gitignore" "$WORK/gi.before" && grep -q 'settings.local.json' "$WORK/gi.out" \
  || fail "gitignore: a negated entry must be reported and left alone: $(cat "$WORK/gi.out")"
printf 'dist/\n' >"$GI/.gitignore" && cp "$GI/.gitignore" "$WORK/gi.before"
mkdir -p "$GI/.claude" && printf '{}\n' >"$GI/.claude/settings.local.json" && git -C "$GI" add .claude/settings.local.json
[ "$(gisync --check)" = 0 ] || fail "gitignore: a tracked file is reported, not drift: $(cat "$WORK/gi.out")"
grep -q 'tracked' "$WORK/gi.out" && grep -q '.claude/settings.local.json' "$WORK/gi.out" || fail "gitignore: tracked file not reported"
[ "$(gisync)" = 0 ] && cmp -s "$GI/.gitignore" "$WORK/gi.before" || fail "gitignore: tracked file: .gitignore must be left as it is"
git -C "$GI" ls-files --error-unmatch .claude/settings.local.json >/dev/null 2>&1 && [ -f "$GI/.claude/settings.local.json" ] \
  || fail "gitignore: the tracked file must stay tracked (no git rm)"
ok "gitignore: settings.local.json entry created, appended once, idempotent; tracked or negated file reported"

# Integration branch vs default branch (GitHub runs issue/schedule/pull_request_target workflows from the default branch only).
SS="$ROOT/plugins/harness/scripts/session-start.sh"
T3="$WORK/dbcheck"
mkdir -p "$T3/.harness" && git -C "$T3" init -q -b develop
printf '{ "integration_branch": "develop" }\n' >"$T3/.harness/config.json"
printf '1.0.0\n' >"$T3/.harness/VERSION"
dbsync() { "$SYNC" --source "$ROOT" --target "$T3" "$@" >"$WORK/out3" 2>&1; echo $?; }
dbhook() { CLAUDE_PROJECT_DIR="$T3" bash "$SS" vendored >"$WORK/hook.out" 2>&1; cat "$WORK/hook.out"; }
nothing_written() { [ ! -e "$T3/.harness/lock" ] && [ ! -e "$T3/CLAUDE.md" ] && [ ! -e "$T3/.claude" ] && [ ! -e "$T3/.github" ]; }
# Undeterminable (no origin/HEAD): "could not check", never "OK", never blocks a first adoption.
grep -q 'Could not check' < <(dbhook) || fail "session-start: undeterminable default branch must say \"could not check\""
BASE_RC="$(dbsync --check)"
[ "$BASE_RC" = 1 ] || fail "first adoption, undeterminable default branch: --check must only report the drift ($BASE_RC)"
grep -q 'Could not check' "$WORK/out3" || fail "sync: undeterminable default branch must say \"could not check\""
# Mismatch on a first adoption (no lock yet): stopped before writing, in every mode, with the two ways out.
git -C "$T3" symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main
[ "$(dbhook | grep -c '🟠 Integration branch')" = 1 ] || fail "session-start: one warning line on mismatch"
grep -q '"develop".*"main"' < <(dbhook | grep 'Integration branch') || fail "session-start: warning must name both branches"
grep -q 'issue_comment' < <(dbhook | grep 'Integration branch') || fail "session-start: warning must name the silent workflows"
[ "$(dbsync)" = 4 ] || fail "first adoption on mismatch must stop with exit code 4: $(cat "$WORK/out3")"
nothing_written || fail "a stopped first adoption must write nothing"
grep -q '"develop".*"main"' "$WORK/out3" && grep -q 'issue_comment' "$WORK/out3" && grep -q 'schedule' "$WORK/out3" \
  || fail "stopped adoption: must name both branches and the events that never run"
grep -q 'default branch' "$WORK/out3" && grep -q 'harness-relay.yml' "$WORK/out3" \
  || fail "stopped adoption: must give both ways out (default branch, relay)"
[ "$(dbsync --dry-run)" = 4 ] && [ "$(dbsync --check)" = 4 ] && nothing_written || fail "--dry-run / --check must stop too"
# Relay already on the default branch: the first adoption goes on, with no warning.
RBLOB="$(git -C "$T3" hash-object -w "$ROOT/templates/.github/workflows/harness-relay.yml")"
RWF="$(printf '100644 blob %s\tharness-relay.yml\n' "$RBLOB" | git -C "$T3" mktree)"
RGH="$(printf '040000 tree %s\tworkflows\n' "$RWF" | git -C "$T3" mktree)"
RROOT="$(printf '040000 tree %s\t.github\n' "$RGH" | git -C "$T3" mktree)"
git -C "$T3" update-ref refs/remotes/origin/main "$(git -C "$T3" -c user.name=t -c user.email=t@t commit-tree "$RROOT" -m relay)"
[ "$(dbsync --check)" = "$BASE_RC" ] || fail "relay on the default branch: adoption must not be stopped: $(cat "$WORK/out3")"
grep -q 'harness-relay.yml' "$WORK/out3" && ! grep -q '🟠 Integration branch' "$WORK/out3" || fail "relay on the default branch: one note, no warning"
git -C "$T3" update-ref -d refs/remotes/origin/main
# Silenced by the project: the first adoption goes on and says once what will not run; later syncs say nothing.
printf '{ "integration_branch": "develop", "default_branch_check": false }\n' >"$T3/.harness/config.json"
[ "$(dbsync)" = 0 ] || fail "default_branch_check false: first adoption must go on: $(cat "$WORK/out3")"
grep -q 'will not run' "$WORK/out3" && grep -q 'issue_comment' "$WORK/out3" || fail "silenced first adoption: must say once what will not run"
[ -f "$T3/.harness/lock" ] || fail "silenced first adoption: lock not written"
! grep -qE 'Integration branch|Could not check' < <(dbhook) || fail "session-start: default_branch_check false must silence"
dbsync --check >/dev/null; ! grep -qE 'Integration branch|Could not check|will not run' "$WORK/out3" || fail "sync: default_branch_check false must silence later syncs"
# Later sync on an adopted project (lock present): a warning that names the relay, exit code unchanged.
printf '{ "integration_branch": "develop" }\n' >"$T3/.harness/config.json"
[ "$(dbsync --check)" = 0 ] || fail "later sync: the warning must not change the exit code: $(cat "$WORK/out3")"
grep -q '🟠 Integration branch "develop"' "$WORK/out3" && grep -q 'harness-relay.yml' "$WORK/out3" || fail "later sync --check: mismatch warning missing"
dbsync --dry-run >/dev/null; grep -q '🟠 Integration branch' "$WORK/out3" || fail "sync --dry-run: mismatch warning missing"
# Match: nothing printed.
git -C "$T3" symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/develop
! grep -qE 'Integration branch|Could not check' < <(dbhook) || fail "session-start: must stay silent when the branches match"
dbsync --check >/dev/null; ! grep -qE 'Integration branch|Could not check' "$WORK/out3" || fail "sync: must stay silent when the branches match"
grep -q 'default_branch' "$ROOT/.github/workflows/pr-hygiene.yml" && grep -q '::warning::\|core.warning' "$ROOT/.github/workflows/pr-hygiene.yml" \
  || fail "pr-hygiene: default branch warning missing"
ok "integration branch vs default branch: first adoption stopped, relay, silenced, later sync warns, match, undeterminable"

# The gap between a project and the harness (#68): the lock records version and commit; with the harness clone at hand,
# --check and the session-start hook say how many commits the project is behind. No network, never misleading.
GAPENV=(GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid)
H="$WORK/harness-clone"
mkdir -p "$H" && (cd "$ROOT" && git ls-files -z | xargs -0 tar -cf -) | tar -xf - -C "$H"
git -C "$H" init -q -b master && git -C "$H" add -A && env "${GAPENV[@]}" git -C "$H" commit -q -m base
TG="$WORK/gap"
mkdir -p "$TG" && git -C "$TG" init -q -b develop
"$SYNC" --source "$H" --target "$TG" >"$WORK/gap.out" 2>&1 || fail "gap: first sync: $(cat "$WORK/gap.out")"
LOCKED="$(git -C "$H" rev-parse HEAD)"
gapcheck() { "$SYNC" --source "$H" --target "$TG" --check >"$WORK/gap.out" 2>&1; }
gaphook() { HARNESS_CLONE="$H" CLAUDE_PROJECT_DIR="$TG" bash "$SS" vendored >"$WORK/gap.hook" 2>&1; }
gapcheck; grep -qF "vendored $(cat "$H/VERSION") (${LOCKED:0:12})" "$WORK/gap.out" && grep -qF 'same commit' "$WORK/gap.out" \
  || fail "gap: same commit: $(cat "$WORK/gap.out")"
for i in 1 2 3; do env "${GAPENV[@]}" git -C "$H" commit -q --allow-empty -m "later $i"; done
gapcheck; grep -qF "vendored $(cat "$H/VERSION") (${LOCKED:0:12}) · harness now $(cat "$H/VERSION"), 3 commits ahead, see CHANGELOG Actions" "$WORK/gap.out" \
  || fail "gap: --check line: $(cat "$WORK/gap.out")"
gaphook; grep -qF '3 commits ahead' "$WORK/gap.hook" || fail "gap: session-start line: $(cat "$WORK/gap.hook")"
# Clone not available: the hook still shows what is vendored and says it could not compare (nothing else, no network).
HARNESS_CLONE="$WORK/nowhere" CLAUDE_PROJECT_DIR="$TG" bash "$SS" vendored >"$WORK/gap.hook" 2>&1
grep -qF "vendored $(cat "$H/VERSION") (${LOCKED:0:12})" "$WORK/gap.hook" && grep -qF 'could not compare' "$WORK/gap.hook" \
  && ! grep -q 'commits ahead' "$WORK/gap.hook" || fail "gap: hook without clone: $(cat "$WORK/gap.hook")"
# A clone that does not hold the vendored commit (shallow, other history): could not compare, no count.
H2="$WORK/harness-other"
cp -R "$H" "$H2" && rm -rf "$H2/.git" && git -C "$H2" init -q -b master && git -C "$H2" add -A && env "${GAPENV[@]}" git -C "$H2" commit -q -m other
"$SYNC" --source "$H2" --target "$TG" --check >"$WORK/gap.out" 2>&1
grep -qF 'could not compare' "$WORK/gap.out" && ! grep -q 'commits ahead' "$WORK/gap.out" || fail "gap: foreign clone: $(cat "$WORK/gap.out")"
# A source that is not a git clone (copied folder): same.
rm -rf "$H2/.git"
"$SYNC" --source "$H2" --target "$TG" --check >"$WORK/gap.out" 2>&1
grep -qF 'could not compare' "$WORK/gap.out" && ! grep -q 'commits ahead' "$WORK/gap.out" || fail "gap: no git: $(cat "$WORK/gap.out")"
# No lock (first adoption, nothing vendored): no gap line.
TN="$WORK/gap-none" && mkdir -p "$TN" && git -C "$TN" init -q -b develop
"$SYNC" --source "$H" --target "$TN" --check >"$WORK/gap.out" 2>&1
! grep -qE 'commits? ahead|could not compare' "$WORK/gap.out" || fail "gap: line without a lock: $(cat "$WORK/gap.out")"
ok "gap between the project and the harness: --check, session-start, no clone, foreign clone, no lock"

# Hooks
g() { printf '{"tool_input":{"command":%s},"cwd":"%s"}' "$(jq -Rn --arg c "$1" '$c')" "$T" | CLAUDE_PROJECT_DIR="$T" python3 "$GUARD" 2>/dev/null; echo $?; }
[ "$(g 'git push --force origin fix/x')" = 2 ] || fail "guard: force"
[ "$(g 'cd x && git push origin develop')" = 2 ] || fail "guard: protected branch"
[ "$(g 'git push origin HEAD:refs/heads/master')" = 2 ] || fail "guard: protected refspec"
[ "$(g 'git -C . commit -n -m x')" = 2 ] || fail "guard: --no-verify"
[ "$(g 'git push')" = 2 ] || fail "guard: push from current develop"
[ "$(g 'git push -u origin lot/lot-1')" = 0 ] || fail "guard: legitimate push refused"
[ "$(g 'echo git push --force')" = 0 ] || fail "guard: false positive"
ok "guard-git"
# Output captured first: grep -q closing the pipe early would make the hook die of SIGPIPE under pipefail.
CLAUDE_PROJECT_DIR="$T" bash "$SS" vendored >"$WORK/ss.out" 2>&1
grep -qF "$(cat "$ROOT/VERSION") (.harness/VERSION)" "$WORK/ss.out" || fail "session-start"
grep -qF 'python3 .harness/scripts/issue-reconcile.py' "$WORK/ss.out" || fail "session-start: reconcile command not offered"
# A project that vendored the harness without the reconcile script (its own directory: other groups reuse $T3)
NR="$WORK/no-reconcile"; mkdir -p "$NR"; cp -R "$T/.harness" "$NR/.harness"; rm -f "$NR/.harness/scripts/issue-reconcile.py"
CLAUDE_PROJECT_DIR="$NR" bash "$SS" vendored >"$WORK/ss.out" 2>&1
! grep -qF 'issue-reconcile' "$WORK/ss.out" || fail "session-start: reconcile offered while the script is not vendored"
CLAUDE_PROJECT_DIR="$T" bash "$SS" plugin >"$WORK/ss.out" 2>&1
[ ! -s "$WORK/ss.out" ] || fail "session-start plugin should stay silent"
ok "session-start"
printf '🟢 %s test groups passed.\n' "$PASS"
