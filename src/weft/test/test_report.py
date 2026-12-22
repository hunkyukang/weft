"""The traceability matrix, the component sections, the gap analysis, and the
comparison of two refs (docs/SPEC.md R8.1 and R8.2)."""

import json
import re
import shutil
import socket
from pathlib import Path

import pytest
from rdflib import RDF, XSD, Graph, Literal, Namespace, URIRef

from weft import issues, profile, report
from weft.adapters import Document, read_issues, read_test_inventory, read_test_results
from weft.cli import main, one_line
from weft.configuration import CONFIGURATION_FILE, RecordedRef, read_configuration
from weft.holons import WorkingTreeConfiguration, source_holon
from weft.markdown import cell
from weft.normative import derive, element_iris, escape_name
from weft.projection import project
from weft.report import (
    COLUMNS,
    COMPONENT_COLUMNS,
    GAP_KINDS,
    IMPLEMENTATION_GAP_KINDS,
    ISSUE_GAP_KINDS,
    NOT_COMPUTED,
    OPTIONAL_COLUMNS,
    TEST_GAP_KINDS,
    Report,
    Synchronization,
    analyze,
    as_data,
    compare,
    render_comparison,
    render_report,
    report_queries,
)
from weft.test._checkout import ROOT, needs_checkout
from weft.test._fprime import DROP_COUNT_CHANNELS, RESULTS_COMMIT, TAGGED_TESTS, git
from weft.test._model import model_sources
from weft.vocabulary import DICTIONARY, OSLC_QM, OSLC_RM, PROJECTION, TEST, TOOLKIT_PROPERTY
from weft.vocabulary import ISSUE as ISSUE_VOCABULARY

DATA = Path(__file__).parent / "data"
GAPS = DATA / "gaps"
CASES = DATA / "report-cases"
EXPECTED_COLUMNS = re.compile(r"^# Expected columns: (.+)$", re.MULTILINE)
SYSML = Namespace("https://www.omg.org/spec/SysML/20250201/")
TRACKED_BY = URIRef("http://open-services.net/ns/rm#trackedBy")
NUMBERED = Namespace("https://example.org/numbered/")
SVC_COMQUEUE_013 = "SVC-COMQUEUE-013"
COM_QUEUE = "ComCcsds.comQueue"
FIXTURE_GAPS = {
    "unsatisfied": {"GAP-3"},
    "unverified": {"GAP-4"},
    "untested": {"GAP-8"},
    "untracked": {"GAP-5"},
    "unconcerned-component": {"CMP-3"},
    "derived-without-original": {"GAP-7"},
    "violated-claim": {"GAP-1 by CMP-2"},
}
ISSUE = "https://example.org/weft/gap-fixture/issue/"
FIXTURE_ISSUE_GAPS = {
    "unsynchronized-issue": {f"GAP-8 tracked by {ISSUE}8"},
    "closed-issues": {"GAP-3"},
}
FIXTURE_ISSUE_STATES = {
    "GAP-1": ["open"],
    "GAP-2": ["open"],
    "GAP-3": ["closed: completed"],
    "GAP-4": ["open: reopened"],
    "GAP-5": [],
    "GAP-6": ["closed: completed"],
    "GAP-7": ["open"],
    "GAP-8": ["not synchronized"],
}
SYNCHRONIZED_AT = "2026-12-13T08:30:00Z"
FIXTURE_BASE = "https://example.org/weft/gap-fixture/"
TEST_FLOW = f"{FIXTURE_BASE}test/pump%2Etest_flow"
TEST_FLOW_KEY = "test:pump.test_flow"
FIXTURE_TEST_GAPS = {"uninventoried-test": {f"GAP-6 validated by {TEST_FLOW}"}}
UNSYNCHRONIZED = "unsynchronized-issue"
FIRST_COMMIT = "0123456789abcdef0123456789abcdef01234567"
SECOND_COMMIT = "89abcdef0123456789abcdef0123456789abcdef"
FIRST_RUN = f"failed at {FIXTURE_BASE}commit/{FIRST_COMMIT}"
SECOND_RUN = f"passed at {FIXTURE_BASE}commit/{SECOND_COMMIT}"
SECOND_RUN_LINK = f"passed at [89abcde](<{FIXTURE_BASE}commit/{SECOND_COMMIT}>)"
FIXTURE_INVENTORY = b"test,requirements\npump.test_mass,\npump.test_other,\n"
FPRIME_RUN = f"passed at https://github.com/nasa/fprime/commit/{RESULTS_COMMIT}"
FPRIME_RUN_LINK = f"passed at [fa2fe56](<https://github.com/nasa/fprime/commit/{RESULTS_COMMIT}>)"
CORPUS_RUN = (
    "passed at https://github.com/zwelz3/weft/commit/794dd92495eda5ecfe7b0a0754f0aa39e3721d3e"
)
FIXTURE_METHODS = {
    "GAP-1": ("test",),
    "GAP-2": ("analyze",),
    "GAP-3": ("inspect",),
    "GAP-4": ("demo",),
    "GAP-5": ("analyze",),
    "GAP-6": ("test",),
    "GAP-7": ("inspect",),
    "GAP-8": ("test",),
}
CASE_METHODS = {
    "M-1": ("analyze",),
    "M-2": ("test",),
    "M-3": ("inspect",),
    "M-4": ("demo",),
    "M-5": ("analyze",),
    "M-6": ("analyze", "test"),
}
ADDED_GAPS = {"unsatisfied", "unverified", "untracked"}
CAPTURE_GAP_COUNTS = {
    "unsatisfied": 0,
    "unverified": 20,
    "untested": 12,
    "untracked": 20,
    "unconcerned-component": 18,
    "derived-without-original": 0,
    "violated-claim": 0,
}
UNMATCHED = (
    "added",
    "removed",
    "changed",
    "added_components",
    "removed_components",
    "changed_components",
    "opened",
    "closed",
)
SVC_COMQUEUE_013_GAPS = {
    ("unverified", SVC_COMQUEUE_013),
    ("untested", SVC_COMQUEUE_013),
    ("untracked", SVC_COMQUEUE_013),
}


def derived_graph(directory, library):
    configuration = read_configuration(directory / CONFIGURATION_FILE, profile.CONFIGURATION)
    from weft.toolkit import export

    exported = export(directory, model_sources(directory), library, [profile.source()])
    normative = derive(exported.elements, configuration)
    projection = project(
        normative,
        exported.verdicts,
        element_iris(exported.elements, configuration),
        configuration.project_base(),
    )
    return projection.graph + projection.report


@pytest.fixture(scope="module")
def fixture_graph(library):
    return derived_graph(GAPS, library)


@pytest.fixture(scope="module")
def fixture_analysis(fixture_graph):
    return analyze(fixture_graph)


@pytest.fixture(scope="module")
def synchronized_analysis(fixture_graph):
    snapshot = read_issues(GAPS / "issues.csv", read_configuration(GAPS / CONFIGURATION_FILE))
    assert snapshot.synchronized_at == SYNCHRONIZED_AT
    return analyze(fixture_graph + snapshot.graph, issues_synchronized=True)


@pytest.fixture(scope="module")
def cases_analysis(library):
    return analyze(derived_graph(CASES, library))


@pytest.fixture(scope="module")
def fprime_reports(fprime_holons):
    configuration, _, dataset, _ = fprime_holons
    base = configuration.project_base()
    return {ref.name: report.report(dataset, base, ref) for ref in configuration.refs}


def row_of(rows, label):
    (row,) = [row for row in rows if row.requirement.label == label]
    return row


def component_of(components, label):
    (component,) = [component for component in components if component.component.label == label]
    return component


def by_kind(found):
    entries: dict[str, set[str]] = {kind.name: set() for kind in GAP_KINDS}
    for gap in found:
        entries.setdefault(gap.kind, set()).add(report.gap_text(gap))
    return entries


def gap_pairs(found):
    return {(gap.kind, gap.subject.label) for gap in found}


def fixture_report(analysis, ref="refs/heads/main"):
    return Report(ref, "0" * 40, (), *analysis)


def matrix_line(rendered, label):
    (line,) = [line for line in rendered.splitlines() if line.startswith(f"| {label} |")]
    return line


@needs_checkout
def test_svc_comqueue_013s_row_lists_its_satisfying_component_and_its_five_tests(
    fprime_holons, fprime_reports
):
    main_report = fprime_reports["main"]
    row = row_of(main_report.rows, SVC_COMQUEUE_013)
    assert [claim.element.label for claim in row.satisfied_by] == [COM_QUEUE]
    assert {link.target.label for link in row.tests} == TAGGED_TESTS
    assert {link.basis for link in row.tests} == {"tag"}
    assert row.methods == ("test",)
    assert {report.cell_value(link) for link in row.tests} == {
        f"{test} (tag, {FPRIME_RUN})" for test in TAGGED_TESTS
    }
    rendered = render_report(main_report, fprime_holons[0].key_bases)
    line = matrix_line(rendered, SVC_COMQUEUE_013)
    assert f"| {COM_QUEUE} |" in line
    assert report.ALL_UNDECIDED in rendered.splitlines()
    for test in TAGGED_TESTS:
        assert f"{test} (tag, {FPRIME_RUN_LINK})" in line
    assert main_report.inventories == ("test-inventory-433db6e",)
    assert main_report.results == ("test-results-fa2fe56",)
    assert "uninventoried-test" not in by_kind(main_report.gaps)


@needs_checkout
def test_the_captured_ref_shows_svc_comqueue_013_with_method_test_and_no_traced_test(
    fprime_reports,
):
    captured = fprime_reports["fprime-capture"]
    row = row_of(captured.rows, SVC_COMQUEUE_013)
    assert row.methods == ("test",)
    assert row.tests == ()
    assert row.text
    assert [claim.element.label for claim in row.satisfied_by] == [COM_QUEUE]
    queue = component_of(captured.components, COM_QUEUE)
    assert SVC_COMQUEUE_013 in {requirement.label for requirement in queue.requirements}
    assert DROP_COUNT_CHANNELS <= {entry.entry.label for entry in queue.dictionary}
    assert SVC_COMQUEUE_013_GAPS <= gap_pairs(captured.gaps)
    assert captured.sources == ("dictionary-fa2fe56", "test-inventory-fbdc473-fprime-capture")
    rendered = render_report(captured)
    line = matrix_line(rendered, SVC_COMQUEUE_013)
    assert "| test |" in line and f"| {COM_QUEUE} |" in line
    assert report.ALL_UNDECIDED in rendered.splitlines()
    assert "ComCcsds.comQueue.comIngressDropped (telemetry)" in matrix_line(rendered, COM_QUEUE)


@needs_checkout
def test_the_verification_case_of_comqueues_tests_verifies_and_tests_no_requirement(
    fprime_reports,
):
    for name in ("fprime-base", "fprime-capture"):
        found = fprime_reports[name]
        assert all(not row.verification_cases and not row.tests for row in found.rows), name
        gaps = by_kind(found.gaps)
        assert gaps["unverified"] == {row.requirement.label for row in found.rows}, name
        assert gaps["untested"] == {
            row.requirement.label for row in found.rows if "test" in row.methods
        }, name
    captured = fprime_reports["fprime-capture"]
    assert len(captured.rows) == 20
    assert {kind: len(entries) for kind, entries in by_kind(captured.gaps).items()} == (
        CAPTURE_GAP_COUNTS
    )
    traced = {link.target.label for row in fprime_reports["main"].rows for link in row.tests}
    assert traced == TAGGED_TESTS


@needs_checkout
def test_the_base_ref_has_no_row_for_svc_comqueue_013(fprime_reports):
    base = fprime_reports["fprime-base"]
    assert SVC_COMQUEUE_013 not in {row.requirement.label for row in base.rows}
    assert all(not row.tests for row in base.rows)
    assert all(row.methods for row in base.rows)


@needs_checkout
def test_svc_comqueue_013_is_new_between_the_base_and_the_captured_ref(fprime_reports):
    comparison = compare(fprime_reports["fprime-base"], fprime_reports["fprime-capture"])
    assert [row.requirement.label for row in comparison.added] == [SVC_COMQUEUE_013]
    assert comparison.removed == ()
    assert comparison.changed == ()
    assert comparison.closed == ()
    assert gap_pairs(comparison.opened) == SVC_COMQUEUE_013_GAPS
    assert comparison.added_components == comparison.removed_components == ()
    (changed,) = comparison.changed_components
    assert changed.subject.label == COM_QUEUE
    assert [(change.column, change.added, change.removed) for change in changed.changes] == [
        ("requirements", (SVC_COMQUEUE_013,), ()),
        ("dictionary", tuple(f"{name} (telemetry)" for name in sorted(DROP_COUNT_CHANNELS)), ()),
    ]
    lines = render_comparison(comparison).splitlines()
    assert f"| new | {SVC_COMQUEUE_013} | |" in lines
    assert (
        f"| new | Requirements with the method test and no traced test | {SVC_COMQUEUE_013} |"
        in (lines)
    )
    (line,) = [line for line in lines if line.startswith(f"| changed | {COM_QUEUE} |")]
    assert f"Satisfies: +{SVC_COMQUEUE_013}" in line


