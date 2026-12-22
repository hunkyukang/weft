"""The intents Weft ships and the runner that runs them (decision 0010, Intents)."""

import re
import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from holonic import SealedPortalError
from rdflib import OWL, RDF, RDFS, BNode, Graph, Literal, Namespace, URIRef

from weft import intent
from weft.configuration import (
    Configuration,
    ConfigurationError,
    ConfiguredIntent,
    ConfiguredSource,
    RecordedRef,
    parse_configuration,
)
from weft.holons import Source, Version, build_holons, model_holon, source_holon, template
from weft.intent import (
    DEFINITION_KEYS,
    INTENTS,
    PROJECT_DEFINITION_KEYS,
    QUERIES,
    SH,
    VS,
    IntentError,
    PropertyPath,
    Step,
    comment_lines,
    constructed,
    contract_version,
    fragment,
    intent_directories,
    outside_reads,
    read_intent,
    read_query,
    read_shapes,
    reads_contract,
    refuse_shared_names,
    shape_graph,
    shipped_definitions,
    shipped_intents,
    unproduced,
)
from weft.projection import Projection
from weft.runner import Denial, findings, run_intent
from weft.test._checkout import ROOT, needs_checkout
from weft.test._fprime import (
    DROP_COUNT_CHANNELS,
    PARENT_INVENTORY,
    SVC_COMQUEUE_013,
    inventory_tests,
)
from weft.vocabulary import CONTRACT_VERSION, DICTIONARY, MODEL, OSLC_QM, PROJECTION, TEST

PROV = Namespace("http://www.w3.org/ns/prov#")
CGA = Namespace("urn:holonic:ontology:")
BASE = "https://example.org/pump/"
TASK = "verification-task"
AGENT = "agent-1"
REQUIREMENT = URIRef(f"{BASE}requirement/P-1")
COMPONENT = URIRef(f"{BASE}element/pump")
CLAIM = URIRef(f"{BASE}satisfy/P-1")
ENTRY = URIRef(f"{BASE}dictionary/pump.flow")
TESTED = URIRef(f"{BASE}test/flow")
TAGGED = URIRef(f"{BASE}test/pressure")
CASE = URIRef(f"{BASE}element/pump-tests")
OTHER = URIRef(f"{BASE}element/valve")
OTHER_CASE = URIRef(f"{BASE}element/valve-tests")
SVC_COMCCSDS_003 = "https://example.org/weft/fprime-comccsds/requirement/SVC-COMCCSDS-003"
MAIN = RecordedRef("branch", "main", None, True)
V1 = RecordedRef("tag", "v1", "b" * 40)
DICTIONARY_SOURCE = ConfiguredSource("dictionary", "dictionary", "dictionary.csv", "main")
TESTS_SOURCE = ConfiguredSource("tests", "test-inventory", "tests.csv", "main")


def projection():
    graph, report = Graph(), Graph()
    graph.add((REQUIREMENT, RDF.type, PROJECTION.Requirement))
    graph.add((REQUIREMENT, PROJECTION.shortName, Literal("P-1")))
    graph.add((CLAIM, RDF.type, PROJECTION.SatisfyClaim))
    graph.add((CLAIM, PROJECTION.requirement, REQUIREMENT))
    graph.add((CLAIM, PROJECTION.satisfiedBy, COMPONENT))
    graph.add((COMPONENT, RDF.type, PROJECTION.Component))
    graph.add((COMPONENT, PROJECTION.shortName, Literal("pump")))
    report.add((REQUIREMENT, PROJECTION.verificationMethod, PROJECTION.test))
    report.add((CASE, PROJECTION.caseSubject, COMPONENT))
    report.add((CASE, OSLC_QM.usesTestScript, TESTED))
    return Projection(graph, report, [])


def dictionary():
    graph = Graph()
    graph.add((ENTRY, RDF.type, DICTIONARY.TelemetryChannel))
    graph.add((ENTRY, DICTIONARY.name, Literal("pump.flow")))
    graph.add((ENTRY, DICTIONARY.definedBy, COMPONENT))
    return graph


def inventory():
    graph = Graph()
    graph.add((TESTED, RDF.type, TEST.Test))
    graph.add((TESTED, TEST.name, Literal("flow")))
    graph.add((TAGGED, RDF.type, TEST.Test))
    graph.add((TAGGED, TEST.name, Literal("pressure")))
    graph.add((TAGGED, TEST.taggedWith, REQUIREMENT))
    return graph


def pump_project(closed=(), intents=(TASK,)):
    """A project offering ``intents``, whose ``main`` holds a requirement its component
    satisfies and a verification case of the component that uses one test, with a
    dictionary and a test inventory paired with ``main``, and an empty tag ``v1``. The
    inventory holds that test and another tagged with the requirement."""
    configuration = Configuration(
        BASE,
        repository="https://example.org/pump.git",
        refs=(MAIN, V1),
        sources=(DICTIONARY_SOURCE, TESTS_SOURCE),
        intents=tuple(ConfiguredIntent(name, tuple(closed)) for name in intents),
    )
    empty = Projection(Graph(), Graph(), [])
    versions = [
        Version(MAIN, "a" * 40, Graph(), projection(), configuration, "a" * 40),
        Version(V1, "b" * 40, Graph(), empty, configuration, "b" * 40),
    ]
    sources = [
        Source(DICTIONARY_SOURCE, dictionary(), "c" * 40, MAIN),
        Source(TESTS_SOURCE, inventory(), "d" * 40, MAIN),
    ]
    return configuration, build_holons(configuration, versions, sources)


def registry(dataset):
    return dataset.backend.get_graph(dataset.registry_iri)


def described(dataset):
    """The registry's triples, without holonic's inventory of the registry itself."""
    return {
        triple
        for triple in registry(dataset)
        if not str(triple[0]).startswith(dataset.registry_iri)
    }


REFRESHED = (CGA.tripleCount, CGA.lastModified, CGA.refreshedAt)


def refreshed(registry_iri, triple):
    """Whether holonic's refresh of the registry rewrites ``triple``: its inventory
    records and the registry's own counts and timestamps."""
    subject, predicate, _ = triple
    return str(subject).startswith(f"{registry_iri}/inventory/") or (
        str(subject) == registry_iri and predicate in REFRESHED
    )


def store(dataset):
    """Every named graph's triples, by graph, without the triples holonic's refresh of
    the registry rewrites."""
    graphs = {}
    for name in dataset.backend.list_named_graphs():
        triples = set(dataset.backend.get_graph(name))
        if name == dataset.registry_iri:
            triples = {triple for triple in triples if not refreshed(name, triple)}
        graphs[name] = triples
    return graphs


def holons_of(dataset):
    return {holon.iri for holon in dataset.list_holons()}


def associated(record, agent):
    """The activities of ``record`` associated with ``agent``, directly or through a
    qualified association."""
    query = """
        SELECT ?activity WHERE {
          ?activity a prov:Activity .
          { ?activity prov:wasAssociatedWith ?agent }
          UNION { ?activity prov:qualifiedAssociation/prov:agent ?agent }
        }"""
    return {
        row.activity
        for row in record.query(query, initNs={"prov": PROV}, initBindings={"agent": agent})
    }


