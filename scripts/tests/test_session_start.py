"""Tests of the session-start.sh hook: the Xcode/Mac handoff line is printed in a cloud session only for a project
with an Apple build marker (root or one level down), never for a project without one."""
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HOOK = ROOT / "plugins" / "harness" / "scripts" / "session-start.sh"
LINE = "no Xcode build here"


def run_hook(project, remote="true"):
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project), "CLAUDE_CODE_REMOTE": remote}
    env.pop("CLAUDE_PLUGIN_ROOT", None)
    out = subprocess.run(["bash", str(HOOK), "plugin"], env=env, capture_output=True, text=True, check=True)
    return out.stdout


class SessionStartTests(unittest.TestCase):
    def project(self, *paths):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for rel in paths:
            p = pathlib.Path(tmp.name) / rel
            if rel.endswith((".xcodeproj", ".xcworkspace")):
                p.mkdir(parents=True)
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("")
        return tmp.name

    def test_no_marker_no_line(self):
        out = run_hook(self.project("README.md", "src/main.py"))
        self.assertNotIn(LINE, out)
        self.assertNotIn("Xcode", out)
        self.assertIn("## Belayline", out)

    def test_marker_prints_line(self):
        for marker in ("App.xcodeproj", "App.xcworkspace", "Package.swift", "project.yml",
                       "ios/App.xcodeproj", "app/Package.swift", "mac/project.yml", "mac/App.xcworkspace"):
            with self.subTest(marker=marker):
                self.assertIn(LINE, run_hook(self.project(marker)))

    def test_marker_two_levels_down_ignored(self):
        self.assertNotIn(LINE, run_hook(self.project("a/b/Package.swift")))

    def test_not_a_cloud_session(self):
        self.assertNotIn(LINE, run_hook(self.project("Package.swift"), remote="false"))


if __name__ == "__main__":
    unittest.main()
