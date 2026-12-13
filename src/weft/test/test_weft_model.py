"""The model of Weft in ``models/weft/`` checks, conforms, and agrees with docs/SPEC.md.

docs/SPEC.md is the normative text. The model restates each requirement, and
these tests fail when the two differ.
"""

import re
from collections import defaultdict

import pytest
from pyshacl import validate
from rdflib import RDF, URIRef
from rdflib.namespace import SH

from weft import profile
from weft.cli import COMMANDS
from weft.configuration import CONFIGURATION_FILE, read_configuration
from weft.normative import derive, element_iris, resolve_key
from weft.projection import project
from weft.report import GAP_KINDS, Report, analyze, render_report
from weft.test._checkout import ROOT, needs_checkout
from weft.test._model import WEFT, model_sources
from weft.vocabulary import OSLC_QM, OSLC_RM, PROFILE_PROPERTY

pytestmark = needs_checkout

SPEC = ROOT / "docs" / "SPEC.md"
ITEM = re.compile(r"^- (R\d+\.\d+) (.*)$")
ANNOTATION = re.compile(r"^  - (\w+): (.*)$")
DECISIONS = re.compile(r"\bdecisions?\s+(\d{4})(?:\s+(to|and)\s+(\d{4}))?", re.IGNORECASE)
CASE_MESSAGE = "No verification case verifies the requirement."


def spec_items():
    """Return each requirement of docs/SPEC.md as ``identifier: (text, annotations)``.

    The text is the item's line after its identifier, and the annotations map
    each key to its values in order.
    """
    section = SPEC.read_text(encoding="utf-8").split("\n# Requirements\n", 1)[1]
    items = {}
    for line in section.split("\n# ", 1)[0].splitlines():
        if found := ITEM.match(line):
            annotations: defaultdict[str, list[str]] = defaultdict(list)
            items[found[1]] = (found[2], annotations)
        elif found := ANNOTATION.match(line):
            annotations[found[1]].append(found[2])
    return items


def cited_decisions(text):
    numbers: set[int] = set()
    for first, joiner, last in DECISIONS.findall(text):
        if joiner.lower() == "to":
            numbers.update(range(int(first), int(last) + 1))
        else:
            numbers.update(int(number) for number in (first, last) if number)
    return {f"{number:04d}" for number in numbers}


@pytest.fixture(scope="module")
def configuration():
    return read_configuration(WEFT / CONFIGURATION_FILE, profile.CONFIGURATION)


@pytest.fixture(scope="module")
def exported(library):
    from weft.toolkit import export

    return export(ROOT, model_sources(WEFT), library, [profile.source()])


@pytest.fixture(scope="module")
def index(exported):
    return {element["@id"]: element for element in exported.elements}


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
    return analyze(projection.graph + projection.report)


@pytest.fixture(scope="module")
def requirements(exported):
    """Each requirement usage with a declared short name, by that name."""
    return {
        element["declaredShortName"]: element
        for element in exported.elements
        if element["@type"] == "RequirementUsage" and element.get("declaredShortName")
    }


def requirement_iri(configuration, identifier):
    return f"{configuration.project_base()}requirement/{identifier.replace('.', '%2E')}"


def key_iris(configuration, kind, identifiers):
    return {resolve_key(f"{kind}:{identifier}", configuration, kind) for identifier in identifiers}


def definitions(exported, metaclass):
    return {
        element["declaredName"]: element
        for element in exported.elements
        if element["@type"] == metaclass
        and element.get("qualifiedName", "").startswith("WeftArchitecture::")
    }


def literals(exported, index, enumeration):
    (definition,) = [
        element
        for element in exported.elements
        if element.get("qualifiedName") == f"WeftArchitecture::{enumeration}"
    ]
    return {
        index[member["@id"]]["declaredName"]
        for member in definition["ownedMember"]
        if index[member["@id"]]["@type"] == "EnumerationUsage"
    }


