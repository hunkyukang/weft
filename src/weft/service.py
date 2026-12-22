"""The MCP service's capture tools, ``validate``, and serve tools over a project's checkout
(decision 0017).

Each tool is a function that takes a :class:`Project` and the tool's input
fields and returns the tool's output, as decision 0017 states their schemas.
Every call reads the project's sources from the working tree, ``validate``
from a recorded ref's commit when it is given one, and ``run_intent`` from
the commits of the recorded refs, and keeps no state between calls.
:func:`server` registers the tools with the MCP Python SDK, which the extra
``mdd-weft[mcp]`` installs, and ``weft mcp`` serves them over standard input and
output. The service makes no network request.
"""

from __future__ import annotations

import asyncio
import difflib
import inspect
import json
import logging
import os
import re
import stat
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, NamedTuple, NotRequired, TypeVar, cast

import sysmlv2
from holonic import ShapeTargetError
from rdflib import BNode, Graph, URIRef
from rdflib.collection import Collection
from rdflib.namespace import PROV, RDF, SH
from rdflib.term import Node

from weft import __version__, profile, runner
from weft.adapters import SYSML
from weft.configuration import (
    Configuration,
    ConfigurationError,
    ModelSettings,
    RecordedRef,
    is_absolute_iri,
    read_configuration,
)
from weft.holons import CGA, Version, build_holons, build_version_holon, version_holon
from weft.intent import (
    IntentDefinition,
    Origin,
    project_intents,
    read_project_intent,
    shipped_definitions,
)
from weft.metamodel import load_metamodel
from weft.normative import DerivationError, derive, element_iris, standard_library_iri
from weft.refs import NoSources, resolve, root_prefix, source_text, top_level
from weft.runner import IntentRun
from weft.settings import Selection, library_configurations, packaged_sources
from weft.sources import read_sources
from weft.toolkit import (
    PARSE,
    Collision,
    RequirementCollisionError,
    ToolkitError,
    character_column,
    export_texts,
    requirement_collisions,
)
from weft.versions import (
    derive_ref_at,
    derive_refs,
    derive_working_tree,
    untracked_sources,
    working_tree_sources,
)
from weft.vocabulary import DICTIONARY, MODEL, OSLC_QM, PROJECTION, TEST, TOOLKIT_PROPERTY

if TYPE_CHECKING:
    from mcp.server.mcpserver import Context, MCPServer
    from typing_extensions import TypedDict
else:
    # pydantic refuses typing.TypedDict on Python 3.11, and depends on
    # typing_extensions, so a process that serves the tools takes the first import.
    try:
        from typing_extensions import TypedDict
    except ImportError:
        from typing import TypedDict

CACHE_DIRECTORY_VARIABLE = "SYSMLV2_CACHE_DIR"
"""The variable that names the directory of the toolkit's library cache."""

LIBRARY_CACHE_VARIABLE = "SYSMLV2_LIB_CACHE"
"""The variable that turns the toolkit's library cache off when it is ``off``."""

BYTE_ORDER_MARK = b"\xef\xbb\xbf"

LINE = re.compile(rb"([^\r\n]*)(\r\n|\r|\n)")

TEXT_LINE = re.compile(r"[^\n]*\n|[^\n]+\Z")

RELATIONSHIP_VERBS = {
    "Specialization": "specializes",
    "Subclassification": "specializes",
    "Subsetting": "subsets",
    "ReferenceSubsetting": "subsets",
    "CrossSubsetting": "subsets",
    "Redefinition": "redefines",
    "FeatureTyping": "is typed by",
    "ConjugatedPortTyping": "is typed by",
}
"""The verb a note uses for a relationship of each metaclass whose target does not resolve."""

TYPINGS = frozenset({"FeatureTyping", "ConjugatedPortTyping"})
"""The relationship metaclasses whose targets ``typed_by`` gives."""

SPECIALIZATIONS = frozenset(RELATIONSHIP_VERBS) - TYPINGS
"""The relationship metaclasses whose targets ``specializes`` gives."""

PACKAGES = frozenset({"Package", "LibraryPackage"})

Operation = Literal["rename", "insert_member", "remove", "extract_definition"]

View = Literal["tree", "interconnection", "state", "action", "sequence", "case", "mixed"]

Health = Literal["intact", "weakened", "compromised"]

UntargetedSeverity = Literal["Violation", "Warning", "Info"]

SEVERITIES = ("Violation", "Warning", "Info")

SEVERITY_LABELS: dict[Node, UntargetedSeverity] = {
    SH.Violation: "Violation",
    SH.Warning: "Warning",
    SH.Info: "Info",
}

WORKING_TREE = "working tree"

CLIENT_INFO_KEY = "io.modelcontextprotocol/clientInfo"
"""The key of a request's ``_meta`` under which an MCP client sends its name and version."""

DEFAULT_CLIENT_NAMES = frozenset({"mcp"})
"""The client names an MCP SDK sends when its caller gives none (decision 0017, choice 13)."""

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

PREFIXES = {
    "proj": PROJECTION,
    "dict": DICTIONARY,
    "tst": TEST,
    "oslc_qm": OSLC_QM,
    "mdl": MODEL,
    "cga": CGA,
    "prov": PROV,
}
"""The prefixes a run's content and provenance are written with."""

Result = TypeVar("Result")

logger = logging.getLogger(__name__)


class ServiceError(ValueError):
    """A tool cannot do what it was asked; the message states why."""


class Point(TypedDict):
    """A 1-based line and a 1-based column in Unicode code points."""

    line: int
    column: int


class Position(TypedDict):
    """A point in a source, named by its path from the checkout's top level."""

    path: str
    line: int
    column: int
    packaged: NotRequired[bool]


class Span(TypedDict):
    """A source range whose ``end`` is exclusive."""

    path: str
    start: Point
    end: Point
    packaged: NotRequired[bool]


class ElementSummary(TypedDict):
    """An element's names, metaclass, and the position of its name."""

    qualified_name: str | None
    name: str | None
    short_name: str | None
    metaclass: str
    site: Position | None


class CheckFinding(TypedDict):
    """One finding of the toolkit's check."""

    severity: Literal["error", "warning"]
    stage: Literal["parse", "context", "referential", "semantic"]
    rule: str | None
    message: str
    span: Span


class CheckOutput(TypedDict):
    """The output of ``check``."""

    passed: bool
    findings: list[CheckFinding]
    untracked: list[str]
    notes: list[str]


class TraceLink(TypedDict):
    """A trace link the normative graph emits for an element."""

    property: str
    target: str


class ElementDescription(ElementSummary):
    """The output of ``describe_element``."""

    iri: str | None
    owner: ElementSummary | None
    features: list[ElementSummary]
    typed_by: list[ElementSummary]
    specializes: list[ElementSummary]
    referenced_from: list[Span]
    trace_links: list[TraceLink] | None
    notes: list[str]


class MembersOutput(TypedDict):
    """The output of ``list_members``."""

    element: ElementSummary
    members: list[ElementSummary]


class ChangedFile(TypedDict):
    """A file ``apply_transformation`` wrote, with the diff of its text."""

    path: str
    diff: str


class MovedId(TypedDict):
    """An element whose interchange identifier an edit moved."""

    old: str
    new: str


class TransformationOutput(TypedDict):
    """The output of ``apply_transformation``."""

    changed: list[ChangedFile]
    moved_ids: list[MovedId]
    notes: list[str]


class ViewOutput(TypedDict):
    """The output of ``render_view``."""

    plantuml: str


class ShapeResult(TypedDict):
    """A SHACL result at Violation or Warning severity."""

    severity: Literal["Violation", "Warning"]
    shape: str | None
    focus_node: str | None
    path: str | None
    value: str | None
    message: str


class Untargeted(TypedDict):
    """The number of typed interior nodes no shape targets, and their severity."""

    count: int
    severity: UntargetedSeverity


class RulesNotRun(TypedDict):
    """The ``sh:rule`` values of the shapes a validation applied, none of which it runs."""

    count: int
    """The number of distinct ``sh:rule`` values."""
    shapes: list[str]
    """The IRIs of the shapes that declare them, in order."""