def test_a_runs_provenance_names_its_agent_and_the_commit_the_ref_resolved_to():
    configuration, dataset = pump_project()
    run = run_intent(dataset, configuration, read_intent(TASK), "main", str(REQUIREMENT), AGENT)
    assert run.agent == f"{BASE}agent/{AGENT}"
    assert run.commit == "a" * 40
    agent = URIRef(run.agent)
    assert len(associated(run.provenance, agent)) == 4
    version = URIRef(f"{BASE}holon/branch/main")
    assert run.provenance.value(version, MODEL.commit) == Literal(run.commit)
    assert run.provenance.value(version, MODEL.refName) == Literal("refs/heads/main")
    plans = set(run.provenance.objects(None, PROV.hadPlan))
    assert plans == {
        URIRef(template(BASE, TASK, kind, name))
        for kind, name in (("branch", "main"), ("source", "dictionary"), ("source", "tests"))
    }
    assert run.provenance.value(URIRef(source_holon(BASE, "tests")), MODEL.sourceCommit) == (
        Literal("d" * 40)
    )


def test_a_completed_run_leaves_no_working_holon_and_the_same_portals_and_templates():
    configuration, dataset = pump_project()
    before = described(dataset)
    holons, portals = holons_of(dataset), dataset.list_portals()
    templates = dataset.find_portal_templates()
    definition = read_intent(TASK)
    shapes = len(definition.shapes)
    run = run_intent(dataset, configuration, definition, "main", str(REQUIREMENT), AGENT)
    assert run.content is not None
    assert holons_of(dataset) == holons
    assert dataset.list_portals() == portals
    assert dataset.find_portal_templates() == templates
    assert described(dataset) == before
    assert len(definition.shapes) == shapes
    assert (definition.focus, SH.targetNode, None) not in definition.shapes


def test_a_conforming_run_returns_what_the_shape_reaches_from_the_focus():
    configuration, dataset = pump_project()
    run = run_intent(dataset, configuration, read_intent(TASK), "main", str(REQUIREMENT), AGENT)
    assert run.report is not None and run.report.conforms
    assert run.findings == []
    assert run.content is not None
    assert (ENTRY, DICTIONARY.definedBy, COMPONENT) in run.content
    assert (CASE, PROJECTION.caseSubject, COMPONENT) in run.content
    assert (CASE, OSLC_QM.usesTestScript, TESTED) in run.content
    assert (TESTED, TEST.name, Literal("flow")) in run.content
    assert (TAGGED, None, None) not in run.content
    assert (None, TEST.taggedWith, None) not in run.content
    assert (REQUIREMENT, PROJECTION.verificationMethod, PROJECTION.test) in run.content


def test_a_run_with_a_violation_returns_no_content_and_names_each_missing_path():
    configuration, dataset = pump_project()
    before = store(dataset)
    run = run_intent(dataset, configuration, read_intent(TASK), "v1", str(REQUIREMENT), AGENT)
    assert run.content is None
    assert run.commit == "b" * 40
    violated = {finding.path for finding in run.findings if finding.severity == "Violation"}
    assert f"<{RDF.type}>" in violated
    assert f"^<{PROJECTION.requirement}>/<{PROJECTION.satisfiedBy}>/^<{DICTIONARY.definedBy}>" in (
        violated
    )
    assert {finding.focus for finding in run.findings} == {str(REQUIREMENT)}
    assert store(dataset) == before


def test_a_closed_input_ends_the_run_with_a_denial_and_no_content():
    configuration, dataset = pump_project(closed=("dictionary",))
    before = store(dataset)
    run = run_intent(dataset, configuration, read_intent(TASK), "main", str(REQUIREMENT), AGENT)
    assert run.denial == Denial(
        template(BASE, TASK, "source", "dictionary"), source_holon(BASE, "dictionary")
    )
    assert run.content is None
    assert run.report is None
    assert store(dataset) == before


def test_a_run_stops_at_the_first_closed_input_and_traverses_no_other():
    configuration, dataset = pump_project(closed=("dictionary", "tests"))
    run = run_intent(dataset, configuration, read_intent(TASK), "main", str(REQUIREMENT), AGENT)
    assert run.denial is not None
    assert run.denial.template == template(BASE, TASK, "source", "dictionary")
    configuration, dataset = pump_project(closed=("dictionary",))
    run = run_intent(dataset, configuration, read_intent(TASK), "main", str(REQUIREMENT), AGENT)
    assert set(run.provenance.objects(None, PROV.hadPlan)) == {
        URIRef(template(BASE, TASK, "branch", "main"))
    }


def test_a_template_sealed_by_its_type_is_raised_not_reported_as_a_closed_input():
    configuration, dataset = pump_project()
    sealed = URIRef(template(BASE, TASK, "source", "dictionary"))
    boundary = f"{model_holon(BASE)}/boundary"
    dataset.backend.update(
        f"INSERT DATA {{ GRAPH <{boundary}> {{ <{sealed}> a <{CGA.SealedPortal}> }} }}"
    )
    before = store(dataset)
    with pytest.raises(SealedPortalError) as refused:
        run_intent(dataset, configuration, read_intent(TASK), "main", str(REQUIREMENT), AGENT)
    assert not refused.value.declared_not_traversable
    assert store(dataset) == before


def failing_on(calls):
    """A replacement that raises on its ``calls``-th call and delegates the others."""

    def replace(method):
        count = 0

        def wrapper(*arguments, **keywords):
            nonlocal count
            count += 1
            if count == calls:
                raise RuntimeError("injected")
            return method(*arguments, **keywords)

        return wrapper

    return replace


@pytest.mark.parametrize(
    ("method", "calls"),
    [
        ("add_holon", 2),
        ("traverse_template", 1),
        ("traverse_template", 2),
        ("validate_membrane", 1),
        ("record_validation", 1),
    ],
)
def test_a_run_that_raises_leaves_the_store_as_it_was(monkeypatch, method, calls):
    configuration, dataset = pump_project()
    before = store(dataset)
    monkeypatch.setattr(dataset, method, failing_on(calls)(getattr(dataset, method)))
    with pytest.raises(RuntimeError, match="injected"):
        run_intent(dataset, configuration, read_intent(TASK), "main", str(REQUIREMENT), AGENT)
    assert store(dataset) == before


@pytest.mark.parametrize(
    ("ref", "message"),
    [("feature", "names 0 recorded refs"), ("refs/tags/v2", "names 0 recorded refs")],
)
def test_a_run_on_a_ref_the_project_does_not_record_is_refused(ref, message):
    configuration, dataset = pump_project()
    with pytest.raises(ValueError, match=message):
        run_intent(dataset, configuration, read_intent(TASK), ref, str(REQUIREMENT), AGENT)


def test_a_run_of_an_intent_the_model_does_not_offer_is_refused():
    configuration, dataset = pump_project(intents=())
    with pytest.raises(ValueError, match="does not offer the intent 'verification-task'"):
        run_intent(dataset, configuration, read_intent(TASK), "main", str(REQUIREMENT), AGENT)


@pytest.fixture(scope="module")
def fprime_task(fprime_holons):
    configuration, _, dataset, _ = fprime_holons
    return run_intent(
        dataset, configuration, read_intent(TASK), "fprime-capture", SVC_COMQUEUE_013, AGENT
    )


def test_the_verification_task_for_svc_comqueue_013_conforms_and_holds_the_drop_counts(
    fprime_task,
):
    assert fprime_task.report is not None and fprime_task.report.conforms
    assert fprime_task.findings == []
    assert fprime_task.content is not None
    channels = {
        str(fprime_task.content.value(entry, DICTIONARY.name))
        for entry in fprime_task.content.subjects(RDF.type, DICTIONARY.TelemetryChannel)
    }
    assert DROP_COUNT_CHANNELS <= channels
    assert (URIRef(SVC_COMQUEUE_013), PROJECTION.verificationMethod, PROJECTION.test) in (
        fprime_task.content
    )


