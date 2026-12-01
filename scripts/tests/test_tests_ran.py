"""Tests of the zero-tests guard scripts/tests-ran.py (issue #126, retires LESSONS L72).

A filtered test run whose filter matches nothing exits 0 with no test run (`swift test --filter` and `cargo test`
below do). The guard runs the command, reads the counter its runner prints, and fails when the count is zero. Each
case runs the real script on a captured runner output (fixtures/tests-ran/, see its README), replayed by `cat`.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/tests-ran.py"
FIXTURES = ROOT / "scripts/tests/fixtures/tests-ran"
TEMPLATE = ROOT / "templates/scripts/local-check.sh"
EXIT_OK, EXIT_ZERO, EXIT_UNCHECKED = 0, 1, 2


def guard(runner, *command):
    return subprocess.run([sys.executable, str(SCRIPT), runner, "--", *command], capture_output=True, text=True)


def replay(runner, fixture, exit_code=0):
    """The guard on a command that prints a captured output and exits with `exit_code`."""
    return guard(runner, "sh", "-c", f'cat "$1"; exit {exit_code}', "sh", str(FIXTURES / fixture))


class Counters(unittest.TestCase):
    def assert_exit(self, proc, code):
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)

    def test_runs_with_tests_pass(self):
        for runner, fixture in [("pytest", "pytest-ran.txt"), ("pytest", "pytest-q-ran.txt"),
                                ("pytest", "pytest-color-ran.txt"),
                                ("cargo", "cargo-ran.txt"), ("cargo", "cargo-color-ran.txt"),
                                ("swift", "swift-xctest-ran.txt"),
                                ("swift", "swift-swift-testing-ran.txt"), ("xcodebuild", "xcodebuild-ran.txt")]:
            with self.subTest(fixture=fixture):
                proc = replay(runner, fixture)
                self.assert_exit(proc, EXIT_OK)
                self.assertRegex(proc.stderr, r"tests-ran: [1-9]\d* tests? ran")

    def test_filter_matching_nothing_fails(self):
        for runner, fixture in [("pytest", "pytest-filter-matches-nothing.txt"), ("pytest", "pytest-all-skipped.txt"),
                                ("pytest", "pytest-color-filter-matches-nothing.txt"),
                                ("cargo", "cargo-filter-matches-nothing.txt"),
                                ("cargo", "cargo-color-filter-matches-nothing.txt"),
                                ("swift", "swift-filter-matches-nothing.txt"),
                                ("xcodebuild", "xcodebuild-filter-matches-nothing.txt")]:
            with self.subTest(fixture=fixture):
                proc = replay(runner, fixture)
                self.assert_exit(proc, EXIT_ZERO)
                self.assertIn("0 tests ran", proc.stderr)

    def test_output_is_passed_through(self):
        proc = replay("cargo", "cargo-ran.txt")
        self.assertEqual(proc.stdout, (FIXTURES / "cargo-ran.txt").read_text(encoding="utf-8"))

    def test_failing_command_keeps_its_exit_code(self):
        self.assert_exit(replay("cargo", "cargo-ran.txt", exit_code=101), 101)
        self.assert_exit(replay("pytest", "pytest-filter-matches-nothing.txt", exit_code=5), 5)

    def test_reader_closing_early_keeps_the_verdict(self):
        """`tests-ran.py … | head -1`: a closed pipe is not "zero tests ran"; the count is still read."""
        fixture = FIXTURES / "cargo-ran.txt"
        line = (f'"{sys.executable}" "{SCRIPT}" cargo -- sh -c \'yes x | head -n 200000; cat "$1"\' sh "{fixture}"'
                ' | head -1; exit "${PIPESTATUS[0]}"')
        proc = subprocess.run(["bash", "-c", line], capture_output=True, text=True)
        self.assert_exit(proc, EXIT_OK)
        self.assertNotIn("Traceback", proc.stderr)

    def test_no_counter_could_not_check(self):
        proc = replay("cargo", "no-counter.txt")
        self.assert_exit(proc, EXIT_UNCHECKED)
        self.assertIn("could not check", proc.stderr)

    def test_unknown_runner_could_not_check_and_runs_nothing(self):
        marker = pathlib.Path(tempfile.mkdtemp()) / "ran"
        self.addCleanup(shutil.rmtree, marker.parent)
        proc = guard("jest", "touch", str(marker))
        self.assert_exit(proc, EXIT_UNCHECKED)
        self.assertIn("could not check", proc.stderr)
        self.assertFalse(marker.exists())

    def test_usage_errors(self):
        for args in ([], ["pytest"], ["pytest", "--"], ["pytest", "pytest"]):
            with self.subTest(args=args):
                proc = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 64, proc.stderr)


class LocalCheck(unittest.TestCase):
    """The guard through the seeded local check: a step whose filter matches nothing is FAILED, not ok."""

    def test_step_running_no_test_fails_the_local_check(self):
        repo = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, repo)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        text = TEMPLATE.read_text(encoding="utf-8")
        fixture = FIXTURES / "swift-filter-matches-nothing.txt"
        steps = (f"step \"Tests\" \"python3\" \"\" <<'CMD'\n"
                 f"python3 {SCRIPT} swift -- cat {fixture}\nCMD")
        start, end = text.index("# >>> steps"), text.index("# <<< steps")
        (repo / "local-check.sh").write_text(text[:start] + "# >>> steps\n" + steps + "\n" + text[end:])
        proc = subprocess.run(["bash", str(repo / "local-check.sh")], cwd=repo, capture_output=True, text=True,
                              env={**os.environ, "GIT_CEILING_DIRECTORIES": str(repo.parent)})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"(?m)^ +FAILED +Tests \(exit 1\)$")

    def test_skeleton_example_uses_the_vendored_guard(self):
        self.assertIn("python3 .harness/scripts/tests-ran.py", TEMPLATE.read_text(encoding="utf-8"))
        manifest = (ROOT / "harness.manifest").read_text(encoding="utf-8")
        self.assertRegex(manifest, r"(?m)^copy\s+scripts/tests-ran\.py\s+\.harness/scripts/tests-ran\.py\s*$")


if __name__ == "__main__":
    unittest.main()
