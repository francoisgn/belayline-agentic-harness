"""Tests of the "Test plan (TDD)" field (#220, #226): every place an intent is written carries an explicit test
plan, written before the code, required on the feature, bug and task forms ("Not applicable (<reason>)" allowed on a
task), and the issue steward asks for it on an issue that skipped the form.

The forms are read as YAML, not with a regex (#226). The standard library has no YAML reader and the harness takes no
dependency (CONTRIBUTING.md), so `load_yaml` below reads the subset the issue forms use (block mappings and
sequences, flow sequences, plain and quoted scalars, literal blocks) and raises on anything else: a form that starts
using another construct fails here instead of being misread."""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
TEMPLATE_FORMS = "templates/.github/ISSUE_TEMPLATE"
FORM_DIRS = (TEMPLATE_FORMS, ".github/ISSUE_TEMPLATE")
NOT_A_FORM = "config.yml"
# Per form: the field just before the test plan (the acceptance criteria, or the steps of a bug) and a field that
# must come after it (the definition of done, or what stands for it on that form).
POSITION = {"feature.yml": ("proposal", "done"), "bug.yml": ("steps", "success"), "task.yml": ("scope", "errors")}

KEY_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*):(?:[ ]+(.*))?$")
NUMBER_RE = re.compile(r"[-+]?[0-9][0-9_.eE+-]*")
UNSUPPORTED_START = tuple("&*!{}>|%@`?#,]") + ("- ",)


class YamlSubsetError(ValueError):
    pass


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def _strip_comment(text, number):
    """The line without its comment. A quote opens only at the start of a value, as in YAML."""
    quote, index = None, 0
    while index < len(text):
        char = text[index]
        if quote == "'" and text[index:index + 2] == "''" or quote == '"' and char == "\\":
            index += 1  # an escaped quote, or the character a backslash escapes
        elif quote:
            quote = None if char == quote else quote
        elif char in "\"'" and (index == 0 or text[index - 1] in " [,"):
            quote = char
        elif char == "#" and (index == 0 or text[index - 1] == " "):
            return text[:index].rstrip()
        index += 1
    if quote:
        raise YamlSubsetError(f"line {number}: a quote is left open (or a plain scalar holds one after a space)")
    return text.rstrip()


def _split_flow(inner, number):
    items, current, quote, depth, index = [], "", None, 0, 0
    while index < len(inner):
        char = inner[index]
        if quote == "'" and inner[index:index + 2] == "''" or quote == '"' and char == "\\":
            current += inner[index:index + 2]
            index += 1
        elif quote:
            current += char
            quote = None if char == quote else quote
        elif char in "\"'" and not current.strip():
            quote = char
            current += char
        elif char in "[]{}":
            raise YamlSubsetError(f"line {number}: nested flow collection")
        elif char == "," and depth == 0:
            items.append(current.strip())
            current = ""
        else:
            depth += (char == "(") - (char == ")")
            current += char
        index += 1
    last = current.strip()
    if "" in items or (items and not last):
        raise YamlSubsetError(f"line {number}: empty item in a flow sequence")
    return items + ([last] if last else [])


def _scalar(text, number):
    if text.startswith('"'):
        if len(text) < 2 or not text.endswith('"'):
            raise YamlSubsetError(f"line {number}: malformed double quote")
        try:
            return json.loads(text)
        except ValueError as error:
            raise YamlSubsetError(f"line {number}: escape outside the subset ({error})") from None
    if text.startswith("'"):
        if len(text) < 2 or not text.endswith("'") or "'" in text[1:-1].replace("''", ""):
            raise YamlSubsetError(f"line {number}: malformed single quote")
        return text[1:-1].replace("''", "'")
    if text.startswith("["):
        if not text.endswith("]"):
            raise YamlSubsetError(f"line {number}: flow sequence on several lines")
        return [_scalar(item, number) for item in _split_flow(text[1:-1], number)]
    if text.startswith(UNSUPPORTED_START) or text == "-" or ": " in text or text.endswith(":"):
        raise YamlSubsetError(f"line {number}: outside the subset: {text!r}")
    if text in ("true", "false"):
        return text == "true"
    if text.lower() in ("null", "~", "true", "false") or NUMBER_RE.fullmatch(text):
        raise YamlSubsetError(f"line {number}: typed scalar outside the subset: {text!r}")
    return text