def test_the_verification_task_without_the_dictionary_names_the_missing_property(fprime_inputs):
    configuration, versions, sources = fprime_inputs
    dataset = build_holons(configuration, versions, sources)
    dataset.remove_holon(source_holon(configuration.project_base(), "dictionary-fa2fe56"))
    run = run_intent(
        dataset, configuration, read_intent(TASK), "fprime-capture", SVC_COMQUEUE_013, AGENT
    )
    assert run.content is None
    (violation,) = [finding for finding in run.findings if finding.severity == "Violation"]
    assert violation.path is not None and violation.path.endswith(f"^<{DICTIONARY.definedBy}>")
    assert violation.message == "The satisfying component defines no dictionary entry."


def test_the_verification_task_for_svc_comqueue_013_holds_comqueues_existing_tests(fprime_task):
    content = fprime_task.content
    assert content is not None
    (case,) = set(content.subjects(PROJECTION.caseSubject, None))
    tests = set(content.objects(case, OSLC_QM.usesTestScript))
    assert len(tests) == 26
    assert {str(content.value(test, TEST.name)) for test in tests} == inventory_tests(
        PARENT_INVENTORY
    )


def test_the_verification_task_for_a_component_with_no_verification_case_holds_no_test(
    fprime_holons,
):
    configuration, _, dataset, _ = fprime_holons
    run = run_intent(
        dataset, configuration, read_intent(TASK), "fprime-capture", SVC_COMCCSDS_003, AGENT
    )
    assert run.report is not None and run.report.conforms
    assert run.content is not None
    assert (None, DICTIONARY.definedBy, None) in run.content
    for predicate in (PROJECTION.caseSubject, OSLC_QM.usesTestScript, TEST.name):
        assert (None, predicate, None) not in run.content


FIXTURE_RUNS = {
    TASK: (
        test_the_verification_task_for_svc_comqueue_013_conforms_and_holds_the_drop_counts,
        test_the_verification_task_for_svc_comqueue_013_holds_comqueues_existing_tests,
        test_the_verification_task_for_a_component_with_no_verification_case_holds_no_test,
        test_the_verification_task_without_the_dictionary_names_the_missing_property,
    ),
}


def test_every_intent_weft_ships_has_a_fixture_run_on_a_model_in_this_repository():
    assert set(shipped_intents()) == set(FIXTURE_RUNS)
    assert all(run.__name__ in globals() for runs in FIXTURE_RUNS.values() for run in runs)


def test_every_property_an_intent_requires_at_violation_severity_is_one_its_queries_produce():
    for definition in shipped_definitions().values():
        assert unproduced(definition) == [], definition.name


def copied_intent(tmp_path, change=None, shapes=None):
    directory = tmp_path / TASK
    shutil.copytree(INTENTS / TASK, directory)
    if change is not None:
        path = directory / "intent.toml"
        path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")
    if shapes is not None:
        path = directory / "shape.ttl"
        text = path.read_text(encoding="utf-8")
        edited = shapes(text) if callable(shapes) else text + shapes
        assert edited != text
        path.write_text(edited, encoding="utf-8")
    return directory


PREFIXES = (
    "@prefix sh: <http://www.w3.org/ns/shacl#> .\n"
    "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix proj: <https://example.org/weft/projection-vocab#> .\n"
    "@prefix task: <https://example.org/weft/intent/verification-task#> .\n"
)


TASK_GRAPH = URIRef(shape_graph(TASK))
TASK_SHAPES = Namespace(f"{TASK_GRAPH}#")


@pytest.mark.parametrize(
    ("shapes", "missing"),
    [
        (
            "task:RequirementTypeShape sh:hasValue proj:Nope .\n",
            [("RequirementTypeShape", PROJECTION.Nope)],
        ),
        (
            "task:RequirementShape sh:property task:ExtraShape .\n"
            "task:ExtraShape a sh:PropertyShape ; sh:path proj:owner ; sh:minCount 1 .\n",
            [("ExtraShape", PROJECTION.owner)],
        ),
        (
            "task:RequirementShape sh:property task:ExtraShape .\n"
            "task:ExtraShape a sh:PropertyShape ; sh:path proj:owner ; sh:minCount 1 ;\n"
            "    sh:severity sh:Violation .\n",
            [("ExtraShape", PROJECTION.owner)],
        ),
        (
            "task:RequirementShape sh:property task:ExtraShape .\n"
            "task:ExtraShape a sh:PropertyShape ; sh:path proj:owner ; sh:minCount 1 ;\n"
            "    sh:severity sh:Warning .\n",
            [],
        ),
        (
            "task:RequirementTextShape sh:hasValue proj:Requirement .\n",
            [("RequirementTextShape", PROJECTION.Requirement)],
        ),
    ],
)
def test_a_required_term_no_query_constructs_is_reported(tmp_path, shapes, missing):
    definition = read_intent(TASK, copied_intent(tmp_path, None, PREFIXES + shapes))
    assert unproduced(definition) == [(TASK_SHAPES[shape], term) for shape, term in missing]


EXTRA = TASK_SHAPES.ExtraShape


def extra_shape(statements):
    """Shapes that add ``ExtraShape``, a property shape of the focus shape, with
    ``statements``."""
    return (
        PREFIXES
        + "task:RequirementShape sh:property task:ExtraShape .\n"
        + f"task:ExtraShape a sh:PropertyShape ; {statements} .\n"
    )


@pytest.mark.parametrize(
    ("path", "template", "produced"),
    [
        ("proj:a", "?s proj:a proj:Pump", True),
        ("proj:a", "proj:Pump proj:a ?o", False),
        ("proj:a", "?s proj:a ?o ; proj:b proj:Pump", False),
        ("proj:a", "?s proj:a ?o ; ?p proj:Pump", False),
        ("[ sh:inversePath proj:a ]", "proj:Pump proj:a ?o", True),
        ("[ sh:inversePath proj:a ]", "?s proj:a proj:Pump", False),
        ("( proj:b proj:a )", "?s proj:b ?o . ?o proj:a proj:Pump", True),
        ("( proj:b proj:a )", "?s proj:b proj:Pump . ?s proj:a ?o", False),
    ],
)
def test_a_value_is_produced_only_at_the_far_end_of_the_paths_last_step(
    tmp_path, path, template, produced
):
    shape = extra_shape(f"sh:path {path} ; sh:hasValue proj:Pump")
    definition = read_intent(TASK, copied_intent(tmp_path, None, shape))
    prefix = f"PREFIX proj: <{PROJECTION}>\n"
    query = f"{prefix}CONSTRUCT {{ {template} }} WHERE {{ ?s ?p ?o }}"
    definition = definition._replace(
        version_query=query, paths={EXTRA: definition.paths[EXTRA]}, source_queries={}
    )
    assert unproduced(definition) == ([] if produced else [(EXTRA, PROJECTION.Pump)])


def test_a_template_triple_with_a_variable_predicate_states_no_predicate():
    definition = read_intent(TASK)
    text = TASK_SHAPES.RequirementTextShape
    required = definition._replace(
        version_query="CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        source_queries={},
        paths={TASK_SHAPES.Added: definition.paths[text]},
    )
    assert unproduced(required) == [(TASK_SHAPES.Added, PROJECTION.text)]


def test_the_short_construct_form_states_the_triples_of_its_pattern():
    query = f"PREFIX proj: <{PROJECTION}>\nCONSTRUCT WHERE {{ ?s proj:text ?o }}"
    assert [predicate for _, predicate, _ in constructed(query)] == [PROJECTION.text]


