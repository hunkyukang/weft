"""The model of Weft in ``models/weft/`` checks, conforms, and agrees with docs/SPEC.md.

The model is the record of Weft's requirements (decision 0023), and
docs/SPEC.md is deprecated. While that file remains, the tests read it line by
line, refuse a line the model has no place for, and compare every item,
annotation value, and paragraph with the model as sysml-toolkit exports it.
They also compare the model's architecture with the modules of ``src/weft/``
and ``scripts/``.
"""

import ast
import re
from collections import Counter, defaultdict
from typing import Any

import pytest
from pyshacl import validate
from rdflib import RDF, URIRef
from rdflib.namespace import SH

from weft import profile
from weft.cli import COMMANDS
from weft.configuration import CONFIGURATION_FILE, read_configuration
from weft.markdown import cell, link, table_row
from weft.normative import derive, element_iris, resolve_trace_key, string_values, value_expression
from weft.projection import project
from weft.report import GAP_KINDS, Report, analyze, render_report, trace_key
from weft.test._checkout import ROOT, needs_checkout
from weft.test._model import WEFT, model_sources
from weft.vocabulary import OSLC_QM, OSLC_RM, PROFILE_PROPERTY

pytestmark = needs_checkout

SPEC = ROOT / "docs" / "SPEC.md"
ITEM = re.compile(r"^- (\S+) (.*)$")
ANNOTATION = re.compile(r"^  - (\w+): (.*)$")
GROUP = re.compile(r"^## (R\d+) (.*)$")
DECISIONS = re.compile(r"\bdecisions?\s+(\d{4})(?:\s+(to|and)\s+(\d{4}))?", re.IGNORECASE)
CASE_MESSAGE = "No verification case verifies the requirement."
PARSER_DIRECTIVE = "<!--specl: prose-->"
DEPRECATION = (
    "> **Deprecated.** The SysML v2 model in `models/weft/` is the record of Weft's "
    "requirements and architecture (decision 0023). A requirement is added or changed in the "
    "model. The tests in `src/weft/test/test_weft_model.py` keep this file in agreement with "
    "the model while the file remains."
)
SECTIONS = (
    "Intent",
    "Purpose",
    "Requirements",
    "Design Considerations",
    "User Stories",
    "Personas",
    "Agents",
)
IDENTIFIERS = {
    "Requirements": r"R\d+\.\d+",
    "Design Considerations": r"DN\d+",
    "User Stories": r"US\d+",
    "Personas": r"P\d+",
    "Agents": r"AG\d+",
}
ANNOTATION_KEYS = {
    "Requirements": {"priority", "implementation", "constrains", "acceptance", "verifiedBy"},
    "Design Considerations": set(),
    "User Stories": {"role", "benefit", "acceptance"},
    "Personas": {"prefLabel", "altLabel"},
    "Agents": {"prefLabel", "altLabel"},
}
FRONT_MATTER = {
    "spec_id": "specId",
    "title": "title",
    "spec_base": "specBase",
    "version": "version",
    "status": "status",
    "authors": "authors",
}
TRACE_KEYS = {"validatedBy", "trackedBy", "decidedBy"}
"""The features of ``TraceLinks`` a requirement binds."""
SATISFYING = ("implemented", "verified")
"""The implementation statuses whose requirements the constrained components satisfy; a
requirement of any other status is allocated to them."""
NOT_BUILT = ("weft.identityPatches", "weft.derivedShapes")
"""The components, by usage short name, that are not built: ``MODULE_OWNERS`` names neither, and
neither needs a verification case for a requirement with a test."""
MODULE_ROOTS = ("src/weft", "scripts")
TEST_DIRECTORY = "src/weft/test"
EXCLUDED_MODULES = {
    "src/weft/__init__.py": "holds the package's docstring and version, and no code",
}
MODULE_OWNERS = {
    "scripts/build_docs_pages.py": "Weft.Repository",
    "scripts/build_toolkit.py": "Weft.ToolkitBuild",
    "scripts/measurement.py": "Weft",
    "scripts/schema_table.py": "Weft",
    "src/weft/adapters.py": (
        "Weft.DictionaryAdapter Weft.IssueAdapter Weft.TestInventoryAdapter Weft.TestResultAdapter"
    ),
    "src/weft/cli.py": "Weft.Cli",
    "src/weft/configuration.py": "Weft",
    "src/weft/documentation.py": "Weft.Reports",
    "src/weft/holons.py": "Weft.Holons",
    "src/weft/intent.py": "Weft.IntentRunner",
    "src/weft/issues.py": "Weft.IssueAdapter",
    "src/weft/junit.py": "Weft",
    "src/weft/markdown.py": "Weft",
    "src/weft/metamodel.py": "Weft.Derivation",
    "src/weft/normative.py": "Weft.Derivation",
    "src/weft/ontology.py": "Weft.OntologyExport",
    "src/weft/profile.py": "Weft.Profile",
    "src/weft/projection.py": "Weft.Projection",
    "src/weft/pytest_plugin.py": "Weft.TestInventoryAdapter",
    "src/weft/reference.py": "Weft.Cli",
    "src/weft/refs.py": "Weft.Holons",
    "src/weft/report.py": "Weft.Reports",
    "src/weft/runner.py": "Weft.IntentRunner",
    "src/weft/service.py": "Weft.McpService",
    "src/weft/settings.py": "Weft.Cli",
    "src/weft/sources.py": "Weft.Holons",
    "src/weft/standard_library.py": "Weft.Cli",
    "src/weft/toolkit.py": "Weft.Derivation",
    "src/weft/versions.py": "Weft.Holons",
    "src/weft/vocabulary.py": "Weft",
}
"""The component definition, by short name, or the package, by name, that owns the part
usages typed by each module's definition."""
ENUMERATIONS = {
    "PriorityKind": {"MUST", "SHOULD"},
    "ImplementationKind": {"not-started", "in-progress", "implemented", "verified"},
}
STANDARD_LIBRARY_DEFINITION = ""
"""The name ``Model.metadata_names`` gives a usage of ``VerificationMethod``, whose definition
is in the standard library and not among the exported elements."""
REQUIREMENTS_FILE = "models/weft/requirements.sysml"
SPECIFICATION_FILE = "models/weft/specification.sysml"
SATISFACTION_FILE = "models/weft/satisfaction.sysml"
VERIFICATION_FILE = "models/weft/verification.sysml"
ARCHITECTURE_FILE = "models/weft/architecture.sysml"
Element = dict[str, Any]


