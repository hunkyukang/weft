"""The intents Weft ships: a shape graph and one CONSTRUCT query per input (decision 0010).

Each intent is a directory of ``src/weft/intents/`` holding ``intent.toml`` and
``shape.ttl``. ``intent.toml`` names the intent's label, the node shape of
``shape.ttl`` that a run targets at its focus element, the query that reads
the selected ref's version holon, and the query that reads a source holon of
each adapter the intent reads::

    label = "Verification task for a requirement"
    focus = "RequirementShape"
    version = "requirement.rq"

    [sources]
    dictionary = "dictionary.rq"

A query is named by its file in ``src/weft/intents/queries/``, which every
intent reads its queries from. The shape graph's IRI is ``{INTENT}{name}``
and its shapes are minted under ``{INTENT}{name}#``. Each property shape of the
focus shape states a path from the focus element: an IRI, an ``sh:inversePath``
of one, or a list of two or more of those. The shape graph holds exactly the
triples :func:`read_shapes` reads by walking from the focus shape, so every
result of a run names the path of a property shape of the focus shape. A query
file holds no ``#`` except in the IRI of a line that holds only a
``PREFIX`` or ``BASE`` declaration, because its text is emitted as a template's
``cga:constructQuery``. A query holds no ``FROM`` clause, ``FROM NAMED`` clause, or
``SERVICE`` pattern, because rdflib loads the graph a dataset clause names and sends a
``SERVICE`` pattern to the endpoint it names, and both are outside the run's inputs.

A project's intents are the directories under the directory its configuration
names (decision 0010, Project intents). :func:`intent_directories` lists them, and
no function reads one.
"""

from __future__ import annotations

import os
import re
import tomllib
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from rdflib import OWL, RDF, RDFS, XSD, BNode, Graph, Literal, Namespace, URIRef
from rdflib.plugins.sparql import prepareQuery
from rdflib.plugins.sparql.parser import parseQuery
from rdflib.plugins.sparql.parserutils import CompValue
from rdflib.term import Node

from weft.configuration import (
    ADAPTERS,
    Configuration,
    ConfigurationError,
    checked_path,
    intent_setting,
    intents_setting,
)
from weft.vocabulary import CONTRACT_VERSION, INTENT

SH = Namespace("http://www.w3.org/ns/shacl#")

INTENTS = Path(__file__).with_name("intents")
"""The directory of the intents Weft ships, one subdirectory per intent."""

QUERIES = INTENTS / "queries"
"""The directory of the intents' CONSTRUCT queries."""

DEFINITION_FILE = "intent.toml"
SHAPES_FILE = "shape.ttl"
DEFINITION_KEYS = frozenset({"label", "focus", "version", "sources"})
"""The keys of the ``intent.toml`` of an intent Weft ships."""
CONTRACT_KEY = "contract"
PROJECT_DEFINITION_KEYS = DEFINITION_KEYS | {CONTRACT_KEY}
"""The keys of the ``intent.toml`` of a project's intent."""
VERSION_NUMBER = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
VS = Namespace("http://www.w3.org/2003/06/sw-vocab-status/ns#")
DECLARATION = re.compile(r"\s*(?:PREFIX\s+[^\s<>#]*:|BASE)\s*<[^<>\s]*>\s*", re.IGNORECASE)


class IntentError(ValueError):
    """An intent's definition is malformed."""


class Step(NamedTuple):
    """One step of a property shape's path: a property, read forward or inverse."""

    predicate: URIRef
    """The property."""
    inverse: bool
    """Whether the step is ``sh:inversePath`` of :attr:`predicate`."""

    def sparql(self) -> str:
        """Return the step in SPARQL property-path syntax, ``<p>`` or ``^<p>``."""
        return f"{'^' if self.inverse else ''}{self.predicate.n3()}"


class PropertyPath(NamedTuple):
    """The path of a property shape, a sequence of one or more steps."""

    steps: tuple[Step, ...]
    """The steps, in order from the focus node."""

    def sparql(self) -> str:
        """Return the path in SPARQL property-path syntax, such as ``^<p>/<q>``."""
        return "/".join(step.sparql() for step in self.steps)


def shape_graph(name: str) -> str:
    """Return the IRI of the shape graph of the intent ``name`` Weft ships."""
    return f"{INTENT}{name}"


