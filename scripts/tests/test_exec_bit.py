"""Tests of the executable bit (issue #223): a tracked file that starts with `#!` is mode 100755 in git.

A project that vendors a script with a shebang and without the bit fails the standard pre-commit hook
`check-shebang-scripts-are-executable` right after a sync, and cannot run the script as `./script.py`. The mode is
read from the git index (`git ls-files -s`), not from the working tree: the index is what a clone and `--ref` receive.
"""
import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
VENDORED = ("scripts/", "plugins/harness/scripts/")


def index():
    """[(mode, path)] of every tracked file, or None outside a git checkout (copied folder, tarball)."""
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-s", "-z"], capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    entries = []
    for record in out.decode("utf-8").split("\0"):
        if record:
            meta, path = record.split("\t", 1)
            entries.append((meta.split(" ", 1)[0], path))
    return entries


def has_shebang(path):
    try:
        with open(ROOT / path, "rb") as f:
            return f.read(2) == b"#!"
    except OSError:  # deleted in the working tree, or a directory entry (submodule)
        return False


def manifest_sources():
    """Tracked paths that harness.manifest vendors with copy, tree or seed (a file, or a directory prefix)."""
    sources = []
    for line in (ROOT / "harness.manifest").read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[0] in ("copy", "tree", "seed"):
            sources.append(fields[1])
    return sources


class ShebangFilesAreExecutable(unittest.TestCase):
    def setUp(self):
        self.entries = index()
        if self.entries is None:
            self.skipTest("not a git checkout: no index to read the modes from")

    def test_every_tracked_shebang_file_is_100755(self):
        missing = [path for mode, path in self.entries if mode == "100644" and has_shebang(path)]
        self.assertEqual(missing, [], "shebang without the executable bit: git update-index --chmod=+x <file>")

    def test_the_check_covers_the_vendored_scripts(self):
        """Guards the test itself: the script directories and the manifest sources are really looked at."""
        scripts = [path for _, path in self.entries if path.startswith(VENDORED) and has_shebang(path)]
        self.assertIn("scripts/repo-settings.py", scripts)
        self.assertIn("scripts/diagrams/render.py", scripts)
        self.assertIn("plugins/harness/scripts/guard-git.py", scripts)
        tracked = [path for _, path in self.entries]
        for source in manifest_sources():
            self.assertTrue(any(path == source or path.startswith(source + "/") for path in tracked),
                            f"manifest source not tracked: {source}")


if __name__ == "__main__":
    unittest.main()
