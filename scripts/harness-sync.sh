#!/usr/bin/env bash
# Vendors the Belayline harness into a consumer repository, at a given version (docs/ADOPTION.md).
#
# Usage: harness-sync.sh [--source DIR | --ref vX.Y.Z] [--target DIR] [--check | --dry-run] [--force]
#                        [--skip-workflows] [--skip-seed]
#   --source DIR       copy of the harness to vendor (default: the repository that contains this script)
#   --ref vX.Y.Z       clones the harness at this tag ($HARNESS_URL, default https://github.com/$HARNESS_REPO.git)
#   --target DIR       root of the consumer repository (default: current directory)
#   --check            writes nothing; exits 1 if a sync would change something (drift check in CI). Also says how far
#                      the vendored copy is behind this harness clone ("N commits ahead"), without any network call
#   --dry-run          writes nothing; lists what would change
#   --force            also replaces harness files that were modified locally or already exist
#   --skip-workflows   touches nothing under .github/workflows/ (a GITHUB_TOKEN cannot push these files)
#   --skip-seed        does not create the project templates (seed mode), for example in an automatic sync
#
# What each manifest mode does: see the top of harness.manifest. The script is idempotent: run again at the same
# version, it changes nothing. It records the version in .harness/VERSION and, in .harness/lock, the harness commit
# and the SHA-256 digest of every file owned by the harness. This lets it recognise a local modification (never
# overwritten without --force) and cleanly delete a file removed from the harness.
# Project settings read from <target>/.harness/config.json (create it BEFORE the first sync for them to count):
#   "exclude": ["pattern", ...]   destinations not to vendor (glob on the relative path, `*` crosses `/`);
#                                 an excluded file that is already vendored and unmodified is removed.
#   "integration_branch": "b"     if b is not the default branch (GitHub runs issue and schedule workflows from the
#                                 default branch only): a FIRST adoption (no lock yet) stops before writing (exit 4),
#                                 unless .github/workflows/harness-relay.yml is on the default branch; later syncs warn;
#   "default_branch_check": false never stops nor warns (says once, at adoption, what will not run).
#   "compliance": [...]           .claude/agents/compliance-<id>.md is vendored only for an enabled built-in id,
#                                 compliance-reviewer.md only for an enabled `spec` entry, .claude/skills/compliance-review/
#                                 only if an entry is enabled (no config: none). A disabled one already vendored is removed
#                                 if unmodified, otherwise reported (docs/COMPLIANCE.md §2). Must be a list.
#   "branch_model": "B"           the seeded harness-pr.yml gets an empty `flow`; every run names a `flow` that
#                                 contradicts the model, in harness-pr.yml or harness.yml (#312; exit codes unchanged)
# ("language" in that file is the project's language for agents; it does not select the harness sources.)
# Migration: a managed block still marked with the former id `cadre` gets its two marker lines rewritten to `harness`.
# .gitignore: gets **/.claude/settings.local.json once (Claude Code's local settings can hold secrets); a tracked file
# or a `!` line is only reported.
# Exit codes: 0 = ok; 1 = --check found drift; 2 = usage or error; 3 = conflicts (files left as they are);
# 4 = first adoption stopped, nothing written: the integration branch is not the default branch.
# Exit code 3 also covers an executable bit that could not be recorded in the git index (git's message shown).
# Bash 3.2 compatible (macOS); python3 only for the jsonmerge mode and to read .harness/config.json.
set -euo pipefail

HARNESS_REPO="${HARNESS_REPO:-francoisgn/belayline-agentic-harness}"
HARNESS_URL="${HARNESS_URL:-https://github.com/${HARNESS_REPO}.git}"
SRC="" REF="" TARGET="." MODE=apply FORCE=0 SKIP_WF=0 SKIP_SEED=0

die() { printf 'harness-sync: %s\n' "$1" >&2; exit 2; }
while [ $# -gt 0 ]; do
  case "$1" in
    --source) SRC="${2:?--source expects a directory}"; shift ;;
    --ref) REF="${2:?--ref expects a tag}"; shift ;;
    --target) TARGET="${2:?--target expects a directory}"; shift ;;
    --check) MODE=check ;;
    --dry-run) MODE=dry-run ;;
    --force) FORCE=1 ;;
    --skip-workflows) SKIP_WF=1 ;;
    --skip-seed) SKIP_SEED=1 ;;
    -h|--help) awk 'NR > 1 { if ($0 !~ /^#/) exit; sub(/^# ?/, ""); print }' "$0"; exit 0 ;;  # the whole header comment block
    *) die "unknown option: $1" ;;
  esac
  shift
done

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

if [ -n "$REF" ]; then
  [ -z "$SRC" ] || die "--source and --ref are mutually exclusive"
  git clone --quiet --depth 1 --branch "$REF" "$HARNESS_URL" "$WORK/harness" 2>"$WORK/clone.log" \
    || die "cannot clone $HARNESS_URL@$REF ($(tail -1 "$WORK/clone.log"))"
  SRC="$WORK/harness"
fi
[ -n "$SRC" ] || SRC="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$(cd "$SRC" && pwd)"
[ -f "$SRC/harness.manifest" ] && [ -f "$SRC/VERSION" ] || die "$SRC is not a copy of the harness (harness.manifest or VERSION missing)"
[ -d "$TARGET" ] || die "target directory not found: $TARGET"
TARGET="$(cd "$TARGET" && pwd)"
[ "$SRC" != "$TARGET" ] || die "the target is the harness itself"