class IntentDefinition(NamedTuple):
    """An intent Weft ships."""

    name: str
    """The intent's name, its directory's name."""
    label: str
    """The intent's label."""
    shapes: Graph
    """The intent's shape graph."""
    focus: URIRef
    """The node shape a run targets at its focus element."""
    paths: Mapping[URIRef, PropertyPath]
    """The path of each property shape of the focus shape, by the property shape."""
    version_query: str
    """The CONSTRUCT query that reads the selected ref's version holon."""
    source_queries: Mapping[str, str]
    """The CONSTRUCT query that reads a source holon, by the adapter that wrote it."""
    query_files: Mapping[str, str]
    """The file in :data:`QUERIES` of each query, by input: ``version`` or an adapter."""

    @property
    def iri(self) -> str:
        """Return the IRI of the intent's shape graph."""
        return shape_graph(self.name)


def shipped_intents() -> list[str]:
    """Return the names of the intents Weft ships, in name order."""
    return sorted(path.parent.name for path in INTENTS.glob(f"*/{DEFINITION_FILE}"))


def intent_directories(top: Path, configuration: Configuration, named: str) -> list[str]:
    """Return the names of the directories under the project's intents directory, in name order.

    No file in a directory is read, so a name is listed whatever its directory
    holds, the project's ``queries`` directory included.

    Args:
        top: The top level of the repository.
        configuration: The working tree's configuration.
        named: The configuration file's name in error messages.

    Returns:
        The names, or no name when the configuration has no ``intents`` key.

    Raises:
        weft.configuration.ConfigurationError: The ``intents`` value is not a
            path ``weft.configuration.checked_path`` accepts, or names no
            directory under ``top``.
        OSError: The directory cannot be listed.
    """
    if configuration.intents_directory is None:
        return []
    value = checked_path(configuration.intents_directory, intents_setting(), named)
    directory = top / value
    if not os.path.isdir(directory):
        raise ConfigurationError(
            f"{named}: {intents_setting()} names {value!r}, which is no directory of the "
            f"working tree at {top}"
        )
    return sorted(entry.name for entry in directory.iterdir() if entry.is_dir())


def refuse_shared_names(
    configuration: Configuration, directories: Collection[str], named: str
) -> None:
    """Refuse a table whose name is both an intent Weft ships and one of the project's.

    Args:
        configuration: The working tree's configuration.
        directories: The names :func:`intent_directories` returns for it.
        named: The configuration file's name in error messages.

    Raises:
        weft.configuration.ConfigurationError: An ``[intent.<name>]`` table's
            name is a shipped intent's and is in ``directories``. The error
            holds one problem per such table, which names the intent and the
            directory of each definition.
    """
    shipped = shipped_intents()
    problems = [
        f"{named}: {intent_setting(intent.name)} names both the intent Weft ships in "
        f"{INTENTS / intent.name} and the project's intent in "
        f"{configuration.intents_directory}/{intent.name}; the project's intent needs "
        "another name"
        for intent in configuration.intents
        if intent.name in shipped and intent.name in directories
    ]
    if problems:
        raise ConfigurationError(*problems)


def contract_version(value: object) -> tuple[int, int, int]:
    """Return the major, minor, and patch version ``value`` states.

    Raises:
        IntentError: ``value`` is not a string of three non-negative integers
            joined by ``.``, each of at most nine ASCII digits without a leading zero.
    """
    stated = VERSION_NUMBER.fullmatch(value) if isinstance(value, str) else None
    if stated is None:
        raise IntentError(f"{value!r} is not three non-negative integers joined by '.'")
    major, minor, patch = (int(number) for number in stated.groups())
    return major, minor, patch


def reads_contract(stated: str, installed: str = CONTRACT_VERSION) -> bool:
    """Return whether a project intent written against the contract ``stated`` is read.

    It is read when ``stated`` has the major and minor version of
    ``installed`` and a patch version not later than its patch version
    (decision 0010, Project intents).

    Raises:
        IntentError: Either version is one :func:`contract_version` refuses.
        NotImplementedError: The major version of ``installed`` is not 0;
            the rule for such a contract is not decided.
    """
    major, minor, patch = contract_version(stated)
    held = contract_version(installed)
    if held[0] != 0:
        raise NotImplementedError(f"no rule states which intents contract {installed} reads")
    return (major, minor) == held[:2] and patch <= held[2]