@needs_checkout
def test_svc_comqueue_013_is_removed_between_the_captured_and_the_base_ref(fprime_reports):
    comparison = compare(fprime_reports["fprime-capture"], fprime_reports["fprime-base"])
    assert comparison.added == comparison.changed == comparison.opened == ()
    assert [row.requirement.label for row in comparison.removed] == [SVC_COMQUEUE_013]
    assert gap_pairs(comparison.closed) == SVC_COMQUEUE_013_GAPS
    (changed,) = comparison.changed_components
    assert [(change.column, change.added) for change in changed.changes] == [
        ("requirements", ()),
        ("dictionary", ()),
    ]
    assert changed.changes[0].removed == (SVC_COMQUEUE_013,)
    assert {value.split(" ")[0] for value in changed.changes[1].removed} == DROP_COUNT_CHANNELS
    lines = render_comparison(comparison).splitlines()
    assert f"| removed | {SVC_COMQUEUE_013} | |" in lines
    assert f"| closed | Requirements with no issue | {SVC_COMQUEUE_013} |" in lines


@needs_checkout
def test_a_ref_compared_with_itself_has_no_difference(fprime_reports):
    captured = fprime_reports["fprime-capture"]
    comparison = compare(captured, captured)
    assert comparison[2:] == (*((),) * 9, report.COMPARISON_SCOPE)


@needs_checkout
def test_a_ref_the_model_holon_does_not_record_is_refused(fprime_holons):
    configuration, _, dataset, _ = fprime_holons
    with pytest.raises(ValueError, match="refs/tags/unrecorded"):
        report.report(dataset, configuration.project_base(), RecordedRef("tag", "unrecorded"))
    with pytest.raises(ValueError, match="no model holon"):
        report.report(dataset, "https://example.org/other/", RecordedRef("branch", "main"))