VERSION="$(head -1 "$SRC/VERSION" | tr -d '[:space:]')"
COMMIT="$(git -C "$SRC" rev-parse HEAD 2>/dev/null || echo unknown)"
if [ "$COMMIT" != unknown ] && [ -n "$(git -C "$SRC" status --porcelain 2>/dev/null)" ]; then COMMIT="$COMMIT-modified"; fi
LOCK_REL=".harness/lock"
: >"$WORK/exclude"
: >"$WORK/compliance-keep"
: >"$WORK/branch-model"
if [ -f "$TARGET/.harness/config.json" ]; then
  command -v python3 >/dev/null 2>&1 || die "python3 is required to read .harness/config.json"
  python3 - "$TARGET/.harness/config.json" "$WORK/exclude" "$WORK/compliance-keep" "$WORK/branch-model" <<'PY' || die "cannot read .harness/config.json"
import json, sys
config = json.load(open(sys.argv[1], encoding="utf-8"))
with open(sys.argv[2], "w", encoding="utf-8") as f:
    for pattern in config.get("exclude", []):
        f.write(str(pattern) + "\n")
# Compliance files to vendor (#132), read as compliance-plan.py reads the entries: a string is a built-in id; an object
# with `agent` is a company agent (no harness file), with `spec` the generic reviewer; "enabled": false vendors nothing.
entries = config.get("compliance", [])
if not isinstance(entries, list):
    sys.exit("harness-sync: `compliance` must be a list (e.g. [\"gdpr\"])")
keep = set()
for raw in entries:
    entry = {"id": raw} if isinstance(raw, str) else raw
    if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"].strip():
        continue
    if entry.get("enabled", True) is False:
        continue
    keep.add("skill")
    if entry.get("spec"):
        keep.add("compliance-reviewer.md")
    elif not entry.get("agent"):
        keep.add(f"compliance-{entry['id'].strip()}.md")
with open(sys.argv[3], "w", encoding="utf-8") as f:
    f.writelines(k + "\n" for k in sorted(keep))
with open(sys.argv[4], "w", encoding="utf-8") as f:
    f.write(str(config.get("branch_model") or "").strip().upper() + "\n")
PY
fi
BRANCH_MODEL="$(cat "$WORK/branch-model")"   # "A", "B", or empty when the project does not say
LOCK_VERSION="" LOCK_COMMIT=""
if [ -f "$TARGET/$LOCK_REL" ]; then
  LOCK_VERSION="$(awk -F'\t' '$1 == "version" { print $2; exit }' "$TARGET/$LOCK_REL")"
  LOCK_COMMIT="$(awk -F'\t' '$1 == "commit" { print $2; exit }' "$TARGET/$LOCK_REL")"
fi
OLD="$WORK/old" NEW="$WORK/new"
: >"$NEW"
if [ -f "$TARGET/$LOCK_REL" ]; then grep '^file	' "$TARGET/$LOCK_REL" >"$OLD" || true; else : >"$OLD"; fi
CHANGES=0 CONFLICTS=0 SKIPPED=0

