"""Tests of scripts/swift-linux-apis.py: Swift code the Linux CI builds does not use a Foundation API Linux lacks (#130, L64).

The check ships no list of APIs: the project lists them in `.harness/config.json` › `swift_linux_apis` with a source for
each. Fixtures are synthetic text (no Swift toolchain here).
- no list, or `enabled: false`, or no `paths`: nothing checked, exit 0 (off by default);
- a listed pattern found in a Swift file under `paths` fails with file, line, name and source (exit 1);
- not read: comments, strings, code in `#if os(macOS)` / `canImport(Darwin)` / `!os(Linux)` / the `#else` of `os(Linux)`;
- an entry without a `pattern`, a `source` or a valid regex, a missing path, or an unreadable file: exit 2;
- `ignore` lists a file glob with a reason (no reason: refused).
"""
import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("swift_linux_apis", ROOT / "scripts" / "swift-linux-apis.py")
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)

API = {"name": "URL.cachesDirectory", "pattern": r"\bURL\.cachesDirectory\b",
       "source": "synthetic fixture source, read 2026-12-02"}
SWIFT = "import Foundation\nfunc dir() -> URL {\n    URL.cachesDirectory\n}\n"


def config(**extra):
    base = {"paths": ["Sources/Engine"], "apis": [API]}
    base.update(extra)
    return base