def test_the_satisfy_claim_query_exists_once_and_every_intent_reads_its_queries_from_one_place():
    claims = [
        path.name
        for path in sorted(QUERIES.glob("*.rq"))
        if any(
            (predicate, value) == (RDF.type, PROJECTION.SatisfyClaim)
            for _, predicate, value in constructed(path.read_text(encoding="utf-8"))
        )
    ]
    assert claims == ["requirement.rq"]
    used = {
        file
        for definition in shipped_definitions().values()
        for file in definition.query_files.values()
    }
    assert used <= {path.name for path in QUERIES.glob("*.rq")}


def test_the_verification_task_constructs_no_test_tag():
    definition = read_intent(TASK)
    for query in (definition.version_query, *definition.source_queries.values()):
        assert TEST.taggedWith not in {predicate for _, predicate, _ in constructed(query)}
    read = inventory().query(definition.source_queries["test-inventory"]).graph
    assert (TAGGED, TEST.name, Literal("pressure")) in read
    assert (None, TEST.taggedWith, None) not in read


def test_the_requirement_query_constructs_only_the_cases_of_a_satisfying_element():
    version = Graph()
    pump = projection()
    for triple in (*pump.graph, *pump.report):
        version.add(triple)
    version.add((OTHER_CASE, PROJECTION.caseSubject, OTHER))
    version.add((OTHER_CASE, OSLC_QM.usesTestScript, TAGGED))
    read = version.query(read_intent(TASK).version_query).graph
    assert read is not None
    assert (CASE, PROJECTION.caseSubject, COMPONENT) in read
    assert (CASE, OSLC_QM.usesTestScript, TESTED) in read
    assert (OTHER_CASE, None, None) not in read


def test_a_comment_or_a_hash_outside_a_declarations_iri_is_reported():
    query = "\n".join(
        [
            "PREFIX d: <https://x/v#>",
            "base <https://x/b#>",
            "PREFIX e: <https://x/e#> # trailing",
            "PREFIX #note: <https://ignored>",
            "CONSTRUCT {  # note",
            '?s d:p "#a" }',
            "WHERE { ?s <p> ?o FILTER(?o<1)#note>",
            "}",
        ]
    )
    assert comment_lines(query) == [
        "PREFIX e: <https://x/e#> # trailing",
        "PREFIX #note: <https://ignored>",
        "CONSTRUCT {  # note",
        '?s d:p "#a" }',
        "WHERE { ?s <p> ?o FILTER(?o<1)#note>",
    ]


def test_the_queries_emitted_as_template_triples_hold_no_comment():
    for path in QUERIES.glob("*.rq"):
        assert comment_lines(path.read_text(encoding="utf-8")) == [], path.name


def test_a_query_file_with_a_comment_is_refused(tmp_path, monkeypatch):
    queries = tmp_path / "queries"
    shutil.copytree(QUERIES, queries)
    path = queries / "dictionary.rq"
    path.write_text(
        path.read_text(encoding="utf-8").replace("CONSTRUCT {", "CONSTRUCT {  # note"),
        encoding="utf-8",
    )
    monkeypatch.setattr(intent, "QUERIES", queries)
    with pytest.raises(
        IntentError, match=r"dictionary\.rq, which holds a # outside the IRI of a PREFIX"
    ):
        read_intent(TASK)


def test_an_intents_shapes_are_minted_under_its_shape_graph():
    for name, definition in shipped_definitions().items():
        minted = {
            str(subject)
            for subject in definition.shapes.subjects()
            if isinstance(subject, URIRef) and subject != URIRef(shape_graph(name))
        }
        assert minted
        assert all(subject.startswith(f"{shape_graph(name)}#") for subject in minted)
        assert definition.iri == f"https://example.org/weft/intent/{name}"


REFUSED = "which the intent shape grammar does not allow"
BLANK = r"_:\S+"
FOCUS = TASK_SHAPES.RequirementShape
TEXT = TASK_SHAPES.RequirementTextShape


def refused(*terms):
    """The message that refuses a triple whose leading terms are ``terms``, each a term or
    :data:`BLANK`."""
    stated = " ".join(BLANK if term == BLANK else re.escape(term.n3()) for term in terms)
    return f"holds {stated}[ ,].*{REFUSED}"


def claim_type_cells(extra):
    """An edit that states ``ClaimTypeShape``'s path with named list cells, the first
    holding ``extra``."""
    return lambda text: text.replace(
        "sh:path ( [ sh:inversePath proj:requirement ] rdf:type ) .",
        "sh:path _:c1 .\n"
        f"_:c1 rdf:first [ sh:inversePath proj:requirement ] ; rdf:rest _:c2{extra} .\n"
        "_:c2 rdf:first rdf:type ; rdf:rest rdf:nil .",
    )


def replaced(old, new):
    """An edit that replaces ``old`` with ``new`` in the shape graph's text."""
    return lambda text: text.replace(old, new)


CELL = f"holds {BLANK} .*{REFUSED}: a path list cell holds no"