def load_yaml(text):
    """The document as dicts, lists, strings and booleans. Raises YamlSubsetError on a duplicate key, a tab in the
    indentation, or a construct outside the subset described at the top of this file."""
    raw = text.replace("\r\n", "\n").split("\n")
    position = 0

    def peek():
        """(indent, content, line number) of the next line that is not blank or a comment; None at the end."""
        nonlocal position
        while position < len(raw):
            line = raw[position]
            if "\t" in line[:len(line) - len(line.lstrip())]:
                raise YamlSubsetError(f"line {position + 1}: tab in the indentation")
            line = _strip_comment(line, position + 1)
            if line.strip():
                return len(line) - len(line.lstrip(" ")), line.strip(), position + 1
            position += 1
        return None

    def literal(parent_indent):
        nonlocal position
        lines, indent = [], None
        while position < len(raw):
            line = raw[position]
            if line.strip():
                current = len(line) - len(line.lstrip(" "))
                if current <= parent_indent:
                    break
                indent = current if indent is None else indent
                if current < indent or "\t" in line[:current + 1]:
                    raise YamlSubsetError(f"line {position + 1}: literal block dedented or indented with a tab")
            lines.append(line)
            position += 1
        while lines and not lines[-1].strip():
            lines.pop()
        return "".join(line[indent or 0:] + "\n" for line in lines)

    def mapping_entry(target, content, indent, number):
        nonlocal position
        match = KEY_RE.match(content)
        if not match:
            raise YamlSubsetError(f"line {number}: not a `key: value` pair: {content!r}")
        key, rest = match.group(1), match.group(2)
        if key in target:
            raise YamlSubsetError(f"line {number}: duplicate key {key!r}")
        position += 1
        if not rest:
            following = peek()
            if following is None or following[0] <= indent:
                raise YamlSubsetError(f"line {number}: key {key!r} without a value")
            target[key] = block(following[0])
        elif rest == "|":
            target[key] = literal(indent)
        else:
            target[key] = _scalar(rest, number)

    def block(indent):
        nonlocal position
        if peek()[1].startswith("- "):
            result = []
            while (line := peek()) and line[0] == indent:
                if not line[1].startswith("- "):
                    raise YamlSubsetError(f"line {line[2]}: mapping key in a sequence")
                content = line[1][2:].strip()
                if KEY_RE.match(content):
                    # "- key: value" opens a mapping whose keys are aligned two columns further.
                    item, item_indent = {}, indent + 2
                    raw[position] = " " * item_indent + content
                    while (entry := peek()) and entry[0] == item_indent and not entry[1].startswith("- "):
                        mapping_entry(item, entry[1], item_indent, entry[2])
                else:
                    position += 1
                    item = _scalar(content, line[2])
                result.append(item)
        else:
            result = {}
            while (line := peek()) and line[0] == indent:
                if line[1].startswith("- ") or line[1] == "-":
                    raise YamlSubsetError(f"line {line[2]}: sequence item in a mapping")
                mapping_entry(result, line[1], indent, line[2])
        trailing = peek()
        if trailing and trailing[0] > indent:
            raise YamlSubsetError(f"line {trailing[2]}: unexpected indentation")
        return result

    first = peek()
    if first is None:
        raise YamlSubsetError("empty document")
    if first[0] != 0 or first[1].startswith(("---", "...")):
        raise YamlSubsetError(f"line {first[2]}: document markers and an indented root are outside the subset")
    document = block(0)
    if peek() is not None:
        raise YamlSubsetError(f"line {peek()[2]}: content after the document")
    return document


