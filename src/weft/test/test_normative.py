"""The normative graph derivation (docs/SPEC.md R2.1 to R2.3 and R2.5)."""

import uuid

import pytest
from rdflib import RDF, BNode, Literal, URIRef, Variable
from rdflib.collection import Collection

from weft.configuration import Configuration, ConfigurationError
from weft.metamodel import load_metamodel
from weft.normative import (
    STANDARD_LIBRARY,
    DerivationError,
    derive,
    element_bases,
    escape_name,
    mint,
    sole_library_package,
)
from weft.vocabulary import TOOLKIT_PROPERTY

SYSML = "https://www.omg.org/spec/SysML/20250201/"
BASE = "https://example.org/test/"
LIBRARY_BASE = "https://example.org/library/"


def element(metaclass, **properties):
    identifier = str(uuid.uuid4())
    return {"@id": identifier, "@type": metaclass, "elementId": identifier, **properties}


def ref(target):
    return {"@id": target["@id"]}


def test_every_element_is_typed_by_its_metaclass_schema_id(derived_model):
    model_elements, model_graph, configuration = derived_model
    bases = element_bases(model_elements, configuration)
    metaclasses = load_metamodel().metaclasses
    subjects = set(model_graph.subjects(RDF.type, None))
    assert len(subjects) == len(model_elements)
    for item in model_elements:
        types = set(model_graph.objects(mint(item, bases[item["@id"]]), RDF.type))
        assert types == {metaclasses[item["@type"]].iri} == {URIRef(SYSML + item["@type"])}


def test_no_reference_valued_property_is_emitted_as_a_literal(derived_model):
    model_elements, model_graph, configuration = derived_model
    bases = element_bases(model_elements, configuration)
    metaclasses = load_metamodel().metaclasses
    checked = 0
    for item in model_elements:
        references = metaclasses[item["@type"]].references
        subject = mint(item, bases[item["@id"]])
        for key, value in item.items():
            objects = list(model_graph.objects(subject, TOOLKIT_PROPERTY[key]))
            if key in references:
                assert not any(isinstance(node, Literal) for node in objects), key
                checked += bool(value)
            elif objects:
                assert all(isinstance(node, Literal) for node in objects), key
    assert checked > 0


@pytest.mark.parametrize("key", ["declaredName", "notAProperty"])
def test_a_reference_with_no_schema_range_fails_naming_metaclass_and_property(key):
    target = element("PartUsage")
    source = element("PartUsage", **{key: ref(target)})
    with pytest.raises(DerivationError, match=rf"PartUsage\.{key}\b"):
        derive([source, target], Configuration(BASE))


def test_a_literal_where_the_schema_declares_a_reference_fails():
    with pytest.raises(DerivationError, match=r"PartUsage\.owner holds a literal"):
        derive([element("PartUsage", owner="not a reference")], Configuration(BASE))


def test_a_property_mixing_references_and_literals_fails():
    target = element("Feature")
    source = element("Feature", chainingFeature=[ref(target), "not a reference"])
    with pytest.raises(DerivationError, match=r"Feature\.chainingFeature mixes references"):
        derive([source, target], Configuration(BASE))


@pytest.mark.parametrize("value", [{"key": "value"}, [["nested"]], None])
def test_a_value_that_is_no_json_scalar_fails(value):
    item = element("PartUsage", declaredName=[value, value] if value is None else value)
    with pytest.raises(DerivationError, match=r"PartUsage\.declaredName holds .*no JSON scalar"):
        derive([item], Configuration(BASE))


def test_two_elements_with_one_id_fail():
    first = element("PartUsage")
    second = {**element("PartUsage"), "@id": first["@id"]}
    with pytest.raises(DerivationError, match=rf"two elements have the @id {first['@id']}"):
        derive([first, second], Configuration(BASE))


def test_a_metaclass_outside_the_schema_fails():
    with pytest.raises(DerivationError, match="NotAMetaclass"):
        derive([element("NotAMetaclass")], Configuration(BASE))


