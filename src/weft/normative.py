"""Derive the normative graph from sysml-toolkit's full interchange JSON.

``docs/graph-contract.md`` states the mapping this module implements: the IRIs
it mints, the triples it emits, and the range of each property.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from rdflib import RDF, BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.term import Node

from weft.configuration import Configuration
from weft.junit import PYTEST_NODE_ID, is_pytest_node_id, junit_identifier
from weft.metamodel import Metaclass, Metamodel, load_metamodel
from weft.profile import TRACE_LINKS, TRACE_PROPERTIES, trace_property
from weft.vocabulary import OSLC_QM, OSLC_RM, PROFILE_PROPERTY, TOOLKIT_PROPERTY

Element = Mapping[str, Any]

STANDARD_LIBRARY = "urn:uuid:"
"""The IRI prefix of a standard-library element, whose UUID is OMG's identifier."""

REQUIREMENT_METACLASSES = frozenset(
    {"RequirementUsage", "RequirementDefinition", "ConcernUsage", "ConcernDefinition"}
)
ORDERED_PROPERTIES = frozenset({"ownedRelationship"})
IMPORT_METACLASSES = frozenset({"NamespaceImport", "MembershipImport"})
COMMENTS = (["Comment"], ["Documentation"])
UNMAPPED_KEYS = frozenset({"@id", "@type", "elementId", "aliasIds"})
NAME_CHARACTERS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")


class DerivationError(ValueError):
    """The toolkit's JSON cannot be mapped to the graph contract."""


def escape_name(name: str) -> str:
    """Return ``name`` with each character outside ``[A-Za-z0-9_-]`` percent-escaped as UTF-8."""
    return "".join(
        character
        if character in NAME_CHARACTERS
        else "".join(f"%{byte:02X}" for byte in character.encode("utf-8"))
        for character in name
    )


def is_reference(value: Any) -> bool:
    """Return whether a JSON value is a reference, an object carrying ``@id``."""
    return isinstance(value, dict) and "@id" in value


def library_packages(elements: Iterable[Element]) -> list[str]:
    """Return the qualified names of the library packages among ``elements``.

    Raises:
        DerivationError: A library package has no qualified name.
    """
    names = []
    for element in elements:
        if element["@type"] == "LibraryPackage":
            if not element.get("qualifiedName"):
                raise DerivationError(f"library package {element['@id']} has no qualified name")
            names.append(element["qualifiedName"])
    return names


def mint(element: Element, base: str) -> URIRef:
    """Return the IRI of an element under ``base``, its project's or its library package's.

    Raises:
        DerivationError: The element has no ``elementId``.
    """
    short_name = element.get("declaredShortName")
    if element["@type"] in REQUIREMENT_METACLASSES and short_name:
        return URIRef(f"{base}requirement/{escape_name(short_name)}")
    if not element.get("elementId"):
        raise DerivationError(f"{element['@type']} {element['@id']} has no elementId")
    return URIRef(f"{base}element/{element['elementId']}")


def reference(element: Element, key: str) -> str | None:
    """Return the ``@id`` a single-valued reference property holds, or ``None``."""
    value = element.get(key)
    return value["@id"] if isinstance(value, dict) else None


def sole_library_package(element: Element, by_id: Mapping[str, Element]) -> str | None:
    """Return the qualified name of the one library package a root namespace holds.

    Returns ``None`` unless ``element`` is a namespace with no owner whose owned
    relationships, other than imports and the memberships of owned comments
    and documentation, are exactly one membership that owns exactly one
    element, a library package.
    """
    if element["@type"] != "Namespace" or reference(element, "owner") is not None:
        return None
    held: list[list[Element | None]] = []
    for owned in element.get("ownedRelationship") or []:
        relationship = by_id.get(owned["@id"])
        if relationship is None:
            return None
        if relationship["@type"] in IMPORT_METACLASSES:
            continue
        members = [by_id.get(item["@id"]) for item in relationship.get("ownedRelatedElement") or []]
        if [member and member["@type"] for member in members] in COMMENTS:
            continue
        held.append(members)
    if len(held) != 1 or len(held[0]) != 1:
        return None
    package = held[0][0]
    if package is None:
        return None
    return package["qualifiedName"] if package["@type"] == "LibraryPackage" else None