@needs_checkout
def test_a_report_reads_the_projection_graphs_and_no_normative_graph_term(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    (capture,) = [version for version in versions if version.ref.name == "fprime-capture"]
    graph, _, _ = report.ref_graph(dataset, configuration.project_base(), capture.ref)
    for triple in capture.projection.graph + capture.projection.report:
        assert triple in graph
    predicates = {str(predicate) for predicate in graph.predicates()}
    types = {str(kind) for kind in graph.objects(None, RDF.type)}
    assert not {predicate for predicate in predicates if predicate.startswith(TOOLKIT_PROPERTY)}
    assert not {kind for kind in types if kind.startswith(SYSML)}


def test_each_gap_of_the_eight_kinds_appears_under_its_kind_and_every_other_kind_is_empty(
    fixture_graph, fixture_analysis
):
    eight = {**FIXTURE_GAPS, UNSYNCHRONIZED: FIXTURE_ISSUE_GAPS[UNSYNCHRONIZED]}
    assert len(eight) == 8
    configuration = read_configuration(GAPS / CONFIGURATION_FILE)
    closed = "3,closed,completed,Find an element that satisfies GAP-3,,false,2026-12-01T09:00:00Z"
    text = (GAPS / "issues.csv").read_text(encoding="utf-8")
    assert closed in text
    snapshot = text.replace(closed, "3,open,,Find an element that satisfies GAP-3,,false,")
    inventory = b"test,requirements\npump.test_flow,\npump.test_mass,\n"
    graph = (
        fixture_graph
        + read_issues(Document("issues.csv", snapshot.encode()), configuration).graph
        + read_test_inventory(Document("tests.csv", inventory), Graph(), configuration).graph
    )
    first = URIRef(row_of(fixture_analysis.rows, "GAP-1").requirement.iri)
    graph.add((first, PROJECTION.implementationStatus, PROJECTION.verified))
    analysis = analyze(graph, issues_synchronized=True, tests_inventoried=True)
    rendered = fixture_report(analysis)._replace(
        synchronized=(Synchronization("issues-main", SYNCHRONIZED_AT),), inventories=("tests",)
    )
    assert report.gap_kinds(rendered) == report.EVERY_GAP_KIND
    lines = render_report(rendered).splitlines()
    found = by_kind(analysis.gaps)
    for kind in report.EVERY_GAP_KIND:
        if kind.name in eight:
            (expected,) = eight[kind.name]
            assert found[kind.name] == {expected}
            assert f"| {kind.title} | 1 | {expected} |" in lines
        else:
            assert not found.get(kind.name), kind.name
            assert f"| {kind.title} | 0 | none |" in lines


def test_an_issue_snapshot_gives_each_linked_issue_its_state_and_the_issue_gaps(
    fixture_analysis, synchronized_analysis
):
    assert by_kind(synchronized_analysis.gaps) == {**FIXTURE_GAPS, **FIXTURE_ISSUE_GAPS}
    assert set(FIXTURE_ISSUE_GAPS) == {kind.name for kind in ISSUE_GAP_KINDS}
    rows = synchronized_analysis.rows
    states = {
        row.requirement.label: [
            report.link_basis(link).removeprefix("trackedBy, ") for link in row.issues
        ]
        for row in rows
    }
    assert states == FIXTURE_ISSUE_STATES
    first = row_of(rows, "GAP-1")
    assert [report.cell_value(link) for link in first.issues] == [f"{ISSUE}1 (trackedBy, open)"]
    assert {link.state for link in (*first.commits, *first.tests)} == {None}
    assert {link.state for row in fixture_analysis.rows for link in row.issues} == {None}
    assert by_kind(fixture_analysis.gaps) == FIXTURE_GAPS


def test_every_issue_of_a_requirement_is_closed_for_it_to_be_listed_whatever_the_reason(
    fixture_graph, synchronized_analysis
):
    text = (GAPS / "issues.csv").read_text(encoding="utf-8")
    declined = text.replace("3,closed,completed,", "3,closed,not_planned,")
    assert declined != text
    configuration = read_configuration(GAPS / CONFIGURATION_FILE)
    graph = (
        fixture_graph + read_issues(Document("issues.csv", declined.encode()), configuration).graph
    )
    assert by_kind(analyze(graph, issues_synchronized=True).gaps)["closed-issues"] == {"GAP-3"}
    third = URIRef(row_of(synchronized_analysis.rows, "GAP-3").requirement.iri)
    graph.add((third, TRACKED_BY, URIRef(f"{ISSUE}1")))
    analysis = analyze(graph, issues_synchronized=True)
    states = [(link.state, link.state_reason) for link in row_of(analysis.rows, "GAP-3").issues]
    assert states == [("open", None), ("closed", "not_planned")]
    assert "closed-issues" not in by_kind(analysis.gaps)


def test_a_snapshot_with_no_issue_leaves_every_issue_key_unsynchronized(fixture_graph):
    found = by_kind(analyze(fixture_graph, issues_synchronized=True).gaps)
    assert found["unsynchronized-issue"] == {
        f"GAP-{number} tracked by {ISSUE}{number}" for number in (1, 2, 3, 4, 6, 7, 8)
    }
    assert "closed-issues" not in found


def test_a_report_states_the_synchronization_time_or_that_no_issue_is_synchronized(
    fixture_analysis, synchronized_analysis
):
    plain = render_report(fixture_report(fixture_analysis))
    assert plain.endswith(f"\n\n{NOT_COMPUTED}\n")
    assert "synchronized at" not in plain
    synchronized = fixture_report(synchronized_analysis)._replace(
        synchronized=(Synchronization("issues-main", SYNCHRONIZED_AT),)
    )
    lines = render_report(synchronized).splitlines()
    assert lines[3] == (
        f"Issue state as synchronized at {SYNCHRONIZED_AT} (source holon issues-main)."
    )
    assert NOT_COMPUTED not in lines
    for kind in ISSUE_GAP_KINDS:
        (expected,) = FIXTURE_ISSUE_GAPS[kind.name]
        assert f"| {kind.title} | 1 | {expected} |" in lines
        assert kind.title not in plain
    compared = render_comparison(compare(fixture_report(fixture_analysis), synchronized))
    assert f"| new | {ISSUE_GAP_KINDS[1].title} | GAP-3 |" not in compared.splitlines()
    assert "Issues: +" not in compared
    assert "Issue state is not comparable, because no issue snapshot is paired with " in compared


def fixture_report_xml(outcome, timestamp):
    started = f' timestamp="{timestamp}"' if timestamp else ""
    return (
        f'<testsuites><testsuite name="pump"{started}>'
        f'<testcase classname="pump" name="test_mass">{outcome}</testcase>'
        "</testsuite></testsuites>"
    ).encode()


def fixture_results(first_time, second_time):
    """The graphs of two reports of ``pump.test_mass``: failed at one commit, passed at another."""
    configuration = read_configuration(GAPS / CONFIGURATION_FILE)
    results = Graph()
    for name, commit, outcome, time in (
        ("first", FIRST_COMMIT, "<failure />", first_time),
        ("second", SECOND_COMMIT, "", second_time),
    ):
        results += read_test_results(
            Document(f"{name}.xml", fixture_report_xml(outcome, time)),
            commit,
            configuration,
            source_holon(FIXTURE_BASE, name),
        )
    return results


@pytest.fixture(scope="module")
def inventoried_graph(fixture_graph):
    configuration = read_configuration(GAPS / CONFIGURATION_FILE)
    inventory = read_test_inventory(
        Document("tests.csv", FIXTURE_INVENTORY), Graph(), configuration
    )
    return fixture_graph + inventory.graph


def cells_of_tests(analysis, label):
    return [report.cell_value(link) for link in row_of(analysis.rows, label).tests]


def test_a_test_inventory_and_test_reports_give_each_linked_test_its_state_and_the_test_gap(
    fixture_analysis, inventoried_graph
):
    results = fixture_results("2026-12-13T08:00:00+00:00", "2026-12-13T09:00:00+00:00")
    assert len(set(results.subjects(RDF.type, TEST.Result))) == 2
    assert len(set(results.objects(None, TEST.resultOf))) == 1
    analysis = analyze(inventoried_graph, tests_inventoried=True, results=results)
    assert by_kind(analysis.gaps) == {**FIXTURE_GAPS, **FIXTURE_TEST_GAPS}
    assert set(FIXTURE_TEST_GAPS) == {kind.name for kind in TEST_GAP_KINDS}
    assert cells_of_tests(analysis, "GAP-1") == [
        f"pump.test_mass (validatedBy, inventoried, {SECOND_RUN})"
    ]
    assert cells_of_tests(analysis, "GAP-6") == [
        f"{TEST_FLOW} (validatedBy, not inventoried, no result)"
    ]
    assert {link.state for row in fixture_analysis.rows for link in row.tests} == {None}
    inventoried = analyze(inventoried_graph, tests_inventoried=True)
    assert cells_of_tests(inventoried, "GAP-1") == ["pump.test_mass (validatedBy, inventoried)"]
    assert by_kind(inventoried.gaps) == by_kind(analysis.gaps)
    reported = analyze(inventoried_graph, results=results)
    assert cells_of_tests(reported, "GAP-1") == [f"pump.test_mass (validatedBy, {SECOND_RUN})"]
    assert by_kind(reported.gaps) == FIXTURE_GAPS
    (kind,) = TEST_GAP_KINDS
    (expected,) = FIXTURE_TEST_GAPS[kind.name]
    lines = render_report(fixture_report(analysis)._replace(inventories=("tests",))).splitlines()
    assert f"| {kind.title} | 1 | {expected} |" in lines
    assert kind.title not in render_report(fixture_report(analysis))


@pytest.mark.parametrize(
    ("first_time", "second_time", "latest"),
    [
        ("2026-12-13T09:00:00+00:00", "2026-12-13T08:00:00+00:00", FIRST_RUN),
        ("2026-12-13T10:30:00+02:00", "2026-12-13T09:00:00Z", SECOND_RUN),
        ("2026-12-13T09:00:00Z", "2026-12-13T09:00:00Z", f"{FIRST_RUN}, {SECOND_RUN}"),
        (None, None, f"{FIRST_RUN}, {SECOND_RUN}"),
        ("2026-12-13T09:00:00", "2026-12-13T08:00:00", f"{FIRST_RUN}, {SECOND_RUN}"),
        (None, "2026-12-13T08:00:00Z", f"{FIRST_RUN}, {SECOND_RUN}"),
        ("2026-12-13T09:00:00Z", "2026-12-14T09:00:00", f"{FIRST_RUN}, {SECOND_RUN}"),
    ],
)
def test_a_result_is_a_latest_result_unless_another_of_the_test_started_later(
    inventoried_graph, first_time, second_time, latest
):
    analysis = analyze(inventoried_graph, results=fixture_results(first_time, second_time))
    assert cells_of_tests(analysis, "GAP-1") == [f"pump.test_mass (validatedBy, {latest})"]


@needs_checkout
def test_the_corpus_keys_inventory_and_reports_meet_on_each_test_the_model_names(
    corpus_graph, corpus_projection, corpus_configuration
):
    sources = corpus_configuration.sources
    (paired,) = [source for source in sources if source.adapter == "test-inventory"]
    inventory = read_test_inventory(ROOT / paired.path, corpus_graph, corpus_configuration).graph
    results = Graph()
    for source in [source for source in sources if source.adapter == "test-results"]:
        run = source_holon(corpus_configuration.project_base(), source.name)
        results += read_test_results(
            ROOT / source.path, source.tested_commit, corpus_configuration, run
        )
    named = set(corpus_graph.objects(None, OSLC_RM.validatedBy))
    named |= set(corpus_graph.objects(None, OSLC_QM.usesTestScript))
    assert len(named) == 3
    assert named < set(inventory.subjects(RDF.type, TEST.Test))
    assert set(inventory.subjects(RDF.type, TEST.Test)) == set(
        results.subjects(RDF.type, TEST.Test)
    )
    for test in named:
        assert len(set(results.subjects(TEST.resultOf, test))) == 2
    assert len(set(results.objects(None, TEST.ranAt))) == 2
    analysis = analyze(
        corpus_projection.graph + corpus_projection.report + inventory,
        tests_inventoried=True,
        results=results,
    )
    assert cells_of_tests(analysis, "SYS-001") == [
        f"pump.test_mass.test_dry_mass (tag, {CORPUS_RUN})",
        f"pump.test_mass.test_dry_mass (validatedBy, inventoried, {CORPUS_RUN})",
        f"pump.test_mass.test_wet_mass (tag, {CORPUS_RUN})",
        f"pump.test_mass.test_wet_mass (validatedBy, inventoried, {CORPUS_RUN})",
    ]
    assert "uninventoried-test" not in by_kind(analysis.gaps)


def test_the_fixtures_rows_carry_each_column(fixture_analysis):
    rows = fixture_analysis.rows
    assert {row.requirement.label: row.methods for row in rows} == FIXTURE_METHODS
    first = row_of(rows, "GAP-1")
    assert first.name == "pumpMass"
    assert first.text == ("The pump shall have a mass of no more than 40 kg.",)
    assert first.parents == ()
    assert [derived.label for derived in first.derived] == ["GAP-6"]
    assert [parent.label for parent in row_of(rows, "GAP-2").parents] == ["GAP-1"]
    assert {
        (claim.element.label, claim.verdict, claim.through) for claim in first.satisfied_by
    } == {
        ("CMP-1", "satisfied", None),
        ("CMP-2", "violated", None),
    }
    assert [case.label for case in first.verification_cases] == ["VER-1"]
    assert [link.basis for link in first.issues] == ["trackedBy"]
    assert [link.basis for link in first.commits] == ["implementedBy"]
    assert [link.basis for link in first.tests] == ["validatedBy"]
    assert first.issues[0].target.iri == "https://example.org/weft/gap-fixture/issue/1"
    pump = component_of(fixture_analysis.components, "CMP-1")
    assert {requirement.label for requirement in pump.requirements} == {
        "GAP-1",
        "GAP-4",
        "GAP-5",
        "GAP-6",
        "GAP-7",
        "GAP-8",
    }
    assert component_of(fixture_analysis.components, "CMP-3").requirements == ()


def test_a_subrequirement_of_a_satisfied_requirement_is_satisfied_through_it(fixture_analysis):
    nested = row_of(fixture_analysis.rows, "GAP-2")
    assert {
        (claim.element.label, claim.verdict, claim.through.label)
        for claim in nested.satisfied_by
        if claim.through is not None
    } == {("CMP-1", "satisfied", "GAP-1"), ("CMP-2", "violated", "GAP-1")}
    assert len(nested.satisfied_by) == 2
    line = matrix_line(render_report(fixture_report(fixture_analysis)), "GAP-2")
    assert "CMP-1 (satisfied, through GAP-1)" in line


def test_the_method_is_read_wherever_the_profile_accepts_it(cases_analysis):
    rows = cases_analysis.rows
    assert {label: row_of(rows, label).methods for label in CASE_METHODS} == CASE_METHODS


def test_a_usage_of_a_verification_case_is_listed_with_the_case(cases_analysis):
    rows = cases_analysis.rows
    assert [case.label for case in row_of(rows, "M-2").verification_cases] == ["VC-1"]
    assert [case.label for case in row_of(rows, "M-4").verification_cases] == ["VC-3", "VD-3"]


def test_subrequirements_and_framed_concerns_are_satisfied_at_any_depth(cases_analysis):
    rows = cases_analysis.rows
    expected = {"1": "S-1", "1.1": "S-1", "C-0": "S-1", "C-1": "S-2"}
    for label, through in expected.items():
        (claim,) = row_of(rows, label).satisfied_by
        assert (claim.element.label, claim.through.label) == ("P-1", through), label
    assert [parent.label for parent in row_of(rows, "1.1").parents] == ["1"]
    assert [parent.label for parent in row_of(rows, "C-0").parents] == ["S-1"]
    assert by_kind(cases_analysis.gaps)["unsatisfied"] == {
        "D-1.1",
        "M-1",
        "M-2",
        "M-3",
        "M-4",
        "M-5",
        "M-6",
        "CD-1.1",
        "ReportCases::noShortName",
        "innerLimit",
    }


def test_concerns_that_frame_each_other_cover_each_other_once(cases_analysis):
    rows = cases_analysis.rows
    assert [(claim.element.label, claim.through) for claim in row_of(rows, "C-2").satisfied_by] == [
        ("P-1", None)
    ]
    (claim,) = row_of(rows, "C-3").satisfied_by
    assert claim.through is not None and claim.through.label == "C-2"


def test_components_include_unstereotyped_satisfying_elements_and_unnamed_components(
    cases_analysis,
):
    plain = component_of(cases_analysis.components, "P-2")
    assert [requirement.label for requirement in plain.requirements] == ["S-3"]
    assert (
        component_of(cases_analysis.components, "ReportCases::noShortNamePump").requirements == ()
    )
    assert by_kind(cases_analysis.gaps)["unconcerned-component"] == {"ReportCases::noShortNamePump"}


def test_a_requirement_with_no_short_name_has_a_row_by_its_qualified_name(cases_analysis):
    row = row_of(cases_analysis.rows, "ReportCases::noShortName")
    assert row.name == "noShortName"
    assert row.text == ("A requirement with no short name.",)
    assert ("untracked", "ReportCases::noShortName") in gap_pairs(cases_analysis.gaps)
    labels = {row.requirement.label for row in cases_analysis.rows}
    assert "ReportCases::specification::unnamedPart" not in labels
    assert "ReportCases::Budget::unnamedShare" not in labels
    assert [parent.label for parent in row_of(cases_analysis.rows, "D-1.1").parents] == ["D-1"]
    assert row_of(cases_analysis.rows, "innerLimit").name == "innerLimit"


def test_a_row_that_loses_a_value_and_a_gap_that_closes_are_reported(fixture_graph):
    before = fixture_report(analyze(fixture_graph), "refs/tags/v1")
    untracked = Graph()
    untracked += fixture_graph
    untracked.remove(
        (URIRef("https://example.org/weft/gap-fixture/requirement/GAP-1"), TRACKED_BY, None)
    )
    after = fixture_report(analyze(untracked))
    comparison = compare(before, after)
    (changed,) = comparison.changed
    assert changed.subject.label == "GAP-1"
    assert [(change.column, change.added, change.removed) for change in changed.changes] == [
        ("issues", (), ("https://example.org/weft/gap-fixture/issue/1 (trackedBy)",)),
    ]
    assert gap_pairs(comparison.opened) == {("untracked", "GAP-1")}
    assert gap_pairs(compare(after, before).closed) == {("untracked", "GAP-1")}
    assert (
        "| changed | GAP-1 | Issues: -https://example.org/weft/gap-fixture/issue/1 (trackedBy) |"
        in render_comparison(comparison).splitlines()
    )


@needs_checkout
def test_the_repositorys_models_use_every_column_and_every_gap_kind(
    fixture_analysis, cases_analysis, fprime_reports, corpus_projection
):
    reports = [fprime_reports["main"], fprime_reports["fprime-capture"]]
    corpus = analyze(corpus_projection.graph + corpus_projection.report)
    rows = [*fixture_analysis.rows, *cases_analysis.rows, *corpus.rows]
    components = [*fixture_analysis.components, *corpus.components]
    for found in reports:
        rows += found.rows
        components += found.components
    unused = {column for column in COLUMNS if not any(getattr(row, column) for row in rows)}
    assert unused == set()
    assert {
        column
        for column in COMPONENT_COLUMNS
        if not any(getattr(component, column) for component in components)
    } == set()
    bases = {link.basis for row in rows for link in (*row.issues, *row.commits, *row.tests)}
    assert bases == {"trackedBy", "implementedBy", "validatedBy", "tag"}
    assert any(claim.through for row in rows for claim in row.satisfied_by)
    assert {gap.kind for gap in fixture_analysis.gaps} == {kind.name for kind in GAP_KINDS}
    assert {kind.name for kind in IMPLEMENTATION_GAP_KINDS} <= {gap.kind for gap in corpus.gaps}


def test_every_report_query_selects_the_columns_its_header_states(fixture_graph):
    for path in report_queries():
        text = path.read_text(encoding="utf-8")
        stated = EXPECTED_COLUMNS.search(text)
        assert stated, path.name
        result = fixture_graph.query(text)
        assert [f"?{variable}" for variable in result.vars or []] == stated[1].split(), path.name


@pytest.mark.parametrize(
    ("configuration_commit", "file", "sentence"),
    [
        ("a" * 40, None, ""),
        (
            None,
            WorkingTreeConfiguration("c" * 40, "d" * 40, False),
            f" The configuration was read from the working tree's `weft.toml`, object id "
            f"`{'c' * 40}`, as `HEAD` (`{'d' * 40}`) holds it.",
        ),
        (
            "a" * 40,
            WorkingTreeConfiguration("c" * 40, "d" * 40, True),
            f" The `[model]` settings were read from the working tree's `weft.toml`, object "
            f"id `{'c' * 40}`, which `HEAD` (`{'d' * 40}`) does not hold.",
        ),
        (
            None,
            WorkingTreeConfiguration("c" * 40, None, True),
            f" The configuration was read from the working tree's `weft.toml`, object id "
            f"`{'c' * 40}`, with no commit at `HEAD`.",
        ),
    ],
)
def test_the_line_under_a_title_states_what_was_read_from_the_working_tree(
    configuration_commit, file, sentence
):
    derived = Report(
        "refs/tags/v1",
        "a" * 40,
        (),
        (),
        (),
        (),
        configuration_commit=configuration_commit,
        working_tree=file,
    )
    assert render_report(derived).splitlines()[2] == (
        f"Commit `{'a' * 40}`.{sentence} Source holons: none."
    )
    other = Report("refs/heads/main", "b" * 40, (), (), (), (), configuration_commit="b" * 40)
    named = sentence.replace(" was read", " of refs/tags/v1 was read").replace(
        " were read", " of refs/tags/v1 were read"
    )
    assert render_comparison(compare(derived, other)).splitlines()[2] == (
        f"From commit `{'a' * 40}` to commit `{'b' * 40}`.{named}"
    )
    assert render_comparison(compare(other, derived)).splitlines()[2] == (
        f"From commit `{'b' * 40}` to commit `{'a' * 40}`.{named}"
    )
    assert render_comparison(compare(derived, derived)).splitlines()[2] == (
        f"From commit `{'a' * 40}` to commit `{'a' * 40}`.{named}{named}"
    )


def test_the_lines_under_a_title_state_the_working_tree_file_and_the_synchronization():
    file = WorkingTreeConfiguration("c" * 40, "d" * 40, True)
    synchronized = (Synchronization("issues-v1", SYNCHRONIZED_AT),)
    derived = Report(
        "refs/tags/v1", "a" * 40, ("issues-v1",), (), (), (), synchronized, "a" * 40, file
    )
    sentence = (
        f"the working tree's `weft.toml`, object id `{'c' * 40}`, which `HEAD` "
        f"(`{'d' * 40}`) does not hold."
    )
    assert render_report(derived).splitlines()[2:5] == [
        f"Commit `{'a' * 40}`. The `[model]` settings were read from {sentence} "
        "Source holons: issues-v1.",
        f"Issue state as synchronized at {SYNCHRONIZED_AT} (source holon issues-v1).",
        "",
    ]
    later = "2026-12-14T09:00:00Z"
    other = Report(
        "refs/heads/main",
        "b" * 40,
        ("issues-main",),
        (),
        (),
        (),
        (Synchronization("issues-main", later),),
        "b" * 40,
    )
    assert render_comparison(compare(derived, other)).splitlines()[2:6] == [
        f"From commit `{'a' * 40}` to commit `{'b' * 40}`. The `[model]` settings of "
        f"refs/tags/v1 were read from {sentence}",
        f"Issue state of refs/tags/v1 as synchronized at {SYNCHRONIZED_AT} "
        "(source holon issues-v1).",
        f"Issue state of refs/heads/main as synchronized at {later} (source holon issues-main).",
        "",
    ]
    data = json.loads(json.dumps(as_data(derived)))
    assert list(data) == [
        "ref",
        "commit",
        "sources",
        "rows",
        "components",
        "gaps",
        "synchronized",
        "configuration_commit",
        "working_tree",
        "inventories",
        "results",
    ]
    assert data["synchronized"] == [{"source": "issues-v1", "time": SYNCHRONIZED_AT}]
    assert (data["configuration_commit"], data["working_tree"]) == (
        "a" * 40,
        {"blob": "c" * 40, "head": "d" * 40, "differs_from_head": True},
    )


def test_a_report_and_a_comparison_serialize_as_json(fixture_analysis):
    rows, components, found = fixture_analysis
    first = Report("refs/tags/v1", "a" * 40, ("tests-v1",), rows[:1], components[:1], found[:1])
    second = Report("refs/heads/main", "b" * 40, (), rows, components, found)
    data = json.loads(json.dumps(as_data(compare(first, second))))
    assert [row["requirement"]["label"] for row in data["added"]] == [
        row.requirement.label for row in rows[1:]
    ]
    assert data["base"]["rows"][0]["requirement"] == {
        "iri": rows[0].requirement.iri,
        "label": rows[0].requirement.label,
    }
    assert len(data["added_components"]) == len(components) - 1
    lines = render_comparison(compare(second, first)).splitlines()
    for row in rows[1:]:
        assert f"| removed | {row.requirement.label} | |" in lines
    for component in components[1:]:
        assert f"| removed | {component.component.label} | |" in lines


def gap_repository(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    directory = tmp_path / "gaps"
    shutil.copytree(GAPS, directory)
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write("\n[branch.main]\ncurrent = true\n")
    text = (directory / CONFIGURATION_FILE).read_text(encoding="utf-8")
    (directory / CONFIGURATION_FILE).write_text(
        text.replace("[project]\n", '[project]\nrepository = "https://example.org/gaps.git"\n'),
        encoding="utf-8",
    )
    git(directory, "init", "-q")
    git(directory, "symbolic-ref", "HEAD", "refs/heads/main")
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Gap fixture")
    return directory


def report_arguments(directory, library, *more):
    return [
        "report",
        "main",
        "--configuration",
        str(directory / CONFIGURATION_FILE),
        "--root",
        str(directory),
        "--sources",
        "*.sysml",
        "--library",
        str(library),
        "--profile",
        *more,
    ]


def test_weft_report_renders_a_ref_and_its_comparison(library, tmp_path, capsys):
    directory = gap_repository(tmp_path)
    commit = git(directory, "rev-parse", "HEAD")
    git(directory, "tag", "v1")
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(f'\n[tag.v1]\ncommit = "{commit}"\n')
    (directory / "added.sysml").write_text(
        "package Added {\n\trequirement <'GAP-9'> added;\n}\n", encoding="utf-8"
    )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Add GAP-9")
    assert main(report_arguments(directory, library, "--compare", "v1")) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "# Traceability of refs/heads/main"
    assert "# Comparison of refs/tags/v1 with refs/heads/main" in lines
    assert "| new | GAP-9 | |" in lines
    assert "| new | Requirements with no issue | GAP-9 |" in lines
    for kind in GAP_KINDS:
        (expected,) = FIXTURE_GAPS[kind.name]
        entries = sorted({expected, "GAP-9"}) if kind.name in ADDED_GAPS else [expected]
        assert f"| {kind.title} | {len(entries)} | {'<br>'.join(entries)} |" in lines


def test_a_renamed_source_file_gives_no_entry_in_a_comparison(library, tmp_path, capsys):
    directory = gap_repository(tmp_path)
    commit = git(directory, "rev-parse", "HEAD")
    git(directory, "tag", "v1")
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(f'\n[tag.v1]\ncommit = "{commit}"\n')
    git(directory, "mv", "gaps.sysml", "renamed.sysml")
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Rename the source file")
    assert main(report_arguments(directory, library, "--compare", "v1")) == 0
    lines = capsys.readouterr().out.splitlines()
    compared = lines[lines.index("# Comparison of refs/tags/v1 with refs/heads/main") :]
    assert [
        line for line in compared if re.match(r"\| (new|removed|changed|closed) \|", line)
    ] == []
    assert main(report_arguments(directory, library, "--compare", "v1", "--json")) == 0
    comparison = json.loads(capsys.readouterr().out)["comparison"]
    assert {key: comparison[key] for key in UNMATCHED} == dict.fromkeys(UNMATCHED, [])


def test_a_short_name_the_other_ref_holds_twice_matches_by_iri(library, tmp_path, capsys):
    directory = gap_repository(tmp_path)
    commit = git(directory, "rev-parse", "HEAD")
    git(directory, "tag", "v1")
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(f'\n[tag.v1]\ncommit = "{commit}"\n')
    (directory / "added.sysml").write_text(
        "package Added {\n\trequirement <'CMP-1'> r2;\n}\n", encoding="utf-8"
    )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Add a requirement with the short name of a component")
    assert main(report_arguments(directory, library, "--compare", "v1", "--json")) == 0
    comparison = json.loads(capsys.readouterr().out)["comparison"]
    assert [row["requirement"]["label"] for row in comparison["added"]] == ["CMP-1"]
    unchanged = set(UNMATCHED) - {"added", "opened"}
    assert {key: comparison[key] for key in unchanged} == dict.fromkeys(unchanged, [])
    assert {gap["subject"]["iri"] for gap in comparison["opened"]} == {
        comparison["added"][0]["requirement"]["iri"]
    }


def paired_inventory(directory, path="tests.csv"):
    """Name a test inventory at ``path`` paired with ``main`` in the configuration."""
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(
            f'\n[source.inventory]\nadapter = "test-inventory"\npath = "{path}"\nref = "main"\n'
        )


def test_a_closed_issue_gap_from_a_gap_that_is_not_compared_is_not_compared(
    library, tmp_path, capsys
):
    directory = gap_repository(tmp_path)
    with (directory / "issues.csv").open("a", encoding="utf-8", newline="") as snapshot:
        snapshot.write("8,closed,completed,Test GAP-8,,false,2026-12-04T12:00:00Z\n")
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(
            "\n[branch.old]\n"
            '\n[source.issues-main]\nadapter = "issues"\npath = "issues.csv"\nref = "main"\n'
            '\n[source.issues-old]\nadapter = "issues"\npath = "issues.csv"\nref = "old"\n'
        )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Pair the issue snapshot with both branches")
    git(directory, "branch", "old")
    (directory / "tests.csv").write_text(
        "test,requirements\npump.test_untested,GAP-8\n", encoding="utf-8"
    )
    paired_inventory(directory)
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Pair a test inventory with main")
    assert main(report_arguments(directory, library, "--compare", "old", "--json")) == 0
    comparison = json.loads(capsys.readouterr().out)["comparison"]
    assert [item["column"] for item in comparison["incomparable"]] == ["tests"]
    assert (comparison["opened"], comparison["closed"]) == ([], [])


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("part <'CMP-3'> sparePump", "part sparePump"),
        ("part <'CMP-1'> mainPump", "part <'CMP-9'> mainPump"),
    ],
)
def test_a_component_whose_short_name_changes_is_matched_by_its_iri(
    library, tmp_path, capsys, before, after
):
    directory = gap_repository(tmp_path)
    commit = git(directory, "rev-parse", "HEAD")
    git(directory, "tag", "v1")
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(f'\n[tag.v1]\ncommit = "{commit}"\n')
    source = directory / "gaps.sysml"
    source.write_text(source.read_text(encoding="utf-8").replace(before, after), encoding="utf-8")
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Change the short name of a component")
    assert main(report_arguments(directory, library, "--compare", "v1", "--json")) == 0
    comparison = json.loads(capsys.readouterr().out)["comparison"]
    unmatched = set(UNMATCHED) - {"changed"}
    assert {key: comparison[key] for key in unmatched} == dict.fromkeys(unmatched, [])


