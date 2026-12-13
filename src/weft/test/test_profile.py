"""The profile package, its trace metadata, and its shapes (docs/SPEC.md R4.1, R4.2, R4.4-R4.6)."""

import random
import uuid
from collections.abc import Mapping
from pathlib import Path

import pytest
from pyshacl import validate
from rdflib import RDF, Graph, Literal, Namespace, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import SH

from weft import profile, vocabulary
from weft.configuration import Configuration, ConfigurationError, read_configuration
from weft.normative import (
    DerivationError,
    derive,
    resolve_key,
    specializations,
    superclassifiers,
    trace_features,
    trace_links,
)
from weft.test._model import CORPUS, model_sources
from weft.vocabulary import OSLC_RM, PROFILE_PROPERTY

BASE = "https://example.org/test/"
TEST_BASE = "https://example.org/tests/"
VERIFICATION_METHOD = URIRef("urn:uuid:0066c1c7-55af-52b8-8197-37c386a91db1")
DERIVATION_METADATA = URIRef("urn:uuid:29dd1e66-15fb-5ae5-b208-ef5bddc8a416")
REFINEMENT = URIRef("urn:uuid:58f9c6ee-0dbe-530f-b7ee-800c71866e29")
LINKED_MESSAGE = "A requirement the thread links to has no declared short name."
METHOD_MESSAGE = "A requirement has no verification method."
CASE_MESSAGE = "No verification case verifies the requirement."
SHORT_NAME_MESSAGE = "A requirement has no declared short name."
DOCUMENTATION_MESSAGE = "A requirement with a declared short name has no documentation text."
BEARER_MESSAGE = "A Component metadata usage gives no bearer value."
BEARER_KIND_MESSAGE = "A Component bearer value is not a reference to a BearerKind value."
STEREOTYPE_MESSAGE = "An element carrying a Weft stereotype has no declared short name."
THREAD_REQUIREMENT_SHAPES = (
    "RequirementVerificationMethodShape",
    "RequirementVerificationCaseShape",
    "RequirementShortNameShape",
)
SYSML = "https://www.omg.org/spec/SysML/20250201/"
DATA = Path(__file__).parent / "data"
REFERENCE_BEARER_SHAPE = DATA / "reference-shapes" / "component-bearer-shape.ttl"
"""``wsh:ComponentBearerShape`` as decision 0017 measured it, whose reports the
profile's formulation of the shape must reproduce."""
RESULT_TERMS = (
    SH.focusNode,
    SH.resultPath,
    SH.value,
    SH.resultSeverity,
    SH.resultMessage,
    SH.sourceShape,
    SH.sourceConstraintComponent,
)
EXTERNAL_NAMESPACES = (
    "http://www.w3.org/",
    "https://www.omg.org/spec/SysML/20250201/",
    "urn:uuid:",
)

BROKEN = """
package Broken {
    private import WeftProfile::*;
    private import VerificationCases::*;
    part def NoShortName { @Component { bearer = material; } }
    part def <'B-1'> NoBearer { @Component; }
    requirement linkedNoShortName;
    requirement <'B-2'> noDocumentationNoMethod;
    requirement <'B-3'> verifiedByCase { doc /* Verified by a case with a method. */ }
    part p;
    satisfy linkedNoShortName by p;
    verification def <'B-4'> Inspection {
        @VerificationMethod { kind = VerificationMethodKind::inspect; }
        objective { verify verifiedByCase; }
    }
}
"""

TRACED = """
package Traced {
    private import WeftProfile::*;
    requirement <'T-1'> traced {
        @TraceLinks { validatedBy = ("test:a.py::one", "test:a.py::two", "test:a.py::three"); }
    }
}
"""

LINKED = """
package Linked {
    private import WeftProfile::*;
    private import ModelingMetadata::*;
    private import RequirementDerivation::*;
    private import VerificationCases::*;
    requirement <'L-1'> anchor;
    requirement satisfied;
    requirement verified;
    requirement derivedFrom;
    requirement derivative;
    requirement refined;
    requirement traced;
    requirement projectTraced;
    requirement annotated { @TraceLinks { trackedBy = "issue:1"; } }
    requirement specialized { @ProjectLinks { trackedBy = "issue:2"; } }
    requirement allocated;
    requirement related;
    concern tracedConcern;
    metadata def ProjectLinks :> TraceLinks;
    metadata def ProjectTrace :> Trace;
    part p;
    satisfy satisfied by p;
    verification def <'L-2'> Check { objective { verify verified; } }
    #derivation connection { end #original ::> derivedFrom; end #derive ::> derivative; }
    #refinement dependency refined to anchor;
    #trace dependency traced to anchor;
    #ProjectTrace dependency projectTraced to anchor;
    #trace dependency tracedConcern to anchor;
    allocate allocated to p;
    dependency related to anchor;
}
"""

STEREOTYPED = """
package Stereotyped {
    private import WeftProfile::*;
    port def NoShortNamePort { @Interface; }
    #Process action def NoShortNameAction;
    part def <'S-1'> EmptyBearer { @Component { bearer = (); } }
    part def <'S-2'> NullBearer { @Component { bearer = null; } }
    part def <'S-3'> StringBearer { @Component { bearer = "material"; } }
    part def <'S-4'> MaterialBearer { @Component { bearer = material; } }
    metadata def ProjectComponent :> Component;
    part def SpecializedComponent { @ProjectComponent { bearer = material; } }
    part def <'S-5'> SpecializedNoBearer { @ProjectComponent; }
    attribute notBearer : ScalarValues::String;
    attribute def ProjectKind :> BearerKind;
    attribute projectKind : ProjectKind;
    metadata def MaterialComponent :> Component { :>> bearer = material; }
    metadata def DeepMaterialComponent :> MaterialComponent;
    part def <'S-6'> InheritedBearer { @MaterialComponent; }
    part def <'S-7'> DeepInheritedBearer { @DeepMaterialComponent; }
    part def <'S-8'> ListOfThree { @Component { bearer = (material, information, projectKind); } }
    part def <'S-9'> StringReference { @Component { bearer = notBearer; } }
    part def <'S-10'> StringList { @Component { bearer = ("material", "information"); } }
    part def <'S-11'> MixedList { @Component { bearer = (material, "information"); } }
    part def <'S-12'> Sum { @Component { bearer = 1 + 2; } }
}
"""

