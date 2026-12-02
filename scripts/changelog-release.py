#!/usr/bin/env python3
"""Assemble the changelog fragments into CHANGELOG.md at release (issue #202; standard library only).

A PR never edits CHANGELOG.md: it adds one fragment, `changelog.d/<issue>-<slug>.md`, holding one bullet in the
CHANGELOG style (starts with `- **`, has its `**Action**` line). Parallel PRs then add different files and never
conflict on `## Unreleased`. `changelog.d/README.md` explains the format and is not a fragment.

Release (`changelog-release.py X.Y.Z [--date YYYY-MM-DD]`, date default today):
- inserts `## X.Y.Z — <date>` right under `## Unreleased`, which stays empty, and puts under it every fragment
  (highest leading issue number first, then by file name; files without a number last, by name), then the text
  that was already under `## Unreleased` (entries written in place before fragments existed are kept, not lost);
- deletes the fragments;
- sets `VERSION` and `plugins/harness/.claude-plugin/plugin.json` (when present) from `X.Y.Z-dev` to `X.Y.Z`.
Nothing is written when it refuses: no fragment, a malformed fragment, a malformed version or date, `## X.Y.Z`
already in CHANGELOG.md, no `## Unreleased`, or a `VERSION` that is not `X.Y.Z-dev` (or `X.Y.Z`).
`--check` only validates the fragments (exit 0 even with none).
Usage: changelog-release.py [--root <repository>] (X.Y.Z [--date YYYY-MM-DD] | --check)
Exit codes: 0 done; 1 refused (the reason is printed).
"""
import argparse
import datetime
import json
import pathlib
import re
import sys

FRAGMENTS = "changelog.d"
README = "README.md"
CHANGELOG = "CHANGELOG.md"
VERSION = "VERSION"
PLUGIN = "plugins/harness/.claude-plugin/plugin.json"
UNRELEASED = "## Unreleased"


def fragments(root):
    """The fragment files, in release order: highest leading issue number first, then name; unnumbered last."""
    folder = root / FRAGMENTS
    if not folder.is_dir():
        return []
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix == ".md" and p.name != README]

    def key(p):
        m = re.match(r"(\d+)", p.name)
        return (0, -int(m.group(1)), p.name) if m else (1, 0, p.name)
    return sorted(files, key=key)


def problems(files):
    out = []
    for p in files:
        text = p.read_text(encoding="utf-8").strip()
        if not text.startswith("- **"):
            out.append(f"{FRAGMENTS}/{p.name}: must be one bullet starting with `- **<title>**`")
        elif "**Action**" not in text:
            out.append(f"{FRAGMENTS}/{p.name}: no `**Action**` line (write `**Action**: none.` if nothing to do)")
        elif re.search(r"\n- ", text):
            out.append(f"{FRAGMENTS}/{p.name}: holds more than one bullet; one change per fragment")
        elif re.search(r"^#", text, re.M):
            out.append(f"{FRAGMENTS}/{p.name}: no heading in a fragment")
    return out


def refuse(message):
    print(f"changelog-release: refused: {message}", file=sys.stderr)
    return 1


def release(root, version, date):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        return refuse(f"version {version!r} is not X.Y.Z")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        return refuse(f"date {date!r} is not YYYY-MM-DD")
    files = fragments(root)
    if not files:
        return refuse(f"no fragment in {FRAGMENTS}/: nothing to release")
    bad = problems(files)
    if bad:
        return refuse("malformed fragments:\n  " + "\n  ".join(bad))
    log_path = root / CHANGELOG
    log = log_path.read_text(encoding="utf-8")
    if re.search(rf"^## {re.escape(version)}( |$)", log, re.M):
        return refuse(f"{CHANGELOG} already has a section {version}")
    lines = log.split("\n")
    try:
        at = lines.index(UNRELEASED)
    except ValueError:
        return refuse(f"{CHANGELOG} has no `{UNRELEASED}` line")
    end = next((i for i in range(at + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    version_path = root / VERSION
    plugin_path = root / PLUGIN
    new_version = plugin = None
    if version_path.exists():
        current = version_path.read_text(encoding="utf-8").strip()
        if current not in (f"{version}-dev", version):
            return refuse(f"{VERSION} is {current}, neither {version}-dev nor {version}")
        new_version = version + "\n"
        if plugin_path.exists():
            plugin = plugin_path.read_text(encoding="utf-8")
            if json.loads(plugin).get("version") not in (f"{version}-dev", version):
                return refuse(f"{PLUGIN} version is not {version}-dev")
            plugin = re.sub(r'("version"\s*:\s*")[^"]*(")', rf"\g<1>{version}\g<2>", plugin, count=1)

    entries = [p.read_text(encoding="utf-8").strip() for p in files]
    kept = "\n".join(lines[at + 1:end]).strip()
    if kept:
        entries.append(kept)
    section = [UNRELEASED, "", f"## {version} — {date}", "", "\n\n".join(entries), ""]
    log_path.write_text("\n".join(lines[:at] + section + lines[end:]), encoding="utf-8")
    for p in files:
        p.unlink()
    if new_version:
        version_path.write_text(new_version, encoding="utf-8")
    if plugin:
        plugin_path.write_text(plugin, encoding="utf-8")
    print(f"changelog-release: {len(files)} fragment(s) moved under `## {version} — {date}` in {CHANGELOG}"
          + (", kept the text already under Unreleased" if kept else "")
          + (f"; {VERSION}" if new_version else "") + (f" and {PLUGIN}" if plugin else "")
          + (f" set to {version}" if new_version else "") + ".")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("version", nargs="?", help="the version to release, X.Y.Z")
    parser.add_argument("--date", default=datetime.date.today().isoformat(), help="release date, YYYY-MM-DD")
    parser.add_argument("--root", default=".", help="repository root (default: current directory)")
    parser.add_argument("--check", action="store_true", help="only validate the fragments")
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root)
    if args.check:
        bad = problems(fragments(root))
        if bad:
            return refuse("malformed fragments:\n  " + "\n  ".join(bad))
        print(f"changelog-release: {len(fragments(root))} fragment(s), well formed.")
        return 0
    if not args.version:
        parser.error("give the version X.Y.Z, or --check")
    return release(root, args.version, args.date)


if __name__ == "__main__":
    sys.exit(main())
