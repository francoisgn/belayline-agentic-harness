"""Tests of the pinned tool versions (#271): actionlint's version and sha256 live in one place, the `env:` of the
install step of .github/workflows/docs-security.yml (the reusable workflow runs in the adopter's checkout, where no
file of the harness is available). scripts/actionlint.sh reads them from there; any other copy must agree.

History (CHANGELOG.md, changelog.d/) and the tests are not read."""
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ".github/workflows/docs-security.yml"
SCRIPT = ROOT / "scripts" / "actionlint.sh"
BASH = shutil.which("bash")
# Files where a copy of a pinned version may appear.
SCANNED = (".github/workflows/*.yml", "templates/.github/workflows/*.yml", "scripts/*.sh", "templates/scripts/*.sh",
           "docs/*.md", "README.md", "CONTRIBUTING.md")


def texts():
    return {str(p.relative_to(ROOT)): p.read_text(encoding="utf-8") for g in SCANNED for p in sorted(ROOT.glob(g))}


def pin(name, text):
    m = re.search(r"(?m)^\s*%s:\s*([0-9a-f.]+)\b" % name, text)
    assert m, name
    return m.group(1)


def disagreements(files, version, sha256, images):
    """Each copy that differs from the source, as `file: copy`."""
    bad = []
    for path, text in files.items():
        for found in re.findall(r"(?i)\bactionlint[ _/]v?(\d+\.\d+\.\d+)|/actionlint/releases/download/v(\d+\.\d+\.\d+)",
                                text):
            got = found[0] or found[1]
            if got != version:
                bad.append("%s: actionlint %s" % (path, got))
        for got in re.findall(r"(?i)ACTIONLINT\w*SHA256[=:]\s*([0-9a-f]{64})", text):
            if got != sha256:
                bad.append("%s: actionlint sha256 %s" % (path, got))
        for name, ref in images.items():
            for got in re.findall(r"(?i)\b[\w./-]*%s(?::|==|/| )v?(\d+\.\d+\.\d+(?:@sha256:[0-9a-f]+)?)" % name, text):
                if got.split("@")[0] != ref:
                    bad.append("%s: %s %s" % (path, name, got))
    return bad


class SingleSourceTest(unittest.TestCase):
    def setUp(self):
        self.files = texts()
        self.version = pin("ACTIONLINT_VERSION", self.files[SOURCE])
        self.sha256 = pin("ACTIONLINT_SHA256", self.files[SOURCE])
        security = self.files[".github/workflows/security.yml"]
        self.images = {"trivy": re.search(r"aquasecurity/trivy:([\d.]+)@", security).group(1),
                       "semgrep": re.search(r"(?m)^\s*semgrep==([\d.]+) ", security).group(1)}

    def test_values(self):
        self.assertRegex(self.version, r"^\d+\.\d+\.\d+$")
        self.assertRegex(self.sha256, r"^[0-9a-f]{64}$")

    def test_no_copy_disagrees(self):
        self.assertEqual(disagreements(self.files, self.version, self.sha256, self.images), [])

    def test_the_sha256_is_written_once(self):
        self.assertEqual([p for p, t in self.files.items() if self.sha256 in t], [SOURCE])
        self.assertEqual(self.files[SOURCE].count(self.sha256), 1)

    def test_every_written_form_of_a_semgrep_copy_is_compared(self):
        files = {"x": "semgrep==9.9.9\nSemgrep 9.9.9\nhttps://pypi.org/project/semgrep/9.9.9/\nsemgrep:9.9.9\n"}
        self.assertEqual(len(disagreements(files, self.version, self.sha256, self.images)), 4)

    def test_a_disagreeing_copy_is_reported(self):
        files = {"x": "actionlint 9.9.9\nACTIONLINT_SHA256=%s\nimage aquasec/trivy:9.9.9\n"
                      "semgrep/semgrep:9.9.9" % ("0" * 64)}
        self.assertEqual(len(disagreements(files, self.version, self.sha256, self.images)), 4)


@unittest.skipUnless(BASH, "bash not found")
class ActionlintScriptTest(unittest.TestCase):
    """scripts/actionlint.sh in CI without actionlint on PATH: stub curl, sha256sum and tar, no network."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for tool in ("sed", "mktemp", "dirname", "env"):
            os.symlink(shutil.which(tool), self.bin / tool)
        self.stub("curl", 'printf "%s\\n" "$*" >> "$LOG"')
        self.stub("sha256sum", 'read -r line; printf "sum %s\\n" "$line" >> "$LOG"; exit "${SUM_STATUS:-0}"')
        self.stub("tar", 'printf "#!/bin/sh\\necho ran >> \\"$LOG\\"\\n" > "$4/actionlint"; '
                         '"$CHMOD" +x "$4/actionlint"')

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!%s\n%s\n" % (BASH, body))
        path.chmod(0o755)

    def run_script(self, script=SCRIPT, **env):
        e = {"PATH": str(self.bin), "GITHUB_ACTIONS": "true", "LOG": str(self.tmp / "log"), "TMPDIR": str(self.tmp),
             "CHMOD": shutil.which("chmod"), **env}
        r = subprocess.run([BASH, str(script)], env=e, capture_output=True, text=True)
        log = self.tmp / "log"
        return r, log.read_text() if log.exists() else ""

    def test_downloads_and_checks_what_the_workflow_pins(self):
        source = (ROOT / SOURCE).read_text(encoding="utf-8")
        version, sha256 = pin("ACTIONLINT_VERSION", source), pin("ACTIONLINT_SHA256", source)
        r, log = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("/releases/download/v%s/actionlint_%s_linux_amd64.tar.gz" % (version, version), log)
        self.assertIn("sum %s  " % sha256, log)
        self.assertTrue(log.endswith("ran\n"))

    def test_bad_checksum_stops_before_the_binary(self):
        r, log = self.run_script(SUM_STATUS="1")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("ran", log)

    def test_source_without_the_pin_is_an_error(self):
        (self.tmp / "scripts").mkdir()
        (self.tmp / ".github" / "workflows").mkdir(parents=True)
        shutil.copy(SCRIPT, self.tmp / "scripts")
        (self.tmp / SOURCE).write_text("name: x\n")
        r, log = self.run_script(self.tmp / "scripts" / "actionlint.sh")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(log, "")
        self.assertIn("ACTIONLINT", r.stderr)


if __name__ == "__main__":
    unittest.main()
