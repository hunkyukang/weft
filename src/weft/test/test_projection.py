"""The projection, its report graph, and their draft vocabulary (docs/SPEC.md R3.1 to R3.3)."""

import re
import shutil
import time
from pathlib import Path

import pytest
from rdflib import OWL, RDF, Graph, Literal, URIRef
from rdflib.namespace import Namespace
from rdflib.term import Node

from weft import profile, projection, report, vocabulary
from weft.configuration import CONFIGURATION_FILE, Configuration, read_configuration
from weft.normative import (
    derive,
    element_iris,
    escape_name,
    specializations,
    standard_library_iri,
)
from weft.profile import CASE_TEST_PROPERTY, LINK_PROPERTIES, TRACE_PROPERTIES
from weft.projection import ClaimVerdict
from weft.test._checkout import ROOT, needs_checkout
from weft.test._fprime import MAIN_INVENTORY, VERIFICATION_CASE, inventory_tests
from weft.test._model import CORPUS, model_sources
from weft.vocabulary import OSLC_RM, PROJECTION, TOOLKIT_PROPERTY

SYSML = Namespace("https://www.omg.org/spec/SysML/20250201/")
VOCABULARY_STATUS = URIRef("http://www.w3.org/2003/06/sw-vocab-status/ns#term_status")
BASE = "https://example.org/test/"
VERDICTS = {"satisfied", "violated", "undecided"}
REQUIREMENTS = {"RequirementUsage", "ConcernUsage"}
VERIFICATION_CASES = {"VerificationCaseUsage", "VerificationCaseDefinition"}
COMPONENT_STEREOTYPE = "WeftProfile::Component"
WEFT_NAMESPACES = (
    str(vocabulary.TOOLKIT_PROPERTY),
    str(vocabulary.PROFILE_PROPERTY),
    str(vocabulary.PROJECTION),
    str(vocabulary.SHAPES),
    str(vocabulary.DICTIONARY),
    str(vocabulary.TEST),
    str(vocabulary.ISSUE),
    str(vocabulary.MODEL),
    vocabulary.PROFILE_BASE,
)
IRI = re.compile(r"""https?://[^\s<>"']+""")
THREAD_QUERIES = ROOT / "queries"
DATA = Path(__file__).parent / "data"
REPORT_CASES = DATA / "report-cases"
GAPS = DATA / "gaps"
LABELS = {
    TOOLKIT_PROPERTY.declaredShortName: PROJECTION.shortName,
    TOOLKIT_PROPERTY.qualifiedName: PROJECTION.qualifiedName,
    TOOLKIT_PROPERTY.declaredName: PROJECTION.declaredName,
}
REPORT_TERMS = {
    "profile-corpus": {
        "thread requirements": {"SYS-001", "SYS-002", "SYS-003", "SYS-004", "SYS-005", "SYS-007"},
        "stereotyped parts": {"CMP-007", "CMP-008", "controller", "pump1", "pump2", "tank"},
        "methods": {
            ("SYS-001", "test"),
            ("SYS-002", "analyze"),
            ("SYS-003", "demo"),
            ("SYS-004", "test"),
            ("SYS-005", "inspect"),
            ("SYS-007", "inspect"),
        },
        "subrequirements": {
            ("motorShare", "SYS-001"),
            ("frame SYS-007", "SYS-005"),
            ("verify SYS-005", "PlantRequirements::CablingInspection::obj"),
            ("verify SYS-007", "PlantRequirements::CablingInspection::obj"),
            ("verify SYS-001", "PlantRequirements::MassAnalysis::obj"),
            ("verify SYS-002", "PlantRequirements::MassAnalysis::obj"),
            ("verify SYS-003", "PlantRequirements::TransferTest::obj"),
            ("verify SYS-004", "PlantRequirements::TransferTest::obj"),
        },
        "frames": {("SYS-005", "SYS-007")},
        "verifies": {
            ("VER-001", "SYS-005"),
            ("VER-001", "SYS-007"),
            ("VER-002", "SYS-001"),
            ("VER-002", "SYS-002"),
            ("VER-003", "SYS-003"),
            ("VER-003", "SYS-004"),
        },
        "case definitions": set(),
        "derivations": {(("SYS-001",), ("SYS-002",))},
        "trace links": {
            ("SYS-001", "trackedBy"),
            ("SYS-001", "implementedBy"),
            ("SYS-001", "validatedBy"),
            ("SYS-001", "decidedBy"),
            ("SYS-002", "trackedBy"),
        },
        "trace dependencies": {(("SYS-005",), ("SYS-003",))},
        "case subjects": set(),
        "case tests": {
            (
                "VER-003",
                "https://example.org/weft/profile-corpus/test/skid%2Etest_transfer%2Etest_transfer_rate",
            )
        },
    },
    "report-cases": {
        "thread requirements": {
            "1",
            "1.1",
            "C-0",
            "C-1",
            "C-2",
            "C-3",
            "CD-1.1",
            "D-1.1",
            "M-1",
            "M-2",
            "M-3",
            "M-4",
            "M-5",
            "M-6",
            "S-1",
            "S-2",
            "S-3",
            "U-1",
            "innerLimit",
            "noShortName",
        },
        "stereotyped parts": {"P-1", "noShortNamePump"},
        "methods": {
            ("M-1", "analyze"),
            ("M-2", "test"),
            ("M-3", "inspect"),
            ("M-4", "demo"),
            ("M-5", "analyze"),
            ("M-6", "analyze"),
            ("M-6", "test"),
            ("ReportCases::Analysis::obj", "analyze"),
            ("ReportCases::objectiveUsage::obj", "inspect"),
        },
        "subrequirements": {
            ("1", "S-1"),
            ("1.1", "1"),
            ("C-0", "S-1"),
            ("CD-1.1", "CD-1"),
            ("D-1.1", "D-1"),
            ("unnamedExposure", "CD-1"),
            ("unnamedPart", "S-1"),
            ("unnamedShare", "D-1"),
            ("frame C-1", "S-2"),
            ("frame C-2", "C-3"),
            ("frame C-3", "C-2"),
            ("verify M-2", "ReportCases::caseUsage::obj"),
            ("verify M-3", "ReportCases::objectiveUsage::obj"),
            ("verify M-4", "ReportCases::Demonstration::obj"),
            ("verify M-5", "ReportCases::Analysis::obj"),
        },
        "frames": {("C-2", "C-3"), ("C-3", "C-2"), ("S-1", "C-0"), ("S-2", "C-1")},
        "verifies": {("VC-1", "M-2"), ("VC-2", "M-3"), ("VD-3", "M-4"), ("VD-4", "M-5")},
        "case definitions": {("VC-3", "VD-3")},
        "derivations": set(),
        "trace links": set(),
        "trace dependencies": set(),
        "case subjects": set(),
        "case tests": set(),
    },
    "gaps": {
        "thread requirements": {
            "GAP-1",
            "GAP-2",
            "GAP-3",
            "GAP-4",
            "GAP-5",
            "GAP-6",
            "GAP-7",
            "GAP-8",
        },
        "stereotyped parts": {"CMP-1", "CMP-2", "CMP-3"},
        "methods": {
            ("GAP-1", "test"),
            ("GAP-2", "analyze"),
            ("GAP-3", "inspect"),
            ("GAP-4", "demo"),
            ("GAP-5", "analyze"),
            ("GAP-6", "test"),
            ("GAP-7", "inspect"),
            ("GAP-8", "test"),
        },
        "subrequirements": {
            ("GAP-2", "GAP-1"),
            *(
                (f"verify {requirement}", "GapFixture::Checks::obj")
                for requirement in (
                    "GAP-1",
                    "GAP-1.GAP-2",
                    "GAP-3",
                    "GAP-5",
                    "GAP-6",
                    "GAP-7",
                    "GAP-8",
                )
            ),
        },
        "frames": set(),
        "verifies": {
            ("VER-1", requirement)
            for requirement in ("GAP-1", "GAP-2", "GAP-3", "GAP-5", "GAP-6", "GAP-7", "GAP-8")
        },
        "case definitions": set(),
        "derivations": {(("GAP-1",), ("GAP-6",)), ((), ("GAP-7",))},
        "trace links": {
            ("GAP-1", "trackedBy"),
            ("GAP-1", "implementedBy"),
            ("GAP-1", "validatedBy"),
            ("GAP-2", "trackedBy"),
            ("GAP-3", "trackedBy"),
            ("GAP-4", "trackedBy"),
            ("GAP-6", "trackedBy"),
            ("GAP-6", "validatedBy"),
            ("GAP-7", "trackedBy"),
            ("GAP-8", "trackedBy"),
        },
        "trace dependencies": set(),
        "case subjects": set(),
        "case tests": set(),
    },
}
MEMBERSHIP_KEYWORDS = {
    "FramedConcernMembership": "frame",
    "RequirementVerificationMembership": "verify",
}
EXPECTED_COLUMNS = re.compile(r"^# Expected columns: (.+)$", re.MULTILINE)
PROJECTED_TERMS = {
    "pump-system": {
        "requirements": {"REQ-001", "REQ-002", "REQ-003", "REQ-004", "REQ-005", "REQ-006"},
        "components": {
            "CMP-3RD",
            "CMP-CTRL",
            "CMP-EMBD",
            "CMP-ENCL",
            "CMP-PUMP",
            "CMP-SENS",
            "CMP-SYS",
        },
        "claims": {
            ("REQ-001", "CMP-SYS", "undecided"),
            ("REQ-002", "CMP-SYS", "undecided"),
            ("REQ-003", "CMP-PUMP", "undecided"),
            ("REQ-004", "CMP-CTRL", "undecided"),
            ("REQ-005", "CMP-ENCL", "undecided"),
            ("REQ-006", "CMP-SYS", "undecided"),
        },
        "verifications": {
            ("REQ-001", "pumpSystemAcceptanceTest"),
            ("REQ-002", "pumpSystemAcceptanceTest"),
        },
    },
    "profile-corpus": {
        "requirements": {"SYS-001", "SYS-002", "SYS-003", "SYS-004", "SYS-005", "SYS-007"},
        "components": {"CMP-007", "CMP-008"},
        "claims": {("SYS-001", "pump1", "satisfied"), ("SYS-001", "pump2", "violated")},
        "verifications": {
            ("SYS-001", "VER-002"),
            ("SYS-002", "VER-002"),
            ("SYS-003", "VER-003"),
            ("SYS-004", "VER-003"),
            ("SYS-005", "VER-001"),
            ("SYS-007", "VER-001"),
        },
    },
}
THREAD_QUERY_ROWS: dict[str, dict[str, int | set[tuple[str, ...]]]] = {
    "pump-system": {
        "orphan-components.rq": {
            ("CMP-3RD", "CMP-3RD"),
            ("CMP-EMBD", "CMP-EMBD"),
            ("CMP-SENS", "CMP-SENS"),
        },
        "requirement-satisfied-by.rq": {
            ("REQ-001", "REQ-001", "CMP-SYS", "undecided"),
            ("REQ-002", "REQ-002", "CMP-SYS", "undecided"),
            ("REQ-003", "REQ-003", "CMP-PUMP", "undecided"),
            ("REQ-004", "REQ-004", "CMP-CTRL", "undecided"),
            ("REQ-005", "REQ-005", "CMP-ENCL", "undecided"),
            ("REQ-006", "REQ-006", "CMP-SYS", "undecided"),
        },
        "requirement-verified-by.rq": {
            ("REQ-001", "REQ-001", "pumpSystemAcceptanceTest"),
            ("REQ-002", "REQ-002", "pumpSystemAcceptanceTest"),
        },
        "unsatisfied-requirements.rq": set(),
        "unverified-requirements.rq": {
            ("REQ-003", "REQ-003"),
            ("REQ-004", "REQ-004"),
            ("REQ-005", "REQ-005"),
            ("REQ-006", "REQ-006"),
        },
    },
    "fprime-comccsds": {
        "orphan-components.rq": 6,
        "requirement-satisfied-by.rq": 23,
        "requirement-verified-by.rq": 0,
        "unsatisfied-requirements.rq": 0,
        "unverified-requirements.rq": 20,
    },
    "profile-corpus": {
        "orphan-components.rq": {("CMP-007", "CMP-007"), ("CMP-008", "CMP-008")},
        "requirement-satisfied-by.rq": {
            ("SYS-001", "SYS-001", "pump1", "satisfied"),
            ("SYS-001", "SYS-001", "pump2", "violated"),
        },
        "requirement-verified-by.rq": {
            ("SYS-001", "SYS-001", "VER-002"),
            ("SYS-002", "SYS-002", "VER-002"),
            ("SYS-003", "SYS-003", "VER-003"),
            ("SYS-004", "SYS-004", "VER-003"),
            ("SYS-005", "SYS-005", "VER-001"),
            ("SYS-007", "SYS-007", "VER-001"),
        },
        "unsatisfied-requirements.rq": {
            ("SYS-002", "SYS-002"),
            ("SYS-003", "SYS-003"),
            ("SYS-004", "SYS-004"),
            ("SYS-005", "SYS-005"),
            ("SYS-007", "SYS-007"),
        },
        "unverified-requirements.rq": set(),
    },
}
PROJECTIONS = {
    "pump-system": "model_projection",
    "fprime-comccsds": "fprime_projection",
    "profile-corpus": "corpus_projection",
}
ELEMENTS = {
    "pump-system": "model_elements",
    "fprime-comccsds": "fprime_elements",
    "profile-corpus": "corpus_elements",
}
CONFIGURATIONS = {
    "pump-system": "configuration",
    "fprime-comccsds": "fprime_configuration",
    "profile-corpus": "corpus_configuration",
}