if command -v sha256sum >/dev/null 2>&1; then sha() { sha256sum "$1" | cut -d' ' -f1; }
else sha() { shasum -a 256 "$1" | cut -d' ' -f1; }; fi
old_sha() { awk -F'\t' -v p="$1" '$1 == "file" && $3 == p { print $2 }' "$OLD"; }
say() { printf '  %s %s\n' "$1" "$2"; }
is_excluded() {
  local pattern
  while IFS= read -r pattern; do
    [ -n "$pattern" ] || continue
    # shellcheck disable=SC2254 # glob pattern intended
    case "$1" in $pattern) return 0 ;; esac
  done <"$WORK/exclude"
  return 1
}
# Compliance file that .harness/config.json does not enable (#132): neither vendored nor kept in the lock.
is_gated() {
  case "$1" in
    .claude/skills/compliance-review/*) ! grep -qxF skill "$WORK/compliance-keep" ;;
    .claude/agents/compliance-*.md) ! grep -qxF "${1#.claude/agents/}" "$WORK/compliance-keep" ;;
    *) return 1 ;;
  esac
}
# Former id of a managed block, for migration (empty if none).
legacy_id() { case "$1" in harness) printf cadre ;; esac; }
is_workflow() { case "$1" in .github/workflows/*) return 0 ;; *) return 1 ;; esac; }

# A file is vendored executable when its source is (file mode) or starts with a shebang (#223): the mode is lost in a
# source that is not a git clone (archive, core.fileMode false), the shebang is not. LC_ALL=C: bytes, not text.
wants_exec() {
  [ -x "$1" ] || [ "$(LC_ALL=C head -c 2 "$1" 2>/dev/null | LC_ALL=C tr -d '\000')" = '#!' ]
}

# With core.fileMode=false (Windows default, some Git GUIs), `chmod` never reaches git's index: `git add` records 100644
# and pre-commit's check-shebang-scripts-are-executable reads the index (#258). The sync then records the bit there.
# INDEX_PREFIX: the target's path in the repository (--cacheinfo paths are relative to its root, not to the target).
INDEX_EXEC=0 INDEX_PREFIX=""
if [ "$(git -C "$TARGET" rev-parse --is-inside-work-tree 2>/dev/null)" = true ] \
  && [ "$(git -C "$TARGET" config --bool core.fileMode 2>/dev/null)" = false ]; then
  INDEX_EXEC=1
  INDEX_PREFIX="$(git -C "$TARGET" rev-parse --show-prefix 2>/dev/null)" || INDEX_PREFIX=""
fi

# Executable script $1 (relative to the target) in the index of a core.fileMode=false clone. $2 = 1 if put() just
# created the file, $3 = 1 if put() already reported a change for it.
# - one stage-0 entry, mode 100644, no skip-worktree nor intent-to-add flag: a change (--check reports it); the sync
#   records 100755 for the blob the index already holds, so no content is staged;
# - no entry and created by this run: `git add --chmod=+x` stages that file only (no other way to give it an index
#   mode), unless .gitignore ignores it;
# - unmerged (stages 1-3): left alone, said; skip-worktree, assume-unchanged or intent-to-add (rewriting would drop the
#   flag), another mode (symlink, submodule), or untracked but not created by this run: left alone.
# A git command that fails (a locked index) is a conflict (exit 3), never git's own exit code.
index_exec() {
  local rel="$1" created="$2" reported="$3" entries err
  [ "$INDEX_EXEC" = 1 ] || return 0
  entries="$(git -C "$TARGET" ls-files -s -- "$rel" 2>/dev/null)" || entries=""
  if [ -z "$entries" ]; then
    if [ "$created" = 1 ] && [ "$MODE" = apply ] && ! git -C "$TARGET" check-ignore -q -- "$rel" 2>/dev/null; then
      err="$(git -C "$TARGET" add --chmod=+x -- "$rel" 2>&1)" \
        || conflict "$rel" "executable bit not recorded in the git index: $(printf '%s\n' "$err" | head -1); once the index is writable, run in the target: git add --chmod=+x -- \"$rel\""
    fi
    return 0
  fi
  # `ls-files -s`: "<mode> <blob> <stage>\t<path>", one line per stage.
  if [ "$(printf '%s\n' "$entries" | wc -l | tr -d ' ')" != 1 ] || [ "$(printf '%s\n' "$entries" | cut -f1 | cut -d' ' -f3)" != 0 ]; then
    say "·" "$rel: unmerged in the git index, executable bit left to the merge"
    return 0
  fi
  case "$entries" in 100644\ *) ;; *) return 0 ;; esac
  # `ls-files -v`: H = plain entry (not S skip-worktree, h assume-unchanged...); diff-files A = intent-to-add.
  case "$(git -C "$TARGET" ls-files -v -- "$rel" 2>/dev/null)" in H\ *) ;; *) return 0 ;; esac
  [ -z "$(git -C "$TARGET" diff-files --name-only --diff-filter=A -- "$rel" 2>/dev/null)" ] || return 0
  if [ "$reported" = 0 ]; then
    CHANGES=$((CHANGES + 1))
    say "~" "$rel (executable bit in the git index)"
  fi
  [ "$MODE" = apply ] || return 0
  # Another git client may have staged the file since the first read: the write would put back the earlier blob.
  # Re-read just before it and leave a changed entry alone (git has no compare-and-swap on the index, so a window of
  # one command remains).
  if [ "$(git -C "$TARGET" ls-files -s -- "$rel" 2>/dev/null)" != "$entries" ]; then
    conflict "$rel" "index entry changed during the sync, executable bit not recorded; re-run the sync"
    return 0
  fi
  entries="${entries#100644 }"
  # The remedy keeps the staged blob: `update-index --chmod` and `git add --chmod` would stage the work tree content.
  err="$(git -C "$TARGET" update-index --cacheinfo "100755,${entries%% *},$INDEX_PREFIX$rel" 2>&1)" \
    || conflict "$rel" "executable bit not recorded in the git index: $(printf '%s\n' "$err" | head -1); once the index is writable, run: git update-index --cacheinfo \"100755,${entries%% *},$INDEX_PREFIX$rel\" (keeps the staged content)"
}

# Writes $2 (source or temporary file) to $1 (relative to the target) if it differs, executable when $2 asks for it
# (wants_exec). Same content but the bit missing: a change too, so --check reports it and the sync repairs it; same
# for the index mode under core.fileMode=false (index_exec).
put() {
  local rel="$1" content="$2" dest="$TARGET/$1" exec_bit=0 created=0
  if wants_exec "$content"; then exec_bit=1; fi
  if [ -f "$dest" ] && cmp -s "$content" "$dest"; then
    [ "$exec_bit" = 1 ] || return 0
    if [ -x "$dest" ]; then index_exec "$rel" 0 0; return 0; fi
    CHANGES=$((CHANGES + 1))
    say "~" "$rel (executable bit)"
    if [ "$MODE" = apply ]; then chmod a+x "$dest"; fi
    index_exec "$rel" 0 1
    return 0
  fi
  CHANGES=$((CHANGES + 1))
  if [ -f "$dest" ]; then say "~" "$rel"; else say "+" "$rel"; created=1; fi
  if [ "$MODE" = apply ]; then
    mkdir -p "$(dirname "$dest")"
    cp "$content" "$dest"
    if [ "$exec_bit" = 1 ]; then chmod a+x "$dest"; fi
  fi
  if [ "$exec_bit" = 1 ]; then index_exec "$rel" "$created" 1; fi
}

conflict() { CONFLICTS=$((CONFLICTS + 1)); say "!" "$1: $2"; }

# File owned by the harness (copy and tree modes).
copy_one() {
  local src="$1" rel="$2" dest="$TARGET/$2" new recorded current
  if [ "$SKIP_WF" = 1 ] && is_workflow "$rel"; then SKIPPED=$((SKIPPED + 1)); return 0; fi
  if is_excluded "$rel" || is_gated "$rel"; then return 0; fi
  new="$(sha "$src")"
  recorded="$(old_sha "$rel")"
  if [ -f "$dest" ] && ! cmp -s "$src" "$dest" && [ "$FORCE" = 0 ]; then
    current="$(sha "$dest")"
    if [ -z "$recorded" ]; then
      conflict "$rel" "already exists outside the harness (rename the project file, or --force)"
      return 0
    elif [ "$current" != "$recorded" ]; then
      conflict "$rel" "modified locally since the last sync (carry the change over to the harness, or --force)"
      printf 'file\t%s\t%s\n' "$recorded" "$rel" >>"$NEW"
      return 0
    fi
  fi
  put "$rel" "$src"
  printf 'file\t%s\t%s\n' "$new" "$rel" >>"$NEW"
}

do_tree() {
  local dir="$1" rel_dir="$2" file
  [ -d "$SRC/$dir" ] || die "manifest directory not found: $dir"
  (cd "$SRC/$dir" && find . -type f ! -name '.DS_Store' | sed 's#^\./##' | LC_ALL=C sort) >"$WORK/tree"
  while IFS= read -r file; do copy_one "$SRC/$dir/$file" "$rel_dir/$file"; done <"$WORK/tree"
}

# #359: the managed blocks name only the skills and docs that are there after this sync.
# True if $1 (relative to the target) is there after the sync, from $2 (its source): vendored, or excluded, gated or
# no longer shipped but kept (the project's own file, or a vendored one modified locally). Same answer under --check and
# --dry-run.
will_exist() {
  local rel="$1" recorded
  if [ -f "$2" ] && ! is_excluded "$rel" && ! is_gated "$rel"; then return 0; fi
  [ -f "$TARGET/$rel" ] || return 1
  recorded="$(old_sha "$rel")"
  [ -z "$recorded" ] || { [ "$FORCE" = 0 ] && [ "$(sha "$TARGET/$rel")" != "$recorded" ]; }
}
# A block template names a skill as `/name` and a doc as .harness/docs/NAME.md. Two marks make a name optional:
#   {{?text?}}    (not nested) dropped when a skill or doc named in text is absent;
#   {{LIST}}head: item, item.    at the start of a line: the items naming an absent one are dropped, and the line
#                 with them when none is left.
# shellcheck disable=SC2016 # literal backticks (Markdown), nothing to expand
REF_RE='\.harness/docs/[A-Za-z0-9._/-]+\.md|`/[a-z0-9-]+`'
render_block() {
  local tpl="$1" ref
  { grep -oE "$REF_RE" "$tpl" || true; } | tr -d '`' | LC_ALL=C sort -u | while IFS= read -r ref; do
    case "$ref" in
      /*) if will_exist ".claude/skills$ref/SKILL.md" "$SRC/plugins/harness/skills$ref/SKILL.md"; then echo "$ref"; fi ;;
      *) if will_exist "$ref" "$SRC/docs/${ref#.harness/docs/}"; then echo "$ref"; fi ;;
    esac
  done >"$WORK/present"
  sed -e "s/{{HARNESS_VERSION}}/$VERSION/g" "$tpl" | awk -v present="$WORK/present" '
    BEGIN { while ((getline r < present) > 0) there[r] = 1 }
    function kept(s,   r) {
      while (match(s, /\.harness\/docs\/[A-Za-z0-9._\/-]+\.md|`\/[a-z0-9-]+`/)) {
        r = substr(s, RSTART, RLENGTH); gsub(/`/, "", r)
        if (!(r in there)) return 0
        s = substr(s, RSTART + RLENGTH)
      }
      return 1
    }
    {
      line = $0; filled = (line != "")
      while ((i = index(line, "{{?")) && (j = index(line, "?}}")) > i) {
        seg = substr(line, i + 3, j - i - 3)
        line = substr(line, 1, i - 1) (kept(seg) ? seg : "") substr(line, j + 3)
      }
      if (index(line, "{{LIST}}") == 1) {
        line = substr(line, 9); p = index(line, ": ")
        head = substr(line, 1, p + 1); body = substr(line, p + 2); sub(/\.$/, "", body)
        n = split(body, item, ", "); out = ""
        for (k = 1; k <= n; k++) if (kept(item[k])) out = out (out == "" ? "" : ", ") item[k]
        line = (out == "" ? "" : head out ".")
      }
      if (filled && line == "") { dropped = 1; next }
      # Blank lines wait for the next text: none is doubled, or left at an end, where a line was dropped
      if (line == "") { if (!dropped || (blank == 0 && printed)) blank++; next }
      for (; blank > 0; blank--) print ""
      print line; printed = 1; dropped = 0
    }
    END { if (!dropped) for (; blank > 0; blank--) print "" }'
}

do_block() {
  local src="$1" rel="$2" id="$3" tpl="${4:-}" dest="$TARGET/$2" begin end base out nb ne legacy
  begin="<!-- harness:begin $id -->"
  end="<!-- harness:end $id -->"
  { printf '%s\n' "$begin"; render_block "$SRC/$src"; printf '%s\n' "$end"; } >"$WORK/block"
  base="$WORK/base" out="$WORK/out"
  if [ -f "$dest" ]; then cp "$dest" "$base"
  elif [ -n "$tpl" ] && [ "$SKIP_SEED" = 0 ]; then cp "$SRC/$tpl" "$base"
  else : >"$base"; fi
  # Migration: the block id `harness` was `cadre`. Rewrite the two former marker lines, then update as usual.
  legacy="$(legacy_id "$id")"
  if [ -n "$legacy" ] && ! grep -qFx -e "$begin" -e "$end" "$base"; then
    sed -e "s|^<!-- harness:begin $legacy -->\$|$begin|" -e "s|^<!-- harness:end $legacy -->\$|$end|" "$base" >"$WORK/migrated"
    cp "$WORK/migrated" "$base"
  fi
  nb="$(grep -cFx -- "$begin" "$base" || true)"
  ne="$(grep -cFx -- "$end" "$base" || true)"
  if [ "$nb" = 1 ] && [ "$ne" = 1 ]; then
    awk -v b="$begin" -v e="$end" -v f="$WORK/block" '
      $0 == b { while ((getline line < f) > 0) print line; inside = 1; next }
      $0 == e && inside { inside = 0; next }
      !inside { print }' "$base" >"$out"
  elif [ "$nb" = 0 ] && [ "$ne" = 0 ]; then
    if [ -s "$base" ]; then { cat "$base"; printf '\n'; cat "$WORK/block"; } >"$out"; else cp "$WORK/block" "$out"; fi
  else
    conflict "$rel" "inconsistent \"harness:begin/end $id\" markers ($nb begin, $ne end): fix by hand"
    return 0
  fi
  put "$rel" "$out"
}

do_seed() {
  local src="$1" rel="$2"
  if [ "$SKIP_SEED" = 1 ] || [ -e "$TARGET/$rel" ]; then return 0; fi
  src="$SRC/$src"
  # #312: the template carries the model A flow; on model B (one integration branch) it would refuse every PR to it.
  if [ "$rel" = .github/workflows/harness-pr.yml ] && [ "$BRANCH_MODEL" = B ]; then
    sed -E 's|^([[:space:]]*flow:)[[:space:]]*"[^"]*"|\1 ""|' "$src" >"$WORK/seed"
    src="$WORK/seed"
  fi
  put "$rel" "$src"
}

do_jsonmerge() {
  local src="$1" rel="$2" dest="$TARGET/$2"
  if ! command -v python3 >/dev/null 2>&1; then
    conflict "$rel" "python3 missing: merge $src by hand"
    return 0
  fi
  python3 - "$SRC/$src" "$dest" "$WORK/merged" <<'PY' || { conflict "$rel" "unreadable JSON, cannot merge"; return 0; }
import json, os, sys
fragment_path, dest_path, out_path = sys.argv[1:4]
with open(fragment_path, encoding="utf-8") as f:
    fragment = json.load(f)
original_text = None
if os.path.exists(dest_path):
    with open(dest_path, encoding="utf-8") as f:
        original_text = f.read()
current = json.loads(original_text) if original_text and original_text.strip() else {}

def merge(base, extra):
    """Add to base what is missing; never change a value that is already there."""
    if isinstance(base, dict) and isinstance(extra, dict):
        out = dict(base)
        for key, value in extra.items():
            out[key] = merge(base[key], value) if key in base else value
        return out
    if isinstance(base, list) and isinstance(extra, list):
        return base + [item for item in extra if item not in base]
    return base

merged = merge(current, fragment)
with open(out_path, "w", encoding="utf-8") as f:
    if original_text is not None and merged == current:
        f.write(original_text)  # nothing new: keep the project's formatting
    else:
        f.write(json.dumps(merged, indent=2, ensure_ascii=False) + "\n")
PY
  put "$rel" "$WORK/merged"
}

do_refbump() {
  local rel="$1" dest="$TARGET/$1" repo_re pin
  [ -f "$dest" ] || return 0
  repo_re="$(printf '%s' "$HARNESS_REPO" | sed 's/[.]/\\./g')"
  # Pinned by SHA (tag as a comment), like any action (zizmor: unpinned-uses); by tag if the commit is unknown.
  case "$COMMIT" in
    [0-9a-f]*) if [ "${#COMMIT}" = 40 ]; then pin="$COMMIT # v${VERSION}"; else pin="v${VERSION}"; fi ;;
    *) pin="v${VERSION}" ;;
  esac
  sed -E "s|(${repo_re}/\\.github/workflows/[A-Za-z0-9._-]+)@[A-Za-z0-9._/-]+( # v[0-9A-Za-z.-]+)?|\\1@${pin}|g" "$dest" >"$WORK/bumped"
  put "$rel" "$WORK/bumped"
}

# Integration branch vs default branch. GitHub runs issues, issue_comment, pull_request_target and schedule workflows
# from the default branch only. On a FIRST adoption (no lock yet) a mismatch stops the sync before anything is written,
# unless the relay (templates/.github/workflows/harness-relay.yml) is already on the default branch, or the project
# keeps two branches on purpose ("default_branch_check": false: then said once). Later syncs only warn.
# Default branch unknown (no origin/HEAD): says "could not check", never "OK", never blocks.
RELAY_REL=".github/workflows/harness-relay.yml"
SILENT_EVENTS="issues, issue_comment, pull_request_target and schedule"
# shellcheck disable=SC2016 # backticks are text
SILENT_JOBS='issue hygiene and claims (`issue` job of harness.yml, the label reconcile), the daily dashboard (`flow`), the weekly settings, security and doc audit jobs, and any project workflow on those events'
DB_INTEG="" DB_CHECK=true DB_DEFAULT=""
if [ -f "$TARGET/.harness/config.json" ]; then
  DB_STATE="$(python3 -c '
import json, sys
c = json.load(open(sys.argv[1], encoding="utf-8"))
if isinstance(c, dict) and isinstance(c.get("integration_branch"), str):
    print(c["integration_branch"])
    print("false" if c.get("default_branch_check") is False else "true")
' "$TARGET/.harness/config.json" 2>/dev/null)" || DB_STATE=""
  DB_INTEG="$(printf '%s\n' "$DB_STATE" | sed -n 1p)"
  DB_CHECK="$(printf '%s\n' "$DB_STATE" | sed -n 2p)"
fi
DB_DEFAULT="$(git -C "$TARGET" symbolic-ref -q refs/remotes/origin/HEAD 2>/dev/null)" || DB_DEFAULT=""
DB_DEFAULT="${DB_DEFAULT#refs/remotes/origin/}"
relay_on_default() { git -C "$TARGET" cat-file -e "refs/remotes/origin/$DB_DEFAULT:$RELAY_REL" 2>/dev/null; }
branches_differ() { [ -n "$DB_INTEG" ] && [ -n "$DB_DEFAULT" ] && [ "$DB_DEFAULT" != "$DB_INTEG" ]; }
FIRST_ADOPTION=0
[ -f "$TARGET/$LOCK_REL" ] || FIRST_ADOPTION=1

if [ "$FIRST_ADOPTION" = 1 ] && [ "$DB_CHECK" != false ] && branches_differ && ! relay_on_default; then
  # shellcheck disable=SC2016 # backticks are text
  {
    printf '🔴 Adoption stopped, nothing written: integration branch "%s" is not the default branch "%s".\n' "$DB_INTEG" "$DB_DEFAULT"
    printf '   GitHub runs %s workflows from the default branch only, so these would never run: %s.\n' "$SILENT_EVENTS" "$SILENT_JOBS"
    printf '   Two ways out, then run the sync again (docs/ADOPTION.md, "Integration branch that is not the default branch"):\n'
    printf '   1. make "%s" the default branch (Settings > General > Default branch), then `git remote set-head origin -a`;\n' "$DB_INTEG"
    printf '   2. or install the relay: copy templates/.github/workflows/harness-relay.yml of the harness (%s) to %s on\n' "v$VERSION" "$RELAY_REL"
    printf '      "%s" by a PR to that branch, with INTEGRATION_BRANCH: %s, then `git fetch origin`.\n' "$DB_DEFAULT" "$DB_INTEG"
    printf '   Two branches kept on purpose, labels kept by hand: "default_branch_check": false in .harness/config.json.\n'
  } >&2
  exit 4
fi

default_branch_alert() {
  [ -n "$DB_INTEG" ] || return 0
  if [ "$DB_CHECK" = false ]; then
    if [ "$FIRST_ADOPTION" = 1 ] && branches_differ && ! relay_on_default; then
      printf '🟠 Two branches kept on purpose ("default_branch_check": false): integration branch "%s" is not the default branch "%s", so these will not run: %s (%s events). Keep the labels by hand; this is said once.\n' \
        "$DB_INTEG" "$DB_DEFAULT" "$SILENT_JOBS" "$SILENT_EVENTS"
    fi
    return 0
  fi
  if [ -z "$DB_DEFAULT" ]; then
    echo "🟠 Could not check whether the integration branch \"$DB_INTEG\" is the repository's default branch (no origin/HEAD: run \`git remote set-head origin -a\`)."
  elif [ "$DB_DEFAULT" != "$DB_INTEG" ] && relay_on_default; then
    echo "🟢 Integration branch \"$DB_INTEG\" is not the default branch \"$DB_DEFAULT\"; $RELAY_REL on \"$DB_DEFAULT\" relays the issue and schedule jobs (keep its references in step with harness.yml)."
  elif [ "$DB_DEFAULT" != "$DB_INTEG" ]; then
    echo "🟠 Integration branch \"$DB_INTEG\" is not the default branch \"$DB_DEFAULT\": GitHub runs $SILENT_EVENTS workflows from the default branch only, so label hygiene, claims, the dashboard and the weekly jobs stay silent (fix: make it the default branch, or install the relay $RELAY_REL on \"$DB_DEFAULT\", docs/ADOPTION.md; to silence: \"default_branch_check\": false in .harness/config.json)."
  fi
  return 0
}

# #312: a `flow` of the PR hygiene job that contradicts branch_model, in harness-pr.yml or in a pre-1.1.0 harness.yml.
# Both are project files the sync never rewrites, so it says so, on stdout and without a backtick: the weekly sync PR
# body carries this log. Informational: the exit code does not change.
flow_report() {
  case "$BRANCH_MODEL" in
    A|B) ;;
    '') return 0 ;;
    *) printf '🟠 branch_model of .harness/config.json is neither A nor B: the flow of the pr job is not checked, and a new harness-pr.yml is seeded with the model A flow (#331).\n'; return 0 ;;
  esac
  python3 - "$TARGET" "$BRANCH_MODEL" >"$WORK/flow" <<'PY' || return 0
import re, sys
root, model = sys.argv[1:3]
for rel in (".github/workflows/harness-pr.yml", ".github/workflows/harness.yml"):
    try:
        with open(f"{root}/{rel}", encoding="utf-8") as f:
            text = "\n".join(line for line in f.read().splitlines() if not line.lstrip().startswith("#"))
    except (OSError, UnicodeError):
        continue
    jobs = re.search(r"^jobs:[^\n]*\n\s*?^([ \t]+)", text, re.M)
    if not jobs:
        continue
    for block in re.split(rf"\n(?={jobs.group(1)}\S)", text[jobs.start():]):
        if "/.github/workflows/pr-hygiene.yml@" not in block or re.search(r"""\{[^}\n]*\bflow["']?:""", block):
            continue
        m = re.search(r"""^([ \t]+)["']?flow["']?:[ \t]*(.*)$""", block, re.M)
        value = re.sub(r"(^|\s+)#.*$", "", m.group(2)).strip() if m else ""
        if m and re.fullmatch(r"[>|][-+0-9]*", value):   # a block scalar: the deeper-indented lines that follow
            rest = []
            for line in block[m.end():].split("\n")[1:]:
                if line.strip() and len(line) - len(line.lstrip()) <= len(m.group(1)):
                    break
                rest.append(line.strip())
            value = " ".join(rest).strip()
        if model == "B" and re.search(r"(?<![\w/-])(beta:develop|master:beta)(?![\w/-])", value):
            print(f"B {rel}")
        elif model == "A" and value in ("", '""', "''"):
            print(f"A {rel}")
PY
  local model rel
  while read -r model rel; do
    ! is_excluded "$rel" || continue
    case "$model" in
      B) printf '🟠 %s: the flow of the pr job contradicts branch_model B of .harness/config.json: it carries the model A pairs, so a PR to master or main is refused as forbidden flow. Set flow: "" in that file, on the integration branch (#312).\n' "$rel" ;;
      A) printf '🟠 %s: the flow of the pr job contradicts branch_model A of .harness/config.json: it is empty, so nothing guards beta and master. Restore the flow of templates/.github/workflows/harness-pr.yml of the harness, or set branch_model to B if the project has one integration branch (#312).\n' "$rel" ;;
    esac
  done <"$WORK/flow"
}

# #233: harness-pr.yml is a project file the sync never rewrites, so a `gate` job without the review trigger is named,
# or one that has the trigger while the condition of its jobs, which lists the events, leaves reviews out.
# Informational, like flow_report: on stdout, without a backtick, the exit code does not change.
review_trigger_report() {
  local rel=.github/workflows/harness-pr.yml
  [ -f "$TARGET/$rel" ] && ! is_excluded "$rel" || return 0
  grep -Eq '^[[:space:]]+uses:[[:space:]].*/\.github/workflows/merge-gate\.yml@' "$TARGET/$rel" || return 0
  if grep -Eq "^[^#']*pull_request_review([^_[:alnum:]]|\$)" "$TARGET/$rel" \
    && { grep -Eq "^[^#]*'pull_request_review'" "$TARGET/$rel" || ! grep -Eq "^[^#]*'issue_comment'" "$TARGET/$rel"; }; then
    return 0
  fi
  printf '🟠 %s: its gate job is not run on a PR review, so a verdict posted as a review leaves the merge-gate status as it was. Add the pull_request_review trigger and the matching condition of the gate job: templates/.github/workflows/harness-pr.yml of the harness, or the CHANGELOG entry for #233.\n' "$rel"
}