def fragment(data: Graph, paths: Iterable[PropertyPath], node: Node) -> Graph:
    """Return the triples of ``data`` that ``paths`` traverse from ``node``.

    Each path is followed from ``node`` step by step, and each triple a step
    matches from a node the previous step reached is in the fragment.
    """
    found = Graph()
    for path in paths:
        reached = {node}
        for step in path.steps:
            following = set()
            for current in reached:
                if step.inverse:
                    for value in data.subjects(step.predicate, current):
                        found.add((value, step.predicate, current))
                        following.add(value)
                else:
                    for value in data.objects(current, step.predicate):
                        found.add((current, step.predicate, value))
                        following.add(value)
            reached = following
    return found


def comment_lines(text: str) -> list[str]:
    """Return the lines of a query that hold a ``#`` outside a ``PREFIX`` or ``BASE`` IRI.

    A line that is one ``PREFIX`` or ``BASE`` declaration, and nothing else,
    may hold ``#`` in its IRI. Any other ``#``, in a comment, an IRI, or a
    string, is reported.
    """
    return [line for line in text.splitlines() if "#" in line and not DECLARATION.fullmatch(line)]


def outside_reads(text: str) -> list[str]:
    """Return the forms of a SPARQL query that read a graph from outside its input.

    Returns:
        Those of ``a FROM NAMED clause``, ``a FROM clause``, and
        ``a SERVICE pattern`` the parsed query holds at any depth, in that order.

    Raises:
        pyparsing.ParseException: ``text`` is not a SPARQL query.
    """
    found = set()
    pending: list[object] = [parseQuery(text)]
    while pending:
        node = pending.pop()
        if isinstance(node, CompValue):
            if node.name == "DatasetClause":
                found.add("a FROM NAMED clause" if "named" in node else "a FROM clause")
            elif node.name == "ServiceGraphPattern":
                found.add("a SERVICE pattern")
            pending.extend(node.values())
        elif isinstance(node, Sequence) and not isinstance(node, str):
            pending.extend(node)
    return sorted(found)


def check_query(text: str, named: str) -> None:
    """Refuse a query that an intent cannot read an input with.

    Args:
        text: The query.
        named: What names the query's file, at the start of an error message.

    Raises:
        IntentError: ``text`` holds a line :func:`comment_lines` returns, is
            no CONSTRUCT query, or holds a form :func:`outside_reads` returns.
    """
    stray = comment_lines(text)
    if stray:
        raise IntentError(
            f"{named}, which holds a # outside the IRI of a PREFIX or BASE line: {stray[0]!r}"
        )
    try:
        form = prepareQuery(text).algebra.name
    except Exception as error:
        raise IntentError(f"{named}, which rdflib does not read as a query: {error}") from error
    if form != "ConstructQuery":
        raise IntentError(f"{named}, which is not a CONSTRUCT query")
    outside = outside_reads(text)
    if outside:
        raise IntentError(
            f"{named}, which holds {' and '.join(outside)}; an intent's query reads only the "
            "input its run gives it"
        )


def read_query(file: object, setting: str, directory: Path) -> tuple[str, str]:
    """Return the name and text of the CONSTRUCT query in the file :data:`QUERIES` holds.

    Raises:
        IntentError: ``file`` is not the name of a file in :data:`QUERIES`,
            or :func:`check_query` refuses the query it holds.
    """
    if not isinstance(file, str) or "/" in file or not (QUERIES / file).is_file():
        raise IntentError(f"{directory}: {setting} names no file of {QUERIES}: {file!r}")
    text = (QUERIES / file).read_text(encoding="utf-8")
    check_query(text, f"{directory}: {setting} names {file}")
    return file, text


class Rule(NamedTuple):
    """The values a predicate may take on one kind of node of an intent's shape graph."""

    form: str
    """The values allowed, as an error names them."""
    accepts: Callable[[Node], bool]
    """Whether a value is allowed."""
    least: int
    """The fewest values the node holds."""
    most: int | None
    """The most values the node holds, or ``None`` for no limit."""