NARROW = """
    part def Box { attribute width; }
    requirement def Narrow {
        subject box : Box;
        require constraint { box.width <= 10 }
    }
    requirement <'N-1'> narrow : Narrow;
"""
NEGATED = f"""
package Negated {{{NARROW}
    part small : Box {{ attribute :>> width = 4; }}
    part wide : Box {{ attribute :>> width = 12; }}
    not satisfy narrow by small;
    satisfy narrow by wide;
    not satisfy narrow by wide;
}}
"""
REPEATED = f"""
package Repeated {{{NARROW}
    part small : Box {{ attribute :>> width = 4; }}
    satisfy narrow by small;
    satisfy narrow by small;
}}
"""
CONCERNS = """
package Concerns {
    part def Box { attribute w; }
    concern <'C-1'> maint {
        subject b : Box;
        require constraint { b.w <= 1 }
    }
    requirement <'R-1'> r {
        subject b : Box;
        require constraint { b.w <= 1 }
    }
    concern <'C-2'> idle;
    part x : Box { attribute :>> w = 2; }
    satisfy maint by x;
    satisfy r by x;
}
"""
CASE_KINDS = """
package CaseKinds {
    requirement <'R-1'> r;
    requirement <'R-2'> s;
    case def <'K-1'> Plain {
        objective {
            verify r;
        }
    }
    verification def <'V-1'> Checked {
        objective {
            verify s;
        }
    }
}
"""
CASE_SUBJECTS = """
package Subjects {
    part def Pump;
    part pump : Pump;
    part spare : Pump;
    verification bound {
        subject tested : Pump = pump;
    }
    verification def BoundDefinition {
        subject tested : Pump = spare;
    }
    verification usage : BoundDefinition;
    verification valued : BoundDefinition = usage;
    verification def DefaultDefinition {
        subject tested : Pump default spare;
    }
    verification initial {
        subject tested : Pump := pump;
    }
    verification subsetted {
        subject tested :> pump;
    }
    verification typed {
        subject tested : Pump;
    }
    case plain {
        subject tested : Pump = pump;
    }
}
"""
FPRIME_PROJECTION_SECONDS = 10
VERIFICATION_METHOD = URIRef("urn:uuid:0066c1c7-55af-52b8-8197-37c386a91db1")
TEST_METHOD = URIRef("urn:uuid:9724fb7d-1635-5bc8-af13-098b3f879a1c")
CROWDED_QUERY_SECONDS = 12
CROWDED_QUERIES = {
    "case-subjects.rq": (200, 1),
    "verification-cases.rq": (600, 2),
    "verification-methods.rq": (200, 3),
}
COMPONENT_TESTS = """
PREFIX proj: <https://example.org/weft/projection-vocab#>
PREFIX oslc_qm: <http://open-services.net/ns/qm#>
SELECT ?case ?test WHERE {
  ?case proj:caseSubject ?component ;
      oslc_qm:usesTestScript ?test .
}
"""
TRACES = """
package Traced {
    private import WeftProfile::*;
    package Other { metadata def <trace> Trace { :>> annotatedElement : SysML::Dependency; } }
    metadata def Audited :> WeftProfile::Trace;
    metadata def Reviewed :> Audited;
    requirement <'R-1'> alpha;
    requirement <'R-2'> beta;
    requirement <'R-3'> gamma;
    part <'P-1'> pump;
    action <'A-1'> fill;
    #trace dependency alpha to beta;
    #Reviewed dependency alpha, beta to gamma, fill;
    #Other::Trace dependency gamma to alpha;
    dependency pump to alpha;
}
"""
COMPONENTS = """
package StandInProfile { metadata def Component; }
package Stereotyped {
    private import WeftProfile::*;
    package Other { metadata def Component; }
    metadata def Software :> WeftProfile::Component;
    metadata def Firmware :> Software;
    part def Box;
    part def Kit { @WeftProfile::Component { bearer = material; } }
    part <'X-1'> x : Box { @Other::Component; }
    part <'S-1'> s : Box { @Software { bearer = information; } }
    part <'D-1'> d : Box { @WeftProfile::Component { bearer = material; } }
    part <'T-1'> t : Kit;
    part <'F-1'> f : Box { @Firmware { bearer = information; } }
    part <'Z-1'> z : Box { @StandInProfile::Component; }
}
"""