def form_paths():
    return [path for folder in FORM_DIRS for path in sorted((ROOT / folder).glob("*.y*ml"))
            if path.name != NOT_A_FORM]


def field_ids(form):
    """The ids of the inputs of a form, in order (a `markdown` block has no id)."""
    return [entry["id"] for entry in form["body"] if "id" in entry]


def template_form(name):
    return load_yaml(read(f"{TEMPLATE_FORMS}/{name}"))


def field(name, field_id):
    found = [entry for entry in template_form(name)["body"] if entry.get("id") == field_id]
    return found[0] if len(found) == 1 else {}


class YamlSubsetTests(unittest.TestCase):
    SAMPLE = (
        "# a comment\n"
        "name: Bug\n"
        'labels: ["type: bug", "status: needs-triage"]\n'
        "body:\n"
        "  - type: markdown\n"
        "    attributes:\n"
        "      value: |\n"
        "        First line: kept. # not a comment\n"
        "\n"
        "          Third line, indented.\n"
        "  - type: dropdown\n"
        "    id: priority   # trailing comment\n"
        "    attributes:\n"
        "      label: Triage sets the `priority:` label, isn't it.\n"
        "      description: 'It''s \"quoted\": yes # kept'\n"
        '      placeholder: "a \\"b\\" #1"\n'
        "      options: [critical (data loss, crash), high, 'it''s, one', \"a, \\\"b\\\"\"]\n"
        "    validations:\n"
        "      required: true\n")

    def test_reads_the_constructs_of_an_issue_form(self):
        self.assertEqual(load_yaml(self.SAMPLE), {
            "name": "Bug",
            "labels": ["type: bug", "status: needs-triage"],
            "body": [
                {"type": "markdown",
                 "attributes": {"value": "First line: kept. # not a comment\n\n  Third line, indented.\n"}},
                {"type": "dropdown", "id": "priority",
                 "attributes": {"label": "Triage sets the `priority:` label, isn't it.",
                                "description": 'It\'s "quoted": yes # kept',
                                "placeholder": 'a "b" #1',
                                "options": ["critical (data loss, crash)", "high", "it's, one", 'a, "b"']},
                 "validations": {"required": True}},
            ]})

    def test_duplicate_key_is_an_error(self):
        for text in ("body:\n  - type: input\n    id: a\n    id: b\n", "name: a\nname: b\n"):
            with self.subTest(text=text), self.assertRaises(YamlSubsetError):
                load_yaml(text)

    def test_only_true_and_false_are_booleans(self):
        # YAML 1.2 core schema: `off`, `on`, `yes`, `no` are strings (fork-change.yml has `id: off`). A YAML 1.1
        # reader makes them booleans; this reader does not tell which one GitHub uses.
        self.assertEqual(load_yaml("a: off\nb: yes\nc: false\nd: true\n"),
                         {"a": "off", "b": "yes", "c": False, "d": True})

    def test_constructs_outside_the_subset_are_refused(self):
        for text in ("a: &anchor b\n", "a: >\n  folded\n", "a: {b: c}\n", "a:\n\tb: c\n", "a: b: c\n", "a: 1\n",
                     "a: null\n", "a: True\n", "a: 'open\n", "a: [b,\n  c]\n", "---\na: b\n", "a:\n", "a: b\n  c: d\n",
                     "a:\n  - b\n  c: d\n", "- a\nb: c\n", "a: !!str b\n", "a: |-\n  b\n", "a: \"\\x41\"\n",
                     "a: [b, [c]]\n", "a: [b,, c]\n", "a: b 'c\n", "a:\n  b: c\n d: e\n", "a b\n", "", "# only\n"):
            with self.subTest(text=text), self.assertRaises(YamlSubsetError):
                load_yaml(text)