REPLACED = """
package Replaced {
    private import WeftProfile::*;
    metadata def MaterialComponent :> Component { :>> bearer default = material; }
    metadata def UnsetComponent :> Component { :>> bearer default = "unset"; }
    metadata def EmptiedComponent :> MaterialComponent { :>> bearer default = (); }
    metadata def ReplacedComponent :> UnsetComponent { :>> bearer default = information; }
    metadata def DeepReplacedComponent :> ReplacedComponent;
    metadata def ShortcutComponent :> DeepReplacedComponent, UnsetComponent;
    part def <'R-1'> Emptied { @MaterialComponent { :>> bearer = (); } }
    part def <'R-2'> Nulled { @MaterialComponent { :>> bearer = null; } }
    part def <'R-3'> Replaced { @UnsetComponent { :>> bearer = material; } }
    part def <'R-4'> Unset { @UnsetComponent; }
    part def <'R-5'> EmptiedByDefinition { @EmptiedComponent; }
    part def <'R-6'> ReplacedByDefinition { @DeepReplacedComponent; }
    part def <'R-7'> Unbound { @MaterialComponent { :>> bearer; } }
    part def <'R-8'> ReplacedFarther { @ShortcutComponent; }
}
"""

TANGLED = """
package Tangled {
    private import WeftProfile::*;
    metadata def MaterialComponent :> Component { :>> bearer default = material; }
    metadata def StringComponent :> Component { :>> bearer default = "string"; }
    metadata def Unrelated :> MaterialComponent, StringComponent;
    part def <'T-1'> BothUnrelated { @Unrelated; }
    part def <'T-3'> ListWithNull { @Component { bearer = (material, null); } }
    part def <'T-4'> Nested { @Component { bearer = ((material, information), "x"); } }
}
"""

NESTED = """
package Nested {
    requirement def <'N-0'> Budget {
        doc /* A budget. */
        requirement inDefinition;
    }
    requirement <'N-1'> total {
        doc /* The total budget. */
        requirement inUsage;
        concern inUsageConcern;
        requirement <'N-3'> identified { doc /* The pump's share. */ }
    }
    concern <'N-2'> noise {
        doc /* Noise. */
        requirement inConcern;
    }
}
"""

METHODS = """
package Methods {
    private import VerificationCases::*;
    requirement def <'M-0'> Measured {
        @VerificationMethod { kind = VerificationMethodKind::test; }
    }
    requirement <'M-1'> byDefinition : Measured { doc /* Measured by its definition. */ }
    requirement <'M-2'> byCaseUsage { doc /* Inspected by a usage of a case. */ }
    requirement <'M-3'> byObjective { doc /* Tested by an objective's method. */ }
    requirement noMethod;
    verification def Inspection { objective { verify byCaseUsage; } }
    verification def Test {
        objective {
            @VerificationMethod { kind = VerificationMethodKind::test; }
            verify byObjective;
        }
    }
    verification inspection : Inspection {
        @VerificationMethod { kind = VerificationMethodKind::inspect; }
    }
}
"""

MISAPPLIED = """
package Misapplied {
    private import WeftProfile::*;
    port def Port { @Component { bearer = material; } }
    part def Part;
    #trace dependency Part to Port;
    #trace part def Traced;
}
"""


def check(sources, library):
    import sysmlv2

    return [
        f"{finding.unit}:{finding.line}:{finding.col}: {finding.message}"
        for finding in sysmlv2.check(sources, lib=str(library))
    ]


def derive_text(tmp_path, library, text, configuration):
    from weft.toolkit import full_json

    source = tmp_path / "model.sysml"
    source.write_text(text, encoding="utf-8")
    elements = full_json(tmp_path, [source], library, [profile.source()])
    return elements, derive(elements, configuration)


def project_configuration(**key_bases):
    profile_configuration = read_configuration(profile.CONFIGURATION)
    return Configuration(BASE, profile_configuration.library_bases, key_bases)


def shape_validation(graph):
    conforms, report, _ = validate(graph, shacl_graph=profile.shapes(), advanced=True)
    return conforms, report


def results(report):
    rows = set()
    for result in report.subjects(RDF.type, SH.ValidationResult):
        severity = report.value(result, SH.resultSeverity)
        focus = report.value(result, SH.focusNode)
        message = report.value(result, SH.resultMessage)
        rows.add((severity, str(focus), str(message)))
    return rows


def shape_targets(shapes, shape, graph):
    query = shapes.value(shapes.value(shape, SH.target), SH.select)
    prefixes = {"sysml": SYSML, "tk": vocabulary.TOOLKIT_PROPERTY, "sl": "urn:uuid:"}
    return {row[0] for row in graph.query(query, initNs=prefixes)}


def element_iri(elements, name):
    element = next(element for element in elements if element.get("qualifiedName") == name)
    return f"{BASE}element/{element['elementId']}"


def component_usage_iri(elements, name):
    target = next(element for element in elements if element.get("qualifiedName") == name)
    usage = next(
        usage
        for usage in elements
        if usage["@type"] == "MetadataUsage"
        and usage["annotatedElement"][0]["@id"] == target["@id"]
    )
    return f"{BASE}element/{usage['elementId']}"


def foci(report, severity, message):
    return {
        str(report.value(result, SH.focusNode))
        for result in report.subjects(RDF.type, SH.ValidationResult)
        if report.value(result, SH.resultSeverity) == severity
        and str(report.value(result, SH.resultMessage)) == message
    }


def identifiers(value):
    values = value if isinstance(value, list) else [value] if value else []
    return [item["@id"] for item in values]


def by_id(elements):
    return {element["@id"]: element for element in elements}


def qualified_name(elements, reference):
    target = by_id(elements).get(reference["@id"]) if reference else None
    return target.get("qualifiedName") if target else None


def metadata_usages(elements, definition):
    return [
        element
        for element in elements
        if element["@type"] == "MetadataUsage"
        and qualified_name(elements, element["metadataDefinition"]) == definition
    ]


def annotated(elements, definition):
    index = by_id(elements)
    return [
        index[target["@id"]]
        for usage in metadata_usages(elements, definition)
        for target in usage["annotatedElement"]
    ]


def feature_value(feature, index):
    for relationship in feature["ownedRelationship"]:
        membership = index[relationship["@id"]]
        if membership["@type"] == "FeatureValue":
            return index[membership["value"]["@id"]]
    return None


def referents(expression, index):
    if expression["@type"] == "FeatureReferenceExpression":
        return [index[expression["referent"]["@id"]]]
    values = []
    for relationship in expression["ownedRelationship"]:
        membership = index[relationship["@id"]]
        if membership["@type"] == "ParameterMembership":
            parameter = index[membership["ownedMemberElement"]["@id"]]
            values.extend(referents(feature_value(parameter, index), index))
    return values


def test_the_profile_passes_the_toolkits_check(library):
    assert check([profile.source()], library) == []


def test_the_corpus_model_passes_the_toolkits_check(library, corpus_configuration):
    sources = [(path.name, path.read_text(encoding="utf-8")) for path in model_sources(CORPUS)]
    assert check([profile.source(), *sources], library) == []


def test_the_profiles_shipped_configuration_names_its_draft_base():
    configuration = read_configuration(profile.CONFIGURATION)
    assert configuration.library_bases == {profile.PACKAGE: vocabulary.PROFILE_BASE}