def is_literal(value: Node) -> bool:
    """Return whether ``value`` is a literal."""
    return isinstance(value, Literal)


def is_iri(value: Node) -> bool:
    """Return whether ``value`` is an IRI."""
    return isinstance(value, URIRef)


def is_count(value: Node) -> bool:
    """Return whether ``value`` is an ``xsd:integer`` literal of a non-negative integer."""
    return (
        isinstance(value, Literal)
        and value.datatype == XSD.integer
        and type(value.value) is int
        and value.value >= 0
    )


def one_of(*allowed: URIRef) -> Callable[[Node], bool]:
    """Return a test of whether a value is one of ``allowed``."""
    return lambda value: value in allowed


DESCRIPTION = {
    RDFS.label: Rule("a literal", is_literal, 0, None),
    RDFS.comment: Rule("a literal", is_literal, 0, None),
    VS.term_status: Rule("a literal", is_literal, 0, None),
}
GRAPH_RULES = {RDF.type: Rule("owl:Ontology", one_of(OWL.Ontology), 1, 1), **DESCRIPTION}
PROPERTY_SHAPE_RULES = {
    RDF.type: Rule("sh:PropertyShape", one_of(SH.PropertyShape), 1, 1),
    SH.path: Rule("an IRI or a blank node", lambda value: isinstance(value, (URIRef, BNode)), 1, 1),
    SH.minCount: Rule("a non-negative xsd:integer", is_count, 0, 1),
    SH.hasValue: Rule("an IRI", is_iri, 0, None),
    SH.severity: Rule(
        "sh:Violation, sh:Warning, or sh:Info", one_of(SH.Violation, SH.Warning, SH.Info), 0, 1
    ),
    SH.message: Rule("a literal", is_literal, 0, None),
    SH.name: Rule("a literal", is_literal, 0, None),
    SH.description: Rule("a literal", is_literal, 0, None),
    **DESCRIPTION,
}
INVERSE_PATH_RULES = {SH.inversePath: Rule("an IRI", is_iri, 1, 1)}
LIST_CELL_RULES = {
    RDF.first: Rule(
        "an IRI or a blank node", lambda value: isinstance(value, (URIRef, BNode)), 1, 1
    ),
    RDF.rest: Rule(
        "a blank node or rdf:nil", lambda value: isinstance(value, BNode) or value == RDF.nil, 1, 1
    ),
}


def refusal(triple: tuple[Node, Node, Node], reason: str) -> IntentError:
    """Return the error that refuses ``triple`` of a shape graph for ``reason``."""
    stated = " ".join(term.n3() for term in triple)
    return IntentError(f"holds {stated}, which the intent shape grammar does not allow: {reason}")


def check_node(shapes: Graph, node: Node, kind: str, rules: Mapping[URIRef, Rule]) -> None:
    """Check that every triple of ``shapes`` whose subject is ``node`` satisfies ``rules``.

    Raises:
        IntentError: A triple's predicate has no rule, its value is not one
            the rule allows, or the node holds fewer or more values of a
            predicate than its rule allows.
    """
    counts: Counter[URIRef] = Counter()
    for triple in sorted(shapes.triples((node, None, None)), key=lambda t: (t[1].n3(), t[2].n3())):
        predicate = URIRef(str(triple[1]))
        rule = rules.get(predicate)
        if rule is None:
            raise refusal(triple, f"a {kind} holds no {triple[1].n3()}")
        if not rule.accepts(triple[2]):
            raise refusal(triple, f"the value of {triple[1].n3()} on a {kind} is {rule.form}")
        counts[predicate] += 1
        if rule.most is not None and counts[predicate] > rule.most:
            raise refusal(triple, f"a {kind} holds at most {rule.most} {triple[1].n3()}")
    for predicate, rule in rules.items():
        if counts[predicate] < rule.least:
            raise IntentError(f"the {kind} {node.n3()} holds no {predicate.n3()}")


def reach(walked: set[Node], node: Node) -> None:
    """Add ``node`` to ``walked``.

    Raises:
        IntentError: ``node`` is already in ``walked``.
    """
    if node in walked:
        raise IntentError(f"reaches {node.n3()} twice; each node of the walk is reached once")
    walked.add(node)