def library_package_members(elements: Sequence[Element]) -> dict[str, str]:
    """Return, by ``@id``, the qualified name of the nearest library package that owns each element.

    A library package is its own nearest library package. Ownership is read from
    ``owner`` and, for a relationship, ``owningRelatedElement``. A root namespace
    for which ``sole_library_package`` names a package, and every element it
    owns, belong to that package. Other elements outside every library package
    are absent.
    """
    by_id = {element["@id"]: element for element in elements}
    found: dict[str, str | None] = {}

    def nearest(identifier: str | None) -> str | None:
        if identifier is None or identifier not in by_id:
            return None
        if identifier not in found:
            element = by_id[identifier]
            if element["@type"] == "LibraryPackage":
                found[identifier] = element["qualifiedName"]
            elif (package := sole_library_package(element, by_id)) is not None:
                found[identifier] = package
            else:
                owner = reference(element, "owner") or reference(element, "owningRelatedElement")
                found[identifier] = nearest(owner)
        return found[identifier]

    return {
        element["@id"]: package
        for element in elements
        if (package := nearest(element["@id"])) is not None
    }


def element_bases(elements: Sequence[Element], configuration: Configuration) -> dict[str, str]:
    """Return, by ``@id``, the base each element is minted under.

    An element of a library package is minted under that package's base, and
    every other element under the project's base.

    Raises:
        weft.configuration.ConfigurationError: The project's base or a library
            package's base is not configured.
    """
    project_base = configuration.project_base()
    packages = {
        package: configuration.library_base(package) for package in library_packages(elements)
    }
    members = library_package_members(elements)
    return {
        element["@id"]: packages[members[element["@id"]]]
        if element["@id"] in members
        else project_base
        for element in elements
    }


def mint_all(elements: Sequence[Element], bases: Mapping[str, str]) -> dict[str, URIRef]:
    """Return the IRI of every element, by ``@id``, under the base ``bases`` gives it.

    Raises:
        DerivationError: Two elements share an ``@id`` or would share an IRI.
    """
    minted: dict[str, URIRef] = {}
    owners: dict[URIRef, Element] = {}
    for element in elements:
        if element["@id"] in minted:
            raise DerivationError(f"two elements have the @id {element['@id']}")
        iri = mint(element, bases[element["@id"]])
        if iri in owners:
            first = owners[iri]
            raise DerivationError(
                f"{first.get('qualifiedName') or first['@id']} and "
                f"{element.get('qualifiedName') or element['@id']} would both be minted as {iri}"
            )
        owners[iri] = element
        minted[element["@id"]] = iri
    return minted


def element_iris(elements: Sequence[Element], configuration: Configuration) -> dict[str, URIRef]:
    """Return the IRI :func:`derive` mints for each element, by ``@id``.

    Raises:
        weft.configuration.ConfigurationError: The project's base or a library
            package's base is not configured.
        DerivationError: An element has no ``elementId``, or two elements share
            an ``@id`` or would share an IRI.
    """
    return mint_all(elements, element_bases(elements, configuration))


def standard_library_iri(identifier: str) -> URIRef:
    """Return the IRI of a standard-library element from its OMG identifier.

    Raises:
        DerivationError: The identifier is not a UUID.
    """
    try:
        return URIRef(STANDARD_LIBRARY + str(uuid.UUID(identifier)))
    except ValueError:
        raise DerivationError(
            f"{identifier!r} is in no project document and is not a UUID, so it is "
            "neither a project element nor a standard-library element"
        ) from None


def literal(metaclass: Metaclass, key: str, value: Any) -> Literal:
    """Return the literal for one scalar JSON value.

    Raises:
        DerivationError: The schema declares ``key`` a reference, or the value is
            not a string, number, or boolean.
    """
    if key in metaclass.references:
        raise DerivationError(
            f"{metaclass.name}.{key} holds a literal, and the schema declares it a "
            f"reference to {metaclass.references[key]}"
        )
    if not isinstance(value, str | int | float | bool):
        raise DerivationError(f"{metaclass.name}.{key} holds {value!r}, which is no JSON scalar")
    return Literal(value)


