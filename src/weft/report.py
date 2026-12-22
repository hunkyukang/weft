"""Render the traceability matrix and the gap analysis of one ref, and compare two refs.

A report reads the projection graphs of the version holon of one recorded ref
(its projection and its report graph, decision 0016) and the interior of each
source holon the model holon pairs with that ref by ``mdl:resolvedAgainst``,
and runs the SELECT queries in ``src/weft/queries/`` over the union of those
graphs (R8.1, R8.2, DN7). It reads the synchronization time of a paired issue
snapshot from that source holon's context (R5.4). It reads the interior of
each test report's source holon, which pairs with no ref, for the latest
result of each test a row lists (decision 0022). It reads no normative graph.
A report reads graphs and emits no triple. ``COLUMNS``, ``COMPONENT_COLUMNS``,
``GAP_KINDS``, ``IMPLEMENTATION_GAP_KINDS``, ``ISSUE_GAP_KINDS``, and
``TEST_GAP_KINDS`` name each column, each component column, and each gap kind,
and the header of each query file states what the query selects.

The gaps about requirements and components are computed from the rows and
the component sections, so a gap and the row or section it is about agree.

The comparison pairs the nodes of two refs in two passes. The first pass
pairs each node with the node of the other ref that has its IRI. The second
pass pairs a node that the first pass leaves unpaired with an unpaired node of
the other ref that holds the same short name, when exactly one unpaired node
of each ref holds that short name. A node neither pass pairs matches no node
of the other ref. Rows, components, and the nodes gaps name are matched by
this one pairing, so an element whose toolkit identifier changes between two
refs, as every element of a renamed source file does, is matched by its short
name, and an element whose short name changes or is removed, and whose IRI
stays the same, is matched by its IRI. A comparison states what it covers
(``COMPARISON_SCOPE``). The issue
states, and the inventory states and tags of tests, are not compared when
only one of the two refs has an issue snapshot, or a test inventory, paired
with it, and the comparison states so.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import unquote

from holonic import HolonicDataset
from rdflib import Graph, Literal, URIRef, Variable
from rdflib.term import Node

from weft.adapters import COMMIT_KIND
from weft.configuration import (
    ISSUES_ADAPTER,
    TEST_INVENTORY_ADAPTER,
    TEST_RESULTS_ADAPTER,
    RecordedRef,
)
from weft.holons import WorkingTreeConfiguration, model_holon, version_holon
from weft.markdown import (
    BLANK,
    Markup,
    cell,
    hash_code,
    joined,
    link,
    markup,
    page,
    table,
    table_row,
)
from weft.normative import escape_name
from weft.projection import prepared
from weft.vocabulary import MODEL, PROJECTION, TEST

QUERIES = Path(__file__).with_name("queries")
"""The directory of the reports' SELECT queries, one ``.rq`` file per question."""

LABELS = (
    PROJECTION.shortName,
    PROJECTION.qualifiedName,
    PROJECTION.declaredName,
    TEST.name,
)
"""The properties a node is labeled by, in order of preference; a node with none is
labeled by its IRI."""


def report_queries() -> list[Path]:
    """Return the report query files in name order."""
    return sorted(QUERIES.glob("*.rq"))


class GapKind(NamedTuple):
    """A kind of gap the gap analysis lists."""

    name: str
    """The kind's identifier."""
    title: str
    """The heading the kind is rendered under."""
    relation: str = "by"
    """The words between the subject and the element of an entry that names both."""


GAP_KINDS = (
    GapKind("unsatisfied", "Requirements with no satisfying element"),
    GapKind("unverified", "Requirements with no verification case"),
    GapKind("untested", "Requirements with the method test and no traced test"),
    GapKind("untracked", "Requirements with no issue"),
    GapKind("unconcerned-component", "Components no requirement concerns"),
    GapKind("derived-without-original", "Derivations with no original end"),
    GapKind("violated-claim", "Satisfy claims verify reports as violated"),
)
"""The gap kinds the gap analysis computes for every ref, in the order it lists them."""

NOT_BUILT = "not-built"
BUILT_UNTESTED = "built-untested"
IMPLEMENTATION_GAP_KINDS = (
    GapKind(NOT_BUILT, "Requirements not built, by constrained usage", "constrains"),
    GapKind(BUILT_UNTESTED, "Built requirements with no traced test"),
)
"""The gap kinds the gap analysis lists only for a ref whose model states an implementation
status or a constrained element of a requirement (decision 0024), in the order it lists them
after :data:`GAP_KINDS`."""

BUILT_STATUSES = frozenset({"implemented", "verified"})
"""The implementation statuses of a requirement that is built."""
NOT_BUILT_STATUSES = frozenset({"not-started", "in-progress"})
"""The implementation statuses of a requirement that is not built."""

UNSYNCHRONIZED_ISSUE = "unsynchronized-issue"
CLOSED_ISSUES = "closed-issues"
ISSUE_GAP_KINDS = (
    GapKind(
        UNSYNCHRONIZED_ISSUE,
        "Issue keys that resolve to no synchronized issue",
        "tracked by",
    ),
    GapKind(CLOSED_ISSUES, "Requirements with another gap whose every issue is closed"),
)
"""The gap kinds the gap analysis computes only for a ref paired with an issue snapshot,
in the order it lists them after :data:`GAP_KINDS`."""

UNINVENTORIED_TEST = "uninventoried-test"
TEST_GAP_KINDS = (
    GapKind(
        UNINVENTORIED_TEST,
        "Test keys that resolve to no inventoried test",
        "validated by",
    ),
)
"""The gap kinds the gap analysis computes only for a ref paired with a test inventory,
in the order it lists them after :data:`ISSUE_GAP_KINDS`."""

EVERY_GAP_KIND = (*GAP_KINDS, *IMPLEMENTATION_GAP_KINDS, *ISSUE_GAP_KINDS, *TEST_GAP_KINDS)

INVENTORIED = "inventoried"
NOT_INVENTORIED = "not inventoried"
"""The state of a test a ``validatedBy`` key names that a ref's test inventories do not hold."""
NO_RESULT = "no result"
"""The state of a linked test that no test report holds a result of."""

SHORT_HASH = 7
"""The fewest characters of a commit's identifier a result's commit is labeled by."""
HASH = re.compile(rf"[0-9a-f]{{{SHORT_HASH},}}")

NOT_SYNCHRONIZED = "not synchronized"
"""The state of a linked issue that a ref's issue snapshots do not hold."""

NOT_COMPUTED = (
    "Issue keys in the model that resolve to no synchronized issue are not listed, "
    "because no source holon holds synchronized issues (R5.4)."
)
"""What a report says of the gap kind of R8.2 it does not compute for a ref paired with
no issue snapshot."""


class Labeled(NamedTuple):
    """A node of the graph and the text it is rendered as."""

    iri: str
    """The node's IRI."""
    label: str
    """The node's label (``LABELS``)."""


class Claim(NamedTuple):
    """An element that satisfies a requirement, and the claim's verdict."""

    element: Labeled
    """The satisfying element."""
    verdict: str | None
    """``proj:verdict`` of the claim, or ``None`` when the claim has none."""
    through: Labeled | None = None
    """The requirement the claim names when the row's requirement is one of its
    subrequirements or framed concerns, and ``None`` when the claim names the
    row's requirement."""


class Result(NamedTuple):
    """A latest result of a test."""

    outcome: str
    """``tst:outcome`` of the result."""
    commit: str
    """The IRI of the commit its run tested (``tst:ranAt``)."""


def result_text(result: Result) -> str:
    """Return the text a result is rendered as: ``{outcome} at {commit}``."""
    return f"{result.outcome} at {result.commit}"