def read_step(shapes: Graph, node: Node, walked: set[Node]) -> Step:
    """Return the path step ``node`` states: an IRI, or a blank node with one ``sh:inversePath``.

    Raises:
        IntentError: As :func:`check_node` and :func:`reach` state.
    """
    if isinstance(node, URIRef):
        return Step(node, False)
    reach(walked, node)
    check_node(shapes, node, "inverse path", INVERSE_PATH_RULES)
    return Step(URIRef(str(next(shapes.objects(node, SH.inversePath)))), True)


def read_path(shapes: Graph, path: Node, walked: set[Node]) -> PropertyPath:
    """Return the path ``path`` states: a step, or a list of two or more steps.

    Raises:
        IntentError: As :func:`check_node`, :func:`reach`, and
            :func:`read_step` state, or the list has one step.
    """
    if not isinstance(path, BNode) or (path, RDF.first, None) not in shapes:
        return PropertyPath((read_step(shapes, path, walked),))
    steps = []
    cell: Node = path
    while cell != RDF.nil:
        reach(walked, cell)
        check_node(shapes, cell, "path list cell", LIST_CELL_RULES)
        steps.append(read_step(shapes, next(shapes.objects(cell, RDF.first)), walked))
        cell = next(shapes.objects(cell, RDF.rest))
    if len(steps) < 2:
        raise IntentError(f"states the path {path.n3()} as a list of one step")
    return PropertyPath(tuple(steps))


def read_shapes(shapes: Graph, graph: URIRef, focus: URIRef) -> dict[URIRef, PropertyPath]:
    """Return the path of each property shape of ``focus``, in IRI order.

    The walk reads ``graph``, the node shape ``focus``, each IRI under
    ``{graph}#`` that ``focus`` names with ``sh:property``, each property
    shape's path, and each list cell and inverse path of a path. Each node
    holds only the predicates its rules (:data:`GRAPH_RULES`,
    :data:`PROPERTY_SHAPE_RULES`, :data:`INVERSE_PATH_RULES`,
    :data:`LIST_CELL_RULES`, and the focus shape's ``rdf:type sh:NodeShape``,
    ``sh:property``, and :data:`DESCRIPTION`) allow, with the values and
    counts they allow, and ``shapes`` holds no triple whose subject the walk
    does not reach.

    Raises:
        IntentError: A node holds a triple its rules refuse or lacks a
            triple they require, a node is reached twice, a path list has one
            step, or a triple's subject is not reached. The error names the
            triple, or the node and the predicate it lacks.
    """
    namespace = f"{graph}#"
    focus_rules = {
        RDF.type: Rule("sh:NodeShape", one_of(SH.NodeShape), 1, 1),
        SH.property: Rule(
            f"an IRI under {namespace} other than the focus shape",
            lambda value: (
                isinstance(value, URIRef) and value.startswith(namespace) and value != focus
            ),
            1,
            None,
        ),
        **DESCRIPTION,
    }
    walked: set[Node] = {graph, focus}
    check_node(shapes, graph, "shape graph", GRAPH_RULES)
    check_node(shapes, focus, "focus shape", focus_rules)
    members = sorted(URIRef(str(member)) for member in shapes.objects(focus, SH.property))
    for member in members:
        reach(walked, member)
    paths = {}
    for member in members:
        check_node(shapes, member, "property shape", PROPERTY_SHAPE_RULES)
        paths[member] = read_path(shapes, next(shapes.objects(member, SH.path)), walked)
    stray = sorted(
        (triple for triple in shapes if triple[0] not in walked),
        key=lambda triple: " ".join(term.n3() for term in triple),
    )
    if stray:
        raise refusal(stray[0], "the walk from the focus shape does not reach its subject")
    return paths


def constructed(query: str) -> list[tuple[Node, Node, Node]]:
    """Return the triple patterns a CONSTRUCT query states, in no fixed order.

    They are its template's, or those of its ``WHERE`` clause for the short
    form ``CONSTRUCT WHERE``.
    """
    algebra = prepareQuery(query).algebra
    return [tuple(triple) for triple in algebra.template or algebra.p.p.triples or ()]


class Unproduced(NamedTuple):
    """A term a property shape requires and no query of its intent produces."""

    shape: URIRef
    """The property shape."""
    term: URIRef
    """The predicate of the shape's path, or its ``sh:hasValue`` IRI."""