class Item:
    """One item of docs/SPEC.md: its identifier, its text, and its annotations in order."""

    def __init__(self, identifier: str, text: str) -> None:
        self.identifier = identifier
        self.text = text
        self.annotations: list[tuple[str, str]] = []

    def values(self, key: str) -> list[str]:
        return [value for found, value in self.annotations if found == key]

    def names(self, key: str) -> list[str]:
        return [name for value in self.values(key) for name in value.split(", ")]


class Specification:
    """docs/SPEC.md: its front matter, its paragraphs, its section headings, and its items."""

    def __init__(self) -> None:
        self.front: dict[str, str] = {}
        self.created = ""
        self.deprecated = False
        self.prose: dict[str, list[str]] = {}
        self.groups: dict[str, str] = {}
        self.items: dict[str, list[Item]] = {}

    def requirements(self) -> dict[str, Item]:
        return {item.identifier: item for item in self.items["Requirements"]}


def read_specification(text: str | None = None) -> Specification:
    """Return docs/SPEC.md, or ``text`` in its place, as the model restates it.

    Raises:
        ValueError: A line is one the model has no place for.
    """
    lines = (SPEC.read_text(encoding="utf-8") if text is None else text).split("\n")
    spec = Specification()
    if lines[0] != "---":
        raise ValueError("docs/SPEC.md does not start with its front matter")
    end = lines.index("---", 1)
    for line in lines[1:end]:
        key, separator, value = line.partition(": ")
        if not separator or key not in FRONT_MATTER:
            raise ValueError(f"front matter line with no place in the model: {line!r}")
        spec.front[key] = value
    section = ""
    group = ""
    seen: set[str] = set()
    item: Item | None = None
    rest = iter(lines[end + 1 :])
    for line in rest:
        if not line.strip() or line == PARSER_DIRECTIVE:
            continue
        if line == "<!--specl":
            created, closing = next(rest), next(rest)
            if not created.startswith("created: ") or closing != "-->":
                raise ValueError(f"specl block with no place in the model: {created!r}")
            spec.created = created.removeprefix("created: ")
        elif line == DEPRECATION and not section and not spec.deprecated:
            spec.deprecated = True
        elif line.startswith("# "):
            section, item = line[2:], None
            if section not in SECTIONS:
                raise ValueError(f"section with no place in the model: {line!r}")
            spec.prose[section] = []
            spec.items[section] = []
        elif (found_group := GROUP.match(line)) and section == "Requirements":
            spec.groups[found_group[1]] = found_group[2]
            group = found_group[1]
        elif (found := ITEM.match(line)) and section in IDENTIFIERS:
            if not re.fullmatch(IDENTIFIERS[section], found[1]):
                raise ValueError(f"identifier with no place in the model: {line!r}")
            if section == "Requirements" and found[1].split(".")[0] != group:
                raise ValueError(f"requirement with no place in the model: {line!r}")
            if found[1] in seen:
                raise ValueError(f"repeated identifier with no place in the model: {line!r}")
            seen.add(found[1])
            item = Item(found[1], found[2])
            spec.items[section].append(item)
        elif (found := ANNOTATION.match(line)) and item is not None:
            if found[1] not in ANNOTATION_KEYS[section]:
                raise ValueError(f"annotation with no place in the model: {line!r}")
            item.annotations.append((found[1], found[2]))
        elif section in ("Intent", "Purpose") and not line.startswith(("-", " ", "#", "<")):
            spec.prose[section].append(line)
        else:
            raise ValueError(f"line with no place in the model: {line!r}")
    return spec


