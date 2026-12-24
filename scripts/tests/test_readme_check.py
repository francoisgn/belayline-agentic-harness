"""Tests of scripts/readme-check.py: every point of the standard is detected, adjustable and can be switched off."""
import importlib.util
import json
import pathlib
import re
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("readme_check", ROOT / "scripts" / "readme-check.py")
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)

BANNER = """<p align="center">
  <img src="docs/assets/header.png" width="100%" alt="Project banner: a compass on a map">
</p>

"""
BADGE_ROW = """<p align="center">
  <a href="Package.swift"><img alt="Swift 6.2" src="https://img.shields.io/badge/Swift-6.2-F05138?logo=swift&logoColor=white"></a>
</p>
"""
GOOD = BANNER + """<h1 align="center">Project</h1>

<p align="center"><strong>What it does, for whom.</strong></p>

<p align="center"><sub>license <a href="LICENSE">MIT</a></sub></p>

""" + BADGE_ROW + """
> One sentence.

## Architecture
![Architecture: three layers](docs/diagrams/architecture.svg)

## Progress
<!-- harness:begin progress -->
| Lot | State |
|---|---|
| LOT-001 | 🟢 delivered |
<!-- harness:end progress -->

## Getting started
```bash
make test
```

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md).
"""

# The same README as a consumer project written in French would have it: French headings stay accepted.
FRENCH = GOOD.replace("## Getting started", "## Démarrage").replace("## Contributing", "## Contribuer")


