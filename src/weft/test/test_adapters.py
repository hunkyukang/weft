"""The dictionary, test inventory, and test result adapters (docs/SPEC.md R5.1 to R5.3).

``test_issues.py`` holds the tests of the issue adapter (R5.4).
"""

import re
from pathlib import Path

import pytest
from rdflib import OWL, RDF, RDFS, XSD, Graph, Literal, URIRef

from weft import vocabulary
from weft.adapters import (
    DICTIONARY_CLASSES,
    SYSML,
    VOCABULARIES,
    AdapterError,
    Document,
    UnresolvedKey,
    read_dictionary,
    read_test_inventory,
    read_test_results,
)
from weft.adapters import vocabulary as adapter_vocabulary
from weft.configuration import Configuration, ConfigurationError
from weft.normative import resolve_key, resolve_trace_key
from weft.test._checkout import ROOT, needs_checkout
from weft.vocabulary import DICTIONARY, ISSUE, TEST, TOOLKIT_PROPERTY

DATA = ROOT / "data" / "fprime-comccsds"
DICTIONARY_TABLE = DATA / "instance" / "comccsds-dictionary.csv"
INVENTORY = DATA / "trace" / "tests.csv"
RESULTS = DATA / "trace" / "test-results.xml"
BEFORE_PULL_REQUEST_6174 = DATA / "at" / "fbdc473"
AT_PULL_REQUEST_6174 = DATA / "at" / "fa2fe56"
RESULTS_COMMIT = "fa2fe5654e386171111cc659cefaa13afd4e9e09"
REQUIREMENT = "SVC-COMQUEUE-013"
DROP_COUNT_CHANNELS = {
    "ComCcsds.comQueue.comIngressDropped",
    "ComCcsds.comQueue.buffIngressDropped",
    "ComCcsds.comQueue.comManagedDropped",
    "ComCcsds.comQueue.buffManagedDropped",
}
TAGGED_TESTS = {
    "OffNominal.ComPacketAsyncIngressDrop",
    "OffNominal.BufferAsyncIngressDrop",
    "OffNominal.ConcurrentComAsyncIngressDrop",
    "OffNominal.FifoDropNewestAccounting",
    "OffNominal.FifoDropOldestAccounting",
}
STRING = URIRef("http://www.w3.org/2001/XMLSchema#string")
VOCABULARY_STATUS = URIRef("http://www.w3.org/2003/06/sw-vocab-status/ns#term_status")
BASE = "https://example.org/test/"
CONFIGURATION = Configuration(
    BASE,
    {},
    {kind: f"{BASE}{kind}/" for kind in ("command", "event", "telemetry", "test", "commit")},
)
COMMIT = "0123456789abcdef0123456789abcdef01234567"
LATER_COMMIT = "89abcdef0123456789abcdef0123456789abcdef"
RUN = f"{BASE}holon/source/results"
LATER_RUN = f"{BASE}holon/source/later-results"
FPRIME_RUN = "https://example.org/weft/fprime-comccsds/holon/source/test-results-fa2fe56"
HEX = "0123456789abcdef" * 4
CSV_TABLES = [
    pytest.param(read_dictionary, "kind,name,id", "command,Top.one.GO,1", id="dictionary"),
    pytest.param(read_test_inventory, "test,requirements", "S.t,R-1", id="inventory"),
]


def model(**short_names):
    """Return a normative graph holding one element per IRI, typed and short-named."""
    graph = Graph()
    for local, (metaclass, short_name) in short_names.items():
        element = URIRef(f"{BASE}element/{local}")
        graph.add((element, RDF.type, SYSML[metaclass]))
        graph.add((element, TOOLKIT_PROPERTY.declaredShortName, Literal(short_name)))
    return graph


def element(local):
    return URIRef(f"{BASE}element/{local}")


def write(directory: Path, name: str, text: str) -> Path:
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


def names(graph, cls, predicate=None, target=None):
    name = DICTIONARY.name if cls in DICTIONARY_CLASSES.values() else TEST.name
    return {
        str(graph.value(record, name))
        for record in graph.subjects(RDF.type, cls)
        if predicate is None or (record, predicate, target) in graph
    }