def test_the_profiles_trace_features_are_the_ones_the_derivation_emits(corpus_elements):
    features = {
        element["declaredName"]
        for element in corpus_elements
        if (element.get("qualifiedName") or "").startswith(f"{profile.TRACE_LINKS}::")
    }
    assert features == set(profile.TRACE_PROPERTIES)


def test_a_test_identifier_links_the_requirement_to_the_tests_iri(library, tmp_path):
    configuration = project_configuration(test=TEST_BASE)
    _, graph = derive_text(tmp_path, library, TRACED, configuration)
    requirement = URIRef(f"{BASE}requirement/T-1")
    tests = set(graph.objects(requirement, OSLC_RM.validatedBy))
    assert tests == {URIRef(f"{TEST_BASE}a%2Epy%3A%3A{name}") for name in ("one", "two", "three")}
    keys = {Literal(f"test:a.py::{name}") for name in ("one", "two", "three")}
    assert keys.isdisjoint(graph.objects(requirement, None))
    for predicate in profile.LINK_PROPERTIES:
        assert not any(isinstance(node, Literal) for node in graph.objects(None, predicate))


def test_a_nested_list_of_keys_links_every_key(library, tmp_path):
    text = """
    package Nested {
        private import WeftProfile::*;
        requirement <'T-2'> traced {
            @TraceLinks { validatedBy = ("test:one", ("test:two", "test:three")); }
        }
    }
    """
    _, graph = derive_text(tmp_path, library, text, project_configuration(test=TEST_BASE))
    assert set(graph.objects(URIRef(f"{BASE}requirement/T-2"), OSLC_RM.validatedBy)) == {
        URIRef(f"{TEST_BASE}{name}") for name in ("one", "two", "three")
    }


def test_the_corpus_emits_every_trace_property_as_an_object_property(corpus_graph):
    for predicate in profile.LINK_PROPERTIES:
        objects = list(corpus_graph.objects(None, predicate))
        assert objects, predicate
        assert all(isinstance(node, URIRef) for node in objects), predicate
    assert (
        URIRef("https://example.org/weft/profile-corpus/requirement/SYS-001"),
        PROFILE_PROPERTY.decidedBy,
        URIRef("https://example.org/weft/decision/0008"),
    ) in corpus_graph


def profile_holders(graph):
    owner_properties = (
        vocabulary.TOOLKIT_PROPERTY.owningRelationship,
        vocabulary.TOOLKIT_PROPERTY.owningRelatedElement,
    )
    node = graph.value(None, vocabulary.TOOLKIT_PROPERTY.qualifiedName, Literal(profile.PACKAGE))
    holders = set()
    while node is not None:
        node = next(
            (owner for predicate in owner_properties for owner in graph.objects(node, predicate)),
            None,
        )
        if node is not None:
            holders.add(node)
    return holders


def test_the_profiles_elements_have_one_iri_in_every_project(library, tmp_path):
    profile_bases = read_configuration(profile.CONFIGURATION).library_bases
    graphs = []
    for base in (BASE, "https://example.org/another-project/"):
        directory = tmp_path / base.rstrip("/").rsplit("/", 1)[1]
        directory.mkdir()
        configuration = Configuration(base, profile_bases, {"test": TEST_BASE})
        graphs.append(derive_text(directory, library, TRACED, configuration)[1])
    definitions = [
        set(graph.subjects(vocabulary.TOOLKIT_PROPERTY.qualifiedName, Literal(profile.TRACE_LINKS)))
        for graph in graphs
    ]
    assert definitions[0] == definitions[1]
    assert len(definitions[0]) == 1
    assert str(next(iter(definitions[0]))).startswith(vocabulary.PROFILE_BASE)
    holders = [profile_holders(graph) for graph in graphs]
    assert holders[0] == holders[1]
    assert {graphs[0].value(node, RDF.type) for node in holders[0]} == {
        URIRef(f"{SYSML}Namespace"),
        URIRef(f"{SYSML}OwningMembership"),
    }
    assert all(str(node).startswith(vocabulary.PROFILE_BASE) for node in holders[0])


def test_a_key_of_an_unconfigured_kind_names_the_setting(library, tmp_path):
    with pytest.raises(ConfigurationError, match=r'key-kind\."test"\.base is not set'):
        derive_text(tmp_path, library, TRACED, project_configuration())


@pytest.mark.parametrize("key", ["no-kind", ":empty-kind", "empty-identifier:"])
def test_a_key_not_of_the_form_kind_identifier_fails(key):
    with pytest.raises(DerivationError, match="not of the form kind:identifier"):
        resolve_key(key, Configuration(key_bases={"no-kind": TEST_BASE}), "here")


def test_a_trace_feature_the_profile_does_not_define_fails():
    def element(metaclass, **properties):
        identifier = str(uuid.uuid4())
        return {"@id": identifier, "@type": metaclass, "elementId": identifier, **properties}

    definition = element("MetadataDefinition", qualifiedName=profile.TRACE_LINKS)
    feature = element("ReferenceUsage", name="satisfiedBy", ownedRelationship=[])
    usage = element(
        "MetadataUsage",
        metadataDefinition={"@id": definition["@id"]},
        annotatedElement=[],
        ownedFeature=[{"@id": feature["@id"]}],
    )
    with pytest.raises(DerivationError, match=r"TraceLinks\.satisfiedBy .* is not a feature"):
        trace_links([definition, feature, usage], {}, Configuration())


def test_the_corpus_uses_every_stereotype_and_trace_property(corpus_elements):
    definitions = {
        element["qualifiedName"]
        for element in corpus_elements
        if element["@type"] == "MetadataDefinition"
        and element["qualifiedName"].startswith(f"{profile.PACKAGE}::")
    }
    unused = {
        definition for definition in definitions if not annotated(corpus_elements, definition)
    }
    assert definitions and not unused
    index = by_id(corpus_elements)
    used = {
        index[feature["@id"]]["name"]
        for usage in metadata_usages(corpus_elements, profile.TRACE_LINKS)
        for feature in usage["ownedFeature"]
    }
    assert used == set(profile.TRACE_PROPERTIES)


def test_the_corpus_uses_each_kind_of_bearer_value(corpus_elements):
    index = by_id(corpus_elements)
    lists = []
    for usage in metadata_usages(corpus_elements, f"{profile.PACKAGE}::Component"):
        for owned in usage["ownedFeature"]:
            lists.append(
                [
                    value.get("qualifiedName")
                    for value in referents(feature_value(index[owned["@id"]], index), index)
                ]
            )
    values = {value for bearers in lists for value in bearers}
    assert {"WeftProfile::material", "WeftProfile::information"} <= values
    assert any(not value.startswith("WeftProfile::") for value in values)
    assert any(len(bearers) > 1 for bearers in lists)