class Link(NamedTuple):
    """An issue, commit, or test a requirement links to."""

    target: Labeled
    """The issue, commit, or test, labeled by its name in a source holon, then by
    its trace key (:func:`trace_key`)."""
    basis: str
    """``trackedBy``, ``implementedBy``, or ``validatedBy`` for a trace link of the
    model, or ``tag`` for a test a test inventory tags with the requirement."""
    state: str | None = None
    """An issue's state in the ref's issue snapshot: ``open`` or ``closed``, or ``not
    synchronized`` for an issue the snapshot does not hold. A
    test's state, its parts separated by ``, ``: ``inventoried`` or ``not inventoried``
    for a test a ``validatedBy`` key names on a ref paired with a test inventory, and
    then, when the model has a test report, each latest result of the test as
    ``{outcome} at {commit}``, or ``no result``. ``None`` for a commit, and for an
    issue or a test with no such part."""
    parts: tuple[str | Result, ...] = ()
    """A test's state as its parts, in order, each result as a :class:`Result`; empty for
    an issue, a commit, and a test with no state. :func:`as_data` does not write it."""
    state_reason: str | None = None
    """The state reason the snapshot gives an issue, such as ``completed``, ``not_planned``,
    or ``reopened``; ``None`` when it gives none, and for a commit or a test."""


class Entry(NamedTuple):
    """A dictionary entry an element defines."""

    entry: Labeled
    """The entry, labeled by its ``dict:name``."""
    kind: str
    """``command``, ``event``, or ``telemetry``."""


class Row(NamedTuple):
    """One row of the traceability matrix, each column sorted (:func:`sort_key`)."""

    requirement: Labeled
    """The requirement, labeled by its short name, then its qualified name, then
    its declared name."""
    name: str | None
    """The requirement's declared name."""
    text: tuple[str, ...]
    """The requirement's documentation text, each with its whitespace collapsed."""
    methods: tuple[str, ...]
    """The verification methods the model states for it (``verification-methods.rq``)."""
    parents: tuple[Labeled, ...]
    """The requirements, concerns, and definitions of either that own it."""
    derived: tuple[Labeled, ...]
    """The requirements derived from it."""
    satisfied_by: tuple[Claim, ...]
    """The elements that satisfy it or a requirement it is a subrequirement or a
    framed concern of, at any depth, with each claim's verdict."""
    verification_cases: tuple[Labeled, ...]
    """The verification cases that verify it, and the verification case usages typed by them."""
    issues: tuple[Link, ...]
    """The issues that track it."""
    commits: tuple[Link, ...]
    """The commits that implement it."""
    tests: tuple[Link, ...]
    """The tests that validate it or are tagged with it."""
    status: tuple[str, ...] = ()
    """The implementation statuses the model states for it (``implementation-statuses.rq``):
    ``not-started``, ``in-progress``, ``implemented``, or ``verified``."""
    constrains: tuple[Labeled, ...] = ()
    """The elements it constrains (``constrained-elements.rq``)."""


COLUMNS: Mapping[str, str] = {
    "name": "Name",
    "text": "Text",
    "methods": "Method",
    "status": "Status",
    "constrains": "Constrains",
    "parents": "Parent",
    "derived": "Derived",
    "satisfied_by": "Satisfied by (verdict)",
    "verification_cases": "Verification cases",
    "issues": "Issues",
    "commits": "Commits",
    "tests": "Tests",
}
"""The heading of each column of a row after the requirement, in rendering order."""

OPTIONAL_COLUMNS = ("name", "status", "constrains")
"""The columns the Markdown matrix leaves out when no row has a value in them."""

UNDECIDED = "undecided"
"""The ``proj:verdict`` of a satisfy claim sysml-toolkit's ``verify`` does not decide."""

ALL_UNDECIDED = f"The verdict of every satisfy claim is `{UNDECIDED}`."
"""The sentence a rendered matrix states the verdicts by when every claim is undecided."""

LINK_COLUMNS = ("issues", "commits", "tests")
"""The columns of a row that hold :class:`Link` values."""


class Component(NamedTuple):
    """A component section: an element stereotyped as a component or named by a satisfy claim."""

    component: Labeled
    """The element."""
    requirements: tuple[Labeled, ...]
    """The requirements its satisfy claims name."""
    dictionary: tuple[Entry, ...]
    """The entries of the paired dictionaries that it defines by ``dict:definedBy``."""
    constrained_by: tuple[Labeled, ...] = ()
    """The requirements that constrain it (``constrained-elements.rq``)."""


COMPONENT_COLUMNS: Mapping[str, str] = {
    "requirements": "Satisfies",
    "constrained_by": "Constrained by",
    "dictionary": "Dictionary rows",
}
"""The heading of each column of a component after the component, in rendering order."""

OPTIONAL_COMPONENT_COLUMNS = ("constrained_by", "dictionary")
"""The component columns the Markdown rendering leaves out when no component has a value in
them."""

OMITTED_WHEN_EMPTY: Mapping[type, tuple[str, ...]] = {
    Row: ("status", "constrains"),
    Component: ("constrained_by",),
}
"""The fields :func:`as_data` does not write when they hold no value, by the type that has them."""


class Gap(NamedTuple):
    """One entry of the gap analysis."""

    kind: str
    """The name of its ``GapKind``."""
    subject: Labeled
    """The requirement or component the entry is about, or the element whose trace
    metadata holds an unsynchronized issue key or a test key no inventory holds."""
    element: Labeled | None = None
    """The satisfying element of a violated claim, an element a requirement that is not
    built constrains, the issue of an unsynchronized issue key, the test of a test key no
    inventory holds, and ``None`` for every other entry."""


class Analysis(NamedTuple):
    """The traceability matrix, the component sections, and the gap analysis of a graph."""

    rows: tuple[Row, ...]
    """One row per requirement, by label in :func:`natural` order."""
    components: tuple[Component, ...]
    """One section per component, by label in :func:`natural` order."""
    gaps: tuple[Gap, ...]
    """The gaps, by kind in ``EVERY_GAP_KIND`` order, and then by label in
    :func:`natural` order."""


class Synchronization(NamedTuple):
    """An issue snapshot a report reads, and the time its state was read from the issue system."""

    source: str
    """The name of the snapshot's source holon."""
    time: str
    """``mdl:synchronizedAt`` of the source holon, in UTC (``2026-12-13T08:30:00Z``)."""


class Report(NamedTuple):
    """The traceability matrix, the component sections, and the gap analysis of one ref."""

    ref: str
    """The ref's full name."""
    commit: str
    """The commit the ref resolved to."""
    sources: tuple[str, ...]
    """The names of the source holons read with the ref."""
    rows: tuple[Row, ...]
    """As in ``Analysis``."""
    components: tuple[Component, ...]
    """As in ``Analysis``."""
    gaps: tuple[Gap, ...]
    """As in ``Analysis``."""
    synchronized: tuple[Synchronization, ...] = ()
    """The issue snapshots paired with the ref, by source name; empty when none is."""
    configuration_commit: str | None = None
    """The commit whose ``weft.toml`` the ref was derived with, or ``None`` when its
    commit holds none."""
    working_tree: WorkingTreeConfiguration | None = None
    """The working tree's ``weft.toml``, when the ref's configuration or its ``[model]``
    settings were read from it, as the version holon's context records it."""
    inventories: tuple[str, ...] = ()
    """The names of the test inventory source holons paired with the ref, sorted."""
    results: tuple[str, ...] = ()
    """The names of the test report source holons of the model, sorted."""
    short_names: tuple[tuple[str, str], ...] = ()
    """Each node of the ref's graphs with a ``proj:shortName``, as its IRI and that short
    name, sorted. :func:`as_data` does not write it."""


class Change(NamedTuple):
    """How one column of a row or a component differs between two refs."""

    column: str
    """The column's key in ``COLUMNS`` or ``COMPONENT_COLUMNS``."""
    added: tuple[str, ...]
    """The rendered values only the second ref has."""
    removed: tuple[str, ...]
    """The rendered values only the first ref has."""


class Changed(NamedTuple):
    """A requirement or a component both refs have, and how it differs."""

    subject: Labeled
    """The requirement or the component."""
    changes: tuple[Change, ...]
    """One change per column that differs, in column order."""


COMPARISON_SCOPE = (
    "The comparison covers requirements, components, and gaps. It does not cover other "
    "architecture elements, such as ports, interfaces, and connections."
)
"""The sentence that states what a comparison covers, in its Markdown and its JSON."""

TAG = "tag"
"""The basis of a test link that a test inventory tags with the requirement."""