def by_id(elements):
    return {element["@id"]: element for element in elements}


def identifiers(value):
    values = value if isinstance(value, list) else [value] if value else []
    return [item["@id"] for item in values]


def iri_of(iris, identifier):
    return iris.get(identifier) or standard_library_iri(identifier)


def short_named(element, metaclasses):
    return element["@type"] in metaclasses and bool(element.get("declaredShortName"))


def satisfy_usages(elements, configuration):
    iris = element_iris(elements, configuration)
    return {
        iris[element["@id"]]
        for element in elements
        if element["@type"] == "SatisfyRequirementUsage"
    }


def claim_iri(base, requirement, feature):
    return URIRef(f"{base}satisfy/{escape_name(str(requirement))}/{escape_name(str(feature))}")


def expected_components(elements, iris):
    stereotypes = specializations(elements, COMPONENT_STEREOTYPE)
    stereotyped = {
        annotated
        for usage in elements
        if usage["@type"] == "MetadataUsage" and usage["metadataDefinition"]["@id"] in stereotypes
        for annotated in identifiers(usage["annotatedElement"])
    }
    return {
        iris[element["@id"]]
        for element in elements
        if short_named(element, {"PartUsage"})
        and {element["@id"], *identifiers(element.get("type"))} & stereotyped
    }


def expected_claims(elements, iris, base):
    return {
        (
            claim_iri(base, requirement, feature),
            requirement,
            feature,
        )
        for element in elements
        if element["@type"] == "SatisfyRequirementUsage" and not element.get("isNegated")
        for requirement in [iri_of(iris, element["satisfiedRequirement"]["@id"])]
        for feature in [iri_of(iris, element["satisfyingFeature"]["@id"])]
    }


def expected_verifications(elements, iris):
    index = by_id(elements)
    links = set()
    for membership in elements:
        if membership["@type"] != "RequirementVerificationMembership":
            continue
        requirement = index[membership["verifiedRequirement"]["@id"]]
        case = index[index[membership["owningType"]["@id"]]["owner"]["@id"]]
        if short_named(requirement, REQUIREMENTS) and case["@type"] in VERIFICATION_CASES:
            links.add((iris[requirement["@id"]], iris[case["@id"]]))
    return links


def projected(graph, predicate):
    return set(graph.subject_objects(predicate))


def names(elements, configuration):
    iris = element_iris(elements, configuration)
    return {
        iris[element["@id"]]: element.get("declaredShortName") or element.get("declaredName")
        for element in elements
    }