def test_the_corpus_has_an_interface_element_of_each_row_of_decision_0006(corpus_elements):
    rows = {
        (element["@type"].endswith("Definition"), bool(element.get("isIndividual")))
        for element in annotated(corpus_elements, f"{profile.PACKAGE}::Interface")
    }
    assert rows == {(True, False), (False, False), (True, True), (False, True)}


def test_the_corpus_has_the_requirements_decision_0008_lists(corpus_elements):
    index = by_id(corpus_elements)
    linked = {
        "satisfy": {
            identifier
            for element in corpus_elements
            for identifier in identifiers(element.get("satisfiedRequirement"))
        },
        "verify": {
            identifier
            for element in corpus_elements
            for identifier in identifiers(element.get("verifiedRequirement"))
        },
        "derivation": {
            feature["@id"]
            for element in corpus_elements
            if element["@type"] == "ConnectionUsage"
            for feature in element["relatedFeature"]
        },
        "dependency": {
            target["@id"]
            for element in corpus_elements
            if element["@type"] == "Dependency"
            for target in element["client"] + element["supplier"]
        },
        "trace metadata": {
            element["@id"] for element in annotated(corpus_elements, profile.TRACE_LINKS)
        },
    }
    for kind, linked_ids in linked.items():
        assert any(
            index[identifier]["@type"] == "RequirementUsage"
            and index[identifier].get("declaredShortName")
            for identifier in linked_ids
        ), kind
    assert any(element["@type"] == "RequirementDefinition" for element in corpus_elements)
    assert any(
        element["@type"] == "RequirementUsage"
        and not element.get("declaredShortName")
        and index[element["owningNamespace"]["@id"]]["@type"] == "RequirementUsage"
        for element in corpus_elements
    )


def test_every_shape_states_a_severity():
    shapes = profile.shapes()
    declared = set(shapes.subjects(RDF.type, SH.NodeShape)) | set(shapes.subjects(SH.path, None))
    declared |= set(shapes.objects(None, SH.qualifiedValueShape))
    assert declared
    assert [shape for shape in declared if shapes.value(shape, SH.severity) is None] == []


def test_every_violation_shape_targets_the_corpus_and_the_corpus_conforms(corpus_graph):
    shapes = profile.shapes()
    violation_shapes = [
        shape
        for shape in shapes.subjects(RDF.type, SH.NodeShape)
        if shapes.value(shape, SH.severity) == SH.Violation
    ]
    assert violation_shapes
    for shape in violation_shapes:
        assert shape_targets(shapes, shape, corpus_graph), shape
    conforms, report = shape_validation(corpus_graph)
    assert conforms, results(report)
    assert results(report) == set()


def test_the_shapes_report_each_broken_rule(library, tmp_path):
    elements, graph = derive_text(tmp_path, library, BROKEN, project_configuration())
    conforms, report = shape_validation(graph)
    assert not conforms
    linked = element_iri(elements, "Broken::linkedNoShortName")
    assert results(report) == {
        (SH.Violation, element_iri(elements, "Broken::NoShortName"), STEREOTYPE_MESSAGE),
        (SH.Violation, component_usage_iri(elements, "Broken::NoBearer"), BEARER_MESSAGE),
        (SH.Violation, linked, LINKED_MESSAGE),
        (SH.Warning, linked, SHORT_NAME_MESSAGE),
        (SH.Warning, linked, METHOD_MESSAGE),
        (SH.Warning, linked, CASE_MESSAGE),
        (SH.Warning, f"{BASE}requirement/B-2", DOCUMENTATION_MESSAGE),
        (SH.Warning, f"{BASE}requirement/B-2", METHOD_MESSAGE),
        (SH.Warning, f"{BASE}requirement/B-2", CASE_MESSAGE),
    }


def test_each_link_decision_0008_lists_requires_a_short_name(library, tmp_path):
    configuration = project_configuration(issue=TEST_BASE)
    elements, graph = derive_text(tmp_path, library, LINKED, configuration)
    _, report = shape_validation(graph)
    linked = [
        "satisfied",
        "verified",
        "derivedFrom",
        "derivative",
        "refined",
        "traced",
        "projectTraced",
        "annotated",
        "specialized",
        "tracedConcern",
    ]
    assert foci(report, SH.Violation, LINKED_MESSAGE) == {
        element_iri(elements, f"Linked::{name}") for name in linked
    }


def test_a_specialization_of_trace_links_emits_its_trace_triples(library, tmp_path):
    configuration = project_configuration(issue=TEST_BASE)
    elements, graph = derive_text(tmp_path, library, LINKED, configuration)
    assert set(graph.subject_objects(OSLC_RM.trackedBy)) == {
        (URIRef(element_iri(elements, "Linked::annotated")), URIRef(f"{TEST_BASE}1")),
        (URIRef(element_iri(elements, "Linked::specialized")), URIRef(f"{TEST_BASE}2")),
    }


def test_a_key_bound_in_a_specialization_of_trace_links_is_emitted(library, tmp_path):
    text = """
    package Inherited {
        private import WeftProfile::*;
        metadata def IssueLinks :> TraceLinks { :>> trackedBy default = "issue:7"; }
        metadata def ImplementedIssueLinks :> IssueLinks { :>> implementedBy = "issue:8"; }
        metadata def ReplacedIssueLinks :> IssueLinks { :>> trackedBy = "issue:9"; }
        metadata def RequirementLinks :> TraceLinks {
            :> annotatedElement : SysML::RequirementUsage;
            :>> trackedBy = ("issue:10", "issue:11");
        }
        requirement <'I-1'> inherited { @IssueLinks; }
        requirement <'I-2'> twoLevels { @ImplementedIssueLinks; }
        requirement <'I-3'> replacedByDefinition { @ReplacedIssueLinks; }
        requirement <'I-4'> replacedByUsage { @IssueLinks { :>> trackedBy = "issue:12"; } }
        requirement <'I-5'> restricted { @RequirementLinks; }
    }
    """
    assert check([profile.source(), ("inherited.sysml", text)], library) == []
    _, graph = derive_text(tmp_path, library, text, project_configuration(issue=TEST_BASE))
    emitted = {
        (subject, predicate, target)
        for predicate in profile.LINK_PROPERTIES
        for subject, target in graph.subject_objects(predicate)
    }
    expected = [
        ("I-1", OSLC_RM.trackedBy, "7"),
        ("I-2", OSLC_RM.trackedBy, "7"),
        ("I-2", OSLC_RM.implementedBy, "8"),
        ("I-3", OSLC_RM.trackedBy, "9"),
        ("I-4", OSLC_RM.trackedBy, "12"),
        ("I-5", OSLC_RM.trackedBy, "10"),
        ("I-5", OSLC_RM.trackedBy, "11"),
    ]
    assert emitted == {
        (URIRef(f"{BASE}requirement/{name}"), predicate, URIRef(f"{TEST_BASE}{key}"))
        for name, predicate, key in expected
    }


