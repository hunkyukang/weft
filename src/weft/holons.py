"""Organize a project's derived graphs and its sources as holons (decisions 0003 and 0010).

Each recorded ref is a version holon, each source the project's configuration
names is a source holon, and one model holon describes the project, reaches
every version and source holon through an icon portal, and offers each input
of each intent the configuration names as a portal template.
``docs/graph-contract.md`` (Holons) states the IRIs this module mints and the
triples it writes.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import NamedTuple

from holonic import HolonicDataset
from rdflib import RDF, RDFS, XSD, Graph, Literal, Namespace, URIRef

from weft import __version__, profile
from weft.adapters import SourceGraph
from weft.configuration import (
    CLOSED_KEY,
    ISSUE_KIND,
    ISSUES_ADAPTER,
    REF_KEY,
    Configuration,
    ConfigurationError,
    ConfiguredSource,
    RecordedRef,
    intent_setting,
    source_setting,
)
from weft.intent import IntentDefinition, shipped_definitions
from weft.normative import escape_name
from weft.projection import Projection
from weft.vocabulary import MODEL

CGA = Namespace("urn:holonic:ontology:")

ICON_PORTAL = "cga:IconPortal"
SEALED_PORTAL = "cga:SealedPortal"
"""The exact type Weft seals a portal with, never a subclass of it (decision 0010)."""

DATA_HOLON = "cga:DataHolon"
MODEL_HOLON_TYPES = ("cga:IndexHolon", "cga:PersistentHolon")
SOURCE = "source"
VERSION_LAYER = "cga:ProjectionRole"
"""The layer of a version holon a template reads: its projection and its report graph."""
SOURCE_LAYER = "cga:InteriorRole"
"""The layer of a source holon a template reads: the adapter's graph."""


class WorkingTreeConfiguration(NamedTuple):
    """The working tree's ``weft.toml`` as a derivation that read settings from it read it."""

    blob: str
    """The object id ``git add`` would give the file in an index read from the tree of
    :attr:`head`, which is the object id of :attr:`head`'s file when
    :attr:`differs_from_head` is ``False``."""
    head: str | None
    """The full hash of the commit ``HEAD`` names, or ``None`` when ``HEAD`` names no
    commit."""
    differs_from_head: bool
    """``False`` when the tree of :attr:`head` holds an entry at the file's path with
    :attr:`blob` as its object id and the mode ``git add`` would give the file, and
    ``True`` otherwise."""


class Version(NamedTuple):
    """One recorded ref, derived from the commit it resolved to."""

    ref: RecordedRef
    """The ref as the configuration records it."""
    commit: str
    """The full hash of the commit the ref resolved to."""
    normative: Graph
    """The normative graph."""
    projection: Projection
    """The projection of the normative graph."""
    configuration: Configuration
    """The configuration the ref was derived with."""
    configured_at: str | None
    """The full hash of the commit whose ``weft.toml`` :attr:`configuration` was read
    from, or ``None`` when it was read from the working tree."""
    policy: Graph | None = None
    """The project's policy shapes as :attr:`configuration` selects them, or ``None``
    when it selects none."""
    working_tree: WorkingTreeConfiguration | None = None
    """The working tree's ``weft.toml`` as read, when :attr:`configured_at` is ``None``
    or the ref's ``[model]`` settings were read from that file (decision 0021);
    otherwise ``None``."""


class Source(NamedTuple):
    """The graph of one source holon the project's configuration names."""

    configured: ConfiguredSource
    """The source as the configuration names it."""
    graph: Graph | SourceGraph
    """The source holon's interior, such as an adapter's graph."""
    read_at: str
    """The full hash of the commit the source's file was read at."""
    resolved_against: RecordedRef | None = None
    """The recorded ref the source pairs with: the ref whose normative graph the adapter
    resolved the source's keys against, or with whose configuration it minted an issue
    snapshot's records; ``None`` for a test report."""
    synchronized_at: str | None = None
    """The time, in UTC, at which an issue snapshot's state was read from its issue
    system (``2026-12-13T08:30:00Z``); ``None`` for the other adapters."""
    synchronized_from: str | None = None
    """The issue system an issue snapshot's state was read from, as the base of the IRIs
    of its issues; ``None`` for the other adapters."""


def project_node(base: str) -> str:
    """Return the IRI of the project with base ``base``."""
    return f"{base}project"