def outcomes(graph):
    found = {}
    for test in graph.subjects(RDF.type, TEST.Test):
        (result,) = graph.subjects(TEST.resultOf, test)
        found[str(graph.value(test, TEST.name))] = str(graph.value(result, TEST.outcome))
    return found


def satisfying_elements(normative, requirement):
    return {
        feature
        for claim in normative.subjects(TOOLKIT_PROPERTY.satisfiedRequirement, requirement)
        for feature in normative.objects(claim, TOOLKIT_PROPERTY.satisfyingFeature)
    }


def requirement_iri(normative, short_name):
    (found,) = {
        subject
        for subject in normative.subjects(TOOLKIT_PROPERTY.declaredShortName, Literal(short_name))
        if (subject, RDF.type, SYSML.RequirementUsage) in normative
    }
    return found


@pytest.fixture(scope="module")
def fprime_dictionary(fprime_graph, fprime_configuration):
    return read_dictionary(DICTIONARY_TABLE, fprime_graph, fprime_configuration)


@pytest.fixture(scope="module")
def fprime_inventory(fprime_graph, fprime_configuration):
    return read_test_inventory(INVENTORY, fprime_graph, fprime_configuration)


@pytest.fixture(scope="module")
def fprime_results(fprime_configuration):
    return read_test_results(RESULTS, RESULTS_COMMIT, fprime_configuration, FPRIME_RUN)


@pytest.fixture(scope="module")
def dictionary_before_6174(fprime_graph, fprime_configuration):
    table = BEFORE_PULL_REQUEST_6174 / "instance" / "comccsds-dictionary.csv"
    return read_dictionary(table, fprime_graph, fprime_configuration)


@pytest.fixture(scope="module")
def inventory_before_6174(fprime_graph, fprime_configuration):
    table = BEFORE_PULL_REQUEST_6174 / "trace" / "tests.csv"
    return read_test_inventory(table, fprime_graph, fprime_configuration)


@pytest.fixture(scope="module")
def dictionary_at_6174(fprime_graph, fprime_configuration):
    table = AT_PULL_REQUEST_6174 / "instance" / "comccsds-dictionary.csv"
    return read_dictionary(table, fprime_graph, fprime_configuration)


@needs_checkout
def test_the_dictionary_holds_the_drop_count_channels_of_the_component_satisfying_013(
    fprime_graph, fprime_dictionary
):
    requirement = requirement_iri(fprime_graph, REQUIREMENT)
    (component,) = satisfying_elements(fprime_graph, requirement)
    graph = fprime_dictionary.graph
    channels = names(graph, DICTIONARY.TelemetryChannel, DICTIONARY.definedBy, component)
    assert {channel for channel in channels if channel.endswith("Dropped")} == DROP_COUNT_CHANNELS
    assert len(channels) == 6


@needs_checkout
def test_every_dictionary_entry_is_linked_to_the_part_named_by_its_component_instance(
    fprime_graph, fprime_dictionary
):
    graph = fprime_dictionary.graph
    assert fprime_dictionary.unresolved == []
    counts = {
        cls: len(set(graph.subjects(RDF.type, cls)))
        for cls in (DICTIONARY.Command, DICTIONARY.Event, DICTIONARY.TelemetryChannel)
    }
    assert counts == {DICTIONARY.Command: 3, DICTIONARY.Event: 21, DICTIONARY.TelemetryChannel: 11}
    for entry in graph.subjects(DICTIONARY.name, None):
        (component,) = graph.objects(entry, DICTIONARY.definedBy)
        instance = str(graph.value(entry, DICTIONARY.name)).rpartition(".")[0]
        assert (component, RDF.type, SYSML.PartUsage) in fprime_graph
        assert fprime_graph.value(component, TOOLKIT_PROPERTY.declaredShortName) == Literal(
            instance
        )


@needs_checkout
def test_a_dictionary_entry_is_minted_as_the_target_of_its_key(
    fprime_dictionary, fprime_configuration
):
    name = "ComCcsds.comQueue.comIngressDropped"
    record = resolve_key(f"telemetry:{name}", fprime_configuration, "test")
    graph = fprime_dictionary.graph
    assert str(record) == (
        "https://example.org/weft/fprime-comccsds/dictionary/telemetry/"
        "ComCcsds%2EcomQueue%2EcomIngressDropped"
    )
    assert (record, DICTIONARY.name, Literal(name)) in graph
    assert (record, DICTIONARY.identifier, Literal(33554434)) in graph