class Incomparable(NamedTuple):
    """Evidence a comparison does not compare, because one of its two refs has no source of it."""

    column: str
    """``issues`` for the issue states an issue snapshot gives, and ``tests`` for the
    inventory state and the tags a test inventory gives."""
    ref: str
    """The full name of the ref no such source holon is paired with."""
    gaps: tuple[str, ...]
    """The gap kinds the comparison does not compare, by name, in ``EVERY_GAP_KIND`` order."""


INCOMPARABLE_GAPS: Mapping[str, tuple[str, ...]] = {
    "issues": tuple(kind.name for kind in ISSUE_GAP_KINDS),
    "tests": ("untested", BUILT_UNTESTED, *(kind.name for kind in TEST_GAP_KINDS), CLOSED_ISSUES),
}
"""The gap kinds a comparison does not compare when one ref has no source of a column's
evidence, by the column: each kind computed from that evidence, and ``closed-issues``,
which is computed from every other gap."""


class Comparison(NamedTuple):
    """What differs between the reports of two refs."""

    base: Report
    """The report compared from."""
    other: Report
    """The report compared to."""
    added: tuple[Row, ...]
    """The rows of requirements only ``other`` has."""
    removed: tuple[Row, ...]
    """The rows of requirements only ``base`` has."""
    changed: tuple[Changed, ...]
    """The requirements whose rows differ."""
    added_components: tuple[Component, ...]
    """The components only ``other`` has."""
    removed_components: tuple[Component, ...]
    """The components only ``base`` has."""
    changed_components: tuple[Changed, ...]
    """The components whose sections differ."""
    opened: tuple[Gap, ...]
    """The gaps only ``other`` has."""
    closed: tuple[Gap, ...]
    """The gaps only ``base`` has."""
    incomparable: tuple[Incomparable, ...] = ()
    """The evidence not compared, in the order ``issues``, ``tests``."""
    scope: str = COMPARISON_SCOPE
    """What the comparison covers."""


def select(graph: Graph, query: str) -> list[dict[str, Node]]:
    """Return the solutions of the query file ``query`` of ``QUERIES`` over ``graph``.

    Each solution maps a bound variable's name to its value; an unbound
    variable has no key. Not safe to call from more than one thread at a time,
    because the parsed queries are shared within the process.
    """
    return [
        {str(name): value for name, value in solution.items() if isinstance(name, Variable)}
        for solution in graph.query(prepared(QUERIES / query)).bindings
    ]


def pairs(graph: Graph, query: str, first: str, second: str) -> dict[str, set[Node]]:
    """Return the nodes ``query`` binds to ``second``, by the IRI it binds to ``first``."""
    found: dict[str, set[Node]] = defaultdict(set)
    for solution in select(graph, query):
        found[str(solution[first])].add(solution[second])
    return found


def label(graph: Graph, node: Node) -> Labeled:
    """Return ``node`` with its label in ``graph``."""
    for predicate in LABELS:
        value = graph.value(node, predicate)
        if value is not None:
            return Labeled(str(node), str(value))
    return Labeled(str(node), str(node))


def trace_key(iri: str, key_bases: Mapping[str, str]) -> str | None:
    """Return the trace key ``kind:identifier`` that resolves to ``iri``.

    Args:
        iri: An IRI.
        key_bases: The base of each key kind, keyed by the kind's name
            (``weft.configuration.Configuration.key_bases``).

    Returns:
        The key ``weft.normative.resolve_key`` resolves to ``iri``, of the kind
        with the longest base when several kinds have one, or ``None`` when no
        kind has one.
    """
    for kind, base in sorted(key_bases.items(), key=lambda item: (-len(item[1]), item[0])):
        if iri.startswith(base):
            identifier = unquote(iri[len(base) :])
            if identifier and base + escape_name(identifier) == iri:
                return f"{kind}:{identifier}"
    return None


def link_target(graph: Graph, node: Node, key_bases: Mapping[str, str]) -> Labeled:
    """Return ``node`` with its label in ``graph``, or with its trace key when it has no label."""
    labeled = label(graph, node)
    if labeled.label != labeled.iri:
        return labeled
    return Labeled(labeled.iri, trace_key(labeled.iri, key_bases) or labeled.iri)


def text(value: Node | None) -> str | None:
    """Return a bound literal's lexical form, or ``None`` for an unbound variable."""
    return None if value is None else str(value)


def iris(value: Any) -> Iterable[str]:
    """Yield the IRIs of the nodes ``value`` names, in field order."""
    if isinstance(value, Labeled):
        yield value.iri
    elif isinstance(value, tuple):
        for item in value:
            yield from iris(item)


def gap_text(gap: Gap) -> str:
    """Return the text a gap is rendered as."""
    if gap.element is None:
        return gap.subject.label
    relation = next(kind.relation for kind in EVERY_GAP_KIND if kind.name == gap.kind)
    return f"{gap.subject.label} {relation} {gap.element.label}"


def link_basis(value: Link) -> str:
    """Return the text of a link's basis and then its state, with an issue's state reason
    after its state (``trackedBy, closed: completed``).
    """
    if value.state is None:
        return value.basis
    reason = "" if value.state_reason is None else f": {value.state_reason}"
    return f"{value.basis}, {value.state}{reason}"


def cell_value(value: Any) -> str:
    """Return the text one value of a row's or a component's column is rendered as."""
    if isinstance(value, Labeled):
        return value.label
    if isinstance(value, Claim):
        verdict = value.verdict or "no verdict"
        if value.through is None:
            return f"{value.element.label} ({verdict})"
        return f"{value.element.label} ({verdict}, through {value.through.label})"
    if isinstance(value, Link):
        return f"{value.target.label} ({link_basis(value)})"
    if isinstance(value, Entry):
        return f"{value.entry.label} ({value.kind})"
    if isinstance(value, Gap):
        return gap_text(value)
    return str(value)


DIGITS = re.compile(r"(\d+)")


def magnitude(digits: str) -> tuple[int, str]:
    """Return a key that orders runs of decimal digits by the numbers they write."""
    significant = "".join(str(unicodedata.digit(digit)) for digit in digits).lstrip("0")
    return len(significant), significant


def natural(text: str) -> tuple[tuple[int, str] | str, ...]:
    """Return a key that orders ``text`` with each run of digits compared as a number.

    ``R9.2`` precedes ``R9.10``, and ``R2.1`` precedes ``R10.1``.
    """
    return tuple(
        magnitude(part) if index % 2 else part for index, part in enumerate(DIGITS.split(text))
    )


def sort_key(value: Any) -> tuple[Any, ...]:
    """Return the key values are sorted by: their rendered text in :func:`natural`
    order, then that text, then their IRIs.
    """
    rendered = cell_value(value)
    return (natural(rendered), rendered, *iris(value))


def ordered(values: Iterable[Any]) -> tuple[Any, ...]:
    """Return ``values`` sorted by :func:`sort_key`."""
    return tuple(sorted(values, key=sort_key))


def coverers(graph: Graph, owners: Mapping[str, set[Node]]) -> dict[str, set[Node]]:
    """Return, by requirement IRI, the requirements whose satisfy claims cover it.

    Args:
        graph: As for :func:`analyze`.
        owners: The owners of each requirement, by its IRI.

    Returns:
        For each requirement, the requirements that own it and the
        requirements that frame it, when it is a concern.
    """
    covering: dict[str, set[Node]] = defaultdict(set)
    for iri, found in owners.items():
        covering[iri].update(found)
    for owner, concerns in pairs(graph, "framed-concerns.rq", "requirement", "concern").items():
        for concern in concerns:
            covering[str(concern)].add(URIRef(owner))
    return covering


def ancestors(covering: Mapping[str, set[Node]], iri: str) -> set[Node]:
    """Return the requirements that cover ``iri``, directly or through others."""
    found: set[Node] = set()
    pending = list(covering.get(iri, ()))
    while pending:
        node = pending.pop()
        if node not in found and str(node) != iri:
            found.add(node)
            pending.extend(covering.get(str(node), ()))
    return found