def model_holon(base: str) -> str:
    """Return the IRI of the model holon of the project with base ``base``."""
    return f"{base}holon/model"


def policy_boundary(base: str) -> str:
    """Return the IRI of the boundary graph every version holon of the project registers."""
    return f"{base}holon/boundary/policy"


def project_policy(holon: str) -> str:
    """Return the IRI of the boundary graph holding a version holon's project policy shapes."""
    return f"{holon}/boundary/policy"


def holon(base: str, kind: str, name: str) -> str:
    """Return the IRI of a version holon (``kind`` ``branch`` or ``tag``) or a source holon."""
    return f"{base}holon/{kind}/{escape_name(name)}"


def version_holon(base: str, ref: RecordedRef) -> str:
    """Return the IRI of the version holon of ``ref``."""
    return holon(base, ref.kind, ref.name)


def source_holon(base: str, name: str) -> str:
    """Return the IRI of the source holon named ``name``."""
    return holon(base, SOURCE, name)


def model_portal(base: str, kind: str, name: str) -> str:
    """Return the IRI of the model holon's portal to the holon ``holon(base, kind, name)``."""
    return f"{model_holon(base)}/portal/{kind}/{escape_name(name)}"


def capability(base: str, name: str) -> str:
    """Return the IRI of the capability of the intent named ``name``."""
    return f"{model_holon(base)}/capability/{escape_name(name)}"


def template(base: str, intent: str, kind: str, name: str) -> str:
    """Return the IRI of the template of ``intent`` whose source is ``holon(base, kind, name)``."""
    return f"{model_holon(base)}/template/{escape_name(intent)}/{kind}/{escape_name(name)}"


def agent(base: str, name: str) -> str:
    """Return the IRI of the agent named ``name`` that runs an intent in the project."""
    return f"{base}agent/{escape_name(name)}"


def not_traversable(subject: str) -> str:
    """Return the Turtle triple giving ``subject`` the ``cga:isTraversable`` value boolean false."""
    return f"<{subject}> cga:isTraversable {Literal(False).n3()} ."


def own_boundary(dataset: HolonicDataset, holon: str) -> str:
    """Register the graph ``{holon}/boundary`` as a boundary of ``holon``, keeping its contents.

    Returns:
        The graph's IRI.
    """
    return dataset.register_layer(holon, f"{holon}/boundary", "boundary")


def add_portal(
    dataset: HolonicDataset,
    portal: str,
    source: str,
    target: str,
    label: str,
    *,
    sealed: bool = False,
    traversable: bool = True,
) -> str:
    """Declare a portal from ``source`` to ``target`` in the boundary graph ``{source}/boundary``.

    The graph is registered as a boundary of ``source``. The portal is a
    ``cga:IconPortal``, or of the exact type ``cga:SealedPortal`` when
    ``sealed``. With ``traversable`` false it carries ``cga:isTraversable
    false`` as an ``xsd:boolean``.

    Returns:
        The portal's IRI.
    """
    return dataset.add_portal(
        portal,
        source,
        target,
        portal_type=SEALED_PORTAL if sealed else ICON_PORTAL,
        extra_ttl=None if traversable else not_traversable(portal),
        label=label,
        graph_iri=own_boundary(dataset, source),
    )


def add_template(
    dataset: HolonicDataset,
    template: str,
    offering: str,
    source: str,
    query: str,
    served: str,
    label: str,
    *,
    traversable: bool = True,
    source_layer: str | None = None,
) -> str:
    """Declare a portal template that the holon ``offering`` offers, in ``{offering}/boundary``.

    The graph is registered as a boundary of ``offering``. The template is
    typed ``cga:PortalTemplate`` only and serves the capability ``served``.
    With ``traversable`` false it is suspended: it carries
    ``cga:isTraversable false`` as an ``xsd:boolean`` and keeps
    serving the capability. ``source_layer`` is its ``cga:sourceLayer``, a
    prefixed name such as ``cga:InteriorRole``.

    Returns:
        The template's IRI.
    """
    return dataset.add_portal_template(
        template,
        offering,
        source,
        query,
        source_layer=source_layer,
        capabilities=[served],
        extra_ttl=None if traversable else not_traversable(template),
        label=label,
        graph_iri=own_boundary(dataset, offering),
    )


def report_graph(holon: str) -> str:
    """Return the IRI of the report graph of the version holon ``holon`` (decision 0016)."""
    return f"{holon}/projection/report"