def test_a_component_instance_that_names_no_part_or_several_is_reported(tmp_path):
    normative = model(
        one=("PartUsage", "Top.one"),
        twin1=("PartUsage", "Top.twin"),
        twin2=("PartUsage", "Top.twin"),
        definition=("PartDefinition", "Top.definition"),
    )
    path = write(
        tmp_path,
        "dictionary.csv",
        "kind,name,id\n"
        "command,Top.one.GO,1\n"
        "event,Top.missing.Lost,2\n"
        "telemetry,Top.twin.depth,3\n"
        "telemetry,Top.definition.depth,4\n",
    )
    source = read_dictionary(path, normative, CONFIGURATION)
    record = {
        name: resolve_key(f"{kind}:{name}", CONFIGURATION, "test")
        for kind, name in (
            ("command", "Top.one.GO"),
            ("event", "Top.missing.Lost"),
            ("telemetry", "Top.twin.depth"),
            ("telemetry", "Top.definition.depth"),
        )
    }
    assert source.unresolved == [
        UnresolvedKey(record["Top.missing.Lost"], "Top.missing", ()),
        UnresolvedKey(record["Top.twin.depth"], "Top.twin", (element("twin1"), element("twin2"))),
        UnresolvedKey(record["Top.definition.depth"], "Top.definition", ()),
    ]
    assert set(source.graph.subject_objects(DICTIONARY.definedBy)) == {
        (record["Top.one.GO"], element("one"))
    }
    assert len(set(source.graph.subjects(DICTIONARY.name, None))) == 4


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("parameter,Top.one.P,1", "has the kind 'parameter'"),
        ("command,GO,1", "names 'GO', which has no component instance"),
        ("command,Top.one.GO,0x10", "has the id '0x10', which is not ASCII digits"),
        ("command,Top.one.GO", "has the id '', which is not ASCII digits"),
        ("command,Top.one.GO,1_000", "has the id '1_000', which is not ASCII digits"),
        ("command,Top.one.GO,\u0661\u0662", "which is not ASCII digits"),
        ("command,Top.one.GO,-1", "has the id '-1', which is not ASCII digits"),
        ("command,Top.one.GO,1\ncommand,Top.one.GO,2", "repeats the record"),
    ],
)
def test_a_malformed_dictionary_row_fails_naming_the_line(tmp_path, row, message):
    path = write(tmp_path, "dictionary.csv", f"kind,name,id\n{row}\n")
    with pytest.raises(AdapterError, match=message) as raised:
        read_dictionary(path, model(), CONFIGURATION)
    assert f"{path}:" in str(raised.value)


def test_a_table_without_a_column_fails_naming_it(tmp_path):
    path = write(tmp_path, "dictionary.csv", "kind,name\ncommand,Top.one.GO\n")
    with pytest.raises(AdapterError, match="the header has no column id"):
        read_dictionary(path, model(), CONFIGURATION)


@pytest.mark.parametrize("encoding", ["utf-16", "latin-1"])
@pytest.mark.parametrize(("read", "header", "row"), CSV_TABLES)
def test_a_table_that_is_not_utf8_fails(tmp_path, read, header, row, encoding):
    path = tmp_path / "table.csv"
    path.write_bytes(f"{header}\n{row}\u00e9\n".encode(encoding))
    with pytest.raises(AdapterError, match="is not UTF-8"):
        read(path, model(), CONFIGURATION)


@pytest.mark.parametrize(("read", "header", "row"), CSV_TABLES)
def test_a_byte_that_is_not_utf8_after_the_first_read_fails(tmp_path, read, header, row):
    path = tmp_path / "table.csv"
    path.write_bytes(f"{header}\n{chr(10) * 20000}{row}\u00e9\n".encode("latin-1"))
    with pytest.raises(AdapterError, match="is not UTF-8"):
        read(path, model(), CONFIGURATION)


@pytest.mark.parametrize(("read", "header", "row"), CSV_TABLES)
def test_a_column_the_adapter_does_not_read_may_repeat(tmp_path, read, header, row):
    path = write(tmp_path, "table.csv", f"{header},note, note\n{row},a,b\n")
    read(path, model(), CONFIGURATION)