def test_the_most_specific_definition_binding_a_trace_feature_gives_its_keys(library, tmp_path):
    text = """
    package Depth {
        private import WeftProfile::*;
        metadata def Near :> TraceLinks { :>> trackedBy default = "issue:1"; }
        metadata def Far :> TraceLinks { :>> trackedBy default = "issue:2"; }
        metadata def Agreeing :> TraceLinks { :>> trackedBy default = "issue:1"; }
        metadata def Agreed :> Near, Agreeing;
        metadata def Tied :> Near, Far;
        metadata def Untied :> Tied {
            attribute trackedBy :>> Near::trackedBy, Far::trackedBy default = "issue:3";
        }
        metadata def General :> TraceLinks { :>> trackedBy default = "issue:4"; }
        metadata def Specific :> General { :>> trackedBy default = "issue:5"; }
        metadata def Middle :> Specific;
        metadata def Shortcut :> Middle, General;
        requirement <'D-1'> agreed { @Agreed; }
        requirement <'D-2'> untiedByDefinition { @Untied; }
        requirement <'D-3'> unboundByUsage { @Near { :>> trackedBy; } }
        requirement <'D-4'> specificFarther { @Shortcut; }
    }
    """
    assert check([profile.source(), ("depth.sysml", text)], library) == []
    _, graph = derive_text(tmp_path, library, text, project_configuration(issue=TEST_BASE))
    expected = {"D-1": "1", "D-2": "3", "D-3": "1", "D-4": "5"}
    assert set(graph.subject_objects(OSLC_RM.trackedBy)) == {
        (URIRef(f"{BASE}requirement/{name}"), URIRef(f"{TEST_BASE}{key}"))
        for name, key in expected.items()
    }


UNRELATED = """
package Unrelated {
    private import WeftProfile::*;
    metadata def A :> TraceLinks { :>> trackedBy default = "issue:1"; }
    metadata def B :> TraceLinks { :>> trackedBy default = "issue:2"; }
    metadata def BetweenB :> B;
    metadata def Level :> A, B;
    metadata def NearFirst :> A, BetweenB;
    metadata def NearLast :> BetweenB, A;
    requirement <'U-1'> r { @%s; }
}
"""


@pytest.mark.parametrize("definition", ["Level", "NearFirst", "NearLast"])
def test_unrelated_definitions_that_bind_different_keys_fail(library, tmp_path, definition):
    text = UNRELATED % definition
    assert check([profile.source(), ("unrelated.sysml", text)], library) == []
    with pytest.raises(
        DerivationError,
        match=r"TraceLinks\.trackedBy on the metadata usage on Unrelated::r is bound to different "
        r"keys by Unrelated::A and Unrelated::B, neither of which specializes the other",
    ):
        derive_text(tmp_path, library, text, project_configuration(issue=TEST_BASE))


def test_each_unrelated_definition_is_compared(library, tmp_path):
    text = """
    package Three {
        private import WeftProfile::*;
        metadata def A :> TraceLinks { :>> trackedBy default = "issue:1"; }
        metadata def B :> TraceLinks { :>> trackedBy default = "issue:1"; }
        metadata def C :> TraceLinks { :>> trackedBy default = "issue:2"; }
        metadata def All :> A, B, C;
        requirement <'T-1'> r { @All; }
    }
    """
    assert check([profile.source(), ("three.sysml", text)], library) == []
    with pytest.raises(
        DerivationError,
        match=r"keys by Three::A and Three::C, neither of which specializes the other",
    ):
        derive_text(tmp_path, library, text, project_configuration(issue=TEST_BASE))


def test_definitions_in_a_cycle_that_bind_different_keys_fail(library, tmp_path):
    from weft.toolkit import full_json

    text = """
    package Loop {
        private import WeftProfile::*;
        metadata def A :> TraceLinks, B { :>> trackedBy default = "issue:1"; }
        metadata def B :> TraceLinks, A { :>> trackedBy default = "issue:2"; }
        requirement <'L-1'> r { @A; }
    }
    """
    source = tmp_path / "loop.sysml"
    source.write_text(text, encoding="utf-8")
    elements = full_json(tmp_path, [source], library, [profile.source()])
    with pytest.raises(
        DerivationError,
        match=r"keys by Loop::A and Loop::B, which specialize each other through a cycle",
    ):
        derive(elements, project_configuration(issue=TEST_BASE))


def test_unrelated_definitions_that_bind_the_same_keys_agree(library, tmp_path):
    text = """
    package Agree {
        private import WeftProfile::*;
        metadata def Forward :> TraceLinks { :>> trackedBy default = ("issue:1", "issue:2"); }
        metadata def Backward :> TraceLinks { :>> trackedBy default = ("issue:2", "issue:1"); }
        metadata def Reordered :> Forward, Backward;
        metadata def Once :> TraceLinks { :>> trackedBy default = "issue:3"; }
        metadata def Twice :> TraceLinks { :>> trackedBy default = ("issue:3", "issue:3"); }
        metadata def Repeated :> Once, Twice;
        metadata def Shallow :> TraceLinks { :>> trackedBy default = "issue:4"; }
        metadata def Deep :> TraceLinks { :>> trackedBy default = "issue:4"; }
        metadata def BetweenDeep :> Deep;
        metadata def Uneven :> Shallow, BetweenDeep;
        requirement <'S-1'> reordered { @Reordered; }
        requirement <'S-2'> repeated { @Repeated; }
        requirement <'S-3'> uneven { @Uneven; }
    }
    """
    assert check([profile.source(), ("agree.sysml", text)], library) == []
    _, graph = derive_text(tmp_path, library, text, project_configuration(issue=TEST_BASE))
    expected = [("S-1", "1"), ("S-1", "2"), ("S-2", "3"), ("S-3", "4")]
    assert set(graph.subject_objects(OSLC_RM.trackedBy)) == {
        (URIRef(f"{BASE}requirement/{name}"), URIRef(f"{TEST_BASE}{key}")) for name, key in expected
    }


def test_a_usage_value_replaces_the_value_of_every_definition(library, tmp_path):
    text = """
    package Replacing {
        private import WeftProfile::*;
        metadata def A :> TraceLinks { :>> trackedBy default = "issue:1"; }
        metadata def B :> TraceLinks { :>> trackedBy default = "issue:2"; }
        metadata def Level :> A, B;
        metadata def General :> TraceLinks { :>> trackedBy default = "issue:3"; }
        metadata def Specific :> General { :>> trackedBy default = "issue:4"; }
        metadata def Middle :> Specific;
        metadata def Shortcut :> Middle, General;
        requirement <'V-1'> overUnrelated { @Level { :>> A::trackedBy = "issue:5"; } }
        requirement <'V-2'> overSpecific { @Shortcut { :>> trackedBy = "issue:6"; } }
    }
    """
    assert check([profile.source(), ("replacing.sysml", text)], library) == []
    _, graph = derive_text(tmp_path, library, text, project_configuration(issue=TEST_BASE))
    expected = {"V-1": "5", "V-2": "6"}
    assert set(graph.subject_objects(OSLC_RM.trackedBy)) == {
        (URIRef(f"{BASE}requirement/{name}"), URIRef(f"{TEST_BASE}{key}"))
        for name, key in expected.items()
    }