class ValidationOutput(TypedDict):
    """The output of ``validate``."""

    holon: str | None
    commit: str | None
    configured_at: str | None
    passed: bool
    conforms: bool
    health: Health
    results: list[ShapeResult]
    infos: list[str]
    focus_node_counts: dict[str, int]
    untargeted: Untargeted
    untracked: list[str]


class IntentProperty(TypedDict):
    """A property shape of an intent's focus shape."""

    shape: str
    path: str
    min_count: int | None
    has_value: list[str]
    severity: UntargetedSeverity
    messages: list[str]


class IntentSummary(TypedDict):
    """An intent the model offers."""

    name: str
    origin: Origin
    label: str
    shape_graph: str
    focus_shape: str
    properties: list[IntentProperty]


class IntentsOutput(TypedDict):
    """The output of ``list_intents``."""

    refs: list[str]
    intents: list[IntentSummary]


class RunAgent(TypedDict):
    """The agent a run's provenance names, and the client name and version it is minted from."""

    iri: str
    name: str
    version: str


class RunFinding(TypedDict):
    """A result of a run's membrane validation at Violation or Warning severity."""

    severity: Literal["Violation", "Warning"]
    shape: str | None
    focus_node: str
    path: str | None
    message: str


class RunDenial(TypedDict):
    """The template of a closed input that ended a run, and the holon it reads."""

    template: str
    source: str


class RunOutput(TypedDict):
    """The output of ``run_intent``."""

    intent: str
    origin: Origin
    ref: str
    commit: str
    focus: str
    agent: RunAgent
    passed: bool
    health: Health | None
    findings: list[RunFinding]
    content: str | None
    provenance: str
    denial: RunDenial | None


@dataclass(frozen=True)
class Project:
    """The project a service serves, fixed by the options it is started with."""

    root: Path
    """The project's root directory, in a git working tree."""
    configuration_file: Path
    """The project's ``weft.toml``."""
    patterns: tuple[str, ...] | None
    """The patterns, relative to ``root``, that select the model's sources, or ``None``
    for those the configuration's ``[model]`` table states (decision 0021)."""
    library: Path
    """The standard library directory."""
    profile: bool | None = False
    """Whether the profile the Weft package ships is added to the sources, or ``None``
    for what the configuration's ``[model]`` table states."""

    @property
    def selection(self) -> Selection:
        """The model settings the project's options give."""
        return Selection(self.patterns, self.profile)


@dataclass(frozen=True)
class Source:
    """One source as a call read it."""

    name: str
    """The name the source is given to the toolkit."""
    path: str
    """The path from the checkout's top level, or the fixed name of a packaged source."""
    text: str
    """The text the toolkit is given: UTF-8 with LF line ends and no byte order mark."""
    data: bytes | None = None
    """The bytes read from the working tree; ``None`` for a packaged source."""

    @property
    def packaged(self) -> bool:
        """Whether the Weft package ships the source."""
        return self.data is None

    @cached_property
    def encoded(self) -> bytes:
        """The text as UTF-8, which the toolkit's byte offsets count."""
        return self.text.encode("utf-8")

    @cached_property
    def lines(self) -> list[str]:
        """The text's lines, without their line ends."""
        return self.text.split("\n")


@dataclass(frozen=True)
class WorkingTree:
    """The sources one call read, and where the checkout is."""

    top: Path
    """The checkout's top level, resolved."""
    sources: tuple[Source, ...]
    """The project's sources in name order, then the packaged sources."""

    @cached_property
    def by_name(self) -> dict[str, Source]:
        """Each source by the name the toolkit is given."""
        return {source.name: source for source in self.sources}

    @cached_property
    def by_path(self) -> dict[str, Source]:
        """Each source by its path from the top level, or its packaged name."""
        return {source.path: source for source in self.sources}

    def texts(self, packaged: bool | None = None) -> list[tuple[str, str]]:
        """Return ``(name, text)`` pairs in name order, of the packaged sources
        only, of the others only, or of all when ``packaged`` is ``None``.
        """
        return sorted(
            (source.name, source.text)
            for source in self.sources
            if packaged is None or source.packaged == packaged
        )


@dataclass(frozen=True)
class Model:
    """A toolkit session over the sources one call read."""

    tree: WorkingTree
    session: Any
    """The ``sysmlv2.Session``, usable only on the thread that opened it."""

    @cached_property
    def units(self) -> dict[int, Source]:
        """Each source by the session's unit index."""
        return {index: self.tree.by_name[name] for index, name, _ in self.session.units()}


def working_model(project: Project) -> ModelSettings:
    """Return the model settings the working tree is read with.

    The configuration is read only when the project's options leave a setting to it.

    Raises:
        weft.configuration.ConfigurationError: The configuration is read and
            is invalid, or neither it nor the project's options name a source
            pattern.
        OSError: The configuration cannot be read.
    """
    if project.patterns is not None and project.profile is not None:
        return ModelSettings(project.patterns, project.profile)
    stated = read_configuration(project.configuration_file).model
    return project.selection.over(stated, str(project.configuration_file))


def read_working_tree(project: Project) -> WorkingTree:
    """Read the project's sources from the working tree.

    Raises:
        weft.refs.RefError: The sources are refused as
            ``weft.versions.working_tree_sources`` states, or a source is
            not UTF-8.
        weft.configuration.ConfigurationError: The model settings cannot be
            read, as :func:`working_model` states.
        ServiceError: A project source has the name of a packaged source.
        OSError: A source or the configuration cannot be read.
    """
    model = working_model(project)
    top = top_level(project.root).resolve()
    prefix = root_prefix(project.root)
    sources = [
        Source(name, f"{prefix}{name}", source_text(data, name), data)
        for name, data in working_tree_sources(project.root, model.sources)
    ]
    if model.profile:
        name, text = profile.source()
        if any(source.name == name for source in sources):
            raise ServiceError(f"the project source {name} has the name of a packaged source")
        sources.append(Source(name, name, text))
    return WorkingTree(top, tuple(sources))


def open_model(project: Project, tree: WorkingTree) -> Model:
    """Open a toolkit session over ``tree``'s sources with the standard library.

    Raises:
        sysmlv2.Error: A source does not parse, or the library cannot be loaded.
    """
    session = sysmlv2.Session.from_sources(tree.texts())
    session.load_library(str(project.library))
    return Model(tree, session)


def point(source: Source, line: int, byte_column: int) -> Point:
    """Return the point at a 1-based line and a 1-based column counted in UTF-8 bytes."""
    return {"line": line, "column": character_column(source.lines, line, byte_column)}


def offset_point(source: Source, offset: int) -> Point:
    """Return the point at a byte offset into the source's text."""
    start = source.encoded.rfind(b"\n", 0, offset) + 1
    line = source.encoded.count(b"\n", 0, offset) + 1
    return {
        "line": line,
        "column": len(source.encoded[start:offset].decode("utf-8", "replace")) + 1,
    }


def position(source: Source, line: int, byte_column: int) -> Position:
    """Return the position at a 1-based line and byte column of ``source``."""
    at = point(source, line, byte_column)
    found: Position = {"path": source.path, "line": at["line"], "column": at["column"]}
    if source.packaged:
        found["packaged"] = True
    return found


def span(source: Source, start: Point, end: Point) -> Span:
    """Return the span of ``source`` from ``start`` to ``end``."""
    found: Span = {"path": source.path, "start": start, "end": end}
    if source.packaged:
        found["packaged"] = True
    return found


def site(model: Model, element: Any) -> Position | None:
    """Return the position of the element's name, or ``None`` outside the call's sources."""
    nodes = json.loads(model.session.tree_json(root=element, depth=0, references=False))
    found = nodes[0].get("site") if nodes else None
    source = model.tree.by_name.get(found["file"]) if found else None
    if found is None or source is None:
        return None
    return position(source, found["line"], found["col"])


def summary(model: Model, element: Any) -> ElementSummary:
    """Return the element summary of ``element``."""
    session = model.session
    name = session.name(element)
    return {
        "qualified_name": session.qualified_name(element),
        "name": name,
        "short_name": session.derived(element, "shortName"),
        "metaclass": session.metaclass(element),
        "site": None if name is None else site(model, element),
    }


def project_elements(session: Any) -> Iterator[Any]:
    """Yield every element of the session's own units."""
    for metaclass in load_metamodel().metaclasses:
        for element in session.elements_of_metaclass(metaclass):
            if not session.is_library_element(element):
                yield element