class IssueFormTests(unittest.TestCase):
    def test_every_form_is_read_and_has_inputs(self):
        self.assertLessEqual(set(POSITION), {path.name for path in form_paths()})
        for path in form_paths():
            with self.subTest(form=str(path.relative_to(ROOT))):
                form = load_yaml(path.read_text(encoding="utf-8"))
                self.assertIsInstance(form.get("name"), str)
                self.assertTrue(field_ids(form))

    def test_field_ids_are_unique_in_every_form(self):
        for path in form_paths():
            with self.subTest(form=str(path.relative_to(ROOT))):
                ids = field_ids(load_yaml(path.read_text(encoding="utf-8")))
                self.assertEqual(sorted(ids), sorted(set(ids)))


class TestPlanFieldTests(unittest.TestCase):
    def test_issue_forms_carry_the_field(self):
        for form in POSITION:
            with self.subTest(form=form):
                entry = field(form, "tests")
                self.assertEqual(entry.get("type"), "textarea")
                self.assertEqual(entry.get("attributes", {}).get("label"), "Test plan (TDD)")

    def test_field_is_required_on_feature_bug_and_task(self):
        for form in POSITION:
            with self.subTest(form=form):
                self.assertIs(field(form, "tests").get("validations", {}).get("required"), True)

    def test_field_follows_the_criteria_and_precedes_the_definition_of_done(self):
        for form, (before, after) in POSITION.items():
            with self.subTest(form=form):
                ids = field_ids(template_form(form))
                self.assertEqual(ids.count("tests"), 1)
                self.assertEqual(ids[ids.index("tests") - 1], before)
                self.assertIn(after, ids[ids.index("tests") + 1:])

    def test_task_allows_not_applicable(self):
        self.assertIn("Not applicable", field("task.yml", "tests").get("attributes", {}).get("description", ""))

    def test_intent_skill_writes_the_section(self):
        skill = read("plugins/harness/skills/intent/SKILL.md")
        self.assertIn("### Test plan (TDD)", skill)
        self.assertLess(skill.index("### Acceptance criteria"), skill.index("### Test plan (TDD)"))
        self.assertLess(skill.index("### Test plan (TDD)"), skill.index("### Definition of done"))

    def test_methodology_lists_the_section(self):
        self.assertIn("`### Test plan (TDD)`", read("docs/METHODOLOGY.md"))


def intent_list(path, start):
    """The sentence of `path` that lists the parts of the intent: from `start` to the next full stop or semicolon,
    line breaks folded, in lower case."""
    text = " ".join(read(path).split())
    begin = text.index(start)
    ends = [index for index in (text.find(". ", begin), text.find(";", begin)) if index != -1]
    return text[begin:min(ends, default=len(text))].lower()


class IntentListsTheTestPlanTests(unittest.TestCase):
    """The places that enumerate the intent (#226). An issue created with `gh` or the API skips the form, so the
    list an agent reads is what asks for the test plan."""

    PLACES = {
        "plugins/harness/agents/issue-steward.md": "**Intent**:",
        "docs/STEWARDS.md": "Usable intent:",
        "docs/ESSENTIALS.md": "carries the **intent**:",
        "docs/METHODOLOGY.md": "then the **intent** (§2 bis):",
    }

    def test_each_intent_list_names_the_test_plan(self):
        for path, start in self.PLACES.items():
            with self.subTest(path=path):
                listed = intent_list(path, start)
                self.assertIn("test plan", listed)
                self.assertIn("definition of done", listed)
                self.assertLess(listed.index("test plan"), listed.index("definition of done"))

    def test_steward_flags_an_issue_without_a_test_plan(self):
        steward = " ".join(read("plugins/harness/agents/issue-steward.md").split())
        step = steward[steward.index("**Intent**:"):steward.index("3. **Duplicates**")]
        self.assertIn("`### Test plan (TDD)`", step)
        self.assertIn("Not applicable (<reason>)", step)
        self.assertIn("skips the form", step)
        self.assertIn("what is missing", step)


if __name__ == "__main__":
    unittest.main()