def rendered(term, named):
    return str(term) if isinstance(term, Literal) else named[term]


def labeled(elements, configuration):
    """Name each element by its short name, its name, or its qualified name, a
    feature chain by the names of its features joined with ``.``, and an unnamed
    usage that a ``frame`` or a ``verify`` creates by the keyword and the name of
    the element it references."""
    iris = element_iris(elements, configuration)
    index = by_id(elements)

    def label(element):
        named = (
            element.get("declaredShortName")
            or element.get("declaredName")
            or element.get("qualifiedName")
        )
        if named:
            return named
        chain = identifiers(element.get("chainingFeature"))
        if chain:
            return ".".join(label(index[feature]) for feature in chain)
        if not element.get("owningMembership"):
            return None
        keyword = MEMBERSHIP_KEYWORDS.get(index[element["owningMembership"]["@id"]]["@type"])
        subsetting = element.get("ownedReferenceSubsetting")
        if keyword is None or subsetting is None:
            return None
        referenced = index[index[subsetting["@id"]]["referencedFeature"]["@id"]]
        return f"{keyword} {label(referenced)}"

    return {iris[element["@id"]]: label(element) for element in elements}


def trace_dependencies(graph, name):
    return {
        tuple(
            tuple(sorted(name(node) for node in graph.objects(dependency, predicate)))
            for predicate in (PROJECTION.traceClient, PROJECTION.traceSupplier)
        )
        for dependency in graph.subjects(RDF.type, PROJECTION.TraceDependency)
    }


def report_rows(graph, named):
    def name(node):
        return named.get(node) or str(node).removeprefix(str(PROJECTION))

    def pairs(predicate):
        return {(name(subject), name(value)) for subject, value in graph.subject_objects(predicate)}

    return {
        "thread requirements": {
            name(node) for node in graph.subjects(RDF.type, PROJECTION.ThreadRequirement)
        },
        "stereotyped parts": {
            name(node) for node in graph.subjects(RDF.type, PROJECTION.StereotypedPart)
        },
        "methods": pairs(PROJECTION.verificationMethod),
        "subrequirements": pairs(PROJECTION.subrequirementOf),
        "frames": pairs(PROJECTION.frames),
        "verifies": pairs(PROJECTION.verifies),
        "case definitions": pairs(PROJECTION.caseDefinition),
        "derivations": {
            tuple(
                tuple(sorted(name(node) for node in graph.objects(derivation, predicate)))
                for predicate in (PROJECTION.originalRequirement, PROJECTION.derivedRequirement)
            )
            for derivation in graph.subjects(RDF.type, PROJECTION.Derivation)
        },
        "trace links": {
            (name(subject), feature)
            for feature, predicate in TRACE_PROPERTIES.items()
            for subject in graph.subjects(predicate, None)
        },
        "trace dependencies": trace_dependencies(graph, name),
        "case subjects": pairs(PROJECTION.caseSubject),
        "case tests": pairs(CASE_TEST_PROPERTY),
    }


def project_source(library, tmp_path, text, packaged=(), configuration=None):
    from weft.toolkit import export

    source = tmp_path / "model.sysml"
    source.write_text(text, encoding="utf-8")
    exported = export(tmp_path, [source], library, packaged)
    configuration = configuration or Configuration(BASE)
    iris = element_iris(exported.elements, configuration)
    derived = projection.project(
        derive(exported.elements, configuration), exported.verdicts, iris, BASE
    )
    return exported, derived, names(exported.elements, configuration)


@pytest.fixture(scope="module")
def report_fixtures(library):
    from weft.toolkit import export

    found = {}
    for directory in (REPORT_CASES, GAPS):
        configuration = read_configuration(directory / CONFIGURATION_FILE, profile.CONFIGURATION)
        exported = export(directory, model_sources(directory), library, [profile.source()])
        derived = projection.project(
            derive(exported.elements, configuration),
            exported.verdicts,
            element_iris(exported.elements, configuration),
            configuration.project_base(),
        )
        found[directory.name] = (derived.report, labeled(exported.elements, configuration))
    return found


def test_every_requirement_component_claim_and_verification_appears(projected_model):
    elements, derived, configuration = projected_model
    graph = derived.graph
    iris = element_iris(elements, configuration)
    requirements = {
        iris[element["@id"]] for element in elements if short_named(element, REQUIREMENTS)
    }
    assert requirements
    assert set(graph.subjects(RDF.type, PROJECTION.Requirement)) == requirements
    components = expected_components(elements, iris)
    assert components
    assert set(graph.subjects(RDF.type, PROJECTION.Component)) == components
    claims = expected_claims(elements, iris, configuration.project_base())
    assert claims
    assert set(graph.subjects(RDF.type, PROJECTION.SatisfyClaim)) == {
        claim for claim, _, _ in claims
    }
    assert {
        (claim, requirement, feature)
        for claim, requirement in projected(graph, PROJECTION.requirement)
        for feature in graph.objects(claim, PROJECTION.satisfiedBy)
    } == claims
    assert projected(graph, PROJECTION.verifiedBy) == expected_verifications(elements, iris)


@pytest.mark.parametrize("model", sorted(PROJECTED_TERMS))
def test_the_projection_of_the_pump_model_and_the_corpus_holds_their_named_terms(request, model):
    elements = request.getfixturevalue(ELEMENTS[model])
    graph = request.getfixturevalue(PROJECTIONS[model]).graph
    named = names(elements, request.getfixturevalue(CONFIGURATIONS[model]))
    claims = set(graph.subjects(RDF.type, PROJECTION.SatisfyClaim))
    assert {
        "requirements": {named[node] for node in graph.subjects(RDF.type, PROJECTION.Requirement)},
        "components": {named[node] for node in graph.subjects(RDF.type, PROJECTION.Component)},
        "claims": {
            tuple(
                rendered(graph.value(claim, predicate), named)
                for predicate in (
                    PROJECTION.requirement,
                    PROJECTION.satisfiedBy,
                    PROJECTION.verdict,
                )
            )
            for claim in claims
        },
        "verifications": {
            (named[requirement], named[case])
            for requirement, case in graph.subject_objects(PROJECTION.verifiedBy)
        },
    } == PROJECTED_TERMS[model]


def test_each_requirement_and_component_carries_its_short_name(projected_model):
    elements, derived, configuration = projected_model
    iris = element_iris(elements, configuration)
    typed = {
        node
        for kind in (PROJECTION.Requirement, PROJECTION.Component)
        for node in derived.graph.subjects(RDF.type, kind)
    }
    assert typed
    for element in elements:
        if iris[element["@id"]] in typed:
            assert set(derived.graph.objects(iris[element["@id"]], PROJECTION.shortName)) == {
                Literal(element["declaredShortName"])
            }