def component(iri, label):
    return report.Component(report.Labeled(iri, label), (), ())


def compared_components(base_components, base_names, other_components, other_names):
    """Compare a ref holding ``base_components`` and the short names ``base_names`` with a
    ref holding ``other_components`` and ``other_names``."""
    base = Report("refs/tags/v1", "a" * 40, (), (), base_components, (), short_names=base_names)
    other = Report(
        "refs/heads/main", "b" * 40, (), (), other_components, (), short_names=other_names
    )
    return compare(base, other)


def test_a_node_is_paired_by_its_iri_before_its_short_name():
    kept, taken = component("urn:x:kept", "CMP-9"), component("urn:x:taken", "CMP-1")
    comparison = compared_components(
        (component("urn:x:kept", "CMP-1"),),
        (("urn:x:kept", "CMP-1"),),
        (kept, taken),
        (("urn:x:kept", "CMP-9"), ("urn:x:taken", "CMP-1")),
    )
    assert comparison.added_components == (taken,)
    assert comparison.removed_components == ()


def test_an_unpaired_node_is_paired_by_a_short_name_one_unpaired_node_of_each_ref_holds():
    named, moved = component("urn:x:a/named", "CMP-9"), component("urn:x:b/named", "CMP-9")
    unnamed, renamed = component("urn:x:a/unnamed", "U"), component("urn:x:b/unnamed", "U")
    twice = component("urn:x:b/twice", "CMP-8")
    comparison = compared_components(
        (named, unnamed),
        (("urn:x:a/named", "CMP-9"), ("urn:x:a/twice", "CMP-8")),
        (moved, renamed, twice),
        (("urn:x:b/also-twice", "CMP-8"), ("urn:x:b/named", "CMP-9"), ("urn:x:b/twice", "CMP-8")),
    )
    assert comparison.added_components == (renamed, twice)
    assert comparison.removed_components == (unnamed,)
    assert comparison.changed_components == ()


def test_a_changed_row_paired_by_its_short_name_is_rendered_with_its_changes():
    def requirement_row(iri, text):
        unset = [()] * (len(report.Row._fields) - 3)
        return report.Row(report.Labeled(iri, "R-1"), None, (text,), *unset)

    old, new = "urn:x:a/requirement/R-1", "urn:x:b/requirement/R-1"
    base = Report(
        "refs/tags/v1",
        "a" * 40,
        (),
        (requirement_row(old, "old, wet"),),
        (),
        (),
        short_names=((old, "R-1"),),
    )
    other = Report(
        "refs/heads/main",
        "b" * 40,
        (),
        (requirement_row(new, "new, dry"),),
        (),
        (),
        short_names=((new, "R-1"),),
    )
    lines = render_comparison(compare(base, other)).splitlines()
    assert "| changed | R-1 | Text: +new, dry<br>-old, wet |" in lines


def test_a_column_that_loses_one_of_two_equal_values_is_named_without_a_value():
    def satisfying(iri, *requirements):
        return report.Component(
            report.Labeled(iri, "CMP-1"),
            tuple(report.Labeled(requirement, "R-1") for requirement in requirements),
            (),
        )

    comparison = compared_components(
        (satisfying("urn:x:c", "urn:x:r1", "urn:x:r2"),),
        (),
        (satisfying("urn:x:c", "urn:x:r1"),),
        (),
    )
    assert "| changed | CMP-1 | Satisfies:  |" in render_comparison(comparison).splitlines()