@pytest.mark.parametrize(
    ("change", "shapes", "message"),
    [
        (lambda text: 'kind = "x"\n' + text, None, r"unknown keys \['kind'\]"),
        (
            lambda text: f'contract = "{CONTRACT_VERSION}"\n{text}',
            None,
            r"intent\.toml: unknown keys \['contract'\]",
        ),
        (
            lambda text: text.replace('"requirement.rq"', '"absent.rq"'),
            None,
            r"intent\.toml: version names no file",
        ),
        (lambda text: text.replace('"requirement.rq"', '"../x.rq"'), None, "names no file"),
        (
            lambda text: text.replace('"requirement.rq"', '"../queries/requirement.rq"'),
            None,
            "names no file",
        ),
        (lambda text: text.replace("dictionary =", "jira ="), None, r"sources\.jira is not"),
        (lambda text: text.replace("RequirementShape", "Absent"), None, "not a node shape"),
        (lambda text: text.replace('label = "', 'label = "" #'), None, "label must be"),
        (lambda text: text + "[", None, r"intent\.toml: "),
        (
            None,
            PREFIXES + "task:RequirementShape sh:targetClass task:X .\n",
            refused(FOCUS, SH.targetClass),
        ),
        (
            None,
            PREFIXES
            + "task:OtherShape a sh:NodeShape ; sh:targetClass proj:Component ;\n"
            + "    sh:property [ sh:path proj:owner ; sh:minCount 1 ] .\n",
            refused(TASK_SHAPES.OtherShape),
        ),
        (
            None,
            PREFIXES + "task:RequirementShape a rdfs:Class .\n",
            refused(FOCUS, RDF.type, RDFS.Class),
        ),
        (
            None,
            PREFIXES + "task:RequirementShape a owl:Class .\n",
            refused(FOCUS, RDF.type, OWL.Class),
        ),
        (
            None,
            PREFIXES
            + "proj:Component a rdfs:Class ;\n"
            + "    sh:property [ sh:path proj:qualifiedName ; sh:minCount 1 ] .\n",
            refused(PROJECTION.Component),
        ),
        (
            None,
            PREFIXES
            + "task:Kind rdfs:subClassOf task:Base . task:Base rdfs:subClassOf rdfs:Class .\n"
            + "task:RequirementShape a task:Kind .\n",
            refused(FOCUS, RDF.type, TASK_SHAPES.Kind),
        ),
        (
            None,
            PREFIXES + 'task:RequirementShape sh:sparql [ sh:select "SELECT $this {}" ] .\n',
            refused(FOCUS, SH.sparql),
        ),
        (
            None,
            extra_shape('sh:path proj:shortName ; sh:sparql [ sh:select "SELECT $this {}" ]'),
            refused(EXTRA, SH.sparql),
        ),
        (None, extra_shape("sh:path proj:shortName ; sh:node task:X"), refused(EXTRA, SH.node)),
        (
            None,
            extra_shape("sh:path [ sh:alternativePath ( proj:a proj:b ) ]"),
            refused(BLANK, SH.alternativePath),
        ),
        (
            None,
            extra_shape('sh:path ( proj:shortName "x" )'),
            refused(BLANK, RDF.first, Literal("x")),
        ),
        (
            None,
            PREFIXES
            + "task:RequirementShape sh:node task:X .\n"
            + 'task:X sh:property [ sh:path proj:shortName ; sh:pattern "^Q" ] .\n',
            refused(FOCUS, SH.node),
        ),
        (
            None,
            PREFIXES
            + "task:RequirementShape sh:or ( [ sh:path proj:shortName ; sh:minCount 2 ]\n"
            + "    [ sh:path proj:verificationMethod ; sh:minCount 2 ] ) .\n",
            refused(FOCUS, SH["or"]),
        ),
        (
            None,
            PREFIXES
            + "task:RequirementShape sh:not [ sh:path proj:shortName ; sh:minCount 1 ] .\n",
            refused(FOCUS, SH["not"]),
        ),
        (
            None,
            PREFIXES
            + "task:RequiresOwner a sh:ConstraintComponent ;\n"
            + "    sh:parameter [ sh:path task:requiresOwner ] ;\n"
            + "    sh:validator [ a sh:SPARQLAskValidator ;\n"
            + '        sh:ask "ASK { $this proj:owner ?o }" ] .\n'
            + "task:RequirementShape task:requiresOwner true .\n",
            refused(FOCUS, TASK_SHAPES.requiresOwner),
        ),
        (
            None,
            extra_shape("sh:path proj:shortName ; task:owned true")
            + "task:Owned a sh:ConstraintComponent ;\n"
            + "    sh:parameter [ sh:path task:owned ] ;\n"
            + "    sh:propertyValidator [ a sh:SPARQLSelectValidator ;\n"
            + '        sh:select "SELECT $this WHERE { $this proj:owner ?o }" ] .\n',
            refused(EXTRA, TASK_SHAPES.owned),
        ),
        (
            None,
            extra_shape("sh:path proj:shortName ; task:owned true"),
            refused(EXTRA, TASK_SHAPES.owned),
        ),
        (
            None,
            claim_type_cells(
                " ; sh:targetClass proj:Component ; sh:path proj:owner ; sh:minCount 1"
            ),
            CELL,
        ),
        (
            None,
            claim_type_cells(
                " ; a sh:NodeShape ; sh:targetNode <https://example.org/pump/requirement/P-1> ;"
                " sh:class proj:Nope"
            ),
            CELL,
        ),
        (
            None,
            claim_type_cells(" ; sh:targetClass proj:Component ; sh:node task:RequirementShape"),
            CELL,
        ),
        (
            None,
            claim_type_cells(
                " ; sh:targetClass proj:Component ; sh:path proj:owner ; sh:maxCount 0 ;"
                " sh:severity sh:Warning"
            ),
            CELL,
        ),
        (None, claim_type_cells(" ; rdf:first proj:other"), f"holds {BLANK} .*at most 1"),
        (
            None,
            replaced(
                "sh:path ( [ sh:inversePath proj:requirement ] rdf:type ) .",
                "sh:path _:c1 .\n_:c1 rdf:first proj:a ; rdf:rest _:c2 .\n"
                "_:c2 rdf:first proj:b ; rdf:rest _:c1 .",
            ),
            f"reaches {BLANK} twice",
        ),
        (None, replaced("sh:path proj:text .", "sh:path ( proj:text ) ."), "as a list of one step"),
        (
            None,
            replaced(
                "sh:path [ sh:inversePath proj:requirement ] ;",
                "sh:path [ sh:inversePath proj:requirement , proj:text ] ;",
            ),
            f"holds {BLANK} .*at most 1",
        ),
        (
            None,
            replaced(
                "sh:path [ sh:inversePath proj:requirement ] ;",
                "sh:path [ sh:inversePath proj:requirement ; sh:targetClass proj:Component ] ;",
            ),
            refused(BLANK, SH.targetClass),
        ),
        (
            None,
            PREFIXES
            + "task:RequirementShape sh:property [ sh:path proj:owner ; sh:minCount 1 ] .\n",
            refused(FOCUS, SH.property, BLANK),
        ),
        (
            None,
            PREFIXES
            + "task:RequirementShape sh:property proj:Owner .\n"
            + "proj:Owner a sh:PropertyShape ; sh:path proj:owner .\n",
            refused(FOCUS, SH.property, PROJECTION.Owner),
        ),
        (
            None,
            PREFIXES + f"task:RequirementShape sh:property {TASK_GRAPH.n3()} .\n",
            refused(FOCUS, SH.property, TASK_GRAPH),
        ),
        (
            None,
            PREFIXES + "task:RequirementShape sh:property task:RequirementShape .\n",
            refused(FOCUS, SH.property, FOCUS),
        ),
        (
            None,
            PREFIXES + f"{TASK_GRAPH.n3()} sh:severity sh:Info .\n",
            refused(TASK_GRAPH, SH.severity),
        ),
        (
            None,
            PREFIXES + "task:RequirementTextShape sh:severity task:Custom .\n",
            refused(TEXT, SH.severity, TASK_SHAPES.Custom),
        ),
        (
            None,
            PREFIXES + 'task:RequirementTextShape sh:severity "Info" .\n',
            refused(TEXT, SH.severity, Literal("Info")),
        ),
        (
            None,
            PREFIXES + "task:RequirementTextShape sh:path proj:other .\n",
            refused(TEXT, SH.path) + ": a property shape holds at most 1",
        ),
        (
            None,
            PREFIXES + 'task:RequirementTextShape sh:minCount "1" .\n',
            refused(TEXT, SH.minCount),
        ),
        (
            None,
            PREFIXES + "task:RequirementTextShape sh:minCount 1.5 .\n",
            refused(TEXT, SH.minCount),
        ),
        (
            None,
            PREFIXES + "task:RequirementTextShape sh:minCount -1 .\n",
            refused(TEXT, SH.minCount),
        ),
        (
            None,
            PREFIXES + "task:RequirementTextShape sh:minCount 1 , 2 .\n",
            refused(TEXT, SH.minCount) + ": a property shape holds at most 1",
        ),
        (
            None,
            PREFIXES + "task:RequirementTypeShape sh:hasValue [] .\n",
            refused(TASK_SHAPES.RequirementTypeShape, SH.hasValue, BLANK),
        ),
        (
            None,
            PREFIXES + 'task:RequirementTypeShape sh:hasValue "proj:SatisfyClaim" .\n',
            refused(TASK_SHAPES.RequirementTypeShape, SH.hasValue, Literal("proj:SatisfyClaim")),
        ),
        (
            None,
            PREFIXES
            + "task:RequirementTextShape sh:minCount\n"
            + '    "1"^^<http://www.w3.org/2001/XMLSchema#long> .\n',
            refused(TEXT, SH.minCount),
        ),
        (None, claim_type_cells(' ; rdf:rest "x"'), refused(BLANK, RDF.rest, Literal("x"))),
        (
            None,
            replaced("    a owl:Ontology ;", "    a sh:NodeShape ;"),
            refused(TASK_GRAPH, RDF.type, SH.NodeShape),
        ),
        (
            None,
            replaced(
                "task:RequirementTextShape\n    a sh:PropertyShape ;",
                "task:RequirementTextShape\n    a sh:NodeShape ;",
            ),
            refused(TEXT, RDF.type, SH.NodeShape),
        ),
        (
            None,
            extra_shape("sh:path _:shared")
            + "task:RequirementShape sh:property task:OtherShape .\n"
            + "task:OtherShape a sh:PropertyShape ; sh:path _:shared .\n"
            + "_:shared sh:inversePath proj:requirement .\n",
            f"reaches {BLANK} twice",
        ),
        (
            None,
            extra_shape('rdfs:label "no path"'),
            f"property shape {re.escape(EXTRA.n3())} holds no {re.escape(SH.path.n3())}",
        ),
    ],
)
def test_a_malformed_intent_definition_is_refused(tmp_path, change, shapes, message):
    with pytest.raises(IntentError, match=message):
        read_intent(TASK, copied_intent(tmp_path, change, shapes))


