"""docs/SPEC.md agrees with the package, the tests, and the records it cites.

The item and annotation patterns are the ones specl's translator reads, so a
line the translator takes as an annotation is checked here and none is skipped.
"""

import ast
import re
from collections import Counter

import pytest

import weft
from weft.test._checkout import ROOT, needs_checkout

pytestmark = needs_checkout

SPEC = ROOT / "docs" / "SPEC.md"

ITEM = re.compile(r"^-\s+([A-Z]+\d+(?:\.\d+)*)\.?\s", re.MULTILINE)
ANNOTATION = re.compile(
    r"^(?:\s{2,}|\t)-\s+(implementation|verifiedBy)\s*:(.*)$", re.MULTILINE | re.IGNORECASE
)
IMPLEMENTATION_VALUES = ("not-started", "in-progress", "implemented", "verified")
BUILT = IMPLEMENTATION_VALUES[1:]

DECISIONS = re.compile(r"\bdecisions?\s+(\d{4})(?:\s+(to|and)\s+(\d{4}))?", re.IGNORECASE)
OPEN_QUESTION = re.compile(r"\bOQ(\d+)\b")
RULES = re.compile(r"\brules?\s+(\d+)(?:\s+(to|and)\s+(\d+))?")


def spec_text():
    return SPEC.read_text(encoding="utf-8")


def requirements(text):
    """Return each requirement as (id, implementation values, verifiedBy values)."""
    section = text.split("\n# Requirements\n", 1)[1].split("\n# ", 1)[0]
    found = list(ITEM.finditer(section))
    ends = [match.start() for match in found[1:]] + [len(section)]
    items = []
    for match, end in zip(found, ends):
        annotations = [
            (key.lower(), value.strip())
            for key, value in ANNOTATION.findall(section[match.start() : end])
        ]
        items.append(
            (
                match.group(1),
                [value for key, value in annotations if key == "implementation"],
                [value for key, value in annotations if key == "verifiedby"],
            )
        )
    return items


def collected_tests(module):
    tree = ast.parse(module.read_text(encoding="utf-8"))
    names = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if node.name.startswith("test_"):
                names.add(node.name)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for member in node.body:
                if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
                    if member.name.startswith("test_"):
                        names.add(f"{node.name}::{member.name}")
    return names


def cited_numbers(pattern, text):
    numbers: set[int] = set()
    for match in pattern.finditer(text):
        first, joiner, last = (*match.groups(), None, None)[:3]
        if first and last and joiner and joiner.lower() == "to":
            numbers.update(range(int(first), int(last) + 1))
        else:
            numbers.update(int(number) for number in (first, last) if number)
    return numbers


def test_spec_version_is_the_package_version():
    version = re.search(r"^version: (\S+)$", spec_text(), re.MULTILINE)
    assert version is not None
    assert version.group(1) == weft.__version__


def test_item_identifiers_are_unique():
    counts = Counter(ITEM.findall(spec_text()))
    assert [identifier for identifier, count in counts.items() if count > 1] == []


def test_every_requirement_annotation_is_read():
    text = spec_text()
    read = sum(len(statuses) + len(tests) for _, statuses, tests in requirements(text))
    assert read == len(re.findall(r"implementation\s*:|verifiedBy\s*:", text, re.IGNORECASE))


def test_every_requirement_has_one_implementation_status_specl_accepts():
    for identifier, statuses, _ in requirements(spec_text()):
        assert len(statuses) == 1, identifier
        assert statuses[0] in IMPLEMENTATION_VALUES, identifier


def test_a_verified_requirement_names_a_test():
    for identifier, statuses, tests in requirements(spec_text()):
        if statuses == ["verified"]:
            assert tests, identifier


def test_a_requirement_with_a_test_is_at_least_in_progress():
    for identifier, statuses, tests in requirements(spec_text()):
        if tests:
            assert statuses and statuses[0] in BUILT, identifier


def test_every_verified_by_names_a_collected_test():
    references = [test for _, _, tests in requirements(spec_text()) for test in tests]
    assert references
    for reference in references:
        path, separator, name = reference.partition("::")
        assert separator and name, reference
        module = ROOT / path
        assert module.is_file(), reference
        assert name in collected_tests(module), reference


@pytest.mark.parametrize(
    ("pattern", "record"),
    [
        (DECISIONS, lambda number: any((ROOT / "docs/decisions").glob(f"{number:04d}-*.md"))),
        (
            OPEN_QUESTION,
            lambda number: (
                f"\n## OQ{number}. " in (ROOT / "docs/OPEN-QUESTIONS.md").read_text("utf-8")
            ),
        ),
        (
            RULES,
            lambda number: f"\n{number}. **" in (ROOT / "AGENTS.md").read_text("utf-8"),
        ),
    ],
    ids=["decisions", "open questions", "rules"],
)
def test_every_cited_record_exists(pattern, record):
    cited = cited_numbers(pattern, spec_text())
    assert cited
    assert sorted(number for number in cited if not record(number)) == []