def test_the_model_passes_the_toolkits_check(library):
    import sysmlv2

    sources = [
        (path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8"))
        for path in model_sources(WEFT)
    ]
    assert sysmlv2.check([profile.source(), *sources], lib=str(library)) == []


def test_the_model_conforms_with_no_violation_and_warns_only_of_unverified_requirements(
    graph, configuration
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
    unverified = [
        identifier
        for identifier, (_, annotations) in spec_items().items()
        if not annotations["verifiedBy"]
    ]
    assert results == {
        (SH.Warning, requirement_iri(configuration, identifier), CASE_MESSAGE)
        for identifier in unverified
    }


def test_the_requirements_are_the_items_of_the_spec_with_their_text(requirements, index):
    items = spec_items()
    assert len(items) == 52
    assert set(requirements) == set(items)
    for identifier, (text, _) in items.items():
        (body,) = [
            index[member["@id"]]["body"] for member in requirements[identifier]["documentation"]
        ]
        assert body.strip() == text.strip(), identifier


def test_each_requirement_is_in_the_package_of_its_spec_section(requirements, index):
    for identifier, requirement in requirements.items():
        package = index[requirement["owningNamespace"]["@id"]]
        assert package["declaredShortName"] == identifier.split(".")[0], identifier


def test_each_requirements_tests_and_decisions_are_those_the_spec_names(graph, configuration):
    for identifier, (text, annotations) in spec_items().items():
        requirement = URIRef(requirement_iri(configuration, identifier))
        assert set(graph.objects(requirement, OSLC_RM.validatedBy)) == key_iris(
            configuration, "test", annotations["verifiedBy"]
        ), identifier
        assert set(graph.objects(requirement, PROFILE_PROPERTY.decidedBy)) == key_iris(
            configuration, "decision", cited_decisions(text)
        ), identifier


def test_the_components_are_the_ones_the_spec_constrains(exported):
    constrained = {
        name
        for _, annotations in spec_items().values()
        for value in annotations["constrains"]
        for name in value.split(", ")
    }
    components = {
        name
        for name, element in definitions(exported, "PartDefinition").items()
        if element.get("declaredShortName")
    }
    assert components == constrained


def test_each_requirement_is_satisfied_by_the_components_the_spec_constrains(analysis):
    rows = {row.requirement.label: row for row in analysis.rows}
    for identifier, (_, annotations) in spec_items().items():
        constrained = {
            "weft." + name[0].lower() + name[1:]
            for value in annotations["constrains"]
            for name in value.split(", ")
        }
        satisfying = {claim.element.label for claim in rows[identifier].satisfied_by}
        assert satisfying == constrained, identifier


def test_one_verification_case_verifies_each_requirement_with_a_test_and_names_its_tests(
    analysis, graph, configuration
):
    items = spec_items()
    verified = defaultdict(set)
    for row in analysis.rows:
        cases = {case.iri for case in row.verification_cases}
        assert len(cases) == (1 if items[row.requirement.label][1]["verifiedBy"] else 0), row
        for case in cases:
            verified[case].add(row.requirement.label)
    assert len(verified) == 14
    for case, identifiers in verified.items():
        tests = {test for identifier in identifiers for test in items[identifier][1]["verifiedBy"]}
        used = {str(test) for test in graph.objects(URIRef(case), OSLC_QM.usesTestScript)}
        assert used == {str(iri) for iri in key_iris(configuration, "test", tests)}, case


def test_the_report_renders_a_row_for_each_of_the_52_requirements(analysis):
    assert len(analysis.rows) == 52
    rendered = render_report(Report("refs/heads/main", "", (), *analysis))
    for identifier, (text, _) in spec_items().items():
        assert f"| {identifier} | none | {' '.join(text.split())} |" in rendered, identifier


def test_the_gaps_are_the_requirements_with_no_test_and_those_with_no_issue(analysis):
    untested = {
        identifier
        for identifier, (_, annotations) in spec_items().items()
        if not annotations["verifiedBy"]
    }
    gaps: dict[str, set[str]] = {kind.name: set() for kind in GAP_KINDS}
    for gap in analysis.gaps:
        gaps[gap.kind].add(gap.subject.label)
    untracked = {row.requirement.label for row in analysis.rows if not row.issues}
    assert untracked
    assert gaps == {
        "unsatisfied": set(),
        "unverified": untested,
        "untested": untested,
        "untracked": untracked,
        "unconcerned-component": set(),
        "derived-without-original": set(),
        "violated-claim": set(),
    }


def test_the_command_enumeration_holds_the_commands_of_the_cli(exported, index):
    assert literals(exported, index, "Command") == set(COMMANDS)


def test_the_tool_enumeration_holds_the_tools_the_service_registers(exported, index, library):
    mcp = pytest.importorskip("mcp")
    import anyio

    from weft.service import Project, server

    served = server(
        Project(ROOT, WEFT / CONFIGURATION_FILE, ("models/weft/*.sysml",), library, True)
    )

    async def listing():
        async with mcp.Client(served) as client:
            return (await client.list_tools()).tools

    assert literals(exported, index, "McpTool") == {tool.name for tool in anyio.run(listing)}
