"""Run an intent on a recorded ref and a focus element (decision 0010, Intents; R7.1).

:func:`run_in_checkout` runs an intent of the project in a git checkout
(R7.12), and :func:`run_intent` one the holons already built offer.

A run fills an ephemeral working holon from the portal templates the model
holon offers for the intent, validates the holon's membrane against a copy of
the intent's shape graph targeted at the focus element, and removes the holon.
It registers no portal and writes to no other holon's graphs.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import NamedTuple

from holonic import HolonicDataset, MembraneHealth, MembraneResult, SealedPortalError
from rdflib import Graph, Literal, Namespace, URIRef

from weft import __version__
from weft.configuration import CONFIGURATION_FILE, Configuration, RecordedRef, is_absolute_iri
from weft.holons import (
    Version,
    add_layer,
    build_holons,
    capability,
    model_holon,
    version_holon,
)
from weft.holons import agent as agent_iri
from weft.intent import (
    SH,
    IntentDefinition,
    Origin,
    fragment,
    project_intents,
    read_project_intent,
    shipped_definitions,
    shipped_intents,
    unshipped_intents,
)
from weft.settings import Selection, read_project
from weft.sources import read_sources
from weft.standard_library import resolve
from weft.vocabulary import MODEL, TOOLKIT_PROPERTY

CGA = Namespace("urn:holonic:ontology:")

WORKING_HOLON_TYPES = ("cga:EphemeralHolon", "cga:AggregateHolon")
SEVERITIES = ("Violation", "Warning")

AGENT_NAME = "weft"
"""The name of the agent of a run whose caller names none, whose version is the package's."""

QUALIFIED_NAME_SEGMENT = re.compile(r"((?:'(?:[^'\\]|\\.)*'|[^':])+)::")
"""A segment of a qualified name and the ``::`` after it, a quoted segment kept whole."""
NAME_ESCAPES = {
    "b": "\b",
    "t": "\t",
    "n": "\n",
    "f": "\f",
    "r": "\r",
    '"': '"',
    "'": "'",
    "\\": "\\",
}
"""The escape sequences of a quoted name as the pinned toolkit's lexer reads them and its
``escape_name`` writes them, by the character after the backslash."""


class RunError(ValueError):
    """An intent, a ref, or a focus element is not one the project has, or its name fits several."""


class Denial(NamedTuple):
    """The input of a run that a suspended template closed (R7.8)."""

    template: str
    """The IRI of the template ``traverse_template`` refused."""
    source: str
    """The IRI of the holon the template reads, the input it serves."""


class Finding(NamedTuple):
    """One result of the working holon's membrane validation, at Violation or Warning severity."""

    severity: str
    """``"Violation"`` or ``"Warning"``."""
    focus: str
    """The IRI of the result's focus node."""
    path: str | None
    """The path of the property shape that reported it, in SPARQL property-path syntax, or
    ``None`` for a result of a shape outside the intent's shape graph."""
    message: str
    """The result's message."""
    shape: str | None
    """The IRI of the shape that reported it."""


class IntentRun(NamedTuple):
    """The result of one run of an intent."""

    intent: str
    """The intent's name."""
    origin: Origin
    """Whether Weft ships the intent or the project defines it."""
    ref: RecordedRef
    """The selected ref."""
    commit: str
    """The full hash of the commit the ref resolved to."""
    focus: str
    """The IRI of the focus element."""
    agent: str
    """The IRI of the agent the run's provenance names."""
    provenance: Graph
    """The PROV-O record of the run's traversals and validation, with the commit each
    holon it read was derived from or read at, and the state of a project intent's
    definition."""
    report: MembraneResult | None
    """The working holon's membrane validation, or ``None`` for a denied run."""
    findings: list[Finding]
    """The report's results at Violation and Warning severity."""
    content: Graph | None
    """The triples the intent's shape reaches from the focus element in the working holon,
    or ``None`` when the report has a Violation or the run was denied."""
    denial: Denial | None
    """The input a suspended template closed, or ``None``."""


def selected_ref(configuration: Configuration, ref: str) -> RecordedRef:
    """Return the ref ``configuration`` records under the name or full name ``ref``.

    Raises:
        RunError: No recorded ref, or more than one, has that name.
    """
    found = [
        recorded for recorded in configuration.refs if ref in (recorded.name, recorded.full_name)
    ]
    if not found:
        names = sorted(recorded.full_name for recorded in configuration.refs)
        raise RunError(f"{ref!r} is not a recorded ref; the recorded refs are {names}")
    if len(found) > 1:
        raise RunError(f"{ref!r} names more than one recorded ref; give its full name")
    return found[0]