def unproduced(definition: IntentDefinition) -> list[Unproduced]:
    """Return the terms ``definition`` requires that no CONSTRUCT template of its queries states.

    A property shape at Violation severity, which a property shape without
    ``sh:severity`` has, requires each predicate of its path and each
    ``sh:hasValue`` IRI. A predicate is stated when it is the predicate of a
    template triple; a variable predicate states none. An ``sh:hasValue`` IRI
    is stated only when a template triple whose predicate is the path's last
    step holds it at the step's far end. An intent with no unproduced term can
    still be unsatisfiable (decision 0010, Built and deferred).

    Returns:
        The terms, in the order of the shapes in ``definition.paths``.
    """
    queries = [definition.version_query, *definition.source_queries.values()]
    templates = [triple for query in queries for triple in constructed(query)]
    stated = {predicate for _, predicate, _ in templates}
    missing = []
    for shape, path in definition.paths.items():
        if definition.shapes.value(shape, SH.severity, default=SH.Violation) != SH.Violation:
            continue
        missing += [
            Unproduced(shape, step.predicate) for step in path.steps if step.predicate not in stated
        ]
        last = path.steps[-1]
        ends = {
            subject if last.inverse else value
            for subject, predicate, value in templates
            if predicate == last.predicate
        }
        missing += [
            Unproduced(shape, URIRef(str(value)))
            for value in sorted(definition.shapes.objects(shape, SH.hasValue), key=str)
            if value not in ends
        ]
    return missing


def read_intent(name: str, directory: Path | None = None) -> IntentDefinition:
    """Read the intent ``name`` from its directory, by default the one Weft ships.

    Raises:
        IntentError: The directory holds no definition, or the definition
            holds a key other than ``label``, ``focus``, ``version``, and
            ``sources``, names a query :func:`read_query` refuses or an adapter
            that is not one of ``weft.configuration.ADAPTERS``, names a
            focus that is not a node shape of the shape graph, or the shape
            graph is one :func:`read_shapes` refuses.
        OSError: A file cannot be read.
    """
    directory = INTENTS / name if directory is None else directory
    definition_path = directory / DEFINITION_FILE
    if not definition_path.is_file():
        raise IntentError(f"{directory}: no {DEFINITION_FILE}; Weft ships no intent {name!r}")
    try:
        definition = tomllib.loads(definition_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise IntentError(f"{definition_path}: {error}") from error
    unknown = sorted(set(definition) - DEFINITION_KEYS)
    if unknown:
        raise IntentError(f"{definition_path}: unknown keys {unknown}")
    label = definition.get("label")
    if not isinstance(label, str) or not label:
        raise IntentError(f"{definition_path}: label must be a non-empty string")
    version_file, version_query = read_query(definition.get("version"), "version", directory)
    files = {"version": version_file}
    sources = definition.get("sources", {})
    if not isinstance(sources, dict):
        raise IntentError(f"{definition_path}: sources must be a table")
    source_queries = {}
    for adapter, file in sorted(sources.items()):
        if adapter not in ADAPTERS:
            raise IntentError(
                f"{definition_path}: sources.{adapter} is not one of {list(ADAPTERS)}"
            )
        files[adapter], source_queries[adapter] = read_query(file, f"sources.{adapter}", directory)
    shapes = Graph().parse(directory / SHAPES_FILE, format="turtle")
    focus = URIRef(f"{shape_graph(name)}#{definition.get('focus')}")
    if (focus, RDF.type, SH.NodeShape) not in shapes:
        raise IntentError(
            f"{definition_path}: focus names {focus}, which is not a node shape of {SHAPES_FILE}"
        )
    try:
        paths = read_shapes(shapes, URIRef(shape_graph(name)), focus)
    except IntentError as error:
        raise IntentError(f"{definition_path}: {SHAPES_FILE} {error}") from error
    return IntentDefinition(name, label, shapes, focus, paths, version_query, source_queries, files)


def shipped_definitions() -> dict[str, IntentDefinition]:
    """Return every intent Weft ships, by name.

    Raises:
        IntentError: A definition is malformed, as :func:`read_intent` states.
    """
    return {name: read_intent(name) for name in shipped_intents()}