# How far the project is behind this harness clone (#68), from the version and commit the lock recorded. Offline: only
# the clone's own history is read, never a fetch. Says "could not compare" whenever it cannot count, never a guess.
gap_report() {
  local base head n what lead
  [ -f "$TARGET/$LOCK_REL" ] || return 0
  base="${LOCK_COMMIT%-modified}"
  head="${COMMIT%-modified}"
  lead="vendored ${LOCK_VERSION:-?} (${base:0:12})"
  if [ -z "$base" ] || [ "$base" = unknown ]; then
    echo "🟠 vendored ${LOCK_VERSION:-?} (commit unknown) · harness now $VERSION: could not compare."
  elif [ "$head" = unknown ]; then
    echo "🟠 $lead · harness now $VERSION: could not compare (the harness source is not a git clone)."
  elif ! git -C "$SRC" cat-file -e "$base^{commit}" 2>/dev/null; then
    echo "🟠 $lead · harness now $VERSION (${head:0:12}): could not compare (this harness clone does not hold that commit: shallow or other history)."
  elif [ "$base" = "$head" ]; then
    echo "🟢 $lead · harness now $VERSION, same commit."
  else
    n="$(git -C "$SRC" rev-list --count "$base..$head" 2>/dev/null)" || n=""
    case "$n" in
      ''|*[!0-9]*) echo "🟠 $lead · harness now $VERSION (${head:0:12}): could not compare." ;;
      0) echo "🟠 $lead · harness now $VERSION (${head:0:12}): this clone is not ahead of the vendored commit, could not compare." ;;
      *) what="commits"; [ "$n" = 1 ] && what="commit"
         echo "🟠 $lead · harness now $VERSION, $n $what ahead, see CHANGELOG Actions." ;;
    esac
  fi
}