def issue_states(graph: Graph) -> dict[str, tuple[str, str | None]]:
    """Return the state of each issue of ``graph``'s issue snapshots, by its IRI.

    A state is ``open`` or ``closed``, with the state reason, or ``None`` when
    the snapshot gives none.
    """
    return {
        str(solution["issue"]): (str(solution["state"]), text(solution.get("reason")) or None)
        for solution in select(graph, "issue-states.rq")
    }


def latest_results(results: Graph) -> dict[str, tuple[Result, ...]]:
    """Return each latest result of each test of ``results``, by the test's IRI, sorted
    by :func:`result_text`.

    A result is a latest result of its test unless another result of the test
    has a later ``tst:startedAt``, so a result without a start time is always
    one (decision 0022).
    """
    found: dict[str, list[tuple[datetime | None, Result]]] = defaultdict(list)
    for solution in select(results, "test-results.rq"):
        started = solution.get("started")
        moment = started.toPython() if isinstance(started, Literal) else None
        timed = isinstance(moment, datetime) and moment.tzinfo is not None
        found[str(solution["test"])].append(
            (moment if timed else None, Result(str(solution["outcome"]), str(solution["commit"])))
        )
    latest = {}
    for test, runs in found.items():
        newest = max((moment for moment, _ in runs if moment is not None), default=None)
        latest[test] = tuple(
            sorted(
                {result for moment, result in runs if moment is None or moment == newest},
                key=result_text,
            )
        )
    return latest


def analyze(
    graph: Graph,
    key_bases: Mapping[str, str] | None = None,
    issues_synchronized: bool = False,
    tests_inventoried: bool = False,
    results: Graph | None = None,
) -> Analysis:
    """Return the traceability matrix (R8.1), the component sections, and the gap
    analysis (R8.2) of the union of a ref's graphs.

    Args:
        graph: A projection, its report graph, and the interiors of the source
            holons paired with it, in one graph.
        key_bases: The base of each key kind, by which an issue, commit, or
            test with no label is labeled by its trace key; with none, it is
            labeled by its IRI.
        issues_synchronized: Whether ``graph`` holds an issue snapshot, which
            can hold no issue. With one, each linked issue carries its state
            and the gaps of ``ISSUE_GAP_KINDS`` are computed.
        tests_inventoried: Whether ``graph`` holds a test inventory. With one,
            each test a ``validatedBy`` key names carries whether the
            inventory holds it, and the gaps of ``TEST_GAP_KINDS`` are computed.
        results: The interiors of the model's test report source holons, in
            one graph, or ``None`` when the model has none. With one, each
            linked test carries its latest results.
    """
    requirements: dict[str, Labeled] = {}
    names: dict[str, str | None] = {}
    columns: dict[str, dict[str, set[Any]]] = defaultdict(lambda: defaultdict(set))
    for solution in select(graph, "requirements.rq"):
        iri = str(solution["requirement"])
        requirements[iri] = label(graph, solution["requirement"])
        names[iri] = text(solution.get("name"))
        if "text" in solution:
            columns[iri]["text"].add(" ".join(str(solution["text"]).split()))
    for iri, methods in pairs(graph, "verification-methods.rq", "requirement", "method").items():
        columns[iri]["methods"].update(str(method) for method in methods)
    for iri, statuses in pairs(
        graph, "implementation-statuses.rq", "requirement", "status"
    ).items():
        columns[iri]["status"].update(str(status) for status in statuses)
    constrained = pairs(graph, "constrained-elements.rq", "requirement", "element")
    for iri, elements in constrained.items():
        columns[iri]["constrains"].update(label(graph, element) for element in elements)
    owners = pairs(graph, "requirement-owners.rq", "requirement", "owner")
    for iri, found_owners in owners.items():
        columns[iri]["parents"].update(label(graph, owner) for owner in found_owners)
    for iri, derived in pairs(graph, "derivations.rq", "requirement", "derived").items():
        columns[iri]["derived"].update(label(graph, node) for node in derived)
    claims: dict[str, set[tuple[Node, str | None]]] = defaultdict(set)
    for solution in select(graph, "satisfy-claims.rq"):
        claims[str(solution["requirement"])].add(
            (solution["element"], text(solution.get("verdict")))
        )
    covering = coverers(graph, owners)
    for iri in requirements:
        satisfied = columns[iri]["satisfied_by"]
        for element, verdict in claims.get(iri, ()):
            satisfied.add(Claim(label(graph, element), verdict))
        for ancestor in ancestors(covering, iri):
            through = label(graph, ancestor)
            for element, verdict in claims.get(str(ancestor), ()):
                satisfied.add(Claim(label(graph, element), verdict, through))
    for solution in select(graph, "verifications.rq"):
        cases = columns[str(solution["requirement"])]["verification_cases"]
        cases.add(label(graph, solution["verificationCase"]))
        if "usage" in solution:
            cases.add(label(graph, solution["usage"]))
    states = issue_states(graph) if issues_synchronized else None
    unsynchronized: set[tuple[Node, Node]] = set()
    inventoried = (
        {str(solution["test"]) for solution in select(graph, "inventoried-tests.rq")}
        if tests_inventoried
        else None
    )
    latest = None if results is None else latest_results(results)
    uninventoried: set[tuple[Node, Node]] = set()
    for solution in select(graph, "requirement-links.rq"):
        target, column, basis = solution["target"], str(solution["column"]), str(solution["basis"])
        state = reason = None
        parts: list[str | Result] = []
        if states is not None and column == "issues":
            state, reason = states.get(str(target), (NOT_SYNCHRONIZED, None))
            if str(target) not in states:
                unsynchronized.add((solution["requirement"], target))
        if column == "tests":
            if inventoried is not None and basis == "validatedBy":
                parts.append(INVENTORIED if str(target) in inventoried else NOT_INVENTORIED)
                if str(target) not in inventoried:
                    uninventoried.add((solution["requirement"], target))
            if latest is not None:
                parts += latest.get(str(target), (NO_RESULT,))
            rendered = (part if isinstance(part, str) else result_text(part) for part in parts)
            state = ", ".join(rendered) or None
        link = Link(link_target(graph, target, key_bases or {}), basis, state, tuple(parts), reason)
        columns[str(solution["requirement"])][column].add(link)
    rows = tuple(
        sorted(
            (
                Row(
                    requirement,
                    names[iri],
                    **{column: ordered(columns[iri][column]) for column in list(COLUMNS)[1:]},
                )
                for iri, requirement in requirements.items()
            ),
            key=lambda row: sort_key(row.requirement),
        )
    )
    stereotyped = {str(solution["component"]) for solution in select(graph, "components.rq")}
    satisfies: dict[str, set[Labeled]] = defaultdict(set)
    for requirement, claimed in claims.items():
        for element, _ in claimed:
            satisfies[str(element)].add(label(graph, URIRef(requirement)))
    constrainers: dict[str, set[Labeled]] = defaultdict(set)
    for requirement, elements in constrained.items():
        if requirement in requirements:
            for element in elements:
                constrainers[str(element)].add(requirements[requirement])
    entries: dict[str, set[Entry]] = defaultdict(set)
    for solution in select(graph, "dictionary-entries.rq"):
        entry = Entry(Labeled(str(solution["entry"]), str(solution["name"])), str(solution["kind"]))
        entries[str(solution["element"])].add(entry)
    components = tuple(
        sorted(
            (
                Component(
                    label(graph, URIRef(iri)),
                    ordered(satisfies.get(iri, ())),
                    ordered(entries.get(iri, ())),
                    ordered(constrainers.get(iri, ())),
                )
                for iri in stereotyped | set(satisfies) | set(constrainers)
            ),
            key=lambda component: sort_key(component.component),
        )
    )
    by_kind: dict[str, set[Gap]] = defaultdict(set)
    for row in rows:
        built = bool(BUILT_STATUSES.intersection(row.status))
        not_built = bool(NOT_BUILT_STATUSES.intersection(row.status)) and not built
        for kind, missing in (
            ("unsatisfied", not row.satisfied_by and not not_built),
            ("unverified", not row.verification_cases),
            ("untested", "test" in row.methods and not row.tests),
            ("untracked", not row.issues),
            (BUILT_UNTESTED, built and not row.tests),
        ):
            if missing:
                by_kind[kind].add(Gap(kind, row.requirement))
        if not_built:
            by_kind[NOT_BUILT].update(
                Gap(NOT_BUILT, row.requirement, element) for element in row.constrains
            )
            if not row.constrains:
                by_kind[NOT_BUILT].add(Gap(NOT_BUILT, row.requirement))
    for component in components:
        concerned = component.requirements or component.constrained_by
        if component.component.iri in stereotyped and not concerned:
            by_kind["unconcerned-component"].add(Gap("unconcerned-component", component.component))
    for solution in select(graph, "derivations-without-original.rq"):
        iri = str(solution["requirement"])
        if iri in requirements:
            by_kind["derived-without-original"].add(
                Gap("derived-without-original", requirements[iri])
            )
    for requirement, claimed in claims.items():
        for element, verdict in claimed:
            if verdict == "violated":
                by_kind["violated-claim"].add(
                    Gap(
                        "violated-claim",
                        label(graph, URIRef(requirement)),
                        label(graph, element),
                    )
                )
    if states is not None:
        with_gap = {gap.subject.iri for found in by_kind.values() for gap in found}
        for row in rows:
            closed = all(link.state == "closed" for link in row.issues)
            if row.issues and closed and row.requirement.iri in with_gap:
                by_kind[CLOSED_ISSUES].add(Gap(CLOSED_ISSUES, row.requirement))
        for element, issue in unsynchronized:
            by_kind[UNSYNCHRONIZED_ISSUE].add(
                Gap(
                    UNSYNCHRONIZED_ISSUE,
                    label(graph, element),
                    link_target(graph, issue, key_bases or {}),
                )
            )
    for element, test in uninventoried:
        by_kind[UNINVENTORIED_TEST].add(
            Gap(
                UNINVENTORIED_TEST,
                label(graph, element),
                link_target(graph, test, key_bases or {}),
            )
        )
    gaps = tuple(gap for kind in EVERY_GAP_KIND for gap in ordered(by_kind[kind.name]))
    return Analysis(rows, components, gaps)