@pytest.mark.parametrize(("read", "header", "row"), CSV_TABLES)
def test_a_header_that_names_a_column_twice_after_stripping_fails(tmp_path, read, header, row):
    column = header.rpartition(",")[2]
    path = write(tmp_path, "table.csv", f"{header}, {column}\n{row},2\n")
    with pytest.raises(AdapterError, match=f"names the column {column} more than once"):
        read(path, model(), CONFIGURATION)


@pytest.mark.parametrize(("read", "header", "row"), CSV_TABLES)
def test_a_table_with_no_data_row_fails(tmp_path, read, header, row):
    path = write(tmp_path, "table.csv", f"{header}\n\n")
    with pytest.raises(AdapterError, match="holds no data row"):
        read(path, model(), CONFIGURATION)


def test_a_kind_without_a_base_names_the_setting(tmp_path):
    path = write(tmp_path, "dictionary.csv", "kind,name,id\ncommand,Top.one.GO,1\n")
    with pytest.raises(ConfigurationError, match='key-kind."command".base'):
        read_dictionary(path, model(), Configuration(BASE))


@needs_checkout
def test_five_tests_are_tagged_with_svc_comqueue_013(fprime_graph, fprime_inventory):
    requirement = requirement_iri(fprime_graph, REQUIREMENT)
    graph = fprime_inventory.graph
    assert names(graph, TEST.Test, TEST.taggedWith, requirement) == TAGGED_TESTS
    assert set(graph.objects(None, TEST.taggedWith)) == {requirement}
    assert len(set(graph.subjects(RDF.type, TEST.Test))) == 31
    assert fprime_inventory.unresolved == []


@needs_checkout
def test_no_test_before_pull_request_6174_is_tagged_with_svc_comqueue_013(
    fprime_inventory, inventory_before_6174
):
    graph = inventory_before_6174.graph
    assert set(graph.objects(None, TEST.taggedWith)) == set()
    assert names(graph, TEST.Test) == names(fprime_inventory.graph, TEST.Test) - TAGGED_TESTS
    assert inventory_before_6174.unresolved == []


@needs_checkout
def test_pull_request_6174_adds_the_drop_count_channels_to_the_dictionary(
    dictionary_before_6174, dictionary_at_6174
):
    assert set(dictionary_before_6174.graph) < set(dictionary_at_6174.graph)
    before = set(dictionary_before_6174.graph.objects(None, DICTIONARY.name))
    after = set(dictionary_at_6174.graph.objects(None, DICTIONARY.name))
    assert {str(name) for name in after - before} == DROP_COUNT_CHANNELS
    assert names(dictionary_at_6174.graph, DICTIONARY.TelemetryChannel) >= DROP_COUNT_CHANNELS
    assert dictionary_before_6174.unresolved == dictionary_at_6174.unresolved == []
    assert (AT_PULL_REQUEST_6174 / "instance" / "comccsds-dictionary.csv").read_bytes() == (
        DICTIONARY_TABLE.read_bytes()
    )


@needs_checkout
def test_a_test_has_the_iri_a_validated_by_key_for_it_resolves_to(
    fprime_inventory, fprime_results, fprime_configuration
):
    for test in TAGGED_TESTS:
        record = resolve_key(f"test:{test}", fprime_configuration, "test")
        assert (record, RDF.type, TEST.Test) in fprime_inventory.graph
        assert (record, RDF.type, TEST.Test) in fprime_results


def test_a_tag_that_names_no_requirement_or_several_is_reported(tmp_path):
    normative = model(
        usage=("RequirementUsage", "R-1"),
        concern=("ConcernUsage", "C-1"),
        part=("PartUsage", "P-1"),
        twin1=("RequirementUsage", "R-2"),
        twin2=("RequirementDefinition", "R-2"),
    )
    path = write(
        tmp_path,
        "tests.csv",
        "test,file,requirements\n"
        "Suite.one,a.cpp,R-1; C-1\n"
        "Suite.two,a.cpp,P-1;R-2;R-9\n"
        "Suite.three,a.cpp,\n"
        "Suite.four\n",
    )
    source = read_test_inventory(path, normative, CONFIGURATION)
    one, two, three, four = (
        resolve_key(f"test:Suite.{name}", CONFIGURATION, "test")
        for name in ("one", "two", "three", "four")
    )
    assert set(source.graph.subject_objects(TEST.taggedWith)) == {
        (one, element("usage")),
        (one, element("concern")),
    }
    assert source.unresolved == [
        UnresolvedKey(two, "P-1", ()),
        UnresolvedKey(two, "R-2", (element("twin1"), element("twin2"))),
        UnresolvedKey(two, "R-9", ()),
    ]
    assert (three, RDF.type, TEST.Test) in source.graph
    assert (four, RDF.type, TEST.Test) in source.graph