def test_the_trace_kind_in_a_dependency_body_derives_as_the_prefix_form(library, tmp_path):
    text = """
    package Kind {
        private import WeftProfile::*;
        requirement <'K-1'> source;
        requirement <'K-2'> target;
        %s
    }
    """
    graphs: list[Graph] = []
    for form in ("#trace dependency source to target;", "dependency source to target { @Trace; }"):
        directory = tmp_path / str(len(graphs))
        directory.mkdir()
        elements, graph = derive_text(directory, library, text % form, project_configuration())
        (dependency,) = annotated(elements, f"{profile.PACKAGE}::Trace")
        assert dependency["@type"] == "Dependency"
        graphs.append(graph)
    assert isomorphic(*graphs)


class LookedUpOnce(Mapping):
    def __init__(self, mapping):
        self.mapping = mapping
        self.seen = set()

    def __getitem__(self, key):
        assert key not in self.seen, f"{key} was looked up twice"
        self.seen.add(key)
        return self.mapping[key]

    def __iter__(self):
        return iter(self.mapping)

    def __len__(self):
        return len(self.mapping)


def test_a_cyclic_specialization_of_trace_links_is_traversed_once(library, tmp_path):
    from weft.toolkit import full_json

    text = """
    package Cycle {
        private import WeftProfile::*;
        metadata def A :> TraceLinks, B { :>> trackedBy default = "issue:1"; }
        metadata def B :> A;
        requirement <'C-1'> cyclic { @A; }
    }
    """
    assert any(
        "circular" in finding
        for finding in check([profile.source(), ("cycle.sysml", text)], library)
    )
    source = tmp_path / "cycle.sysml"
    source.write_text(text, encoding="utf-8")
    elements = full_json(tmp_path, [source], library, [profile.source()])
    (usage,) = metadata_usages(elements, "Cycle::A")
    features = trace_features(
        usage,
        specializations(elements, profile.TRACE_LINKS),
        LookedUpOnce(superclassifiers(elements)),
        by_id(elements),
    )
    assert [(feature["name"], owner) for feature, owner in features] == [("trackedBy", "Cycle::A")]
    graph = derive(elements, project_configuration(issue=TEST_BASE))
    assert set(graph.subject_objects(OSLC_RM.trackedBy)) == {
        (URIRef(f"{BASE}requirement/C-1"), URIRef(f"{TEST_BASE}1"))
    }


def test_a_specializations_own_feature_fails_the_derivation_only_with_a_value(library, tmp_path):
    text = """
    package Own {
        private import WeftProfile::*;
        metadata def Noted :> TraceLinks { attribute note : ScalarValues::String; }
        requirement <'N-1'> noted { @Noted { trackedBy = "issue:1"; } }
    }
    """
    configuration = project_configuration(issue=TEST_BASE)
    assert check([profile.source(), ("own.sysml", text)], library) == []
    _, graph = derive_text(tmp_path, library, text, configuration)
    assert set(graph.subject_objects(OSLC_RM.trackedBy)) == {
        (URIRef(f"{BASE}requirement/N-1"), URIRef(f"{TEST_BASE}1"))
    }
    valued = text.replace("ScalarValues::String;", 'ScalarValues::String default = "x";')
    assert check([profile.source(), ("own.sysml", valued)], library) == []
    with pytest.raises(DerivationError, match=r"TraceLinks\.note on Own::Noted is not a feature"):
        derive_text(tmp_path, library, valued, configuration)


@pytest.mark.parametrize("value", ["()", "null", '("issue:13", null)'])
def test_an_empty_trace_value_holds_no_key(library, tmp_path, value):
    text = f"""
    package Empty {{
        private import WeftProfile::*;
        requirement <'E-1'> untracked {{ @TraceLinks {{ trackedBy = {value}; }} }}
    }}
    """
    assert check([profile.source(), ("empty.sysml", text)], library) == []
    _, graph = derive_text(tmp_path, library, text, project_configuration(issue=TEST_BASE))
    keys = set(graph.objects(URIRef(f"{BASE}requirement/E-1"), OSLC_RM.trackedBy))
    assert keys == ({URIRef(f"{TEST_BASE}13")} if "issue" in value else set())


def test_trace_links_about_several_elements_link_each_of_them(library, tmp_path):
    text = """
    package Several {
        private import WeftProfile::*;
        requirement <'A-1'> pumpMass;
        requirement <'A-2'> motorMass;
        metadata TraceLinks about pumpMass, motorMass { trackedBy = "issue:3"; }
    }
    """
    _, graph = derive_text(tmp_path, library, text, project_configuration(issue=TEST_BASE))
    assert set(graph.subject_objects(OSLC_RM.trackedBy)) == {
        (URIRef(f"{BASE}requirement/{name}"), URIRef(f"{TEST_BASE}3")) for name in ("A-1", "A-2")
    }


def test_a_test_key_on_a_verification_case_links_the_case_by_uses_test_script(library, tmp_path):
    text = """
    package Checked {
        private import WeftProfile::*;
        requirement <'C-1'> mass;
        verification def MassCheck {
            @TraceLinks { validatedBy = "test:definition"; }
        }
        verification massChecks {
            @TraceLinks { validatedBy = ("test:usage", "test:other"); }
        }
        metadata TraceLinks about mass, massChecks { validatedBy = "test:shared"; }
    }
    """
    assert check([profile.source(), ("checked.sysml", text)], library) == []
    elements, graph = derive_text(tmp_path, library, text, project_configuration(test=TEST_BASE))
    definition = URIRef(element_iri(elements, "Checked::MassCheck"))
    usage = URIRef(element_iri(elements, "Checked::massChecks"))
    requirement = URIRef(f"{BASE}requirement/C-1")
    assert set(graph.subject_objects(profile.CASE_TEST_PROPERTY)) == {
        (definition, URIRef(f"{TEST_BASE}definition")),
        (usage, URIRef(f"{TEST_BASE}usage")),
        (usage, URIRef(f"{TEST_BASE}other")),
        (usage, URIRef(f"{TEST_BASE}shared")),
    }
    assert set(graph.subject_objects(OSLC_RM.validatedBy)) == {
        (requirement, URIRef(f"{TEST_BASE}shared"))
    }