def model_description(dataset: HolonicDataset, base: str) -> Graph:
    """Return the interior of the model holon of the project with base ``base``.

    Raises:
        ValueError: The dataset holds no model holon for ``base``.
    """
    model = dataset.get_holon(model_holon(base))
    if model is None:
        raise ValueError(f"the dataset holds no model holon for the base {base}")
    description = Graph()
    for graph_iri in model.interior_graphs:
        description += dataset.backend.get_graph(graph_iri)
    return description


def utc_time(value: Node) -> str:
    """Return a node as text, a literal time with a zone as ``2026-12-13T08:30:00Z`` in UTC."""
    moment = value.toPython() if isinstance(value, Literal) else None
    if isinstance(moment, datetime) and moment.tzinfo is not None:
        return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(value)


def synchronizations(
    dataset: HolonicDataset, base: str, ref: RecordedRef
) -> tuple[Synchronization, ...]:
    """Return the issue snapshots the model holon pairs with ``ref``, by source name.

    The arguments are those of :func:`ref_graph`.

    Raises:
        ValueError: The dataset holds no model holon for ``base``, or the
            context of a paired issue snapshot's source holon gives no
            ``mdl:synchronizedAt``.
    """
    description = model_description(dataset, base)
    found = []
    for source in description.subjects(MODEL.resolvedAgainst, URIRef(version_holon(base, ref))):
        if description.value(source, MODEL.adapter) != Literal(ISSUES_ADAPTER):
            continue
        info = dataset.get_holon(str(source))
        time = None
        for graph_iri in () if info is None else info.context_graphs:
            time = time or dataset.backend.get_graph(graph_iri).value(source, MODEL.synchronizedAt)
        if info is None or time is None:
            raise ValueError(f"the issue source holon {source} states no synchronization time")
        found.append(Synchronization(info.label or info.iri, utc_time(time)))
    return tuple(sorted(found))


def source_names(dataset: HolonicDataset, sources: Iterable[Node | str]) -> tuple[str, ...]:
    """Return the labels of the source holons ``sources``, sorted."""
    names = []
    for source in sources:
        info = dataset.get_holon(str(source))
        names.append(str(source) if info is None else info.label or info.iri)
    return tuple(sorted(names))


def inventories(dataset: HolonicDataset, base: str, ref: RecordedRef) -> tuple[str, ...]:
    """Return the names of the test inventory source holons the model holon pairs with ``ref``.

    The arguments are those of :func:`ref_graph`.

    Raises:
        ValueError: The dataset holds no model holon for ``base``.
    """
    description = model_description(dataset, base)
    version = URIRef(version_holon(base, ref))
    return source_names(
        dataset,
        (
            source
            for source in description.subjects(MODEL.resolvedAgainst, version)
            if description.value(source, MODEL.adapter) == Literal(TEST_INVENTORY_ADAPTER)
        ),
    )


def result_graph(dataset: HolonicDataset, base: str) -> tuple[Graph | None, tuple[str, ...]]:
    """Return the interiors of the model's test report source holons, in one graph.

    Args:
        dataset: Holons that ``weft.holons.build_holons`` built.
        base: The project's base.

    Returns:
        The graph, or ``None`` when the model holon describes no test report,
        and the source holons' labels, sorted.

    Raises:
        ValueError: The dataset holds no model holon for ``base``.
    """
    description = model_description(dataset, base)
    sources = sorted(
        str(source) for source in description.subjects(MODEL.adapter, Literal(TEST_RESULTS_ADAPTER))
    )
    if not sources:
        return None, ()
    graph = Graph()
    for source in sources:
        info = dataset.get_holon(source)
        for graph_iri in () if info is None else info.interior_graphs:
            graph += dataset.backend.get_graph(graph_iri)
    return graph, source_names(dataset, sources)


def ref_graph(dataset: HolonicDataset, base: str, ref: RecordedRef) -> tuple[Graph, str, list[str]]:
    """Return the graphs a report on ``ref`` reads, in one graph.

    Args:
        dataset: Holons that ``weft.holons.build_holons`` built.
        base: The project's base.
        ref: A ref the model holon records.

    Returns:
        The union of the version holon's projection graphs (its projection and
        its report graph) and of the interior of each source holon paired with
        it by ``mdl:resolvedAgainst``;
        the commit the ref resolved to; and the source holons' labels, sorted.

    Raises:
        ValueError: The dataset holds no model holon for ``base``, or the
            model holon records no version holon for ``ref``.
    """
    description = model_description(dataset, base)
    version = URIRef(version_holon(base, ref))
    commit = description.value(version, MODEL.commit)
    holon = dataset.get_holon(str(version))
    recorded = (URIRef(model_holon(base)), MODEL.recordedRef, version) in description
    if not recorded or holon is None:
        raise ValueError(f"the model holon records no version holon for {ref.full_name}")
    graph = Graph()
    for graph_iri in holon.projection_graphs:
        graph += dataset.backend.get_graph(graph_iri)
    names = []
    for source in sorted(
        str(node) for node in description.subjects(MODEL.resolvedAgainst, version)
    ):
        info = dataset.get_holon(source)
        if info is None:
            raise ValueError(f"the source holon {source} paired with {ref.full_name} is no holon")
        names.append(info.label or info.iri)
        for graph_iri in info.interior_graphs:
            graph += dataset.backend.get_graph(graph_iri)
    return graph, "" if commit is None else str(commit), sorted(names)