def resolve_element(model: Model, named: str) -> Any:
    """Return the element a qualified name or a declared short name names.

    A qualified name, whose segments may be short names, is resolved first;
    a name that resolves as none is looked up among the declared short names
    of the elements of the call's sources.

    Raises:
        ServiceError: The name matches no element, or is the declared short
            name of more than one; the message lists the matches.
    """
    session = model.session
    found = session.resolve(named)
    if found is not None:
        return found
    matches = [
        element
        for element in project_elements(session)
        if json.loads(session.property_json(element, "declaredShortName")) == named
    ]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ServiceError(
            f"{named!r} is neither a qualified name nor the declared short name of an element"
        )
    names = sorted(str(session.qualified_name(element)) for element in matches)
    raise ServiceError(f"{named!r} is the declared short name of {len(matches)} elements: {names}")


def element_with_id(session: Any, metaclass: str, identifier: str) -> Any | None:
    """Return the element of ``metaclass`` whose interchange identifier is ``identifier``."""
    return next(
        (
            element
            for element in session.elements_of_metaclass(metaclass)
            if session.element_id(element) == identifier
        ),
        None,
    )


def owned_targets(model: Model, element: Any) -> list[tuple[str, dict[str, Any]]]:
    """Return each target of the element's owned relationships with the relationship's metaclass.

    A target is as ``tree_json`` gives it: with ``metaclass`` when it
    resolves, and with only ``spelling`` when it does not.
    """
    node = json.loads(model.session.tree_json(root=element, depth=1, ids=True))[0]
    return [
        (relationship["metaclass"], reference["target"])
        for relationship in node.get("relationships", [])
        for reference in relationship.get("references", [])
    ]


def unresolved_targets(targets: Iterable[tuple[str, dict[str, Any]]]) -> list[str]:
    """Return a note for each specialization or typing target that does not resolve."""
    return [
        f"{RELATIONSHIP_VERBS[metaclass]} {target.get('spelling', 'a target')}, "
        "which does not resolve"
        for metaclass, target in targets
        if metaclass in RELATIONSHIP_VERBS and "metaclass" not in target
    ]


def specialized(
    model: Model, targets: Iterable[tuple[str, dict[str, Any]]]
) -> list[ElementSummary]:
    """Return the resolved targets of the element's owned specializations, typings excepted."""
    summaries: list[ElementSummary] = []
    for metaclass, target in targets:
        if metaclass not in SPECIALIZATIONS or "metaclass" not in target:
            continue
        found = (
            element_with_id(model.session, target["metaclass"], target["id"])
            if "id" in target
            else None
        )
        summaries.append(
            summary(model, found)
            if found is not None
            else {
                "qualified_name": target.get("qualifiedName"),
                "name": target.get("name"),
                "short_name": None,
                "metaclass": target["metaclass"],
                "site": None,
            }
        )
    return summaries


class Check(NamedTuple):
    """What ``check`` returns, and where the findings it leaves out are."""

    output: CheckOutput
    """The output of ``check``."""
    elsewhere: tuple[str, ...]
    """The paths of the project's sources that hold a finding ``paths`` leaves out, sorted."""


SHORT_NAME_RULE = "weft-requirement-short-name"
"""The rule of the finding :func:`checking` adds for a requirement short name two
requirements declare (``weft.toolkit.requirement_collisions``)."""


PER_PACKAGE = (
    "requirement short-name collisions were checked within each library package only, "
    "because the configuration could not be read: "
)
"""The start of the note :func:`checking` gives before the reason the configuration could
not be read."""


def unread_reason(error: ConfigurationError | OSError) -> str:
    """Return the problems ``error`` states, joined by ``; ``, and an unreadable file's
    problem as ``path: reason``.
    """
    if isinstance(error, OSError):
        return f"{error.filename}: {error.strerror}" if error.filename else str(error)
    return "; ".join(error.problems)


def project_configuration(project: Project) -> Configuration:
    """Read the project's configuration, with the profile's when the profile is added.

    Raises:
        weft.configuration.ConfigurationError: The configuration is invalid.
        OSError: The configuration cannot be read.
    """
    libraries = library_configurations(working_model(project))
    return read_configuration(project.configuration_file, *libraries)


def collided(tree: WorkingTree, project: Project) -> tuple[list[Collision], str | None]:
    """Return the requirements of ``tree`` whose short names collide, as
    ``weft.toolkit.requirement_collisions`` returns them under the project's
    configuration, or under none when the configuration is invalid or cannot be
    read, with the reason it could not be read (:func:`unread_reason`), or ``None``.

    Raises:
        sysmlv2.Error: The standard library cannot be loaded.
    """
    unread: str | None = None
    try:
        configuration: Configuration | None = project_configuration(project)
    except (ConfigurationError, OSError) as error:
        configuration, unread = None, unread_reason(error)
    session = sysmlv2.Session.from_sources(tree.texts())
    session.load_library(str(project.library))
    return requirement_collisions(session, configuration), unread


def checking(project: Project, paths: Sequence[str] | None = None) -> Check:
    """Return the output of :func:`check` with the sources whose findings it leaves out.

    The arguments and the errors are those of :func:`check`.
    """
    tree = read_working_tree(project)
    unknown = sorted(set(paths or ()) - set(tree.by_path))
    if unknown:
        raise ServiceError(f"{unknown} name no source of the project")
    findings = sysmlv2.check(tree.texts(), lib=str(project.library))
    reported: list[CheckFinding] = []
    elsewhere: set[str] = set()
    for finding in findings:
        source = tree.by_name.get(finding.unit)
        if source is None:
            continue
        if paths and source.path not in paths:
            elsewhere.add(source.path)
            continue
        # Provisional (zwelz3/weft#125): the bindings' findings carry no end,
        # so the span ends where it starts, and they omit the unused private
        # imports `sysmlv2 check --strict` reports, until #125's patch lands.
        at = point(source, finding.line, finding.col)
        reported.append(
            {
                "severity": finding.severity,
                "stage": finding.stage,
                "rule": finding.rule,
                "message": finding.message,
                "span": span(source, at, at),
            }
        )
    collisions, unread = (
        ([], None)
        if any(finding.stage == PARSE for finding in findings)
        else collided(tree, project)
    )
    for collision in collisions:
        source = tree.by_name.get(collision.second.unit)
        if source is None:
            continue
        if paths and source.path not in paths:
            elsewhere.add(source.path)
            continue
        at = point(source, collision.second.line, collision.second.column)
        reported.append(
            {
                "severity": "error",
                "stage": "context",
                "rule": SHORT_NAME_RULE,
                "message": collision.message(),
                "span": span(source, at, at),
            }
        )
    output: CheckOutput = {
        "passed": not findings and not collisions,
        "findings": reported,
        "untracked": untracked_sources(project.root, working_model(project).sources),
        "notes": [] if unread is None else [PER_PACKAGE + unread],
    }
    return Check(output, tuple(sorted(elsewhere)))


def check(project: Project, paths: Sequence[str] | None = None) -> CheckOutput:
    """Check the project's sources with sysml-toolkit and the standard library.

    The check resolves every project source; ``paths``, relative to the
    checkout's top level, limits the findings reported to those sources.
    When no source fails to parse, the findings also hold one of stage
    ``context`` and rule :data:`SHORT_NAME_RULE` for each requirement whose
    short name an earlier requirement declares
    (``weft.toolkit.requirement_collisions``), at the later one.
    ``passed`` is true when the project has no finding at all.
    ``notes`` holds statements about how the check ran, which are not
    findings and do not change ``passed``. It is empty unless every source
    parses and the configuration is invalid or cannot be read; it then holds
    one note, :data:`PER_PACKAGE` followed by the problems of the
    configuration, because each library package groups only its own
    requirements.

    Raises:
        ServiceError: A path in ``paths`` names no source.
        weft.refs.RefError: The sources are refused as
            ``weft.versions.working_tree_sources`` states.
        sysmlv2.Error: The standard library cannot be loaded.
    """
    return checking(project, paths).output


DERIVATION_FAILURES = (ToolkitError, DerivationError, ConfigurationError)
"""The exceptions :func:`trace_links` raises when the derivation of the working tree fails."""