def add_layer(
    dataset: HolonicDataset,
    holon: str,
    layer: str,
    graph: Graph,
    graph_iri: str | None = None,
) -> str:
    """Store ``graph`` as the graph ``graph_iri`` and register it as that layer of ``holon``.

    ``layer`` is ``interior``, ``boundary``, ``projection``, or ``context``,
    and ``graph_iri`` is ``{holon}/{layer}`` unless given.

    Returns:
        The graph's IRI.

    Raises:
        ValueError: ``layer`` is none of the four, or an IRI is invalid. The
            graph is stored and not registered.
    """
    graph_iri = graph_iri or f"{holon}/{layer}"
    dataset.backend.put_graph(graph_iri, graph)
    return dataset.register_layer(holon, graph_iri, layer)


def refuse_two_issue_snapshots(
    paired: Iterable[tuple[ConfiguredSource, RecordedRef, Configuration]],
) -> None:
    """Refuse two issue snapshots paired with one ref whose key kinds resolve to one base.

    Args:
        paired: Source holons, each with the recorded ref it pairs with and the
            configuration that ref is derived with, which gives each key kind's base.

    Raises:
        weft.configuration.ConfigurationError: Two sources whose adapter is
            ``issues`` pair with one ref, and their key kinds have one base in
            that ref's configuration, or are one key kind that has no base there.
    """
    snapshots: dict[tuple[RecordedRef, str | None, str | None], ConfiguredSource] = {}
    for source, ref, configuration in sorted(paired, key=lambda pair: pair[0].name):
        if source.adapter != ISSUES_ADAPTER:
            continue
        kind = source.kind or ISSUE_KIND
        base = configuration.key_bases.get(kind)
        earlier = snapshots.setdefault((ref, base, None if base else kind), source)
        if earlier.name == source.name:
            continue
        kinds = f"key kinds {earlier.kind or ISSUE_KIND!r} and {kind!r}"
        shared = f"resolve to one base, {base}" if base else "have no base"
        raise ConfigurationError(
            f"the sources {earlier.name!r} and {source.name!r} are issue snapshots paired with "
            f"{ref.full_name} whose {kinds} {shared}; a ref pairs with one issue snapshot "
            "of each base, so that a report shows one state of an issue"
        )


def configured_sources(
    configuration: Configuration, versions: Sequence[Version]
) -> list[tuple[ConfiguredSource, Version | None]]:
    """Return the source holons of a project, each with the version its keys resolve against.

    A ref's source holons are the dictionaries, test inventories, and issue
    snapshots that the configuration the ref was derived with
    (``Version.configuration``) pairs with that ref. The source holons that
    pair with no ref, the test reports, are those of ``configuration``. A
    source a configuration pairs with another ref is not read for this one.

    Args:
        configuration: The project's configuration, read from the working tree.
        versions: One derived version per recorded ref.

    Returns:
        Each source holon with its version, or ``None`` for a test report, in
        name order.

    Raises:
        weft.configuration.ConfigurationError: ``configuration`` pairs a source
            with a ref it does not record; a source names a branch and a tag
            that are both recorded; two refs' configurations name different
            sources with one name; or two issue snapshots pair with one ref
            as :func:`refuse_two_issue_snapshots` refuses.
    """
    found: dict[str, tuple[ConfiguredSource, Version | None]] = {}
    for source in configuration.sources:
        if source.ref is None:
            found[source.name] = (source, None)
        elif configuration.recorded_ref(source) is None:
            raise ConfigurationError(
                f"{source_setting(source.name, REF_KEY)} names {source.ref!r}, which is not "
                "a recorded ref"
            )
    for version in versions:
        for source in version.configuration.sources:
            if source.ref is None or configuration.recorded_ref(source) != version.ref:
                continue
            earlier, paired_version = found.setdefault(source.name, (source, version))
            if (earlier, paired_version and paired_version.ref) != (source, version.ref):
                paired = "no ref" if paired_version is None else paired_version.ref.full_name
                raise ConfigurationError(
                    f"source {source.name!r} is named for {version.ref.full_name} and for "
                    f"{paired} with different settings; a source holon's name is unique "
                    "in the model"
                )
    refuse_two_issue_snapshots(
        (source, version.ref, version.configuration)
        for source, version in found.values()
        if version is not None
    )
    return [found[name] for name in sorted(found)]