def configuration_origin(
    dataset: HolonicDataset, base: str, ref: RecordedRef
) -> tuple[str | None, WorkingTreeConfiguration | None]:
    """Return where the context of the version holon of ``ref`` says its configuration came from.

    Returns:
        The value of ``mdl:configurationCommit``, or ``None`` when the context
        holds none; and the working tree's ``weft.toml`` as the context
        records it, or ``None`` when the context does not record
        ``mdl:configuredFromWorkingTree``.

    Raises:
        ValueError: The dataset holds no version holon for ``ref``.
    """
    version = URIRef(version_holon(base, ref))
    holon = dataset.get_holon(str(version))
    if holon is None:
        raise ValueError(f"the dataset holds no version holon for {ref.full_name}")
    context = Graph()
    for graph_iri in holon.context_graphs:
        context += dataset.backend.get_graph(graph_iri)
    commit = context.value(version, MODEL.configurationCommit)
    blob = context.value(version, MODEL.configurationBlob)
    if blob is None:
        return None if commit is None else str(commit), None
    head = context.value(version, MODEL.workingTreeHead)
    same = (version, MODEL.configurationDiffersFromHead, Literal(False)) in context
    working_tree = WorkingTreeConfiguration(
        str(blob), None if head is None else str(head), not same
    )
    return None if commit is None else str(commit), working_tree


def report(
    dataset: HolonicDataset,
    base: str,
    ref: RecordedRef,
    key_bases: Mapping[str, str] | None = None,
) -> Report:
    """Return the traceability matrix, the component sections, and the gap analysis of ``ref``.

    ``key_bases`` is that of :func:`analyze`. The other arguments and the
    errors are those of :func:`ref_graph`.
    """
    graph, commit, sources = ref_graph(dataset, base, ref)
    short_names = tuple(
        sorted(
            (str(node), str(short_name))
            for node, short_name in graph.subject_objects(PROJECTION.shortName)
        )
    )
    synchronized = synchronizations(dataset, base, ref)
    inventoried = inventories(dataset, base, ref)
    results, reports = result_graph(dataset, base)
    return Report(
        ref.full_name,
        commit,
        tuple(sources),
        *analyze(graph, key_bases, bool(synchronized), bool(inventoried), results),
        synchronized,
        *configuration_origin(dataset, base, ref),
        inventoried,
        reports,
        short_names,
    )


def cells(row: Row) -> dict[str, tuple[str, ...]]:
    """Return each column of ``row`` after the requirement as its rendered values."""
    values: dict[str, tuple[str, ...]] = {"name": () if row.name is None else (row.name,)}
    for column in list(COLUMNS)[1:]:
        values[column] = tuple(cell_value(value) for value in getattr(row, column))
    return values


def component_cells(component: Component) -> dict[str, tuple[str, ...]]:
    """Return each column of ``component`` after the component as its rendered values."""
    return {
        column: tuple(cell_value(value) for value in getattr(component, column))
        for column in COMPONENT_COLUMNS
    }


def changes(
    old: Mapping[str, tuple[str, ...]], new: Mapping[str, tuple[str, ...]]
) -> tuple[Change, ...]:
    """Return one change per column whose rendered values differ, in column order."""
    return tuple(
        Change(
            column,
            tuple(value for value in new[column] if value not in old[column]),
            tuple(value for value in old[column] if value not in new[column]),
        )
        for column in new
        if old[column] != new[column]
    )


def differences(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    subject: Callable[[Any], Labeled],
    rendered: Callable[[Any], dict[str, tuple[str, ...]]],
) -> tuple[tuple[Any, ...], tuple[Any, ...], tuple[Changed, ...]]:
    """Return the items only ``after`` has, those only ``before`` has, and how shared ones differ.

    Items are matched by the key of each mapping.
    """
    changed = []
    for key, item in after.items():
        if key in before:
            found = changes(rendered(before[key]), rendered(item))
            if found:
                changed.append(Changed(subject(item), found))
    return (
        tuple(item for key, item in after.items() if key not in before),
        tuple(item for key, item in before.items() if key not in after),
        tuple(changed),
    )


def nodes(report: Report) -> set[str]:
    """Return the IRIs of the nodes of ``report``: each node with a short name, the
    requirement of each row, each component, and each node a gap names.
    """
    return (
        {iri for iri, _ in report.short_names}
        | {row.requirement.iri for row in report.rows}
        | {component.component.iri for component in report.components}
        | {gap.subject.iri for gap in report.gaps}
        | {gap.element.iri for gap in report.gaps if gap.element is not None}
    )


def unpaired(report: Report, other: set[str]) -> dict[str, list[str]]:
    """Return the IRIs of the nodes of ``report`` that hold a short name and are not in
    ``other``, by short name.
    """
    found: dict[str, list[str]] = defaultdict(list)
    for iri, name in report.short_names:
        if iri not in other:
            found[name].append(iri)
    return found


def pairing(base: Report, other: Report) -> Callable[[str], str]:
    """Return the function that gives the IRI of a node of ``other`` as the IRI of the node
    of ``base`` it is paired with, and as itself when it is paired with none.

    A node of ``other`` is paired with the node of ``base`` that has its IRI.
    A node of either ref that no node of the other ref has the IRI of is
    unpaired. An unpaired node of ``other`` is paired with an unpaired node of
    ``base`` that holds its short name, when no other unpaired node of either
    ref holds that short name.
    """
    base_names, other_names = unpaired(base, nodes(other)), unpaired(other, nodes(base))
    paired = {
        iris[0]: base_names[name][0]
        for name, iris in other_names.items()
        if len(iris) == 1 and len(base_names.get(name, ())) == 1
    }
    return lambda iri: paired.get(iri, iri)


def keyed_rows(report: Report, paired: Callable[[str], str]) -> dict[str, Row]:
    """Return the rows of ``report`` by the IRI ``paired`` gives their requirements."""
    return {paired(row.requirement.iri): row for row in report.rows}


def gap_key(gap: Gap, paired: Callable[[str], str]) -> tuple[str, str, str | None]:
    """Return what identifies a gap across refs: its kind and the IRIs ``paired`` gives
    the nodes it names.
    """
    element = None if gap.element is None else paired(gap.element.iri)
    return gap.kind, paired(gap.subject.iri), element


def incomparable(base: Report, other: Report) -> tuple[Incomparable, ...]:
    """Return the evidence that one of ``base`` and ``other`` has no source holon of.

    The issue states are not comparable when exactly one of the two refs has
    an issue snapshot paired with it, and the inventory states and tags when
    exactly one has a test inventory paired with it.
    """
    found = []
    for column, held in (("issues", "synchronized"), ("tests", "inventories")):
        lacking = [report.ref for report in (base, other) if not getattr(report, held)]
        if len(lacking) == 1:
            found.append(Incomparable(column, lacking[0], INCOMPARABLE_GAPS[column]))
    return tuple(found)


def model_link(link: Link, labels: Mapping[str, Labeled]) -> Link:
    """Return the test link ``link`` without its inventory state, its target labeled as
    ``labels`` labels it by IRI, else as ``link`` labels it.
    """
    parts = tuple(part for part in link.parts if part not in (INVENTORIED, NOT_INVENTORIED))
    state = ", ".join(part if isinstance(part, str) else result_text(part) for part in parts)
    target = labels.get(link.target.iri, link.target)
    return Link(target, link.basis, state or None, parts)


def comparable(
    base: Report, other: Report, left_out: Iterable[Incomparable]
) -> Callable[[Row], Row]:
    """Return the function that gives a row of ``base`` or ``other`` as the comparison
    compares it, without the evidence ``left_out`` names.

    Without the issue states, each issue link has no state. Without the
    inventory's evidence, the Tests column holds only the model's links, each
    without its inventory state and labeled as the ref with no test inventory
    labels it.
    """
    columns = {item.column: item.ref for item in left_out}
    lacking = next((report for report in (base, other) if report.ref == columns.get("tests")), None)
    labels = (
        {}
        if lacking is None
        else {link.target.iri: link.target for row in lacking.rows for link in row.tests}
    )

    def compared(row: Row) -> Row:
        issues, tests = row.issues, row.tests
        if "issues" in columns:
            issues = tuple(link._replace(state=None, state_reason=None) for link in issues)
        if "tests" in columns:
            tests = ordered(model_link(link, labels) for link in tests if link.basis != TAG)
        return row._replace(issues=issues, tests=tests)

    return compared