@pytest.mark.parametrize(
    ("rows", "message"),
    [(",a.cpp,R-1", "names no test"), ("Suite.one,a.cpp,\nSuite.one,b.cpp,", "repeats the record")],
)
def test_a_malformed_inventory_row_fails_naming_the_line(tmp_path, rows, message):
    path = write(tmp_path, "tests.csv", f"test,file,requirements\n{rows}\n")
    with pytest.raises(AdapterError, match=message) as raised:
        read_test_inventory(path, model(), CONFIGURATION)
    assert f"{path}:" in str(raised.value)


@needs_checkout
def test_each_tagged_test_has_its_outcome_and_commit(fprime_results, fprime_configuration):
    commit = resolve_key(f"commit:{RESULTS_COMMIT}", fprime_configuration, "test")
    assert str(commit) == f"https://github.com/nasa/fprime/commit/{RESULTS_COMMIT}"
    assert (commit, RDF.type, TEST.Commit) in fprime_results
    assert names(fprime_results, TEST.Test) == TAGGED_TESTS
    for test in fprime_results.subjects(RDF.type, TEST.Test):
        (result,) = fprime_results.subjects(TEST.resultOf, test)
        assert (result, RDF.type, TEST.Result) in fprime_results
        assert list(fprime_results.objects(result, TEST.outcome)) == [Literal("passed")]
        assert list(fprime_results.objects(result, TEST.ranAt)) == [commit]
        assert not set(fprime_results.predicates(test)) & {TEST.outcome, TEST.ranAt}


REPORT = """<?xml version="1.0" encoding="UTF-8"?>
<testsuites>
  <testsuite name="pkg.test_mod">
    <testcase classname="pkg.test_mod" name="test_pass" />
    <testcase classname="pkg.test_mod" name="test_fail"><failure message="no" /></testcase>
    <testcase classname="pkg.test_mod" name="test_error"><error message="boom" /></testcase>
    <testcase classname="pkg.test_mod" name="test_skip"><skipped /></testcase>
    <testcase classname="pkg.test_mod" name="test_both"><failure /><error /></testcase>
    <testcase name="bare" />
  </testsuite>
</testsuites>
"""


def test_a_junit_report_gives_each_test_its_outcome(tmp_path):
    graph = read_test_results(write(tmp_path, "report.xml", REPORT), COMMIT, CONFIGURATION, RUN)
    assert outcomes(graph) == {
        "pkg.test_mod.test_pass": "passed",
        "pkg.test_mod.test_fail": "failed",
        "pkg.test_mod.test_error": "error",
        "pkg.test_mod.test_skip": "skipped",
        "pkg.test_mod.test_both": "error",
        "bare": "passed",
    }
    assert set(graph.objects(None, TEST.ranAt)) == {URIRef(f"{BASE}commit/{COMMIT}")}


def single_report(timestamp="", outcome=""):
    return (
        f'<testsuites><testsuite name="pytest"{timestamp}>'
        f'<testcase classname="pump.test_mass" name="test_dry_mass">{outcome}</testcase>'
        "</testsuite></testsuites>"
    )