@pytest.mark.parametrize(
    "shapes",
    [
        PREFIXES
        + "task:RequirementTextShape sh:severity sh:Warning ; sh:minCount 0 ;\n"
        + '    sh:hasValue proj:x ; sh:name "n" ; sh:description "d" ; rdfs:label "l" .\n',
        PREFIXES + 'task:RequirementShape rdfs:comment "c" .\n',
        claim_type_cells(""),
    ],
)
def test_an_intent_shape_graph_the_grammar_derives_is_read(tmp_path, shapes):
    definition = read_intent(TASK, copied_intent(tmp_path, None, shapes))
    assert set(definition.paths) == set(read_intent(TASK).paths)
    assert {path.sparql() for path in definition.paths.values()} == {
        path.sparql() for path in read_intent(TASK).paths.values()
    }


def test_a_query_file_that_is_not_a_construct_query_is_refused(tmp_path, monkeypatch):
    queries = tmp_path / "queries"
    shutil.copytree(QUERIES, queries)
    (queries / "select.rq").write_text("SELECT ?s WHERE { ?s ?p ?o }\n", encoding="utf-8")
    monkeypatch.setattr(intent, "QUERIES", queries)
    change = replaced('"requirement.rq"', '"select.rq"')
    with pytest.raises(IntentError, match=r"select\.rq, which is not a CONSTRUCT query"):
        read_intent(TASK, copied_intent(tmp_path, change))


OUTSIDE = "https://example.org/outside"
READS_OUTSIDE = [
    (f"CONSTRUCT {{ ?s ?p ?o }} FROM <{OUTSIDE}> WHERE {{ ?s ?p ?o }}", ["a FROM clause"]),
    (f"CONSTRUCT FROM <{OUTSIDE}> WHERE {{ ?s ?p ?o }}", ["a FROM clause"]),
    (
        f"CONSTRUCT {{ ?s ?p ?o }} from named <{OUTSIDE}> WHERE {{ GRAPH ?g {{ ?s ?p ?o }} }}",
        ["a FROM NAMED clause"],
    ),
    (
        f"CONSTRUCT {{ ?s ?p ?o }} FROM NAMED <{OUTSIDE}> FROM <{OUTSIDE}> WHERE {{ ?s ?p ?o }}",
        ["a FROM NAMED clause", "a FROM clause"],
    ),
    *(
        (f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ {pattern} }}", ["a SERVICE pattern"])
        for pattern in (
            f"SERVICE <{OUTSIDE}> {{ ?s ?p ?o }}",
            f"service silent <{OUTSIDE}> {{ ?s ?p ?o }}",
            f"?s ?p ?o OPTIONAL {{ SERVICE <{OUTSIDE}> {{ ?s ?q ?r }} }}",
            f"?s ?p ?o MINUS {{ SERVICE <{OUTSIDE}> {{ ?s ?q ?r }} }}",
            f"{{ ?s ?p ?o }} UNION {{ SERVICE <{OUTSIDE}> {{ ?s ?p ?o }} }}",
            f"{{ SELECT ?s ?p ?o WHERE {{ SERVICE <{OUTSIDE}> {{ ?s ?p ?o }} }} }}",
            f"GRAPH ?g {{ SERVICE <{OUTSIDE}> {{ ?s ?p ?o }} }}",
            f"?s ?p ?o FILTER NOT EXISTS {{ SERVICE <{OUTSIDE}> {{ ?s ?q ?r }} }}",
            f"?s ?p ?o BIND (EXISTS {{ SERVICE <{OUTSIDE}> {{ ?s ?q ?r }} }} AS ?b)",
        )
    ),
]


class Tokens:
    """An iterable that is no registered ``Sequence``, as ``ParseResults`` is in pyparsing 2."""

    def __init__(self, nodes):
        self.nodes = nodes

    def __iter__(self):
        return iter(self.nodes)


@pytest.mark.parametrize(("query", "forms"), READS_OUTSIDE)
def test_the_refusal_does_not_depend_on_what_pyparsing_registers(monkeypatch, query, forms):
    parse = intent.parseQuery
    monkeypatch.setattr(intent, "parseQuery", lambda text: Tokens(parse(text)))
    assert outside_reads(query) == forms


@pytest.mark.parametrize(("query", "forms"), READS_OUTSIDE)
def test_a_query_that_reads_a_graph_from_outside_its_input_is_refused(
    tmp_path, monkeypatch, query, forms
):
    assert outside_reads(query) == forms
    monkeypatch.setattr(intent, "QUERIES", tmp_path)
    (tmp_path / "outside.rq").write_text(query, encoding="utf-8")
    message = re.escape(f"names outside.rq, which holds {' and '.join(forms)};")
    with pytest.raises(IntentError, match=message):
        read_query("outside.rq", "version", tmp_path)


@pytest.mark.parametrize(
    "text",
    [
        "LOAD <https://example.org/outside>",
        "CONSTRUCT { ?s ?p ?o } WHERE {",
        "CONSTRUCT { ?s absent:p ?o } WHERE { ?s ?p ?o }",
    ],
)
def test_a_file_rdflib_does_not_read_as_a_query_is_refused_by_name(tmp_path, monkeypatch, text):
    monkeypatch.setattr(intent, "QUERIES", tmp_path)
    (tmp_path / "broken.rq").write_text(text, encoding="utf-8")
    with pytest.raises(IntentError, match=r"names broken\.rq, which rdflib does not read as a"):
        read_query("broken.rq", "version", tmp_path)


@pytest.mark.parametrize(
    "query",
    [
        'CONSTRUCT { ?s ?p "FROM <x> SERVICE <y> { }" } WHERE { ?s ?p ?o }',
        "CONSTRUCT { ?s <https://x/FROM/NAMED/SERVICE> ?o } WHERE { ?s ?p ?o }",
        "PREFIX from: <https://x/>\nCONSTRUCT { ?s from:named ?o } WHERE { ?s from:SERVICE ?o }",
        "CONSTRUCT { ?FROM ?SERVICE ?o } WHERE { ?FROM ?SERVICE ?o }",
        "CONSTRUCT { ?s ?p ?o } WHERE { GRAPH <https://x/g> { ?s ?p ?o } }",
    ],
)
def test_a_query_that_only_names_an_outside_form_in_a_term_or_reads_a_stored_graph_is_read(
    tmp_path, monkeypatch, query
):
    monkeypatch.setattr(intent, "QUERIES", tmp_path)
    (tmp_path / "inside.rq").write_text(query, encoding="utf-8")
    assert read_query("inside.rq", "version", tmp_path) == ("inside.rq", query)