def test_a_component_without_a_referenced_bearer_value_is_reported(library, tmp_path):
    elements, graph = derive_text(tmp_path, library, STEREOTYPED, project_configuration())
    _, report = shape_validation(graph)
    assert foci(report, SH.Violation, BEARER_MESSAGE) == {
        component_usage_iri(elements, f"Stereotyped::{name}")
        for name in ("EmptyBearer", "NullBearer", "SpecializedNoBearer")
    }
    assert foci(report, SH.Violation, BEARER_KIND_MESSAGE) == {
        component_usage_iri(elements, f"Stereotyped::{name}")
        for name in ("StringBearer", "StringReference", "StringList", "MixedList", "Sum")
    }


def test_the_most_specific_bearer_binding_replaces_every_one_it_specializes(library, tmp_path):
    assert check([profile.source(), ("replaced.sysml", REPLACED)], library) == []
    elements, graph = derive_text(tmp_path, library, REPLACED, project_configuration())
    _, report = shape_validation(graph)
    assert results(report) == {
        (SH.Violation, component_usage_iri(elements, f"Replaced::{name}"), message)
        for name, message in (
            ("Emptied", BEARER_MESSAGE),
            ("Nulled", BEARER_MESSAGE),
            ("EmptiedByDefinition", BEARER_MESSAGE),
            ("Unset", BEARER_KIND_MESSAGE),
        )
    }


def bearer_shapes(shape):
    """Return the profile's prefix declarations with ``shape`` as the only shape."""
    return profile.shapes().cbd(URIRef(str(vocabulary.SHAPES))) + shape


def bearer_formulations():
    """Return the profile's ``wsh:ComponentBearerShape`` and its reference formulation,
    each with the profile's prefix declarations."""
    shapes = profile.shapes()
    return (
        bearer_shapes(shapes.cbd(vocabulary.SHAPES.ComponentBearerShape)),
        bearer_shapes(Graph().parse(REFERENCE_BEARER_SHAPE, format="turtle")),
    )


def bearer_reports(graph, formulations=None):
    """Return the results of the profile's ``wsh:ComponentBearerShape`` and of its
    reference formulation on ``graph``, each as a sorted list of result terms.
    ``formulations`` is the pair :func:`bearer_formulations` returns."""
    reports = []
    for shape in formulations or bearer_formulations():
        _, report, _ = validate(graph, shacl_graph=shape, advanced=True, allow_infos=True)
        reports.append(
            sorted(
                tuple(report.value(result, term) for term in RESULT_TERMS)
                for result in report.subjects(RDF.type, SH.ValidationResult)
            )
        )
    return reports


RANDOM = Namespace("urn:weft:random:")
TK = vocabulary.TOOLKIT_PROPERTY


def random_bearer_graph(rng, size):
    """Return a graph of ``size`` nodes joined at random by the predicates
    ``wsh:ComponentBearerShape`` reads, with specializations of ``Component`` and
    metadata usages that bind ``bearer`` features."""
    graph = Graph()
    graph.add((RANDOM.Component, TK.qualifiedName, Literal("WeftProfile::Component")))
    graph.add((RANDOM.BearerKind, TK.qualifiedName, Literal("WeftProfile::BearerKind")))
    graph.add((RANDOM.material, RDF.type, URIRef(f"{SYSML}EnumerationUsage")))
    graph.add((RANDOM.material, TK.type, RANDOM.BearerKind))
    definitions = [RANDOM[f"n{index}"] for index in range(size)]
    nodes = [*definitions, RANDOM.Component, RANDOM.BearerKind, RANDOM.material]
    predicates = [
        TK.ownedFeature,
        TK.featureWithValue,
        TK.value,
        TK.input,
        TK.metadataDefinition,
        TK.subclassifier,
        TK.superclassifier,
        TK.referent,
        TK.type,
    ]
    for _ in range(rng.randint(size, 4 * size)):
        graph.add((rng.choice(nodes), rng.choice(predicates), rng.choice(nodes)))
    for index in range(rng.randint(1, size)):
        specialization = RANDOM[f"specialization{index}"]
        graph.add((specialization, TK.subclassifier, rng.choice(definitions)))
        supertypes = [*definitions, RANDOM.Component, RANDOM.Component, RANDOM.Component]
        graph.add((specialization, TK.superclassifier, rng.choice(supertypes)))
    for index in range(rng.randint(1, 3)):
        usage = RANDOM[f"usage{index}"]
        graph.add((usage, RDF.type, URIRef(f"{SYSML}MetadataUsage")))
        graph.add((usage, TK.metadataDefinition, rng.choice(definitions)))
        for feature_index in range(rng.randint(0, size)):
            feature = RANDOM[f"feature{index}_{feature_index}"]
            binding = RANDOM[f"binding{index}_{feature_index}"]
            graph.add((rng.choice([*definitions, usage, usage]), TK.ownedFeature, feature))
            graph.add((feature, TK.name, Literal("bearer" if rng.random() < 0.8 else "kind")))
            graph.add((binding, TK.featureWithValue, feature))
            if rng.random() < 0.8:
                graph.add((binding, TK.value, rng.choice(nodes)))
    for node in definitions:
        if rng.random() < 0.25:
            graph.add((node, TK.name, Literal("bearer")))
        if rng.random() < 0.3:
            graph.add((node, RDF.type, URIRef(f"{SYSML}MetadataUsage")))
        kind = rng.random()
        if kind < 0.1:
            graph.add((node, RDF.type, URIRef(f"{SYSML}NullExpression")))
        elif kind < 0.25:
            graph.add((node, RDF.type, URIRef(f"{SYSML}OperatorExpression")))
            graph.add((node, TK.operator, Literal(",")))
        elif kind < 0.45:
            graph.add((node, RDF.type, URIRef(f"{SYSML}FeatureReferenceExpression")))
    return graph


def test_the_bearer_shape_reports_what_its_reference_formulation_reports_on_random_graphs():
    formulations = bearer_formulations()
    rng = random.Random(1307)
    reported = 0
    messages = set()
    for _ in range(200):
        profiled, reference = bearer_reports(random_bearer_graph(rng, 6), formulations)
        assert profiled == reference
        reported += bool(profiled)
        messages |= {str(row[RESULT_TERMS.index(SH.resultMessage)]) for row in profiled}
    assert reported >= 50
    assert messages == {BEARER_MESSAGE, BEARER_KIND_MESSAGE}


@pytest.mark.parametrize("model", ["corpus_graph", "model_graph"])
def test_the_bearer_shape_reports_what_its_reference_formulation_reports_on_each_model(
    request, model
):
    profiled, reference = bearer_reports(request.getfixturevalue(model))
    assert profiled == reference