def cited_decisions(text):
    numbers: set[int] = set()
    for first, joiner, last in DECISIONS.findall(text):
        if joiner.lower() == "to":
            numbers.update(range(int(first), int(last) + 1))
        else:
            numbers.update(int(number) for number in (first, last) if number)
    return {f"{number:04d}" for number in numbers}


class Model:
    """The model's elements as sysml-toolkit exports them."""

    def __init__(self, elements: list[Element]) -> None:
        self.elements = elements
        self.index = {element["@id"]: element for element in elements}

    def get(self, reference: Element) -> Element:
        return self.index[reference["@id"]]

    def owned(self, owner: Element) -> Counter[str]:
        """Return how many elements of each metaclass ``owner`` owns directly."""
        return Counter(
            element["@type"]
            for element in self.elements
            if element.get("owner") and element["owner"]["@id"] == owner["@id"]
        )

    def metadata_names(self, owner: Element) -> list[str]:
        return sorted(
            self.index.get(member["metadataDefinition"]["@id"], {}).get("declaredName", "")
            for member in map(self.get, owner["ownedMember"])
            if member["@type"] == "MetadataUsage"
        )

    def named(self, qualified_name: str) -> Element:
        (element,) = [e for e in self.elements if e.get("qualifiedName") == qualified_name]
        return element

    def short_named(self, metaclass: str) -> dict[str, Element]:
        return {
            element["declaredShortName"]: element
            for element in self.elements
            if element["@type"] == metaclass and element.get("declaredShortName")
        }

    def members(self, owner: Element, metaclass: str) -> list[Element]:
        return [
            member for member in map(self.get, owner["ownedMember"]) if member["@type"] == metaclass
        ]

    def documentation(self, owner: Element, name: str | None = None) -> str:
        (body,) = [
            self.get(found)["body"]
            for found in owner["documentation"]
            if self.get(found).get("declaredName") == name
        ]
        return str(body).strip()

    def texts(self, owner: Element) -> dict[str, str]:
        """Return the text of each named comment and each string attribute ``owner`` owns."""
        found = {}
        for member in map(self.get, owner["ownedMember"]):
            if member["@type"] == "Comment" and member.get("declaredName"):
                found[member["declaredName"]] = member["body"].strip()
            elif member["@type"] == "AttributeUsage":
                (found[member["declaredName"]],) = self.values(member)
        return found

    def values(self, feature: Element) -> list[str]:
        """Return the strings ``feature`` is bound to, or the name of the feature it references."""
        expression = value_expression(feature, self.index)
        assert expression is not None, feature
        if expression["@type"] == "FeatureReferenceExpression":
            return [self.get(expression["referent"])["declaredName"]]
        return string_values(expression, self.index, str(feature.get("declaredName")))

    def metadata(self, owner: Element, definition: str) -> dict[str, list[str]]:
        """Return the values of each feature of the one ``definition`` usage ``owner`` owns."""
        (usage,) = [
            member
            for member in map(self.get, owner["ownedMember"])
            if member["@type"] == "MetadataUsage"
            and self.index.get(member["metadataDefinition"]["@id"], {}).get("declaredName")
            == definition
        ]
        return {
            feature["declaredName"]: self.values(feature)
            for feature in map(self.get, usage["ownedFeature"])
        }

    def acceptance(self, owner: Element) -> list[str]:
        texts = self.texts(owner)
        return [
            texts[f"acceptance{number}"]
            for number in range(1, len(texts) + 1)
            if (f"acceptance{number}" in texts)
        ]


@pytest.fixture(scope="module")
def configuration():
    return read_configuration(WEFT / CONFIGURATION_FILE, profile.CONFIGURATION)


@pytest.fixture(scope="module")
def exported(library):
    from weft.toolkit import export

    return export(ROOT, model_sources(WEFT), library, [profile.source()])


@pytest.fixture(scope="module")
def model(exported):
    return Model(exported.elements)


@pytest.fixture(scope="module")
def spec():
    return read_specification()


@pytest.fixture(scope="module")
def graph(exported, configuration):
    return derive(exported.elements, configuration)