def unescaped(segment: str) -> str:
    """Return a qualified name's segment, unquoted and unescaped when written as ``'...'``.

    Raises:
        RunError: A quoted segment holds an escape :data:`NAME_ESCAPES` does not
            define.
    """
    if not (len(segment) > 1 and segment[0] == segment[-1] == "'"):
        return segment

    def character(escape: re.Match[str]) -> str:
        if escape[1] not in NAME_ESCAPES:
            defined = " ".join(f"\\{key}" for key in NAME_ESCAPES)
            raise RunError(
                f"the quoted name {segment} holds the escape {escape[0]}, which the SysML "
                f"toolkit does not accept in a name; the escapes it accepts are {defined}"
            )
        return NAME_ESCAPES[escape[1]]

    return re.sub(r"\\(.)", character, segment[1:-1])


def name_segments(name: str) -> tuple[str, ...]:
    """Return the segments of a qualified name, each as :func:`unescaped` returns it, or
    ``name`` alone when it is not a qualified name.

    Raises:
        RunError: A quoted segment holds an escape :data:`NAME_ESCAPES` does not
            define.
    """
    written = f"{name}::"
    found = QUALIFIED_NAME_SEGMENT.findall(written)
    if "::".join(found) + "::" != written:
        return (name,)
    return tuple(unescaped(segment) for segment in found)


def focus_element(version: Version, focus: str) -> str:
    """Return the IRI of the element of ``version`` that ``focus`` names.

    ``focus`` is resolved against the ref's normative graph as an element's
    declared short name, or as its qualified name, each of whose segments may
    be the declared short name of the element that segment names. A
    ``focus`` that holds ``::`` is only a name. Any other ``focus`` that
    names no element is returned when it is the IRI of a subject of the
    normative graph.

    Raises:
        RunError: ``focus`` holds a quoted segment with an escape
            :data:`NAME_ESCAPES` does not define, names more than one
            element, or names none and is not the IRI of a subject of the
            normative graph.
    """
    given = name_segments(focus)
    graph = version.normative
    short_names: dict[str, set[str]] = {}
    for element, short_name in graph.subject_objects(TOOLKIT_PROPERTY.declaredShortName):
        short_names.setdefault(str(element), set()).add(str(short_name))
    qualified = {
        str(element): name_segments(str(name))
        for element, name in graph.subject_objects(TOOLKIT_PROPERTY.qualifiedName)
    }
    by_name: dict[tuple[str, ...], set[str]] = {}
    for named, segments in qualified.items():
        by_name.setdefault(segments, set()).update(short_names.get(named, set()))
    found = sorted(
        element
        for element in short_names.keys() | qualified.keys()
        if (len(given) == 1 and given[0] in short_names.get(element, ()))
        or (
            len(qualified.get(element, ())) == len(given)
            and all(
                segment in {declared} | by_name.get(qualified[element][: index + 1], set())
                for index, (segment, declared) in enumerate(zip(given, qualified[element]))
            )
        )
    )
    if len(found) > 1:
        raise RunError(
            f"{focus!r} names {len(found)} elements of {version.ref.full_name}: {found}; "
            "give the element's IRI"
        )
    if found:
        return found[0]
    if "::" not in focus and is_absolute_iri(focus) and (URIRef(focus), None, None) in graph:
        return focus
    raise RunError(
        f"{focus!r} is not the declared short name or qualified name of an element of "
        f"{version.ref.full_name}, nor the IRI of one"
    )


def read_holons(model: Graph, version: URIRef) -> set[URIRef]:
    """Return the version holon and the source holons a run on ``version`` reads.

    The source holons are those the model holon's description pairs with
    ``version`` by ``mdl:resolvedAgainst`` and those it pairs with no ref.
    """
    holons = {version}
    for source in model.subjects(MODEL.adapter, None):
        paired = model.value(source, MODEL.resolvedAgainst)
        if isinstance(source, URIRef) and paired in (None, version):
            holons.add(source)
    return holons


def boundary(definition: IntentDefinition, focus: str) -> Graph:
    """Return a copy of ``definition``'s shape graph whose focus shape targets ``focus``."""
    shapes = Graph()
    for triple in definition.shapes:
        shapes.add(triple)
    shapes.add((definition.focus, SH.targetNode, URIRef(focus)))
    return shapes


def findings(definition: IntentDefinition, report: MembraneResult) -> list[Finding]:
    """Return the Violation and Warning results of ``report``, each with its property's path.

    The findings are sorted by severity, focus, path, message, and shape.
    """
    found = []
    for result in report.shape_violations:
        if result.severity not in SEVERITIES:
            continue
        shape = URIRef(result.shape_iri) if result.shape_iri else None
        path = definition.paths.get(shape) if shape is not None else None
        found.append(
            Finding(
                result.severity,
                result.focus_node or "",
                path.sparql() if path is not None else None,
                result.message,
                result.shape_iri,
            )
        )
    return sorted(found, key=lambda finding: tuple(part or "" for part in finding))