def test_every_shipped_query_and_intent_is_read_and_a_copy_with_a_from_clause_is_refused(
    tmp_path, monkeypatch
):
    files = sorted(path.name for path in QUERIES.glob("*.rq"))
    assert files
    for file in files:
        assert read_query(file, "version", INTENTS)[0] == file
    assert set(shipped_definitions()) == set(shipped_intents())
    queries = tmp_path / "queries"
    shutil.copytree(QUERIES, queries)
    monkeypatch.setattr(intent, "QUERIES", queries)
    for file in files:
        path = queries / file
        text = path.read_text(encoding="utf-8")
        edited = text.replace("\nWHERE {", f"\nFROM <{OUTSIDE}>\nWHERE {{")
        assert edited != text
        path.write_text(edited, encoding="utf-8")
        with pytest.raises(IntentError, match=rf"names {re.escape(file)}, which holds a FROM"):
            read_query(file, "version", INTENTS)
    with pytest.raises(IntentError, match="which holds a FROM clause"):
        read_intent(TASK)


def project_configuration(intents, *offered):
    tables = "".join(f'[intent."{name}"]\n' for name in offered)
    return parse_configuration(
        ("weft.toml", f'[project]\nbase = "{BASE}"\nintents = "{intents}"\n{tables}')
    )


def test_the_intent_directories_are_listed_by_name_and_no_file_in_them_is_read(
    tmp_path, monkeypatch
):
    intents = tmp_path / "models" / "intents"
    for name in ("pump-review", "malformed", "queries"):
        (intents / name).mkdir(parents=True)
    (intents / "malformed" / "intent.toml").write_bytes(b"\xff[")
    (intents / "README.md").write_text("notes", encoding="utf-8")
    configuration = project_configuration("models/intents")

    def unread(*_, **__):
        raise AssertionError("a file is read")

    monkeypatch.setattr(Path, "open", unread)
    monkeypatch.setattr("builtins.open", unread)
    listed = intent_directories(tmp_path, configuration, "weft.toml")
    assert listed == ["malformed", "pump-review", "queries"]


def test_a_configuration_without_the_intents_key_lists_no_directory(tmp_path):
    (tmp_path / "intents").mkdir()
    configuration = parse_configuration(("weft.toml", f'[project]\nbase = "{BASE}"\n'))
    assert intent_directories(tmp_path, configuration, "weft.toml") == []


@pytest.mark.parametrize(
    ("value", "message"),
    [
        *(
            (value, "must be a /-separated path relative to the top level of the repository")
            for value in ("", "/intents", "../intents", "./intents", "intents/", r"a\\b")
        ),
        ("absent", "names 'absent', which is no directory"),
        ("file", "names 'file', which is no directory"),
    ],
)
def test_an_intents_value_that_is_no_path_or_names_no_directory_is_refused(
    tmp_path, value, message
):
    (tmp_path / "file").write_text("", encoding="utf-8")
    with pytest.raises(ConfigurationError, match=rf"^weft\.toml: project\.intents {message}"):
        intent_directories(tmp_path, project_configuration(value), "weft.toml")


def test_a_table_named_as_a_shipped_intent_and_a_project_directory_is_refused():
    configuration = project_configuration("own", TASK, "pump-review")
    refuse_shared_names(configuration, ["pump-review", "queries"], "weft.toml")
    with pytest.raises(ConfigurationError) as refused:
        refuse_shared_names(configuration, ["pump-review", TASK], "weft.toml")
    (problem,) = refused.value.problems
    assert problem.startswith(f'weft.toml: intent."{TASK}" names both')
    assert str(INTENTS / TASK) in problem
    assert f"own/{TASK};" in problem


def test_a_shared_name_no_table_names_is_not_refused():
    refuse_shared_names(project_configuration("own", "pump-review"), [TASK], "weft.toml")


@pytest.mark.parametrize(
    ("stated", "installed", "read"),
    [
        ("0.15.3", "0.15.3", True),
        ("0.15.0", "0.15.3", True),
        ("0.15.9", "0.15.10", True),
        ("0.15.4", "0.15.3", False),
        ("0.15.10", "0.15.9", False),
        ("0.14.3", "0.15.3", False),
        ("0.16.0", "0.15.3", False),
        ("1.15.3", "0.15.3", False),
    ],
)
def test_a_stated_contract_is_read_at_its_minor_version_up_to_the_installed_patch(
    stated, installed, read
):
    assert reads_contract(stated, installed) is read


def test_the_installed_contract_is_the_one_a_stated_version_is_compared_with():
    major, minor, patch = contract_version(CONTRACT_VERSION)
    assert reads_contract(CONTRACT_VERSION)
    assert not reads_contract(f"{major}.{minor}.{patch + 1}")


def test_no_rule_reads_an_intent_under_a_contract_at_1_0_or_later():
    with pytest.raises(NotImplementedError, match=r"contract 1\.0\.0"):
        reads_contract("1.0.0", "1.0.0")


@pytest.mark.parametrize(
    "value",
    [
        "0.15",
        "0.15.1.0",
        "v0.15.1",
        "0.15.1 ",
        "0.15.1\n",
        "0.-1.1",
        "0.15.x",
        "0.15.01",
        "00.15.1",
        "0.015.1",
        ".15.1",
        "0.15." + "1" * 10,
        "0.15." + "1" * 5000,
        "",
        "٠.1.1",
    ]
    + [0.15, None, 15, ["0.15.1"]],
)
def test_a_contract_version_that_is_not_three_joined_integers_is_refused(value):
    with pytest.raises(IntentError, match=r"is not three non-negative integers joined by '\.'"):
        contract_version(value)


@needs_checkout
def test_the_package_holds_the_version_the_graph_contract_states():
    text = (ROOT / "docs" / "graph-contract.md").read_text(encoding="utf-8")
    assert re.findall(r"Version: \*\*(.*?)\*\*", text) == [CONTRACT_VERSION]


def test_only_a_projects_definition_holds_the_contract_key():
    assert PROJECT_DEFINITION_KEYS - DEFINITION_KEYS == {"contract"}
    assert PROJECT_DEFINITION_KEYS > DEFINITION_KEYS


DESCRIBES = (RDFS.label, RDFS.comment, VS.term_status)
SEVERITIES = (SH.Violation, SH.Warning, SH.Info)
PERTURBATIONS = [
    (RDFS.label, Literal("x")),
    (RDFS.comment, Literal("y")),
    (RDFS.label, PROJECTION.x),
    (SH.message, Literal("m")),
    (SH.name, Literal("n")),
    (SH.description, BNode()),
    (SH.minCount, Literal(1)),
    (SH.minCount, Literal(0)),
    (SH.minCount, Literal("1")),
    (SH.minCount, Literal(-1)),
    (SH.minCount, Literal(1.5)),
    (SH.maxCount, Literal(0)),
    (SH.severity, SH.Warning),
    (SH.severity, TASK_SHAPES.Custom),
    (SH.severity, Literal("Info")),
    (SH.severity, SH.Info),
    (SH.hasValue, PROJECTION.Requirement),
    (SH.hasValue, BNode()),
    (SH.hasValue, Literal("v")),
    (SH.property, TASK_SHAPES.RequirementTypeShape),
    (SH.property, TASK_SHAPES.NewShape),
    (SH.property, BNode()),
    (SH.path, PROJECTION.owner),
    (SH.inversePath, PROJECTION.owner),
    (SH.inversePath, Literal("p")),
    (RDF.first, PROJECTION.owner),
    (RDF.rest, RDF.nil),
    (SH.targetClass, PROJECTION.Component),
    (SH.targetNode, REQUIREMENT),
    (SH.node, FOCUS),
    (SH["class"], PROJECTION.Nope),
    (SH.deactivated, Literal(True)),
    (SH.sparql, BNode()),
    (RDF.type, SH.NodeShape),
    (RDF.type, SH.PropertyShape),
    (RDF.type, RDFS.Class),
    (RDF.type, OWL.Ontology),
    (OWL.imports, PROJECTION.x),
]