def test_only_the_unpaired_nodes_that_hold_a_short_name_are_counted():
    first, second = component("urn:x:a/first", "CMP-1"), component("urn:x:b/second", "CMP-1")
    comparison = compared_components(
        (first, component("urn:x:kept", "CMP-1")),
        (("urn:x:a/first", "CMP-1"), ("urn:x:kept", "CMP-1")),
        (second, component("urn:x:kept", "CMP-1")),
        (("urn:x:b/second", "CMP-1"), ("urn:x:kept", "CMP-1")),
    )
    assert (comparison.added_components, comparison.removed_components) == ((), ())


def test_a_gap_on_a_node_paired_by_its_short_name_is_neither_opened_nor_closed():
    base_gap = report.Gap(
        "violated-claim", report.Labeled("urn:x:GAP-1", "GAP-1"), report.Labeled("urn:x:a", "C")
    )
    other_gap = base_gap._replace(element=report.Labeled("urn:x:b", "C"))
    base = Report(
        "refs/tags/v1", "a" * 40, (), (), (), (base_gap,), short_names=(("urn:x:a", "C"),)
    )
    other = Report(
        "refs/heads/main", "b" * 40, (), (), (), (other_gap,), short_names=(("urn:x:b", "C"),)
    )
    comparison = compare(base, other)
    assert (comparison.opened, comparison.closed) == ((), ())


def test_weft_report_writes_json(library, tmp_path, capsys):
    directory = gap_repository(tmp_path)
    assert main(report_arguments(directory, library, "--json")) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["report"]["ref"] == "refs/heads/main"
    assert {gap["kind"] for gap in data["report"]["gaps"]} == set(FIXTURE_GAPS)


def test_weft_report_fails_on_a_ref_that_is_not_recorded(library, tmp_path, capsys):
    directory = gap_repository(tmp_path)
    arguments = report_arguments(directory, library)
    arguments[1] = "unrecorded"
    assert main(arguments) == 1
    assert "'unrecorded' is not a recorded ref" in capsys.readouterr().err


def write_inventory(directory):
    (directory / "tests.csv").write_text(
        "test,requirements\npump.test_margin,GAP-2;NO-SUCH\n", encoding="utf-8"
    )


def test_weft_report_reads_a_source_holon_paired_with_a_ref(library, tmp_path, capsys):
    directory = gap_repository(tmp_path)
    write_inventory(directory)
    paired_inventory(directory)
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Pair a test inventory with main")
    assert main(report_arguments(directory, library)) == 0
    captured = capsys.readouterr()
    assert "Source holons: inventory." in captured.out
    (line,) = [line for line in captured.out.splitlines() if line.startswith("| GAP-2 ")]
    assert "pump.test_margin (tag)" in line
    assert "weft: inventory: the key 'NO-SUCH' of " in captured.err


def test_weft_report_shows_each_linked_issues_state_without_a_network_request(
    library, tmp_path, capsys, monkeypatch
):
    directory = gap_repository(tmp_path)
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(
            '\n[source.issues-main]\nadapter = "issues"\npath = "issues.csv"\nref = "main"\n'
        )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Pair the issue snapshot with main")

    def refused(*arguments, **keywords):
        raise AssertionError("a report made a network request")

    monkeypatch.setattr(socket, "socket", refused)
    monkeypatch.setattr(issues, "request_page", refused)
    assert main(report_arguments(directory, library)) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[2].endswith("Source holons: issues-main.")
    assert lines[3] == (
        f"Issue state as synchronized at {SYNCHRONIZED_AT} (source holon issues-main)."
    )
    assert NOT_COMPUTED not in lines
    for label, states in FIXTURE_ISSUE_STATES.items():
        (line,) = [line for line in lines if line.startswith(f"| {label} |")]
        for state in states:
            assert f"(trackedBy, {state})" in line
    assert f"| [issue:1](<{ISSUE}1>) (trackedBy, open) |" in matrix_line("\n".join(lines), "GAP-1")
    for kind in ISSUE_GAP_KINDS:
        (expected,) = FIXTURE_ISSUE_GAPS[kind.name]
        assert f"| {kind.title} | 1 | {expected.replace(ISSUE, 'issue:')} |" in lines
    assert main(report_arguments(directory, library, "--json")) == 0
    data = json.loads(capsys.readouterr().out)["report"]
    assert data["synchronized"] == [{"source": "issues-main", "time": SYNCHRONIZED_AT}]
    (third,) = [row for row in data["rows"] if row["requirement"]["label"] == "GAP-3"]
    assert third["issues"] == [
        {
            "target": {"iri": f"{ISSUE}3", "label": "issue:3"},
            "basis": "trackedBy",
            "state": "closed",
            "state_reason": "completed",
        }
    ]
    assert {gap["kind"] for gap in data["gaps"]} == {*FIXTURE_GAPS, *FIXTURE_ISSUE_GAPS}


def test_weft_report_shows_each_linked_tests_inventory_state_and_latest_result(
    library, tmp_path, capsys
):
    directory = gap_repository(tmp_path)
    (directory / "tests.csv").write_bytes(FIXTURE_INVENTORY)
    (directory / "first.xml").write_bytes(
        fixture_report_xml("<failure />", "2026-12-13T08:00:00+00:00")
    )
    (directory / "second.xml").write_bytes(fixture_report_xml("", "2026-12-13T09:00:00+00:00"))
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Add a test inventory and two test reports")
    at = git(directory, "rev-parse", "HEAD")
    paired_inventory(directory)
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        for name, commit in (("first", FIRST_COMMIT), ("second", SECOND_COMMIT)):
            configuration.write(
                f'\n[source.results-{name}]\nadapter = "test-results"\npath = "{name}.xml"\n'
                f'at = "{at}"\ntested-commit = "{commit}"\n'
            )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Name the inventory and the reports")
    assert main(report_arguments(directory, library)) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[2].endswith("Source holons: inventory.")
    assert f"pump.test_mass (validatedBy, inventoried, {SECOND_RUN_LINK})" in matrix_line(
        "\n".join(lines), "GAP-1"
    )
    assert f"| [{TEST_FLOW_KEY}](<{TEST_FLOW}>) (validatedBy, not inventoried, no result) |" in (
        matrix_line("\n".join(lines), "GAP-6")
    )
    (kind,) = TEST_GAP_KINDS
    (expected,) = FIXTURE_TEST_GAPS[kind.name]
    assert f"| {kind.title} | 1 | {expected.replace(TEST_FLOW, TEST_FLOW_KEY)} |" in lines
    assert main(report_arguments(directory, library, "--json")) == 0
    data = json.loads(capsys.readouterr().out)["report"]
    assert data["inventories"] == ["inventory"]
    assert data["results"] == ["results-first", "results-second"]
    assert {gap["kind"] for gap in data["gaps"]} == {*FIXTURE_GAPS, *FIXTURE_TEST_GAPS}
    (sixth,) = [row for row in data["rows"] if row["requirement"]["label"] == "GAP-6"]
    assert sixth["tests"] == [
        {
            "target": {"iri": TEST_FLOW, "label": TEST_FLOW_KEY},
            "basis": "validatedBy",
            "state": "not inventoried, no result",
        }
    ]
    (gap,) = [gap for gap in data["gaps"] if gap["kind"] == kind.name]
    assert gap["element"] == {"iri": TEST_FLOW, "label": TEST_FLOW_KEY}


def test_a_ref_with_working_tree_model_settings_and_an_issue_snapshot_states_both(
    library, tmp_path, capsys
):
    directory = gap_repository(tmp_path)
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(
            '\n[source.issues-main]\nadapter = "issues"\npath = "issues.csv"\nref = "main"\n'
        )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Pair the issue snapshot with main")
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write('\n[model]\nsources = ["*.sysml"]\nprofile = true\n')
    head = git(directory, "rev-parse", "HEAD")
    blob = git(directory, "hash-object", CONFIGURATION_FILE)
    arguments = [
        "report",
        "main",
        "--configuration",
        str(directory / CONFIGURATION_FILE),
        "--library",
        str(library),
    ]
    assert main(arguments) == 0, capsys.readouterr().err
    lines = capsys.readouterr().out.splitlines()
    assert lines[2:4] == [
        f"Commit `{head}`. The `[model]` settings were read from the working tree's "
        f"`weft.toml`, object id `{blob}`, which `HEAD` (`{head}`) does not hold. "
        "Source holons: issues-main.",
        f"Issue state as synchronized at {SYNCHRONIZED_AT} (source holon issues-main).",
    ]
    assert main([*arguments, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)["report"]
    assert list(data)[-5:-2] == ["synchronized", "configuration_commit", "working_tree"]
    assert data["synchronized"] == [{"source": "issues-main", "time": SYNCHRONIZED_AT}]
    assert data["configuration_commit"] == head
    assert data["working_tree"] == {"blob": blob, "head": head, "differs_from_head": True}
    assert main([*arguments, "--compare", "main"]) == 0
    comparison = capsys.readouterr().out.split("# Comparison of ")[1].splitlines()
    assert (
        comparison[3:5]
        == [
            f"Issue state of refs/heads/main as synchronized at {SYNCHRONIZED_AT} "
            "(source holon issues-main).",
        ]
        * 2
    )


def test_an_uncommitted_source_table_reaches_only_a_ref_whose_commit_has_no_configuration(
    library, tmp_path, capsys
):
    directory = gap_repository(tmp_path)
    write_inventory(directory)
    git(directory, "add", "tests.csv")
    git(directory, "commit", "-q", "-m", "Add a test inventory")
    paired_inventory(directory)
    assert main(report_arguments(directory, library)) == 0
    assert "Source holons: none." in capsys.readouterr().out
    git(directory, "rm", "-q", "--cached", CONFIGURATION_FILE)
    git(directory, "commit", "-q", "-m", "Untrack the configuration")
    git(directory, "add", CONFIGURATION_FILE)
    assert main(report_arguments(directory, library)) == 0
    assert "Source holons: inventory." in capsys.readouterr().out


def test_an_issue_snapshot_is_minted_with_the_bases_of_its_refs_configuration(
    library, tmp_path, capsys
):
    directory = gap_repository(tmp_path)
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(
            '\n[source.issues-main]\nadapter = "issues"\npath = "issues.csv"\nref = "main"\n'
        )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Pair the issue snapshot with main")
    committed = (directory / CONFIGURATION_FILE).read_text(encoding="utf-8")
    edited = committed.replace(ISSUE, "https://example.org/weft/elsewhere/issue/")
    assert edited != committed
    (directory / CONFIGURATION_FILE).write_text(edited, encoding="utf-8")
    assert main(report_arguments(directory, library)) == 0
    assert f"{ISSUE}1 (trackedBy, open)" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("kind", "table"),
    [
        ("issue", 'kind = "issue"\n'),
        ("gh", f'kind = "gh"\n\n[key-kind.gh]\nbase = "{ISSUE}"\n'),
    ],
)
def test_weft_report_refuses_two_issue_snapshots_of_one_base_paired_with_one_ref(
    library, tmp_path, capsys, kind, table
):
    directory = gap_repository(tmp_path)
    older = (GAPS / "issues.csv").read_text(encoding="utf-8")
    older = older.replace(SYNCHRONIZED_AT, "2026-12-01T00:00:00Z")
    older = older.replace("3,closed,completed,", "3,open,reopened,").replace(
        ",false,2026-12-01T09:00:00Z", ",false,"
    )
    (directory / "older.csv").write_text(older, encoding="utf-8", newline="")
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(
            '\n[source.issues-main]\nadapter = "issues"\npath = "issues.csv"\nref = "main"\n'
            '\n[source.issues-older]\nadapter = "issues"\npath = "older.csv"\n'
            f'ref = "refs/heads/main"\n{table}'
        )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Pair two issue snapshots with main")
    assert main(report_arguments(directory, library)) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "weft: the sources 'issues-main' and 'issues-older' are issue snapshots paired with "
        f"refs/heads/main whose key kinds 'issue' and {kind!r} resolve to one base, {ISSUE}; "
        "a ref pairs with one issue snapshot of each base, so that a report shows one state "
        "of an issue\n"
    )
    committed = (directory / CONFIGURATION_FILE).read_text(encoding="utf-8")
    uncommitted = committed.replace(
        f'[key-kind.gh]\nbase = "{ISSUE}"', f'[key-kind.gh]\nbase = "{ISSUE}gh/"'
    )
    (directory / CONFIGURATION_FILE).write_text(uncommitted, encoding="utf-8")
    assert main(report_arguments(directory, library)) == 1
    assert "resolve to one base" in capsys.readouterr().err