def test_each_claim_carries_the_verdict_verify_gives_it(projected_model):
    _, derived, _ = projected_model
    claims = set(derived.graph.subjects(RDF.type, PROJECTION.SatisfyClaim))
    assert claims
    verdicts = {claim: set(derived.graph.objects(claim, PROJECTION.verdict)) for claim in claims}
    assert all(len(found) == 1 for found in verdicts.values())
    assert {str(found.pop()) for found in verdicts.values()} <= VERDICTS
    assert derived.unattached == []


@needs_checkout
def test_a_claims_iri_is_minted_from_its_two_ends_and_survives_an_insertion_above_it(
    library, tmp_path, corpus_elements, corpus_projection, corpus_configuration
):
    from weft.toolkit import export

    shutil.copytree(CORPUS, tmp_path / "corpus")
    requirements = tmp_path / "corpus" / "requirements.sysml"
    text = requirements.read_text(encoding="utf-8")
    assert "\tpart pump1 : Pump {" in text
    requirements.write_text(
        text.replace("\tpart pump1 : Pump {", "\tpart spare : Pump;\n\n\tpart pump1 : Pump {"),
        encoding="utf-8",
    )
    configuration = read_configuration(
        tmp_path / "corpus" / CONFIGURATION_FILE, profile.CONFIGURATION
    )
    exported = export(
        tmp_path / "corpus",
        model_sources(tmp_path / "corpus"),
        library,
        [profile.source()],
    )
    base = configuration.project_base()
    inserted = projection.project(
        derive(exported.elements, configuration),
        exported.verdicts,
        element_iris(exported.elements, configuration),
        base,
    )
    assert satisfy_usages(exported.elements, configuration).isdisjoint(
        satisfy_usages(corpus_elements, corpus_configuration)
    )
    claims = set(corpus_projection.graph.subjects(RDF.type, PROJECTION.SatisfyClaim))
    assert len(claims) == 2
    assert set(inserted.graph.subjects(RDF.type, PROJECTION.SatisfyClaim)) == claims
    for claim in claims:
        graph = corpus_projection.graph
        assert claim == claim_iri(
            base,
            graph.value(claim, PROJECTION.requirement),
            graph.value(claim, PROJECTION.satisfiedBy),
        )
        assert inserted.graph.value(claim, PROJECTION.verdict) == graph.value(
            claim, PROJECTION.verdict
        )


def test_two_identical_satisfy_claims_are_one_claim_with_one_verdict(library, tmp_path):
    exported, derived, named = project_source(library, tmp_path, REPEATED)
    assert len(exported.verdicts) == 2
    claims = set(derived.graph.subjects(RDF.type, PROJECTION.SatisfyClaim))
    assert len(claims) == 1
    claim = claims.pop()
    assert named[derived.graph.value(claim, PROJECTION.satisfiedBy)] == "small"
    assert list(derived.graph.objects(claim, PROJECTION.verdict)) == [Literal("satisfied")]
    assert derived.unattached == []


def test_the_corpus_claims_carry_a_satisfied_and_a_violated_verdict(corpus_export):
    assert {verdict.verdict for verdict in corpus_export.verdicts} == {"satisfied", "violated"}


def test_a_verdict_for_no_claim_or_differing_for_one_claim_is_attached_to_none_and_reported():
    requirement = URIRef(f"{BASE}requirement/R-1")
    features = {name: URIRef(f"{BASE}element/{name}") for name in ("part", "other")}
    usages = {
        "one": "part",
        "two": "part",
        "three": "other",
        "four": "other",
    }
    normative = Graph()
    for usage, feature in usages.items():
        node = URIRef(f"{BASE}element/{usage}")
        normative.add((node, RDF.type, SYSML.SatisfyRequirementUsage))
        normative.add((node, TOOLKIT_PROPERTY.satisfiedRequirement, requirement))
        normative.add((node, TOOLKIT_PROPERTY.satisfyingFeature, features[feature]))
    iris = {name: URIRef(f"{BASE}element/{name}") for name in [*usages, *features]}
    verdicts = [
        ClaimVerdict("one", "violated"),
        ClaimVerdict("two", "satisfied"),
        ClaimVerdict("three", "satisfied"),
        ClaimVerdict("four", "satisfied"),
        ClaimVerdict("part", "undecided"),
        ClaimVerdict("unknown", "violated"),
    ]
    derived = projection.project(normative, verdicts, iris, BASE)
    assert set(derived.graph.subjects(RDF.type, PROJECTION.SatisfyClaim)) == {
        claim_iri(BASE, requirement, feature) for feature in features.values()
    }
    assert set(derived.graph.subject_objects(PROJECTION.verdict)) == {
        (claim_iri(BASE, requirement, features["other"]), Literal("satisfied"))
    }
    assert sorted(derived.unattached) == sorted(verdicts[:2] + verdicts[4:])


def test_a_negated_claim_is_no_satisfy_claim_and_its_verdict_is_reported(library, tmp_path):
    exported, derived, named = project_source(library, tmp_path, NEGATED)
    index = by_id(exported.elements)
    negated = {verdict for verdict in exported.verdicts if index[verdict.usage].get("isNegated")}
    assert len(negated) == 2
    assert sorted(derived.unattached) == sorted(negated)
    claims = set(derived.graph.subjects(RDF.type, PROJECTION.SatisfyClaim))
    assert {named[derived.graph.value(claim, PROJECTION.satisfiedBy)] for claim in claims} == {
        "wide"
    }
    assert list(derived.graph.objects(None, PROJECTION.verdict)) == [Literal("violated")]


def test_a_concern_is_a_requirement_of_the_projection(library, tmp_path):
    _, derived, named = project_source(library, tmp_path, CONCERNS)
    graph = derived.graph
    assert {named[node] for node in graph.subjects(RDF.type, PROJECTION.Requirement)} == {
        "C-1",
        "C-2",
        "R-1",
    }
    assert {
        (
            named[graph.value(claim, PROJECTION.requirement)],
            str(graph.value(claim, PROJECTION.verdict)),
        )
        for claim in graph.subjects(RDF.type, PROJECTION.SatisfyClaim)
    } == {("C-1", "violated"), ("R-1", "violated")}


def answers(graph, named):
    found = {}
    for path in sorted(THREAD_QUERIES.glob("*.rq")):
        text = path.read_text(encoding="utf-8")
        result = graph.query(text)
        columns = EXPECTED_COLUMNS.search(text)
        assert columns, path.name
        assert [f"?{variable}" for variable in result.vars or []] == columns[1].split(), path.name
        found[path.name] = {tuple(rendered(term, named) for term in row) for row in result}
    return found


@needs_checkout
def test_the_thread_queries_count_a_concern_as_a_requirement(library, tmp_path):
    _, derived, named = project_source(library, tmp_path, CONCERNS)
    assert answers(derived.graph, named) == {
        "orphan-components.rq": set(),
        "requirement-satisfied-by.rq": {
            ("C-1", "C-1", "x", "violated"),
            ("R-1", "R-1", "x", "violated"),
        },
        "requirement-verified-by.rq": set(),
        "unsatisfied-requirements.rq": {("C-2", "C-2")},
        "unverified-requirements.rq": {("C-1", "C-1"), ("C-2", "C-2"), ("R-1", "R-1")},
    }