def trace_links(
    configuration: Configuration, tree: WorkingTree, library: Path, identifier: str
) -> tuple[str | None, list[TraceLink]]:
    """Return the IRI the derivation mints for an element and the trace links it emits for it.

    Raises:
        weft.configuration.ConfigurationError: A base the derivation needs is not set.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources, for
            example because a reference does not resolve.
        DerivationError: The derivation fails.
    """
    exported = export_texts(
        tree.texts(packaged=False), library, tree.texts(packaged=True), configuration
    )
    iri = element_iris(exported.elements, configuration).get(identifier)
    if iri is None:
        return None, []
    normative = derive(exported.elements, configuration)
    links = sorted(
        {
            (str(predicate), str(target))
            for predicate in profile.LINK_PROPERTIES
            for target in normative.objects(iri, predicate)
        }
    )
    return str(iri), [{"property": predicate, "target": target} for predicate, target in links]


def library_iri(identifier: str) -> str | None:
    """Return the IRI the graph contract gives a standard-library element, or ``None``."""
    try:
        return str(standard_library_iri(identifier))
    except DerivationError:
        return None


def describe_element(project: Project, element: str) -> ElementDescription:
    """Describe an element of the working tree's model.

    ``element`` is a qualified name, whose segments may be short names, or a
    declared short name. The IRI and the trace links are those the derivation
    of the working tree gives the element. When that derivation fails, for
    example on a reference that does not resolve or a base that is not set,
    ``iri`` and ``trace_links`` are ``None`` and the first entry of ``notes``
    states the failure. A specialization or typing target of the element that
    does not resolve is left out of ``specializes`` and ``typed_by``, and
    ``notes`` names it. ``notes`` is empty otherwise.

    Raises:
        ServiceError: The element does not resolve.
        sysmlv2.Error: A source does not parse.
        weft.refs.RefError: The sources are refused.
        weft.configuration.ConfigurationError: The configuration is invalid.
        OSError: A source or the configuration cannot be read.
    """
    tree = read_working_tree(project)
    model = open_model(project, tree)
    session = model.session
    found = resolve_element(model, element)
    identifier = session.element_id(found)
    iri: str | None
    links: list[TraceLink] | None = []
    notes: list[str] = []
    if session.is_library_element(found):
        iri = library_iri(identifier)
    else:
        configuration = project_configuration(project)
        try:
            iri, links = trace_links(configuration, tree, project.library, identifier)
        except DERIVATION_FAILURES as error:
            iri, links = None, None
            notes.append(
                "the derivation of the working tree failed, so iri and trace_links are null: "
                f"{error}"
            )
    targets = owned_targets(model, found)
    notes.extend(unresolved_targets(targets))
    owner = session.owner(found)
    referenced_from = []
    for reference in session.references(found):
        source = model.units.get(reference.unit)
        if source is not None:
            start, end = reference.span
            referenced_from.append(
                span(source, offset_point(source, start), offset_point(source, end))
            )
    return {
        **summary(model, found),
        "iri": iri,
        "owner": None if owner is None else summary(model, owner),
        "features": [summary(model, feature) for feature in session.features(found)],
        "typed_by": [summary(model, typing) for typing in session.typings(found)],
        "specializes": specialized(model, targets),
        "referenced_from": referenced_from,
        "trace_links": links,
        "notes": notes,
    }


def list_members(project: Project, element: str) -> MembersOutput:
    """List the owned members of a package or a definition, in source order.

    Unnamed members are included.

    Raises:
        ServiceError: The element does not resolve, or is neither a package
            nor a definition.
        sysmlv2.Error: A source does not parse.
        weft.refs.RefError: The sources are refused.
        OSError: A source cannot be read.
    """
    model = open_model(project, read_working_tree(project))
    session = model.session
    found = resolve_element(model, element)
    metaclass = session.metaclass(found)
    if metaclass not in PACKAGES and not metaclass.endswith("Definition"):
        raise ServiceError(f"{element!r} is a {metaclass}, neither a package nor a definition")
    return {
        "element": summary(model, found),
        "members": [summary(model, member) for member in session.members(found)],
    }


def render_view(
    project: Project,
    view: View,
    element: str | None = None,
    horizontal: bool = False,
    show_values: bool = True,
    show_notes: bool = True,
    show_metadata: bool = True,
    show_inherited: bool = False,
) -> ViewOutput:
    """Render a view of the working tree's model as PlantUML text.

    Without ``element`` the view covers the whole project. The service does
    not run PlantUML.

    Raises:
        ServiceError: The element does not resolve, or has no qualified name.
        sysmlv2.Error: A source does not parse, or the toolkit cannot render the view.
        weft.refs.RefError: The sources are refused.
        OSError: A source cannot be read.
    """
    model = open_model(project, read_working_tree(project))
    rooted = None
    if element is not None:
        rooted = model.session.reference_spelling(resolve_element(model, element))
        if rooted is None:
            raise ServiceError(f"{element!r} names an element with no qualified name")
    plantuml = model.session.to_plantuml(
        element=rooted,
        view=view,
        horizontal=horizontal,
        show_values=show_values,
        show_notes=show_notes,
        show_metadata=show_metadata,
        show_inherited=show_inherited,
    )
    return {"plantuml": plantuml}


def lines_of(data: bytes) -> list[tuple[bytes, bytes]]:
    """Split ``data`` into lines at CR, LF, and CRLF, each with its own line end."""
    lines = []
    position = 0
    for match in LINE.finditer(data):
        lines.append((match.group(1), match.group(2)))
        position = match.end()
    if position < len(data):
        lines.append((data[position:], b""))
    return lines


def mapped(data: bytes, edited: str) -> bytes:
    """Return the bytes to write for a source read as ``data`` whose text the toolkit
    edited into ``edited`` (decision 0017, choice 20).

    The lines of the text read and of ``edited`` are paired by a line diff. A
    line paired as unchanged keeps the bytes it was read as, its line end
    included. A line the edit adds or changes ends with the first line end of
    ``data``, or LF when it has none. The last line ends as ``edited`` ends,
    a line without a line end is given the first line end when a line follows
    it, and a leading byte order mark is kept.
    """
    mark = BYTE_ORDER_MARK if data.startswith(BYTE_ORDER_MARK) else b""
    read = lines_of(data[len(mark) :])
    ending = next((end for _, end in read if end), b"\n")
    before = [content.decode("utf-8") for content, _ in read]
    after = edited.split("\n")
    if edited.endswith("\n") or not edited:
        after.pop()
    written: list[tuple[bytes, bytes]] = []
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    for tag, read_start, read_end, after_start, after_end in matcher.get_opcodes():
        if tag == "equal":
            written.extend(read[read_start:read_end])
        else:
            written.extend((line.encode("utf-8"), ending) for line in after[after_start:after_end])
    written = [(content, end or ending) for content, end in written[:-1]] + written[-1:]
    if written:
        content, end = written[-1]
        written[-1] = (content, (end or ending) if edited.endswith("\n") else b"")
    return mark + b"".join(content + end for content, end in written)


def unified_diff(path: str, before: str, after: str) -> str:
    r"""Return the unified diff of two texts of the file at ``path`` whose lines end
    with LF; a line without one is followed by ``\ No newline at end of file``.
    """
    return "".join(
        line if line.endswith("\n") else f"{line}\n\\ No newline at end of file\n"
        for line in difflib.unified_diff(
            TEXT_LINE.findall(before), TEXT_LINE.findall(after), path, path
        )
    )


def check_writable(top: Path, source: Source) -> Path:
    """Return the path to write a source at, once it is a regular file at its path
    under ``top``, reached through no symbolic link, whose bytes are those the
    call read.

    Raises:
        ServiceError: The Weft package ships the source, or it fails a check.
    """
    if source.packaged:
        raise ServiceError(f"the edit changes {source.path}, a source the Weft package ships")
    target = top / source.path
    if Path(os.path.realpath(target)) != target or not target.is_file():
        raise ServiceError(
            f"{source.path} is no longer a regular file under {top}: it, or a directory "
            "above it, is a symbolic link or not a file"
        )
    if target.read_bytes() != source.data:
        raise ServiceError(f"{source.path} changed on disk after the call read it")
    return target