class ReadmeCheckTests(unittest.TestCase):
    def project(self, readme=GOOD, config=None, lots=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name)
        (root / "docs/diagrams").mkdir(parents=True)
        (root / "docs/diagrams/architecture.svg").write_text("<svg/>", encoding="utf-8")
        (root / "docs/diagrams/architecture.excalidraw").write_text("{}", encoding="utf-8")
        (root / "CONTRIBUTING.md").write_text("# Contributing\n", encoding="utf-8")
        (root / "docs/assets").mkdir(parents=True)
        (root / "docs/assets/header.png").write_bytes(b"\x89PNG")
        if readme is not None:
            (root / "README.md").write_text(readme, encoding="utf-8")
        if config is not None:
            (root / ".harness").mkdir()
            (root / ".harness/config.json").write_text(json.dumps(config), encoding="utf-8")
        if lots is not None:
            (root / "docs/LOTS.md").write_text(lots, encoding="utf-8")
        return root

    def test_compliant_readme_passes(self):
        self.assertEqual(rc.check(self.project()), [])

    def test_missing_readme_is_reported(self):
        self.assertTrue(any("README.md: missing" in e for e in rc.check(self.project(readme=None))))

    def test_badge_must_sit_in_the_header(self):
        moved = GOOD.replace(BADGE_ROW, "") + "\n![Swift](https://img.shields.io/badge/Swift-6.2-F05138)\n"
        self.assertTrue(any("badge" in e for e in rc.check(self.project(moved))))

    def header_errors(self, readme, config=None):
        return [e for e in rc.check(self.project(readme, config)) if "header" in e]

    def test_header_without_banner_passes(self):
        # the banner comes "once it exists": a header without it is not a gap
        self.assertEqual(self.header_errors(GOOD.replace(BANNER, "")), [])

    def test_header_banner_comes_before_the_title(self):
        late = GOOD.replace(BANNER, "").replace("<h1 align=\"center\">Project</h1>\n",
                                                 "<h1 align=\"center\">Project</h1>\n\n" + BANNER)
        self.assertTrue(any("banner" in e for e in self.header_errors(late)))

    def test_header_diagram_after_the_badges_is_not_a_late_banner(self):
        diagram = GOOD.replace("> One sentence.", "> One sentence.\n\n![Architecture: three layers](docs/diagrams/architecture.svg)")
        self.assertEqual(self.header_errors(diagram), [])

    def test_header_title_is_a_centred_h1(self):
        plain = GOOD.replace('<h1 align="center">Project</h1>', "# Project")
        self.assertTrue(any("centred <h1>" in e for e in self.header_errors(plain)))

    def test_header_shows_the_licence(self):
        gone = GOOD.replace('<p align="center"><sub>license <a href="LICENSE">MIT</a></sub></p>\n', "")
        self.assertTrue(any("licence" in e for e in self.header_errors(gone)))
        # a licence badge linked to the file is a licence line too
        badge = gone.replace("</a>\n</p>", '</a>\n  <a href="LICENSE"><img alt="license: MIT" '
                             'src="https://img.shields.io/badge/license-MIT-blue"></a>\n</p>')
        self.assertEqual(self.header_errors(badge), [])

    def test_header_badges_sit_in_a_centred_row(self):
        bare = GOOD.replace(BADGE_ROW, "![Swift](https://img.shields.io/badge/Swift-6.2-F05138)\n")
        self.assertTrue(any("outside a centred row" in e for e in self.header_errors(bare)))
        # a centred row with one bare Markdown badge line after it: that line is outside
        after = GOOD.replace(BADGE_ROW, BADGE_ROW + "[![CI](https://x.test/badge.svg)](https://x.test)\n")
        self.assertTrue(any("1 badge(s) outside" in e for e in self.header_errors(after)))

    def test_header_badges_link_to_their_evidence(self):
        unlinked = GOOD.replace('<a href="Package.swift"><img', "<img").replace('logoColor=white"></a>',
                                                                                 'logoColor=white">')
        self.assertTrue(any("link" in e for e in self.header_errors(unlinked)))

    def test_header_holds_at_most_eight_badges(self):
        line = BADGE_ROW.splitlines()[1]
        nine = GOOD.replace(BADGE_ROW, '<p align="center">\n' + "\n".join([line] * 9) + "\n</p>\n")
        self.assertTrue(any("at most 8" in e for e in self.header_errors(nine)))
        # a centred badge table: the limit holds per table row
        rows = "".join("<tr><td>" + " ".join([line.strip()] * 5) + "</td></tr>" for _ in range(3))
        table = GOOD.replace(BADGE_ROW, '<div align="center"><table>' + rows + "</table></div>\n")
        self.assertEqual(self.header_errors(table), [])

    def test_header_banner_below_the_badges_is_late(self):
        # #322 gap 1: the banner under the title and the badges
        late = GOOD.replace(BANNER, "").replace(BADGE_ROW, BADGE_ROW + "\n" + BANNER)
        self.assertTrue(any("banner" in e for e in self.header_errors(late)))
        no_badges = GOOD.replace(BANNER, "").replace(BADGE_ROW, BANNER)
        self.assertTrue(any("banner" in e for e in self.header_errors(no_badges)))

    def test_header_logo_inside_the_title_is_not_a_late_banner(self):
        logo = GOOD.replace('<h1 align="center">Project</h1>',
                            '<h1 align="center"><img src="docs/assets/header.png" alt="logo" width="40"> Project</h1>')
        self.assertEqual(self.header_errors(logo.replace(BANNER, "")), [])

    def test_header_title_centred_by_a_wrapper_or_unquoted(self):
        for title in ('<div align="center"><h1>Project</h1></div>', "<h1 align=center>Project</h1>"):
            self.assertEqual(self.header_errors(GOOD.replace('<h1 align="center">Project</h1>', title)), [], title)

    def test_header_support_row_and_badge_table_are_centred_blocks(self):
        # house style: the coffee badge on its own centred row; an app's badges in a centred table
        coffee = ('<p align="center"><a href="https://buymeacoffee.com/x"><img alt="Buy me a coffee" '
                  'src="https://img.shields.io/badge/coffee-support-yellow"></a></p>\n')
        self.assertEqual(self.header_errors(GOOD.replace(BADGE_ROW, BADGE_ROW + "\n" + coffee)), [])
        table = ('<div align="center">\n<table><tr><td>' + BADGE_ROW.splitlines()[1].strip()
                 + "</td></tr></table>\n</div>\n")
        self.assertEqual(self.header_errors(GOOD.replace(BADGE_ROW, table)), [])

    def test_header_badge_in_a_comment_does_not_count(self):
        hidden = GOOD.replace(BADGE_ROW, BADGE_ROW + "<!-- ![x](https://img.shields.io/badge/x-1-blue) -->\n")
        self.assertEqual(self.header_errors(hidden), [])

    def test_header_markdown_link_and_shared_link_count_as_linked(self):
        md = GOOD.replace(BADGE_ROW, '<p align="center">\n\n[![CI](https://github.com/o/r/actions/workflows/ci.yml/'
                          'badge.svg)](https://github.com/o/r/actions/workflows/ci.yml)\n\n</p>\n')
        self.assertEqual(self.header_errors(md), [])
        two = GOOD.replace(BADGE_ROW, '<p align="center"><a href="Package.swift"><img alt="a" '
                           'src="https://img.shields.io/badge/a-1-blue"> <img alt="b" '
                           'src="https://img.shields.io/badge/b-1-blue"> Swift</a></p>\n')
        self.assertEqual(self.header_errors(two), [])

    def test_header_licence_link_forms(self):
        line = '<p align="center"><sub>license <a href="LICENSE">MIT</a></sub></p>'
        for target in ("https://github.com/o/r/blob/main/LICENSE", "COPYING", "LICENSE-MIT", "./LICENSE.md"):
            text = GOOD.replace(line, line.replace('href="LICENSE"', f'href="{target}"'))
            self.assertEqual(self.header_errors(text), [], target)
        self.assertTrue(self.header_errors(GOOD.replace(line, line.replace('href="LICENSE"', 'href="NOTICE"'))))

    def test_header_rules_are_switched_off_one_by_one(self):
        gone = GOOD.replace('<p align="center"><sub>license <a href="LICENSE">MIT</a></sub></p>\n', "")
        self.assertEqual(self.header_errors(gone, {"readme": {"header": {"licence": False}}}), [])
        plain = GOOD.replace('<h1 align="center">Project</h1>', "# Project")
        self.assertTrue(self.header_errors(plain, {"readme": {"header": {"licence": False}}}))
        with self.assertRaisesRegex(ValueError, "header"):
            rc.check(self.project(config={"readme": {"header": {"licence": "no"}}}))
        with self.assertRaisesRegex(ValueError, "header"):
            rc.check(self.project(config={"readme": {"header": {"logo": False}}}))

    def test_header_check_can_be_switched_off(self):
        plain = GOOD.replace('<h1 align="center">Project</h1>', "# Project").replace(
            BADGE_ROW, "![Swift](https://img.shields.io/badge/Swift-6.2-F05138)\n")
        self.assertNotEqual(self.header_errors(plain), [])
        self.assertEqual(self.header_errors(plain, {"readme": {"header": False}}), [])

    def test_missing_image_file_and_alt_are_reported(self):
        errors = rc.check(self.project(GOOD + "\n![](docs/images/absent.png)\n"))
        self.assertTrue(any("not found" in e for e in errors))
        self.assertTrue(any("alternative text" in e for e in errors))

    def test_image_outside_the_repository_is_reported(self):
        self.assertTrue(any("not found" in e for e in rc.check(self.project(GOOD + "\n![x](../../etc/passwd)\n"))))

    def test_architecture_needs_its_excalidraw_source(self):
        root = self.project()
        (root / "docs/diagrams/architecture.excalidraw").unlink()
        self.assertTrue(any("Excalidraw" in e for e in rc.check(root)))
        (root / ".harness").mkdir()
        (root / ".harness/config.json").write_text('{"readme": {"architecture": "any"}}', encoding="utf-8")
        self.assertEqual(rc.check(root), [])

    def test_progress_block_needs_markers_and_a_table(self):
        no_block = GOOD.replace("<!-- harness:begin progress -->\n", "")
        self.assertTrue(any("progress block missing" in e for e in rc.check(self.project(no_block))))
        empty = GOOD.replace("| LOT-001 | 🟢 delivered |\n", "")
        self.assertTrue(any("without a table" in e for e in rc.check(self.project(empty))))

    def test_former_progress_markers_are_not_recognised(self):
        old = GOOD.replace("harness:begin progress", "harness:begin avancement") \
                  .replace("harness:end progress", "harness:end avancement")
        errors = rc.check(self.project(old))
        self.assertEqual(len(errors), 1)
        self.assertIn("<!-- harness:begin progress -->", errors[0])

    def test_english_headings_are_detected(self):
        for heading in ("Installation", "Quick start", "Quickstart", "Getting started", "Usage", "Using the tool"):
            readme = GOOD.replace("## Getting started", "## " + heading)
            self.assertEqual(rc.check(self.project(readme)), [], heading)
        errors = rc.check(self.project(GOOD.replace("## Getting started", "## Run")))
        self.assertTrue(any("getting-started" in e for e in errors))

    def test_french_headings_stay_accepted(self):
        self.assertEqual(rc.check(self.project(FRENCH)), [])
        self.assertEqual(rc.check(self.project(FRENCH.replace("## Démarrage", "## Utilisation"))), [])

    def test_every_planned_lot_appears_in_the_progress_block(self):
        errors = rc.check(self.project(lots="| LOT-001 | engine |\n| LOT-002 | screen |\n"))
        self.assertEqual([e for e in errors if "LOT-002" in e and "LOT-001" not in e.split(":")[-1]], errors)
        self.assertEqual(len(errors), 1)

    def test_generated_block_with_a_lots_column_only_warns_about_lots_without_issue(self):
        block = GOOD.replace("| Lot | State |\n|---|---|\n| LOT-001 | 🟢 delivered |",
                             "| Lot | State | Done | Lots | Issue / PR |\n|---|---|---|---|---|\n"
                             "| M1 | 🟢 shipped | 1/1 | LOT-001 | [#1](https://github.com/a/b/issues/1) |")
        warnings = []
        errors = rc.check(self.project(block, lots="| LOT-001 | a |\n| LOT-002 | b |\n"), warnings=warnings)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("LOT-002", warnings[0])

    def warnings_for(self, block, config=None):
        table = "| Lot | State |\n|---|---|\n| LOT-001 | 🟢 delivered |\n"
        warnings = []
        self.assertEqual(rc.check(self.project(GOOD.replace(table, block), config), warnings=warnings), [])
        return warnings

    def test_block_written_by_the_generator_does_not_warn(self):
        # The real renderer, so that a change of its format turns this test red
        spec = importlib.util.spec_from_file_location("readme_progress", ROOT / "scripts" / "readme-progress.py")
        rp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rp)
        row = {"issue": 1, "title": "Engine | core", "url": "https://github.com/a/b/issues/1", "state": "⚪ to do",
               "done": 0, "total": 2, "lots": [], "pulls": [(3, "https://github.com/a/b/pull/3")]}
        for name, rows, kind in (("lot", [row], "lot"), ("lots column", [dict(row, lots=["LOT-001"]), row], "lot"),
                                 ("flagged", [dict(row, state="🔵 in progress (1 waiting) ⚠ #4: no status label")], "lot"),
                                 ("on hold", [dict(row, state="⏸ on hold")], "lot"),
                                 ("milestone", [row, dict(row, state="⚠ no issue", total=0)], "milestone"),
                                 ("nothing", [], "milestone")):
            with self.subTest(name):
                self.assertEqual(self.warnings_for("\n" + rp.render(rows, kind)), [])

    def test_hand_written_block_warns_without_failing(self):
        link = "[#1](https://github.com/a/b/issues/1)"
        head = "| Lot | State | Done | Issue / PR |\n|---|---|---|---|\n"
        for name, block in (("other columns", "| Step | State |\n|---|---|\n| M1 | ⚪ to do |\n"),
                            ("count typed in words", head + f"| M1 | ⚪ to do | most | {link} |\n"),
                            ("state of its own", head + f"| M1 | started | 1/2 | {link} |\n"),
                            ("no link", head + "| M1 | ⚪ to do | 1/2 | #1 |\n"),
                            ("text beside the table", head + f"| M1 | ⚪ to do | 0/2 | {link} |\n\nAlmost there.\n")):
            with self.subTest(name):
                warnings = self.warnings_for(block)
                self.assertEqual(len(warnings), 1, warnings)
                self.assertIn("not written by readme-progress.py", warnings[0])

    def test_manual_progress_keeps_the_block_and_drops_the_warning(self):
        table = "| Capability | Status |\n|---|---|\n| Sync | 🟢 in service |\n"
        manual = {"readme": {"progress": "manual"}}
        self.assertEqual(self.warnings_for(table, manual), [])
        self.assertTrue(any("without a table" in e for e in rc.check(self.project(
            GOOD.replace("| LOT-001 | 🟢 delivered |\n", ""), manual))))
        for typo in ("Manual", "hand", None, 1):
            with self.subTest(typo), self.assertRaisesRegex(ValueError, "readme.progress"):
                rc.check(self.project(config={"readme": {"progress": typo}}))

    def test_contributing_needs_section_file_and_link(self):
        self.assertTrue(any("Contributing" in e for e in rc.check(self.project(GOOD.split("## Contributing")[0]))))
        root = self.project()
        (root / "CONTRIBUTING.md").unlink()
        self.assertTrue(any("CONTRIBUTING.md: missing" in e for e in rc.check(root)))

    def test_each_point_can_be_switched_off(self):
        bare = "# Project\n\nNothing else.\n"
        off = {"badges": False, "header": False, "image": False, "architecture": False, "progress": False,
               "quickstart": False, "contributing": False}
        self.assertEqual(rc.check(self.project(bare, {"readme": off})), [])
        self.assertEqual(rc.check(self.project(bare, {"readme": False})), [])
        self.assertEqual(len(rc.check(self.project(bare))), 8)   # header: title and licence line

    def test_unknown_setting_is_refused(self):
        with self.assertRaises(ValueError):
            rc.check(self.project(config={"readme": {"badge": False}}))

    def test_unknown_architecture_value_is_refused(self):
        # "ascii" was read as "excalidraw" and reported a missing Excalidraw diagram (#303)
        with self.assertRaisesRegex(ValueError, "architecture"):
            rc.check(self.project(config={"readme": {"architecture": "ascii"}}))
        self.assertEqual(rc.check(self.project(config={"readme": {"architecture": "any"}})), [])
        self.assertEqual(rc.check(self.project(config={"readme": {"architecture": True}})), [])
        for value in (None, "", 1, 0):   # null and "" switched it off before; 1 and 0 are not booleans
            with self.assertRaisesRegex(ValueError, "architecture"):
                rc.check(self.project(config={"readme": {"architecture": value}}))

    def test_images_in_html_comments_are_ignored(self):
        # a banner slot kept commented until the image exists is not an image (#303)
        commented = GOOD + '\n<!--\n<img src="docs/assets/header.png" alt="">\n-->\n'
        self.assertEqual(rc.check(self.project(commented)), [])

    def test_comment_opener_in_inline_code_does_not_hide_images(self):
        text = GOOD.replace("> One sentence.", "> One sentence. Use `<!--` to open a comment.")
        self.assertEqual(rc.check(self.project(text)), [])

    def test_backtick_in_a_comment_or_escaped_does_not_hide_images(self):
        # A backtick inside a comment, or an escaped one, must not pair with a later one and swallow an image
        for prefix in ("<!-- ` -->", "\\`"):
            text = GOOD.replace("> One sentence.", f"> One sentence. {prefix} ![shot](docs/images/missing.png) `x`")
            self.assertTrue(any("missing.png" in e for e in rc.check(self.project(text))), prefix)

    def test_images_in_code_blocks_are_ignored(self):
        fenced = GOOD + "\n```markdown\n![](docs/images/example.png)\n```\n"
        self.assertEqual(rc.check(self.project(fenced)), [])

    def missing_reported(self, extra):
        return any("missing.png" in e for e in rc.check(self.project(GOOD + extra)))

    def test_multi_backtick_code_span(self):
        # CommonMark: the closing run has the length of the opening one, an inner backtick opens nothing (#314)
        self.assertTrue(self.missing_reported("\n``x ` y`` [shot](docs/images/x.md) ![shot](docs/images/missing.png) `z`\n"))
        self.assertFalse(self.missing_reported("\n``x ` ![shot](docs/images/missing.png)``\n"))
        self.assertTrue(self.missing_reported("\n`` unpaired ![shot](docs/images/missing.png)\n"))

    def test_unclosed_comment_or_fence_hides_the_rest_of_the_file(self):
        image = "![shot](docs/images/missing.png)\n"
        for opener in ("<!--", "  <!-- note", "```", "~~~markdown", "````\n```"):
            with self.subTest(opener):
                self.assertFalse(self.missing_reported(f"\n{opener}\n{image}"))
        # in the middle of a line, neither opens anything
        for text in ("Type <!-- to comment.", "Fence with ``` here."):
            with self.subTest(text):
                self.assertTrue(self.missing_reported(f"\n{text}\n{image}"))
        # a closed tilde fence hides its content only
        self.assertFalse(self.missing_reported(f"\n~~~\n{image}~~~\n"))
        self.assertTrue(self.missing_reported(f"\n~~~\n```\n~~~\n{image}"))

    def test_escaped_backslash_does_not_escape_the_backtick(self):
        self.assertFalse(self.missing_reported("\n\\\\`![shot](docs/images/missing.png)`\n"))

    def test_a_fence_opened_on_a_list_marker_line_is_a_fence(self):
        image = "![shot](docs/images/missing.png)\n"
        for marker, pad in (("- ", "  "), ("* ", "  "), ("1. ", "   "), ("> - ", ">   "), ("- - ", "    ")):
            with self.subTest(marker):
                block = f"\n{marker}```bash\n{pad}run\n{pad}```\n"
                self.assertTrue(self.missing_reported(f"{block}\n{image}"))
                self.assertFalse(self.missing_reported(f"\n{marker}```\n{pad}{image}{pad}```\n"))
        # never closed: GitHub ends it with the list, so it does not hide the rest of the file
        self.assertTrue(self.missing_reported(f"\n- ```\n  run\n\n{image}"))

    def test_the_edges_of_a_fence_and_of_a_code_span(self):
        image = "![shot](docs/images/missing.png)"
        # a backtick fence has no backtick in its info string: such a line opens nothing
        self.assertTrue(self.missing_reported(f"\n``` not a `fence`\n{image}\n"))
        # a closing fence has nothing after it
        self.assertFalse(self.missing_reported(f"\n```\n``` js\n{image}\n```\n"))
        # a run of backticks pairs only as a whole, with a run of the same length
        self.assertTrue(self.missing_reported(f"\n`` {image} `\n"))
        self.assertTrue(self.missing_reported(f"\n` {image} ``\n"))

    def test_seeded_template_badge_placeholders_are_all_listed(self):
        # LESSONS L01: a placeholder that the replacement comment does not list survives adoption
        text = (ROOT / "templates/README.md.template").read_text(encoding="utf-8")
        comment = re.search(r"<!-- Technology badges:.*?-->", text, re.S)
        row = re.search(r'<p align="center">.*?</p>', text[comment.end():], re.S).group(0)
        self.assertNotIn("ci.yml", row)
        placeholders = set(re.findall(r"[A-Z][A-Z_]+(?:-{1,2}ID)?", row)) - {"CI", "LICENSE"}
        missing = [p for p in sorted(placeholders) if p.replace("--", "-") not in comment.group(0)]
        self.assertEqual(missing, [])

    def test_harness_readme_and_seeded_template_meet_the_standard(self):
        warnings = []
        self.assertEqual(rc.check(ROOT, warnings=warnings), [])
        self.assertEqual(warnings, [])
        root = self.project((ROOT / "templates/README.md.template").read_text(encoding="utf-8"))
        (root / "docs/LOTS.md").write_text("LOT-001\n", encoding="utf-8")
        self.assertEqual(rc.check(root), [])


    def test_seeded_template_follows_the_house_style(self):
        # #303: centred title, linked badges on one centred row, "How it works", a source map
        text = (ROOT / "templates/README.md.template").read_text(encoding="utf-8")
        self.assertIn('<h1 align="center">', text)
        self.assertNotRegex(text, r"(?m)^!\[[^\]]*\]\(https://img\.shields\.io")   # no bare Markdown badge line
        self.assertIn("## How it works", text)
        self.assertNotIn("## Architecture", text)
        self.assertIn("<!-- readme:begin sitemap -->", text)
        self.assertIn("<!-- readme:end sitemap -->", text)

if __name__ == "__main__":
    unittest.main()