TICKET = "https://example.org/weft/gap-fixture/ticket/"
TICKETS = f"""# synchronized-at: 2026-12-20T09:00:00Z
# synchronized-from: {TICKET}
key,state,state_reason,title,labels,pull_request,closed_at
PROJ-3,closed,done,,,false,2026-12-19T16:00:00Z
"""


def test_weft_report_reads_issue_snapshots_of_two_key_kinds_paired_with_one_ref(
    library, tmp_path, capsys
):
    directory = gap_repository(tmp_path)
    model = directory / "gaps.sysml"
    text = model.read_text(encoding="utf-8")
    for number in (3, 8):
        text = text.replace(
            f'trackedBy = "issue:{number}";', f'trackedBy = "ticket:PROJ-{number}";'
        )
    model.write_text(text, encoding="utf-8")
    (directory / "tickets.csv").write_text(TICKETS, encoding="utf-8", newline="")
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(
            f'\n[key-kind.ticket]\nbase = "{TICKET}"\n'
            '\n[source.issues-main]\nadapter = "issues"\npath = "issues.csv"\nref = "main"\n'
            '\n[source.tickets-main]\nadapter = "issues"\npath = "tickets.csv"\nref = "main"\n'
            'kind = "ticket"\n'
        )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Track two requirements in a second issue system")
    assert main(report_arguments(directory, library)) == 0
    output = capsys.readouterr().out
    lines = output.splitlines()
    assert lines[2].endswith("Source holons: issues-main, tickets-main.")
    assert lines[3:5] == [
        f"Issue state as synchronized at {SYNCHRONIZED_AT} (source holon issues-main).",
        "Issue state as synchronized at 2026-12-20T09:00:00Z (source holon tickets-main).",
    ]
    assert f"| [ticket:PROJ-3](<{TICKET}PROJ-3>) (trackedBy, closed: done) |" in matrix_line(
        output, "GAP-3"
    )
    assert "(trackedBy, not synchronized)" in matrix_line(output, "GAP-8")
    expected = {
        "unsynchronized-issue": "GAP-8 tracked by ticket:PROJ-8",
        "closed-issues": "GAP-3",
    }
    for kind in ISSUE_GAP_KINDS:
        assert f"| {kind.title} | 1 | {expected[kind.name]} |" in lines


def test_weft_report_fails_on_a_source_file_it_cannot_read(library, tmp_path, capsys):
    directory = gap_repository(tmp_path)
    paired_inventory(directory, "missing.csv")
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Pair a missing test inventory with main")
    assert main(report_arguments(directory, library)) == 1
    error = capsys.readouterr().err
    assert error.startswith("weft: source 'inventory': no file missing.csv at ")
    assert error.count("\n") == 1


def test_weft_report_writes_a_toolkit_error_of_several_lines_as_one_line(library, tmp_path, capsys):
    directory = gap_repository(tmp_path)
    arguments = [
        argument for argument in report_arguments(directory, library) if argument != "--profile"
    ]
    assert main(arguments) == 1
    error = capsys.readouterr().err
    assert error.startswith("weft: unresolved references: gaps.sysml:")
    assert re.search(r" \(and \d+ more\)\n$", error)
    assert error.count("\n") == 1


def test_weft_report_names_a_standard_library_path_that_is_not_a_directory(
    library, tmp_path, capsys
):
    directory = gap_repository(tmp_path)
    missing = tmp_path / "no-library"
    arguments = report_arguments(directory, library)
    arguments[arguments.index("--library") + 1] = str(missing)
    assert main(arguments) == 1
    assert capsys.readouterr().err == (
        f"weft: the standard library directory {missing} is not a directory\n"
    )


def test_one_line_keeps_the_first_line_and_counts_the_rest():
    assert one_line("one line") == "one line"
    assert one_line("references:\n a\n b\n c\n") == "references: a (and 2 more)"
    assert one_line("first\nsecond") == "first (and 1 more)"


def test_a_table_cell_escapes_the_column_separator():
    assert cell(["a|b", "c"]) == "a&#124;b<br>c"
    assert cell([]) == "none"


def test_two_violated_claims_on_one_requirement_are_two_gaps_across_refs():
    requirement = report.Labeled("urn:r", "R")
    first, second = report.Labeled("urn:a", "A"), report.Labeled("urn:b", "B")
    base = Report(
        "refs/tags/v1", "a" * 40, (), (), (), (report.Gap("violated-claim", requirement, first),)
    )
    other = Report(
        "refs/heads/main",
        "b" * 40,
        (),
        (),
        (),
        (report.Gap("violated-claim", requirement, second),),
    )
    comparison = compare(base, other)
    assert [gap.element for gap in comparison.opened] == [second]
    assert [gap.element for gap in comparison.closed] == [first]


def test_no_text_of_a_report_or_a_comparison_is_markup():
    hostile = "`x\n<script>alert(1)</script>` | ~~~{raw} html \\"
    written = (
        "&#96;x &#60;script&#62;alert(1)&#60;/script&#62;&#96; &#124; "
        "&#126;&#126;&#126;&#123;raw&#125; html &#92;"
    )
    requirement = report.Labeled("urn:r", f"R {hostile}")
    component = report.Labeled("urn:c", f"C {hostile}")
    base = Report("refs/tags/v1", "a" * 40, (), (), (), ())
    other = Report(
        f"refs/heads/{hostile}",
        "b" * 40,
        (f"S {hostile}",),
        (),
        (report.Component(component, (requirement,), ()),),
        (report.Gap("violated-claim", requirement, component),),
    )
    rendered = render_report(other)
    assert rendered.splitlines()[0] == f"# Traceability of refs/heads/{written}"
    assert f"Commit `{'b' * 40}`. Source holons: S {written}." in rendered.splitlines()
    assert f"| C {written} | R {written} |" in rendered.splitlines()
    compared = render_comparison(compare(base, other))
    assert compared.splitlines()[0] == f"# Comparison of refs/tags/v1 with refs/heads/{written}"
    assert f"| new | C {written} | |" in compared.splitlines()
    for text in (rendered, compared):
        assert "<script" not in text and "`x" not in text and "~~~" not in text
        lines = text.splitlines()
        assert len(lines) == len(text.split("\n")) - 1
        assert all(line.endswith("|") for line in lines if line.startswith("|"))


def numbered_graph(*identifiers):
    """A graph of one thread requirement per identifier, each with that short name."""
    graph = Graph()
    for identifier in identifiers:
        requirement = NUMBERED[f"requirement/{identifier}"]
        graph.add((requirement, RDF.type, PROJECTION.ThreadRequirement))
        graph.add((requirement, PROJECTION.shortName, Literal(identifier)))
    return graph


def test_rows_values_and_gaps_are_in_natural_order_of_their_identifiers():
    graph = numbered_graph("R10.1", "R9.10", "R9.2", "R2.1")
    for derived in ("R9.10", "R9.2"):
        derivation = NUMBERED[f"derivation/{derived}"]
        graph.add((derivation, RDF.type, PROJECTION.Derivation))
        graph.add((derivation, PROJECTION.originalRequirement, NUMBERED["requirement/R2.1"]))
        graph.add((derivation, PROJECTION.derivedRequirement, NUMBERED[f"requirement/{derived}"]))
    for part in ("part10", "part9"):
        graph.add((NUMBERED[part], RDF.type, PROJECTION.StereotypedPart))
        graph.add((NUMBERED[part], PROJECTION.shortName, Literal(part)))
    analysis = analyze(graph)
    expected = ["R2.1", "R9.2", "R9.10", "R10.1"]
    assert [row.requirement.label for row in analysis.rows] == expected
    assert [derived.label for derived in analysis.rows[0].derived] == ["R9.2", "R9.10"]
    assert [component.component.label for component in analysis.components] == ["part9", "part10"]
    assert [gap.subject.label for gap in analysis.gaps if gap.kind == "unsatisfied"] == expected
    data = as_data(fixture_report(analysis))
    assert [row["requirement"]["label"] for row in data["rows"]] == expected


def test_texts_that_differ_only_in_leading_zeros_have_one_order():
    texts = ["v1", "v01", "v001", "v2", "v10"]
    expected = ("v001", "v01", "v1", "v2", "v10")
    for rotation in range(len(texts)):
        assert report.ordered(texts[rotation:] + texts[:rotation]) == expected


def test_a_run_of_digits_of_any_length_is_ordered_as_a_number():
    long = "9" * 5000
    texts = [f"R{long}0", f"R1{long}", f"R{long}", f"R0{long}", "R10", "R9", "R٣", "R2"]
    assert report.ordered(texts) == (
        "R2",
        "R٣",
        "R9",
        "R10",
        f"R0{long}",
        f"R{long}",
        f"R1{long}",
        f"R{long}0",
    )


KEY_BASES = {
    "issue": "https://example.org/numbered/issue/",
    "test": "https://example.org/numbered/test/",
    "decision": "https://example.org/numbered/issue/decision/",
    "commit": "https://example.org/numbered/commit/",
}


def test_a_link_with_no_label_renders_as_its_key_linked_to_its_iri_and_json_keeps_the_iri():
    graph = numbered_graph("R1")
    requirement = NUMBERED["requirement/R1"]
    test = "https://example.org/numbered/test/src%2Fx%2Ftest_y%2Epy%3A%3Atest_z%5Ba%5D"
    issue = "https://example.org/numbered/issue/42"
    decision = "https://example.org/numbered/issue/decision/0016"
    elsewhere = "https://example.org/elsewhere/7"
    graph.add((requirement, OSLC_RM.validatedBy, URIRef(test)))
    for target in (issue, decision, elsewhere):
        graph.add((requirement, OSLC_RM.trackedBy, URIRef(target)))
    analysis = analyze(graph, KEY_BASES)
    (row,) = analysis.rows
    assert [link.target for link in row.tests] == [
        report.Labeled(test, "test:src/x/test_y.py::test_z[a]")
    ]
    assert [link.target.label for link in row.issues] == ["decision:0016", elsewhere, "issue:42"]
    line = matrix_line(render_report(fixture_report(analysis), KEY_BASES), "R1")
    assert f"[test:src/x/test_y.py::test_z&#91;a&#93;](<{test}>) (validatedBy)" in line
    assert f"[decision:0016](<{decision}>) (trackedBy)<br>{elsewhere} (trackedBy)" in line
    assert "%2F" not in line.replace(test, "")
    data = as_data(fixture_report(analysis))
    assert data["rows"][0]["tests"][0]["target"]["iri"] == test
    assert [link.target.label for link in analyze(graph).rows[0].tests] == [test]


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("a\\", "test:a&#92;"),
        ("pkg/__init__.py::test_x", "test:pkg/&#95;&#95;init&#95;&#95;.py::test_x"),
        ("_a_", "test:&#95;a&#95;"),
        ("a*b*", "test:a&#42;b&#42;"),
        ("`a`", "test:&#96;a&#96;"),
        ("a<b>&amp;", "test:a&#60;b&#62;&#38;amp;"),
        ("a|b", "test:a&#124;b"),
        ("~~a~~", "test:&#126;&#126;a&#126;&#126;"),
    ],
)
def test_a_key_is_the_literal_text_of_its_markdown_link(name, text):
    graph = numbered_graph("R1")
    test = KEY_BASES["test"] + escape_name(name)
    graph.add((NUMBERED["requirement/R1"], OSLC_RM.validatedBy, URIRef(test)))
    line = matrix_line(render_report(fixture_report(analyze(graph, KEY_BASES)), KEY_BASES), "R1")
    assert f"| [{text}](<{test}>) (validatedBy) |" in line


def test_a_key_is_of_the_kind_with_the_longest_base_that_resolves_to_the_iri():
    nested = {"issue": "https://x/issue/", "decision": "https://x/issue/decision-"}
    assert report.trace_key("https://x/issue/decision-16", nested) == "decision:16"
    assert report.trace_key("https://x/issue/16", nested) == "issue:16"
    later = {"a": "https://x/a/", "b": "https://x/a/b-"}
    assert report.trace_key("https://x/a/b-1", later) == "b:1"
    assert report.trace_key("https://x/issue/a/b", nested) is None
    assert report.trace_key("https://x/issue/4%32", nested) is None
    assert report.trace_key("https://x/issue/", nested) is None