def node_kinds(shapes):
    """Each subject of the shipped shape graph by its kind in the grammar."""
    kinds: dict[object, str] = {TASK_GRAPH: "graph", FOCUS: "focus"}
    kinds.update({member: "property" for member in shapes.objects(FOCUS, SH.property)})
    for subject in shapes.subjects():
        if isinstance(subject, BNode):
            kinds[subject] = "cell" if (subject, RDF.first, None) in shapes else "inverse"
    return kinds


def derivable(shapes, kind, node, predicate, value):
    """Whether adding ``(node, predicate, value)`` to the shipped ``shapes`` leaves a graph
    the grammar derives, stated apart from the reader."""
    if (node, predicate, value) in shapes:
        return True
    if kind in ("graph", "focus", "property") and predicate in DESCRIBES:
        return isinstance(value, Literal)
    if kind != "property":
        return False
    if predicate in (SH.message, SH.name, SH.description):
        return isinstance(value, Literal)
    if predicate == SH.hasValue:
        return isinstance(value, URIRef)
    if predicate == SH.minCount:
        return (node, predicate, None) not in shapes and value in (Literal(0), Literal(1))
    if predicate == SH.severity:
        return (node, predicate, None) not in shapes and value in SEVERITIES
    return False


def refusal_of(shapes):
    """The error ``read_shapes`` raises for ``shapes``, or ``None`` when it reads them."""
    try:
        read_shapes(shapes, TASK_GRAPH, FOCUS, str(TASK_SHAPES))
    except IntentError as error:
        return str(error)
    return None


def copied(graph):
    """A copy of ``graph``."""
    copy = Graph()
    for triple in graph:
        copy.add(triple)
    return copy


def test_a_shape_graph_with_one_added_triple_is_read_only_when_the_grammar_derives_it():
    shipped = read_intent(TASK).shapes
    kinds = node_kinds(shipped)
    assert set(kinds.values()) == {"graph", "focus", "property", "cell", "inverse"}
    outcomes = set()
    for node, kind in kinds.items():
        for predicate, value in PERTURBATIONS:
            shapes = copied(shipped)
            shapes.add((node, predicate, value))
            read = refusal_of(shapes) is None
            assert read == derivable(shipped, kind, node, predicate, value), (
                node,
                predicate,
                value,
            )
            outcomes.add(read)
    assert outcomes == {True, False}


OPTIONAL = {*DESCRIBES, SH.message, SH.name, SH.description, SH.hasValue, SH.minCount, SH.severity}


def test_a_shape_graph_with_one_removed_triple_is_read_only_when_the_triple_is_optional():
    shipped = read_intent(TASK).shapes
    for triple in shipped:
        shapes = copied(shipped)
        shapes.remove(triple)
        assert (refusal_of(shapes) is None) == (triple[1] in OPTIONAL), triple


def path_of(shapes, shape):
    """The path node of the property shape ``shape``."""
    return next(shapes.objects(shape, SH.path))


def drop_tree(shapes, node):
    """Remove the triples of ``node`` and of every blank node they reach."""
    for _, _, value in list(shapes.triples((node, None, None))):
        shapes.remove((node, None, value))
        if isinstance(value, BNode):
            drop_tree(shapes, value)


def shared_path(shapes):
    old = path_of(shapes, TASK_SHAPES.ClaimShape)
    drop_tree(shapes, old)
    shapes.remove((TASK_SHAPES.ClaimShape, SH.path, old))
    shapes.add((TASK_SHAPES.ClaimShape, SH.path, path_of(shapes, TASK_SHAPES.TestNameShape)))


def one_cell(shapes):
    first = path_of(shapes, TASK_SHAPES.ClaimTypeShape)
    rest = next(shapes.objects(first, RDF.rest))
    drop_tree(shapes, rest)
    shapes.remove((first, RDF.rest, rest))
    shapes.add((first, RDF.rest, RDF.nil))


def foreign_member(shapes):
    shapes.add((FOCUS, SH.property, PROJECTION.Owner))
    shapes.add((PROJECTION.Owner, RDF.type, SH.PropertyShape))
    shapes.add((PROJECTION.Owner, SH.path, PROJECTION.owner))


def inverse_of(shapes, value):
    path = path_of(shapes, TASK_SHAPES.ClaimShape)
    shapes.remove((path, SH.inversePath, None))
    shapes.add((path, SH.inversePath, value))


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (
            lambda shapes: shapes.add((TASK_SHAPES.Loose, RDFS.label, Literal("x"))),
            "does not reach",
        ),
        (shared_path, "twice"),
        (one_cell, "list of one step"),
        (foreign_member, re.escape(f"{FOCUS.n3()} {SH.property.n3()} {PROJECTION.Owner.n3()}")),
        (
            lambda shapes: [
                shapes.add((TEXT, SH.severity, value)) for value in (SH.Info, SH.Warning)
            ],
            "holds at most 1",
        ),
        (lambda shapes: inverse_of(shapes, Literal("p")), re.escape(f'{SH.inversePath.n3()} "p"')),
        (lambda shapes: inverse_of(shapes, BNode()), re.escape(SH.inversePath.n3())),
        (lambda shapes: shapes.remove((TEXT, SH.path, None)), "holds no"),
    ],
)
def test_a_shape_graph_that_breaks_a_structural_rule_is_refused(edit, message):
    shapes = copied(read_intent(TASK).shapes)
    edit(shapes)
    refused = refusal_of(shapes)
    assert refused is not None and re.search(message, refused), refused


def test_a_fragment_holds_only_the_triples_its_paths_traverse_from_the_node():
    a, b, c, d = (URIRef(f"{BASE}{name}") for name in "abcd")
    p, q = URIRef(f"{BASE}p"), URIRef(f"{BASE}q")
    data = Graph()
    for triple in [(a, p, b), (b, q, c), (a, q, d), (d, p, a)]:
        data.add(triple)
    assert set(fragment(data, [PropertyPath((Step(p, False), Step(q, False)))], a)) == {
        (a, p, b),
        (b, q, c),
    }
    assert set(fragment(data, [PropertyPath((Step(p, True),))], a)) == {(d, p, a)}


def test_an_intent_weft_does_not_ship_is_refused():
    with pytest.raises(IntentError, match="Weft ships no intent 'absent'"):
        read_intent("absent")


def test_the_findings_of_a_run_have_one_order_whatever_order_the_results_come_in():
    results = [
        SimpleNamespace(severity=severity, focus_node=focus, shape_iri=None, message=message)
        for severity, focus, message in (
            ("Warning", "urn:b", "second"),
            ("Violation", "urn:b", "first"),
            ("Violation", "urn:a", "first"),
            ("Info", "urn:a", "unreported"),
        )
    ]
    definition: Any = SimpleNamespace(paths={})

    def found(order):
        report: Any = SimpleNamespace(shape_violations=order)
        return findings(definition, report)

    assert found(results) == found(results[::-1])
    assert [(finding.severity, finding.focus) for finding in found(results)] == [
        ("Violation", "urn:a"),
        ("Violation", "urn:b"),
        ("Warning", "urn:b"),
    ]
