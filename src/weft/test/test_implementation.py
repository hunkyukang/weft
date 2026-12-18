"""The profile's implementation status and constrains terms, their shape, and the report's
reading of them (docs/SPEC.md R4.7 and R4.8, decision 0024)."""

import json

from rdflib import RDF, Graph, Literal, URIRef
from rdflib.namespace import SH

from weft import profile
from weft.normative import element_iris
from weft.projection import project
from weft.projection import vocabulary as projection_vocabulary
from weft.report import Report, analyze, as_data, render_report
from weft.test.test_profile import (
    BASE,
    SYSML,
    check,
    derive_text,
    foci,
    project_configuration,
    results,
    shape_validation,
)
from weft.vocabulary import PROJECTION, TOOLKIT_PROPERTY

STATUS_MESSAGE = (
    "An Implementation status value is not a reference to an ImplementationKind literal."
)
STATUSES_MESSAGE = "The Implementation metadata of a requirement gives more than one status value."
CONSTRAINS_MESSAGE = (
    "An Implementation constrains value is not a reference to a usage or a feature chain."
)
NOT_A_USAGE_MESSAGE = (
    "An Implementation constrains value names an element that is not a usage "
    "the derived graph holds."
)
LITERAL_MESSAGE = "An Implementation constrains value names an enumeration literal."
DEFINITION_MESSAGE = (
    "A specialization of Implementation binds a status or constrains value, "
    "which the report does not read."
)
STATUSES = {
    "not-started": PROJECTION.notStarted,
    "in-progress": PROJECTION.inProgress,
    "implemented": PROJECTION.implemented,
    "verified": PROJECTION.verified,
}

BUILT = """
package Built {
    private import WeftProfile::*;
    part def Housing { port vent; }
    part def Pump { port outlet; part housing : Housing; }
    part def <'C-1'> Controller { @Component { bearer = information; } }
    part pump : Pump;
    part <'C-2'> controller : Controller;
    part <'C-3'> idle : Controller;
    requirement <'I-1'> notStarted {
        @Implementation { status = ImplementationKind::'not-started'; constrains = controller; }
    }
    requirement <'I-2'> inProgress {
        @Implementation {
            status = ImplementationKind::'in-progress';
            constrains = (pump, pump.outlet, pump.housing.vent);
        }
    }
    requirement <'I-3'> implementedUnsatisfied {
        @Implementation { status = ImplementationKind::implemented; }
    }
    requirement <'I-4'> verifiedUntested {
        @Implementation { status = ImplementationKind::verified; constrains = pump; }
    }
    requirement <'I-5'> noStatus;
    requirement <'I-6'> notStartedAlone {
        @Implementation { status = ImplementationKind::'not-started'; }
    }
    satisfy verifiedUntested by pump;
    satisfy notStarted by pump;
    satisfy noStatus by pump;
}
"""

SPECIALIZED = """
package Specialized {
    private import WeftProfile::*;
    metadata def ProjectImplementation :> Implementation;
    metadata def Defaulted :> Implementation {
        :>> status = ImplementationKind::verified;
    }
    part pump;
    requirement <'P-1'> specialized {
        @ProjectImplementation { status = ImplementationKind::implemented; constrains = pump; }
    }
    requirement <'P-2'> defaulted { @Defaulted; }
}
"""

MALFORMED = """
package Malformed {
    private import WeftProfile::*;
    part pump;
    requirement <'M-1'> stringStatus { @Implementation { status = "implemented"; } }
    requirement <'M-2'> twoStatuses {
        @Implementation {
            status = (ImplementationKind::implemented, ImplementationKind::verified);
        }
    }
    requirement <'M-3'> stringConstrains { @Implementation { constrains = ("pump", pump); } }
    requirement <'M-4'> emptyValues { @Implementation { status = null; constrains = (); } }
    requirement <'M-5'> wellFormed {
        @Implementation { status = ImplementationKind::verified; constrains = pump; }
    }
    requirement <'M-6'> arithmetic {
        @Implementation { status = ImplementationKind::verified + 1; }
    }
    requirement <'M-7'> twoUsages {
        @Implementation { status = ImplementationKind::implemented; }
        @Implementation { status = ImplementationKind::verified; }
        @Implementation { constrains = pump; }
    }
    requirement <'M-8'> libraryFeature { @Implementation { constrains = Base::things; } }
    requirement <'M-9'> literal {
        @Implementation { constrains = ImplementationKind::implemented; }
    }
}
"""