@pytest.mark.parametrize("directory", ["gaps", "report-cases"])
def test_the_bearer_shape_reports_what_its_reference_formulation_reports_on_test_models(
    library, directory
):
    from weft.toolkit import export

    root = DATA / directory
    configuration = read_configuration(root / "weft.toml", profile.CONFIGURATION)
    exported = export(root, model_sources(root), library, [profile.source()])
    profiled, reference = bearer_reports(derive(exported.elements, configuration))
    assert profiled == reference


def test_the_bearer_shape_reports_what_its_reference_formulation_reports_on_each_fixture(
    library, tmp_path
):
    messages = set()
    for index, text in enumerate((BROKEN, STEREOTYPED, REPLACED, TANGLED)):
        directory = tmp_path / str(index)
        directory.mkdir()
        _, graph = derive_text(directory, library, text, project_configuration())
        profiled, reference = bearer_reports(graph)
        assert profiled == reference
        messages |= {str(row[RESULT_TERMS.index(SH.resultMessage)]) for row in profiled}
    assert messages == {BEARER_MESSAGE, BEARER_KIND_MESSAGE}


def test_the_most_specific_bearer_binding_of_unrelated_definitions(library, tmp_path):
    assert check([profile.source(), ("tangled.sysml", TANGLED)], library) == []
    elements, graph = derive_text(tmp_path, library, TANGLED, project_configuration())
    _, report = shape_validation(graph)
    assert foci(report, SH.Violation, BEARER_MESSAGE) == set()
    assert foci(report, SH.Violation, BEARER_KIND_MESSAGE) == {
        component_usage_iri(elements, f"Tangled::{name}") for name in ("BothUnrelated", "Nested")
    }


def test_the_pump_models_only_violations_are_its_two_unnamed_verified_requirements(
    model_elements, model_graph
):
    _, report = shape_validation(model_graph)
    violations = {row for row in results(report) if row[0] == SH.Violation}
    objective = "PumpLibrary::PumpSystemAcceptance::acceptanceObjective"
    assert violations == {
        (
            SH.Violation,
            f"https://example.org/pump-library/element/{element['elementId']}",
            LINKED_MESSAGE,
        )
        for element in model_elements
        if element.get("qualifiedName")
        in (f"{objective}::maxPressureVerdict", f"{objective}::responseTimeVerdict")
    }
    assert len(violations) == 2


def test_every_stereotype_and_a_specialization_of_one_requires_a_short_name(library, tmp_path):
    elements, graph = derive_text(tmp_path, library, STEREOTYPED, project_configuration())
    _, report = shape_validation(graph)
    assert foci(report, SH.Violation, STEREOTYPE_MESSAGE) == {
        element_iri(elements, f"Stereotyped::{name}")
        for name in ("NoShortNamePort", "NoShortNameAction", "SpecializedComponent")
    }


def test_the_toolkit_rejects_a_stereotype_or_the_trace_kind_on_another_metaclass(library):
    findings = check([profile.source(), ("misapplied.sysml", MISAPPLIED)], library)
    assert findings == [
        f"misapplied.sysml:{line}: The annotated element's metaclass does not conform to "
        "annotatedElement's type [validateMetadataFeatureAnnotatedElement]"
        for line in ("4:21", "7:21")
    ]


def test_a_requirement_without_a_verification_method_is_named(library, tmp_path):
    elements, graph = derive_text(tmp_path, library, BROKEN, project_configuration())
    _, report = shape_validation(graph)
    assert foci(report, SH.Warning, METHOD_MESSAGE) == {
        element_iri(elements, "Broken::linkedNoShortName"),
        f"{BASE}requirement/B-2",
    }


def test_a_method_on_the_definition_the_objective_or_a_case_usage_counts(library, tmp_path):
    elements, graph = derive_text(tmp_path, library, METHODS, project_configuration())
    _, report = shape_validation(graph)
    assert foci(report, SH.Warning, METHOD_MESSAGE) == {element_iri(elements, "Methods::noMethod")}


def test_a_requirement_no_case_verifies_is_named(library, tmp_path):
    elements, graph = derive_text(tmp_path, library, BROKEN, project_configuration())
    _, report = shape_validation(graph)
    assert foci(report, SH.Warning, CASE_MESSAGE) == {
        element_iri(elements, "Broken::linkedNoShortName"),
        f"{BASE}requirement/B-2",
    }


def test_a_requirement_without_a_short_name_is_warned_of(library, tmp_path):
    elements, graph = derive_text(tmp_path, library, BROKEN, project_configuration())
    _, report = shape_validation(graph)
    assert foci(report, SH.Warning, SHORT_NAME_MESSAGE) == {
        element_iri(elements, "Broken::linkedNoShortName")
    }


def test_a_nested_requirement_without_a_short_name_is_part_of_its_owners_statement(
    library, tmp_path
):
    elements, graph = derive_text(tmp_path, library, NESTED, project_configuration())
    _, report = shape_validation(graph)
    nested = {
        element_iri(elements, f"Nested::{name}")
        for name in (
            "Budget::inDefinition",
            "total::inUsage",
            "total::inUsageConcern",
            "noise::inConcern",
        )
    }
    assert len(nested) == 4
    thread = {f"{BASE}requirement/{name}" for name in ("N-1", "N-2", "N-3")}
    assert results(report) == {
        (SH.Warning, focus, message)
        for focus in thread
        for message in (METHOD_MESSAGE, CASE_MESSAGE)
    }


def test_the_thread_requirement_shapes_select_the_same_requirements():
    shapes = profile.shapes()
    queries = {
        str(shapes.value(shapes.value(vocabulary.SHAPES[name], SH.target), SH.select))
        for name in THREAD_REQUIREMENT_SHAPES
    }
    assert len(queries) == 1


def test_the_shapes_take_weft_namespaces_from_the_one_definition():
    text = profile.SHAPES.read_text(encoding="utf-8")
    shapes = Graph().parse(data=text, format="turtle")
    assert dict(shapes.namespaces())["tk"] == URIRef(str(vocabulary.TOOLKIT_PROPERTY))
    assert dict(shapes.namespaces())["wsh"] == URIRef(str(vocabulary.SHAPES))
    iris = {node for triple in shapes for node in triple if isinstance(node, URIRef)}
    foreign = {
        iri for iri in iris if not str(iri).startswith((vocabulary.NAMESPACE, *EXTERNAL_NAMESPACES))
    }
    assert foreign == set()
    assert VERIFICATION_METHOD in iris


@pytest.mark.parametrize(
    "definition",
    [VERIFICATION_METHOD, DERIVATION_METADATA, REFINEMENT],
    ids=["VerificationMethod", "DerivationMetadata", "Refinement"],
)
def test_the_standard_library_iris_the_shapes_name_occur_in_the_corpus(corpus_graph, definition):
    assert str(definition).removeprefix("urn:uuid:") in profile.SHAPES.read_text(encoding="utf-8")
    assert (None, vocabulary.TOOLKIT_PROPERTY.metadataDefinition, definition) in corpus_graph