def compare(base: Report, other: Report) -> Comparison:
    """Return what differs between the reports of two refs.

    Rows are matched by their requirements, components by themselves, and
    gaps by their kind and the nodes they name, each node of ``other`` by the
    node of ``base`` it is paired with (:func:`pairing`). A column differs
    when its rendered values differ. The evidence :func:`incomparable` names
    is left out of the rows as :func:`comparable` leaves it out, and the gaps
    of its kinds are not compared.
    """
    left_out = incomparable(base, other)
    compared = comparable(base, other, left_out)
    paired = pairing(base, other)
    rows = differences(
        keyed_rows(base, str),
        keyed_rows(other, paired),
        lambda row: row.requirement,
        lambda row: cells(compared(row)),
    )
    components = differences(
        {component.component.iri: component for component in base.components},
        {paired(component.component.iri): component for component in other.components},
        lambda component: component.component,
        component_cells,
    )
    skipped = {kind for item in left_out for kind in item.gaps}
    base_gaps = {gap_key(gap, str) for gap in base.gaps}
    other_gaps = {gap_key(gap, paired) for gap in other.gaps}
    return Comparison(
        base,
        other,
        *rows,
        *components,
        tuple(
            gap
            for gap in other.gaps
            if gap.kind not in skipped and gap_key(gap, paired) not in base_gaps
        ),
        tuple(
            gap
            for gap in base.gaps
            if gap.kind not in skipped and gap_key(gap, str) not in other_gaps
        ),
        left_out,
    )


def listed(items: list[str]) -> str:
    """Return ``items`` as an English list: ``a``, ``a and b``, or ``a, b, and c``."""
    if len(items) < 3:
        return " and ".join(items)
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def incomparable_lines(comparison: Comparison) -> list[Markup]:
    """Return one line per item of ``comparison.incomparable``, stating what is not compared."""
    titles = {kind.name: kind.title for kind in EVERY_GAP_KIND}
    lines = []
    for item in comparison.incomparable:
        gaps = listed([titles[kind] for kind in item.gaps])
        if item.column == "issues":
            lines.append(
                markup(
                    "Issue state is not comparable, because no issue snapshot is paired with "
                    "{}: the Issues column is compared without the state of each issue, and "
                    "the gaps {} are not compared.",
                    item.ref,
                    gaps,
                )
            )
        else:
            lines.append(
                markup(
                    "Test inventory evidence is not comparable, because no test inventory is "
                    "paired with {}: the Tests column is compared on the model's trace links "
                    "and the test results, without the inventory's state and tags, and the "
                    "gaps {} are not compared.",
                    item.ref,
                    gaps,
                )
            )
    return lines


def working_tree_note(report: Report, of: str | None = None) -> Markup:
    """Return the sentence, with a leading space, that states what of ``report``'s ref was
    read from the working tree's ``weft.toml``, or empty Markdown when nothing was.

    Args:
        report: The report of one ref.
        of: The name of the ref, when the sentence names it after its subject.
    """
    file = report.working_tree
    if file is None:
        return BLANK
    named = BLANK if of is None else markup(" of {}", of)
    if report.configuration_commit is None:
        subject = markup("The configuration{} was", named)
    else:
        subject = markup("The `[model]` settings{} were", named)
    if file.head is None:
        head = markup("with no commit at `HEAD`")
    elif file.differs_from_head:
        head = markup("which `HEAD` ({}) does not hold", hash_code(file.head))
    else:
        head = markup("as `HEAD` ({}) holds it", hash_code(file.head))
    return markup(
        " {} read from the working tree's `weft.toml`, object id {}, {}.",
        subject,
        hash_code(file.blob),
        head,
    )


def synchronization_lines(report: Report, of: str | None = None) -> list[Markup]:
    """Return one line per issue snapshot paired with ``report``'s ref, stating its time.

    Args:
        report: The report of one ref.
        of: The name of the ref, written after "Issue state", or ``None`` to name none.
    """
    named = BLANK if of is None else markup(" of {}", of)
    return [
        markup(
            "Issue state{} as synchronized at {} (source holon {}).",
            named,
            synchronization.time,
            synchronization.source,
        )
        for synchronization in report.synchronized
    ]


def commit_identifier(iri: str, key_bases: Mapping[str, str]) -> str:
    """Return the identifier of the ``commit`` trace key that resolves to ``iri``, which
    is a test report's ``tested-commit``, or ``iri`` when no such key does.
    """
    base = key_bases.get(COMMIT_KIND)
    key = None if base is None else trace_key(iri, {COMMIT_KIND: base})
    return iri if key is None else key.removeprefix(f"{COMMIT_KIND}:")


def result_commits(rows: Iterable[Row]) -> set[str]:
    """Return the IRIs of the commits of the results in the Tests columns of ``rows``."""
    return {
        part.commit
        for row in rows
        for test in row.tests
        for part in test.parts
        if isinstance(part, Result)
    }


def commit_labels(commits: Iterable[str], key_bases: Mapping[str, str]) -> dict[str, str]:
    """Return the label of each commit IRI of ``commits``.

    The label of a commit whose identifier (:func:`commit_identifier`) is at
    least ``SHORT_HASH`` hexadecimal digits is the identifier's first
    ``SHORT_HASH`` characters, or as many more as make the labels of every two
    such identifiers differ; the label of any other commit is its identifier.
    """
    identifiers = {iri: commit_identifier(iri, key_bases) for iri in commits}
    hashes = {identifier for identifier in identifiers.values() if HASH.fullmatch(identifier)}
    length = SHORT_HASH
    while len({identifier[:length] for identifier in hashes}) < len(hashes):
        length += 1
    return {
        iri: identifier[:length] if identifier in hashes else identifier
        for iri, identifier in identifiers.items()
    }


def state_markup(value: Link, commits: Mapping[str, str]) -> Markup:
    """Return a link's basis and then its state, separated by ``, ``, as Markdown.

    The commit of each result is a Markdown link from its label in
    ``commits`` (:func:`commit_labels`), or from its IRI when ``commits`` has
    none, to its IRI, written by ``weft.markdown.link``. Every other part is text.
    """
    if not value.parts:
        return markup("{}", link_basis(value))
    parts = [
        markup("{} at {}", part.outcome, link(commits.get(part.commit, part.commit), part.commit))
        if isinstance(part, Result)
        else part
        for part in value.parts
    ]
    return joined(", ", [value.basis, *parts])


def matrix_value(
    value: Any,
    key_bases: Mapping[str, str],
    verdicts: bool = True,
    commits: Mapping[str, str] | None = None,
) -> str:
    """Return one value of a row's column, as text or as Markdown.

    A link whose target is labeled by its trace key is a Markdown link from
    the key to the target's IRI, written by ``weft.markdown.link``. A link
    whose state names a result is written with its state as
    :func:`state_markup` writes it, with the commit labels ``commits``. A
    claim is rendered without its verdict when ``verdicts`` is false. Any
    other value is its :func:`cell_value`, as text.
    """
    if isinstance(value, Claim) and not verdicts:
        if value.through is None:
            return value.element.label
        return f"{value.element.label} (through {value.through.label})"
    if isinstance(value, Link):
        iri, key = value.target
        keyed = key != iri and trace_key(iri, key_bases) == key
        if keyed or any(isinstance(part, Result) for part in value.parts):
            target = link(key, iri) if keyed else markup("{}", key)
            return markup("{} ({})", target, state_markup(value, commits or {}))
    return cell_value(value)


def states_implementation(rows: Iterable[Row]) -> bool:
    """Return whether a row of ``rows`` has an implementation status or a constrained element."""
    return any(row.status or row.constrains for row in rows)


def gap_kinds(report: Report) -> tuple[GapKind, ...]:
    """Return the gap kinds the gap analysis of ``report`` lists, in order."""
    return (
        *GAP_KINDS,
        *(IMPLEMENTATION_GAP_KINDS if states_implementation(report.rows) else ()),
        *(ISSUE_GAP_KINDS if report.synchronized else ()),
        *(TEST_GAP_KINDS if report.inventories else ()),
    )