def test_every_element_is_minted_under_its_project_or_library_packages_base(derived_model):
    model_elements, model_graph, configuration = derived_model
    base = configuration.project_base()
    packages = {
        item["qualifiedName"]: item for item in model_elements if item["@type"] == "LibraryPackage"
    }
    assert set(packages) == set(configuration.library_bases)
    package_iris = {
        mint(packages[name], package_base): package_base
        for name, package_base in configuration.library_bases.items()
    }
    assert all((package, RDF.type, None) in model_graph for package in package_iris)
    owners = {
        subject: owner
        for predicate in (TOOLKIT_PROPERTY.owner, TOOLKIT_PROPERTY.owningRelatedElement)
        for subject, owner in model_graph.subject_objects(predicate)
    }
    members = {}
    for subject in owners:
        owner, depth = subject, 0
        while owner is not None and owner not in package_iris:
            owner, depth = owners.get(owner), depth + 1
        if owner is not None:
            members[subject] = (package_iris[owner], depth)
    assert {package_base for package_base, _ in members.values()} == set(package_iris.values())
    assert max(depth for _, depth in members.values()) > 2
    assert [
        subject
        for subject, (package_base, _) in members.items()
        if not str(subject).startswith(package_base)
    ] == []
    bases = (base, *configuration.library_bases.values())
    for subject in set(model_graph.subjects(RDF.type, None)):
        assert str(subject).startswith(bases)
    assert any(str(subject).startswith(base) for subject in model_graph.subjects())
    outside = {
        node
        for node in model_graph.objects()
        if isinstance(node, URIRef) and not str(node).startswith((*bases, SYSML, str(RDF)))
    }
    assert outside
    assert all(str(node).startswith(STANDARD_LIBRARY) for node in outside)


def derive_source(tmp_path, library, text, configuration):
    from weft.toolkit import full_json

    source = tmp_path / "source.sysml"
    source.write_text(text, encoding="utf-8")
    elements = full_json(tmp_path, [source], library)
    root = next(item for item in elements if item["@type"] == "Namespace" and not item["owner"])
    return elements, element_bases(elements, configuration), root


@pytest.mark.parametrize(
    "before",
    [
        "private import ScalarValues::*;",
        "private import ScalarValues::Real;",
        "/* A comment. */",
        "comment Note /* A named comment. */",
        "doc /* Documentation. */",
    ],
    ids=["namespace import", "membership import", "comment", "named comment", "documentation"],
)
def test_a_source_holding_one_library_package_with_imports_or_comments_belongs_to_it(
    library, tmp_path, before
):
    text = f"{before}\nlibrary package L {{ attribute a; }}"
    configuration = Configuration(BASE, {"L": LIBRARY_BASE})
    elements, bases, root = derive_source(tmp_path, library, text, configuration)
    assert len(root["ownedRelationship"]) == 2
    assert set(bases.values()) == {LIBRARY_BASE}
    graph = derive(elements, configuration)
    assert (URIRef(f"{LIBRARY_BASE}element/{root['elementId']}"), RDF.type, None) in graph


@pytest.mark.parametrize(
    "beside",
    ["part def P;", "package Q;", "library package M;", "alias A for L::a;"],
    ids=["part definition", "package", "library package", "alias"],
)
def test_a_source_holding_a_library_package_and_another_member_belongs_to_the_project(
    library, tmp_path, beside
):
    text = f"library package L {{ attribute a; }}\n{beside}"
    configuration = Configuration(BASE, {"L": LIBRARY_BASE, "M": LIBRARY_BASE})
    elements, bases, root = derive_source(tmp_path, library, text, configuration)
    assert bases[root["@id"]] == BASE
    for item in root["ownedRelationship"]:
        assert bases[item["@id"]] == BASE
    package = next(item for item in elements if item.get("qualifiedName") == "L")
    assert bases[package["@id"]] == LIBRARY_BASE