def test_two_reports_of_one_test_at_two_commits_give_two_results_of_the_test_a_key_names(tmp_path):
    configuration = Configuration(
        BASE, {}, CONFIGURATION.key_bases, key_identifiers={"test": "pytest-node-id"}
    )
    first = write(tmp_path, "first.xml", single_report(outcome="<failure />"))
    second = write(tmp_path, "second.xml", single_report())
    graph = read_test_results(first, COMMIT, configuration, RUN)
    graph += read_test_results(second, LATER_COMMIT, configuration, LATER_RUN)
    test = resolve_trace_key("test:pump/test_mass.py::test_dry_mass", configuration, "a model")
    assert test == URIRef(f"{BASE}test/pump%2Etest_mass%2Etest_dry_mass")
    assert set(graph.subjects(RDF.type, TEST.Test)) == {test}
    results = {
        result: (graph.value(result, TEST.outcome), graph.value(result, TEST.ranAt))
        for result in graph.subjects(RDF.type, TEST.Result)
    }
    assert results == {
        URIRef(f"{RUN}/result/pump%2Etest_mass%2Etest_dry_mass"): (
            Literal("failed"),
            URIRef(f"{BASE}commit/{COMMIT}"),
        ),
        URIRef(f"{LATER_RUN}/result/pump%2Etest_mass%2Etest_dry_mass"): (
            Literal("passed"),
            URIRef(f"{BASE}commit/{LATER_COMMIT}"),
        ),
    }
    assert set(graph.subjects(TEST.resultOf, test)) == set(results)
    assert not set(graph.predicates(test)) & {TEST.outcome, TEST.ranAt}


def test_a_result_has_the_start_time_its_report_gives_with_a_utc_offset(tmp_path):
    report = """<testsuites timestamp="2026-12-13T08:00:00+00:00">
  <testsuite name="a" timestamp="2026-12-13T10:30:00+02:00">
    <testcase classname="a" name="suite_time" />
    <testcase classname="a" name="own_time" timestamp="2026-12-13T09:00:00Z" />
    <testcase classname="a" name="no_offset" timestamp="2026-12-13T09:00:00" />
    <testcase classname="a" name="not_a_time" timestamp="yesterday" />
    <testcase classname="a" name="before_year_1" timestamp="0001-01-01T00:00:00+05:00" />
    <testcase classname="a" name="after_year_9999" timestamp="9999-12-31T23:59:59-05:00" />
  </testsuite>
  <testsuite name="b"><testcase classname="b" name="root_time" /></testsuite>
</testsuites>
"""
    graph = read_test_results(write(tmp_path, "report.xml", report), COMMIT, CONFIGURATION, RUN)
    started = {
        str(graph.value(graph.value(result, TEST.resultOf), TEST.name)): time
        for result, time in graph.subject_objects(TEST.startedAt)
    }
    assert {name: str(time) for name, time in started.items()} == {
        "a.suite_time": "2026-12-13T08:30:00+00:00",
        "a.own_time": "2026-12-13T09:00:00+00:00",
        "b.root_time": "2026-12-13T08:00:00+00:00",
    }
    assert all(
        isinstance(time, Literal) and time.datatype == XSD.dateTime for time in started.values()
    )
    assert len(set(graph.subjects(RDF.type, TEST.Result))) == 7


@pytest.mark.parametrize(
    ("report", "commit", "message"),
    [
        (REPORT, COMMIT[:7], "is not the full lowercase hash of a commit"),
        (REPORT, COMMIT.upper(), "is not the full lowercase hash of a commit"),
        (REPORT, HEX[:39], "is not the full lowercase hash of a commit"),
        (REPORT, HEX[:41], "is not the full lowercase hash of a commit"),
        (REPORT, HEX[:63], "is not the full lowercase hash of a commit"),
        (REPORT, f"{COMMIT}\n", "is not the full lowercase hash of a commit"),
        (REPORT, f"{COMMIT}g", "is not the full lowercase hash of a commit"),
        (REPORT, f" {COMMIT}", "is not the full lowercase hash of a commit"),
        ("<testsuites>", COMMIT, "no element found"),
        ('<testsuite><testcase classname="a" /></testsuite>', COMMIT, "a test case with no name"),
        (
            '<testsuites><testsuite><testcase classname="a" name="b" /></testsuite>'
            '<testsuite><testcase classname="a" name="b" /></testsuite></testsuites>',
            COMMIT,
            "repeats the record",
        ),
    ],
)
def test_a_malformed_report_or_commit_fails(tmp_path, report, commit, message):
    path = write(tmp_path, "report.xml", report)
    with pytest.raises(AdapterError, match=message):
        read_test_results(path, commit, CONFIGURATION, RUN)


@pytest.mark.parametrize("length", [40, 64])
def test_a_full_sha1_or_sha256_hash_is_the_commit_the_run_tested(tmp_path, length):
    commit = HEX[:length]
    graph = read_test_results(write(tmp_path, "report.xml", REPORT), commit, CONFIGURATION, RUN)
    assert set(graph.objects(None, TEST.ranAt)) == {URIRef(f"{BASE}commit/{commit}")}