def write_sources(top: Path, writes: Sequence[tuple[Source, bytes]]) -> None:
    """Write each source's new bytes, all or none.

    Every source is checked as :func:`check_writable` states before any file
    is written, and each again immediately before its rename. Each file is
    written to a temporary file in its own directory with the file's
    permissions and renamed over it. A failure before the last rename
    restores the files already renamed.

    Raises:
        ServiceError: A source is refused as :func:`check_writable` states;
            the files already renamed are restored.
        OSError: A file cannot be written; the files already renamed are restored.
    """
    targets = [check_writable(top, source) for source, _ in writes]
    temporaries: list[Path] = []
    try:
        for target, (_, data) in zip(targets, writes, strict=True):
            handle, name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
            temporaries.append(Path(name))
            with os.fdopen(handle, "wb") as file:
                file.write(data)
            os.chmod(name, stat.S_IMODE(target.stat().st_mode))
        renamed: list[tuple[Path, Source]] = []
        try:
            for (source, _), temporary in zip(writes, temporaries, strict=True):
                target = check_writable(top, source)
                os.replace(temporary, target)
                renamed.append((target, source))
        except BaseException:
            for target, source in renamed:
                target.write_bytes(source.data or b"")
            raise
    finally:
        for temporary in temporaries:
            temporary.unlink(missing_ok=True)


def operation_arguments(
    operation: str, new_name: str | None, text: str | None, definition_name: str | None
) -> None:
    """Refuse arguments that ``operation`` requires and lacks or does not take.

    Raises:
        ServiceError: ``operation`` is not a transformation, lacks a required
            argument, or is given one it does not take.
    """
    taken = {
        "rename": {"new_name"},
        "insert_member": {"text"},
        "remove": set(),
        "extract_definition": {"definition_name"},
    }
    if operation not in taken:
        raise ServiceError(f"{operation!r} is not one of {sorted(taken)}")
    required = {"rename": "new_name", "insert_member": "text"}.get(operation)
    given = {
        argument
        for argument, value in (
            ("new_name", new_name),
            ("text", text),
            ("definition_name", definition_name),
        )
        if value is not None
    }
    if required is not None and required not in given:
        raise ServiceError(f"{operation} requires {required}")
    extra = sorted(given - taken[operation])
    if extra:
        raise ServiceError(f"{operation} does not take {extra}")


def changed_texts(
    tree: WorkingTree, units: Iterable[tuple[int, str, str]]
) -> list[tuple[Source, str]]:
    """Return each source of ``tree`` whose text differs in ``units``, the
    ``(index, name, text)`` triples of a session after a commit, with its new text.

    Raises:
        ServiceError: ``units`` adds a unit to the sources of ``tree`` or lacks one.
    """
    edited = {name: text for _, name, text in units}
    added = sorted(set(edited) - set(tree.by_name))
    dropped = sorted(set(tree.by_name) - set(edited))
    if added or dropped:
        raise ServiceError(
            f"the edit adds the units {added} and drops the units {dropped}; "
            "the service writes only the sources it read"
        )
    return [
        (source, edited[source.name])
        for source in tree.sources
        if edited[source.name] != source.text
    ]


def apply_transformation(
    project: Project,
    operation: Operation,
    element: str,
    new_name: str | None = None,
    text: str | None = None,
    definition_name: str | None = None,
) -> TransformationOutput:
    """Apply one transformation of sysml-toolkit to the working tree's sources and
    write the sources it changes.

    ``rename`` requires ``new_name``; ``insert_member`` requires ``text``, the
    textual notation of a member to insert into ``element``, whose line ends
    are folded to LF; ``extract_definition`` takes ``definition_name``
    optionally. A refused transformation writes no file, and a file whose
    text the edit does not change is not written. Each written file keeps the
    bytes of the lines the edit leaves unchanged.

    Raises:
        ServiceError: The arguments do not fit the operation, the element does
            not resolve, the edit adds a source or drops one, or a changed
            source is refused as :func:`check_writable` states.
        sysmlv2.Error: A source does not parse, or the toolkit refuses the
            transformation.
        weft.refs.RefError: The sources are refused.
        OSError: A source cannot be read or written.
    """
    operation_arguments(operation, new_name, text, definition_name)
    tree = read_working_tree(project)
    model = open_model(project, tree)
    session = model.session
    target = resolve_element(model, element)
    batch = session.edit()
    if operation == "rename":
        batch.rename(target, new_name)
    elif operation == "insert_member":
        batch.insert_member(target, str(text).replace("\r\n", "\n").replace("\r", "\n"))
    elif operation == "remove":
        batch.remove(target)
    else:
        batch.extract_definition(target, definition_name)
    report = session.commit(batch)
    changes = changed_texts(tree, session.units())
    write_sources(
        tree.top, [(source, mapped(source.data or b"", after)) for source, after in changes]
    )
    return {
        "changed": [
            {"path": source.path, "diff": unified_diff(source.path, source.text, after)}
            for source, after in changes
        ],
        "moved_ids": [{"old": old, "new": new} for old, new in report.id_map],
        "notes": list(report.findings),
    }


def working_tree_holon(base: str) -> str:
    """Return the IRI of the working tree's holon, which exists only inside one
    ``validate`` call's dataset and is in no output (decision 0017, choice 24).
    """
    return f"{base}holon/working-tree"


def recorded_ref(configuration: Configuration, name: str) -> RecordedRef:
    """Return the ref ``configuration`` records under the name or full name ``name``.

    Raises:
        ServiceError: No recorded ref, or more than one, has that name.
    """
    found = [ref for ref in configuration.refs if name in (ref.name, ref.full_name)]
    if not found:
        names = sorted(ref.full_name for ref in configuration.refs)
        raise ServiceError(f"{name!r} is not a recorded ref; the recorded refs are {names}")
    if len(found) > 1:
        raise ServiceError(f"{name!r} names more than one recorded ref; give its full name")
    return found[0]


def or_members(shapes: Graph) -> set[str]:
    """Return the shapes that are members of an ``sh:or`` list in ``shapes``."""
    return {
        str(member)
        for members in shapes.objects(None, SH["or"])
        for member in Collection(shapes, members)
    }


def named(term: str | None) -> str | None:
    """Return ``term`` when it is an absolute IRI, and ``None`` for a blank node's label."""
    return term if term is not None and is_absolute_iri(term) else None


def owning_shape(shapes: Graph, shape: str | None) -> str | None:
    """Return ``shape`` when it is an absolute IRI. For a blank node's label, return
    the one named shape of ``shapes`` from which a chain of ``sh:property`` triples
    through blank nodes reaches the blank node, and ``None`` when no named shape or
    more than one reaches it.
    """
    if shape is None or is_absolute_iri(shape):
        return shape
    owners: set[URIRef] = set()
    pending: list[Node] = [BNode(shape)]
    visited: set[Node] = set()
    while pending:
        node = pending.pop()
        if node in visited:
            continue
        visited.add(node)
        for parent in shapes.subjects(SH.property, node):
            if isinstance(parent, URIRef):
                owners.add(parent)
            else:
                pending.append(parent)
    return str(owners.pop()) if len(owners) == 1 else None


def untargeted_severity(shapes: Graph, holon: str) -> UntargetedSeverity:
    """Return the severity ``shapes`` declare for ``holon``'s untargeted nodes with
    ``cga:untargetedTypeSeverity``: ``Info`` when they declare none, and
    ``Violation`` for a term that is not ``sh:Violation``, ``sh:Warning``, or ``sh:Info``.
    """
    declared = shapes.value(URIRef(holon), CGA.untargetedTypeSeverity)
    return "Info" if declared is None else SEVERITY_LABELS.get(declared, "Violation")