class OfferedIntent(NamedTuple):
    """An intent the model offers, with the source holons whose data it reads."""

    definition: IntentDefinition
    """The intent's definition."""
    sources: tuple[ConfiguredSource, ...]
    """The source holons the intent names: those written by an adapter it reads, in name
    order."""
    closed: frozenset[str]
    """The names of the source holons whose input the configuration closes."""


def offered_intents(
    configuration: Configuration,
    sources: Sequence[ConfiguredSource],
    definitions: Mapping[str, IntentDefinition],
    left_out: Collection[str] = (),
) -> list[OfferedIntent]:
    """Return the intents ``configuration`` names, each with the source holons it names.

    Args:
        configuration: The project's configuration, read from the working tree.
        sources: The project's source holons, as :func:`configured_sources`
            returns them.
        definitions: The intent definitions, by name.
        left_out: The names of the tables that give no offered intent.

    Returns:
        One offered intent per ``[intent.<name>]`` table whose name is not in
        ``left_out``, in name order.

    Raises:
        weft.configuration.ConfigurationError: An intent has no definition, or
            closes the input from a source holon written by an adapter the
            intent does not read.
    """
    offered = []
    for configured in configuration.intents:
        if configured.name in left_out:
            continue
        definition = definitions.get(configured.name)
        if definition is None:
            raise ConfigurationError(
                f"{intent_setting(configured.name)} names no intent Weft ships; the intents "
                f"are {sorted(definitions)}"
            )
        named = tuple(source for source in sources if source.adapter in definition.source_queries)
        unread = sorted(set(configured.closed) - {source.name for source in named})
        if unread:
            raise ConfigurationError(
                f"{intent_setting(configured.name, CLOSED_KEY)} closes {unread}, whose "
                f"adapters the intent does not read"
            )
        offered.append(OfferedIntent(definition, named, frozenset(configured.closed)))
    return offered


def checked_inputs(
    configuration: Configuration,
    versions: Sequence[Version],
    sources: Sequence[Source],
    skipped: Sequence[RecordedRef] = (),
) -> None:
    """Refuse versions and sources that do not describe one model.

    Raises:
        weft.configuration.ConfigurationError: The sources the configurations
            name are malformed as :func:`configured_sources` states.
        ValueError: The versions are not one per recorded ref that ``skipped``
            does not hold, a version gives
            neither ``configured_at`` nor ``working_tree``, or the
            sources are not exactly those :func:`configured_sources` returns,
            each resolved against the ref it names.
    """
    left_out = {(ref.kind, ref.name) for ref in skipped}
    recorded = sorted(
        (ref.kind, ref.name) for ref in configuration.refs if (ref.kind, ref.name) not in left_out
    )
    given = sorted((version.ref.kind, version.ref.name) for version in versions)
    if recorded != given:
        raise ValueError(f"the versions {given} are not one per recorded ref {recorded}")
    unrecorded = sorted(
        version.ref.full_name
        for version in versions
        if version.configured_at is None and version.working_tree is None
    )
    if unrecorded:
        raise ValueError(
            f"the versions of {unrecorded} give neither a configuration commit nor the "
            "working tree's configuration file"
        )
    expected = {
        (source, None if version is None else version.ref)
        for source, version in configured_sources(configuration, versions)
    }
    supplied = [(source.configured, source.resolved_against) for source in sources]
    unexpected = sorted(source.name for source, ref in supplied if (source, ref) not in expected)
    if unexpected:
        raise ValueError(
            f"the sources {unexpected} are not configured as given, or not resolved against "
            "the ref their configuration names"
        )
    missing = sorted({source.name for source, _ in expected} - {s.name for s, _ in supplied})
    if missing or len(supplied) != len(expected):
        raise ValueError(f"the configured sources {missing} are not given once each")


def version_context(version: Version, holon: URIRef) -> Graph:
    """Return the context graph of the version holon ``holon`` of ``version``."""
    context = Graph()
    context.add((holon, MODEL.refName, Literal(version.ref.full_name)))
    context.add((holon, MODEL.commit, Literal(version.commit)))
    if version.working_tree is not None:
        context.add((holon, MODEL.configuredFromWorkingTree, Literal(True)))
        context.add((holon, MODEL.configurationBlob, Literal(version.working_tree.blob)))
        differs = version.working_tree.differs_from_head
        context.add((holon, MODEL.configurationDiffersFromHead, Literal(differs)))
        if version.working_tree.head is not None:
            context.add((holon, MODEL.workingTreeHead, Literal(version.working_tree.head)))
    if version.configured_at is not None:
        context.add((holon, MODEL.configurationCommit, Literal(version.configured_at)))
    context.add((holon, MODEL.weftVersion, Literal(__version__)))
    context.add((holon, MODEL.profileVersion, Literal(profile.VERSION)))
    return context