printf 'Belayline %s (%s) → %s [%s]\n' "$VERSION" "${COMMIT:0:12}" "$TARGET" "$MODE"
while read -r kind src rel id tpl; do
  case "$kind" in ''|'#'*) continue ;; esac
  if [ "$kind" != tree ] && is_excluded "$rel"; then continue; fi
  if [ "$SKIP_WF" = 1 ] && [ "$kind" != tree ] && is_workflow "$rel"; then SKIPPED=$((SKIPPED + 1)); continue; fi
  case "$kind" in
    copy) [ -f "$SRC/$src" ] || die "manifest file not found: $src"; copy_one "$SRC/$src" "$rel" ;;
    tree) do_tree "$src" "$rel" ;;
    block) do_block "$src" "$rel" "${id:?block without ID: $rel}" "${tpl:-}" ;;
    seed) do_seed "$src" "$rel" ;;
    jsonmerge) do_jsonmerge "$src" "$rel" ;;
    refbump) do_refbump "$rel" ;;
    *) die "unknown mode in harness.manifest: $kind" ;;
  esac
done <"$SRC/harness.manifest"

# Claude Code's local settings file stays out of git (#113). Claude Code writes approved commands there ("Yes, and don't
# ask again"), secrets included, and only adds it to the person's GLOBAL git excludes (code.claude.com/docs/en/settings,
# "Keep personal settings out of a repository"), so another machine can still commit it. The project's .gitignore gets
# the pattern Claude Code itself uses: created if missing, appended once at the end otherwise; the project's lines are
# never reordered or removed. A tracked file or a `!` line is the project's choice: reported, nothing changed.
GITIGNORE_ENTRY='**/.claude/settings.local.json'
GITIGNORE_NOTE=""
ensure_gitignore() {
  local dest="$TARGET/.gitignore" tracked
  is_excluded ".gitignore" && return 0
  tracked="$(git -C "$TARGET" ls-files -- '.claude/settings.local.json' '*/.claude/settings.local.json' 2>/dev/null | tr '\n' ' ')" || tracked=""
  if [ -n "$tracked" ]; then
    GITIGNORE_NOTE="🟠 ${tracked% }: tracked by git (Claude Code's local settings: approved commands, possibly with a secret). Left as it is; if not on purpose, revoke any secret it holds, \`git rm --cached\` it, and the next sync adds $GITIGNORE_ENTRY to .gitignore."
    return 0
  fi
  if [ -f "$dest" ] && grep -qE '^!(\*\*/|/)?\.claude/settings\.local\.json[[:space:]]*$' "$dest"; then
    GITIGNORE_NOTE="🟠 .gitignore un-ignores .claude/settings.local.json (a \`!\` line): left as it is. That file can hold secrets from approved commands."
    return 0
  fi
  if [ -f "$dest" ] && grep -qE '^(\*\*/|/)?\.claude/settings\.local\.json[[:space:]]*$' "$dest"; then return 0; fi
  if [ -s "$dest" ]; then
    cp "$dest" "$WORK/gitignore"
    [ -z "$(tail -c 1 "$dest")" ] || printf '\n' >>"$WORK/gitignore"
  else
    : >"$WORK/gitignore"
  fi
  printf '%s\n' "$GITIGNORE_ENTRY" >>"$WORK/gitignore"
  put ".gitignore" "$WORK/gitignore"
}
ensure_gitignore