def test_a_component_is_a_part_usage_with_the_component_stereotype_or_a_specialization_of_it(
    library, tmp_path
):
    _, derived, named = project_source(
        library,
        tmp_path,
        COMPONENTS,
        [profile.source()],
        Configuration(BASE, read_configuration(profile.CONFIGURATION).library_bases),
    )
    stereotyped = {"S-1", "D-1", "T-1", "F-1"}
    assert {
        named[node] for node in derived.graph.subjects(RDF.type, PROJECTION.Component)
    } == stereotyped
    assert {
        named[node] for node in derived.report.subjects(RDF.type, PROJECTION.StereotypedPart)
    } == stereotyped


def test_a_requirement_verified_in_an_objective_is_verified_by_the_case(
    model_projection, corpus_projection
):
    pump = "https://example.org/pump-system/requirement/"
    cases = {
        str(case)
        for requirement in ("REQ-001", "REQ-002")
        for case in model_projection.graph.objects(
            URIRef(pump + requirement), PROJECTION.verifiedBy
        )
    }
    assert len(cases) == 1
    corpus = corpus_projection.graph
    linked = {
        (
            str(corpus.value(requirement, PROJECTION.shortName)),
            str(corpus.value(case, PROJECTION.shortName)),
        )
        for requirement, case in corpus.subject_objects(PROJECTION.verifiedBy)
    }
    assert linked == PROJECTED_TERMS["profile-corpus"]["verifications"]


def test_every_verification_case_is_typed(projected_model):
    _, derived, _ = projected_model
    cases = {case for _, case in derived.graph.subject_objects(PROJECTION.verifiedBy)}
    assert set(derived.graph.subjects(RDF.type, PROJECTION.VerificationCase)) == cases


def test_the_projection_emits_object_properties_as_iris_and_datatype_properties_as_literals(
    projected_model,
):
    _, derived, _ = projected_model
    terms = projection.vocabulary()
    object_properties = {*terms.subjects(RDF.type, OWL.ObjectProperty), *LINK_PROPERTIES}
    for graph in (derived.graph, derived.report):
        for predicate in object_properties:
            assert all(isinstance(node, URIRef) for node in graph.objects(None, predicate))
        for predicate in terms.subjects(RDF.type, OWL.DatatypeProperty):
            assert all(isinstance(node, Literal) for node in graph.objects(None, predicate))


def test_the_projection_uses_only_the_vocabularys_terms(projected_model):
    _, derived, _ = projected_model
    terms = set(projection.vocabulary().subjects(VOCABULARY_STATUS, None))
    used = set(derived.graph.predicates()) | set(derived.graph.objects(None, RDF.type))
    assert used - {RDF.type} <= terms
    reported = set(derived.report.predicates()) | set(derived.report.objects(None, RDF.type))
    assert reported - {RDF.type} <= terms | LINK_PROPERTIES
    methods = set(derived.report.objects(None, PROJECTION.verificationMethod))
    assert methods <= set(projection.vocabulary().subjects(RDF.type, PROJECTION.VerificationMethod))
    statuses = set(derived.report.objects(None, PROJECTION.implementationStatus))
    assert statuses <= set(
        projection.vocabulary().subjects(RDF.type, PROJECTION.ImplementationStatus)
    )


def test_the_models_use_every_projection_term(
    model_projection, fprime_projection, corpus_projection
):
    graph = Graph()
    for derived in (model_projection, fprime_projection, corpus_projection):
        graph += derived.graph
        graph += derived.report
    terms = projection.vocabulary()
    enumerations: dict[Node, URIRef] = {
        PROJECTION.VerificationMethod: PROJECTION.verificationMethod,
        PROJECTION.ImplementationStatus: PROJECTION.implementationStatus,
    }
    for term in terms.subjects(RDF.type, OWL.Class):
        individuals = set(terms.subjects(RDF.type, term))
        if individuals:
            assert individuals == set(graph.objects(None, enumerations[term])), term
        else:
            assert (None, RDF.type, term) in graph, term
    for kind in (OWL.ObjectProperty, OWL.DatatypeProperty):
        for term in terms.subjects(RDF.type, kind):
            assert (None, term, None) in graph, term
    for predicate in LINK_PROPERTIES:
        assert (None, predicate, None) in corpus_projection.report, predicate
    assert {str(verdict) for verdict in graph.objects(None, PROJECTION.verdict)} == VERDICTS


def construct_template(path):
    text = path.read_text(encoding="utf-8")
    return text.split("CONSTRUCT", 1)[1].split("WHERE", 1)[0]


def test_each_projection_term_but_the_short_name_is_constructed_by_one_query():
    templates = {
        str(path.relative_to(projection.CONSTRUCTS)): construct_template(path)
        for path in [*projection.construct_queries(), *projection.report_queries()]
    }
    assert len(templates) == 4 + 12
    terms = projection.vocabulary()
    enumerated = {
        PROJECTION.VerificationMethod,
        *terms.subjects(RDF.type, PROJECTION.VerificationMethod),
        PROJECTION.ImplementationStatus,
        *terms.subjects(RDF.type, PROJECTION.ImplementationStatus),
    }
    for term in terms.subjects(VOCABULARY_STATUS, None):
        name = str(term).removeprefix(str(PROJECTION))
        if not name or term in {PROJECTION.shortName, PROJECTION.verdict, *enumerated}:
            continue
        constructing = [
            file for file, template in templates.items() if re.search(rf"proj:{name}\b", template)
        ]
        assert len(constructing) == 1, (term, constructing)
    assert not any("proj:verdict" in template for template in templates.values())


def shipped_vocabularies():
    return sorted((Path(projection.__file__).parent / "vocabularies").glob("*.ttl"))


def test_every_term_of_a_shipped_vocabulary_is_labeled_draft():
    assert shipped_vocabularies()
    for path in shipped_vocabularies():
        graph = Graph().parse(path, format="turtle")
        terms = {
            node
            for node in set(graph.subjects()) | set(graph.objects(None, RDF.type))
            if isinstance(node, URIRef) and str(node).startswith(vocabulary.NAMESPACE)
        }
        assert terms
        for term in terms:
            assert (term, VOCABULARY_STATUS, Literal("draft")) in graph, term


def weft_iris_outside_the_definition(paths):
    return {
        (path.name, iri)
        for path in paths
        for iri in IRI.findall(path.read_text(encoding="utf-8"))
        if "weft" in iri.lower() and not iri.startswith(WEFT_NAMESPACES)
    }