def definition_state(definition: IntentDefinition) -> Graph:
    """Return what a run's provenance records of the definition of a project's intent.

    The subject of each triple is the IRI of the intent's shape graph. The
    graph is empty for an intent Weft ships.
    """
    state = Graph()
    if definition.working_tree is not None:
        head, differs = definition.working_tree
        shapes = URIRef(definition.iri)
        state.add((shapes, MODEL.definitionHeadNamesCommit, Literal(head is not None)))
        state.add((shapes, MODEL.definitionDiffersFromHead, Literal(differs)))
        if head is not None:
            state.add((shapes, MODEL.definitionHead, Literal(head)))
    return state


def provenance(
    dataset: HolonicDataset,
    working: str,
    model: Graph,
    read: set[URIRef],
    definition: IntentDefinition,
) -> Graph:
    """Return the working holon's PROV-O record with the commit of each holon in ``read``.

    The record is the working holon's context graph without holonic's
    ``cga:lastProjectionHash``, each holon read with its ``mdl:refName``
    and ``mdl:commit`` or its ``mdl:sourceCommit`` from the model holon's
    description, and the triples :func:`definition_state` returns.
    """
    record = definition_state(definition)
    context = f"{working}/context"
    if dataset.backend.graph_exists(context):
        for triple in dataset.backend.get_graph(context):
            if triple[1] != CGA.lastProjectionHash:
                record.add(triple)
    for holon in read:
        for predicate in (MODEL.refName, MODEL.commit, MODEL.sourceCommit):
            for value in model.objects(holon, predicate):
                record.add((holon, predicate, value))
    return record


def run_intent(
    dataset: HolonicDataset,
    configuration: Configuration,
    definition: IntentDefinition,
    ref: str,
    focus: str,
    agent_name: str,
) -> IntentRun:
    """Run an intent the model holon offers on a recorded ref and a focus element.

    The run creates a working holon typed ``cga:EphemeralHolon`` and
    ``cga:AggregateHolon`` under the project's base, registers as its boundary
    a copy of the intent's shape graph whose focus shape targets ``focus``,
    and traverses into it, with the agent ``weft.holons.agent(base,
    agent_name)``, the intent's template whose source is the ref's version
    holon and its templates whose source is a source holon paired with the
    ref or with no ref. It then validates the working holon's membrane and
    removes the holon. A template ``traverse_template`` refuses because it
    has ``cga:isTraversable false`` ends the run with a denial, and no other
    template is traversed. The working holon is removed whether the run
    completes or raises.

    Args:
        dataset: The dataset ``weft.holons.build_holons`` built for the project.
        configuration: The project's configuration, read from the working tree.
        definition: The intent's definition.
        ref: The selected recorded ref, by its name or its full name.
        focus: The IRI of the focus element.
        agent_name: The name of the agent that runs the intent.

    Returns:
        The run, whose content is ``None`` when the run is denied or its
        report has a Violation.

    Raises:
        RunError: ``ref`` names no recorded ref or several.
        ValueError: The model holon does not offer the intent, or it offers no
            template of the intent for the ref.
        holonic.SealedPortalError: A template is sealed by its type rather
            than suspended with ``cga:isTraversable false``.
    """
    base = configuration.project_base()
    selected = selected_ref(configuration, ref)
    model = dataset.backend.get_graph(f"{model_holon(base)}/interior")
    offered = capability(base, definition.name)
    if (URIRef(model_holon(base)), CGA.providesCapability, URIRef(offered)) not in model:
        raise ValueError(f"the model holon does not offer the intent {definition.name!r}")
    version = URIRef(version_holon(base, selected))
    read = read_holons(model, version)
    templates = [
        template
        for template in dataset.find_portal_templates(capability=offered)
        if URIRef(template.source_iri) in read
    ]
    templates.sort(key=lambda template: (template.source_iri != str(version), template.iri))
    if not templates or templates[0].source_iri != str(version):
        raise ValueError(f"no template of {definition.name!r} reads {selected.full_name}")
    run_agent = agent_iri(base, agent_name)
    working = f"{base}holon/working/{uuid.uuid4().hex}"
    denial, report, content = None, None, None
    traversed: set[URIRef] = set()
    try:
        for holon_type in WORKING_HOLON_TYPES:
            dataset.add_holon(
                working, f"{definition.name} on {selected.full_name}", holon_type=holon_type
            )
        add_layer(dataset, working, "boundary", boundary(definition, focus))
        for template in templates:
            try:
                dataset.traverse_template(
                    template.iri, working, validate=False, agent_iri=run_agent
                )
            except SealedPortalError as refused:
                if not refused.declared_not_traversable:
                    raise
                denial = Denial(template.iri, template.source_iri)
                break
            traversed.add(URIRef(template.source_iri))
        if denial is None:
            report = dataset.validate_membrane(working)
            dataset.record_validation(working, report.health, run_agent)
            if report.health != MembraneHealth.COMPROMISED:
                interior = dataset.backend.get_graph(f"{working}/interior")
                content = fragment(interior, definition.paths.values(), URIRef(focus))
        record = provenance(dataset, working, model, traversed, definition)
    finally:
        dataset.remove_holon(working)
    return IntentRun(
        definition.name,
        definition.origin,
        selected,
        str(model.value(version, MODEL.commit)),
        focus,
        run_agent,
        record,
        report,
        [] if report is None else findings(definition, report),
        content,
        denial,
    )


