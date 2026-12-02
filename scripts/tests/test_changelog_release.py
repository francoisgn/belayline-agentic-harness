"""Tests of scripts/changelog-release.py (issue #202): changelog fragments assembled into CHANGELOG.md at release.

A throwaway repository holds CHANGELOG.md, changelog.d/, VERSION and the plugin manifest; the script runs on it.
"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "changelog-release.py"

HEAD = "# Changelog\n\nFormat: one section per version.\n\n"
OLD = "## 0.7.0 — 2026-12-01\n\n- old entry\n  **Action**: none.\n"


def bullet(title):
    return f"- **{title}** (#1): text.\n  **Action**: none.\n"


class Release(unittest.TestCase):
    def setUp(self):
        self.repo = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo)
        (self.repo / "changelog.d").mkdir()
        (self.repo / "changelog.d" / "README.md").write_text("# Fragments\n\nHow to write one.\n", encoding="utf-8")
        (self.repo / "VERSION").write_text("0.8.0-dev\n", encoding="utf-8")
        manifest = self.repo / "plugins/harness/.claude-plugin/plugin.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text('{\n  "name": "harness",\n  "version": "0.8.0-dev",\n  "x": 1\n}\n', encoding="utf-8")
        self.write_changelog("")

    def write_changelog(self, unreleased):
        (self.repo / "CHANGELOG.md").write_text(HEAD + "## Unreleased\n\n" + unreleased + ("\n" if unreleased else "")
                                                + OLD, encoding="utf-8")

    def fragment(self, name, text):
        (self.repo / "changelog.d" / name).write_text(text, encoding="utf-8")

    def run_release(self, *args):
        done = subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.repo), *args],
                              capture_output=True, text=True, timeout=30, check=False)
        return done.returncode, done.stdout + done.stderr

    def changelog(self):
        return (self.repo / "CHANGELOG.md").read_text(encoding="utf-8")

    def test_fragments_move_under_a_new_section_and_are_deleted(self):
        self.fragment("12-b.md", bullet("B"))
        self.fragment("9-a.md", bullet("A"))
        code, out = self.run_release("0.8.0", "--date", "2026-12-03")
        self.assertEqual(code, 0, out)
        text = self.changelog()
        self.assertIn("## Unreleased\n\n## 0.8.0 — 2026-12-03\n\n", text)
        section = text.split("## 0.8.0 — 2026-12-03\n\n", 1)[1].split("## 0.7.0", 1)[0]
        self.assertEqual(section, bullet("B") + "\n" + bullet("A") + "\n")   # highest issue number first
        self.assertTrue(text.endswith(OLD))
        self.assertEqual(sorted(p.name for p in (self.repo / "changelog.d").iterdir()), ["README.md"])

    def test_order_is_stable_whatever_the_file_creation_order(self):
        names = ["202-z.md", "35-y.md", "202-a.md", "7-x.md", "notes.md"]
        for name in names:
            self.fragment(name, bullet(name))
        self.assertEqual(self.run_release("0.8.0", "--date", "2026-12-03")[0], 0)
        text = self.changelog()
        positions = [text.index(f"**{n}**") for n in ["202-a.md", "202-z.md", "35-y.md", "7-x.md", "notes.md"]]
        self.assertEqual(positions, sorted(positions))

    def test_existing_unreleased_text_is_kept_after_the_fragments(self):
        self.write_changelog(bullet("Written in place"))
        self.fragment("5-f.md", bullet("Fragment"))
        self.assertEqual(self.run_release("0.8.0", "--date", "2026-12-03")[0], 0)
        text = self.changelog()
        self.assertLess(text.index("**Fragment**"), text.index("**Written in place**"))
        self.assertLess(text.index("## 0.8.0"), text.index("**Fragment**"))
        self.assertLess(text.index("**Written in place**"), text.index("## 0.7.0"))
        self.assertIn("## Unreleased\n\n## 0.8.0", text)

    def test_version_files_lose_the_dev_mark(self):
        self.fragment("5-f.md", bullet("F"))
        self.assertEqual(self.run_release("0.8.0", "--date", "2026-12-03")[0], 0)
        self.assertEqual((self.repo / "VERSION").read_text(encoding="utf-8"), "0.8.0\n")
        raw = (self.repo / "plugins/harness/.claude-plugin/plugin.json").read_text(encoding="utf-8")
        self.assertEqual(json.loads(raw)["version"], "0.8.0")
        self.assertIn('  "x": 1\n', raw)   # formatting kept

    def test_refuses_with_no_fragment(self):
        before = self.changelog()
        code, out = self.run_release("0.8.0", "--date", "2026-12-03")
        self.assertNotEqual(code, 0)
        self.assertIn("no fragment", out)
        self.assertEqual(self.changelog(), before)
        self.assertEqual((self.repo / "VERSION").read_text(encoding="utf-8"), "0.8.0-dev\n")

    def test_refuses_a_malformed_fragment_and_changes_nothing(self):
        self.fragment("5-good.md", bullet("Good"))
        self.fragment("6-bad.md", "Just a sentence without bullet nor action.\n")
        before = self.changelog()
        code, out = self.run_release("0.8.0", "--date", "2026-12-03")
        self.assertNotEqual(code, 0)
        self.assertIn("6-bad.md", out)
        self.assertEqual(self.changelog(), before)
        self.assertTrue((self.repo / "changelog.d" / "5-good.md").exists())

    def test_refuses_a_version_already_released(self):
        self.fragment("5-f.md", bullet("F"))
        (self.repo / "VERSION").write_text("0.7.0-dev\n", encoding="utf-8")
        code, out = self.run_release("0.7.0", "--date", "2026-12-03")
        self.assertNotEqual(code, 0)
        self.assertIn("already", out)

    def test_refuses_a_version_that_is_not_the_dev_one(self):
        self.fragment("5-f.md", bullet("F"))
        code, out = self.run_release("0.9.0", "--date", "2026-12-03")
        self.assertNotEqual(code, 0)
        self.assertIn("VERSION", out)
        self.assertTrue((self.repo / "changelog.d" / "5-f.md").exists())

    def test_refuses_a_malformed_version_or_date(self):
        self.fragment("5-f.md", bullet("F"))
        self.assertNotEqual(self.run_release("0.8", "--date", "2026-12-03")[0], 0)
        self.assertNotEqual(self.run_release("0.8.0", "--date", "03/12/2026")[0], 0)

    def test_date_defaults_to_today(self):
        self.fragment("5-f.md", bullet("F"))
        import datetime
        self.assertEqual(self.run_release("0.8.0")[0], 0)
        self.assertIn(f"## 0.8.0 — {datetime.date.today().isoformat()}\n", self.changelog())

    def test_check_mode_validates_fragments_without_writing(self):
        self.fragment("5-f.md", bullet("F"))
        before = self.changelog()
        self.assertEqual(self.run_release("--check")[0], 0)
        self.assertEqual(self.changelog(), before)
        self.fragment("6-bad.md", "- **No action line**\n")
        code, out = self.run_release("--check")
        self.assertNotEqual(code, 0)
        self.assertIn("6-bad.md", out)


class RepositoryFragments(unittest.TestCase):
    def test_the_fragments_of_this_repository_are_well_formed(self):
        done = subprocess.run([sys.executable, str(SCRIPT), "--root", str(ROOT), "--check"],
                              capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