def test_a_test_a_source_holon_names_keeps_its_name_and_is_not_a_markdown_link():
    graph = numbered_graph("R1")
    test = URIRef("https://example.org/numbered/test/suite%2Ecase")
    graph.add((test, TEST.taggedWith, NUMBERED["requirement/R1"]))
    graph.add((test, TEST.name, Literal("suite.case")))
    analysis = analyze(graph, KEY_BASES)
    line = matrix_line(render_report(fixture_report(analysis), KEY_BASES), "R1")
    assert "| suite.case (tag) |" in line


def test_weft_report_renders_the_models_trace_keys(library, tmp_path, capsys):
    directory = gap_repository(tmp_path)
    assert main(report_arguments(directory, library)) == 0
    line = matrix_line(capsys.readouterr().out, "GAP-1")
    base = "https://example.org/weft/gap-fixture/"
    assert f"| [issue:1](<{base}issue/1>) (trackedBy) |" in line
    assert f"| [test:pump.test_mass](<{base}test/pump%2Etest_mass>) (validatedBy) |" in line


def headings(rendered, first):
    (line,) = [line for line in rendered.splitlines() if line.startswith(f"| {first} |")]
    return [heading.strip() for heading in line.strip("|").split("|")]


def test_the_optional_columns_are_rendered_only_when_a_report_has_values_for_them():
    graph = numbered_graph("R1")
    part = NUMBERED["part"]
    graph.add((part, RDF.type, PROJECTION.StereotypedPart))
    graph.add((part, PROJECTION.shortName, Literal("part")))
    bare = render_report(fixture_report(analyze(graph)))
    for heading in ("Name", "Status", "Constrains"):
        assert heading not in headings(bare, "Requirement")
    assert headings(bare, "Component") == ["Component", "Satisfies"]
    assert matrix_line(bare, "R1").count("|") == len(COLUMNS) + 2 - len(OPTIONAL_COLUMNS)
    assert matrix_line(bare, "part") == "| part | none |"
    graph.add((NUMBERED["requirement/R1"], PROJECTION.declaredName, Literal("first")))
    graph.add((NUMBERED["requirement/R1"], PROJECTION.implementationStatus, PROJECTION.verified))
    graph.add((NUMBERED["requirement/R1"], PROJECTION.constrains, part))
    entry = NUMBERED["command/part.RESET"]
    graph.add((entry, RDF.type, DICTIONARY.Command))
    graph.add((entry, DICTIONARY.name, Literal("part.RESET")))
    graph.add((entry, DICTIONARY.definedBy, part))
    full = render_report(fixture_report(analyze(graph)))
    assert headings(full, "Requirement") == ["Requirement", *COLUMNS.values()]
    assert headings(full, "Component") == ["Component", *COMPONENT_COLUMNS.values()]
    assert matrix_line(full, "R1").startswith("| R1 | first |")
    assert matrix_line(full, "part") == "| part | none | R1 | part.RESET (command) |"


def claimed_graph(*verdicts):
    """A graph of ``R1`` and one satisfy claim on it per verdict, by ``part{n}``."""
    graph = numbered_graph("R1")
    for index, verdict in enumerate(verdicts):
        claim, part = NUMBERED[f"claim/{index}"], NUMBERED[f"part{index}"]
        graph.add((claim, RDF.type, PROJECTION.SatisfyClaim))
        graph.add((claim, PROJECTION.requirement, NUMBERED["requirement/R1"]))
        graph.add((claim, PROJECTION.satisfiedBy, part))
        graph.add((claim, PROJECTION.verdict, Literal(verdict)))
        graph.add((part, PROJECTION.shortName, Literal(f"part{index}")))
    return graph


def test_the_matrix_states_the_verdict_once_when_every_claim_is_undecided():
    analysis = analyze(claimed_graph("undecided", "undecided"))
    assert [claim.verdict for claim in analysis.rows[0].satisfied_by] == ["undecided"] * 2
    rendered = render_report(fixture_report(analysis))
    assert "Satisfied by" in headings(rendered, "Requirement")
    assert "| part0<br>part1 |" in matrix_line(rendered, "R1")
    assert rendered.count("undecided") == 1
    assert "The verdict of every satisfy claim is `undecided`." in rendered.splitlines()
    mixed = render_report(fixture_report(analyze(claimed_graph("undecided", "satisfied"))))
    assert COLUMNS["satisfied_by"] in headings(mixed, "Requirement")
    assert "| part0 (undecided)<br>part1 (satisfied) |" in matrix_line(mixed, "R1")
    assert report.ALL_UNDECIDED not in mixed
    assert report.ALL_UNDECIDED not in render_report(fixture_report(analyze(numbered_graph("R1"))))


def synchronized_issue(graph, number, state, reason=None):
    issue = URIRef(f"{KEY_BASES['issue']}{number}")
    graph.add((issue, RDF.type, ISSUE_VOCABULARY.Issue))
    graph.add((issue, ISSUE_VOCABULARY.state, Literal(state)))
    if reason is not None:
        graph.add((issue, ISSUE_VOCABULARY.stateReason, Literal(reason)))


def tracked_graph(*numbers):
    graph = numbered_graph("R1")
    for number in numbers:
        tracked = URIRef(f"{KEY_BASES['issue']}{number}")
        graph.add((NUMBERED["requirement/R1"], OSLC_RM.trackedBy, tracked))
    return graph


def test_a_synchronized_issue_is_its_key_linked_to_its_iri_with_its_state_in_number_order():
    graph = tracked_graph(9, 10, 20, 100)
    synchronized_issue(graph, 10, "open")
    synchronized_issue(graph, 9, "closed", "not_planned")
    analysis = analyze(graph, KEY_BASES, issues_synchronized=True)
    (row,) = analysis.rows
    base = KEY_BASES["issue"]
    assert [(link.target.label, link.state, link.state_reason) for link in row.issues] == [
        ("issue:9", "closed", "not_planned"),
        ("issue:10", "open", None),
        ("issue:20", "not synchronized", None),
        ("issue:100", "not synchronized", None),
    ]
    line = matrix_line(render_report(fixture_report(analysis), KEY_BASES), "R1")
    assert (
        f"| [issue:9](<{base}9>) (trackedBy, closed: not_planned)<br>"
        f"[issue:10](<{base}10>) (trackedBy, open)<br>"
        f"[issue:20](<{base}20>) (trackedBy, not synchronized)<br>"
        f"[issue:100](<{base}100>) (trackedBy, not synchronized) |"
    ) in line
    unsynchronized = [gap for gap in analysis.gaps if gap.kind == "unsynchronized-issue"]
    assert [report.gap_text(gap) for gap in unsynchronized] == [
        "R1 tracked by issue:20",
        "R1 tracked by issue:100",
    ]
    assert unsynchronized[0].element == report.Labeled(f"{base}20", "issue:20")
    data = as_data(fixture_report(analysis))
    assert data["rows"][0]["issues"][0] == {
        "target": {"iri": f"{base}9", "label": "issue:9"},
        "basis": "trackedBy",
        "state": "closed",
        "state_reason": "not_planned",
    }
    assert data["rows"][0]["issues"][1] == {
        "target": {"iri": f"{base}10", "label": "issue:10"},
        "basis": "trackedBy",
        "state": "open",
    }
    unlabeled = analyze(graph, issues_synchronized=True).rows[0].issues
    assert [link.target.label for link in unlabeled] == [f"{base}{n}" for n in (9, 10, 20, 100)]


def test_a_state_reason_that_holds_the_column_separator_stays_in_its_cell():
    graph = tracked_graph(9)
    synchronized_issue(graph, 9, "closed", "moved | elsewhere")
    analysis = analyze(graph, KEY_BASES, issues_synchronized=True)
    line = matrix_line(render_report(fixture_report(analysis), KEY_BASES), "R1")
    issue = f"[issue:9](<{KEY_BASES['issue']}9>)"
    assert f"| {issue} (trackedBy, closed: moved &#124; elsewhere) |" in line
    assert line.count(" | ") == matrix_line(
        render_report(fixture_report(analyze(tracked_graph(9), KEY_BASES)), KEY_BASES), "R1"
    ).count(" | ")


def test_a_comparison_states_an_issues_key_and_its_state_on_each_side():
    before = tracked_graph(9, 10)
    synchronized_issue(before, 9, "open")
    synchronized_issue(before, 10, "open")
    after = tracked_graph(9, 10)
    synchronized_issue(after, 9, "closed", "completed")
    synchronized_issue(after, 10, "open")
    base = fixture_report(analyze(before, KEY_BASES, issues_synchronized=True), "refs/tags/v1")
    other = fixture_report(analyze(after, KEY_BASES, issues_synchronized=True))
    comparison = compare(base, other)
    rendered = render_comparison(comparison)
    assert (
        "| changed | R1 | Issues: +issue:9 (trackedBy, closed: completed)<br>"
        "-issue:9 (trackedBy, open) |"
    ) in rendered.splitlines()
    assert "issue:10" not in rendered
    (changed,) = as_data(comparison)["changed"]
    (change,) = changed["changes"]
    assert change["column"] == "issues"
    assert change["added"] == ["issue:9 (trackedBy, closed: completed)"]


def numbered_test(name):
    return URIRef(KEY_BASES["test"] + escape_name(name))


def validated_graph(*names):
    """A graph of ``R1`` validated by one test per name, each a key of the test kind."""
    graph = numbered_graph("R1")
    for name in names:
        graph.add((NUMBERED["requirement/R1"], OSLC_RM.validatedBy, numbered_test(name)))
    return graph


def inventoried_test(graph, name):
    graph.add((numbered_test(name), RDF.type, TEST.Test))
    graph.add((numbered_test(name), TEST.name, Literal(name)))


def add_result(results, name, outcome, commit, started=None):
    result = URIRef(f"{numbered_test(name)}/result/{commit}")
    results.add((result, RDF.type, TEST.Result))
    results.add((result, TEST.resultOf, numbered_test(name)))
    results.add((result, TEST.outcome, Literal(outcome)))
    results.add((result, TEST.ranAt, NUMBERED[f"commit/{commit}"]))
    if started is not None:
        results.add((result, TEST.startedAt, Literal(started, datatype=XSD.dateTime)))


def test_a_linked_test_is_its_key_linked_to_its_iri_with_its_inventory_state_and_results():
    graph = validated_graph("suite.case10", "suite.case9", "suite.case2")
    inventoried_test(graph, "suite.case2")
    results = Graph()
    add_result(results, "suite.case10", "passed", "c1")
    add_result(results, "suite.case2", "failed", "c1", "2026-12-13T09:00:00Z")
    add_result(results, "suite.case2", "passed", "c0", "2026-12-13T08:00:00Z")
    analysis = analyze(graph, KEY_BASES, tests_inventoried=True, results=results)
    (row,) = analysis.rows
    ten, nine = numbered_test("suite.case10"), numbered_test("suite.case9")
    assert [(link.target.label, link.state) for link in row.tests] == [
        ("suite.case2", f"inventoried, failed at {NUMBERED}commit/c1"),
        ("test:suite.case9", "not inventoried, no result"),
        ("test:suite.case10", f"not inventoried, passed at {NUMBERED}commit/c1"),
    ]
    rendered = render_report(fixture_report(analysis)._replace(inventories=("tests",)), KEY_BASES)
    assert (
        f"| suite.case2 (validatedBy, inventoried, failed at [c1](<{NUMBERED}commit/c1>))<br>"
        f"[test:suite.case9](<{nine}>) (validatedBy, not inventoried, no result)<br>"
        f"[test:suite.case10](<{ten}>) (validatedBy, not inventoried, "
        f"passed at [c1](<{NUMBERED}commit/c1>)) |"
    ) in matrix_line(rendered, "R1")
    (kind,) = TEST_GAP_KINDS
    assert (
        f"| {kind.title} | 2 | R1 validated by test:suite.case9<br>"
        "R1 validated by test:suite.case10 |"
    ) in rendered.splitlines()
    data = as_data(fixture_report(analysis))
    assert data["rows"][0]["tests"][2] == {
        "target": {"iri": str(ten), "label": "test:suite.case10"},
        "basis": "validatedBy",
        "state": f"not inventoried, passed at {NUMBERED}commit/c1",
    }
    gaps = [gap for gap in data["gaps"] if gap["kind"] == kind.name]
    assert [gap["element"] for gap in gaps] == [
        {"iri": str(nine), "label": "test:suite.case9"},
        {"iri": str(ten), "label": "test:suite.case10"},
    ]
    unlabeled = analyze(graph, tests_inventoried=True, results=results).rows[0].tests
    assert [link.target.label for link in unlabeled] == [str(nine), str(ten), "suite.case2"]


