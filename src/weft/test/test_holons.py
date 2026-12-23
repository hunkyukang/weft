"""Version holons, source holons, and the model holon (docs/SPEC.md R6.1 to R6.6)."""

import os
import re
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from holonic import SealedPortalError
from pyshacl import validate
from rdflib import OWL, RDF, RDFS, Graph, Literal, Namespace, URIRef
from rdflib.compare import isomorphic

import weft
from weft import holons, profile
from weft.adapters import SourceGraph, read_dictionary, read_test_inventory, read_test_results
from weft.configuration import (
    CONFIGURATION_FILE,
    Configuration,
    ConfigurationError,
    ConfiguredIntent,
    ConfiguredSource,
    RecordedRef,
    read_configuration,
)
from weft.holons import (
    Source,
    Version,
    WorkingTreeConfiguration,
    build_holons,
    configured_sources,
    model_holon,
    policy_boundary,
    project_policy,
    report_graph,
    source_holon,
    version_holon,
)
from weft.intent import IntentDefinition, read_intent, shape_graph
from weft.normative import escape_name
from weft.projection import Projection
from weft.refs import RefError, file_at, files_at, index_modes, resolve, sources_at
from weft.sources import read_sources
from weft.test._checkout import ROOT, needs_checkout
from weft.test._fprime import (
    DROP_COUNT_CHANNELS,
    FPRIME_BASE_COMMIT,
    FPRIME_CAPTURE_COMMIT,
    FPRIME_MEASUREMENT_COMMIT,
    FPRIME_PAIRING,
    FPRIME_WITHHELD,
    PAIRED_INVENTORY,
    RESULTS_COMMIT,
    TAGGED_TESTS,
    git,
    inventory_tests,
)
from weft.vocabulary import DICTIONARY, MODEL, PROJECTION, TEST, TOOLKIT_PROPERTY

CGA = Namespace("urn:holonic:ontology:")
SH = Namespace("http://www.w3.org/ns/shacl#")
BOOLEAN = URIRef("http://www.w3.org/2001/XMLSchema#boolean")
SYSML = Namespace("https://www.omg.org/spec/SysML/20250201/")
STRING = URIRef("http://www.w3.org/2001/XMLSchema#string")
DATE_TIME = URIRef("http://www.w3.org/2001/XMLSchema#dateTime")
WSH = Namespace("https://example.org/weft/shapes#")
MODEL_VOCABULARY = Path(holons.__file__).with_name("vocabularies") / "model.ttl"
WORKING_TREE_TERMS = {
    MODEL.configuredFromWorkingTree,
    MODEL.configurationBlob,
    MODEL.configurationDiffersFromHead,
    MODEL.workingTreeHead,
}
WORKING_TREE = WorkingTreeConfiguration("f" * 40, "e" * 40, True)
SYNCHRONIZED_AT = "2026-12-13T08:30:00Z"
ISSUE_SYSTEM = "https://github.com/example/pump/issues/"
SYNCHRONIZATION_TERMS = {MODEL.synchronizedAt, MODEL.synchronizedFrom}
DEFINITION_TERMS = {
    MODEL.definitionHead,
    MODEL.definitionHeadNamesCommit,
    MODEL.definitionDiffersFromHead,
}
"""The terms of the provenance of a run of a project's intent, which no holon holds."""

EXTRACTIONS_COMMIT = "94234847af70b7c414e083cb8ff85dd139d48e5a"
FPRIME_BUILD_SECONDS_PER_HOLON = 2
FPRIME_COMPONENT_ANNOTATIONS = 13
COMPONENT_METADATA = """
    SELECT ?usage ?element WHERE {
        ?usage tk:metadataDefinition/tk:qualifiedName "WeftProfile::Component" ;
            tk:annotatedElement ?element .
    }
"""
DATA = ROOT / "data" / "fprime-comccsds"
BEFORE_PULL_REQUEST_6174 = DATA / "at" / "fbdc473"
AT_PULL_REQUEST_6174 = DATA / "at" / "fa2fe56"

BASE = "https://example.org/pump/"
REPOSITORY = "https://example.org/pump.git"
TASK = "verification-task"
REVIEW = "review"
EVERY_TRIPLE = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
FIRST_MODEL = """package Pump {
    requirement <'P-1'> delivery {
        doc /* The pump delivers a flow of at least 2 l/s. */
    }
}
"""
SECOND_MODEL = """package Pump {
    private import VerificationCases::*;
    requirement <'P-1'> delivery {
        doc /* The pump delivers a flow of at least 2 l/s. */
        @VerificationMethod { kind = VerificationMethodKind::test; }
    }
}
"""


def commit(directory, text, message, name="pump.sysml"):
    (directory / name).write_bytes(text.encode("utf-8"))
    git(directory, "add", name)
    git(directory, "commit", "-q", "-m", message)
    return git(directory, "rev-parse", "HEAD")


@pytest.fixture
def repository(tmp_path):
    """A repository whose tag ``v1`` and branch ``main`` hold two versions of a pump model."""
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    directory = tmp_path / "pump"
    directory.mkdir()
    git(directory, "init", "-q")
    git(directory, "symbolic-ref", "HEAD", "refs/heads/main")
    first = commit(directory, FIRST_MODEL, "Add P-1")
    git(directory, "tag", "v1")
    second = commit(directory, SECOND_MODEL, "Give P-1 a verification method")
    return directory, first, second


def pump_configuration(directory, tag_commit):
    """The pump project's configuration, staged but in no commit, so git tracks it."""
    path = directory / CONFIGURATION_FILE
    path.write_text(
        f'[project]\nbase = "{BASE}"\nrepository = "{REPOSITORY}"\n\n'
        f'[branch.main]\ncurrent = true\n\n[tag.v1]\ncommit = "{tag_commit}"\n',
        encoding="utf-8",
    )
    git(directory, "add", CONFIGURATION_FILE)
    return read_configuration(path)


def synthetic_version(kind, name, commit_hash, current=False, configuration=None):
    commit_hash = commit_hash * 40
    normative = Graph()
    normative.add((URIRef(f"{BASE}element/{name}"), RDF.type, URIRef(f"{BASE}Thing")))
    return Version(
        RecordedRef(kind, name, commit_hash if kind == "tag" else None, current),
        commit_hash,
        normative,
        Projection(Graph(), Graph(), []),
        Configuration(BASE) if configuration is None else configuration,
        None,
        working_tree=WORKING_TREE,
    )


def synthetic_configuration(versions, sources=(), intents=()):
    return Configuration(
        BASE,
        repository=REPOSITORY,
        refs=tuple(v.ref for v in versions),
        sources=tuple(sources),
        intents=tuple(intents),
    )


def configured(name, ref=None):
    """A configured test report, or with ``ref`` a test inventory paired with that ref."""
    if ref is None:
        return ConfiguredSource(name, "test-results", f"{name}.xml", None, "c" * 40, "d" * 40)
    return ConfiguredSource(name, "test-inventory", f"{name}.csv", ref)


def synthetic_source(source, resolved_against=None):
    graph = Graph()
    graph.add((URIRef(f"{BASE}{source.name}/record"), RDF.type, URIRef(f"{BASE}Record")))
    return Source(source, graph, source.at or "e" * 40, resolved_against)


def configured_project(versions, sources, intents=()):
    """The configuration naming ``sources`` and ``intents``, and ``versions`` derived with it
    from the working tree."""
    configuration = synthetic_configuration(versions, sources, intents)
    return configuration, [version._replace(configuration=configuration) for version in versions]


def review_intent():
    """An intent, defined by the test, that reads test reports and test inventories."""
    task = read_intent(TASK)
    return IntentDefinition(
        REVIEW,
        "Review",
        task.shapes,
        task.focus,
        task.paths,
        EVERY_TRIPLE,
        {"test-results": EVERY_TRIPLE, "test-inventory": EVERY_TRIPLE},
        {},
        shape_graph(REVIEW),
    )


def definitions():
    return {TASK: read_intent(TASK), REVIEW: review_intent()}


@pytest.fixture
def synthetic():
    """Holons of a project with two refs, of which the tag is current, two source holons,
    and two intents, built without the toolkit."""
    issues, tests = configured("issues"), configured("tests", "v1")
    configuration, versions = configured_project(
        [
            synthetic_version("branch", "main", "a"),
            synthetic_version("tag", "v1", "b", current=True),
        ],
        [issues, tests],
        [ConfiguredIntent(REVIEW), ConfiguredIntent(TASK)],
    )
    sources = [synthetic_source(issues), synthetic_source(tests, versions[1].ref)]
    dataset = build_holons(configuration, versions, sources, definitions=definitions())
    return configuration, versions, dataset


def registry(dataset):
    return dataset.backend.get_graph(dataset.registry_iri)


def layer(dataset, holon, predicate):
    (graph,) = registry(dataset).objects(URIRef(holon), predicate)
    return dataset.backend.get_graph(str(graph))


def test_an_issue_snapshots_source_holon_states_its_synchronization_time_in_its_context():
    snapshot = ConfiguredSource("issues-main", "issues", "issues.csv", "main")
    tests = configured("tests", "main")
    configuration, versions = configured_project(
        [synthetic_version("branch", "main", "a", current=True)], [snapshot, tests]
    )
    main = versions[0].ref
    sources = [
        synthetic_source(snapshot, main)._replace(
            synchronized_at=SYNCHRONIZED_AT, synchronized_from=ISSUE_SYSTEM
        ),
        synthetic_source(tests, main),
    ]
    dataset = build_holons(configuration, versions, sources, definitions=definitions())
    holon = URIRef(source_holon(BASE, "issues-main"))
    synchronized = Literal(SYNCHRONIZED_AT, datatype=DATE_TIME)
    assert set(layer(dataset, holon, CGA.hasContext)) == {
        (holon, MODEL.synchronizedAt, synchronized),
        (holon, MODEL.synchronizedFrom, URIRef(ISSUE_SYSTEM)),
    }
    declared = Graph().parse(MODEL_VOCABULARY, format="turtle")
    assert declared.value(MODEL.synchronizedAt, RDFS.range) == DATE_TIME
    assert (MODEL.synchronizedFrom, RDF.type, OWL.ObjectProperty) in declared
    assert not list(registry(dataset).objects(URIRef(source_holon(BASE, "tests")), CGA.hasContext))
    interior = layer(dataset, model_holon(BASE), CGA.hasInterior)
    assert interior.value(holon, MODEL.adapter) == Literal("issues")
    assert interior.value(holon, MODEL.resolvedAgainst) == URIRef(version_holon(BASE, main))
    assert (None, MODEL.synchronizedAt, None) not in interior
    assert (None, MODEL.synchronizedFrom, None) not in interior


def resolved_against(dataset, base, name):
    interior = layer(dataset, model_holon(base), CGA.hasInterior)
    return interior.value(URIRef(source_holon(base, name)), MODEL.resolvedAgainst)