def render_report(
    report: Report, key_bases: Mapping[str, str] | None = None, *, derivation: bool = True
) -> str:
    """Return the matrix, the component sections, and the gap analysis of one ref as Markdown.

    Every value of the report is written as ``weft.markdown.text`` writes it,
    except in the links :func:`matrix_value` writes, whose commit labels are
    those :func:`commit_labels` gives the report's results. The matrix leaves
    out each column of ``OPTIONAL_COLUMNS`` that no row has a value in, and the
    component sections each column of ``OPTIONAL_COMPONENT_COLUMNS`` that no
    component has a value in. When every claim's verdict is ``undecided``, the
    matrix states the verdict once, in ``ALL_UNDECIDED`` below its table, and
    not on each claim.

    Args:
        report: The report of one ref.
        key_bases: The key-kind bases ``report`` was analyzed with (:func:`analyze`).
        derivation: Whether the line under the title names the ref's commit and
            what the ref was derived with that its commit does not hold
            (:func:`working_tree_note`), before the source holons.
    """
    sources = joined(", ", report.sources) or markup("none")
    derived = BLANK
    if derivation:
        derived = markup("Commit {}.{} ", hash_code(report.commit), working_tree_note(report))
    lines = [
        markup("# Traceability of {}", report.ref),
        BLANK,
        markup("{}Source holons: {}.", derived, sources),
        *synchronization_lines(report),
        BLANK,
        markup("## Traceability matrix"),
        BLANK,
    ]
    columns = [
        column
        for column in COLUMNS
        if column not in OPTIONAL_COLUMNS
        or any(getattr(row, column) not in (None, ()) for row in report.rows)
    ]
    claims = [claim for row in report.rows for claim in row.satisfied_by]
    verdicts = not claims or any(claim.verdict != UNDECIDED for claim in claims)
    titles = {**COLUMNS} if verdicts else {**COLUMNS, "satisfied_by": "Satisfied by"}
    commits = commit_labels(result_commits(report.rows), key_bases or {})
    lines += table(["Requirement", *(titles[column] for column in columns)])
    for row in report.rows:
        values: dict[str, tuple[str, ...]] = {
            **cells(row),
            **{
                column: tuple(
                    matrix_value(value, key_bases or {}, verdicts, commits)
                    for value in getattr(row, column)
                )
                for column in ("satisfied_by", *LINK_COLUMNS)
            },
        }
        lines.append(
            table_row([row.requirement.label, *(cell(values[column]) for column in columns)])
        )
    if not verdicts:
        lines += [BLANK, markup(ALL_UNDECIDED)]
    component_columns = [
        column
        for column in COMPONENT_COLUMNS
        if column not in OPTIONAL_COMPONENT_COLUMNS
        or any(getattr(component, column) for component in report.components)
    ]
    headings = (COMPONENT_COLUMNS[column] for column in component_columns)
    lines += [BLANK, markup("## Components"), BLANK, *table(["Component", *headings])]
    for component in report.components:
        component_values = component_cells(component)
        lines.append(
            table_row(
                [
                    component.component.label,
                    *(cell(component_values[column]) for column in component_columns),
                ]
            )
        )
    lines += [BLANK, markup("## Gap analysis"), BLANK, *table(["Gap", "Count", "Entries"])]
    for kind in gap_kinds(report):
        entries = [gap_text(gap) for gap in report.gaps if gap.kind == kind.name]
        lines.append(table_row([kind.title, len(entries), cell(entries)]))
    if not report.synchronized:
        lines += [BLANK, markup(NOT_COMPUTED)]
    lines.append(BLANK)
    return page(lines)


def result_links(rows: Iterable[Row], commits: Mapping[str, str]) -> dict[str, Markup]:
    """Return each test link of ``rows`` whose state names a result, by its
    :func:`cell_value`, with its state as :func:`state_markup` writes it.
    """
    return {
        cell_value(test): markup("{} ({})", test.target.label, state_markup(test, commits))
        for row in rows
        for test in row.tests
        if any(isinstance(part, Result) for part in test.parts)
    }


def described(
    changed: Changed, headings: Mapping[str, str], tests: Mapping[str, Markup] | None = None
) -> Markup:
    """Return the changes of one requirement or component as one Markdown table cell, with
    each value on a line of its own.

    A value of the ``tests`` column that ``tests`` has is written as it holds
    it, and every other value as text.
    """
    lines = []
    for change in changed.changes:
        written = (tests or {}) if change.column == "tests" else {}
        values = [markup("+{}", written.get(value, value)) for value in change.added]
        values += [markup("-{}", written.get(value, value)) for value in change.removed]
        first, *rest = values or [BLANK]
        lines += [markup("{}: {}", headings[change.column], first), *rest]
    return cell(lines)


def render_comparison(comparison: Comparison, key_bases: Mapping[str, str] | None = None) -> str:
    """Return what differs between two refs as Markdown, each value written as
    ``weft.markdown.text`` writes it, except that the commit of each test result
    is a link as :func:`state_markup` writes it, labeled as :func:`commit_labels`
    labels it over the rows of both refs.

    Args:
        comparison: What differs between two refs.
        key_bases: The key-kind bases the two reports were analyzed with (:func:`analyze`).
    """
    base, other = comparison.base, comparison.other
    commits = commit_labels(result_commits((*base.rows, *other.rows)), key_bases or {})
    paired = pairing(base, other)
    base_rows, other_rows = keyed_rows(base, str), keyed_rows(other, paired)
    compared = comparable(base, other, comparison.incomparable)
    lines = [
        markup("# Comparison of {} with {}", base.ref, other.ref),
        BLANK,
        markup(
            "From commit {} to commit {}.{}{}",
            hash_code(base.commit),
            hash_code(other.commit),
            working_tree_note(base, base.ref),
            working_tree_note(other, other.ref),
        ),
        *synchronization_lines(base, base.ref),
        *synchronization_lines(other, other.ref),
        BLANK,
        markup("{}", comparison.scope),
        BLANK,
        *(written for line in incomparable_lines(comparison) for written in (line, BLANK)),
        markup("## Requirements"),
        BLANK,
        *table(["Change", "Requirement", "Columns"]),
    ]
    for change, rows in (("new", comparison.added), ("removed", comparison.removed)):
        for item in rows:
            lines.append(table_row([change, item.requirement.label, BLANK]))
    for changed in comparison.changed:
        key = paired(changed.subject.iri)
        tests = result_links((compared(base_rows[key]), compared(other_rows[key])), commits)
        lines.append(
            table_row(["changed", changed.subject.label, described(changed, COLUMNS, tests)])
        )
    lines += [
        BLANK,
        markup("## Components"),
        BLANK,
        *table(["Change", "Component", "Columns"]),
    ]
    for change, components in (
        ("new", comparison.added_components),
        ("removed", comparison.removed_components),
    ):
        for component in components:
            lines.append(table_row([change, component.component.label, BLANK]))
    for changed in comparison.changed_components:
        lines.append(
            table_row(["changed", changed.subject.label, described(changed, COMPONENT_COLUMNS)])
        )
    titles = {kind.name: kind.title for kind in EVERY_GAP_KIND}
    lines += [BLANK, markup("## Gaps"), BLANK, *table(["Change", "Gap", "Entry"])]
    for change, found in (("new", comparison.opened), ("closed", comparison.closed)):
        for gap in found:
            lines.append(table_row([change, titles[gap.kind], gap_text(gap)]))
    lines.append(BLANK)
    return page(lines)


def as_data(value: Any) -> Any:
    """Return a report, a comparison, or any value they hold as JSON-serializable data.

    A named tuple becomes an object keyed by its field names, except a
    :class:`Link`'s ``parts`` and a ``state_reason`` that is ``None``, a
    :class:`Report`'s ``short_names``, and each field
    of :data:`OMITTED_WHEN_EMPTY` that holds no value, and any other tuple a list.
    """
    if isinstance(value, tuple) and hasattr(value, "_asdict"):
        omitted = set()
        if isinstance(value, Link):
            omitted.add("parts")
            if value.state_reason is None:
                omitted.add("state_reason")
        if isinstance(value, Report):
            omitted.add("short_names")
        for kind, fields in OMITTED_WHEN_EMPTY.items():
            if isinstance(value, kind):
                omitted.update(field for field in fields if getattr(value, field) == ())
        return {key: as_data(item) for key, item in value._asdict().items() if key not in omitted}
    if isinstance(value, tuple):
        return [as_data(item) for item in value]
    return value