def emit(
    graph: Graph,
    subject: URIRef,
    metaclass: Metaclass,
    key: str,
    value: Any,
    minted: Mapping[str, URIRef],
) -> None:
    """Add the triples of one JSON property to ``graph``.

    Raises:
        DerivationError: The value holds a reference and the schema declares no
            range for ``key`` in the metaclass, holds a literal where the schema
            declares a reference, or mixes references and literals.
    """
    values = value if isinstance(value, list) else [value]
    references = [is_reference(item) for item in values]
    predicate = TOOLKIT_PROPERTY[key]
    if not any(references):
        for item in values:
            graph.add((subject, predicate, literal(metaclass, key, item)))
        return
    if not all(references):
        raise DerivationError(f"{metaclass.name}.{key} mixes references and literals")
    if key not in metaclass.references:
        raise DerivationError(
            f"{metaclass.name}.{key} holds a reference, and the schema declares no range for it"
        )
    objects: list[Node] = [
        minted.get(item["@id"]) or standard_library_iri(item["@id"]) for item in values
    ]
    if key in ORDERED_PROPERTIES:
        head = BNode()
        Collection(graph, head, objects)
        graph.add((subject, predicate, head))
    else:
        for item in objects:
            graph.add((subject, predicate, item))


def describe(element: Element) -> str:
    """Return an element's qualified name, or its metaclass and ``@id`` when it has none."""
    return element.get("qualifiedName") or f"{element['@type']} {element['@id']}"


def value_expression(feature: Element, by_id: Mapping[str, Element]) -> Element | None:
    """Return the expression a feature's ``FeatureValue`` holds, or ``None`` if it has none."""
    for relationship in feature.get("ownedRelationship") or []:
        membership = by_id.get(relationship["@id"])
        if membership is not None and membership["@type"] == "FeatureValue":
            return by_id.get(reference(membership, "value") or "")
    return None


def string_values(expression: Element, by_id: Mapping[str, Element], where: str) -> list[str]:
    """Return the strings a string literal or a parenthesized list of them holds, in order.

    ``()`` and ``null`` hold no strings.

    Raises:
        DerivationError: The expression holds anything other than string literals.
    """
    if expression["@type"] == "LiteralString":
        return [expression["value"]]
    if expression["@type"] == "NullExpression":
        return []
    if expression["@type"] == "OperatorExpression" and expression.get("operator") == ",":
        strings = []
        # Not `argument`: for a list of three or more, the toolkit's flat expression lists two.
        for relationship in expression.get("ownedRelationship") or []:
            membership = by_id[relationship["@id"]]
            if membership["@type"] != "ParameterMembership":
                continue
            operand = value_expression(by_id[membership["ownedMemberElement"]["@id"]], by_id)
            if operand is None:
                raise DerivationError(f"{where} has a list operand with no value")
            strings.extend(string_values(operand, by_id, where))
        return strings
    raise DerivationError(
        f"{where} holds a {expression['@type']}, not a string or a list of strings"
    )


def split_key(key: str, where: str) -> tuple[str, str]:
    """Return the kind and the identifier of a trace key ``kind:identifier``.

    Raises:
        DerivationError: The key is not of the form ``kind:identifier``.
    """
    kind, separator, identifier = key.partition(":")
    if not (kind and separator and identifier):
        raise DerivationError(f"{where} holds {key!r}, which is not of the form kind:identifier")
    return kind, identifier


def resolve_key(key: str, configuration: Configuration, where: str) -> URIRef:
    """Return the IRI the record ``kind:identifier`` is minted as.

    Raises:
        DerivationError: The key is not of the form ``kind:identifier``.
        weft.configuration.ConfigurationError: The key's kind has no configured base.
    """
    kind, identifier = split_key(key, where)
    return URIRef(configuration.key_base(kind) + escape_name(identifier))


def resolve_trace_key(key: str, configuration: Configuration, where: str) -> URIRef:
    """Return the IRI a trace key ``kind:identifier`` of the model resolves to.

    An identifier that holds ``::`` before any ``[``, under a kind whose
    configured identifier form is ``pytest-node-id``, is read as a pytest node
    ID (``weft.junit.is_pytest_node_id``) and resolves as
    the identifier pytest's JUnit XML gives that test
    (``weft.junit.junit_identifier``). Every other key resolves as
    :func:`resolve_key` states.

    Raises:
        DerivationError: The key is not of the form ``kind:identifier``.
        weft.configuration.ConfigurationError: The key's kind has no configured base.
    """
    kind, identifier = split_key(key, where)
    if configuration.key_identifiers.get(kind) == PYTEST_NODE_ID and is_pytest_node_id(identifier):
        identifier = junit_identifier(identifier)
    return URIRef(configuration.key_base(kind) + escape_name(identifier))