CHAINED = """
package Chained {
    private import WeftProfile::*;
    part def Pump { port outlet; }
    part pump : Pump;
    requirement <'H-1'> chainOnly {
        @Implementation { status = ImplementationKind::'in-progress'; constrains = pump.outlet; }
    }
}
"""

ENUMERATED = """
package Enumerated {
    private import WeftProfile::*;
    enum def Mode { enum on; }
    enum mode : Mode;
    requirement <'E-1'> usage { @Implementation { constrains = mode; } }
    requirement <'E-2'> literal { @Implementation { constrains = Mode::on; } }
}
"""

OWN_KIND = """
package Concepts {
    DECLARATION
}
package Stated {
    private import WeftProfile::*;
    private import Concepts::*;
    metadata def SpecItem { attribute implementation[0..1]; }
    requirement <'R-1'> stated { @SpecItem { implementation = REFERENCE; } }
}
"""

MISAPPLIED = """
package Misapplied {
    private import WeftProfile::*;
    requirement def Definition { @Implementation; }
    part def Part { @Implementation; }
}
"""


def derived(tmp_path, library, text):
    configuration = project_configuration()
    elements, graph = derive_text(tmp_path, library, text, configuration)
    return elements, graph, configuration


def projected(tmp_path, library, text):
    elements, graph, configuration = derived(tmp_path, library, text)
    return project(graph, [], element_iris(elements, configuration), BASE)


def requirement(identifier):
    return URIRef(f"{BASE}requirement/{identifier}")


def labeled(elements, iris, name):
    (element,) = [element for element in elements if element.get("qualifiedName") == name]
    return iris[element["@id"]]


def usage_iris(elements, iris, short_name):
    (target,) = [element for element in elements if element.get("declaredShortName") == short_name]
    return {
        str(iris[usage["@id"]])
        for usage in elements
        if usage["@type"] == "MetadataUsage"
        and usage["annotatedElement"][0]["@id"] == target["@id"]
    }


def usage_iri(elements, iris, short_name):
    (usage,) = usage_iris(elements, iris, short_name)
    return usage


def gap_entries(analysis, kind):
    return {
        (gap.subject.label, None if gap.element is None else gap.element.label)
        for gap in analysis.gaps
        if gap.kind == kind
    }


def test_the_toolkit_accepts_the_terms_and_rejects_them_on_another_metaclass(library):
    assert check([profile.source(), ("built.sysml", BUILT)], library) == []
    findings = check([profile.source(), ("misapplied.sysml", MISAPPLIED)], library)
    assert findings == [
        f"misapplied.sysml:{line}: The annotated element's metaclass does not conform to "
        "annotatedElement's type [validateMetadataFeatureAnnotatedElement]"
        for line in ("4:34", "5:21")
    ]


def test_the_report_graph_states_each_status_and_each_constrained_usage(library, tmp_path):
    elements, graph, configuration = derived(tmp_path, library, BUILT)
    iris = element_iris(elements, configuration)
    report_graph = project(graph, [], iris, BASE).report
    statuses = set(report_graph.subject_objects(PROJECTION.implementationStatus))
    assert statuses == {
        (requirement("I-1"), PROJECTION.notStarted),
        (requirement("I-2"), PROJECTION.inProgress),
        (requirement("I-3"), PROJECTION.implemented),
        (requirement("I-4"), PROJECTION.verified),
        (requirement("I-6"), PROJECTION.notStarted),
    }
    pump = labeled(elements, iris, "Built::pump")
    outlet = labeled(elements, iris, "Built::Pump::outlet")
    vent = labeled(elements, iris, "Built::Housing::vent")
    controller = labeled(elements, iris, "Built::controller")
    assert set(report_graph.subject_objects(PROJECTION.constrains)) == {
        (requirement("I-1"), controller),
        (requirement("I-2"), pump),
        (requirement("I-2"), outlet),
        (requirement("I-2"), vent),
        (requirement("I-4"), pump),
    }
    assert report_graph.value(outlet, PROJECTION.qualifiedName) == Literal("Built::Pump::outlet")
    assert report_graph.value(vent, PROJECTION.qualifiedName) == Literal("Built::Housing::vent")


