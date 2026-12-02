#!/usr/bin/env python3
"""Swift code the Linux CI builds does not use a Foundation API that Linux lacks (LESSONS L64, #130; standard library only).

swift-corelibs-foundation, the Foundation of Linux, lacks or only stubs some APIs of Apple's Foundation: a build that
uses one fails on Linux, or fails at run time. This check greps the Swift files of the targets the Linux CI builds for
the APIs the project lists. It ships NO list of its own: a list nobody can source is a guess, so each entry carries
the `source` it comes from (swift-corelibs-foundation documentation or status pages, a failing Linux build, an issue),
read by the project on the day it writes the entry. No list: nothing checked, the lesson stays a judgment row.
Settings, `.harness/config.json` › `swift_linux_apis` (every key optional; no `paths` or no `apis` = nothing checked):
  `paths`: ["Sources/Engine", …] folders (every `.swift` file below) or files, from the root: the code the Linux CI builds;
  `apis`: [{"name": "<shown>", "pattern": "<regex searched in the code>", "source": "<where you read it, required>"}];
  `ignore`: [{"path": "<glob from the root>", "reason": "<why, required>"}] for a file the Linux build never sees
  (listed as accepted in the output, never silent); `enabled`: false switches the check off.
Not read, so never a finding: comments, string literals, and code in a conditional block Linux does not build
(`#if os(macOS)` / `os(iOS)` / `canImport(Darwin)` / `canImport(UIKit)` / `!os(Linux)`, an `||` of those, and the `#else`
of `#if os(Linux)`). A condition it cannot classify is read as built. A grep is text: a name used for another type
matches too, give a precise pattern, or ignore the file with a reason.
Usage: swift-linux-apis.py [--root <repository>] [--config <file>]
Exit codes: 0 no finding (or nothing checked); 1 a finding; 2 could not check (missing root, path, unreadable file,
missing or invalid settings; never reported as OK).
"""
import argparse
import fnmatch
import json
import pathlib
import re
import sys

DEFAULT_CONFIG = ".harness/config.json"
SECTION = "swift_linux_apis"
SKIP_DIRS = {".build", "DerivedData", ".git", "Pods", "node_modules"}
APPLE_ONLY = re.compile(r"^(?:os\((?:macOS|iOS|tvOS|watchOS|visionOS)\)|canImport\((?:Darwin|UIKit|AppKit|SwiftUI)\)"
                        r"|!\s*os\(Linux\))$")
DIRECTIVE = re.compile(r"^\s*#(if|elseif|else|endif)\b(.*)$")


def code_lines(text):
    """The lines with comments and string contents blanked (line numbers kept)."""
    out, line, i, n = [], [], 0, len(text)
    depth, in_string, triple = 0, False, False
    while i < n:
        c, nxt = text[i], text[i + 1:i + 2]
        if c == "\n":
            out.append("".join(line))
            line = []
            if in_string and not triple:
                in_string = False  # an unterminated one-line string ends with the line
            i += 1
        elif depth:
            if c == "/" and nxt == "*":
                depth += 1
                i += 2
            elif c == "*" and nxt == "/":
                depth -= 1
                i += 2
            else:
                i += 1
            line.append(" ")
        elif in_string:
            if c == "\\":
                i += 2 if nxt != "\n" else 1
            elif triple and text.startswith('"""', i):
                in_string, triple = False, False
                i += 3
            elif not triple and c == '"':
                in_string = False
                i += 1
            else:
                i += 1
            line.append(" ")
        elif c == "/" and nxt == "/":
            while i < n and text[i] != "\n":
                i += 1
        elif c == "/" and nxt == "*":
            depth = 1
            i += 2
            line.append(" ")
        elif text.startswith('"""', i):
            in_string, triple = True, True
            i += 3
            line.append(" ")
        elif c == '"':
            in_string = True
            i += 1
            line.append(" ")
        else:
            line.append(c)
            i += 1
    out.append("".join(line))
    return out


def classify(condition):
    """`non` (Linux does not build it), `lin` (only Linux builds it) or `other` (read as built)."""
    condition = condition.strip().strip("()").strip() if condition.strip().startswith("(") else condition.strip()
    if re.fullmatch(r"os\(Linux\)", condition):
        return "lin"
    terms = [t.strip().strip("()").strip() if t.strip().startswith("(") else t.strip() for t in condition.split("||")]
    if all(APPLE_ONLY.match(t) for t in terms):
        return "non"
    if "||" not in condition and any(APPLE_ONLY.match(t.strip()) for t in condition.split("&&")):
        return "non"
    return "other"


def built_lines(lines):
    """[(number, code)] of the lines Linux builds: those outside an Apple-only `#if` branch."""
    stack, result = [], []  # stack: [first class, branch is built]
    for number, line in enumerate(lines, 1):
        m = DIRECTIVE.match(line)
        if m:
            kind, rest = m.groups()
            if kind == "if":
                cls = classify(rest)
                stack.append([cls, cls != "non"])
            elif kind == "elseif" and stack:
                stack[-1][1] = classify(rest) != "non"
            elif kind == "else" and stack:
                stack[-1][1] = stack[-1][0] != "lin"
            elif kind == "endif" and stack:
                stack.pop()
            continue
        if all(built for _, built in stack):
            result.append((number, line))
    return result


