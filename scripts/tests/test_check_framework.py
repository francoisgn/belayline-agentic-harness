"""Tests of scripts/check-framework.py: the real repository passes, every kind of defect is detected."""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
CHECK = ROOT / "scripts" / "check-framework.py"


def run(root):
    return subprocess.run([sys.executable, str(CHECK), "--root", str(root)], capture_output=True, text=True)



def banners(assets):
    """The banner files of a copy of the harness: banner.* (the seeded name) or header.* (still accepted)."""
    return [p for name in ("header", "banner") for p in sorted(assets.glob(f"{name}.*"))]

class CheckFrameworkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        for d in ("plugins", "docs", "templates", "scripts", ".github"):
            shutil.copytree(ROOT / d, self.tmp / d)
        for f in ("harness.manifest", "VERSION", "CHANGELOG.md", "README.md", "LICENSE"):
            shutil.copy(ROOT / f, self.tmp / f)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def set_required_check(self, name):
        """Replace the first required check of the ruleset with `name`."""
        p = self.tmp / ".github/repo-settings.json"
        settings = json.loads(p.read_text())
        for ruleset in settings["rulesets"]:
            for rule in ruleset.get("rules", []):
                checks = (rule.get("parameters") or {}).get("required_status_checks")
                if checks:
                    checks[0]["context"] = name
                    p.write_text(json.dumps(settings))
                    return
        self.fail("no required check in .github/repo-settings.json")

    def set_labels(self, change):
        p = self.tmp / "templates/.github/labels.json"
        labels = json.loads(p.read_text())
        change(labels)
        p.write_text(json.dumps(labels))

    def test_label_name_must_follow_axis_value_format(self):
        for bad in ("bug", "Type: bug", "type: über", "status:claimed", "status: needs decision"):
            self.set_labels(lambda labels, bad=bad: labels.append({"name": bad, "color": "ffffff"}))
            r = run(self.tmp)
            self.assertEqual(r.returncode, 1, bad)
            self.assertIn(f'"{bad}"', r.stdout)

    def test_plain_labels_are_accepted(self):
        def change(labels):
            labels[:] = [x for x in labels if x["name"] not in ("direct-pr", "dependencies")]
            labels += [{"name": "direct-pr", "color": "ffffff"}, {"name": "dependencies", "color": "ffffff"}]
        self.set_labels(change)
        self.assertEqual(run(self.tmp).returncode, 0)

    def test_every_exclusive_axis_must_be_present(self):
        for axis in ("status", "type", "priority", "difficulty"):
            original = (self.tmp / "templates/.github/labels.json").read_text()
            self.set_labels(lambda labels, axis=axis: labels.__setitem__(
                slice(None), [x for x in labels if not x["name"].startswith(axis + ": ")]))
            r = run(self.tmp)
            self.assertEqual(r.returncode, 1, axis)
            self.assertIn(f"`{axis}:`", r.stdout)
            (self.tmp / "templates/.github/labels.json").write_text(original)

    def test_duplicate_label_is_reported(self):
        self.set_labels(lambda labels: labels.append(dict(labels[0])))
        self.assertIn("duplicate", run(self.tmp).stdout)

    def test_real_repository_passes(self):
        r = run(ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_copy_passes(self):
        self.assertEqual(run(self.tmp).returncode, 0)

    def test_banner_must_exist(self):
        for banner in banners(self.tmp / "docs/assets"):
            banner.unlink()
        r = run(self.tmp)
        self.assertEqual(r.returncode, 1)
        self.assertIn("docs/assets/banner", r.stdout)

    def test_banner_may_be_svg_or_png(self):
        readme = self.tmp / "README.md"
        for banner in banners(self.tmp / "docs/assets"):
            readme.write_text(readme.read_text().replace(f"docs/assets/{banner.name}", "docs/assets/BANNER"))
            banner.unlink()
        for ext in ("svg", "png"):
            (self.tmp / f"docs/assets/banner.{ext}").write_bytes(b"x")
            readme.write_text(readme.read_text().replace("docs/assets/BANNER", f"docs/assets/banner.{ext}"))
            self.assertEqual(run(self.tmp).returncode, 0, ext)
            (self.tmp / f"docs/assets/banner.{ext}").unlink()
            readme.write_text(readme.read_text().replace(f"docs/assets/banner.{ext}", "docs/assets/BANNER"))

    def test_banner_may_be_named_header(self):
        # the seeded template names docs/assets/banner.png; header.* stays accepted
        readme = self.tmp / "README.md"
        for banner in banners(self.tmp / "docs/assets"):
            readme.write_text(readme.read_text().replace(f"docs/assets/{banner.name}", "docs/assets/header.png"))
            banner.unlink()
        (self.tmp / "docs/assets/header.png").write_bytes(b"x")
        self.assertEqual(run(self.tmp).returncode, 0)

    def test_banner_inside_a_comment_is_not_shown(self):
        # #303 review: a banner named inside a comment does not count; only a visible reference does
        p = self.tmp / "README.md"
        text = p.read_text()
        for banner in banners(self.tmp / "docs/assets"):
            text = text.replace(f"docs/assets/{banner.name}", "docs/assets/other.png")
        p.write_text("<!-- <img src=\"docs/assets/header.png\"> <img src=\"docs/assets/header.svg\"> "
                     "<img src=\"docs/assets/banner.png\"> -->\n" + text)
        self.assertIn("is not shown", run(self.tmp).stdout)

    def test_readme_must_show_banner(self):
        p = self.tmp / "README.md"
        p.write_text(p.read_text().replace("docs/assets/banner.", "docs/assets/other.")
                     .replace("docs/assets/header.", "docs/assets/other."))
        self.assertIn("README.md", run(self.tmp).stdout)

    def test_social_preview_must_be_1280_by_640(self):
        p = self.tmp / "docs/assets/social-preview.png"
        data = bytearray(p.read_bytes())
        data[16:20] = (1200).to_bytes(4, "big")
        p.write_bytes(bytes(data))
        self.assertIn("1280×640", run(self.tmp).stdout)

    def test_repository_needs_description_and_topics(self):
        p = self.tmp / ".github/repo-settings.json"
        p.write_text(p.read_text().replace('"topics": [', '"topics_": ['))
        out = run(self.tmp).stdout
        self.assertIn("topics", out)

    def test_agent_name_must_match_file(self):
        p = self.tmp / "plugins/harness/agents/issue-steward.md"
        p.write_text(p.read_text().replace("name: issue-steward", "name: other"))
        r = run(self.tmp)
        self.assertEqual(r.returncode, 1)
        self.assertIn("issue-steward.md", r.stdout)

    def test_agent_needs_known_model(self):
        p = self.tmp / "plugins/harness/agents/flow-monitor.md"
        p.write_text(p.read_text().replace("model: haiku", "model: gpt"))
        self.assertIn("model", run(self.tmp).stdout)

    def test_reviewer_agents_must_not_pin_a_model(self):
        for name in ("adversarial-reviewer", "compliance-pci", "compliance-reviewer"):
            with self.subTest(name=name):
                p = self.tmp / f"plugins/harness/agents/{name}.md"
                orig = p.read_text()
                p.write_text(orig.replace("tools:", "model: opus\ntools:", 1))
                out = run(self.tmp).stdout
                self.assertIn(f"{name}.md", out)
                self.assertIn("must not pin", out)
                p.write_text(orig)

    def test_compliance_agent_needs_sections(self):
        p = self.tmp / "plugins/harness/agents/compliance-pci.md"
        p.write_text(p.read_text().replace("## Sources", "## Links"))
        self.assertIn("Sources", run(self.tmp).stdout)

    def test_generic_reviewer_must_stay_read_only(self):
        p = self.tmp / "plugins/harness/agents/compliance-reviewer.md"
        p.write_text(p.read_text().replace("tools: Read,", "tools: Edit, Read,"))
        self.assertIn("compliance-reviewer.md", run(self.tmp).stdout)

    def test_required_check_must_be_a_real_job_name(self):
        self.set_required_check("check")
        self.assertIn('"check"', run(self.tmp).stdout)

    def test_required_check_must_run_on_pull_request_and_not_be_reusable(self):
        wf = self.tmp / ".github/workflows"
        (wf / "zz-nightly.yml").write_text("on:\n  schedule:\n    - cron: '0 3 * * *'\njobs:\n  a:\n"
                                           "    name: Nightly only\n    runs-on: x\n")
        (wf / "zz-caller.yml").write_text("on: pull_request\njobs:\n  a:\n    name: Reusable caller\n"
                                          "    uses: ./.github/workflows/zz-nightly.yml\n")
        for name in ("Nightly only", "Reusable caller"):  # job outside pull_request; reusable workflow job
            self.set_required_check(name)
            self.assertIn(f'"{name}"', run(self.tmp).stdout, name)

    def test_pull_request_trigger_in_flow_and_scalar_forms(self):
        spec = __import__("importlib.util").util.spec_from_file_location("cf", CHECK)
        cf = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(cf)
        job = "jobs:\n  a:\n    name: Tests\n    runs-on: x\n"
        for on in ("on: [push, pull_request]\n", "on: pull_request\n", "on:\n  pull_request:\n"):
            self.assertEqual(cf.pull_request_job_names(on + job), {"Tests"}, on)
        self.assertEqual(cf.pull_request_job_names("on: [pull_request_target]\n" + job), set())

    def test_malformed_manifest_line_is_reported(self):
        with open(self.tmp / "harness.manifest", "a") as f:
            f.write("copy\n")
        r = run(self.tmp)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("harness.manifest:", r.stdout)
        self.assertIn("malformed", r.stdout)

    def test_quoted_on_key_and_trailing_comment(self):
        spec = __import__("importlib.util").util.spec_from_file_location("cf2", CHECK)
        cf = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(cf)
        job = "jobs:\n  a:\n    name: Tests\n    runs-on: x\n"
        for on in ("'on':\n  pull_request:\n", "\"on\": [pull_request]\n", "on: # triggers\n  pull_request:\n"):
            self.assertEqual(cf.pull_request_job_names(on + job), {"Tests"}, on)

    def test_nested_pull_request_input_is_not_a_trigger(self):
        spec = __import__("importlib.util").util.spec_from_file_location("cf3", CHECK)
        cf = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(cf)
        job = "jobs:\n  a:\n    name: Tests\n    runs-on: x\n"
        nested = "on: # manual\n  workflow_dispatch:\n    inputs:\n      pull_request:\n        type: string\n"
        self.assertEqual(cf.pull_request_job_names(nested + job), set())
        direct = "on:\n  workflow_dispatch:\n    inputs:\n      x:\n        type: string\n  pull_request:\n"
        self.assertEqual(cf.pull_request_job_names(direct + job), {"Tests"})
        for key in ("'pull_request':", '"pull_request":'):
            self.assertEqual(cf.pull_request_job_names("on:\n  " + key + "\n" + job), {"Tests"}, key)

    def test_skill_without_description(self):
        p = self.tmp / "plugins/harness/skills/intent/SKILL.md"
        p.write_text(p.read_text().replace("description:", "desc:", 1))
        self.assertIn("intent", run(self.tmp).stdout)

    def test_manifest_source_must_exist(self):
        with open(self.tmp / "harness.manifest", "a") as f:
            f.write("copy      docs/ABSENT.md   .harness/docs/ABSENT.md\n")
        self.assertIn("ABSENT.md", run(self.tmp).stdout)

    def test_naming_examples_must_match_regex(self):
        p = self.tmp / "docs/ORCHESTRATION.md"
        p.write_text(p.read_text().replace("`hfrnow.orc-0711.rev.pr231`", "`hfrnow.rev.pr231`", 1))
        self.assertIn("hfrnow.rev.pr231", run(self.tmp).stdout)

    def append(self, rel, text):
        with open(self.tmp / rel, "a") as f:
            f.write(text)

    def test_oversized_skill_is_a_gap_naming_file_size_and_limit(self):
        self.append("plugins/harness/skills/intent/SKILL.md", "\nfiller line\n" * 600)
        out = run(self.tmp).stdout
        self.assertIn("plugins/harness/skills/intent/SKILL.md", out)
        self.assertRegex(out, r"\d+ characters.*limit \d+")

    def test_oversized_agent_is_a_gap(self):
        self.append("plugins/harness/agents/flow-monitor.md", "\nfiller line\n" * 600)
        self.assertIn("plugins/harness/agents/flow-monitor.md: body", run(self.tmp).stdout)

    def test_long_description_is_a_gap_for_skill_and_agent(self):
        for rel in ("plugins/harness/skills/intent/SKILL.md", "plugins/harness/agents/flow-monitor.md"):
            p = self.tmp / rel
            p.write_text(p.read_text().replace("description: ", "description: " + "word " * 80, 1))
            out = run(self.tmp).stdout
            self.assertRegex(out, rf"{rel}: description is \d+ characters, limit 350")
            p.write_text(p.read_text().replace("word " * 80, "", 1))
        self.assertEqual(run(self.tmp).returncode, 0)

    def test_multiline_description_is_a_gap(self):
        p = self.tmp / "plugins/harness/skills/intent/SKILL.md"
        p.write_text(p.read_text().replace("description: ", "description: >-\n  ", 1))
        self.assertIn("must be one line", run(self.tmp).stdout)

    def test_essentials_has_its_own_tighter_limit(self):
        self.append("docs/ESSENTIALS.md", "\nfiller line\n" * 100)  # ~1.4 kB over: passes a skill-sized limit, not the tighter one
        out = run(self.tmp).stdout
        self.assertIn("docs/ESSENTIALS.md: body", out)
        self.assertNotIn("SKILL.md: body", out)

    def test_skill_or_agent_linking_a_missing_doc_is_a_gap(self):
        self.append("plugins/harness/skills/intent/SKILL.md", "\nSee `.harness/docs/ABSENT.md`.\n")
        self.append("plugins/harness/agents/flow-monitor.md", "\nSee `${CLAUDE_PLUGIN_ROOT}/docs/GONE.md`.\n")
        out = run(self.tmp).stdout
        self.assertIn("ABSENT.md", out)
        self.assertIn("GONE.md", out)

    def test_readme_counts_must_match_the_plugin(self):
        p = self.tmp / "README.md"
        p.write_text(re.sub(r"\d+ skills, \d+ agents", "99 skills, 98 agents", p.read_text(), count=1))
        out = run(self.tmp).stdout
        self.assertIn("99 skills", out)
        self.assertIn("98 agents", out)

    def test_block_skill_list_must_match_the_plugin(self):
        p = self.tmp / "templates/CLAUDE.md.block"
        p.write_text(p.read_text().replace("`/lesson-propose`, ", "", 1))
        self.assertIn("lesson-propose", run(self.tmp).stdout)
        shutil.rmtree(self.tmp / "plugins/harness/skills/status-report")
        self.assertIn("status-report", run(self.tmp).stdout)


    def test_tracked_dependency_manifest_is_a_gap(self):
        for rel in ("package.json", "scripts/x/package-lock.json", "yarn.lock", "pnpm-lock.yaml",
                    "requirements.txt", "requirements-dev.txt", "pyproject.toml", "Pipfile", "Pipfile.lock",
                    "Gemfile", "Gemfile.lock", "tools/go.mod", "Cargo.toml"):
            path = self.tmp / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}")
            r = run(self.tmp)
            self.assertEqual(r.returncode, 1, rel)
            self.assertIn(f"{rel}: dependency manifest", r.stdout)
            path.unlink()

    def test_dependency_manifest_under_templates_is_allowed(self):
        (self.tmp / "templates/package.json").write_text("{}")
        r = run(self.tmp)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_repository_tracks_no_dependency_manifest(self):
        spec = __import__("importlib.util").util.spec_from_file_location("cf4", CHECK)
        cf = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(cf)
        self.assertEqual(cf.dependency_manifest_gaps(ROOT), [])

    def test_operator_started_skills_are_not_model_invocable(self):
        """#134: harness-update and status-report carry the flag; feedback-triage stays invocable by the model."""
        spec = __import__("importlib.util").util.spec_from_file_location("cf5", CHECK)
        cf = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(cf)
        flag = lambda s: cf.frontmatter(ROOT / f"plugins/harness/skills/{s}/SKILL.md")[0].get("disable-model-invocation")
        self.assertEqual(flag("harness-update"), "true")
        self.assertEqual(flag("status-report"), "true")
        self.assertIsNone(flag("feedback-triage"))

    def edit_frontmatter(self, rel, key, line):
        """Replace the `key:` line of a frontmatter with `line` and return the check's output, which must fail."""
        p = self.tmp / rel
        original = p.read_text()
        text, n = re.subn(rf"^{key}:.*$", lambda _: line, original, count=1, flags=re.M)
        self.assertEqual(n, 1, key)
        p.write_text(text)
        r = run(self.tmp)
        p.write_text(original)
        self.assertEqual(r.returncode, 1, f"{line}\n{r.stdout}")
        return r.stdout

    def test_frontmatter_must_be_strict_yaml(self):
        """#296: what a strict parser refuses, or reads differently, is a gap naming the file and the rule."""
        cases = (
            ("description: Reviews a diff: the rules.", "`: `"),
            ("description: Reviews a diff #and more.", "` #`"),
            ("description: Reviews a diff for:", "ends with `:`"),
            ("description: [draft] Reviews a diff.", "starts with `[`"),
            ("description: 'ACME's diff.'", "single-quoted"),
            ('description: "Reviews the \\d diff."', "double-quoted"),
            ("description: 'Reviews.' and more", "single-quoted"),
            ("description: true", "not a string"),
            ("description: Reviews\n  a diff.", "not a `key: value` line"),
            ("description:", "empty value"),
            ("description: Reviews.\ndescription: Again.", "twice"),
        )
        for rel in ("plugins/harness/skills/intent/SKILL.md", "plugins/harness/agents/flow-monitor.md"):
            for line, rule in cases:
                with self.subTest(rel=rel, line=line):
                    out = self.edit_frontmatter(rel, "description", line)
                    self.assertTrue(any(rel in gap and rule in gap for gap in out.splitlines()), out)

    def test_skill_frontmatter_follows_the_agent_skills_spec(self):
        rel = "plugins/harness/skills/intent/SKILL.md"
        for key, line, rule in (
            ("description", "description: 'Claims with `/claim <id>`.'", "`<` or `>`"),
            ("description", "description: 'From a -> b.'", "`<` or `>`"),
            ("description", "description: " + "x" * 1025, "1024"),
            ("name", "name: Intent", "lowercase"),
            ("name", "name: in--tent", "lowercase"),
            ("name", "name: " + "a" * 65, "64"),
            ("name", "name: intent\nowner: me", "`owner`"),
        ):
            with self.subTest(line=line[:60]):
                out = self.edit_frontmatter(rel, key, line)
                self.assertTrue(any(rel in gap and rule in gap for gap in out.splitlines()), out)

    def test_quoted_values_are_accepted_and_unquoted(self):
        spec = __import__("importlib.util").util.spec_from_file_location("cf6", CHECK)
        cf = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(cf)
        p = self.tmp / "x.md"
        p.write_text("---\n# comment\nname: 'it''s: here # kept'\nargument-hint: \"a \\\"b\\\": c\"\n---\nbody\n")
        meta, body = cf.frontmatter(p)
        self.assertEqual(meta, {"name": "it's: here # kept", "argument-hint": 'a "b": c'})
        self.assertEqual(cf.frontmatter_gaps(p.read_text()), [])

