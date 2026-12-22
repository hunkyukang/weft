"""Run an intent on a recorded ref and a focus element (decision 0010, Intents; R7.1).

A run fills an ephemeral working holon from the portal templates the model
holon offers for the intent, validates the holon's membrane against a copy of
the intent's shape graph targeted at the focus element, and removes the holon.
It registers no portal and writes to no other holon's graphs.
"""

from __future__ import annotations

import uuid
from typing import NamedTuple

from holonic import HolonicDataset, MembraneHealth, MembraneResult, SealedPortalError
from rdflib import Graph, Literal, Namespace, URIRef

from weft.configuration import Configuration, RecordedRef
from weft.holons import add_layer, agent, capability, model_holon, version_holon
from weft.intent import SH, IntentDefinition, Origin, fragment
from weft.vocabulary import MODEL

CGA = Namespace("urn:holonic:ontology:")

WORKING_HOLON_TYPES = ("cga:EphemeralHolon", "cga:AggregateHolon")
SEVERITIES = ("Violation", "Warning")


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
    """Return the recorded ref named ``ref`` by its name or its full name.

    Raises:
        ValueError: No recorded ref has that name, or a recorded branch and a
            recorded tag both have it.
    """
    found = [
        recorded for recorded in configuration.refs if ref in (recorded.name, recorded.full_name)
    ]
    if len(found) != 1:
        raise ValueError(
            f"{ref!r} names {len(found)} recorded refs; name one recorded ref, by its full "
            "name when a branch and a tag share its name"
        )
    return found[0]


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

    The findings are sorted, because the order of ``report``'s results differs between runs.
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
        ValueError: ``ref`` names no recorded ref or several, the model holon
            does not offer the intent, or it offers no template of the intent
            for the ref.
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
    run_agent = agent(base, agent_name)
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