def load_settings(path):
    """(enabled, paths, apis, ignore) from the config, or ValueError."""
    if not path.is_file():
        return True, [], [], []
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path.name} unreadable: {exc}") from exc
    section = config.get(SECTION, {}) if isinstance(config, dict) else None
    if not isinstance(section, dict):
        raise ValueError(f"`{SECTION}` is not an object")
    enabled = section.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError(f"`{SECTION}.enabled` is not true or false")
    paths = section.get("paths", [])
    if not isinstance(paths, list) or not all(isinstance(p, str) and p.strip() for p in paths):
        raise ValueError(f"`{SECTION}.paths` is not a list of paths")
    apis, entries = [], section.get("apis", [])
    if not isinstance(entries, list):
        raise ValueError(f"`{SECTION}.apis` is not a list")
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("pattern"), str) or not entry["pattern"]:
            raise ValueError(f'`{SECTION}.apis` entry without a "pattern": {entry!r}')
        name = entry.get("name") if isinstance(entry.get("name"), str) and entry["name"].strip() else entry["pattern"]
        source = entry.get("source")
        if not isinstance(source, str) or not source.strip():
            raise ValueError(f"`{SECTION}.apis` '{name}' gives no source: say where you read that Linux lacks it")
        try:
            regex = re.compile(entry["pattern"])
        except re.error as exc:
            raise ValueError(f"`{SECTION}.apis` '{name}': not a valid regex ({exc})") from exc
        apis.append((name, regex, source.strip()))
    ignore, entries = [], section.get("ignore", [])
    if not isinstance(entries, list):
        raise ValueError(f"`{SECTION}.ignore` is not a list")
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or not entry["path"].strip():
            raise ValueError(f'`{SECTION}.ignore` entry without a "path": {entry!r}')
        reason = entry.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"`{SECTION}.ignore` '{entry['path']}' gives no reason")
        ignore.append((entry["path"].strip(), reason.strip()))
    return enabled, [p.strip() for p in paths], apis, ignore


def swift_files(root, rel):
    target = root / rel
    if target.is_file():
        yield target
    else:
        for path in sorted(target.rglob("*.swift")):
            if path.is_file() and not any(part in SKIP_DIRS for part in path.relative_to(target).parts[:-1]):
                yield path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="repository root (default: current folder)")
    parser.add_argument("--config", help=f"settings file (default: {DEFAULT_CONFIG} under the root)")
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root)
    if not root.is_dir():
        print(f"could not check: the root {args.root} is not a folder")
        return 2
    config_path = pathlib.Path(args.config) if args.config else root / DEFAULT_CONFIG
    if args.config and not config_path.is_file():
        print(f"could not check: the settings file {args.config} does not exist")
        return 2
    try:
        enabled, paths, apis, ignore = load_settings(config_path)
    except ValueError as exc:
        print(f"could not check: {config_path.name} › {SECTION}: {exc}")
        return 2
    if not enabled:
        print(f"swift-linux-apis: nothing checked, switched off ({DEFAULT_CONFIG} › {SECTION}.enabled is false)")
        return 0
    if not paths or not apis:
        print(f"swift-linux-apis: nothing checked, no {'paths' if not paths else 'apis'} listed in "
              f"{DEFAULT_CONFIG} › {SECTION}")
        return 0
    missing = [p for p in paths if not (root / p).exists()]
    if missing:
        print(f"could not check: {', '.join(missing)} ({DEFAULT_CONFIG} › {SECTION}.paths) does not exist")
        return 2
    findings, accepted, unreadable, files_seen = [], [], [], 0
    seen = set()
    for rel_path in paths:
        for path in swift_files(root, rel_path):
            rel = path.relative_to(root).as_posix()
            if rel in seen:
                continue
            seen.add(rel)
            files_seen += 1
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeDecodeError) as exc:
                unreadable.append(f"could not check {rel}: {exc}")
                continue
            reason = next((why for glob, why in ignore if fnmatch.fnmatchcase(rel, glob)), None)
            for number, line in built_lines(code_lines(text)):
                for name, regex, source in apis:
                    if regex.search(line):
                        if reason is not None:
                            accepted.append(f"accepted: {rel}:{number}: {name} ({reason})")
                        else:
                            findings.append(f"{rel}:{number}: {name} is not available on Linux (source: {source}); "
                                            "use a Linux-safe form, guard it with #if, or list the file in ignore")
    for line in findings + unreadable + accepted:
        print(line)
    if findings:
        print(f"swift-linux-apis: {len(findings)} use(s) of an API the project lists as missing on Linux (LESSONS L64)")
        return 1
    if unreadable:
        print(f"swift-linux-apis: {len(unreadable)} file(s) could not be read: the check did not pass")
        return 2
    print(f"swift-linux-apis: OK, {files_seen} Swift file(s) free of the {len(apis)} listed API(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