def test_a_chain_gives_the_feature_it_ends_at_and_not_its_first_step(library, tmp_path):
    elements, graph, configuration = derived(tmp_path, library, CHAINED)
    iris = element_iris(elements, configuration)
    report_graph = project(graph, [], iris, BASE).report
    outlet = labeled(elements, iris, "Chained::Pump::outlet")
    assert set(report_graph.subject_objects(PROJECTION.constrains)) == {
        (requirement("H-1"), outlet)
    }


def test_a_models_own_implementation_kind_is_ambiguous_under_the_profiles_wildcard_import(
    library,
):
    def findings(declaration, reference):
        text = OWN_KIND.replace("DECLARATION", declaration).replace("REFERENCE", reference)
        return check([profile.source(), ("own.sysml", text)], library)

    own = "enum def ImplementationKind { enum verified; }"
    assert findings(own, "ImplementationKind::verified") == [
        "own.sysml:9:63: ambiguous reference `ImplementationKind::verified` resolves to "
        "multiple memberships"
    ]
    assert findings(own, "Concepts::ImplementationKind::verified") == []
    assert findings("", "ImplementationKind::verified") == []


def test_the_terms_state_no_satisfy_claim(library, tmp_path):
    claims = projected(tmp_path, library, BUILT).graph
    claimed = {
        claims.value(claim, PROJECTION.requirement)
        for claim in claims.subjects(RDF.type, PROJECTION.SatisfyClaim)
    }
    assert claimed == {requirement("I-1"), requirement("I-4"), requirement("I-5")}


def test_a_specialization_is_read_and_a_definitions_value_is_not(library, tmp_path):
    assert check([profile.source(), ("specialized.sysml", SPECIALIZED)], library) == []
    elements, graph, configuration = derived(tmp_path, library, SPECIALIZED)
    iris = element_iris(elements, configuration)
    _, report = shape_validation(graph)
    defaulted = labeled(elements, iris, "Specialized::Defaulted")
    assert foci(report, SH.Warning, DEFINITION_MESSAGE) == {str(defaulted)}
    report_graph = project(graph, [], iris, BASE).report
    assert set(report_graph.subject_objects(PROJECTION.implementationStatus)) == {
        (requirement("P-1"), PROJECTION.implemented)
    }
    assert set(report_graph.subjects(PROJECTION.constrains, None)) == {requirement("P-1")}


def test_the_shape_reports_malformed_values_and_requires_neither_feature(library, tmp_path):
    elements, graph, configuration = derived(tmp_path, library, MALFORMED)
    iris = element_iris(elements, configuration)
    conforms, report = shape_validation(graph)
    assert not conforms
    assert foci(report, SH.Violation, STATUS_MESSAGE) == {
        usage_iri(elements, iris, "M-1"),
        usage_iri(elements, iris, "M-6"),
    }
    statuses = {
        usage
        for usage in usage_iris(elements, iris, "M-7")
        if any(
            graph.value(feature, TOOLKIT_PROPERTY.name) == Literal("status")
            for feature in graph.objects(URIRef(usage), TOOLKIT_PROPERTY.ownedFeature)
        )
    }
    assert len(statuses) == 2
    assert foci(report, SH.Violation, STATUSES_MESSAGE) == {
        usage_iri(elements, iris, "M-2"),
        *statuses,
    }
    assert foci(report, SH.Violation, CONSTRAINS_MESSAGE) == {usage_iri(elements, iris, "M-3")}
    assert foci(report, SH.Violation, NOT_A_USAGE_MESSAGE) == {usage_iri(elements, iris, "M-8")}
    assert foci(report, SH.Violation, LITERAL_MESSAGE) == {usage_iri(elements, iris, "M-9")}
    implementation_messages = {
        STATUS_MESSAGE,
        STATUSES_MESSAGE,
        CONSTRAINS_MESSAGE,
        NOT_A_USAGE_MESSAGE,
        LITERAL_MESSAGE,
        DEFINITION_MESSAGE,
    }
    _, built, _ = derived(tmp_path, library, BUILT)
    _, built_report = shape_validation(built)
    assert not {message for _, _, message in results(built_report)} & implementation_messages