def specializations(elements: Sequence[Element], qualified_name: str) -> set[str]:
    """Return the ``@id`` of each classifier named ``qualified_name`` or specializing one.

    Specialization is read from the ``Subclassification`` elements among
    ``elements``, directly or through intermediate classifiers.
    """
    found = {
        element["@id"] for element in elements if element.get("qualifiedName") == qualified_name
    }
    edges = [
        (reference(element, "subclassifier"), reference(element, "superclassifier"))
        for element in elements
        if element["@type"] == "Subclassification"
    ]
    grown = True
    while grown:
        grown = False
        for specific, general in edges:
            if general in found and specific is not None and specific not in found:
                found.add(specific)
                grown = True
    return found


def superclassifiers(elements: Sequence[Element]) -> dict[str, list[str]]:
    """Return the ``@id`` of each classifier's direct superclassifiers, by ``@id``."""
    general: dict[str, list[str]] = {}
    for element in elements:
        if element["@type"] != "Subclassification":
            continue
        specific = reference(element, "subclassifier")
        superclassifier = reference(element, "superclassifier")
        if specific is not None and superclassifier is not None:
            general.setdefault(specific, []).append(superclassifier)
    return general


def specialization_closure(
    start: str | None, definitions: set[str], general: Mapping[str, list[str]]
) -> dict[str, set[str]]:
    """Return each definition in ``definitions`` that ``start`` is or specializes, in
    breadth-first order, with the definitions it specializes directly or transitively.

    ``general`` is read once for each definition returned.
    """
    direct: dict[str, list[str]] = {}
    pending = [start]
    while pending:
        identifier = pending.pop(0)
        if identifier is None or identifier in direct or identifier not in definitions:
            continue
        direct[identifier] = [item for item in general.get(identifier, []) if item in definitions]
        pending.extend(direct[identifier])
    closure: dict[str, set[str]] = {}
    for identifier in direct:
        reached: set[str] = set()
        frontier = list(direct[identifier])
        while frontier:
            item = frontier.pop()
            if item not in reached:
                reached.add(item)
                frontier.extend(direct.get(item, []))
        closure[identifier] = reached
    return closure


def trace_keys(feature: Element, definition: Element, by_id: Mapping[str, Element]) -> list[str]:
    """Return the keys a definition's trace feature binds.

    Raises:
        DerivationError: The feature holds a value that is not a key or a list of keys.
    """
    expression = value_expression(feature, by_id)
    where = f"{TRACE_LINKS}.{feature.get('name')} on {describe(definition)}"
    return [] if expression is None else string_values(expression, by_id, where)


def trace_features(
    usage: Element,
    definitions: set[str],
    general: Mapping[str, list[str]],
    by_id: Mapping[str, Element],
) -> list[tuple[Element, str]]:
    """Return the features that give ``usage`` its trace keys, each with the element it
    is owned by, described for messages.

    The usage's own features come first. For each feature name the usage binds
    no value to, the feature added is the one given a value by the most specific
    of the definitions between the usage's metadata definition and
    ``WeftProfile::TraceLinks`` that give one: a definition's value replaces the
    value of every definition it specializes.

    Raises:
        DerivationError: Two definitions, neither of which specializes the other
            or which specialize each other through a cycle, bind different keys
            to a feature of the same name that no more specific owner binds.
    """
    annotated = ", ".join(
        describe(by_id[item["@id"]]) if item["@id"] in by_id else item["@id"]
        for item in usage.get("annotatedElement") or []
    )
    location = usage.get("qualifiedName") or f"the metadata usage on {annotated}"
    features = [(by_id[owned["@id"]], location) for owned in usage.get("ownedFeature") or []]
    bound_by_usage = {
        feature.get("name")
        for feature, _ in features
        if value_expression(feature, by_id) is not None
    }
    closure = specialization_closure(reference(usage, "metadataDefinition"), definitions, general)
    binders: dict[str | None, list[tuple[Element, str]]] = {}
    for identifier in closure:
        for owned in by_id[identifier].get("ownedFeature") or []:
            feature = by_id[owned["@id"]]
            name = feature.get("name")
            if name not in bound_by_usage and value_expression(feature, by_id) is not None:
                binders.setdefault(name, []).append((feature, identifier))
    for name, bound in binders.items():
        specific = [
            (feature, identifier)
            for feature, identifier in bound
            if not any(
                identifier in closure[other] and other not in closure[identifier]
                for _, other in bound
            )
        ]
        first_feature, first = specific[0]
        first_keys = trace_keys(first_feature, by_id[first], by_id)
        for feature, identifier in specific[1:]:
            if set(trace_keys(feature, by_id[identifier], by_id)) != set(first_keys):
                relation = (
                    "which specialize each other through a cycle"
                    if first in closure[identifier]
                    else "neither of which specializes the other"
                )
                raise DerivationError(
                    f"{TRACE_LINKS}.{name} on {location} is bound to different keys by "
                    f"{describe(by_id[first])} and {describe(by_id[identifier])}, {relation}"
                )
        features.append((first_feature, describe(by_id[first])))
    return features