def test_googletest_attributes_mark_a_test_that_did_not_run_skipped(tmp_path):
    report = """<testsuites><testsuite name="S">
      <testcase name="DISABLED_off" status="notrun" result="suppressed" classname="S" />
      <testcase name="skipped_in_body" status="run" result="skipped" classname="S" />
      <testcase name="not_run" status="notrun" classname="S" />
      <testcase name="suppressed" result="suppressed" classname="S" />
      <testcase name="ran" status="run" result="completed" classname="S" />
    </testsuite></testsuites>"""
    graph = read_test_results(write(tmp_path, "report.xml", report), COMMIT, CONFIGURATION, RUN)
    assert outcomes(graph) == {
        "S.DISABLED_off": "skipped",
        "S.skipped_in_body": "skipped",
        "S.not_run": "skipped",
        "S.suppressed": "skipped",
        "S.ran": "passed",
    }


def test_an_error_or_failure_child_outranks_googletests_not_run_attributes(tmp_path):
    report = """<testsuite name="S">
      <testcase name="failed" status="notrun" result="suppressed" classname="S">
        <failure />
      </testcase>
      <testcase name="errored" status="run" result="skipped" classname="S"><error /></testcase>
    </testsuite>"""
    graph = read_test_results(write(tmp_path, "report.xml", report), COMMIT, CONFIGURATION, RUN)
    assert outcomes(graph) == {"S.failed": "failed", "S.errored": "error"}


def test_only_a_test_cases_own_children_give_its_outcome(tmp_path):
    report = """<testsuite name="S">
      <testcase name="failed_and_skipped" classname="S"><failure /><skipped /></testcase>
      <testcase name="nested" classname="S">
        <properties><error /><failure /><skipped /></properties>
      </testcase>
    </testsuite>"""
    graph = read_test_results(write(tmp_path, "report.xml", report), COMMIT, CONFIGURATION, RUN)
    assert outcomes(graph) == {"S.failed_and_skipped": "failed", "S.nested": "passed"}


@pytest.mark.parametrize(
    ("report", "message"),
    [
        ("<html><body /></html>", "has the root 'html'"),
        (
            '<testsuites xmlns="urn:x"><testsuite><testcase name="a" /></testsuite></testsuites>',
            "has the root '{urn:x}testsuites'",
        ),
        ("<testsuites><testsuite /></testsuites>", "holds no test case"),
        ("<testsuite />", "holds no test case"),
    ],
)
def test_a_report_that_is_not_junit_or_holds_no_test_case_fails(tmp_path, report, message):
    with pytest.raises(AdapterError, match=re.escape(message)):
        read_test_results(write(tmp_path, "report.xml", report), COMMIT, CONFIGURATION, RUN)


def test_surrounding_whitespace_does_not_change_a_records_iri(tmp_path):
    normative = model(usage=("RequirementUsage", "R-1"), part=("PartUsage", "Top.one"))
    inventory = write(tmp_path, "tests.csv", " test , requirements \n S.t , R-1 \n")
    report = write(
        tmp_path, "report.xml", '<testsuite><testcase classname=" S " name=" t " /></testsuite>'
    )
    dictionary = write(tmp_path, "dictionary.csv", "kind,name,id\n command , Top.one.GO , 7 \n")
    test = resolve_key("test:S.t", CONFIGURATION, "test")
    entry = resolve_key("command:Top.one.GO", CONFIGURATION, "test")
    tests = read_test_inventory(inventory, normative, CONFIGURATION).graph
    assert set(tests.triples((None, None, None))) == {
        (test, RDF.type, TEST.Test),
        (test, TEST.name, Literal("S.t")),
        (test, TEST.taggedWith, element("usage")),
    }
    assert (test, TEST.name, Literal("S.t")) in read_test_results(
        report, COMMIT, CONFIGURATION, RUN
    )
    entries = read_dictionary(dictionary, normative, CONFIGURATION).graph
    assert (entry, DICTIONARY.name, Literal("Top.one.GO")) in entries
    assert (entry, DICTIONARY.identifier, Literal(7)) in entries
    assert (entry, DICTIONARY.definedBy, element("part")) in entries