def working_tree_policy(
    policy: Graph | None, base: str, configuration: Configuration
) -> Graph | None:
    """Return the working tree's policy shapes with the untargeted severity they
    declare for the version holon of the ref ``configuration`` marks current
    restated for the working tree's holon.

    ``policy`` is returned unchanged when it is ``None``, when it declares a
    severity for the working tree's holon, when no ref is recorded, or when it
    declares none for the current ref's holon. A restated graph is a new graph.

    Raises:
        ServiceError: ``policy`` declares more than one severity for the
            current ref's holon and none for the working tree's.
    """
    if policy is None or not configuration.refs:
        return policy
    holon = URIRef(working_tree_holon(base))
    if (holon, CGA.untargetedTypeSeverity, None) in policy:
        return policy
    current = URIRef(version_holon(base, configuration.current_ref()))
    declared = sorted(set(policy.objects(current, CGA.untargetedTypeSeverity)), key=str)
    if not declared:
        return policy
    if len(declared) > 1:
        raise ServiceError(
            f"the shapes cannot be applied to the {WORKING_TREE}: the policy declares "
            f"{len(declared)} values of cga:untargetedTypeSeverity for {current}, the holon of "
            f"the current ref: {', '.join(str(value) for value in declared)}"
        )
    restated = Graph()
    restated += policy
    restated.add((holon, CGA.untargetedTypeSeverity, declared[0]))
    return restated


def severity_order(result: ShapeResult) -> tuple[int, str, str, str, str, str]:
    """Return the key that orders results by severity, then by their other fields."""
    return (
        SEVERITIES.index(result["severity"]),
        result["shape"] or "",
        result["focus_node"] or "",
        result["path"] or "",
        result["value"] or "",
        result["message"],
    )


class Validation(NamedTuple):
    """What ``validate`` returns, the graph it validated, and the rules it did not run."""

    output: ValidationOutput
    """The output of ``validate``."""
    normative: Graph
    """The normative graph of the version holon the shapes ran over."""
    rules_not_run: RulesNotRun
    """The ``sh:rule`` values of the shapes, which holonic's membrane validation
    does not run, as :func:`rules_not_run` gives them."""


def rules_not_run(shapes: Graph) -> RulesNotRun:
    """Return the number of distinct ``sh:rule`` values of ``shapes``, and the shapes
    that declare them: each by its IRI, a blank node by the IRI :func:`owning_shape`
    gives, and a blank node it gives none for left out.
    """
    declaring = {owning_shape(shapes, str(shape)) for shape in shapes.subjects(SH.rule, None)}
    return {
        "count": len(set(shapes.objects(None, SH.rule))),
        "shapes": sorted(shape for shape in declaring if shape is not None),
    }


def validation(project: Project, ref: str | None = None) -> Validation:
    """Return the output of :func:`validate` with the normative graph it validated and
    the ``sh:rule`` values of the shapes it applied.

    The arguments and the errors are those of :func:`validate`.
    """
    model = working_model(project)
    configuration = read_configuration(project.configuration_file, *library_configurations(model))
    base = configuration.project_base()
    if ref is None:
        derived = derive_working_tree(
            project.root, model.sources, project.library, configuration, packaged_sources(model)
        )
        holon = working_tree_holon(base)
        label, normative = WORKING_TREE, derived.normative
        project_policy = working_tree_policy(derived.policy, base, configuration)
        commit = configured_at = None
        untracked = untracked_sources(project.root, model.sources)
    else:
        found = recorded_ref(configuration, ref)
        commit = resolve(project.root, found)
        try:
            derivation = derive_ref_at(
                project.root,
                commit,
                project.selection,
                project.library,
                configuration,
                project.configuration_file,
            )
        except NoSources as error:
            raise NoSources(f"{found.full_name} holds no model: {error}") from error
        except RequirementCollisionError as error:
            error.read_at = f"{found.full_name} at {commit}"
            raise
        holon = version_holon(base, found)
        label, normative, project_policy = found.full_name, derivation.normative, derivation.policy
        configured_at = derivation.configured_at
        untracked = []
    shapes = profile.shapes()
    dataset = build_version_holon(base, holon, label, normative, project_policy, shapes)
    if project_policy is not None:
        shapes += project_policy
    try:
        result = dataset.validate_membrane(holon)
    except ShapeTargetError as error:
        raise ServiceError(str(error)) from error
    except Exception as error:
        subject = f"the {label}" if ref is None else label
        logger.warning("the shapes cannot be applied to %s", subject, exc_info=True)
        raise ServiceError(
            f"the shapes cannot be applied to {subject}: {type(error).__name__}: {error}"
        ) from error
    results: list[ShapeResult] = [
        {
            "severity": "Violation" if violation.severity == "Violation" else "Warning",
            "shape": owning_shape(shapes, violation.shape_iri),
            "focus_node": violation.focus_node,
            "path": named(violation.path),
            "value": violation.value,
            "message": violation.message,
        }
        for violation in result.shape_violations
    ]
    excluded = or_members(shapes)
    output: ValidationOutput = {
        "holon": None if ref is None else holon,
        "commit": commit,
        "configured_at": configured_at,
        "passed": result.health.value != "compromised",
        "conforms": result.conforms,
        "health": cast(Health, result.health.value),
        "results": sorted(results, key=severity_order),
        "infos": sorted(result.infos),
        "focus_node_counts": {
            shape: count
            for shape, count in sorted(result.focus_node_counts.items())
            if shape not in excluded
        },
        "untargeted": {
            "count": len(result.untargeted),
            "severity": untargeted_severity(shapes, holon),
        },
        "untracked": untracked,
    }
    return Validation(output, normative, rules_not_run(shapes))


def validate(project: Project, ref: str | None = None) -> ValidationOutput:
    """Run the project's policy shapes over the version holon of a recorded ref, or
    of the working tree when no ref is given.

    ``ref`` names a recorded ref by its name or its full name, and only that
    ref is derived. Without it, the working tree's sources are derived with
    the working tree's configuration and the policy shapes
    :func:`working_tree_policy` returns. ``passed`` is true when no result and
    no untargeted node is at Violation; ``conforms`` is pyshacl's verdict,
    which a Warning result makes false. ``holon``,
    ``commit``, and ``configured_at`` are ``null`` for the working tree, and
    ``untracked`` is empty for a recorded ref. A result's ``path`` that is a
    blank node is ``null``, and its ``shape`` is the IRI :func:`owning_shape`
    gives. ``focus_node_counts`` gives no count to a member of an ``sh:or`` list.

    Raises:
        ServiceError: ``ref`` is not a recorded ref; a shape's targets cannot
            be evaluated, and the message names the shape; or applying the
            shapes raises another exception, whose type and text the message
            gives and whose traceback is logged at warning level.
        weft.refs.RefError: The ref, the sources, the configuration, or the
            policy shapes cannot be read; or the ref holds no model, and the
            message names it by its full name.
        weft.configuration.ConfigurationError: A configuration is invalid, or
            a base the derivation needs is not set.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources.
        DerivationError: The derivation fails.
        OSError: The configuration cannot be read.
    """
    return validation(project, ref).output


def offered_definitions(project: Project, configuration: Configuration) -> list[IntentDefinition]:
    """Return the intents ``configuration`` offers, in the order it names them.

    Raises:
        weft.configuration.ConfigurationError: The intents are refused as
            ``weft.intent.project_intents`` states.
        weft.intent.IntentError: A project's intent is refused as
            ``weft.intent.read_project_intent`` states.
        weft.refs.RefError: The project's root is not in a git working tree.
        OSError: A definition cannot be read.
    """
    named = str(project.configuration_file)
    own = project_intents(project.root, configuration, named)
    shipped = shipped_definitions()
    return [
        read_project_intent(project.root, configuration, intent.name, named)
        if intent.name in own
        else shipped[intent.name]
        for intent in configuration.intents
    ]


def intent_properties(definition: IntentDefinition) -> list[IntentProperty]:
    """Return the property shapes of ``definition``'s focus shape, in IRI order."""
    shapes = definition.shapes
    properties: list[IntentProperty] = []
    for shape, path in definition.paths.items():
        count = shapes.value(shape, SH.minCount)
        severity = shapes.value(shape, SH.severity)
        properties.append(
            {
                "shape": str(shape),
                "path": path.sparql(),
                "min_count": None if count is None else int(str(count)),
                "has_value": sorted(str(value) for value in shapes.objects(shape, SH.hasValue)),
                "severity": "Violation" if severity is None else SEVERITY_LABELS[severity],
                "messages": sorted(str(message) for message in shapes.objects(shape, SH.message)),
            }
        )
    return properties