def trace_links(
    elements: Sequence[Element],
    minted: Mapping[str, URIRef],
    configuration: Configuration,
) -> list[tuple[URIRef, URIRef, URIRef]]:
    """Return the trace link triples of every metadata usage of ``WeftProfile::TraceLinks``
    or of a metadata definition that specializes it.

    Each key a trace feature holds becomes one triple from each annotated element
    to the key's IRI, under the property ``weft.profile.trace_property`` gives the
    feature for the element's metaclass. The trace features are the usage's own and
    those bound in the specializations of ``TraceLinks`` it instantiates; a
    value the usage binds replaces a definition's for the feature of the same
    name, and a definition's replaces the value of every definition it
    specializes.

    Raises:
        DerivationError: A feature has a name the profile does not define,
            holds a value that is not a key or a list of keys, or is bound to
            different keys by two definitions neither of which specializes the
            other or which specialize each other through a cycle.
        weft.configuration.ConfigurationError: A key's kind has no configured base.
    """
    by_id = {element["@id"]: element for element in elements}
    definitions = specializations(elements, TRACE_LINKS)
    general = superclassifiers(elements)
    triples: list[tuple[URIRef, URIRef, URIRef]] = []
    for usage in elements:
        if usage["@type"] != "MetadataUsage":
            continue
        if reference(usage, "metadataDefinition") not in definitions:
            continue
        subjects = [
            (
                minted.get(item["@id"]) or standard_library_iri(item["@id"]),
                by_id.get(item["@id"], {}).get("@type", ""),
            )
            for item in usage.get("annotatedElement") or []
        ]
        for feature, owner in trace_features(usage, definitions, general, by_id):
            name = feature.get("name") or ""
            where = f"{TRACE_LINKS}.{feature.get('name')} on {owner}"
            if name not in TRACE_PROPERTIES:
                raise DerivationError(f"{where} is not a feature of {TRACE_LINKS}")
            expression = value_expression(feature, by_id)
            keys = [] if expression is None else string_values(expression, by_id, where)
            for key in keys:
                iri = resolve_trace_key(key, configuration, where)
                triples.extend(
                    (subject, trace_property(name, metaclass), iri)
                    for subject, metaclass in subjects
                )
    return triples


def derive(
    elements: Sequence[Element],
    configuration: Configuration,
    metamodel: Metamodel | None = None,
) -> Graph:
    """Derive the normative graph of one project.

    Args:
        elements: The toolkit's full interchange JSON for the project's sources,
            one object per element, with every reference that is not to one of
            these elements resolved into the standard library.
        configuration: The project's configuration. It names the project's base,
            the base of every library package among ``elements``, and the base
            of every key kind the trace metadata uses.
        metamodel: The metaclass table; the one shipped in the package by default.

    Returns:
        The graph. Nothing is minted when an error is raised.

    Raises:
        weft.configuration.ConfigurationError: The project's base, a library
            package's base, or a trace key kind's base is not configured.
        DerivationError: An element's metaclass is not in the schema, a property's
            range cannot be decided from the schema, two elements would share an
            IRI, or the trace metadata holds a value that is not a key.
    """
    minted = element_iris(elements, configuration)
    metamodel = metamodel or load_metamodel()
    graph = Graph()
    graph.bind("sysml", "https://www.omg.org/spec/SysML/20250201/")
    graph.bind("tk", TOOLKIT_PROPERTY)
    graph.bind("oslc_rm", OSLC_RM)
    graph.bind("oslc_qm", OSLC_QM)
    graph.bind("wp", PROFILE_PROPERTY)
    links = trace_links(elements, minted, configuration)
    for element in elements:
        metaclass = metamodel.metaclasses.get(element["@type"])
        if metaclass is None:
            raise DerivationError(f"metaclass {element['@type']} is not in the toolkit's schema")
        subject = minted[element["@id"]]
        graph.add((subject, RDF.type, metaclass.iri))
        for key, value in element.items():
            if key in UNMAPPED_KEYS or value is None or value == []:
                continue
            emit(graph, subject, metaclass, key, value, minted)
    for triple in links:
        graph.add(triple)
    return graph