@pytest.fixture(scope="module")
def analysis(exported, graph, configuration):
    projection = project(
        graph,
        exported.verdicts,
        element_iris(exported.elements, configuration),
        configuration.project_base(),
    )
    return analyze(projection.graph + projection.report, configuration.key_bases)


def requirement_iri(configuration, identifier):
    return f"{configuration.project_base()}requirement/{identifier.replace('.', '%2E')}"


def key_iris(configuration, kind, identifiers):
    return {
        resolve_trace_key(f"{kind}:{identifier}", configuration, kind) for identifier in identifiers
    }


def part_of(component):
    """Return the short name of the part usage of the component a ``constrains:`` names."""
    return "weft." + component[0].lower() + component[1:]


def modules():
    return {
        path.relative_to(ROOT).as_posix()
        for root in MODULE_ROOTS
        for path in (ROOT / root).rglob("*.py")
        if not path.relative_to(ROOT).as_posix().startswith(TEST_DIRECTORY + "/")
    }


def test_the_model_is_the_sysml_files_directly_in_its_directory():
    found = {path for pattern in ("*.sysml", "*.kerml") for path in WEFT.rglob(pattern)}
    assert found == set(model_sources(WEFT)), "the tests and the README read models/weft/*.sysml"


def test_the_model_passes_the_toolkits_check(library):
    import sysmlv2

    sources = [
        (path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8"))
        for path in model_sources(WEFT)
    ]
    assert sysmlv2.check([profile.source(), *sources], lib=str(library)) == []


def test_the_model_conforms_with_no_violation_and_warns_only_of_unverified_requirements(
    graph, configuration, spec
):
    _, report, _ = validate(graph, shacl_graph=profile.shapes(), advanced=True)
    results = {
        (
            report.value(result, SH.resultSeverity),
            str(report.value(result, SH.focusNode)),
            str(report.value(result, SH.resultMessage)),
        )
        for result in report.subjects(RDF.type, SH.ValidationResult)
    }
    assert results == {
        (SH.Warning, requirement_iri(configuration, identifier), CASE_MESSAGE)
        for identifier, item in spec.requirements().items()
        if not item.values("verifiedBy")
    }


def test_no_two_elements_share_a_declared_short_name(model):
    counts = Counter(
        element["declaredShortName"]
        for element in model.elements
        if element.get("declaredShortName")
    )
    assert [name for name, count in counts.items() if count > 1] == []


@pytest.mark.parametrize(
    "line",
    [
        "license: Apache-2.0",
        "# Glossary",
        "- OQ1 An open question.",
        "  - rationale: a reason",
        "A paragraph under the requirements.",
        "- R1.9 A requirement of R1 under the heading of R2.",
        "- R2.1 A second item with the identifier of another.",
    ],
)
def test_a_line_of_the_spec_the_model_has_no_place_for_is_refused(line):
    text = SPEC.read_text(encoding="utf-8")
    if ":" in line and not line.startswith(" "):
        text = text.replace("---\n", f"---\n{line}\n", 1)
    else:
        text = text.replace("\n## R3 ", f"\n{line}\n\n## R3 ", 1)
    with pytest.raises(ValueError, match="no place in the model"):
        read_specification(text)


def test_the_spec_states_its_deprecation_before_its_first_section(spec):
    assert spec.deprecated


def test_the_packages_of_the_specification_own_nothing_the_spec_does_not_hold(model, spec):
    def owns(qualified_name, expected, file):
        assert model.owned(model.named(qualified_name)) == expected, (
            f"{qualified_name} in {file} owns other elements than docs/SPEC.md gives"
        )

    owns("WeftRequirements", {"Package": len(spec.groups)}, REQUIREMENTS_FILE)
    items = spec.requirements()
    for group, heading in spec.groups.items():
        count = sum(identifier.split(".")[0] == group for identifier in items)
        name = heading if re.fullmatch(r"\w+", heading) else f"'{heading}'"
        owns(f"WeftRequirements::{name}", {"RequirementUsage": count}, REQUIREMENTS_FILE)
    requirements = model.short_named("RequirementUsage")
    for identifier, item in items.items():
        requirement = requirements[identifier]
        owned = model.owned(requirement)
        texts = owned.pop("Comment", 0) + owned.pop("AttributeUsage", 0)
        assert (owned, texts) == (
            {"Documentation": 1, "MetadataUsage": len(model.metadata_names(requirement))},
            len(item.values("acceptance")),
        ), f"{identifier} in {REQUIREMENTS_FILE} owns other elements than docs/SPEC.md gives"
        assert model.metadata_names(requirement) in (
            sorted(["SpecItem", STANDARD_LIBRARY_DEFINITION]),
            sorted(["SpecItem", "TraceLinks", STANDARD_LIBRARY_DEFINITION]),
        ), identifier
    sections = {
        "Design Considerations": "ItemUsage",
        "User Stories": "UseCaseUsage",
        "Personas": "PartDefinition",
        "Agents": "PartDefinition",
    }
    owns(
        "WeftSpecification",
        {"Package": len(sections), "Documentation": 2, "MetadataUsage": 1},
        SPECIFICATION_FILE,
    )
    for section, metaclass in sections.items():
        name = section if re.fullmatch(r"\w+", section) else f"'{section}'"
        owns(
            f"WeftSpecification::{name}", {metaclass: len(spec.items[section])}, SPECIFICATION_FILE
        )
        for item in spec.items[section]:
            (element,) = [
                found
                for found in model.elements
                if found["@type"] == metaclass and found.get("declaredShortName") == item.identifier
            ]
            expected = {
                "ItemUsage": {"Documentation": 1},
                "UseCaseUsage": {
                    "Documentation": 1,
                    "PartUsage": 1,
                    "Comment": len(item.values("benefit")) + len(item.values("acceptance")),
                },
                "PartDefinition": {"Documentation": 1, "MetadataUsage": 1},
            }[metaclass]
            assert model.owned(element) == expected, (
                f"{item.identifier} in {SPECIFICATION_FILE} owns other elements than "
                "docs/SPEC.md gives"
            )


def test_every_requirement_and_use_case_of_the_model_is_an_item_of_the_spec(model, spec):
    cases = {
        element["@id"] for element in model.elements if element["@type"] == "VerificationCaseUsage"
    }

    def in_a_case(element):
        while element.get("owner"):
            element = model.get(element["owner"])
            if element["@id"] in cases:
                return True
        return False

    kinds = ("Requirement", "Concern", "UseCase")
    found = Counter(
        (element["@type"], element.get("declaredShortName"))
        for element in model.elements
        if element["@type"].startswith(kinds)
        and element["@type"].endswith(("Usage", "Definition"))
        and not in_a_case(element)
    )
    assert found == Counter(
        [("RequirementUsage", identifier) for identifier in spec.requirements()]
        + [("UseCaseUsage", item.identifier) for item in spec.items["User Stories"]]
    )


def test_every_persona_agent_and_design_consideration_of_the_model_is_an_item_of_the_spec(
    model, spec
):
    def name(reference):
        return model.index.get(reference["@id"], {}).get("declaredName")

    found: Counter[tuple[str, str | None]] = Counter()
    for element in model.elements:
        kinds = [
            *(
                name(model.get(subclassification)["superclassifier"])
                for subclassification in element.get("ownedSubclassification", [])
                if element["@type"] == "PartDefinition"
            ),
            *(
                name(definition)
                for definition in element.get("itemDefinition", [])
                if element["@type"] == "ItemUsage"
            ),
        ]
        for kind in kinds:
            if kind in ("Persona", "Agent", "DesignConsideration"):
                found[(kind, element.get("declaredShortName"))] += 1
    assert found == Counter(
        [("Persona", item.identifier) for item in spec.items["Personas"]]
        + [("Agent", item.identifier) for item in spec.items["Agents"]]
        + [("DesignConsideration", item.identifier) for item in spec.items["Design Considerations"]]
    )


def test_no_element_outside_the_specification_annotates_an_element_in_it(model):
    inside = {
        model.named(qualified_name)["@id"]
        for qualified_name in ("WeftRequirements", "WeftSpecification")
    }
    grown = True
    while grown:
        owned = {
            element["@id"]
            for element in model.elements
            if element.get("owner") and element["owner"]["@id"] in inside
        }
        grown = not owned <= inside
        inside |= owned
    outside = [
        element["@id"]
        for element in model.elements
        if element["@id"] not in inside
        and any(annotated["@id"] in inside for annotated in element.get("annotatedElement", []))
    ]
    assert outside == [], "an annotation outside the packages of the specification"


@pytest.mark.parametrize("enumeration", sorted(ENUMERATIONS))
def test_an_enumeration_of_the_specification_concepts_holds_the_values_of_the_notation(
    model, enumeration
):
    definition = model.named(f"SpecificationConcepts::{enumeration}")
    assert {
        usage["declaredName"] for usage in model.members(definition, "EnumerationUsage")
    } == ENUMERATIONS[enumeration]


def test_the_specification_package_holds_the_front_matter_and_the_prose(model, spec):
    package = model.named("WeftSpecification")
    assert package["declaredShortName"] == spec.front["spec_id"]
    record = model.metadata(package, "SpecificationRecord")
    authors = [author.strip() for author in spec.front["authors"].strip("[]").split(",")]
    assert record == {
        **{FRONT_MATTER[key]: [value] for key, value in spec.front.items()},
        "authors": authors,
        "created": [spec.created],
    }
    for section in ("Intent", "Purpose"):
        (paragraph,) = spec.prose[section]
        assert model.documentation(package, section) == paragraph


def test_each_section_of_the_requirements_is_a_package_named_by_its_heading(model, spec):
    packages = model.members(model.named("WeftRequirements"), "Package")
    assert {
        package["declaredShortName"]: package["declaredName"] for package in packages
    } == spec.groups
    for identifier, requirement in model.short_named("RequirementUsage").items():
        owner = model.get(requirement["owningNamespace"])
        assert owner["declaredShortName"] == identifier.split(".")[0], identifier


def test_the_requirements_are_the_items_of_the_spec_with_their_text_and_annotations(model, spec):
    items = spec.requirements()
    requirements = model.short_named("RequirementUsage")
    assert len(items) == 61
    assert set(requirements) == set(items)
    for identifier, item in items.items():
        requirement = requirements[identifier]
        assert model.documentation(requirement) == item.text, (
            f"the doc of {identifier} in {REQUIREMENTS_FILE} is not the item's text"
        )
        assert model.metadata(requirement, "SpecItem") == {
            "priority": item.values("priority"),
            "implementation": item.values("implementation"),
            "constrains": item.names("constrains"),
        }, f"@SpecItem of {identifier} in {REQUIREMENTS_FILE} differs from the item's annotations"
        assert model.acceptance(requirement) == item.values("acceptance"), (
            f"the acceptance texts of {identifier} in {REQUIREMENTS_FILE} differ from the item's"
        )
        assert len(model.texts(requirement)) == len(item.values("acceptance")), identifier
        if "TraceLinks" in model.metadata_names(requirement):
            assert set(model.metadata(requirement, "TraceLinks")) <= TRACE_KEYS, (
                f"@TraceLinks of {identifier} in {REQUIREMENTS_FILE} binds another feature than "
                f"{sorted(TRACE_KEYS)}"
            )


def test_a_text_that_holds_a_comment_delimiter_is_carried_unchanged(model, spec):
    delimited = {
        (item.identifier, value)
        for item in spec.requirements().values()
        for value in item.values("acceptance")
        if "*/" in value or "/*" in value
    }
    assert delimited
    requirements = model.short_named("RequirementUsage")
    for identifier, value in delimited:
        attributes = [
            model.values(attribute)
            for attribute in model.members(requirements[identifier], "AttributeUsage")
        ]
        assert [value] in attributes, identifier


def test_each_requirements_tests_and_decisions_are_those_the_spec_names(graph, configuration, spec):
    for identifier, item in spec.requirements().items():
        requirement = URIRef(requirement_iri(configuration, identifier))
        assert set(graph.objects(requirement, OSLC_RM.validatedBy)) == key_iris(
            configuration, "test", item.values("verifiedBy")
        ), f"validatedBy of {identifier} in {REQUIREMENTS_FILE} differs from its verifiedBy"
        assert set(graph.objects(requirement, PROFILE_PROPERTY.decidedBy)) == key_iris(
            configuration, "decision", cited_decisions(item.text)
        ), identifier


def test_the_design_considerations_are_the_items_of_the_spec(model, spec):
    considerations = model.short_named("ItemUsage")
    items = spec.items["Design Considerations"]
    assert items
    assert set(considerations) == {item.identifier for item in items}
    for item in items:
        consideration = considerations[item.identifier]
        (definition,) = consideration["itemDefinition"]
        assert model.get(definition)["declaredName"] == "DesignConsideration"
        assert model.documentation(consideration) == item.text, item.identifier


def test_the_user_stories_are_the_items_of_the_spec_with_their_annotations(model, spec):
    stories = model.short_named("UseCaseUsage")
    items = spec.items["User Stories"]
    assert items
    assert set(stories) == {item.identifier for item in items}
    for item in items:
        story = stories[item.identifier]
        assert model.documentation(story) == item.text, item.identifier
        (actor,) = story["actorParameter"]
        roles = [model.get(kind)["declaredShortName"] for kind in model.get(actor)["type"]]
        assert roles == item.values("role"), item.identifier
        texts = model.texts(story)
        assert [texts.pop("benefit")] == item.values("benefit"), item.identifier
        assert model.acceptance(story) == item.values("acceptance"), item.identifier
        assert len(texts) == len(item.values("acceptance")), item.identifier


@pytest.mark.parametrize(("section", "kind"), [("Personas", "Persona"), ("Agents", "Agent")])
def test_the_personas_and_agents_are_the_items_of_the_spec_with_their_labels(
    model, spec, section, kind
):
    package = model.named(f"WeftSpecification::{section}")
    definitions = {
        definition["declaredShortName"]: definition
        for definition in model.members(package, "PartDefinition")
    }
    items = spec.items[section]
    assert items
    assert set(definitions) == {item.identifier for item in items}
    for item in items:
        definition = definitions[item.identifier]
        (general,) = [
            model.get(model.get(found)["superclassifier"])["declaredName"]
            for found in definition["ownedSubclassification"]
        ]
        assert general == kind, item.identifier
        assert model.documentation(definition) == item.text, item.identifier
        labels = model.metadata(definition, "Labels")
        assert labels.pop("prefLabel") == item.values("prefLabel"), item.identifier
        assert labels.get("altLabel", []) == item.values("altLabel"), item.identifier


def test_the_components_are_the_ones_the_spec_constrains(model, spec):
    constrained = {
        name for item in spec.requirements().values() for name in item.names("constrains")
    }
    definitions = model.short_named("PartDefinition")
    assert {
        name.removeprefix("Weft.") for name in definitions if name.startswith("Weft.")
    } == constrained
    assert {part_of(name) for name in constrained} == set(model.short_named("PartUsage"))
    for name, definition in definitions.items():
        if name.startswith("Weft."):
            assert model.metadata(definition, "Component") == {"bearer": ["information"]}, name


def test_each_module_is_a_part_of_the_architecture_or_is_excluded_with_a_reason(model):
    definitions = {
        name: definition
        for name, definition in model.short_named("PartDefinition").items()
        if name.endswith(".py")
    }
    assert modules() - set(EXCLUDED_MODULES) == set(definitions)
    assert set(EXCLUDED_MODULES) <= modules()
    owners = defaultdict(set)
    for element in model.elements:
        if element["@type"] == "PartUsage":
            owner = model.get(element["owner"])
            for kind in element["type"]:
                owners[model.get(kind).get("declaredShortName")].add(
                    owner.get("declaredShortName") or owner["declaredName"]
                )
    assert {path: " ".join(sorted(owners[path])) for path in definitions} == MODULE_OWNERS, (
        f"the part usages of the module definitions in {ARCHITECTURE_FILE}"
    )


def holds_no_code(source: str) -> bool:
    """Return whether ``source`` holds only a docstring, imports, and names bound to values
    ``ast.literal_eval`` accepts."""
    tree = ast.parse(source)

    def literal(node: ast.AST) -> bool:
        try:
            ast.literal_eval(node)
        except ValueError:
            return False
        return True

    return all(
        (isinstance(node, ast.Expr) and node is tree.body[0] and literal(node.value))
        or isinstance(node, (ast.Import, ast.ImportFrom))
        or (
            isinstance(node, (ast.Assign, ast.AnnAssign))
            and all(
                isinstance(target, ast.Name)
                for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
            )
            and node.value is not None
            and literal(node.value)
        )
        for node in tree.body
    )


def test_the_excluded_package_module_holds_no_code():
    assert holds_no_code((ROOT / "src/weft/__init__.py").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "line",
    [
        'helper = lambda: __import__("os").getcwd()',
        "def helper():\n    pass",
        "class Helper:\n    pass",
        'root = __import__("os").getcwd()',
        "names = [name for name in ()]",
        "VERSION.major = 1",
        'print("imported")',
        "if True:\n    pass",
    ],
)
def test_a_package_module_that_holds_code_is_refused(line):
    source = (ROOT / "src/weft/__init__.py").read_text(encoding="utf-8")
    assert not holds_no_code(f"{source}{line}\n")


def test_a_built_requirement_is_satisfied_by_its_components_and_any_other_is_allocated(
    model, analysis, spec
):
    rows = {row.requirement.label: row for row in analysis.rows}
    satisfied: defaultdict[str, Counter[str]] = defaultdict(Counter)
    allocated: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for claim in model.elements:
        if claim["@type"] in ("SatisfyRequirementUsage", "AllocationUsage"):
            owner = model.get(claim["owningNamespace"]).get("qualifiedName")
            assert owner == "WeftSatisfaction", f"a claim outside {SATISFACTION_FILE}"
        if claim["@type"] == "SatisfyRequirementUsage":
            requirement = model.get(claim["satisfiedRequirement"])["declaredShortName"]
            element = model.get(claim["satisfyingFeature"])["declaredShortName"]
            satisfied[requirement][element] += 1
        elif claim["@type"] == "AllocationUsage":
            (source,) = claim["source"]
            (target,) = claim["target"]
            allocated[model.get(source)["declaredShortName"]][
                model.get(target)["declaredShortName"]
            ] += 1
    for identifier, item in spec.requirements().items():
        constrained = Counter(part_of(name) for name in item.names("constrains"))
        reported = {claim.element.label for claim in rows[identifier].satisfied_by}
        assert reported == set(satisfied[identifier]), identifier
        if item.values("implementation")[0] in SATISFYING:
            assert (satisfied[identifier], allocated[identifier]) == (constrained, Counter()), (
                f"{identifier} is built: {SATISFACTION_FILE} holds one satisfy claim for each "
                "component it constrains and no allocation"
            )
        else:
            assert (satisfied[identifier], allocated[identifier]) == (Counter(), constrained), (
                f"{identifier} is not built: {SATISFACTION_FILE} holds one allocation for each "
                "component it constrains and no satisfy claim"
            )


def test_each_components_verification_case_verifies_its_tested_requirements_with_their_tests(
    model, exported, graph, configuration, spec
):
    items = spec.requirements()
    tested = defaultdict(set)
    for identifier, item in items.items():
        if item.values("verifiedBy"):
            for name in item.names("constrains"):
                if part_of(name) not in NOT_BUILT:
                    tested[part_of(name)].add(identifier)
    iris = element_iris(exported.elements, configuration)
    verified = {}
    for case in model.elements:
        if case["@type"] == "VerificationCaseUsage":
            expression = value_expression(model.get(case["subjectParameter"]), model.index)
            assert expression is not None, case["declaredShortName"]
            subject = model.get(expression["referent"])["declaredShortName"]
            assert subject not in verified, f"two cases in {VERIFICATION_FILE} have {subject}"
            verified[subject] = {
                model.get(requirement)["declaredShortName"]
                for requirement in case["verifiedRequirement"]
            }
            tests = {
                test
                for identifier in verified[subject]
                for test in items[identifier].values("verifiedBy")
            }
            used = {str(test) for test in graph.objects(iris[case["@id"]], OSLC_QM.usesTestScript)}
            assert used == {str(iri) for iri in key_iris(configuration, "test", tests)}, (
                f"validatedBy of {case['declaredShortName']} in {VERIFICATION_FILE} is not the "
                "tests of the requirements it verifies"
            )
    assert verified == tested, (
        f"the case of each component in {VERIFICATION_FILE} verifies the component's "
        "requirements that name a test"
    )


def test_the_report_renders_a_row_for_each_of_the_61_requirements(analysis, configuration, spec):
    assert len(analysis.rows) == 61
    rendered = render_report(
        Report("refs/heads/main", "", (), *analysis), configuration.key_bases
    ).split("\n")
    for identifier, item in spec.requirements().items():
        text = " ".join(item.text.split())
        start = table_row([identifier, cell([text])])
        (row,) = [line for line in rendered if line.startswith(start)]
        for test in item.values("verifiedBy"):
            (iri,) = key_iris(configuration, "test", [test])
            assert link(trace_key(str(iri), configuration.key_bases), str(iri)) in row, (
                f"the test {test} of {identifier} is not a link"
            )


def test_the_gaps_follow_each_requirements_implementation_status_tests_and_issues(analysis, spec):
    items = spec.requirements()
    gaps: dict[str, set[str]] = {kind.name: set() for kind in GAP_KINDS}
    for gap in analysis.gaps:
        gaps[gap.kind].add(gap.subject.label)
    unbuilt = {
        identifier
        for identifier, item in items.items()
        if item.values("implementation")[0] not in SATISFYING
    }
    untested = {identifier for identifier, item in items.items() if not item.values("verifiedBy")}
    untracked = {row.requirement.label for row in analysis.rows if not row.issues}
    satisfying = {
        part_of(name)
        for identifier, item in items.items()
        if identifier not in unbuilt
        for name in item.names("constrains")
    }
    components = {component.component.label for component in analysis.components}
    assert untracked
    assert unbuilt
    assert gaps == {
        "unsatisfied": unbuilt,
        "unverified": untested,
        "untested": untested,
        "untracked": untracked,
        "unconcerned-component": components - satisfying,
        "derived-without-original": set(),
        "violated-claim": set(),
    }


def literals(model, enumeration):
    definition = model.named(f"WeftArchitecture::{enumeration}")
    return {usage["declaredName"] for usage in model.members(definition, "EnumerationUsage")}


def test_the_command_enumeration_holds_the_commands_of_the_cli(model):
    assert literals(model, "Command") == set(COMMANDS)


def test_the_tool_enumeration_holds_the_tools_the_service_registers(model, library):
    mcp = pytest.importorskip("mcp")
    import anyio

    from weft.service import Project, server

    served = server(
        Project(ROOT, WEFT / CONFIGURATION_FILE, ("models/weft/*.sysml",), library, True)
    )

    async def listing():
        async with mcp.Client(served) as client:
            return (await client.list_tools()).tools

    assert literals(model, "McpTool") == {tool.name for tool in anyio.run(listing)}