def test_the_shipped_vocabulary_shape_and_query_files_take_weft_namespaces_from_one_definition():
    package = Path(projection.__file__).parent
    paths = [
        *shipped_vocabularies(),
        profile.SHAPES,
        *projection.construct_queries(),
        *projection.report_queries(),
        *report.report_queries(),
    ]
    assert weft_iris_outside_the_definition(paths) == set()
    assert dict(projection.vocabulary().namespaces())["proj"] == URIRef(str(PROJECTION))
    assert all(path.is_relative_to(package) for path in paths)


@needs_checkout
def test_the_thread_queries_take_weft_namespaces_from_one_definition():
    paths = sorted(THREAD_QUERIES.glob("*.rq"))
    assert len(paths) == 5
    assert weft_iris_outside_the_definition(paths) == set()
    for path in paths:
        assert f"PREFIX proj: <{PROJECTION}>" in path.read_text(encoding="utf-8")


@needs_checkout
@pytest.mark.parametrize("model", sorted(THREAD_QUERY_ROWS))
def test_the_thread_queries_answer_on_each_models_projection(request, model):
    graph = request.getfixturevalue(PROJECTIONS[model]).graph
    named = names(
        request.getfixturevalue(ELEMENTS[model]),
        request.getfixturevalue(CONFIGURATIONS[model]),
    )
    found = answers(graph, named)
    expected = THREAD_QUERY_ROWS[model]
    assert {
        query: len(rows) if isinstance(expected[query], int) else rows
        for query, rows in found.items()
    } == expected


def test_a_claims_iri_escapes_each_end_as_a_name():
    base = "https://example.org/~team.models/"
    requirement = URIRef(f"{base}requirement/R-1")
    feature = URIRef(f"{base}element/x~y.z")
    usage = URIRef(f"{base}element/usage")
    normative = Graph()
    normative.add((usage, RDF.type, SYSML.SatisfyRequirementUsage))
    normative.add((usage, TOOLKIT_PROPERTY.satisfiedRequirement, requirement))
    normative.add((usage, TOOLKIT_PROPERTY.satisfyingFeature, feature))
    derived = projection.project(normative, [], {}, base)
    claim = derived.graph.value(None, RDF.type, PROJECTION.SatisfyClaim)
    assert claim == claim_iri(base, requirement, feature)
    assert re.fullmatch(
        r"[A-Za-z0-9_%-]+/[A-Za-z0-9_%-]+", str(claim).removeprefix(f"{base}satisfy/")
    )


def test_a_verification_cases_subject_bound_to_a_feature_is_its_case_subject(library, tmp_path):
    _, derived, named = project_source(library, tmp_path, CASE_SUBJECTS)
    assert {
        (named[case], named[subject])
        for case, subject in derived.report.subject_objects(PROJECTION.caseSubject)
    } == {
        ("bound", "pump"),
        ("BoundDefinition", "spare"),
        ("DefaultDefinition", "spare"),
        ("initial", "pump"),
    }
    assert (None, PROJECTION.caseSubject, None) not in derived.graph


def test_a_case_that_inherits_its_subject_has_no_case_subject_once_the_export_names_it(
    library, tmp_path
):
    exported, _, named = project_source(library, tmp_path, CASE_SUBJECTS)
    configuration = Configuration(BASE)
    normative = derive(exported.elements, configuration)
    by_name = {name: iri for iri, name in named.items()}
    inherited = normative.value(by_name["BoundDefinition"], TOOLKIT_PROPERTY.subjectParameter)
    for usage in ("usage", "valued"):
        normative.set((by_name[usage], TOOLKIT_PROPERTY.subjectParameter, inherited))
    iris = element_iris(exported.elements, configuration)
    report_graph = projection.project(normative, exported.verdicts, iris, BASE).report
    assert {
        (named[case], named[subject])
        for case, subject in report_graph.subject_objects(PROJECTION.caseSubject)
    } == {
        ("bound", "pump"),
        ("BoundDefinition", "spare"),
        ("DefaultDefinition", "spare"),
        ("initial", "pump"),
    }


@needs_checkout
def test_comqueues_tests_are_reached_from_the_component_through_its_verification_case(
    fprime_elements, fprime_projection, fprime_configuration
):
    report = fprime_projection.report
    (component,) = [
        iri
        for iri, name in names(fprime_elements, fprime_configuration).items()
        if name == "ComCcsds.comQueue"
    ]
    rows = report.query(COMPONENT_TESTS, initBindings={"component": component})
    (case,) = {row.case for row in rows}
    assert str(report.value(case, PROJECTION.qualifiedName)) == VERIFICATION_CASE
    base = fprime_configuration.key_base("test")
    tests = {URIRef(f"{base}{escape_name(name)}") for name in inventory_tests(MAIN_INVENTORY)}
    assert len(tests) == 31
    assert {row.test for row in rows} == tests
    assert (case, PROJECTION.verifies, None) not in report
    assert (None, PROJECTION.verifies, None) not in report
    assert (None, OSLC_RM.validatedBy, None) not in report
    assert (None, PROJECTION.verifiedBy, None) not in fprime_projection.graph


def test_a_verify_in_an_objective_of_a_case_that_verifies_nothing_links_no_verification_case(
    library, tmp_path
):
    _, derived, named = project_source(library, tmp_path, CASE_KINDS)
    graph = derived.graph
    assert {
        (named[requirement], named[case])
        for requirement, case in graph.subject_objects(PROJECTION.verifiedBy)
    } == {("R-2", "V-1")}
    assert {named[case] for case in graph.subjects(RDF.type, PROJECTION.VerificationCase)} == {
        "V-1"
    }


def test_projecting_the_fprime_model_takes_a_bounded_time(
    fprime_export, fprime_graph, fprime_configuration
):
    iris = element_iris(fprime_export.elements, fprime_configuration)
    start = time.process_time()
    projection.project(
        fprime_graph, fprime_export.verdicts, iris, fprime_configuration.project_base()
    )
    assert time.process_time() - start < FPRIME_PROJECTION_SECONDS