def run_in_checkout(
    root: Path,
    intent: str,
    ref: str,
    focus: str | None,
    *,
    configuration: Path | None = None,
    selection: Selection = Selection(),
    library: Path | None = None,
    agent: str | None = None,
) -> IntentRun:
    """Run an intent a project offers on a recorded ref and a focus element of its checkout.

    Every recorded ref is derived from its commit, and every source holon
    the configurations name is read. The definition of an intent the project
    defines is read from the working tree, and no other project intent's is.
    A run of an intent Weft ships reads no project intent and, when the
    ``intents`` key is set, neither checks its value nor refuses a table that
    names another intent.
    ``weft intent run`` and the MCP service's ``run_intent`` make this call.

    Args:
        root: The project's root directory, in a git working tree.
        intent: The name of the intent.
        ref: The recorded ref, by its name or its full name.
        focus: The focus element, as :func:`focus_element` reads it in the
            selected ref; ``None`` is refused.
        configuration: The project's ``weft.toml``, by default the one in ``root``.
        selection: The model settings that override the configuration's
            ``[model]`` table.
        library: The standard library directory. A directory given is
            searched for the library's files at every depth. Without one, the
            directory is the one ``weft.standard_library.resolve`` finds,
            with the limit of its search.
        agent: The name of the agent that runs the intent, by default
            ``weft/{package version}``.

    Returns:
        The run, whose ``origin`` states whether Weft ships the intent or the
        project defines it.

    Raises:
        RunError: The configuration does not offer ``intent``, ``focus`` is
            ``None`` or is refused as :func:`focus_element` states, or ``ref``
            is refused as :func:`selected_ref` states.
        weft.intent.IntentError: ``intent`` is the project's and is refused as
            ``weft.intent.read_project_intent`` states.
        weft.standard_library.LibraryError: No standard library directory is
            found, or the directory does not hold the library.
        weft.refs.RefError: A ref, a configuration, a source, or a source
            holon's file cannot be read.
        weft.configuration.ConfigurationError: A configuration is invalid, a
            base the derivation needs is not set, or the intents are refused
            as ``weft.intent.project_intents`` states, which a run of an
            intent Weft ships checks only without the ``intents`` key.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources.
        weft.normative.DerivationError: The derivation fails.
        weft.adapters.AdapterError: A source holon's file does not hold what
            its adapter reads.
        holonic.SealedPortalError: As :func:`run_intent` states.
        OSError: The configuration or a definition cannot be read.
    """
    from weft.versions import derive_refs

    file = (root / CONFIGURATION_FILE if configuration is None else configuration).absolute()
    settled, _ = read_project(file, selection)
    core = intent in shipped_intents() and settled.intents_directory is not None
    own = unshipped_intents(settled) if core else project_intents(root, settled, str(file))
    offered = sorted(configured.name for configured in settled.intents)
    if intent not in offered:
        raise RunError(f"the model offers no intent {intent!r}; it offers {offered}")
    definitions = shipped_definitions()
    if intent in own:
        definitions[intent] = read_project_intent(root, settled, intent, str(file))
    definition = definitions[intent]
    if focus is None:
        raise RunError(
            f"the intent {intent!r} targets its focus shape {definition.focus} at a focus "
            "element, and no focus was given; give focus, the element's declared short name, "
            "qualified name, or IRI"
        )
    selected = selected_ref(settled, ref)
    # ``weft intent run`` and ``weft mcp`` have checked the directory they name, with the
    # depth limit or with the option that lifts it, so this check does not apply the limit.
    holding = resolve(library, deep=library is not None)
    versions = derive_refs(root, settled, file, selection, holding)
    (version,) = [derived for derived in versions if derived.ref == selected]
    element = focus_element(version, focus)
    dataset = build_holons(
        settled,
        versions,
        read_sources(root, settled, versions),
        definitions=definitions,
        left_out=[name for name in own if name != intent],
    )
    return run_intent(
        dataset,
        settled,
        definition,
        selected.full_name,
        element,
        f"{AGENT_NAME}/{__version__}" if agent is None else agent,
    )