def test_a_table_with_a_byte_order_mark_is_read(tmp_path):
    path = tmp_path / "dictionary.csv"
    path.write_bytes("kind,name,id\ncommand,Top.one.GO,1\n".encode("utf-8-sig"))
    entries = read_dictionary(path, model(), CONFIGURATION).graph
    assert len(set(entries.subjects(RDF.type, DICTIONARY.Command))) == 1


@pytest.mark.parametrize(
    ("namespace", "prefix"), [(DICTIONARY, "dict"), (TEST, "tst"), (ISSUE, "iss")]
)
def test_every_adapter_term_is_in_its_draft_namespace_and_labeled_draft(namespace, prefix):
    graph = adapter_vocabulary(namespace)
    assert dict(graph.namespaces())[prefix] == URIRef(str(namespace))
    assert str(namespace).startswith(vocabulary.NAMESPACE)
    terms = {term for term in graph.subjects(RDF.type, None) if isinstance(term, URIRef)}
    assert URIRef(str(namespace)) in terms
    for term in terms:
        assert str(term).startswith(str(namespace)), term
        assert (term, VOCABULARY_STATUS, Literal("draft")) in graph, term


def test_the_adapter_vocabularies_are_the_shipped_files_of_their_namespaces():
    assert set(VOCABULARIES) == {str(DICTIONARY), str(TEST), str(ISSUE)}
    for namespace, path in VOCABULARIES.items():
        assert path.parent.name == "vocabularies"
        assert f"<{namespace}>" in path.read_text(encoding="utf-8")


def declared_terms(declared):
    return {
        kind: set(declared.subjects(RDF.type, kind))
        for kind in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty)
    }


@needs_checkout
def test_the_fprime_data_uses_every_adapter_term_and_each_property_with_its_range(
    fprime_dictionary, fprime_inventory, fprime_results, corpus_configuration
):
    (corpus_report, *_) = [
        source for source in corpus_configuration.sources if source.adapter == "test-results"
    ]
    corpus_results = read_test_results(
        ROOT / corpus_report.path, corpus_report.tested_commit, corpus_configuration, RUN
    )
    assert (None, TEST.startedAt, None) not in fprime_results
    assert (None, TEST.startedAt, None) in corpus_results
    sources = {
        DICTIONARY: [fprime_dictionary.graph],
        TEST: [fprime_inventory.graph, fprime_results, corpus_results],
    }
    for namespace, graphs in sources.items():
        declared = adapter_vocabulary(namespace)
        terms = declared_terms(declared)
        used = {
            term
            for graph in graphs
            for _, predicate, value in graph
            for term in ((value,) if predicate == RDF.type else (predicate,))
        }
        assert used - {RDF.type} == set().union(*terms.values()), namespace
        for graph in graphs:
            for _, predicate, value in graph:
                if predicate in terms[OWL.ObjectProperty]:
                    assert isinstance(value, URIRef), (predicate, value)
                if predicate in terms[OWL.DatatypeProperty]:
                    assert isinstance(value, Literal), (predicate, value)
                    assert (value.datatype or STRING) == declared.value(predicate, RDFS.range)


@needs_checkout
def test_an_adapter_reads_a_documents_contents_as_it_reads_the_file(
    fprime_graph, fprime_configuration
):
    for path, adapter in (
        (DICTIONARY_TABLE, read_dictionary),
        (INVENTORY, read_test_inventory),
    ):
        given = Document(f"0123:{path.name}", path.read_bytes())
        from_file = adapter(path, fprime_graph, fprime_configuration)
        from_document = adapter(given, fprime_graph, fprime_configuration)
        assert set(from_document.graph) == set(from_file.graph)
        assert from_document.unresolved == from_file.unresolved
    report = Document("0123:results.xml", RESULTS.read_bytes())
    assert set(read_test_results(report, RESULTS_COMMIT, fprime_configuration, FPRIME_RUN)) == set(
        read_test_results(RESULTS, RESULTS_COMMIT, fprime_configuration, FPRIME_RUN)
    )
    with pytest.raises(AdapterError, match=r"^0123:bad\.csv:3 names no test$"):
        read_test_inventory(
            Document("0123:bad.csv", b"test,requirements\nT,\n,\n"),
            fprime_graph,
            fprime_configuration,
        )