def crowded_graph(instances):
    """Return a graph of ``instances`` verification cases and three methods per instance.

    Each instance adds a verification case usage whose subject parameter has a
    feature reference as its value, whose definition is a verification case
    definition, and whose objective verifies a requirement; and
    ``VerificationMethod`` metadata on a requirement, on a concern's definition,
    and on a verifier whose objective verifies a requirement.
    """
    tk = TOOLKIT_PROPERTY
    node = Namespace("https://example.org/test/crowded/")
    graph = Graph()

    def method_metadata(name, annotated):
        metadata, kind, value, expression = (node[f"{name}-{part}"] for part in "mkve")
        graph.add((metadata, tk.metadataDefinition, VERIFICATION_METHOD))
        graph.add((metadata, tk.annotatedElement, annotated))
        graph.add((metadata, tk.ownedFeature, kind))
        graph.add((kind, tk.name, Literal("kind")))
        graph.add((value, tk.featureWithValue, kind))
        graph.add((value, tk.value, expression))
        graph.add((expression, tk.referent, TEST_METHOD))

    for index in range(instances):
        case, parameter, value, expression, subject = (
            node[f"{part}{index}"]
            for part in ("case", "parameter", "value", "expression", "subject")
        )
        graph.add((case, RDF.type, SYSML.VerificationCaseUsage))
        graph.add((case, tk.subjectParameter, parameter))
        graph.add((parameter, tk.owningType, case))
        graph.add((value, RDF.type, SYSML.FeatureValue))
        graph.add((value, tk.featureWithValue, parameter))
        graph.add((value, tk.value, expression))
        graph.add((expression, RDF.type, SYSML.FeatureReferenceExpression))
        graph.add((expression, tk.referent, subject))
        case_definition, case_objective, case_membership = (
            node[f"{part}{index}"]
            for part in ("case-definition", "case-objective", "case-membership")
        )
        graph.add((case, tk.definition, case_definition))
        graph.add((case_definition, RDF.type, SYSML.VerificationCaseDefinition))
        graph.add((case_objective, tk.owner, case))
        graph.add((case_membership, RDF.type, SYSML.RequirementVerificationMembership))
        graph.add((case_membership, tk.owningType, case_objective))
        graph.add((case_membership, tk.verifiedRequirement, node[f"requirement{index}"]))
        requirement, concern, definition, verifier, objective, membership, verified = (
            node[f"{part}{index}"]
            for part in (
                "requirement",
                "concern",
                "definition",
                "verifier",
                "objective",
                "membership",
                "verified",
            )
        )
        graph.add((requirement, RDF.type, SYSML.RequirementUsage))
        method_metadata(f"direct{index}", requirement)
        graph.add((concern, RDF.type, SYSML.ConcernUsage))
        graph.add((concern, tk.definition, definition))
        method_metadata(f"definition{index}", definition)
        graph.add((verified, RDF.type, SYSML.RequirementUsage))
        graph.add((objective, tk.owningNamespace, verifier))
        graph.add((membership, tk.membershipOwningNamespace, objective))
        graph.add((membership, tk.verifiedRequirement, verified))
        method_metadata(f"verifier{index}", verifier)
    return graph


@pytest.mark.parametrize("name", sorted(CROWDED_QUERIES))
def test_a_report_query_over_many_instances_of_the_classes_it_tests_takes_a_bounded_time(name):
    instances, results = CROWDED_QUERIES[name]
    graph = crowded_graph(instances)
    query = projection.prepared(projection.REPORT_CONSTRUCTS / name)
    start = time.process_time()
    constructed = graph.query(query, initBindings={"base": Literal(BASE)}).graph
    elapsed = time.process_time() - start
    assert constructed is not None
    assert len(constructed) == results * instances
    assert elapsed < CROWDED_QUERY_SECONDS


@pytest.mark.parametrize("model", sorted(REPORT_TERMS))
def test_the_report_graph_of_the_corpus_and_the_report_fixtures_holds_their_report_terms(
    request, report_fixtures, model
):
    if model in report_fixtures:
        graph, named = report_fixtures[model]
    else:
        graph = request.getfixturevalue(PROJECTIONS[model]).report
        named = labeled(
            request.getfixturevalue(ELEMENTS[model]),
            request.getfixturevalue(CONFIGURATIONS[model]),
        )
    assert report_rows(graph, named) == REPORT_TERMS[model]


def test_a_dependency_the_profiles_trace_kind_annotates_is_a_trace_dependency_with_its_ends(
    library, tmp_path
):
    exported, derived, named = project_source(
        library,
        tmp_path,
        TRACES,
        [profile.source()],
        Configuration(BASE, read_configuration(profile.CONFIGURATION).library_bases),
    )
    assert sum(element["@type"] == "Dependency" for element in exported.elements) == 4
    report = derived.report
    assert trace_dependencies(report, named.get) == {
        (("R-1",), ("R-2",)),
        (("R-1", "R-2"), ("A-1", "R-3")),
    }
    ends = {
        end
        for predicate in (PROJECTION.traceClient, PROJECTION.traceSupplier)
        for end in report.objects(None, predicate)
    }
    assert {(named[end], str(report.value(end, PROJECTION.shortName))) for end in ends} == {
        ("R-1", "R-1"),
        ("R-2", "R-2"),
        ("R-3", "R-3"),
        ("A-1", "A-1"),
    }
    assert not set(derived.graph.subjects(RDF.type, PROJECTION.TraceDependency))


def test_the_report_graph_restates_every_trace_link_of_the_normative_graph(projected_model):
    elements, derived, configuration = projected_model
    normative = derive(elements, configuration)
    for predicate in LINK_PROPERTIES:
        assert set(derived.report.subject_objects(predicate)) == set(
            normative.subject_objects(predicate)
        )


def test_each_thread_requirement_carries_its_documentation_text(projected_model):
    elements, derived, configuration = projected_model
    iris = element_iris(elements, configuration)
    texts = {
        iris[element["@id"]]: {Literal(text) for text in element.get("text") or []}
        for element in elements
    }
    requirements = set(derived.report.subjects(RDF.type, PROJECTION.ThreadRequirement))
    assert requirements
    assert any(texts[requirement] for requirement in requirements)
    for requirement in requirements:
        assert set(derived.report.objects(requirement, PROJECTION.text)) == texts[requirement]
    assert set(derived.report.subjects(PROJECTION.text, None)) <= requirements


def test_the_report_graph_labels_each_element_a_report_term_or_a_claim_names(projected_model):
    elements, derived, configuration = projected_model
    normative = derive(elements, configuration)
    report = derived.report
    individuals = set(projection.vocabulary().subjects(RDF.type, OWL.NamedIndividual))
    traced = {target for predicate in LINK_PROPERTIES for target in report.objects(None, predicate)}
    named = {
        node
        for graph in (report, derived.graph)
        for triple in graph
        if triple[1] not in LINK_PROPERTIES
        for node in (triple[0], triple[2])
        if isinstance(node, URIRef)
        and node not in individuals
        and not str(node).startswith(str(PROJECTION))
        and (node, RDF.type, PROJECTION.SatisfyClaim) not in derived.graph
        and (node, RDF.type, PROJECTION.Derivation) not in report
        and (node, RDF.type, PROJECTION.TraceDependency) not in report
    } - traced
    assert named
    for node in named:
        for source, target in LABELS.items():
            assert set(report.objects(node, target)) == set(normative.objects(node, source)), (
                node,
                target,
            )


def test_the_report_graph_shares_only_the_short_name_with_the_projection_graph(projected_model):
    _, derived, _ = projected_model

    def terms(graph):
        return (set(graph.predicates()) | set(graph.objects(None, RDF.type))) - {RDF.type}

    assert terms(derived.graph) & terms(derived.report) == {PROJECTION.shortName}