def test_one_report_states_issue_state_and_test_results_without_a_network_request(
    library, tmp_path, capsys, monkeypatch
):
    directory = gap_repository(tmp_path)
    (directory / "tests.csv").write_bytes(FIXTURE_INVENTORY)
    (directory / "run.xml").write_bytes(fixture_report_xml("", "2026-12-13T09:00:00+00:00"))
    paired_inventory(directory)
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(
            '\n[source.issues-main]\nadapter = "issues"\npath = "issues.csv"\nref = "main"\n'
        )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Add a test inventory and a test report")
    at = git(directory, "rev-parse", "HEAD")
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as configuration:
        configuration.write(
            f'\n[source.results]\nadapter = "test-results"\npath = "run.xml"\n'
            f'at = "{at}"\ntested-commit = "{SECOND_COMMIT}"\n'
        )
    git(directory, "add", ".")
    git(directory, "commit", "-q", "-m", "Name the test report")

    def refused(*arguments, **keywords):
        raise AssertionError("a report made a network request")

    monkeypatch.setattr(socket, "socket", refused)
    monkeypatch.setattr(issues, "request_page", refused)
    assert main(report_arguments(directory, library)) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[2].endswith("Source holons: inventory, issues-main.")
    assert lines[3] == (
        f"Issue state as synchronized at {SYNCHRONIZED_AT} (source holon issues-main)."
    )
    assert NOT_COMPUTED not in lines
    first = matrix_line("\n".join(lines), "GAP-1")
    assert f"| [issue:1](<{ISSUE}1>) (trackedBy, open) |" in first
    assert f"| pump.test_mass (validatedBy, inventoried, {SECOND_RUN_LINK}) |" in first
    assert (
        f"| [issue:6](<{ISSUE}6>) (trackedBy, closed: completed) | none | "
        f"[{TEST_FLOW_KEY}](<{TEST_FLOW}>) (validatedBy, not inventoried, no result) |"
    ) in matrix_line("\n".join(lines), "GAP-6")
    expected = {
        kind.title: next(iter(FIXTURE_ISSUE_GAPS[kind.name])).replace(ISSUE, "issue:")
        for kind in ISSUE_GAP_KINDS
    }
    (kind,) = TEST_GAP_KINDS
    expected[kind.title] = next(iter(FIXTURE_TEST_GAPS[kind.name])).replace(
        TEST_FLOW, TEST_FLOW_KEY
    )
    for title, entry in expected.items():
        assert f"| {title} | 1 | {entry} |" in lines
    titles = [line.split(" | ")[0][2:] for line in lines[lines.index("## Gap analysis") + 4 :]]
    assert titles[-3:] == list(expected)
    assert main(report_arguments(directory, library, "--json")) == 0
    data = json.loads(capsys.readouterr().out)["report"]
    assert data["synchronized"] == [{"source": "issues-main", "time": SYNCHRONIZED_AT}]
    assert data["inventories"] == ["inventory"]
    assert data["results"] == ["results"]
    (sixth,) = [row for row in data["rows"] if row["requirement"]["label"] == "GAP-6"]
    assert (sixth["issues"][0]["state"], sixth["issues"][0]["state_reason"]) == (
        "closed",
        "completed",
    )
    assert sixth["tests"][0]["target"] == {"iri": TEST_FLOW, "label": TEST_FLOW_KEY}
    assert "state_reason" not in sixth["tests"][0]
    assert {gap["kind"] for gap in data["gaps"]} == {
        *FIXTURE_GAPS,
        *FIXTURE_ISSUE_GAPS,
        *FIXTURE_TEST_GAPS,
    }


def test_a_comparison_states_issue_state_test_results_and_the_test_gap_on_each_side():
    before = tracked_graph(9) + validated_graph("suite.case10")
    synchronized_issue(before, 9, "open")
    before_results = Graph()
    add_result(before_results, "suite.case10", "failed", "c1", "2026-12-13T08:00:00Z")
    after = tracked_graph(9) + validated_graph("suite.case10")
    synchronized_issue(after, 9, "closed", "completed")
    inventoried_test(after, "suite.case10")
    after_results = before_results + Graph()
    add_result(after_results, "suite.case10", "passed", "c2", "2026-12-13T09:00:00Z")
    state = {"issues_synchronized": True, "tests_inventoried": True}
    base = fixture_report(
        analyze(before, KEY_BASES, **state, results=before_results), "refs/tags/v1"
    )
    other = fixture_report(analyze(after, KEY_BASES, **state, results=after_results))
    comparison = compare(base, other)
    rendered = render_comparison(comparison, KEY_BASES).splitlines()
    assert (
        "| changed | R1 | Issues: +issue:9 (trackedBy, closed: completed)<br>"
        "-issue:9 (trackedBy, open)<br>"
        f"Tests: +suite.case10 (validatedBy, inventoried, passed at [c2](<{NUMBERED}commit/c2>))"
        "<br>"
        "-test:suite.case10 (validatedBy, not inventoried, "
        f"failed at [c1](<{NUMBERED}commit/c1>)) |"
    ) in rendered
    (kind,) = TEST_GAP_KINDS
    assert f"| closed | {kind.title} | R1 validated by test:suite.case10 |" in rendered
    data = as_data(comparison)
    (changed,) = data["changed"]
    assert [change["column"] for change in changed["changes"]] == ["issues", "tests"]
    (closed,) = data["closed"]
    assert closed["element"] == {
        "iri": str(numbered_test("suite.case10")),
        "label": "test:suite.case10",
    }


def test_a_comparison_states_its_scope():
    rows, components, found = analyze(tracked_graph(9), KEY_BASES)
    first = Report("refs/tags/v1", "a" * 40, (), rows, components, found)
    comparison = compare(first, first._replace(ref="refs/heads/main"))
    assert report.COMPARISON_SCOPE in render_comparison(comparison).splitlines()
    assert as_data(comparison)["scope"] == report.COMPARISON_SCOPE
    assert as_data(comparison)["incomparable"] == []
    assert report.COMPARISON_SCOPE == (
        "The comparison covers requirements, components, and gaps. It does not cover other "
        "architecture elements, such as ports, interfaces, and connections."
    )


def test_evidence_one_ref_has_no_source_for_is_not_compared():
    before = tracked_graph(9) + validated_graph("suite.case10")
    after = tracked_graph(9) + validated_graph("suite.case10")
    synchronized_issue(after, 9, "closed", "completed")
    inventoried_test(after, "suite.case11")
    after.add((numbered_test("suite.case11"), TEST.taggedWith, NUMBERED["requirement/R1"]))
    results = Graph()
    add_result(results, "suite.case10", "passed", "c1")
    base = Report(
        "refs/tags/v1",
        "a" * 40,
        (),
        *analyze(before, KEY_BASES, results=results),
    )
    other = Report(
        "refs/heads/main",
        "b" * 40,
        ("issues-main", "inventory-main"),
        *analyze(after, KEY_BASES, True, True, results),
        synchronized=(Synchronization("issues-main", SYNCHRONIZED_AT),),
        inventories=("inventory-main",),
    )
    assert {gap.kind for gap in other.gaps} >= {"uninventoried-test"}
    comparison = compare(base, other)
    assert (comparison.changed, comparison.opened, comparison.closed) == ((), (), ())
    assert comparison.incomparable == (
        report.Incomparable("issues", "refs/tags/v1", ("unsynchronized-issue", "closed-issues")),
        report.Incomparable(
            "tests",
            "refs/tags/v1",
            ("untested", "built-untested", "uninventoried-test", "closed-issues"),
        ),
    )
    lines = render_comparison(comparison, KEY_BASES).splitlines()
    assert (
        "Issue state is not comparable, because no issue snapshot is paired with "
        "refs/tags/v1: the Issues column is compared without the state of each issue, "
        "and the gaps Issue keys that resolve to no synchronized issue and Requirements "
        "with another gap whose every issue is closed are not compared."
    ) in lines
    assert (
        "Test inventory evidence is not comparable, because no test inventory is paired "
        "with refs/tags/v1: the Tests column is compared on the model's trace links and "
        "the test results, without the inventory's state and tags, and the gaps "
        "Requirements with the method test and no traced test, Built requirements with no "
        "traced test, Test keys that resolve to no inventoried test, and Requirements with "
        "another gap whose every issue is closed are not compared."
    ) in lines
    assert not [line for line in lines if line.startswith(("| changed ", "| new ", "| closed "))]
    assert as_data(comparison)["incomparable"][0] == {
        "column": "issues",
        "ref": "refs/tags/v1",
        "gaps": ["unsynchronized-issue", "closed-issues"],
    }
    after.add((NUMBERED["requirement/R1"], OSLC_RM.validatedBy, numbered_test("suite.case12")))
    changed = compare(
        base,
        other._replace(rows=analyze(after, KEY_BASES, True, True, results).rows),
    ).changed
    assert [change.column for item in changed for change in item.changes] == ["tests"]


def numbered_commit(identifier):
    return KEY_BASES["commit"] + escape_name(identifier)


@pytest.mark.parametrize(
    ("identifiers", "labels"),
    [
        (["0123456789abcdef"], ["0123456"]),
        (["0123456789abcdef", "0123456fedcba987"], ["01234567", "0123456f"]),
        (["0123456789", "01234567"], ["012345678", "01234567"]),
        (["0123456789abcdef", "fedcba9876543210"], ["0123456", "fedcba9"]),
        (["012345"], ["012345"]),
        (["0123456789ABCDEF"], ["0123456789ABCDEF"]),
        (["g123456789"], ["g123456789"]),
        (["c1"], ["c1"]),
    ],
)
def test_a_results_commit_is_labeled_by_its_short_hash_lengthened_until_two_labels_differ(
    identifiers, labels
):
    graph = validated_graph(*(f"suite.case{index}" for index in range(len(identifiers))))
    results = Graph()
    for index, identifier in enumerate(identifiers):
        result = URIRef(f"{numbered_test(f'suite.case{index}')}/result/{index}")
        results.add((result, TEST.resultOf, numbered_test(f"suite.case{index}")))
        results.add((result, TEST.outcome, Literal("passed")))
        results.add((result, TEST.ranAt, URIRef(numbered_commit(identifier))))
    (row,) = analyze(graph, KEY_BASES, results=results).rows
    commits = report.result_commits([row])
    assert report.commit_labels(commits, KEY_BASES) == {
        numbered_commit(identifier): label
        for identifier, label in zip(identifiers, labels, strict=True)
    }
    assert report.commit_labels(commits, {}) == {commit: commit for commit in commits}
    rendered = render_report(fixture_report(analyze(graph, KEY_BASES, results=results)), KEY_BASES)
    for identifier, label in zip(identifiers, labels, strict=True):
        assert f"passed at [{label}](<{numbered_commit(identifier)}>)" in rendered


@pytest.mark.parametrize(
    ("commit", "written"),
    [
        (
            numbered_commit("a](javascript:alert(1))"),
            "[a&#93;(javascript:alert(1))]"
            "(<https://example.org/numbered/commit/a%5D%28javascript%3Aalert%281%29%29>)",
        ),
        (
            numbered_commit("<b>[c]"),
            "[&#60;b&#62;&#91;c&#93;](<https://example.org/numbered/commit/%3Cb%3E%5Bc%5D>)",
        ),
        (numbered_commit("x)y(z"), "[x)y(z](<https://example.org/numbered/commit/x%29y%28z>)"),
        (numbered_commit("a" * 300), "[aaaaaaa](<https://example.org/numbered/commit/" + "a" * 300),
        (numbered_commit("z" * 300), f"[{'z' * 300}](<https://example.org/numbered/commit/"),
        (
            numbered_commit(""),
            "[https://example.org/numbered/commit/](<https://example.org/numbered/commit/>)",
        ),
        ("javascript:alert(1)", "passed at javascript:alert(1))"),
        ("urn:commit:0123456789abcdef", "passed at 0123456)"),
    ],
)
def test_a_results_commit_is_text_in_its_label_and_linked_only_when_it_is_an_http_iri(
    commit, written
):
    bases = {**KEY_BASES, "commit": "urn:commit:"} if commit.startswith("urn:") else KEY_BASES
    test = report.Link(
        report.Labeled("https://example.org/numbered/test/t", "t"),
        "tag",
        f"passed at {commit}",
        (report.Result("passed", commit),),
    )
    labels = report.commit_labels([commit], bases)
    value = report.matrix_value(test, bases, commits=labels)
    assert written in value
    assert value.startswith("t (tag, passed at ")
    assert "](javascript" not in value
    assert "<" not in value.replace("(<", "")