def list_intents(project: Project) -> IntentsOutput:
    """List the intents the model offers on the project's recorded refs.

    The intents are those the working tree's configuration names, each with
    the property shapes of the focus shape a run targets at its focus
    element. ``origin`` is ``shipped`` for an intent Weft ships and
    ``project`` for one the project defines, whose definition is read from
    the working tree. ``refs`` gives the full name of each recorded ref, which
    ``run_intent`` takes.

    Raises:
        weft.configuration.ConfigurationError: The configuration is invalid,
            or the intents it names are refused as
            ``weft.intent.project_intents`` states.
        weft.intent.IntentError: A project's intent is refused as
            ``weft.intent.read_project_intent`` states.
        weft.refs.RefError: The project's root is not in a git working tree.
        OSError: The configuration or a definition cannot be read.
    """
    configuration = project_configuration(project)
    return {
        "refs": [ref.full_name for ref in configuration.refs],
        "intents": [
            {
                "name": definition.name,
                "origin": definition.origin,
                "label": definition.label,
                "shape_graph": definition.iri,
                "focus_shape": str(definition.focus),
                "properties": intent_properties(definition),
            }
            for definition in offered_definitions(project, configuration)
        ],
    }


def named_client(info: object) -> tuple[str, str] | None:
    """Return the name and version of a client's ``Implementation`` given as a mapping, or
    ``None`` when it does not give both as non-blank strings.
    """
    if not isinstance(info, Mapping):
        return None
    name, version = info.get("name"), info.get("version")
    if isinstance(name, str) and name.strip() and isinstance(version, str) and version.strip():
        return name, version
    return None


def client_agent(
    meta: Mapping[str, Any] | None, handshake: Mapping[str, Any] | None = None
) -> tuple[str, str]:
    """Return the client name and version a request names its client by.

    The client is the one the request's ``_meta`` names under
    :data:`CLIENT_INFO_KEY`, or, when it names none, the one the client named
    in its ``initialize`` request, ``handshake``.

    Raises:
        ServiceError: Neither names a client with a name and a version, or
            the name is one of :data:`DEFAULT_CLIENT_NAMES`.
    """
    client = named_client((meta or {}).get(CLIENT_INFO_KEY)) or named_client(handshake)
    if client is None:
        raise ServiceError(
            f"the request names no client: its _meta gives no client name and version under "
            f"{CLIENT_INFO_KEY}, and the client gave none in initialize; configure the MCP "
            "client's name and version, which the run's provenance names as its agent"
        )
    if client[0] in DEFAULT_CLIENT_NAMES:
        raise ServiceError(
            f"the request names the client {client[0]!r}, which an MCP SDK sends when its "
            "caller gives no name; configure the client's name, which the run's provenance "
            "names as its agent"
        )
    return client


def unescaped(segment: str) -> str:
    """Return a qualified name's segment, unquoted and unescaped when written as ``'...'``.

    Raises:
        ServiceError: A quoted segment holds an escape :data:`NAME_ESCAPES` does not
            define.
    """
    if not (len(segment) > 1 and segment[0] == segment[-1] == "'"):
        return segment

    def character(escape: re.Match[str]) -> str:
        if escape[1] not in NAME_ESCAPES:
            defined = " ".join(f"\\{key}" for key in NAME_ESCAPES)
            raise ServiceError(
                f"the quoted name {segment} holds the escape {escape[0]}, which the SysML "
                f"toolkit does not accept in a name; the escapes it accepts are {defined}"
            )
        return NAME_ESCAPES[escape[1]]

    return re.sub(r"\\(.)", character, segment[1:-1])


def name_segments(name: str) -> tuple[str, ...]:
    """Return the segments of a qualified name, each as :func:`unescaped` returns it, or
    ``name`` alone when it is not a qualified name.

    Raises:
        ServiceError: A quoted segment holds an escape :data:`NAME_ESCAPES` does not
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
        ServiceError: ``focus`` holds a quoted segment with an escape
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
        raise ServiceError(
            f"{focus!r} names {len(found)} elements of {version.ref.full_name}: {found}; "
            "give the element's IRI"
        )
    if found:
        return found[0]
    if "::" not in focus and is_absolute_iri(focus) and (URIRef(focus), None, None) in graph:
        return focus
    raise ServiceError(
        f"{focus!r} is not the declared short name or qualified name of an element of "
        f"{version.ref.full_name}, nor the IRI of one"
    )


def element_name(normative: Graph, element: Node) -> str | None:
    """Return the declared short name of ``element`` in ``normative``, else its qualified
    name, else ``None``; the first in code point order when the element has several.
    """
    for named_by in (TOOLKIT_PROPERTY.declaredShortName, TOOLKIT_PROPERTY.qualifiedName):
        names = sorted(str(name) for name in normative.objects(element, named_by))
        if names:
            return names[0]
    return None


def element_names(normative: Graph, elements: Iterable[Node]) -> str:
    """Return the names (:func:`element_name`) of ``elements`` in code point order, separated
    by commas; an element without a name is left out.
    """
    names = {element_name(normative, element) for element in elements} - {None}
    return ", ".join(sorted(map(str, names)))


def element_kind(normative: Graph, element: Node) -> str | None:
    """Return what the element ``element`` of ``normative`` is.

    Returns:
        ``{name} metadata`` for a metadata usage whose definition declares a
        name in ``normative``, else the name of the element's metaclass, else
        ``None``.
    """
    for definition in normative.objects(element, TOOLKIT_PROPERTY.metadataDefinition):
        name = normative.value(definition, TOOLKIT_PROPERTY.declaredName)
        if name is not None:
            return f"{name} metadata"
    for metaclass in normative.objects(element, RDF.type):
        if str(metaclass).startswith(str(SYSML)):
            return str(metaclass).removeprefix(str(SYSML))
    return None


def element_label(normative: Graph, iri: str) -> str:
    """Return the text by which a person finds the element ``iri`` of ``normative``.

    Returns:
        The element's name (:func:`element_name`). For an element without
        one, ``{kind} of {names}``: its :func:`element_kind`, and the names
        of the elements it annotates, or of its owner when it annotates none,
        in code point order. `` (in {owner})`` follows when its owner has a
        name and is not among the elements it annotates. ``iri`` when none
        of the elements ``{names}`` gives has a name.
    """
    element = URIRef(iri)
    name = element_name(normative, element)
    if name is not None:
        return name
    owners = set(normative.objects(element, TOOLKIT_PROPERTY.owner))
    annotated = set(normative.objects(element, TOOLKIT_PROPERTY.annotatedElement))
    kind = element_kind(normative, element)
    names = element_names(normative, annotated or owners)
    if kind is None or not names:
        return iri
    holder = element_names(normative, owners - annotated) if annotated else ""
    return f"{kind} of {names}" + (f" (in {holder})" if holder else "")


def turtle(graph: Graph) -> str:
    """Return ``graph`` as Turtle, with Weft's vocabularies under their prefixes."""
    bound = Graph()
    for prefix, namespace in PREFIXES.items():
        bound.bind(prefix, namespace)
    bound += graph
    return bound.serialize(format="turtle")


def run_output(run: IntentRun, name: str, version: str) -> RunOutput:
    """Return ``run`` as ``run_intent``'s output, with the client name and version its agent
    was minted from.
    """
    return {
        "intent": run.intent,
        "origin": run.origin,
        "ref": run.ref.full_name,
        "commit": run.commit,
        "focus": run.focus,
        "agent": {"iri": run.agent, "name": name, "version": version},
        "passed": run.content is not None,
        "health": None if run.report is None else cast(Health, run.report.health.value),
        "findings": [
            {
                "severity": "Violation" if finding.severity == "Violation" else "Warning",
                "shape": finding.shape,
                "focus_node": finding.focus,
                "path": finding.path,
                "message": finding.message,
            }
            for finding in run.findings
        ],
        "content": None if run.content is None else turtle(run.content),
        "provenance": turtle(run.provenance),
        "denial": None
        if run.denial is None
        else {"template": run.denial.template, "source": run.denial.source},
    }