def test_a_membership_owning_a_library_package_and_another_element_holds_no_sole_package():
    package = element("LibraryPackage", qualifiedName="L")
    part = element("PartDefinition")
    for owned, expected in (([package], "L"), ([package, part], None)):
        membership = element("OwningMembership", ownedRelatedElement=[ref(item) for item in owned])
        root = element("Namespace", owner=None, ownedRelationship=[ref(membership)])
        index = {item["@id"]: item for item in (package, part, membership, root)}
        assert sole_library_package(root, index) == expected


def test_requirements_are_minted_from_declared_short_names(model_elements, model_graph):
    base = "https://example.org/pump-system/"
    requirements = [
        item
        for item in model_elements
        if item["@type"] in {"RequirementUsage", "RequirementDefinition"}
        and item.get("declaredShortName")
    ]
    assert {item["declaredShortName"] for item in requirements} == {
        f"REQ-00{number}" for number in range(1, 7)
    }
    for item in requirements:
        iri = URIRef(f"{base}requirement/{item['declaredShortName']}")
        assert (iri, RDF.type, URIRef(SYSML + item["@type"])) in model_graph
        assert (iri, TOOLKIT_PROPERTY.declaredName, Literal(item["declaredName"])) in model_graph


def test_the_fprime_models_requirements_are_minted_from_declared_short_names(
    fprime_elements, fprime_graph, fprime_configuration
):
    base = fprime_configuration.project_base()
    requirements = [
        item
        for item in fprime_elements
        if item["@type"] in {"RequirementUsage", "RequirementDefinition"}
        and item.get("declaredShortName")
    ]
    assert sorted(item["declaredShortName"] for item in requirements) == [
        *(f"SVC-COMCCSDS-{number:03}" for number in range(1, 8)),
        *(f"SVC-COMQUEUE-{number:03}" for number in range(1, 14)),
    ]
    for item in requirements:
        iri = URIRef(f"{base}requirement/{item['declaredShortName']}")
        assert (iri, RDF.type, URIRef(SYSML + item["@type"])) in fprime_graph
        assert (iri, TOOLKIT_PROPERTY.declaredName, Literal(item["declaredName"])) in fprime_graph


def test_the_fprime_models_root_namespaces_take_the_base_of_a_sole_library_package(
    fprime_elements, fprime_configuration
):
    by_id = {item["@id"]: item for item in fprime_elements}
    bases = element_bases(fprime_elements, fprime_configuration)
    held = set()
    for root in (item for item in fprime_elements if item["@type"] == "Namespace"):
        if root["owner"]:
            continue
        packages = frozenset(
            by_id[owned["@id"]]["qualifiedName"]
            for relationship in root["ownedRelationship"]
            for owned in by_id[relationship["@id"]].get("ownedRelatedElement") or []
            if by_id[owned["@id"]]["@type"] == "LibraryPackage"
        )
        held.add((packages, bases[root["@id"]]))
    project = fprime_configuration.project_base()
    assert held == {
        (frozenset({"FprimeDictionary"}), fprime_configuration.library_base("FprimeDictionary")),
        (frozenset({"WeftProfile"}), fprime_configuration.library_base("WeftProfile")),
        (frozenset({"Fw", "Svc"}), project),
        (frozenset(), project),
    }


def test_concerns_are_minted_from_declared_short_names(library, tmp_path):
    from weft.toolkit import full_json

    source = tmp_path / "concerns.sysml"
    source.write_text(
        "package C { concern def <'CON-1'> Safety; concern <'CON-2'> safety : Safety; }",
        encoding="utf-8",
    )
    graph = derive(full_json(tmp_path, [source], library), Configuration(BASE))
    for short_name, metaclass in (("CON-1", "ConcernDefinition"), ("CON-2", "ConcernUsage")):
        assert (
            URIRef(f"{BASE}requirement/{short_name}"),
            RDF.type,
            URIRef(SYSML + metaclass),
        ) in graph