def source_context(source: Source, holon: URIRef) -> Graph:
    """Return the context graph of the source holon ``holon`` of a synchronized ``source``."""
    context = Graph()
    synchronized = Literal(source.synchronized_at, datatype=XSD.dateTime)
    context.add((holon, MODEL.synchronizedAt, synchronized))
    if source.synchronized_from is not None:
        context.add((holon, MODEL.synchronizedFrom, URIRef(source.synchronized_from)))
    return context


def build_holons(
    configuration: Configuration,
    versions: Sequence[Version],
    sources: Sequence[Source],
    policy: Graph | None = None,
    definitions: Mapping[str, IntentDefinition] | None = None,
    skipped: Sequence[RecordedRef] = (),
    left_out: Collection[str] = (),
) -> HolonicDataset:
    """Build the version holons, the source holons, and the model holon of one project.

    The model holon offers each intent the configuration names, except those
    ``left_out`` names, as one capability and, in its boundary, one portal
    template per recorded ref and one per source holon the intent names
    (:func:`offered_intents`). A template whose source holon the
    configuration closes for the intent is suspended.

    Args:
        configuration: The project's configuration, read from the working
            tree, which names the project's base and repository, records the
            refs, names the source holons that pair with no ref, and names
            the intents the model offers.
        versions: One derived version per recorded ref that ``skipped`` does
            not hold, such as ``weft.versions.derive_versions`` returns.
        sources: The source holons :func:`configured_sources` names, each
            once, such as ``weft.sources.read_sources`` returns.
        policy: The policy shapes of the boundary graph every version holon
            registers; the profile's shapes (``weft.profile.shapes()``) by
            default.
        definitions: The intent definitions the configuration's intents are
            read from, by name; the intents Weft ships by default.
        skipped: Recorded refs that have no version. The model holon holds no
            version holon, portal, template, ``mdl:recordedRef``, or
            ``mdl:currentRef`` for such a ref, and no source holon is paired
            with it.
        left_out: The names of the configured intents the model holon does not
            offer, such as those of the project's intents whose definitions
            the caller does not read (decision 0010, Project intents).

    Returns:
        A new dataset on holonic's in-memory backend holding the holons.

    Raises:
        weft.configuration.ConfigurationError: The project's base or
            repository is not configured, no ref is recorded, the
            configured sources are malformed as :func:`configured_sources`
            states, or the configured intents as :func:`offered_intents`
            states.
        ValueError: The inputs do not describe one model, as
            :func:`checked_inputs` states.
        weft.intent.IntentError: A shipped intent's definition is malformed.
    """
    base = configuration.project_base()
    repository = configuration.repository_iri()
    current = configuration.current_ref()
    checked_inputs(configuration, versions, sources, skipped)
    intents = offered_intents(
        configuration,
        sorted((source.configured for source in sources), key=lambda source: source.name),
        shipped_definitions() if definitions is None else definitions,
        left_out,
    )
    policy = profile.shapes() if policy is None else policy
    dataset = HolonicDataset()
    model = model_holon(base)
    description = Graph()
    description.add((URIRef(model), MODEL.project, URIRef(project_node(base))))
    description.add((URIRef(model), MODEL.repository, URIRef(repository)))
    if current not in skipped:
        description.add((URIRef(model), MODEL.currentRef, URIRef(version_holon(base, current))))
    with dataset.batch():
        for holon_type in MODEL_HOLON_TYPES:
            dataset.add_holon(model, f"Model of {base}", holon_type=holon_type)
        dataset.backend.put_graph(policy_boundary(base), policy)
        for version in versions:
            iri = version_holon(base, version.ref)
            dataset.add_holon(iri, version.ref.full_name, member_of=model, holon_type=DATA_HOLON)
            add_layer(dataset, iri, "interior", version.normative)
            add_layer(dataset, iri, "projection", version.projection.graph)
            add_layer(dataset, iri, "projection", version.projection.report, report_graph(iri))
            dataset.register_layer(iri, policy_boundary(base), "boundary")
            if version.policy is not None:
                dataset.backend.put_graph(project_policy(iri), version.policy)
                dataset.register_layer(iri, project_policy(iri), "boundary")
            description.add((URIRef(iri), MODEL.refName, Literal(version.ref.full_name)))
            description.add((URIRef(iri), MODEL.commit, Literal(version.commit)))
            add_layer(dataset, iri, "context", version_context(version, URIRef(iri)))
            description.add((URIRef(model), MODEL.recordedRef, URIRef(iri)))
            portal = model_portal(base, version.ref.kind, version.ref.name)
            add_portal(dataset, portal, model, iri, version.ref.full_name)
        for source in sorted(sources, key=lambda source: source.configured.name):
            name = source.configured.name
            iri = source_holon(base, name)
            dataset.add_holon(iri, name, holon_type=DATA_HOLON)
            graph = source.graph.graph if isinstance(source.graph, SourceGraph) else source.graph
            add_layer(dataset, iri, "interior", graph)
            add_portal(dataset, model_portal(base, SOURCE, name), model, iri, name)
            description.add((URIRef(iri), MODEL.adapter, Literal(source.configured.adapter)))
            description.add((URIRef(iri), MODEL.sourcePath, Literal(source.configured.path)))
            description.add((URIRef(iri), MODEL.sourceCommit, Literal(source.read_at)))
            if source.resolved_against is not None:
                resolved = URIRef(version_holon(base, source.resolved_against))
                description.add((URIRef(iri), MODEL.resolvedAgainst, resolved))
            if source.synchronized_at is not None:
                add_layer(dataset, iri, "context", source_context(source, URIRef(iri)))
        for intent in intents:
            name = intent.definition.name
            offered = URIRef(capability(base, name))
            description.add((URIRef(model), CGA.providesCapability, offered))
            description.add((offered, RDF.type, CGA.Capability))
            description.add((offered, RDFS.label, Literal(name)))
            description.add((offered, CGA.producesOutput, URIRef(intent.definition.iri)))
            for version in versions:
                add_template(
                    dataset,
                    template(base, name, version.ref.kind, version.ref.name),
                    model,
                    version_holon(base, version.ref),
                    intent.definition.version_query,
                    str(offered),
                    f"{name} from {version.ref.full_name}",
                    source_layer=VERSION_LAYER,
                )
            for read in intent.sources:
                iri = source_holon(base, read.name)
                description.add((offered, CGA.requiresInput, URIRef(iri)))
                add_template(
                    dataset,
                    template(base, name, SOURCE, read.name),
                    model,
                    iri,
                    intent.definition.source_queries[read.adapter],
                    str(offered),
                    f"{name} from {read.name}",
                    traversable=read.name not in intent.closed,
                    source_layer=SOURCE_LAYER,
                )
        add_layer(dataset, model, "interior", description)
    return dataset