def run_intent(
    project: Project,
    intent: str,
    ref: str,
    focus: str | None = None,
    meta: Mapping[str, Any] | None = None,
    handshake: Mapping[str, Any] | None = None,
) -> RunOutput:
    """Run an intent the model offers on a recorded ref and a focus element, and return the
    working holon's content, its validation report, and the run's provenance.

    ``ref`` names a recorded ref by its name or its full name. Every recorded
    ref is derived from its commit and every configured source holon is read,
    as ``weft report`` builds the holons; the working tree's sources are not
    read. ``focus`` names the focus element as :func:`focus_element` reads it
    in the selected ref. The run's agent is minted, as ``{name}/{version}``,
    from the client name and version :func:`client_agent` reads from
    ``meta``, the request's ``_meta``, and ``handshake``, the client's
    ``initialize`` request's ``clientInfo``. ``passed`` is true when the run was not denied and
    its report has no Violation, and ``content`` is ``null`` otherwise.
    ``content`` and ``provenance`` are Turtle. ``origin`` states whether Weft
    ships the intent or the project defines it, as ``list_intents`` does. The
    definition of a project's intent is read from the working tree, and no
    other project intent's is.

    Raises:
        ServiceError: The client is refused as :func:`client_agent` states; the
            configuration does not offer ``intent``; ``focus`` is not given;
            ``ref`` is not a recorded ref; or ``focus`` is refused as
            :func:`focus_element` states.
        weft.intent.IntentError: ``intent`` is the project's and is refused as
            ``weft.intent.read_project_intent`` states.
        weft.refs.RefError: A ref, a configuration, a source, or a source
            holon's file cannot be read.
        weft.configuration.ConfigurationError: A configuration is invalid, or
            a base the derivation needs is not set.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources.
        DerivationError: The derivation fails.
        weft.adapters.AdapterError: A source holon's file does not hold what
            its adapter reads.
        OSError: The configuration cannot be read.
    """
    client_name, client_version = client_agent(meta, handshake)
    configuration = project_configuration(project)
    named = str(project.configuration_file)
    own = project_intents(project.root, configuration, named)
    offered = sorted(configured.name for configured in configuration.intents)
    if intent not in offered:
        raise ServiceError(f"the model offers no intent {intent!r}; it offers {offered}")
    definitions = shipped_definitions()
    if intent in own:
        definitions[intent] = read_project_intent(project.root, configuration, intent, named)
    definition = definitions[intent]
    if focus is None:
        raise ServiceError(
            f"the intent {intent!r} targets its focus shape {definition.focus} at a focus "
            "element, and no focus was given; give focus, the element's declared short name, "
            "qualified name, or IRI"
        )
    selected = recorded_ref(configuration, ref)
    versions = derive_refs(
        project.root,
        configuration,
        project.configuration_file,
        project.selection,
        project.library,
    )
    (version,) = [derived for derived in versions if derived.ref == selected]
    element = focus_element(version, focus)
    sources = read_sources(project.root, configuration, versions)
    run = runner.run_intent(
        build_holons(
            configuration,
            versions,
            sources,
            definitions=definitions,
            left_out=[name for name in own if name != intent],
        ),
        configuration,
        definition,
        selected.full_name,
        element,
        f"{client_name}/{client_version}",
    )
    return run_output(run, client_name, client_version)


TOOL_FAILURES = (ValueError, OSError, ToolkitError, sysmlv2.Error)
"""The exceptions a tool reports as a tool error whose text is the exception's message."""


def contained(
    tool: Callable[..., Result], project: Project, *arguments: Any
) -> tuple[Result | None, str | None]:
    """Run ``tool`` on the calling thread and return its output or the reason it failed.

    Returns:
        ``(output, None)`` on success; ``(None, message)`` when the tool
        raises one of :data:`TOOL_FAILURES`; and ``(None, None)`` when it
        raises anything else, which is logged with its traceback.
    """
    # No exception may leave this thread: its traceback holds the call's
    # frames, and a toolkit session dropped on another thread is not freed.
    try:
        return tool(project, *arguments), None
    except TOOL_FAILURES as error:
        return None, str(error)
    except Exception:
        logger.exception("the tool %s failed", tool.__name__)
        return None, None


def confine_library_cache() -> None:
    """Turn the toolkit's library cache off unless ``SYSMLV2_CACHE_DIR`` names its directory."""
    if not os.environ.get(CACHE_DIRECTORY_VARIABLE):
        os.environ[LIBRARY_CACHE_VARIABLE] = "off"


def description(tool: Callable[..., Any]) -> str:
    """Return the first paragraph of a tool function's docstring."""
    return " ".join(inspect.getdoc(tool).split("\n\n")[0].split())  # type: ignore[union-attr]


def server(project: Project) -> MCPServer:
    """Return an MCP server that offers the capture tools, ``validate``, ``list_intents``, and
    ``run_intent`` on ``project``.

    The toolkit's library cache is turned off unless ``SYSMLV2_CACHE_DIR`` is
    set. Each call runs on one worker thread, one call at a time. A tool that
    cannot do what it is asked returns a tool error whose text states why.

    Raises:
        ImportError: The MCP Python SDK is not installed (``mdd-weft[mcp]``).
    """
    from mcp.server.mcpserver import Context, MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations

    confine_library_cache()
    worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="weft-toolkit")

    async def run(tool: Callable[..., Result], *arguments: Any) -> Result:
        result, failure = await asyncio.wrap_future(
            worker.submit(contained, tool, project, *arguments)
        )
        if failure is not None:
            raise ToolError(failure)
        if result is None:
            raise RuntimeError(
                f"the tool {tool.__name__} failed; standard error holds the traceback"
            )
        return result

    async def check_tool(paths: list[str] | None = None) -> CheckOutput:
        return await run(check, paths)

    async def describe_element_tool(element: str) -> ElementDescription:
        return await run(describe_element, element)

    async def list_members_tool(element: str) -> MembersOutput:
        return await run(list_members, element)

    async def apply_transformation_tool(
        operation: Operation,
        element: str,
        new_name: str | None = None,
        text: str | None = None,
        definition_name: str | None = None,
    ) -> TransformationOutput:
        return await run(apply_transformation, operation, element, new_name, text, definition_name)

    async def validate_tool(ref: str | None = None) -> ValidationOutput:
        return await run(validate, ref)

    async def list_intents_tool() -> IntentsOutput:
        return await run(list_intents)

    async def run_intent_tool(
        intent: str, ref: str, context: Context, focus: str | None = None
    ) -> RunOutput:
        request = context.request_context
        meta = None if request.meta is None else dict(request.meta)
        client = request.session.client_params
        handshake = None if client is None else client.client_info.model_dump()
        return await run(run_intent, intent, ref, focus, meta, handshake)

    # The SDK finds the context parameter by resolving annotations in this module's
    # globals, which do not hold the SDK's names.
    run_intent_tool.__annotations__["context"] = Context

    async def render_view_tool(
        view: View,
        element: str | None = None,
        horizontal: bool = False,
        show_values: bool = True,
        show_notes: bool = True,
        show_metadata: bool = True,
        show_inherited: bool = False,
    ) -> ViewOutput:
        return await run(
            render_view,
            view,
            element,
            horizontal,
            show_values,
            show_notes,
            show_metadata,
            show_inherited,
        )

    served = MCPServer(
        "weft",
        version=__version__,
        instructions=(
            "Weft's capture tools and validate over the SysML v2 sources of one project "
            "in a git checkout, and the intents the model offers on its recorded refs. "
            "Paths are relative to the checkout's top level."
        ),
    )
    reading = ToolAnnotations(read_only_hint=True)
    for name, tool, function in (
        ("check", check, check_tool),
        ("describe_element", describe_element, describe_element_tool),
        ("list_members", list_members, list_members_tool),
        ("render_view", render_view, render_view_tool),
        ("validate", validate, validate_tool),
        ("list_intents", list_intents, list_intents_tool),
        ("run_intent", run_intent, run_intent_tool),
    ):
        served.add_tool(function, name=name, description=description(tool), annotations=reading)
    # Provisional (zwelz3/weft#126): `lint` is not offered until #126 adds
    # `sysmlv2.lint` to the bindings.
    served.add_tool(
        apply_transformation_tool,
        name="apply_transformation",
        description=description(apply_transformation),
        annotations=ToolAnnotations(
            read_only_hint=False, destructive_hint=True, idempotent_hint=False
        ),
    )
    return served


def serve(project: Project) -> None:
    """Serve the tools of :func:`server` on ``project`` over standard input and output until the
    client closes the connection.

    Raises:
        ImportError: The MCP Python SDK is not installed (``mdd-weft[mcp]``).
    """
    server(project).run("stdio")