# Harness files removed since the last sync: deleted if they were not modified.
while IFS="$(printf '\t')" read -r _ recorded rel; do
  [ -n "$rel" ] || continue
  if awk -F'\t' -v p="$rel" '$3 == p { found = 1 } END { exit !found }' "$NEW"; then continue; fi
  if [ "$SKIP_WF" = 1 ] && is_workflow "$rel"; then printf 'file\t%s\t%s\n' "$recorded" "$rel" >>"$NEW"; continue; fi
  [ -f "$TARGET/$rel" ] || continue
  if [ "$(sha "$TARGET/$rel")" = "$recorded" ] || [ "$FORCE" = 1 ]; then
    CHANGES=$((CHANGES + 1)); say "-" "$rel"
    if [ "$MODE" = apply ]; then rm -f "$TARGET/$rel"; rmdir -p "$(dirname "$TARGET/$rel")" 2>/dev/null || true; fi
  elif is_gated "$rel"; then
    conflict "$rel" "compliance not enabled in .harness/config.json but modified locally: kept as a project file, enable it or delete it"
  else
    conflict "$rel" "removed from the harness but modified locally: kept, delete it or take it over by hand"
  fi
done <"$OLD"

printf '%s\n' "$VERSION" >"$WORK/version"
put ".harness/VERSION" "$WORK/version"
{
  printf '# Belayline lock: written by scripts/harness-sync.sh, do not edit by hand.\n'
  printf 'version\t%s\nrepo\t%s\ncommit\t%s\n' "$VERSION" "$HARNESS_REPO" "$COMMIT"
  LC_ALL=C sort -t "$(printf '\t')" -k3,3 "$NEW"
} >"$WORK/lock"
put "$LOCK_REL" "$WORK/lock"