def test_a_documentation_body_keeps_each_comment_opener_it_holds(library, tmp_path):
    from weft.toolkit import full_json

    source = tmp_path / "doc.sysml"
    source.write_text(
        "package D {\n"
        "\trequirement <'R-1'> r {\n"
        "\t\tdoc /* Reads src/*.py and docs/*.md */\n"
        "\t}\n"
        "}\n",
        encoding="utf-8",
    )
    graph = derive(full_json(tmp_path, [source], library), Configuration(BASE))
    assert set(graph.objects(None, TOOLKIT_PROPERTY.body)) == {
        Literal("Reads src/*.py and docs/*.md ")
    }


@pytest.mark.parametrize("metaclass", ["SatisfyRequirementUsage", "ViewpointUsage", "PartUsage"])
def test_other_elements_with_a_short_name_are_minted_from_their_element_id(metaclass):
    item = element(metaclass, declaredShortName="X-1")
    graph = derive([item], Configuration(BASE))
    assert set(graph.subjects()) == {URIRef(f"{BASE}element/{item['elementId']}")}


def test_a_standard_library_reference_keeps_omgs_identifier(library, model_graph):
    import sysmlv2

    session = sysmlv2.Session.from_sources([("probe.sysml", "package Probe;")])
    session.load_library(str(library))
    real = session.resolve("ScalarValues::Real")
    assert session.is_library_element(real)
    assert URIRef(STANDARD_LIBRARY + session.element_id(real)) in set(model_graph.objects())


def test_a_project_without_a_configured_base_fails_and_mints_nothing(model_elements):
    with pytest.raises(ConfigurationError, match=r"project\.base is not set"):
        derive(model_elements, Configuration(None, {"PumpLibrary": BASE, "WeftProfile": BASE}))


def test_two_requirements_with_one_short_name_fail():
    first = element("RequirementUsage", declaredShortName="REQ-1", qualifiedName="P::a")
    second = element("RequirementUsage", declaredShortName="REQ-1", qualifiedName="P::b")
    with pytest.raises(DerivationError, match=r"P::a and P::b would both be minted"):
        derive([first, second], Configuration(BASE))


def test_a_short_name_is_escaped_outside_letters_digits_hyphen_and_underscore():
    assert escape_name("REQ-0_1") == "REQ-0_1"
    assert escape_name("a.b~c d/é") == "a%2Eb%7Ec%20d%2F%C3%A9"


def test_owned_relationships_are_an_rdf_list_in_source_order(library, tmp_path):
    from weft.toolkit import full_json

    source = tmp_path / "ordered.sysml"
    source.write_text("package Ordered { part gamma; part alpha; part beta; }", encoding="utf-8")
    graph = derive(full_json(tmp_path, [source], library), Configuration(BASE))
    rows = graph.query(
        """
        SELECT ?name (COUNT(?step) AS ?position) WHERE {
          ?package a sysml:Package ; tk:ownedRelationship ?list .
          ?list rdf:rest* ?step .
          ?step rdf:rest* ?node .
          ?node rdf:first ?membership .
          ?membership tk:ownedMemberElement/tk:declaredName ?name .
        }
        GROUP BY ?node ?name
        ORDER BY ?position
        """,
        initNs={"sysml": SYSML, "tk": TOOLKIT_PROPERTY, "rdf": RDF},
    )
    names = [str(binding[Variable("name")]) for binding in rows.bindings]
    assert names == ["gamma", "alpha", "beta"]


def test_only_owned_relationship_is_an_rdf_list():
    first = element("FeatureMembership")
    second = element("FeatureMembership")
    feature = element(
        "Feature",
        ownedRelationship=[ref(first), ref(second)],
        chainingFeature=[ref(first), ref(second)],
    )
    graph = derive([feature, first, second], Configuration(BASE))
    subject = URIRef(f"{BASE}element/{feature['elementId']}")
    (head,) = graph.objects(subject, TOOLKIT_PROPERTY.ownedRelationship)
    assert isinstance(head, BNode)
    assert list(Collection(graph, head)) == [
        URIRef(f"{BASE}element/{first['elementId']}"),
        URIRef(f"{BASE}element/{second['elementId']}"),
    ]
    assert len(list(graph.objects(subject, TOOLKIT_PROPERTY.chainingFeature))) == 2