def build_version_holon(
    base: str,
    holon: str,
    label: str,
    normative: Graph,
    project_policy_shapes: Graph | None = None,
    policy: Graph | None = None,
) -> HolonicDataset:
    """Build one version holon on holonic's in-memory backend, with no model holon
    and no source holon.

    The holon's interior is ``normative``, stored as ``{holon}/interior``. Its
    boundaries are the policy boundary graph of ``base``, which holds
    ``policy``, and, when ``project_policy_shapes`` is given,
    ``{holon}/boundary/policy``, which holds it, as :func:`build_holons`
    registers them for each version.

    Args:
        base: The project's base.
        holon: The holon's IRI.
        label: The holon's label.
        normative: The normative graph.
        project_policy_shapes: The project's policy shapes, or ``None`` when
            the configuration selects none.
        policy: The policy shapes the Weft package ships; the profile's shapes
            (``weft.profile.shapes()``) by default.

    Returns:
        A new dataset holding the holon.

    Raises:
        ValueError: An IRI is invalid.
    """
    dataset = HolonicDataset()
    with dataset.batch():
        dataset.add_holon(holon, label, holon_type=DATA_HOLON)
        add_layer(dataset, holon, "interior", normative)
        dataset.backend.put_graph(
            policy_boundary(base), profile.shapes() if policy is None else policy
        )
        dataset.register_layer(holon, policy_boundary(base), "boundary")
        if project_policy_shapes is not None:
            add_layer(dataset, holon, "boundary", project_policy_shapes, project_policy(holon))
    return dataset