def test_an_enumeration_usage_is_constrained_and_an_enumeration_literal_is_reported(
    library, tmp_path
):
    assert check([profile.source(), ("enumerated.sysml", ENUMERATED)], library) == []
    elements, graph, configuration = derived(tmp_path, library, ENUMERATED)
    iris = element_iris(elements, configuration)
    _, report = shape_validation(graph)
    implementation_results = {result for result in results(report) if "Implementation" in result[2]}
    assert implementation_results == {
        (SH.Violation, usage_iri(elements, iris, "E-2"), LITERAL_MESSAGE)
    }
    report_graph = project(graph, [], iris, BASE).report
    mode = labeled(elements, iris, "Enumerated::mode")
    assert (requirement("E-1"), mode) in set(report_graph.subject_objects(PROJECTION.constrains))


def test_the_gap_analysis_tells_not_built_from_unsatisfied_from_untested(library, tmp_path):
    projection = projected(tmp_path, library, BUILT)
    analysis = analyze(projection.graph + projection.report)
    assert gap_entries(analysis, "not-built") == {
        ("I-1", "C-2"),
        ("I-2", "Built::Housing::vent"),
        ("I-2", "Built::Pump::outlet"),
        ("I-2", "Built::pump"),
        ("I-6", None),
    }
    assert gap_entries(analysis, "unsatisfied") == {("I-3", None)}
    assert gap_entries(analysis, "built-untested") == {("I-3", None), ("I-4", None)}
    assert gap_entries(analysis, "unconcerned-component") == {("C-3", None)}
    rows = {row.requirement.label: row for row in analysis.rows}
    assert rows["I-2"].status == ("in-progress",)
    assert [element.label for element in rows["I-2"].constrains] == [
        "Built::Housing::vent",
        "Built::Pump::outlet",
        "Built::pump",
    ]
    assert rows["I-5"].status == () and rows["I-5"].constrains == ()
    (controller,) = [item for item in analysis.components if item.component.label == "C-2"]
    assert [requirement.label for requirement in controller.constrained_by] == ["I-1"]
    rendered = render_report(Report("refs/heads/main", "0" * 40, (), *analysis))
    assert "| Requirements not built, by constrained usage | 5 | I-1 constrains C-2<br>" in rendered
    assert "| Built requirements with no traced test | 2 | I-3<br>I-4 |" in rendered


def test_a_report_without_the_terms_writes_neither_column_nor_field():
    graph = Graph()
    graph.add((requirement("R1"), RDF.type, PROJECTION.ThreadRequirement))
    graph.add((requirement("R1"), PROJECTION.shortName, Literal("R1")))
    report = Report("refs/heads/main", "0" * 40, (), *analyze(graph))
    data = as_data(report)
    assert "status" not in data["rows"][0] and "constrains" not in data["rows"][0]
    rendered = render_report(report)
    assert "Status" not in rendered and "Requirements not built" not in rendered
    graph.add((requirement("R1"), PROJECTION.implementationStatus, PROJECTION.verified))
    stated = as_data(Report("refs/heads/main", "0" * 40, (), *analyze(graph)))
    assert stated["rows"][0]["status"] == ["verified"]
    assert json.dumps(stated)


CONSTRAINS_VALUES = """
SELECT DISTINCT ?kind WHERE {
    ?metadata tk:metadataDefinition/tk:qualifiedName "WeftProfile::Implementation" ;
        tk:ownedFeature ?feature .
    ?feature tk:name "constrains" ;
        ^tk:featureWithValue/tk:value/(tk:input/^tk:featureWithValue/tk:value)* ?expression .
    ?expression a ?kind .
    FILTER (?kind IN (sysml:FeatureReferenceExpression, sysml:FeatureChainExpression))
    FILTER NOT EXISTS {
        ?chain a sysml:FeatureChainExpression ;
            tk:input/^tk:featureWithValue/tk:value ?expression .
    }
}
"""


def test_the_corpus_uses_every_status_and_constrains_a_usage_and_a_feature_chain(
    corpus_graph, corpus_projection
):
    individuals = set(projection_vocabulary().subjects(RDF.type, PROJECTION.ImplementationStatus))
    assert individuals == set(STATUSES.values())
    reported = set(corpus_projection.report.objects(None, PROJECTION.implementationStatus))
    assert reported == individuals
    prefixes = {"sysml": SYSML, "tk": TOOLKIT_PROPERTY}
    kinds = {row[0] for row in corpus_graph.query(CONSTRAINS_VALUES, initNs=prefixes)}
    assert kinds == {
        URIRef(f"{SYSML}FeatureReferenceExpression"),
        URIRef(f"{SYSML}FeatureChainExpression"),
    }
