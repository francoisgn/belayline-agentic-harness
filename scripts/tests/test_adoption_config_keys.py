"""Every `.harness/config.json` key a script or workflow reads appears in docs/ADOPTION.md (the surface 1.0.0 freezes).

Nothing is listed by hand: the readers are the scripts and workflows whose source mentions `config.json`; the keys are
their `config.get("x")` / `data.get("x")` / `section.get("x")` / `gate.get("x")` reads, the keys of their `*DEFAULTS`
dicts and the `jq` reads of the config (`.merge_gate.status_check`). A key is documented when its name appears in
docs/ADOPTION.md, in a row of the config table or a sentence that points to the section explaining it.
"""
import ast
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
ADOPTION = (ROOT / "docs" / "ADOPTION.md").read_text(encoding="utf-8")

READER_GLOBS = ["scripts/*.py", "scripts/*.sh", "scripts/diagrams/*.py", "plugins/harness/scripts/*",
                ".github/workflows/*.yml", "templates/.github/workflows/*.yml"]
# Names the readers give to the config or to one of its sections
GET = re.compile(r"""\b(?:config|cfg|conf|data|c|section|gate|custom|ci)\.get\(\s*["']([a-z_]+)["']""")
LOADS_GET = re.compile(r"""json\.loads?\([^\n]*\)\.get\(\s*["']([a-z_]+)["']""")   # json.loads(...).get("readme", {})
SECTION_CONST = re.compile(r"""^SECTION\s*=\s*["']([a-z_]+)["']""", re.M)   # SECTION = "toolchain_parity"
JQ = re.compile(r"""jq\b[^\n]*?['"]\.([a-z_]+(?:\.[a-z_]+)*)""")
# Fields of GitHub API objects the same readers fetch with `data.get(...)` / `c.get(...)`: not configuration
API_FIELDS = {"author_association", "commit_id", "created_at", "original_commit_id", "in_reply_to_id", "parents", "pulls", "runs", "issues", "milestones", "user"}
API_FIELDS |= {"access_token"}   # Anthropic token exchange response (`engine: api` step of the workflows)
# Keys of a script's own report or internal dict, read with the same `.get`: not configuration (`batch_prefix` is
# `batches.prefix` copied into the merge gate's settings)
INTERNAL = {"error", "runs_cut", "url", "mark_done", "open_fold", "batch_prefix"}


def readers():
    for pattern in READER_GLOBS:
        for path in sorted(ROOT.glob(pattern)):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                if "config.json" in text:
                    yield path, text


def defaults_keys(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set()
    found = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict) and \
                any(getattr(t, "id", "").endswith("DEFAULTS") for t in node.targets):
            found |= {k.value for k in node.value.keys if isinstance(k, ast.Constant)}
    return found


def config_keys():
    found = set()
    for path, text in readers():
        found |= set(GET.findall(text)) | set(LOADS_GET.findall(text)) | set(SECTION_CONST.findall(text)) | defaults_keys(text)
        for dotted in JQ.findall(text):
            found |= set(dotted.split("."))
    return found - API_FIELDS - INTERNAL


class AdoptionConfigKeys(unittest.TestCase):
    def test_collects_the_known_keys(self):
        self.assertTrue({"merge_gate", "bypass_label", "status_check", "ci_health", "long_job_minutes", "readme",
                         "badges", "compliance", "integration_branch", "protected_branches"} <= config_keys())

    def test_every_key_is_in_adoption(self):
        missing = sorted(k for k in config_keys() if not re.search(rf"`[^`\n]*\b{re.escape(k)}\b[^`\n]*`", ADOPTION))
        self.assertEqual(missing, [], "config keys read by a script or workflow but absent from docs/ADOPTION.md")

    def test_prose_only_keys_are_said_so(self):
        for key in ("branch_model", "language"):
            self.assertTrue(re.search(rf"`{key}`[^\n]*(prose|agents)", ADOPTION), f"`{key}` not said prose-only")


if __name__ == "__main__":
    unittest.main()
