"""Tests of scripts/archive-artifact.py (issue #112): binary delivery artefacts as a release asset plus off-git storage.

Offline: the release API is injected (FakeGitHub below, an in-memory set of releases that records every call), the
storage root is a temporary directory, and `gh` is never run. GhCli, the real adapter, is tested with an injected
runner that records the argument lists it would pass to `gh`.

Run: python3 -m unittest discover -s scripts/tests -p 'test_archive_artifact.py'
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("archive_artifact", ROOT / "scripts" / "archive-artifact.py")
aa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aa)

REPO = "acme/app"
EXIT_OK, EXIT_FAILED, EXIT_UNCHECKED, EXIT_PARTIAL, EXIT_USAGE = 0, 1, 2, 3, 64


class FakeGitHub:
    """In-memory releases. `calls` keeps the order of every write, so a test can check upload before removal."""

    def __init__(self, visibility="private", releases=None, fail_upload=False):
        self._visibility = visibility
        self.releases = releases if releases is not None else []
        self.fail_upload = fail_upload
        self.calls = []
        self._next_id = 1000

    def visibility(self, repo):
        if self._visibility is None:
            raise aa.GitHubError("gh api repos/acme/app: HTTP 502")
        return self._visibility

    def list_releases(self, repo):
        return json.loads(json.dumps(self.releases))

    def upload(self, repo, tag, paths):
        self.calls.append(("upload", tag, [pathlib.Path(p).name for p in paths]))
        if self.fail_upload:
            raise aa.GitHubError("gh release upload: HTTP 500")
        release = next(r for r in self.releases if r["tag_name"] == tag)
        for p in paths:
            name = pathlib.Path(p).name
            release["assets"] = [a for a in release["assets"] if a["name"] != name]
            self._next_id += 1
            release["assets"].append({"id": self._next_id, "name": name, "size": pathlib.Path(p).stat().st_size})

    def delete_asset(self, repo, asset_id):
        self.calls.append(("delete", asset_id))
        for r in self.releases:
            r["assets"] = [a for a in r["assets"] if a["id"] != asset_id]


def release(tag, *assets):
    return {"id": hash(tag) & 0xFFFF, "tag_name": tag, "assets": [dict(a) for a in assets]}


def asset(asset_id, name, size=10):
    return {"id": asset_id, "name": name, "size": size}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.project = self.tmp / "project"
        (self.project / ".harness").mkdir(parents=True)
        self.storage = self.tmp / "storage"
        self.storage.mkdir()
        self.src = self.tmp / "src"
        self.src.mkdir()
        for name, data in [("b-screen.png", b"\x89PNG second"), ("a-screen.png", b"\x89PNG first")]:
            (self.src / name).write_bytes(data)
        self.config({"visuals": {"publishable": False}})

    def config(self, items, **extra):
        data = {"artifacts": {"storage_root": "", "production_check": "", "items": items, **extra}}
        (self.project / ".harness" / "config.json").write_text(json.dumps(data), encoding="utf-8")

    def sources(self):
        # Deliberately not alphabetical: the order given is the order kept.
        return [str(self.src / "b-screen.png"), str(self.src / "a-screen.png")]

    def run_main(self, argv, gh, storage="default"):
        env = {"GH_TOKEN": "secret-test-token"}
        if storage == "default":
            env["HARNESS_ARTIFACT_STORAGE"] = str(self.storage)
        elif storage is not None:
            env["HARNESS_ARTIFACT_STORAGE"] = storage
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = aa.main(argv, github=gh, environ=env, cwd=str(self.project))
        self.out = out.getvalue() + err.getvalue()
        self.assertNotIn("secret-test-token", self.out)
        return code

    def archive(self, gh, version="1.2.0", extra=(), storage="default"):
        return self.run_main(["visuals", version, *self.sources(), "--repo", REPO, *extra], gh, storage)

    def two_releases(self):
        return [release("v1.2.0", asset(1, "notes.txt")),
                release("v1.1.0", asset(2, "visuals-1.1.0.zip"), asset(3, "visuals-1.1.0.zip.sha256"),
                        asset(4, "visuals-store-1.1.0.zip"), asset(5, "app-1.1.0.ipa"))]


class Build(Base):
    def test_archive_holds_files_in_given_order_with_sums_and_manifest(self):
        out = self.tmp / "out"
        self.assertEqual(self.archive(FakeGitHub(releases=self.two_releases()), extra=["--out", str(out)]),
                         EXIT_OK, self.out)
        zip_path = out / "visuals-1.2.0.zip"
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
            self.assertEqual(names[:2], ["b-screen.png", "a-screen.png"])
            self.assertEqual(set(names[2:]), {"SHA256SUMS", "MANIFEST.json"})
            sums = z.read("SHA256SUMS").decode()
            manifest = json.loads(z.read("MANIFEST.json"))
        first = hashlib.sha256(b"\x89PNG second").hexdigest()
        self.assertIn(f"{first}  b-screen.png\n", sums)
        self.assertEqual(manifest["name"], "visuals")
        self.assertEqual(manifest["version"], "1.2.0")
        self.assertEqual([(f["order"], f["path"]) for f in manifest["files"]], [(1, "b-screen.png"), (2, "a-screen.png")])
        self.assertEqual(manifest["files"][0]["sha256"], first)
        digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
        self.assertEqual((out / "visuals-1.2.0.zip.sha256").read_text(), f"{digest}  visuals-1.2.0.zip\n")

    def test_build_is_reproducible(self):
        a, b = self.tmp / "a", self.tmp / "b"
        aa.build_archive("visuals", "1.2.0", self.sources(), a)
        os.utime(self.src / "a-screen.png", (1, 1))
        aa.build_archive("visuals", "1.2.0", self.sources(), b)
        self.assertEqual((a / "visuals-1.2.0.zip").read_bytes(), (b / "visuals-1.2.0.zip").read_bytes())

    def test_directory_source_keeps_its_name_and_sorted_content(self):
        d = self.src / "shots"
        (d / "sub").mkdir(parents=True)
        (d / "z.png").write_bytes(b"z")
        (d / "sub" / "a.png").write_bytes(b"a")
        aa.build_archive("visuals", "1.2.0", [str(d)], self.tmp / "o")
        with zipfile.ZipFile(self.tmp / "o" / "visuals-1.2.0.zip") as z:
            self.assertEqual(z.namelist()[:2], ["shots/sub/a.png", "shots/z.png"])

    def test_missing_file_fails_and_touches_nothing(self):
        gh = FakeGitHub(releases=self.two_releases())
        code = self.run_main(["visuals", "1.2.0", str(self.src / "gone.png"), "--repo", REPO], gh)
        self.assertEqual(code, EXIT_FAILED, self.out)
        self.assertIn("gone.png", self.out)
        self.assertEqual(gh.calls, [])
        self.assertEqual(list(self.storage.iterdir()), [])

    def test_duplicate_or_reserved_names_fail(self):
        other = self.tmp / "other"
        other.mkdir()
        (other / "a-screen.png").write_bytes(b"x")
        (other / "SHA256SUMS").write_bytes(b"x")
        for extra in ["a-screen.png", "SHA256SUMS"]:
            with self.subTest(extra=extra):
                gh = FakeGitHub(releases=self.two_releases())
                code = self.run_main(["visuals", "1.2.0", *self.sources(), str(other / extra), "--repo", REPO], gh)
                self.assertEqual(code, EXIT_FAILED, self.out)
                self.assertEqual(gh.calls, [])


class Release(Base):
    def test_upload_then_removal_from_previous_release_only(self):
        gh = FakeGitHub(releases=self.two_releases())
        self.assertEqual(self.archive(gh), EXIT_OK, self.out)
        self.assertEqual(gh.calls[0], ("upload", "v1.2.0", ["visuals-1.2.0.zip", "visuals-1.2.0.zip.sha256"]))
        self.assertEqual(sorted(c[1] for c in gh.calls[1:]), [2, 3])
        self.assertTrue(all(c[0] == "delete" for c in gh.calls[1:]))
        new, old = gh.releases
        self.assertEqual(sorted(a["name"] for a in new["assets"]),
                         ["notes.txt", "visuals-1.2.0.zip", "visuals-1.2.0.zip.sha256"])
        # Another artefact whose name starts the same, and an unrelated asset, stay.
        self.assertEqual(sorted(a["name"] for a in old["assets"]), ["app-1.1.0.ipa", "visuals-store-1.1.0.zip"])

    def test_upload_failure_removes_nothing(self):
        gh = FakeGitHub(releases=self.two_releases(), fail_upload=True)
        self.assertEqual(self.archive(gh), EXIT_FAILED, self.out)
        self.assertEqual([c[0] for c in gh.calls], ["upload"])
        self.assertIn("nothing removed", self.out)
        self.assertEqual(len(gh.releases[1]["assets"]), 4)
        self.assertEqual(list(self.storage.iterdir()), [])

    def test_upload_not_seen_on_release_removes_nothing(self):
        gh = FakeGitHub(releases=self.two_releases())
        gh.upload = lambda repo, tag, paths: gh.calls.append(("upload", tag, []))  # "succeeds" but stores nothing
        self.assertEqual(self.archive(gh), EXIT_FAILED, self.out)
        self.assertEqual([c[0] for c in gh.calls], ["upload"])

    def test_failed_removal_still_copies_and_fails(self):
        gh = FakeGitHub(releases=self.two_releases())

        def refuse(repo, asset_id):
            gh.calls.append(("delete", asset_id))
            raise aa.GitHubError("HTTP 403")
        gh.delete_asset = refuse
        self.assertEqual(self.archive(gh), EXIT_FAILED, self.out)
        self.assertEqual(sorted(c[1] for c in gh.calls if c[0] == "delete"), [2, 3])  # tries every one
        self.assertIn("remove it by hand", self.out)
        self.assertTrue((self.storage / "app" / "visuals" / "1.2.0" / "visuals-1.2.0.zip").is_file())

    def test_items_not_an_object_is_a_usage_error(self):
        (self.project / ".harness" / "config.json").write_text('{"artifacts": {"items": ["visuals"]}}')
        self.assertEqual(self.archive(FakeGitHub(releases=self.two_releases())), EXIT_USAGE, self.out)

    def test_missing_target_release_fails_without_creating_it(self):
        gh = FakeGitHub(releases=self.two_releases())
        self.assertEqual(self.archive(gh, version="1.3.0"), EXIT_FAILED, self.out)
        self.assertIn("v1.3.0", self.out)
        self.assertEqual(gh.calls, [])

    def test_public_repository_refuses_unmarked_artefact_storage_only(self):
        gh = FakeGitHub(visibility="public", releases=self.two_releases())
        self.assertEqual(self.archive(gh), EXIT_OK, self.out)
        self.assertEqual(gh.calls, [])
        self.assertIn("public", self.out)
        self.assertTrue((self.storage / "app" / "visuals" / "1.2.0" / "visuals-1.2.0.zip").is_file())

    def test_public_refusal_without_storage_is_a_failure(self):
        gh = FakeGitHub(visibility="public", releases=self.two_releases())
        self.assertEqual(self.archive(gh, storage=None), EXIT_FAILED, self.out)
        self.assertEqual(gh.calls, [])

    def test_unknown_visibility_counts_as_public(self):
        gh = FakeGitHub(visibility=None, releases=self.two_releases())
        self.assertEqual(self.archive(gh), EXIT_OK, self.out)
        self.assertEqual(gh.calls, [])

    def test_public_repository_attaches_publishable_artefact(self):
        self.config({"visuals": {"publishable": True}})
        gh = FakeGitHub(visibility="public", releases=self.two_releases())
        self.assertEqual(self.archive(gh), EXIT_OK, self.out)
        self.assertEqual(gh.calls[0][0], "upload")

    def test_sensitive_artefact_never_goes_to_a_release(self):
        self.config({"visuals": {"publishable": True, "sensitive": True}})
        gh = FakeGitHub(visibility="private", releases=self.two_releases())
        self.assertEqual(self.archive(gh), EXIT_OK, self.out)
        self.assertEqual(gh.calls, [])
        self.assertTrue((self.storage / "app" / "visuals" / "1.2.0" / "visuals-1.2.0.zip").is_file())

    def test_undeclared_artefact_is_refused(self):
        gh = FakeGitHub(releases=self.two_releases())
        code = self.run_main(["other", "1.2.0", *self.sources(), "--repo", REPO], gh)
        self.assertEqual(code, EXIT_USAGE, self.out)
        self.assertIn("artifacts.items", self.out)
        self.assertEqual(gh.calls, [])

    def test_bad_version_or_name_is_a_usage_error(self):
        for argv in (["visuals", "v1.2", "x"], ["../visuals", "1.2.0", "x"]):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_main(argv + ["--repo", REPO], FakeGitHub()), EXIT_USAGE)


class Storage(Base):
    def test_copy_goes_to_repo_artefact_version(self):
        gh = FakeGitHub(releases=self.two_releases())
        self.assertEqual(self.archive(gh), EXIT_OK, self.out)
        dest = self.storage / "app" / "visuals" / "1.2.0"
        self.assertEqual(sorted(p.name for p in dest.iterdir()), ["visuals-1.2.0.zip", "visuals-1.2.0.zip.sha256"])

    def test_storage_root_from_config_when_no_environment(self):
        self.config({"visuals": {}}, storage_root=str(self.storage))
        self.assertEqual(self.archive(FakeGitHub(releases=self.two_releases()), storage=None), EXIT_OK, self.out)
        self.assertTrue((self.storage / "app" / "visuals" / "1.2.0").is_dir())

    def test_storage_unset_release_still_runs_copy_reported_not_done(self):
        gh = FakeGitHub(releases=self.two_releases())
        self.assertEqual(self.archive(gh, storage=None), EXIT_PARTIAL, self.out)
        self.assertEqual(gh.calls[0][0], "upload")
        self.assertIn("not done", self.out)
        self.assertIn("MAC-HANDOFF", self.out)
        self.assertIn("--no-release", self.out)
        self.assertIn("python3 .harness/scripts/archive-artifact.py", self.out)

    def test_handoff_command_quotes_paths(self):
        spaced = self.src / "my shot.png"
        spaced.write_bytes(b"x")
        self.run_main(["visuals", "1.2.0", str(spaced), "--repo", REPO], FakeGitHub(releases=self.two_releases()),
                      storage=None)
        self.assertIn(f"'{spaced}'", self.out)

    def test_storage_unreachable_release_still_runs_copy_reported_not_done(self):
        gh = FakeGitHub(releases=self.two_releases())
        code = self.archive(gh, storage=str(self.tmp / "nas-not-mounted"))
        self.assertEqual(code, EXIT_PARTIAL, self.out)
        self.assertEqual(gh.calls[0][0], "upload")
        self.assertIn("not done", self.out)
        self.assertFalse((self.tmp / "nas-not-mounted").exists())

    def test_no_release_copies_only(self):
        gh = FakeGitHub(releases=self.two_releases())
        self.assertEqual(self.archive(gh, extra=["--no-release"]), EXIT_OK, self.out)
        self.assertEqual(gh.calls, [])
        self.assertTrue((self.storage / "app" / "visuals" / "1.2.0" / "visuals-1.2.0.zip").is_file())

    def test_same_version_stored_again_identically_is_fine(self):
        self.assertEqual(self.archive(FakeGitHub(releases=self.two_releases())), EXIT_OK, self.out)
        self.assertEqual(self.archive(FakeGitHub(releases=self.two_releases())), EXIT_OK, self.out)

    def test_same_version_stored_with_other_content_fails_before_upload(self):
        self.assertEqual(self.archive(FakeGitHub(releases=self.two_releases())), EXIT_OK, self.out)
        (self.src / "a-screen.png").write_bytes(b"changed")
        gh = FakeGitHub(releases=self.two_releases())
        self.assertEqual(self.archive(gh), EXIT_FAILED, self.out)
        self.assertEqual(gh.calls, [])


class Check(Base):
    def check(self):
        return self.run_main(["--check"], FakeGitHub())

    def test_no_artefact_declared_is_skipped(self):
        (self.project / ".harness" / "config.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.check(), EXIT_OK)
        self.assertIn("no artefact declared", self.out)

    def test_no_production_check_cannot_check(self):
        self.assertEqual(self.check(), EXIT_UNCHECKED)
        self.assertIn("could not check", self.out)

    def test_command_result_decides_per_artefact(self):
        log = self.tmp / "names"
        for status, expected in ((0, EXIT_OK), (1, EXIT_FAILED), (5, EXIT_UNCHECKED)):
            with self.subTest(status=status):
                self.config({"visuals": {}, "video": {"sensitive": True}},
                            production_check=f'echo "$ARTIFACT_NAME" >> "{log}"; exit {status}')
                log.write_text("")
                self.assertEqual(self.check(), expected, self.out)
                self.assertEqual(sorted(log.read_text().split()), ["video", "visuals"])

    def test_mismatch_wins_over_could_not_check(self):
        self.config({"a": {}, "b": {}}, production_check='[ "$ARTIFACT_NAME" = a ] && exit 1; exit 7')
        self.assertEqual(self.check(), EXIT_FAILED, self.out)


class GhCliArguments(unittest.TestCase):
    def setUp(self):
        self.calls = []

    def runner(self, args):
        self.calls.append(args)
        if args[:2] == ["api", "repos/acme/app"]:
            return "public\n"
        if args[1].startswith("repos/acme/app/releases?"):
            page = int(args[1].rsplit("page=", 1)[1])
            return json.dumps([release(f"v1.{i}.0") for i in range(100)] if page == 1 else [release("v0.1.0")])
        return ""

    def test_arguments(self):
        cli = aa.GhCli(runner=self.runner)
        self.assertEqual(cli.visibility("acme/app"), "public")
        self.assertEqual(len(cli.list_releases("acme/app")), 101)
        cli.upload("acme/app", "v1.2.0", ["/x/a.zip", "/x/a.zip.sha256"])
        cli.delete_asset("acme/app", 42)
        self.assertEqual(self.calls[0], ["api", "repos/acme/app", "--jq", ".visibility"])
        self.assertEqual(self.calls[1], ["api", "repos/acme/app/releases?per_page=100&page=1"])
        self.assertEqual(self.calls[2], ["api", "repos/acme/app/releases?per_page=100&page=2"])
        self.assertEqual(self.calls[3], ["release", "upload", "v1.2.0", "/x/a.zip", "/x/a.zip.sha256",
                                         "--repo", "acme/app", "--clobber"])
        self.assertEqual(self.calls[4], ["api", "-X", "DELETE", "repos/acme/app/releases/assets/42"])

    def test_repo_from_origin_url(self):
        for url in ("https://github.com/acme/app.git", "git@github.com:acme/app.git",
                    "http://local_proxy@127.0.0.1:1234/git/acme/app"):
            with self.subTest(url=url):
                self.assertEqual(aa.repo_from_url(url), "acme/app")


if __name__ == "__main__":
    unittest.main()