default_branch_alert
# #313: harness-pr.yml is a seeded file, and this run creates no seeded file (--skip-seed), so say it is missing.
# Said here, on stdout, and not only in the harness-sync.yml of this release: the weekly sync of an adopter still on
# an older harness-sync.yml runs THIS script and pastes its log into the PR body, so that adopter is warned too.
if [ "$SKIP_SEED" = 1 ] && [ -f "$TARGET/.github/workflows/harness.yml" ] \
  && [ ! -f "$TARGET/.github/workflows/harness-pr.yml" ] && ! is_excluded ".github/workflows/harness-pr.yml"; then
  printf '🟠 .github/workflows/harness-pr.yml is missing: 1.1.0 moved the pr, gate and steward jobs into that seeded workflow (#313). No automatic sync creates it. Copy templates/.github/workflows/harness-pr.yml from the harness, then run harness-sync.sh --skip-seed, which pins its references, or run harness-sync.sh yourself without --skip-seed; cut your own harness.yml down in the same PR. See the CHANGELOG entry for #313.\n'
fi
flow_report
review_trigger_report
[ -z "$GITIGNORE_NOTE" ] || printf '%s\n' "$GITIGNORE_NOTE"
[ "$MODE" != check ] || gap_report
[ "$SKIPPED" = 0 ] || printf '  (%s entry(ies) under .github/workflows/ skipped: --skip-workflows)\n' "$SKIPPED"
if [ "$CONFLICTS" -gt 0 ]; then
  printf '🟠 %s conflict(s), affected files left as they are; %s change(s).\n' "$CONFLICTS" "$CHANGES"
  exit 3
fi
if [ "$CHANGES" = 0 ]; then printf '🟢 Up to date (%s).\n' "$VERSION"; exit 0; fi
case "$MODE" in
  check) printf '🔴 Drift: %s change(s) to sync.\n' "$CHANGES"; exit 1 ;;
  dry-run) printf '%s change(s) to apply.\n' "$CHANGES" ;;
  *) printf '🟢 %s change(s) applied. Review "git diff", then commit.\n' "$CHANGES" ;;
esac