class FrontmatterRuleTests(unittest.TestCase):
    """Each rule of the strict frontmatter check, one value at a time (#354)."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("cf_rules", CHECK)
        cls.cf = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.cf)

    def gaps(self, *lines):
        return self.cf.frontmatter_gaps("---\n" + "\n".join(lines) + "\n---\nbody\n")

    def assertRefused(self, rule, *lines):
        out = self.gaps(*lines)
        self.assertTrue(any(rule in gap for gap in out), (lines, out))

    def test_missing_or_unclosed_frontmatter(self):
        self.assertIn("missing", self.cf.frontmatter_gaps("body\n")[0])
        for text in ("---\nname: x\nbody\n", "---\nname: x\n--- x\n", "---\nname: x\n----\n"):
            with self.subTest(text=text):
                self.assertIn("no closing", self.cf.frontmatter_gaps(text)[0])

    def test_a_line_that_only_looks_like_the_closing_one_does_not_close(self):
        for near in ("---oops", "--- x", "----"):
            with self.subTest(near=near):
                self.assertRefused("not a `key: value` line", "name: x", near, "tools: Read")
        self.assertEqual(self.cf.frontmatter_gaps("---\nname: x\n--- \t\nbody\n"), [])
        self.assertEqual(self.cf.split_frontmatter("---\nname: x\n---\nbody\n"), ("name: x", "\nbody\n"))

    def test_forbidden_first_characters_of_a_plain_value(self):
        for char in "[]{}#&*!|>%@`,":
            with self.subTest(char=char):
                self.assertRefused("starts with", f"model: {char}x")
        for value in ("- x", "? x", ": x", "-", "?", ":"):
            with self.subTest(value=value):
                self.assertRefused("starts with", f"model: {value}")

    def test_tabs(self):
        self.assertRefused("holds a tab", "model: a\tb")
        self.assertRefused("not a `key: value` line", "name: x", "\t")
        self.assertRefused("not a `key: value` line", "name: x", "\t# note")
        self.assertEqual(self.gaps("name: x", "", "   "), [])

    def test_control_characters_are_refused_in_values_and_comments(self):
        for char in ("\x00", "\x07", "\x0b", "\x1b", "\x1c", "\r", "\x7f", "\x85", "\x9f", "\u2028", "\u2029", "\ufffe"):
            for line in (f"model: a{char}b", f'model: "a{char}b"', f"# a{char}b"):
                with self.subTest(line=line):
                    self.assertRefused("control character", "name: x", line)
        self.assertEqual(self.gaps("name: x", "# caf\xe9 \u2014 \xa0 \U0001F600"), [])

    def test_merge_and_value_indicators(self):
        for value in ("=", "<<"):
            with self.subTest(value=value):
                self.assertRefused("YAML indicator", f"model: {value}")

    def test_values_yaml_does_not_read_as_strings(self):
        for value in ("~", "null", "Null", "true", "FALSE", "yes", "no", "on", "off", "12", "-3", "+4.5", ".5", "1e3",
                      "1_000", "1:30", "0x1F", "-0xFF", "+0x1", "0b101", "-0b1", ".inf", "-.Inf", ".nan", "2024-01-01"):
            with self.subTest(value=value):
                self.assertRefused("not a string", f"model: {value}")

    def test_every_string_key_is_checked(self):
        for key in ("name", "description", "argument-hint", "license", "compatibility", "allowed-tools", "tools", "model"):
            with self.subTest(key=key):
                self.assertRefused("not a string", f"{key}: true")

    def test_description_limit_of_the_specification(self):
        meta = {"name": "x", "description": "x" * 1024}
        self.assertEqual(self.cf.skill_spec_gaps(meta), [])
        meta["description"] += "x"
        self.assertIn("1024", self.cf.skill_spec_gaps(meta)[0])

    def test_each_angle_bracket_alone_is_refused(self):
        for text in ("a < b", "a > b"):
            with self.subTest(text=text):
                self.assertIn("`<` or `>`", self.cf.skill_spec_gaps({"name": "x", "description": text})[0])


if __name__ == "__main__":
    unittest.main()
