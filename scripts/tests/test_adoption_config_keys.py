"""Every `.harness/config.json` key a vendored script reads appears in docs/ADOPTION.md (the surface 1.0.0 freezes).

Keys are collected from the sources, not listed here: the top-level `config.get("x")` / `data.get("x")` reads of the
scripts that load the config, and the DEFAULTS dicts of the ones that have a section (merge gate, CI health, README).
A key may be documented in a row or a sentence of ADOPTION.md; the row can point to the section that explains it.
"""
import ast
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
ADOPTION = (ROOT / "docs" / "ADOPTION.md").read_text(encoding="utf-8")

# Scripts whose `config.get("x")` / `data.get("x")` is a read of a top-level config key (the others read API data).
CONFIG_READERS = ["scripts/merge-gate.py", "scripts/compliance-plan.py", "scripts/ghas-check.py",
                  "scripts/job-timeout.py", "scripts/pr-kpis.py", "scripts/readme-check.py",
                  "scripts/toolchain-parity.py", "scripts/xcodebuild-signing.py", "scripts/archive-artifact.py",
                  "scripts/orch-state.py", "plugins/harness/scripts/guard-git.py", "plugins/harness/scripts/session-start.sh"]
GET = re.compile(r"""\b(?:config|data|c)\.get\(\s*["']([a-z_]+)["']""")
# Fields of GitHub API objects the same scripts read with `data.get(...)` / `c.get(...)`: not configuration
API_FIELDS = {"author_association", "created_at", "in_reply_to_id", "parents", "pulls", "runs", "issues", "milestones"}
# Workflows that read the config with jq (`.merge_gate.status_check`)
JQ = re.compile(r"\.(merge_gate)\.([a-z_]+)")
SECTIONS_WITH_DEFAULTS = {"scripts/merge-gate.py": "DEFAULTS", "scripts/flow-metrics.py": "CI_DEFAULTS",
                          "scripts/readme-check.py": "DEFAULTS"}


def defaults_keys(path, name):
    for node in ast.parse((ROOT / path).read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return {k.value for k in node.value.keys}
    raise AssertionError(f"{name} not found in {path}")


def flow_metrics_top_keys():
    src = (ROOT / "scripts/flow-metrics.py").read_text(encoding="utf-8")
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "load_ci_config")
    return set(GET.findall(ast.get_source_segment(src, fn)))


class AdoptionConfigKeys(unittest.TestCase):
    def keys(self):
        found = set(flow_metrics_top_keys())
        for path in CONFIG_READERS:
            found |= set(GET.findall((ROOT / path).read_text(encoding="utf-8")))
        for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            found |= {m[1] for m in JQ.findall(wf.read_text(encoding="utf-8"))}
        found -= API_FIELDS
        for path, name in SECTIONS_WITH_DEFAULTS.items():
            found |= defaults_keys(path, name)
        return found

    def test_collects_something(self):
        self.assertTrue({"merge_gate", "bypass_label", "ci_health", "compliance"} <= self.keys())

    def test_every_key_is_in_adoption(self):
        missing = sorted(k for k in self.keys() if not re.search(rf"\b{re.escape(k)}\b", ADOPTION))
        self.assertEqual(missing, [], "config keys read by a vendored script but absent from docs/ADOPTION.md")

    def test_prose_only_keys_are_said_so(self):
        for key in ("branch_model", "language"):
            self.assertTrue(re.search(rf"`{key}`[^\n]*(prose|agents)", ADOPTION), f"`{key}` not said to be read by prose/agents only")


if __name__ == "__main__":
    unittest.main()