@needs_checkout
def test_each_tag_of_the_fprime_model_has_its_own_version_holon_naming_its_commit(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    base = configuration.project_base()
    commits = {}
    for version in versions:
        context = layer(dataset, version_holon(base, version.ref), CGA.hasContext)
        commits[version.ref.full_name] = {
            str(value)
            for value in context.objects(URIRef(version_holon(base, version.ref)), MODEL.commit)
        }
    assert commits == {
        "refs/heads/main": {git(ROOT, "rev-parse", "HEAD")},
        "refs/tags/fprime-base": {FPRIME_BASE_COMMIT},
        "refs/tags/fprime-capture": {FPRIME_CAPTURE_COMMIT},
        "refs/tags/fprime-withheld": {FPRIME_CAPTURE_COMMIT},
        "refs/tags/fprime-measurement": {FPRIME_MEASUREMENT_COMMIT},
    }
    members = set(registry(dataset).subjects(CGA.memberOf, URIRef(model_holon(base))))
    assert members == {
        URIRef(f"{base}holon/branch/main"),
        URIRef(f"{base}holon/tag/fprime-base"),
        URIRef(f"{base}holon/tag/fprime-capture"),
        URIRef(f"{base}holon/tag/fprime-withheld"),
        URIRef(f"{base}holon/tag/fprime-measurement"),
    }


@needs_checkout
def test_only_the_capture_holon_holds_svc_comqueue_013(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    base = configuration.project_base()
    requirement = URIRef(f"{base}requirement/SVC-COMQUEUE-013")
    held = {
        version.ref.name: (requirement, None, None)
        in layer(dataset, version_holon(base, version.ref), CGA.hasInterior)
        for version in versions
    }
    assert held == {
        "main": True,
        "fprime-base": False,
        "fprime-capture": True,
        "fprime-withheld": True,
        "fprime-measurement": True,
    }


@needs_checkout
def test_each_fprime_ref_holds_the_verification_case_of_comqueues_existing_tests(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    base = configuration.project_base()
    sizes = {}
    for version in versions:
        tests = {
            URIRef(f"{configuration.key_base('test')}{escape_name(name)}")
            for name in inventory_tests(PAIRED_INVENTORY[version.ref.name])
        }
        sizes[version.ref.name] = len(tests)
        report = version.projection.report
        reached = {
            (str(report.value(component, PROJECTION.shortName)), test)
            for case, component in report.subject_objects(PROJECTION.caseSubject)
            for test in report.objects(case, profile.CASE_TEST_PROPERTY)
        }
        assert reached == {("ComCcsds.comQueue", test) for test in tests}, version.ref.name
        for inventory in [
            name
            for name, ref in FPRIME_PAIRING.items()
            if ref == version.ref.name and name.startswith("test-inventory")
        ]:
            interior = layer(dataset, source_holon(base, inventory), CGA.hasInterior)
            assert tests <= set(interior.subjects(RDF.type, TEST.Test)), version.ref.name
    assert sizes == {
        "main": 31,
        "fprime-base": 26,
        "fprime-capture": 26,
        "fprime-withheld": 26,
        "fprime-measurement": 31,
    }


@needs_checkout
def test_the_profiles_component_shapes_reach_each_component_of_the_capture_ref(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    (capture,) = (version for version in versions if version.ref.name == "fprime-capture")
    stereotyped = {
        (usage, element)
        for usage, element in capture.normative.query(
            COMPONENT_METADATA, initNs={"tk": TOOLKIT_PROPERTY}
        )
    }
    result = dataset.validate_membrane(version_holon(configuration.project_base(), capture.ref))
    assert len(stereotyped) == FPRIME_COMPONENT_ANNOTATIONS
    assert result.focus_node_counts[str(WSH.ComponentBearerShape)] == len(stereotyped)
    assert result.focus_node_counts[str(WSH.StereotypedElementShortNameShape)] >= len(
        {element for _, element in stereotyped}
    )
    assert result.violations == []


@needs_checkout
def test_no_model_file_at_a_recorded_ref_imports_the_stand_in_profile(fprime_holons):
    _, versions, _, _ = fprime_holons
    for version in versions:
        for name, text in sources_at(ROOT, version.commit, ["models/*/*.sysml"]):
            assert "StandInProfile" not in text, (version.ref.name, name)


@needs_checkout
def test_a_version_holon_registers_its_normative_graph_and_its_projection(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    for version in versions:
        iri = version_holon(configuration.project_base(), version.ref)
        assert set(layer(dataset, iri, CGA.hasInterior)) == set(version.normative)
        assert set(registry(dataset).objects(URIRef(iri), CGA.hasProjection)) == {
            URIRef(f"{iri}/projection"),
            URIRef(report_graph(iri)),
        }
        stored = {
            graph: set(dataset.backend.get_graph(graph))
            for graph in (f"{iri}/projection", report_graph(iri))
        }
        assert stored == {
            f"{iri}/projection": set(version.projection.graph),
            report_graph(iri): set(version.projection.report),
        }
        assert len(version.projection.graph) > 0
        assert len(version.projection.report) > 0


def test_each_version_holons_report_graph_is_a_projection_layer_under_the_holons_iri(synthetic):
    _, versions, dataset = synthetic
    graph = registry(dataset)
    for version in versions:
        iri = version_holon(BASE, version.ref)
        assert report_graph(iri) == f"{iri}/projection/report"
        assert (URIRef(iri), CGA.hasProjection, URIRef(report_graph(iri))) in graph
        assert (URIRef(report_graph(iri)), CGA.graphRole, CGA.ProjectionRole) in graph
        info = dataset.get_holon(iri)
        assert info is not None
        assert sorted(info.projection_graphs) == [f"{iri}/projection", report_graph(iri)]


def test_a_portal_query_from_the_model_holon_reaches_every_version_and_source_holon(synthetic):
    configuration, versions, dataset = synthetic
    model = model_holon(BASE)
    expected = {
        version_holon(BASE, versions[0].ref),
        version_holon(BASE, versions[1].ref),
        source_holon(BASE, "issues"),
        source_holon(BASE, "tests"),
    }
    assert {portal.target_iri for portal in dataset.find_portals_from(model)} == expected
    for target in expected:
        (portal,) = dataset.find_path(model, target)
        assert portal.portal_type == str(CGA.IconPortal)


def test_a_version_holons_portal_is_labeled_with_its_ref(synthetic):
    _, versions, dataset = synthetic
    labels = {
        portal.target_iri: portal.label for portal in dataset.find_portals_from(model_holon(BASE))
    }
    assert labels[version_holon(BASE, versions[1].ref)] == "refs/tags/v1"
    assert labels[source_holon(BASE, "tests")] == "tests"


def test_a_version_holons_context_names_its_ref_commit_configuration_and_weft(synthetic):
    _, versions, dataset = synthetic
    for version in versions:
        holon = URIRef(version_holon(BASE, version.ref))
        assert set(layer(dataset, holon, CGA.hasContext)) == {
            (holon, MODEL.refName, Literal(version.ref.full_name)),
            (holon, MODEL.commit, Literal(version.commit)),
            (holon, MODEL.configuredFromWorkingTree, Literal(True)),
            (holon, MODEL.configurationBlob, Literal("f" * 40)),
            (holon, MODEL.configurationDiffersFromHead, Literal(True)),
            (holon, MODEL.workingTreeHead, Literal("e" * 40)),
            (holon, MODEL.weftVersion, Literal(weft.__version__)),
            (holon, MODEL.profileVersion, Literal(profile.VERSION)),
        }


def test_a_version_configured_at_its_commit_names_the_commit_and_its_project_policy():
    policy = Graph()
    policy.add((WSH.ProjectShape, RDF.type, SH.NodeShape))
    configured_at = synthetic_version("branch", "main", "a")._replace(
        configured_at="a" * 40, policy=policy, working_tree=None
    )
    versions = [configured_at, synthetic_version("tag", "v1", "b", current=True)]
    dataset = build_holons(synthetic_configuration(versions), versions, [])
    main, v1 = (version_holon(BASE, version.ref) for version in versions)
    context = layer(dataset, main, CGA.hasContext)
    assert context.value(URIRef(main), MODEL.configurationCommit) == Literal("a" * 40)
    assert (URIRef(main), MODEL.configuredFromWorkingTree, None) not in context
    assert project_policy(main) == "https://example.org/pump/holon/branch/main/boundary/policy"
    assert set(registry(dataset).objects(URIRef(main), CGA.hasBoundary)) == {
        URIRef(policy_boundary(BASE)),
        URIRef(project_policy(main)),
    }
    assert set(dataset.backend.get_graph(project_policy(main))) == set(policy)
    assert set(registry(dataset).objects(URIRef(v1), CGA.hasBoundary)) == {
        URIRef(policy_boundary(BASE))
    }


def test_the_model_holons_interior_describes_the_project_its_refs_and_its_intents(synthetic):
    _, versions, dataset = synthetic
    model = URIRef(model_holon(BASE))
    interior = layer(dataset, model, CGA.hasInterior)
    refs = {
        str(interior.value(ref, MODEL.refName)): str(interior.value(ref, MODEL.commit))
        for ref in interior.objects(model, MODEL.recordedRef)
    }
    assert refs == {"refs/heads/main": "a" * 40, "refs/tags/v1": "b" * 40}
    assert list(interior.objects(model, MODEL.currentRef)) == [
        URIRef(version_holon(BASE, versions[1].ref))
    ]
    assert list(interior.objects(model, MODEL.project)) == [URIRef(f"{BASE}project")]
    assert interior.value(model, MODEL.repository) == URIRef(REPOSITORY)
    assert set(interior.subject_objects(MODEL.resolvedAgainst)) == {
        (URIRef(source_holon(BASE, "tests")), URIRef(version_holon(BASE, versions[1].ref)))
    }
    tests, issues = (URIRef(source_holon(BASE, name)) for name in ("tests", "issues"))
    assert {
        (str(interior.value(holon, MODEL.adapter)), str(interior.value(holon, MODEL.sourcePath)))
        for holon in (tests, issues)
    } == {("test-inventory", "tests.csv"), ("test-results", "issues.xml")}
    assert interior.value(issues, MODEL.sourceCommit) == Literal("c" * 40)
    capabilities = set(interior.subjects(RDF.type, CGA.Capability))
    assert capabilities == set(interior.objects(model, CGA.providesCapability))
    assert {str(interior.value(c, RDFS.label)) for c in capabilities} == {TASK, REVIEW}
    review, task = (URIRef(holons.capability(BASE, name)) for name in (REVIEW, TASK))
    assert interior.value(task, CGA.producesOutput) == URIRef(shape_graph(TASK))
    assert interior.value(task, CGA.producesOutput) == URIRef(
        "https://example.org/weft/intent/verification-task"
    )
    assert set(interior.objects(review, CGA.requiresInput)) == {
        URIRef(source_holon(BASE, "issues")),
        URIRef(source_holon(BASE, "tests")),
    }
    assert set(interior.objects(task, CGA.requiresInput)) == {URIRef(source_holon(BASE, "tests"))}


def test_the_model_and_version_holons_carry_the_holon_types_of_decision_0010(synthetic):
    _, versions, dataset = synthetic
    types = registry(dataset)
    assert set(types.objects(URIRef(model_holon(BASE)), RDF.type)) == {
        CGA.Holon,
        CGA.IndexHolon,
        CGA.PersistentHolon,
    }
    for holon in (version_holon(BASE, versions[0].ref), source_holon(BASE, "tests")):
        assert set(types.objects(URIRef(holon), RDF.type)) == {CGA.Holon, CGA.DataHolon}


def test_every_holon_portal_and_layer_graph_is_minted_under_the_projects_base(synthetic):
    _, _, dataset = synthetic
    graph = registry(dataset)
    minted = (
        set(graph.subjects(RDF.type, CGA.Holon))
        | set(graph.subjects(CGA.sourceHolon, None))
        | {
            value
            for predicate in (CGA.hasInterior, CGA.hasBoundary, CGA.hasProjection, CGA.hasContext)
            for value in graph.objects(None, predicate)
        }
    )
    assert len(minted) == 5 + 4 + 13 + 7
    assert sorted(str(iri) for iri in minted if not str(iri).startswith(BASE)) == []


def test_every_version_holon_registers_the_one_policy_boundary_graph(synthetic):
    _, versions, dataset = synthetic
    main, v1 = (version_holon(BASE, version.ref) for version in versions)
    boundaries = {
        holon: set(registry(dataset).objects(URIRef(holon), CGA.hasBoundary))
        for holon in (main, v1)
    }
    assert boundaries == {holon: {URIRef(policy_boundary(BASE))} for holon in (main, v1)}
    policy = dataset.backend.get_graph(policy_boundary(BASE))
    assert (WSH.RequirementVerificationMethodShape, RDF.type, SH.NodeShape) in policy
    dataset.remove_holon(main)
    assert set(dataset.backend.get_graph(policy_boundary(BASE))) == set(policy)
    assert set(registry(dataset).objects(URIRef(v1), CGA.hasBoundary)) == {
        URIRef(policy_boundary(BASE))
    }


def test_the_minted_iris_and_labels_are_the_contracts():
    issues = configured("issues", "feature/x")
    configuration, versions = configured_project(
        [
            synthetic_version("branch", "feature/x", "a", current=True),
            synthetic_version("tag", "v1", "b")._replace(
                configured_at="b" * 40, policy=Graph(), working_tree=None
            ),
        ],
        [issues],
    )
    sources = [synthetic_source(issues, versions[0].ref)]
    configuration, versions = configured_project(versions, [issues], [ConfiguredIntent(TASK)])
    dataset = build_holons(configuration, versions, sources)
    graph = registry(dataset)
    interior = layer(dataset, "https://example.org/pump/holon/model", CGA.hasInterior)
    minted = {
        str(term)
        for triples in (graph, interior)
        for triple in triples
        for term in triple
        if isinstance(term, URIRef) and str(term).startswith(BASE)
    }
    assert minted == {
        "https://example.org/pump/project",
        "https://example.org/pump/holon/model",
        "https://example.org/pump/holon/model/interior",
        "https://example.org/pump/holon/model/boundary",
        "https://example.org/pump/holon/model/portal/branch/feature%2Fx",
        "https://example.org/pump/holon/model/portal/tag/v1",
        "https://example.org/pump/holon/model/portal/source/issues",
        "https://example.org/pump/holon/model/capability/verification-task",
        "https://example.org/pump/holon/model/template/verification-task/branch/feature%2Fx",
        "https://example.org/pump/holon/model/template/verification-task/tag/v1",
        "https://example.org/pump/holon/model/template/verification-task/source/issues",
        "https://example.org/pump/holon/boundary/policy",
        "https://example.org/pump/holon/branch/feature%2Fx",
        "https://example.org/pump/holon/branch/feature%2Fx/interior",
        "https://example.org/pump/holon/branch/feature%2Fx/projection",
        "https://example.org/pump/holon/branch/feature%2Fx/projection/report",
        "https://example.org/pump/holon/branch/feature%2Fx/context",
        "https://example.org/pump/holon/tag/v1",
        "https://example.org/pump/holon/tag/v1/interior",
        "https://example.org/pump/holon/tag/v1/projection",
        "https://example.org/pump/holon/tag/v1/projection/report",
        "https://example.org/pump/holon/tag/v1/context",
        "https://example.org/pump/holon/tag/v1/boundary/policy",
        "https://example.org/pump/holon/source/issues",
        "https://example.org/pump/holon/source/issues/interior",
    }
    labels = {
        str(holon): str(graph.value(holon, RDFS.label))
        for holon in graph.subjects(RDF.type, CGA.Holon)
    }
    assert labels == {
        "https://example.org/pump/holon/model": "Model of https://example.org/pump/",
        "https://example.org/pump/holon/branch/feature%2Fx": "refs/heads/feature/x",
        "https://example.org/pump/holon/tag/v1": "refs/tags/v1",
        "https://example.org/pump/holon/source/issues": "issues",
    }
    templates = {
        str(template): str(graph.value(template, RDFS.label))
        for template in graph.subjects(RDF.type, CGA.PortalTemplate)
    }
    assert templates == {
        "https://example.org/pump/holon/model/template/verification-task/branch/feature%2Fx": (
            "verification-task from refs/heads/feature/x"
        ),
        "https://example.org/pump/holon/model/template/verification-task/tag/v1": (
            "verification-task from refs/tags/v1"
        ),
        "https://example.org/pump/holon/model/template/verification-task/source/issues": (
            "verification-task from issues"
        ),
    }
    assert holons.agent(BASE, "an agent/1") == "https://example.org/pump/agent/an%20agent%2F1"


@pytest.mark.parametrize(
    "names", [["main"], ["main", "v2"], ["main", "v1", "v1"]], ids=["fewer", "other", "more"]
)
def test_versions_that_are_not_one_per_recorded_ref_are_refused(synthetic, names):
    configuration, versions, _ = synthetic
    given = [*versions[:1], *(synthetic_version("tag", name, "c") for name in names[1:])]
    with pytest.raises(ValueError, match="not one per recorded ref"):
        build_holons(configuration, given, [])


def test_only_the_sources_the_configuration_names_are_accepted(synthetic):
    configuration, versions, _ = synthetic
    issues, tests = configured("issues"), configured("tests", "v1")
    main, v1 = (version.ref for version in versions)
    for wrong in (
        synthetic_source(configured("other", "v1"), v1),
        synthetic_source(tests, main),
        synthetic_source(replace(tests, path="other.csv"), v1),
    ):
        with pytest.raises(ValueError, match="are not configured as given"):
            build_holons(configuration, versions, [synthetic_source(issues), wrong])
    with pytest.raises(ValueError, match=r"the configured sources \['tests'\] are not given"):
        build_holons(configuration, versions, [synthetic_source(issues)])
    twice = [synthetic_source(issues), synthetic_source(issues), synthetic_source(tests, v1)]
    with pytest.raises(ValueError, match="are not given once each"):
        build_holons(configuration, versions, twice)


def test_an_intent_weft_does_not_ship_is_refused_naming_its_setting(synthetic):
    _, versions, _ = synthetic
    configuration, versions = configured_project(versions, [], [ConfiguredIntent("unknown")])
    with pytest.raises(ConfigurationError, match=r'intent."unknown" names no intent Weft ships'):
        build_holons(configuration, versions, [])


def test_closing_a_source_holon_whose_adapter_the_intent_does_not_read_is_refused(synthetic):
    _, versions, _ = synthetic
    issues = configured("issues")
    configuration, versions = configured_project(
        versions, [issues], [ConfiguredIntent(TASK, ("issues",))]
    )
    with pytest.raises(ConfigurationError, match=r"closed closes \['issues'\]"):
        build_holons(configuration, versions, [synthetic_source(issues)])


def test_a_sealed_portal_and_a_portal_that_is_not_traversable_are_not_traversed(synthetic):
    _, versions, dataset = synthetic
    main, v1 = (version_holon(BASE, version.ref) for version in versions)
    sealed = holons.add_portal(dataset, f"{main}/portal/v1", main, v1, "sealed", sealed=True)
    closed = f"{v1}/portal/main"
    holons.add_portal(dataset, closed, v1, main, "closed", traversable=False)
    before = {holon: set(layer(dataset, holon, CGA.hasInterior)) for holon in (main, v1)}
    for source, target, portal in ((main, v1, sealed), (v1, main, closed)):
        assert dataset.find_path(source, target) is None
        with pytest.raises(SealedPortalError) as refused:
            dataset.traverse(source, target, validate=False)
        assert refused.value.portal_iri == portal
    after = {holon: set(layer(dataset, holon, CGA.hasInterior)) for holon in (main, v1)}
    assert after == before
    for holon in (main, v1):
        assert set(registry(dataset).objects(URIRef(holon), CGA.hasBoundary)) == {
            URIRef(policy_boundary(BASE)),
            URIRef(f"{holon}/boundary"),
        }
    boundary = dataset.backend.get_graph(f"{main}/boundary")
    assert set(boundary.objects(URIRef(sealed), RDF.type)) == {CGA.SealedPortal}
    boundary = dataset.backend.get_graph(f"{v1}/boundary")
    (value,) = boundary.objects(URIRef(closed), CGA.isTraversable)
    assert value == Literal(False) and value.datatype == BOOLEAN


def closed_project(versions, close=("tests",)):
    """The synthetic project with the verification task's inputs ``close`` closed."""
    issues, tests = configured("issues"), configured("tests", "v1")
    configuration, versions = configured_project(
        versions, [issues, tests], [ConfiguredIntent(TASK, tuple(close))]
    )
    sources = [synthetic_source(issues), synthetic_source(tests, versions[1].ref)]
    return configuration, versions, build_holons(configuration, versions, sources)


def suspended_template(synthetic):
    _, versions, _ = synthetic
    _, _, dataset = closed_project(versions)
    template = holons.template(BASE, TASK, "source", "tests")
    return dataset, template, holons.capability(BASE, TASK)


def test_holonic_refuses_a_suspended_template_and_injects_nothing(synthetic):
    dataset, template, served = suspended_template(synthetic)
    target = f"{BASE}holon/working"
    with pytest.raises(SealedPortalError, match=template) as refused:
        dataset.traverse_template(template, target, validate=False)
    assert refused.value.portal_iri == template
    assert len(dataset.backend.get_graph(f"{target}/interior")) == 0
    assert template in {found.iri for found in dataset.find_portal_templates(capability=served)}


def test_the_registry_with_a_suspended_template_has_no_violation_of_holonics_shapes(synthetic):
    dataset, template, _ = suspended_template(synthetic)
    graph = registry(dataset)
    shapes = dataset.backend.get_graph("urn:holonic:ontology:cga-shapes")
    _, report, _ = validate(graph, shacl_graph=shapes, advanced=True, allow_infos=True)
    assert list(report.subjects(SH.resultSeverity, SH.Violation)) == []
    assert set(graph.objects(URIRef(template), RDF.type)) == {CGA.PortalTemplate}
    (value,) = graph.objects(URIRef(template), CGA.isTraversable)
    assert value == Literal(False) and value.datatype == BOOLEAN


def test_a_template_is_declared_in_the_boundary_graph_of_the_holon_offering_it(synthetic):
    dataset, template, _ = suspended_template(synthetic)
    model = URIRef(model_holon(BASE))
    boundary = URIRef(f"{model}/boundary")
    assert set(registry(dataset).objects(model, CGA.hasBoundary)) == {boundary}
    assert set(dataset.backend.get_graph(str(boundary)).objects(URIRef(template), RDF.type)) == {
        CGA.PortalTemplate
    }


def templates_of(dataset, intent):
    """Each template serving ``intent``'s capability, by IRI, with its source and its
    ``cga:isTraversable`` values."""
    graph = registry(dataset)
    return {
        found.iri: (found.source_iri, set(graph.objects(URIRef(found.iri), CGA.isTraversable)))
        for found in dataset.find_portal_templates(capability=holons.capability(BASE, intent))
    }


def test_an_intent_is_offered_one_template_per_recorded_ref_and_per_source_holon_it_names(
    synthetic,
):
    _, versions, _ = synthetic
    _, versions, dataset = closed_project(versions, close=())
    main, v1 = (version_holon(BASE, version.ref) for version in versions)
    offered = templates_of(dataset, TASK)
    assert {source for source, _ in offered.values()} == {
        main,
        v1,
        source_holon(BASE, "tests"),
    }
    assert len(offered) == 3
    definition = read_intent(TASK)
    graph = registry(dataset)
    queries = {
        str(graph.value(URIRef(template), CGA.constructQuery)): source
        for template, (source, _) in offered.items()
    }
    assert queries[definition.version_query] in {main, v1}
    assert queries[definition.source_queries["test-inventory"]] == source_holon(BASE, "tests")
    boundary = dataset.backend.get_graph(f"{model_holon(BASE)}/boundary")
    assert {str(template) for template in boundary.subjects(RDF.type, CGA.PortalTemplate)} == set(
        offered
    )


def test_a_ref_removed_from_the_configuration_leaves_no_template_reading_its_version_holon(
    synthetic,
):
    _, versions, _ = synthetic
    tests = configured("tests", "v1")
    configuration, kept = configured_project(versions[1:], [tests], [ConfiguredIntent(TASK)])
    dataset = build_holons(configuration, kept, [synthetic_source(tests, kept[0].ref)])
    sources = {source for source, _ in templates_of(dataset, TASK).values()}
    assert version_holon(BASE, versions[0].ref) not in sources
    assert sources == {version_holon(BASE, kept[0].ref), source_holon(BASE, "tests")}


def test_a_closed_input_keeps_its_template_and_only_that_template_is_not_traversable(
    synthetic,
):
    dataset, template, _ = suspended_template(synthetic)
    offered = templates_of(dataset, TASK)
    assert offered[template] == (source_holon(BASE, "tests"), {Literal(False)})
    assert [found for found, (_, value) in offered.items() if value] == [template]


def test_membrane_validation_names_a_requirement_without_a_verification_method(library, repository):
    from weft.versions import derive_versions

    directory, first, _ = repository
    configuration = pump_configuration(directory, first)
    versions = derive_versions(directory, configuration, CONFIGURATION_FILE, ["*.sysml"], library)
    dataset = build_holons(configuration, versions, [])
    unverified = {
        version.ref.name: {
            violation.focus_node
            for violation in dataset.validate_membrane(
                version_holon(BASE, version.ref)
            ).shape_violations
            if violation.message == "A requirement has no verification method."
        }
        for version in versions
    }
    assert unverified == {"main": set(), "v1": {f"{BASE}requirement/P-1"}}
    counts = dataset.validate_membrane(version_holon(BASE, versions[1].ref)).focus_node_counts
    assert counts[str(WSH.RequirementVerificationMethodShape)] == 1


def refuse_to_export(*arguments):
    raise AssertionError("the toolkit ran before every ref was resolved")


def test_a_baseline_tag_that_resolves_to_another_commit_fails_the_derivation(
    library, repository, monkeypatch
):
    from weft import versions

    directory, first, second = repository
    configuration = pump_configuration(directory, second)
    monkeypatch.setattr(versions, "export_texts", refuse_to_export)
    with pytest.raises(
        RefError, match=rf'tag\."v1"\.commit records {second}, but refs/tags/v1 resolves to {first}'
    ):
        versions.derive_versions(directory, configuration, CONFIGURATION_FILE, ["*.sysml"], library)


def test_a_recorded_ref_that_does_not_resolve_fails_naming_it(library, repository):
    from weft.versions import derive_versions

    directory, first, _ = repository
    git(directory, "tag", "-d", "v1")
    with pytest.raises(RefError, match="no commit in .* is named refs/tags/v1$"):
        configuration = pump_configuration(directory, first)
        derive_versions(directory, configuration, CONFIGURATION_FILE, ["*.sysml"], library)
    git(directory, "branch", "-m", "main", "trunk")
    with pytest.raises(RefError, match="is named refs/heads/main or refs/remotes/origin/main$"):
        resolve(directory, RecordedRef("branch", "main"))


def test_a_branch_without_a_local_branch_resolves_to_origins(repository, tmp_path):
    directory, first, second = repository
    git(directory, "branch", "feature", first)
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", "--no-checkout", str(directory), str(clone)],
        capture_output=True,
        check=True,
    )
    assert git(clone, "for-each-ref", "--format=%(refname)", "refs/heads/feature") == ""
    assert resolve(clone, RecordedRef("branch", "feature")) == first
    git(clone, "update-ref", "refs/heads/feature", second)
    assert resolve(clone, RecordedRef("branch", "feature")) == second


def test_sources_are_read_at_the_commit_and_not_from_the_working_tree(repository):
    directory, first, _ = repository
    (directory / "pump.sysml").write_text("package Changed;\n", encoding="utf-8")
    assert sources_at(directory, first, ["*.sysml"]) == [("pump.sysml", FIRST_MODEL)]


def test_a_source_is_read_without_its_byte_order_mark_and_with_lf_line_ends(repository):
    directory, _, _ = repository
    subdirectory = directory / "models"
    subdirectory.mkdir()
    head = commit(directory, "﻿package A;\r\npackage B;\rpackage C;\n", "CRLF", "models/a.sysml")
    commit(directory, "package Z;\n", "Other", "models/deeper.txt")
    assert sources_at(subdirectory, head, ["*.sysml"]) == [
        ("a.sysml", "package A;\npackage B;\npackage C;\n")
    ]
    assert sources_at(directory, head, ["models/*.sysml"]) == [
        ("models/a.sysml", "package A;\npackage B;\npackage C;\n")
    ]
    (subdirectory / "sub").mkdir()
    deeper = commit(directory, "package D;\n", "Deeper", "models/sub/d.sysml")
    assert [name for name, _ in sources_at(directory, deeper, ["models/*"])] == [
        "models/a.sysml",
        "models/deeper.txt",
    ]
    assert sources_at(directory, head, ["*.sysml"]) == [("pump.sysml", SECOND_MODEL)]


def test_a_ref_with_no_source_fails(repository):
    directory, first, _ = repository
    with pytest.raises(RefError, match="matches"):
        sources_at(directory, first, ["*.kerml"])


def test_a_source_pattern_with_a_recursive_wildcard_is_refused(repository):
    directory, first, _ = repository
    with pytest.raises(RefError, match=r"\['models/\*\*/\*\.sysml'\] contain \*\*"):
        sources_at(directory, first, ["*.sysml", "models/**/*.sysml"])


def commit_entry(directory, mode, blob, path, message):
    """Commit the tree entry ``path``, in bytes, of ``mode`` and ``blob`` from the index alone."""
    subprocess.run(
        ["git", "-C", str(directory), "update-index", "-z", "--index-info"],
        input=f"{mode} {blob}\t".encode("ascii") + path + b"\0",
        capture_output=True,
        check=True,
    )
    git(directory, "commit", "-q", "-m", message)
    return git(directory, "rev-parse", "HEAD")


def test_a_selected_path_that_is_not_utf8_is_refused(repository):
    directory, _, second = repository
    blob = git(directory, "rev-parse", f"{second}:pump.sysml")
    head = commit_entry(directory, "100644", blob, b"p\xffmp.sysml", "A path that is not UTF-8")
    assert sources_at(directory, head, ["pump.sysml"]) == [("pump.sysml", SECOND_MODEL)]
    with pytest.raises(RefError, match=f"the path 'p\\\\udcffmp.sysml' at {head} is not UTF-8"):
        sources_at(directory, head, ["*.sysml"])


def test_a_selected_file_whose_contents_are_not_utf8_is_refused(repository):
    directory, _, _ = repository
    (directory / "valve.sysml").write_bytes(b"package V\xe4lve;\n")
    git(directory, "add", "valve.sysml")
    git(directory, "commit", "-q", "-m", "Contents that are not UTF-8")
    head = git(directory, "rev-parse", "HEAD")
    assert sources_at(directory, head, ["pump.sysml"]) == [("pump.sysml", SECOND_MODEL)]
    with pytest.raises(RefError, match="^valve.sysml is not UTF-8$"):
        sources_at(directory, head, ["*.sysml"])


def test_a_selected_file_committed_as_a_symbolic_link_is_refused(repository):
    directory, _, _ = repository
    link = subprocess.run(
        ["git", "-C", str(directory), "hash-object", "-w", "--stdin"],
        input=b"pump.sysml",
        capture_output=True,
        check=True,
    )
    blob = link.stdout.decode("ascii").strip()
    head = commit_entry(directory, "120000", blob, b"link.sysml", "A symbolic link")
    assert sources_at(directory, head, ["pump.sysml"]) == [("pump.sysml", SECOND_MODEL)]
    with pytest.raises(RefError, match=f"the source 'link.sysml' at {head} is a symbolic link"):
        sources_at(directory, head, ["*.sysml"])


def test_a_file_is_read_at_a_commit_by_its_path_from_the_top_level(repository):
    directory, first, second = repository
    subdirectory = directory / "models"
    subdirectory.mkdir()
    head = commit(directory, "package A;\n", "Nested", "models/a.sysml")
    assert file_at(subdirectory, head, "models/a.sysml") == b"package A;\n"
    assert file_at(subdirectory, head, "pump.sysml") == SECOND_MODEL.encode("utf-8")
    assert file_at(directory, first, "models/a.sysml") is None
    assert file_at(directory, head, "models/*.sysml") is None
    assert file_at(directory, head, "models/") is None
    with pytest.raises(RefError, match="models at .* is not a regular file"):
        file_at(directory, head, "models")
    assert files_at(subdirectory, head, ["*.sysml", "models/*"]) == [
        ("models/a.sysml", b"package A;\n"),
        ("pump.sysml", SECOND_MODEL.encode("utf-8")),
    ]
    with pytest.raises(RefError, match=r"no file at .* matches \['\*\.ttl'\]"):
        files_at(directory, second, ["*.ttl"])


def test_a_configuration_or_shapes_file_at_a_commit_that_is_invalid_is_named(repository):
    from weft.versions import configuration_at, policy_at

    directory, _, _ = repository
    broken = commit(directory, '[project]\nbase = "relative/"\n', "Relative base", "weft.toml")
    with pytest.raises(ConfigurationError, match=rf"^{broken}:weft\.toml: project\.base must be"):
        configuration_at(directory, broken, CONFIGURATION_FILE)
    (directory / "policy").mkdir()
    commit(directory, "not turtle <\n", "Not Turtle", "policy/bad.ttl")
    shaped = commit(
        directory,
        f'[project]\nbase = "{BASE}"\nshapes = ["policy/*.ttl"]\n',
        "Configure the shapes",
        "weft.toml",
    )
    configured = configuration_at(directory, shaped, CONFIGURATION_FILE)
    assert configured is not None and configured.shapes == ("policy/*.ttl",)
    with pytest.raises(ConfigurationError, match=r"^policy/bad\.ttl, which project\.shapes"):
        policy_at(directory, shaped, configured)
    assert policy_at(directory, shaped, Configuration(BASE)) is None


def test_a_configuration_at_a_commit_is_read_past_a_byte_order_mark(repository):
    from weft.versions import configuration_at

    directory, _, _ = repository
    marked = commit(directory, f'\ufeff[project]\nbase = "{BASE}"\n', "Mark", "weft.toml")
    assert configuration_at(directory, marked, CONFIGURATION_FILE) == Configuration(BASE)


def test_a_file_committed_as_a_symbolic_link_is_not_read(repository):
    directory, _, _ = repository
    link = subprocess.run(
        ["git", "-C", str(directory), "hash-object", "-w", "--stdin"],
        input=b"pump.sysml",
        capture_output=True,
        check=True,
    )
    head = commit_entry(
        directory, "120000", link.stdout.decode("ascii").strip(), b"weft.toml", "A link"
    )
    with pytest.raises(RefError, match=r"weft\.toml at .* is not a regular file \(mode 120000\)"):
        file_at(directory, head, "weft.toml")
    with pytest.raises(RefError, match="mode 120000"):
        files_at(directory, head, ["*.toml"])


@needs_checkout
def test_each_source_holon_names_the_version_holon_the_demonstration_pairs_it_with(
    fprime_holons,
):
    configuration, _, dataset, _ = fprime_holons
    base = configuration.project_base()
    interior = layer(dataset, model_holon(base), CGA.hasInterior)
    assert dict(interior.subject_objects(MODEL.resolvedAgainst)) == {
        URIRef(source_holon(base, source)): URIRef(f"{base}holon/{kind}/{ref}")
        for source, ref in FPRIME_PAIRING.items()
        for kind in ("branch" if ref == "main" else "tag",)
    }
    assert resolved_against(dataset, base, "test-results-fa2fe56") is None


@needs_checkout
def test_only_the_captured_refs_dictionary_holds_the_drop_count_channels(fprime_holons):
    configuration, _, dataset, _ = fprime_holons
    base = configuration.project_base()
    held = {}
    for name in ("dictionary-fbdc473", "dictionary-fa2fe56"):
        interior = layer(dataset, source_holon(base, name), CGA.hasInterior)
        held[name] = DROP_COUNT_CHANNELS & {
            str(value) for value in interior.objects(None, DICTIONARY.name)
        }
    assert held == {"dictionary-fbdc473": set(), "dictionary-fa2fe56": DROP_COUNT_CHANNELS}
    for name in ("test-inventory-fbdc473", "test-inventory-fbdc473-fprime-capture"):
        interior = layer(dataset, source_holon(base, name), CGA.hasInterior)
        assert list(interior.objects(None, TEST.taggedWith)) == [], name


@needs_checkout
def test_the_dictionary_source_holon_holds_the_drop_count_channels(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    base = configuration.project_base()
    interior = layer(dataset, source_holon(base, "dictionary-fa2fe56"), CGA.hasInterior)
    model = layer(dataset, resolved_against(dataset, base, "dictionary-fa2fe56"), CGA.hasInterior)
    satisfying = {
        feature
        for claim in model.subjects(
            TOOLKIT_PROPERTY.satisfiedRequirement, URIRef(f"{base}requirement/SVC-COMQUEUE-013")
        )
        for feature in model.objects(claim, TOOLKIT_PROPERTY.satisfyingFeature)
    }
    channels = {
        str(interior.value(channel, DICTIONARY.name))
        for channel in interior.subjects(DICTIONARY.definedBy, None)
        if (channel, RDF.type, DICTIONARY.TelemetryChannel) in interior
        and interior.value(channel, DICTIONARY.definedBy) in satisfying
    }
    assert DROP_COUNT_CHANNELS <= channels


@needs_checkout
def test_the_test_inventory_source_holon_tags_five_tests_with_svc_comqueue_013(fprime_holons):
    configuration, _, dataset, _ = fprime_holons
    base = configuration.project_base()
    interior = layer(dataset, source_holon(base, "test-inventory-433db6e"), CGA.hasInterior)
    tagged = {
        str(interior.value(test, TEST.name))
        for test in interior.subjects(
            TEST.taggedWith, URIRef(f"{base}requirement/SVC-COMQUEUE-013")
        )
    }
    assert tagged == TAGGED_TESTS


@needs_checkout
def test_the_test_result_source_holon_holds_each_tests_outcome_and_commit(fprime_holons):
    configuration, _, dataset, _ = fprime_holons
    holon = source_holon(configuration.project_base(), "test-results-fa2fe56")
    interior = layer(dataset, holon, CGA.hasInterior)
    tests = {
        str(interior.value(test, TEST.name)): test
        for test in interior.subjects(RDF.type, TEST.Test)
    }
    assert set(tests) == TAGGED_TESTS
    commit_iri = URIRef(f"{configuration.key_base('commit')}{RESULTS_COMMIT}")
    for name, test in tests.items():
        (result,) = interior.subjects(TEST.resultOf, test)
        assert result == URIRef(f"{holon}/result/{escape_name(name)}")
        assert (result, RDF.type, TEST.Result) in interior
        assert interior.value(result, TEST.outcome) == Literal("passed")
        assert interior.value(result, TEST.ranAt) == commit_iri
        assert interior.value(test, TEST.outcome) is None
        assert interior.value(test, TEST.ranAt) is None


@needs_checkout
def test_the_fprime_holons_use_every_model_term_and_each_holon_kind(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    base = configuration.project_base()
    declared = Graph().parse(MODEL_VOCABULARY, format="turtle")
    terms = {
        term
        for kind in (OWL.ObjectProperty, OWL.DatatypeProperty)
        for term in declared.subjects(RDF.type, kind)
    }
    graphs = [layer(dataset, model_holon(base), CGA.hasInterior)] + [
        layer(dataset, version_holon(base, version.ref), CGA.hasContext) for version in versions
    ]
    used = {predicate for graph in graphs for _, predicate, _ in graph}
    unused = WORKING_TREE_TERMS | SYNCHRONIZATION_TERMS | DEFINITION_TERMS
    assert unused <= terms
    assert terms - unused <= used
    assert not unused & used
    for graph in graphs:
        for _, predicate, value in graph:
            if predicate in terms:
                expected = declared.value(predicate, RDFS.range)
                if expected == STRING:
                    assert isinstance(value, Literal) and value.datatype in (None, STRING)
                elif expected == BOOLEAN:
                    assert isinstance(value, Literal) and value.datatype == BOOLEAN
                else:
                    assert isinstance(value, URIRef), (predicate, value)
    kinds = registry(dataset)
    for holon_type in (CGA.IndexHolon, CGA.PersistentHolon, CGA.DataHolon, CGA.IconPortal):
        assert (None, RDF.type, holon_type) in kinds, holon_type
    assert {str(ref.kind) for ref in configuration.refs} == {"branch", "tag"}
    assert len(list(kinds.subjects(RDF.type, CGA.IconPortal))) == len(versions) + 8
    interior = layer(dataset, model_holon(base), CGA.hasInterior)
    assert len(set(interior.subjects(RDF.type, CGA.Capability))) == len(configuration.intents)
    task = holons.capability(base, TASK)
    adapters = read_intent(TASK).source_queries
    read = {source.name for source in configuration.sources if source.adapter in adapters}
    assert {
        (found.iri, found.source_iri) for found in dataset.find_portal_templates(capability=task)
    } == {
        (holons.template(base, TASK, ref.kind, ref.name), version_holon(base, ref))
        for ref in configuration.refs
    } | {(holons.template(base, TASK, "source", name), source_holon(base, name)) for name in read}
    assert (None, RDF.type, CGA.PortalTemplate) in kinds


FPRIME_BOUNDARY = Path(__file__).with_name("data") / "fprime-model-boundary-0.15.2.nt"


@needs_checkout
def test_the_fprime_models_boundary_holds_the_triples_contract_0_15_2_gave_it(fprime_holons):
    configuration, _, dataset, _ = fprime_holons
    assert configuration.intents_directory is None
    boundary = dataset.backend.get_graph(f"{model_holon(configuration.project_base())}/boundary")
    assert set(boundary) == set(Graph().parse(FPRIME_BOUNDARY, format="nt"))


@needs_checkout
def test_building_the_fprime_holons_takes_a_bounded_time(fprime_holons):
    _, _, dataset, built = fprime_holons
    holon_count = len(set(registry(dataset).subjects(RDF.type, CGA.Holon)))
    assert built < FPRIME_BUILD_SECONDS_PER_HOLON * holon_count, holon_count


@needs_checkout
def test_the_fprime_source_holons_are_those_its_configuration_names(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    base = configuration.project_base()
    interior = layer(dataset, model_holon(base), CGA.hasInterior)
    main = next(version.commit for version in versions if version.ref.name == "main")
    read = {
        str(interior.value(holon, RDFS.label) or holon).rsplit("/", 1)[-1]: (
            str(interior.value(holon, MODEL.adapter)),
            str(interior.value(holon, MODEL.sourcePath)),
            str(interior.value(holon, MODEL.sourceCommit)),
        )
        for holon in interior.subjects(MODEL.adapter, None)
    }
    at = f"{DATA.relative_to(ROOT).as_posix()}/at"
    assert read == {
        "dictionary-fbdc473": (
            "dictionary",
            f"{at}/fbdc473/instance/comccsds-dictionary.csv",
            EXTRACTIONS_COMMIT,
        ),
        "test-inventory-fbdc473": (
            "test-inventory",
            f"{at}/fbdc473/trace/tests.csv",
            EXTRACTIONS_COMMIT,
        ),
        "dictionary-fa2fe56": (
            "dictionary",
            f"{at}/fa2fe56/instance/comccsds-dictionary.csv",
            EXTRACTIONS_COMMIT,
        ),
        "test-inventory-fbdc473-fprime-capture": (
            "test-inventory",
            f"{at}/fbdc473/trace/tests.csv",
            EXTRACTIONS_COMMIT,
        ),
        "test-inventory-433db6e": ("test-inventory", "data/fprime-comccsds/trace/tests.csv", main),
        "dictionary-fprime-measurement": (
            "dictionary",
            f"{at}/fa2fe56/instance/comccsds-dictionary.csv",
            EXTRACTIONS_COMMIT,
        ),
        "test-inventory-fprime-measurement": (
            "test-inventory",
            "data/fprime-comccsds/stripped/trace/tests.csv",
            FPRIME_MEASUREMENT_COMMIT,
        ),
        "test-results-fa2fe56": (
            "test-results",
            "data/fprime-comccsds/trace/test-results.xml",
            EXTRACTIONS_COMMIT,
        ),
    }
    assert {source.name for source in configuration.sources} == set(read)


@needs_checkout
def test_a_source_read_from_git_holds_the_graph_its_file_gives(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    base = configuration.project_base()
    by_name = {version.ref.name: version for version in versions}
    for source in configuration.sources:
        interior = layer(dataset, source_holon(base, source.name), CGA.hasInterior)
        path = ROOT / source.path
        if source.ref is None:
            run = source_holon(base, source.name)
            expected = read_test_results(path, source.tested_commit, configuration, run)
        else:
            version = by_name[source.ref]
            adapter = read_dictionary if source.adapter == "dictionary" else read_test_inventory
            expected = adapter(path, version.normative, version.configuration).graph
        assert set(interior) == set(expected), source.name


@needs_checkout
def test_each_fprime_tag_is_derived_with_the_configuration_its_commit_holds(fprime_holons):
    configuration, versions, dataset, _ = fprime_holons
    base = configuration.project_base()
    recorded = {}
    for version in versions:
        holon = URIRef(version_holon(base, version.ref))
        context = layer(dataset, holon, CGA.hasContext)
        recorded[version.ref.name] = (
            context.value(holon, MODEL.configurationCommit),
            context.value(holon, MODEL.configuredFromWorkingTree),
        )
    head = git(ROOT, "rev-parse", "HEAD")
    assert recorded == {
        "main": (Literal(head), None),
        "fprime-base": (Literal(FPRIME_BASE_COMMIT), None),
        "fprime-capture": (Literal(FPRIME_CAPTURE_COMMIT), None),
        "fprime-withheld": (Literal(FPRIME_CAPTURE_COMMIT), None),
        "fprime-measurement": (Literal(FPRIME_MEASUREMENT_COMMIT), None),
    }
    tags = [version for version in versions if version.ref.kind == "tag"]
    assert [version.configured_at for version in tags] == [
        FPRIME_BASE_COMMIT,
        FPRIME_CAPTURE_COMMIT,
        FPRIME_MEASUREMENT_COMMIT,
        FPRIME_CAPTURE_COMMIT,
    ]
    paired_at = {
        FPRIME_BASE_COMMIT: "fprime-base",
        FPRIME_CAPTURE_COMMIT: "fprime-capture",
        FPRIME_MEASUREMENT_COMMIT: "fprime-measurement",
    }
    for version in tags:
        assert version.configuration.refs == ()
        assert {source.name for source in version.configuration.sources} == {
            name for name, ref in FPRIME_PAIRING.items() if ref == paired_at[version.configured_at]
        }
        assert all(source.ref != FPRIME_WITHHELD for source in version.configuration.sources)


OTHER_BASE = "https://example.org/pump-before/"
NAMED_FLOW = """@prefix sh: <http://www.w3.org/ns/shacl#> .

<{base}shapes/NamedFlow> a sh:NodeShape ;
    sh:targetClass <https://www.omg.org/spec/SysML/20250201/RequirementUsage> ;
    sh:property [
        sh:path <https://example.org/weft/toolkit-vocab#declaredName> ;
        sh:hasValue "flow" ;
        sh:message "A requirement is not named flow." ;
    ] .
"""
NAMED_FLOW_MESSAGE = "A requirement is not named flow."


def project_file(base, sources, refs="", shapes=None):
    """The text of a project's ``weft.toml`` with a ``test`` key kind under ``base``."""
    text = f'[project]\nbase = "{base}"\nrepository = "{REPOSITORY}"\n'
    if shapes is not None:
        text += f"shapes = {shapes!r}\n".replace("'", '"')
    text += f'\n[key-kind.test]\nbase = "{base}test/"\n\n{refs}'
    for name, path, ref in sources:
        text += f'\n[source.{name}]\nadapter = "test-inventory"\npath = "{path}"\nref = "{ref}"\n'
    return text


def source_graph(source):
    return source.graph.graph if isinstance(source.graph, SourceGraph) else source.graph


def commit_files(directory, files, message):
    for name, text in files.items():
        (directory / name).parent.mkdir(parents=True, exist_ok=True)
        (directory / name).write_bytes(text.encode("utf-8"))
        git(directory, "add", name)
    git(directory, "commit", "-q", "-m", message)
    return git(directory, "rev-parse", "HEAD")


@pytest.fixture
def reconfigured(tmp_path):
    """A repository whose tag ``v1`` configures another project base, a policy shape, and
    another file for its source than the commit after it, which ``main`` names."""
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    directory = tmp_path / "pump"
    directory.mkdir()
    git(directory, "init", "-q")
    git(directory, "symbolic-ref", "HEAD", "refs/heads/main")
    first = commit_files(
        directory,
        {
            "pump.sysml": FIRST_MODEL,
            "tests-a.csv": "test,requirements\nT-a,P-1\n",
            "policy/named.ttl": NAMED_FLOW.format(base=OTHER_BASE),
            CONFIGURATION_FILE: project_file(
                OTHER_BASE, [("inventory-v1", "tests-a.csv", "v1")], shapes=["policy/*.ttl"]
            ),
        },
        "Add P-1 under the earlier base",
    )
    git(directory, "tag", "v1")
    refs = f'[branch.main]\ncurrent = true\n\n[tag.v1]\ncommit = "{first}"\n'
    second = commit_files(
        directory,
        {
            "pump.sysml": SECOND_MODEL,
            "tests-b.csv": "test,requirements\nT-b,P-1\n",
            CONFIGURATION_FILE: project_file(
                BASE,
                [("inventory-main", "tests-b.csv", "main"), ("inventory-v1", "tests-b.csv", "v1")],
                refs,
            ),
        },
        "Move the base, drop the policy shape, and pair other tests",
    )
    return directory, first, second


def test_each_ref_is_derived_with_the_configuration_at_its_commit(library, reconfigured):
    from weft.versions import derive_versions

    directory, first, second = reconfigured
    configuration = read_configuration(directory / CONFIGURATION_FILE)
    assert configuration.project_base() == BASE
    versions = derive_versions(directory, configuration, CONFIGURATION_FILE, ["*.sysml"], library)
    by_name = {version.ref.name: version for version in versions}
    assert {name: version.configured_at for name, version in by_name.items()} == {
        "main": second,
        "v1": first,
    }
    assert (URIRef(f"{OTHER_BASE}requirement/P-1"), None, None) in by_name["v1"].normative
    assert (URIRef(f"{BASE}requirement/P-1"), None, None) not in by_name["v1"].normative
    assert (URIRef(f"{BASE}requirement/P-1"), None, None) in by_name["main"].normative
    assert by_name["v1"].configuration.project_base() == OTHER_BASE
    assert by_name["v1"].configuration.refs == ()
    dataset = build_holons(
        configuration, versions, read_sources(directory, configuration, versions)
    )
    v1 = URIRef(version_holon(BASE, by_name["v1"].ref))
    assert str(v1) == f"{BASE}holon/tag/v1"
    context = layer(dataset, v1, CGA.hasContext)
    assert context.value(v1, MODEL.configurationCommit) == Literal(first)
    assert context.value(v1, MODEL.configuredFromWorkingTree) is None


def test_a_ref_is_validated_with_the_project_policy_at_its_commit(library, reconfigured):
    from weft.versions import derive_versions

    directory, _, _ = reconfigured
    configuration = read_configuration(directory / CONFIGURATION_FILE)
    versions = derive_versions(directory, configuration, CONFIGURATION_FILE, ["*.sysml"], library)
    dataset = build_holons(
        configuration, versions, read_sources(directory, configuration, versions)
    )
    flagged = {
        version.ref.name: {
            violation.focus_node
            for violation in dataset.validate_membrane(
                version_holon(BASE, version.ref)
            ).shape_violations
            if violation.message == NAMED_FLOW_MESSAGE
        }
        for version in versions
    }
    assert flagged == {"main": set(), "v1": {f"{OTHER_BASE}requirement/P-1"}}
    main = version_holon(BASE, versions[0].ref)
    assert set(registry(dataset).objects(URIRef(main), CGA.hasBoundary)) == {
        URIRef(policy_boundary(BASE))
    }


def test_a_change_to_the_pairing_applies_only_to_refs_at_or_after_it(library, reconfigured):
    from weft.versions import derive_versions

    directory, first, second = reconfigured
    configuration = read_configuration(directory / CONFIGURATION_FILE)
    versions = derive_versions(directory, configuration, CONFIGURATION_FILE, ["*.sysml"], library)
    sources = {
        source.configured.name: source
        for source in read_sources(directory, configuration, versions)
    }
    assert {name: (s.configured.path, s.read_at) for name, s in sources.items()} == {
        "inventory-main": ("tests-b.csv", second),
        "inventory-v1": ("tests-a.csv", first),
    }
    tagged = {
        name: set(source_graph(source).subject_objects(TEST.taggedWith))
        for name, source in sources.items()
    }
    assert tagged == {
        "inventory-main": {(URIRef(f"{BASE}test/T-b"), URIRef(f"{BASE}requirement/P-1"))},
        "inventory-v1": {(URIRef(f"{OTHER_BASE}test/T-a"), URIRef(f"{OTHER_BASE}requirement/P-1"))},
    }
    dataset = build_holons(configuration, versions, list(sources.values()))
    interior = layer(dataset, model_holon(BASE), CGA.hasInterior)
    assert interior.value(URIRef(source_holon(BASE, "inventory-v1")), MODEL.resolvedAgainst) == (
        URIRef(f"{BASE}holon/tag/v1")
    )


def test_a_commit_without_a_configuration_uses_the_working_trees_and_records_it(
    library, repository
):
    from weft.versions import derive_versions

    directory, first, second = repository
    (directory / "policy").mkdir()
    (directory / "policy" / "named.ttl").write_text(NAMED_FLOW.format(base=BASE), "utf-8")
    git(directory, "add", "policy/named.ttl")
    pump_configuration(directory, first)
    with (directory / CONFIGURATION_FILE).open("a", encoding="utf-8") as file:
        file.write('\n[key-kind.test]\nbase = "https://example.org/pump/test/"\n')
    text = (directory / CONFIGURATION_FILE).read_text(encoding="utf-8")
    (directory / CONFIGURATION_FILE).write_text(
        text.replace(
            f'repository = "{REPOSITORY}"\n',
            f'repository = "{REPOSITORY}"\nshapes = ["policy/*.ttl"]\n',
        ),
        encoding="utf-8",
    )
    configuration = read_configuration(directory / CONFIGURATION_FILE)
    versions = derive_versions(directory, configuration, CONFIGURATION_FILE, ["*.sysml"], library)
    assert [version.configured_at for version in versions] == [None, None]
    assert all(version.configuration is configuration for version in versions)
    dataset = build_holons(configuration, versions, [])
    for version in versions:
        holon = URIRef(version_holon(BASE, version.ref))
        context = layer(dataset, holon, CGA.hasContext)
        assert context.value(holon, MODEL.configuredFromWorkingTree) == Literal(True)
        assert WORKING_TREE_TERMS <= set(context.predicates())
        assert context.value(holon, MODEL.configurationCommit) is None
        assert context.value(holon, MODEL.configurationBlob) == Literal(
            git(directory, "hash-object", CONFIGURATION_FILE)
        )
        assert context.value(holon, MODEL.configurationDiffersFromHead) == Literal(True)
        assert context.value(holon, MODEL.workingTreeHead) == Literal(second)
        report = dataset.validate_membrane(str(holon))
        assert {
            v.focus_node for v in report.shape_violations if v.message == NAMED_FLOW_MESSAGE
        } == {f"{BASE}requirement/P-1"}


def holon_graphs(dataset):
    """Every graph of ``dataset`` but holonic's registry, by name."""
    return {
        name: dataset.backend.get_graph(name)
        for name in dataset.backend.list_named_graphs()
        if name != dataset.registry_iri
    }


def test_two_checkouts_of_one_commit_and_configuration_record_the_same_triples(
    library, repository, tmp_path
):
    from weft.versions import derive_versions

    directory, first, _ = repository
    pump_configuration(directory, first)
    copy = tmp_path / "elsewhere" / "another-name"
    shutil.copytree(directory, copy, symlinks=True)
    built = []
    for checkout in (directory, copy):
        configuration = read_configuration(checkout / CONFIGURATION_FILE)
        versions = derive_versions(
            checkout, configuration, CONFIGURATION_FILE, ["*.sysml"], library
        )
        assert [version.configured_at for version in versions] == [None, None]
        built.append(holon_graphs(build_holons(configuration, versions, [])))
    here, there = built
    assert here.keys() == there.keys()
    for name in here:
        assert isomorphic(here[name], there[name]), name
    for version_holon_name in (version_holon(BASE, ref) for ref in configuration.refs):
        (context,) = (
            graph
            for graph in here.values()
            if (URIRef(version_holon_name), MODEL.configuredFromWorkingTree, None) in graph
        )
        assert WORKING_TREE_TERMS <= set(context.predicates())
        for _, _, value in context:
            assert str(tmp_path) not in str(value)


def test_a_working_tree_configuration_is_compared_with_heads_as_git_stores_it(library, repository):
    from weft.versions import derive_versions, working_tree_configuration

    directory, first, _ = repository
    configuration = pump_configuration(directory, first)
    head = commit_files(
        directory,
        {CONFIGURATION_FILE: (directory / CONFIGURATION_FILE).read_text("utf-8")},
        "Configure main",
    )
    blob = git(directory, "rev-parse", f"HEAD:{CONFIGURATION_FILE}")
    versions = derive_versions(directory, configuration, CONFIGURATION_FILE, ["*.sysml"], library)
    by_name = {version.ref.name: version for version in versions}
    assert by_name["main"].configured_at == head and by_name["main"].working_tree is None
    assert by_name["v1"].configured_at is None
    assert by_name["v1"].working_tree == WorkingTreeConfiguration(blob, head, False)
    context = layer(
        build_holons(configuration, versions, []),
        version_holon(BASE, by_name["v1"].ref),
        CGA.hasContext,
    )
    holon = URIRef(version_holon(BASE, by_name["v1"].ref))
    assert context.value(holon, MODEL.configurationDiffersFromHead) == Literal(False)
    assert context.value(holon, MODEL.configurationBlob) == Literal(blob)
    assert context.value(holon, MODEL.workingTreeHead) == Literal(head)

    text = (directory / CONFIGURATION_FILE).read_text("utf-8")
    (directory / CONFIGURATION_FILE).write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    git(directory, "config", "core.autocrlf", "true")
    assert working_tree_configuration(directory, CONFIGURATION_FILE) == WorkingTreeConfiguration(
        blob, head, False
    )
    git(directory, "config", "core.autocrlf", "false")
    changed = working_tree_configuration(directory, CONFIGURATION_FILE)
    hashed = git(directory, "hash-object", CONFIGURATION_FILE)
    assert changed == WorkingTreeConfiguration(hashed, head, True)
    assert changed.blob != blob


def test_a_configuration_git_stores_with_crlf_is_unmodified_in_a_converting_checkout(
    repository, tmp_path
):
    from weft.versions import working_tree_configuration

    directory, _, _ = repository
    git(directory, "config", "core.autocrlf", "false")
    head = commit(directory, "a = 1\r\nb = 2\r\n", "Store CRLF", CONFIGURATION_FILE)
    blob = git(directory, "rev-parse", f"HEAD:{CONFIGURATION_FILE}")
    copy = tmp_path / "converting"
    shutil.copytree(directory, copy, symlinks=True)
    git(copy, "config", "core.autocrlf", "true")
    for checkout in (directory, copy):
        recorded = working_tree_configuration(checkout, CONFIGURATION_FILE)
        assert recorded == WorkingTreeConfiguration(blob, head, False), checkout


def git_directory_files(directory):
    """Each file under ``directory``'s ``.git``, with its contents."""
    return {path: path.read_bytes() for path in (directory / ".git").rglob("*") if path.is_file()}


def test_a_modified_configuration_git_stores_with_crlf_has_one_id_in_both_checkouts(
    repository, tmp_path
):
    from weft.versions import working_tree_configuration

    directory, _, _ = repository
    git(directory, "config", "core.autocrlf", "false")
    head = commit(directory, "a = 1\r\nb = 2\r\n", "Store CRLF", CONFIGURATION_FILE)
    (directory / CONFIGURATION_FILE).write_bytes(b"a = 1\r\nb = 3\r\n")
    copy = tmp_path / "converting"
    shutil.copytree(directory, copy, symlinks=True)
    git(copy, "config", "core.autocrlf", "true")
    edited = git(directory, "hash-object", CONFIGURATION_FILE)
    for checkout in (directory, copy):
        recorded = working_tree_configuration(checkout, CONFIGURATION_FILE)
        assert recorded == WorkingTreeConfiguration(edited, head, True), checkout


@pytest.mark.parametrize("bit", ["--skip-worktree", "--assume-unchanged"])
def test_an_edit_the_index_hides_is_recorded_as_a_difference(repository, bit):
    from weft.versions import working_tree_configuration

    directory, _, _ = repository
    head = commit(directory, f'[project]\nbase = "{BASE}"\n', "Configure", CONFIGURATION_FILE)
    git(directory, "update-index", bit, CONFIGURATION_FILE)
    (directory / CONFIGURATION_FILE).write_text('[project]\nbase = "https://example.org/x/"\n')
    assert git(directory, "status", "--porcelain") == ""
    edited = git(directory, "hash-object", CONFIGURATION_FILE)
    assert working_tree_configuration(directory, CONFIGURATION_FILE) == (
        WorkingTreeConfiguration(edited, head, True)
    )


def test_identifying_a_working_tree_configuration_writes_nothing_in_the_repository(repository):
    from weft.versions import working_tree_configuration

    directory, _, _ = repository
    head = commit(directory, "a = 1\n", "Configure", CONFIGURATION_FILE)
    git(directory, "config", "core.splitIndex", "true")
    git(directory, "config", "core.untrackedCache", "true")
    git(directory, "update-index", "--split-index", "--untracked-cache")
    git(directory, "status", "--porcelain")
    hook = directory / ".git" / "hooks" / "post-index-change"
    hook.write_text('#!/bin/sh\ntouch "$(git rev-parse --git-dir)/hook-ran"\n', encoding="utf-8")
    hook.chmod(0o755)
    (directory / CONFIGURATION_FILE).write_bytes(b"a = 2\n")
    before = git_directory_files(directory)
    recorded = working_tree_configuration(directory, CONFIGURATION_FILE)
    assert recorded == WorkingTreeConfiguration(
        git(directory, "hash-object", CONFIGURATION_FILE), head, True
    )
    assert git_directory_files(directory) == before
    missing = subprocess.run(
        ["git", "-C", str(directory), "cat-file", "-e", recorded.blob], check=False
    )
    assert missing.returncode != 0


def test_a_configuration_that_is_a_directory_at_head_differs_from_heads(repository):
    from weft.versions import working_tree_configuration

    directory, _, _ = repository
    head = commit_files(directory, {f"{CONFIGURATION_FILE}/inner": "a = 1\n"}, "A directory")
    git(directory, "rm", "-q", "-r", "--cached", CONFIGURATION_FILE)
    shutil.rmtree(directory / CONFIGURATION_FILE)
    (directory / CONFIGURATION_FILE).write_bytes(b"a = 1\n")
    git(directory, "add", CONFIGURATION_FILE)
    assert working_tree_configuration(directory, CONFIGURATION_FILE) == (
        WorkingTreeConfiguration(git(directory, "hash-object", CONFIGURATION_FILE), head, True)
    )


@pytest.mark.parametrize(("symlinks", "differs"), [("true", True), ("false", False)])
def test_a_configuration_that_is_a_symbolic_link_at_head_is_compared_as_git_adds_it(
    repository, symlinks, differs
):
    from weft.versions import working_tree_configuration

    directory, _, _ = repository
    target = b"weft-other.toml"
    link = subprocess.run(
        ["git", "-C", str(directory), "hash-object", "-w", "--stdin"],
        input=target,
        capture_output=True,
        check=True,
    )
    blob = link.stdout.decode("ascii").strip()
    head = commit_entry(directory, "120000", blob, CONFIGURATION_FILE.encode(), "A link")
    git(directory, "rm", "-q", "--cached", CONFIGURATION_FILE)
    (directory / CONFIGURATION_FILE).write_bytes(target)
    git(directory, "add", CONFIGURATION_FILE)
    assert git(directory, "hash-object", CONFIGURATION_FILE) == blob
    git(directory, "config", "core.symlinks", symlinks)
    assert working_tree_configuration(directory, CONFIGURATION_FILE) == (
        WorkingTreeConfiguration(blob, head, differs)
    )


def test_a_configuration_path_is_staged_and_listed_literally(repository):
    from weft.versions import working_tree_configuration

    directory, _, _ = repository
    head = commit(directory, "a = 1\n", "A file a pattern matches", "weft1.toml")
    (directory / "weft[1].toml").write_bytes(b"a = 2\n")
    git(directory, "add", "--", ":(literal)weft[1].toml")
    assert working_tree_configuration(directory, "weft[1].toml") == WorkingTreeConfiguration(
        git(directory, "hash-object", "weft[1].toml"), head, True
    )


def test_a_working_tree_configuration_with_no_head_commit_records_no_head(repository):
    from weft.versions import working_tree_configuration

    directory, first, _ = repository
    pump_configuration(directory, first)
    git(directory, "checkout", "-q", "--orphan", "unborn")
    recorded = working_tree_configuration(directory, CONFIGURATION_FILE)
    hashed = git(directory, "hash-object", CONFIGURATION_FILE)
    assert recorded == WorkingTreeConfiguration(hashed, None, True)
    versions = [
        synthetic_version("branch", "main", "a", current=True)._replace(working_tree=recorded),
        synthetic_version("tag", "v1", "b"),
    ]
    dataset = build_holons(synthetic_configuration(versions), versions, [])
    holon = URIRef(version_holon(BASE, versions[0].ref))
    context = layer(dataset, holon, CGA.hasContext)
    assert context.value(holon, MODEL.configurationDiffersFromHead) == Literal(True)
    assert (holon, MODEL.workingTreeHead, None) not in context


def test_a_version_gives_an_origin_of_its_configuration():
    versions = [
        synthetic_version("branch", "main", "a", current=True)._replace(working_tree=None),
        synthetic_version("tag", "v1", "b"),
    ]
    with pytest.raises(ValueError, match=r"\['refs/heads/main'\] give neither"):
        build_holons(synthetic_configuration(versions), versions, [])


def test_a_version_whose_model_settings_came_from_the_working_tree_records_both_origins():
    versions = [
        synthetic_version("branch", "main", "a", current=True)._replace(configured_at="a" * 40),
        synthetic_version("tag", "v1", "b"),
    ]
    dataset = build_holons(synthetic_configuration(versions), versions, [])
    holon = URIRef(version_holon(BASE, versions[0].ref))
    context = layer(dataset, holon, CGA.hasContext)
    assert set(context.predicate_objects(holon)) >= {
        (MODEL.configurationCommit, Literal("a" * 40)),
        (MODEL.configuredFromWorkingTree, Literal(True)),
        (MODEL.configurationBlob, Literal(WORKING_TREE.blob)),
        (MODEL.configurationDiffersFromHead, Literal(WORKING_TREE.differs_from_head)),
        (MODEL.workingTreeHead, Literal(WORKING_TREE.head)),
    }


def test_a_configuration_path_the_working_tree_holds_is_read_at_each_commit(library, reconfigured):
    from weft.versions import derive_versions

    directory, first, second = reconfigured
    configuration = read_configuration(directory / CONFIGURATION_FILE)
    versions = derive_versions(directory, configuration, "./weft.toml", ["*.sysml"], library)
    by_name = {version.ref.name: version for version in versions}
    assert {name: version.configured_at for name, version in by_name.items()} == {
        "main": second,
        "v1": first,
    }
    assert (URIRef(f"{OTHER_BASE}requirement/P-1"), None, None) in by_name["v1"].normative


@pytest.mark.parametrize(
    "given",
    [
        lambda top: "weft.toml",
        lambda top: "./weft.toml",
        lambda top: "policy/../weft.toml",
        lambda top: str(top / "weft.toml"),
        lambda top: top / "weft.toml",
    ],
    ids=["top-level", "dot", "dot-dot", "absolute", "path"],
)
def test_a_configuration_path_is_normalized_from_the_top_level(reconfigured, given):
    from weft.versions import configuration_at, configuration_path

    directory, first, _ = reconfigured
    assert configuration_path(directory / "policy", given(directory)) == "weft.toml"
    configured = configuration_at(directory, first, given(directory))
    assert configured is not None and configured.project_base() == OTHER_BASE


@pytest.fixture
def nested(tmp_path):
    """A repository whose project, with its ``weft.toml``, lies below the top level."""
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    directory = tmp_path / "repository"
    project = directory / "models" / "pump"
    project.mkdir(parents=True)
    git(directory, "init", "-q")
    commit_files(
        directory,
        {"models/pump/pump.sysml": FIRST_MODEL, "models/pump/weft.toml": project_file(BASE, [])},
        "Add the pump below the top level",
    )
    outside = tmp_path / "weft.toml"
    outside.write_text(project_file(BASE, []), encoding="utf-8")
    return directory, project, outside


@pytest.mark.parametrize(
    "given",
    [
        lambda nested: "missing.toml",
        lambda nested: "weft.toml",
        lambda nested: str(nested[2]),
        lambda nested: "models",
        lambda nested: "../weft.toml",
    ],
    ids=["missing", "relative-to-project", "outside", "directory", "parent"],
)
def test_a_configuration_path_git_does_not_track_is_refused(nested, given):
    from weft.versions import configuration_at

    directory, project, _ = nested
    path = given(nested)
    with pytest.raises(RefError, match=re.escape(f"the configuration file {path!r}")):
        configuration_at(project, git(directory, "rev-parse", "HEAD"), path)


def test_a_configuration_path_with_backslashes_is_read_only_where_they_separate(nested):
    from weft.versions import configuration_path

    directory, project, _ = nested
    given = "models\\pump\\weft.toml"
    if os.sep == "\\":
        assert configuration_path(project, given) == "models/pump/weft.toml"
    else:
        with pytest.raises(RefError, match="names no file git tracks"):
            configuration_path(project, given)


def test_a_configuration_file_that_is_a_symbolic_link_is_refused(nested):
    from weft.versions import configuration_path

    directory, project, outside = nested
    try:
        os.symlink(outside, directory / "weft.toml")
    except OSError:
        pytest.skip("symbolic links cannot be created here")
    with pytest.raises(RefError, match="names no file git tracks"):
        configuration_path(project, "weft.toml")


def respell(directory, name):
    """Give ``directory`` the name ``name`` as a filesystem that folds the two names finds it.

    Where the filesystem already finds ``name`` as ``directory``, the directory
    is renamed. Elsewhere a second directory ``name`` is made beside it,
    holding a hard link to each of its files, and ``directory`` is kept.
    """
    variant = directory.with_name(name)
    if variant.exists():
        directory.rename(variant)
    else:
        variant.mkdir()
        for entry in directory.iterdir():
            os.link(entry, variant / entry.name)


def assert_read_or_refused_as_tracked(directory, commit, tracked):
    """Assert that ``tracked`` is read at ``commit``, or refused naming it as git's spelling."""
    from weft.versions import configuration_at

    try:
        configured = configuration_at(directory, commit, tracked)
    except RefError as error:
        assert f"git tracks only as {tracked};" in str(error)
    else:
        assert configured is not None and configured.project_base() == BASE


def test_a_configuration_path_in_another_letter_case_is_refused(reconfigured):
    from weft.versions import configuration_at

    directory, first, _ = reconfigured
    variant = directory / "WEFT.toml"
    if not variant.exists():
        os.link(directory / CONFIGURATION_FILE, variant)
    with pytest.raises(
        RefError,
        match=re.escape("the configuration file 'WEFT.toml' is WEFT.toml from the top level"),
    ) as refused:
        configuration_at(directory, first, "WEFT.toml")
    assert "git tracks only as weft.toml;" in str(refused.value)


def test_a_directory_renamed_in_letter_case_outside_git_is_read_only_as_git_spells_it(nested):
    from weft.versions import configuration_at

    directory, project, _ = nested
    git(directory, "config", "core.ignorecase", "true")
    respell(project, "Pump")
    head = git(directory, "rev-parse", "HEAD")
    tracked = "models/pump/weft.toml"
    with pytest.raises(RefError, match=re.escape(f"git tracks only as {tracked};")):
        configuration_at(directory, head, "models/Pump/weft.toml")
    assert_read_or_refused_as_tracked(directory, head, tracked)


def test_a_directory_git_holds_in_another_unicode_normalization_is_read_only_as_git_spells_it(
    tmp_path,
):
    from weft.versions import configuration_at

    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    composed, decomposed = "caf\u00e9", "cafe\u0301"
    directory = tmp_path / "repository"
    directory.mkdir()
    git(directory, "init", "-q")
    tracked = f"{composed}/weft.toml"
    head = commit_files(directory, {tracked: project_file(BASE, [])}, "Add a composed name")
    assert list(index_modes(directory)) == [tracked]
    respell(directory / composed, decomposed)
    with pytest.raises(RefError, match=re.escape(f"git tracks only as {tracked};")):
        configuration_at(directory, head, f"{decomposed}/weft.toml")
    assert_read_or_refused_as_tracked(directory, head, tracked)


def test_an_untracked_configuration_file_is_refused(nested):
    from weft.versions import configuration_at

    directory, _, outside = nested
    (directory / CONFIGURATION_FILE).write_bytes(outside.read_bytes())
    with pytest.raises(
        RefError, match=re.escape("the configuration file 'weft.toml' names no file git tracks")
    ):
        configuration_at(directory, git(directory, "rev-parse", "HEAD"), CONFIGURATION_FILE)


def test_a_tracked_configuration_file_that_is_a_symbolic_link_is_refused(nested):
    from weft.versions import configuration_path

    directory, _, _ = nested
    try:
        os.symlink("models/pump/weft.toml", directory / CONFIGURATION_FILE)
    except OSError:
        pytest.skip("symbolic links cannot be created here")
    git(directory, "add", CONFIGURATION_FILE)
    with pytest.raises(
        RefError, match=r"'weft\.toml' is refused: weft\.toml .* not a regular file .*mode 120000"
    ):
        configuration_path(directory, CONFIGURATION_FILE)


@pytest.mark.parametrize(
    "given",
    [
        lambda directory, alias: "models/pump/weft.toml",
        lambda directory, alias: "models/other/../pump/weft.toml",
        lambda directory, alias: str(directory / "models" / "pump" / "weft.toml"),
        lambda directory, alias: str(alias / directory.name / "models" / "pump" / "weft.toml"),
    ],
    ids=["relative", "parent segment", "absolute", "absolute through an outside link"],
)
def test_a_configuration_path_through_a_symbolic_link_to_another_tracked_file_is_refused(
    nested, given
):
    from weft.versions import configuration_path

    directory, project, _ = nested
    commit_files(directory, {"models/other/weft.toml": project_file(BASE, [])}, "Add another")
    shutil.rmtree(project)
    alias = directory.parent / "alias"
    try:
        os.symlink("other", project, target_is_directory=True)
        os.symlink(directory.parent, alias, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links cannot be created here")
    with pytest.raises(RefError, match=r"passes through models/pump, a symbolic link"):
        configuration_path(directory, given(directory, alias))


def test_a_configuration_path_through_a_symbolic_link_at_the_top_level_is_refused(nested):
    from weft.versions import configuration_path

    directory, _, _ = nested
    try:
        os.symlink("models", directory / "toplink", target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links cannot be created here")
    with pytest.raises(RefError, match=r"passes through toplink, a symbolic link"):
        configuration_path(directory, "toplink/pump/weft.toml")


def test_a_configuration_path_through_a_symbolic_link_loop_outside_the_working_tree_is_refused(
    nested,
):
    from weft.versions import configuration_path

    directory, _, _ = nested
    loop = directory.parent / "loop"
    try:
        os.symlink("loop", loop, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links cannot be created here")
    with pytest.raises(RefError, match="names no file git tracks"):
        configuration_path(directory, loop / "models" / "weft.toml")


def test_a_configuration_path_through_a_symbolic_link_outside_the_working_tree_is_accepted(
    nested,
):
    from weft.versions import configuration_path

    directory, _, _ = nested
    alias = directory.parent / "alias"
    try:
        os.symlink(directory.parent, alias, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links cannot be created here")
    given = alias / directory.name / "models" / "pump" / "weft.toml"
    assert configuration_path(directory, given) == "models/pump/weft.toml"


def test_a_commit_configuration_combines_the_library_configurations(reconfigured):
    from weft.versions import configuration_at

    directory, first, _ = reconfigured
    bare = configuration_at(directory, first, CONFIGURATION_FILE)
    assert bare is not None and "WeftProfile" not in bare.library_bases
    combined = configuration_at(directory, first, CONFIGURATION_FILE, [profile.CONFIGURATION])
    assert combined is not None
    assert combined.library_base("WeftProfile") == read_configuration(
        profile.CONFIGURATION
    ).library_base("WeftProfile")
    assert combined.project_base() == OTHER_BASE


def test_the_working_tree_shapes_are_read_only_from_tracked_regular_files(reconfigured):
    from weft.versions import policy_at

    directory, _, _ = reconfigured
    configuration = Configuration(BASE, shapes=("policy/*.ttl",))
    (directory / "policy" / "untracked.ttl").write_text("not turtle <\n", encoding="utf-8")
    shapes = policy_at(directory, None, configuration)
    assert shapes is not None and len(shapes) == len(
        Graph().parse(data=NAMED_FLOW.format(base=OTHER_BASE), format="turtle")
    )
    try:
        os.symlink(directory / "pump.sysml", directory / "policy" / "link.ttl")
    except OSError:
        pytest.skip("symbolic links cannot be created here")
    git(directory, "add", "policy/link.ttl")
    with pytest.raises(
        RefError, match=r"policy/link\.ttl in the working tree .* not a regular .*mode 120000"
    ):
        policy_at(directory, None, configuration)


def test_a_tracked_shapes_file_under_a_symbolic_link_is_refused(reconfigured, tmp_path):
    from weft.versions import policy_at

    directory, _, _ = reconfigured
    moved = tmp_path / "moved-policy"
    (directory / "policy").rename(moved)
    try:
        os.symlink(moved, directory / "policy", target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links cannot be created here")
    with pytest.raises(RefError, match=r"policy/named\.ttl in the working tree .* lies under one"):
        policy_at(directory, None, Configuration(BASE, shapes=("policy/*.ttl",)))


def test_a_tracked_shapes_file_missing_from_the_working_tree_is_named_missing(reconfigured):
    from weft.versions import policy_at

    directory, _, _ = reconfigured
    (directory / "policy" / "named.ttl").unlink()
    with pytest.raises(
        RefError, match=r"policy/named\.ttl is tracked but missing from the working tree"
    ):
        policy_at(directory, None, Configuration(BASE, shapes=("policy/*.ttl",)))


def test_a_source_at_a_commit_missing_from_the_clone_names_its_setting(reconfigured):
    from weft.sources import read_source

    directory, _, _ = reconfigured
    missing = "1" * 40
    source = ConfiguredSource("inventory", "test-inventory", "tests-a.csv", "v1", missing, None)
    with pytest.raises(RefError, match=rf'^source\."inventory"\.at names {missing}, which is not'):
        read_source(directory, source, None, Configuration(BASE))


def test_the_sources_of_each_ref_come_from_the_configuration_it_is_derived_with():
    main_source, v1_source = configured("tests", "main"), configured("tests-v1", "v1")
    own = Configuration(BASE, sources=(configured("tests-v1", "refs/tags/v1"), main_source))
    versions = [
        synthetic_version("branch", "main", "a", current=True),
        synthetic_version("tag", "v1", "b", configuration=own)._replace(
            configured_at="b" * 40, working_tree=None
        ),
    ]
    configuration = synthetic_configuration(versions, [main_source, v1_source])
    versions[0] = versions[0]._replace(configuration=configuration)
    found = [
        (source, version and version.ref.name)
        for source, version in configured_sources(configuration, versions)
    ]
    assert found == [
        (main_source, "main"),
        (configured("tests-v1", "refs/tags/v1"), "v1"),
    ]


@pytest.mark.parametrize(
    "index, own, message",
    [
        (
            [configured("tests", "v2")],
            [],
            r"source\.\"tests\"\.ref names 'v2', which is not a recorded ref",
        ),
        (
            [configured("tests", "main")],
            [configured("tests", "v1")],
            "source 'tests' is named for refs/tags/v1 and for refs/heads/main",
        ),
        (
            [configured("results")],
            [ConfiguredSource("results", "test-inventory", "r.csv", "v1")],
            "source 'results' is named for refs/tags/v1 and for no ref",
        ),
    ],
    ids=["unrecorded", "two refs", "unpaired"],
)
def test_sources_that_do_not_name_one_holon_each_are_refused(index, own, message):
    versions = [
        synthetic_version("branch", "main", "a", current=True),
        synthetic_version("tag", "v1", "b", configuration=Configuration(BASE, sources=tuple(own))),
    ]
    configuration = synthetic_configuration(versions, index)
    versions[0] = versions[0]._replace(configuration=configuration)
    with pytest.raises(ConfigurationError, match=message):
        configured_sources(configuration, versions)


def test_a_source_naming_a_recorded_branch_and_tag_by_their_short_name_is_refused():
    versions = [
        synthetic_version("branch", "v1", "a", current=True),
        synthetic_version("tag", "v1", "b"),
    ]
    configuration, versions = configured_project(versions, [configured("tests", "v1")])
    with pytest.raises(ConfigurationError, match="names refs/heads/v1 and refs/tags/v1"):
        configured_sources(configuration, versions)
    full = configured("tests", "refs/tags/v1")
    configuration, versions = configured_project(versions, [full])
    assert [(s, v and v.ref.full_name) for s, v in configured_sources(configuration, versions)] == [
        (full, "refs/tags/v1")
    ]