class Repo:
    def __init__(self, files=None, cfg=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        for name, text in (files if files is not None else {"Sources/Engine/A.swift": SWIFT}).items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        if cfg is not None:
            (self.root / ".harness").mkdir(exist_ok=True)
            (self.root / ".harness" / "config.json").write_text(
                cfg if isinstance(cfg, str) else json.dumps({"swift_linux_apis": cfg}))

    def run(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = sl.main(["--root", str(self.root)])
        self.tmp.cleanup()
        return code, out.getvalue()


def engine(text):
    return {"Sources/Engine/A.swift": text}


class OffByDefaultTests(unittest.TestCase):
    def test_no_config_checks_nothing(self):
        code, out = Repo().run()
        self.assertEqual(code, 0, out)
        self.assertIn("nothing checked", out)

    def test_no_api_listed_checks_nothing(self):
        code, out = Repo(cfg={"paths": ["Sources/Engine"]}).run()
        self.assertEqual(code, 0, out)
        self.assertIn("nothing checked", out)

    def test_no_paths_checks_nothing(self):
        code, out = Repo(cfg={"apis": [API]}).run()
        self.assertEqual(code, 0, out)
        self.assertIn("nothing checked", out)

    def test_switched_off(self):
        code, out = Repo(cfg=config(enabled=False)).run()
        self.assertEqual(code, 0, out)
        self.assertIn("switched off", out)


class FindingTests(unittest.TestCase):
    def test_listed_api_fails_with_file_line_name_and_source(self):
        code, out = Repo(cfg=config()).run()
        self.assertEqual(code, 1, out)
        self.assertIn("Sources/Engine/A.swift:3", out)
        self.assertIn("URL.cachesDirectory", out)
        self.assertIn("synthetic fixture source", out)

    def test_clean_code_passes(self):
        code, out = Repo(engine("import Foundation\nlet x = 1\n"), config()).run()
        self.assertEqual(code, 0, out)
        self.assertIn("OK", out)

    def test_only_listed_paths_are_scanned(self):
        files = {"Sources/App/B.swift": SWIFT, "Sources/Engine/A.swift": "let x = 1\n"}
        code, out = Repo(files, config()).run()
        self.assertEqual(code, 0, out)

    def test_nested_files_and_every_finding(self):
        files = {"Sources/Engine/x/Y.swift": SWIFT + "let c = URL.cachesDirectory\n", "Sources/Engine/Z.swift": SWIFT}
        code, out = Repo(files, config()).run()
        self.assertEqual(code, 1, out)
        self.assertIn("Y.swift:3", out)
        self.assertIn("Y.swift:5", out)
        self.assertIn("Z.swift:3", out)

    def test_a_path_may_be_a_file(self):
        code, out = Repo(engine(SWIFT), config(paths=["Sources/Engine/A.swift"])).run()
        self.assertEqual(code, 1, out)

    def test_two_apis_each_reported(self):
        second = {"name": "replaceItemAt", "pattern": r"\.replaceItemAt\(", "source": "synthetic"}
        code, out = Repo(engine("try fm.replaceItemAt(a, withItemAt: b)\nlet u = URL.cachesDirectory\n"),
                         config(apis=[API, second])).run()
        self.assertEqual(code, 1, out)
        self.assertIn("A.swift:1", out)
        self.assertIn("replaceItemAt", out)
        self.assertIn("A.swift:2", out)

    def test_ignore_lists_a_file_with_a_reason(self):
        cfg = config(ignore=[{"path": "Sources/Engine/A.swift", "reason": "Apple-only file, never in the Linux target"}])
        code, out = Repo(engine(SWIFT), cfg).run()
        self.assertEqual(code, 0, out)
        self.assertIn("accepted", out)
        self.assertIn("Apple-only file", out)


class NotReadTests(unittest.TestCase):
    def check(self, text):
        return Repo(engine(text), config()).run()

    def test_comments_and_strings_are_not_code(self):
        for text in ("// URL.cachesDirectory is missing on Linux\n", "/// use URL.cachesDirectory\n",
                     "/* URL.cachesDirectory\n   URL.cachesDirectory */\nlet x = 1\n",
                     'let s = "URL.cachesDirectory"\n', "let x = 1 // URL.cachesDirectory\n"):
            code, out = self.check(text)
            self.assertEqual(code, 0, f"{text!r}: {out}")

    def test_code_after_a_block_comment_is_read(self):
        code, out = self.check("/* note */ let u = URL.cachesDirectory\n")
        self.assertEqual(code, 1, out)

    def test_apple_only_blocks_are_skipped(self):
        for cond in ("os(macOS)", "os(iOS) || os(macOS)", "canImport(Darwin)", "!os(Linux)"):
            code, out = self.check(f"#if {cond}\nlet u = URL.cachesDirectory\n#endif\n")
            self.assertEqual(code, 0, f"{cond}: {out}")

    def test_else_of_a_linux_condition_is_apple_only(self):
        code, out = self.check("#if os(Linux)\nlet u = 1\n#else\nlet v = URL.cachesDirectory\n#endif\n")
        self.assertEqual(code, 0, out)

    def test_else_of_an_apple_condition_is_linux(self):
        code, out = self.check("#if canImport(Darwin)\nlet u = 1\n#else\nlet v = URL.cachesDirectory\n#endif\n")
        self.assertEqual(code, 1, out)
        self.assertIn("A.swift:4", out)

    def test_linux_blocks_and_unknown_conditions_are_read(self):
        for cond in ("os(Linux)", "DEBUG", "swift(>=6.0)", "os(macOS) || os(Linux)"):
            code, out = self.check(f"#if {cond}\nlet u = URL.cachesDirectory\n#endif\n")
            self.assertEqual(code, 1, f"{cond}: {out}")

    def test_nested_blocks_and_code_after_endif(self):
        text = "#if os(macOS)\n#if DEBUG\nlet a = URL.cachesDirectory\n#endif\nlet b = URL.cachesDirectory\n#endif\nlet c = URL.cachesDirectory\n"
        code, out = self.check(text)
        self.assertEqual(code, 1, out)
        self.assertIn("A.swift:7", out)
        self.assertNotIn("A.swift:3", out)
        self.assertNotIn("A.swift:5", out)


class SettingsTests(unittest.TestCase):
    def test_bad_settings_are_not_ok(self):
        for cfg in ('{"swift_linux_apis": []}', '{"swift_linux_apis": {"enabled": "no"}}', "not json",
                    json.dumps({"swift_linux_apis": config(paths="Sources")}),
                    json.dumps({"swift_linux_apis": config(apis=[{"name": "x", "source": "s"}])}),
                    json.dumps({"swift_linux_apis": config(apis=[{"name": "x", "pattern": "(", "source": "s"}])}),
                    json.dumps({"swift_linux_apis": config(apis=[{"name": "x", "pattern": "x"}])}),
                    json.dumps({"swift_linux_apis": config(apis=[{"name": "x", "pattern": "x", "source": " "}])}),
                    json.dumps({"swift_linux_apis": config(ignore=[{"path": "a.swift"}])})):
            code, out = Repo(cfg=cfg).run()
            self.assertEqual(code, 2, f"{cfg}: {out}")
            self.assertIn("could not check", out)

    def test_source_is_required_in_the_message(self):
        code, out = Repo(cfg=config(apis=[{"name": "x", "pattern": "x"}])).run()
        self.assertEqual(code, 2, out)
        self.assertIn("source", out)

    def test_missing_path_is_not_ok(self):
        code, out = Repo(cfg=config(paths=["Sources/Nope"])).run()
        self.assertEqual(code, 2, out)
        self.assertIn("Sources/Nope", out)

    def test_missing_root_is_not_ok(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = sl.main(["--root", "/nonexistent-root-for-test"])
        self.assertEqual(code, 2)

    def test_unreadable_file_is_not_ok(self):
        repo = Repo({}, config())
        (repo.root / "Sources" / "Engine").mkdir(parents=True)
        (repo.root / "Sources" / "Engine" / "A.swift").write_bytes(b"let x = \xff\xfe\n")
        code, out = repo.run()
        self.assertEqual(code, 2, out)
        self.assertIn("A.swift", out)


if __name__ == "__main__":
    unittest.main()
