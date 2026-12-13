"""Render the traceability matrix and the gap analysis of one ref, and compare two refs.

A report reads the projection graphs of the version holon of one recorded ref
(its projection and its report graph, decision 0016) and the interior of each
source holon the model holon pairs with that ref by ``mdl:resolvedAgainst``,
and runs the SELECT queries in ``src/weft/queries/`` over the union of those
graphs (R8.1, R8.2, DN7). It reads no normative graph. A source holon with no
pairing, such as a test report, is not read. A report reads graphs and emits
no triple. ``queries/README.md`` states each column, each component column,
and each gap kind.

The gaps about requirements and components are computed from the rows and
the component sections, so a gap and the row or section it is about agree.

The comparison matches rows and components by IRI and gaps by their kind and
the IRIs they name. A requirement with a short name is minted from it, so its
IRI is the same on every ref; an element whose toolkit identifier changes
between two refs is reported as one removed and one added.
"""

from __future__ import annotations

import re
import string
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any, NamedTuple

from holonic import HolonicDataset
from rdflib import Graph, Literal, URIRef, Variable
from rdflib.term import Node

from weft.configuration import RecordedRef
from weft.holons import WorkingTreeConfiguration, model_holon, version_holon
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


GAP_KINDS = (
    GapKind("unsatisfied", "Requirements with no satisfying element"),
    GapKind("unverified", "Requirements with no verification case"),
    GapKind("untested", "Requirements with the method test and no traced test"),
    GapKind("untracked", "Requirements with no issue"),
    GapKind("unconcerned-component", "Components no requirement concerns"),
    GapKind("derived-without-original", "Derivations with no original end"),
    GapKind("violated-claim", "Satisfy claims verify reports as violated"),
)
"""The gap kinds the gap analysis computes, in the order it lists them."""

BACKTICKS = re.compile(r"`+")
ASCII_PUNCTUATION = frozenset(string.punctuation)
"""The characters a backslash escapes in Markdown."""

NOT_COMPUTED = (
    "Issue keys in the model that resolve to no synchronized issue are not listed, "
    "because no source holon holds synchronized issues (R5.4)."
)
"""The gap kind of R8.2 the gap analysis does not compute, and why."""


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


class Link(NamedTuple):
    """An issue, commit, or test a requirement links to."""

    target: Labeled
    """The issue, commit, or test."""
    basis: str
    """``trackedBy``, ``implementedBy``, or ``validatedBy`` for a trace link of the
    model, or ``tag`` for a test a test inventory tags with the requirement."""


class Entry(NamedTuple):
    """A dictionary entry an element defines."""

    entry: Labeled
    """The entry, labeled by its ``dict:name``."""
    kind: str
    """``command``, ``event``, or ``telemetry``."""


class Row(NamedTuple):
    """One row of the traceability matrix, each column sorted."""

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


COLUMNS: Mapping[str, str] = {
    "name": "Name",
    "text": "Text",
    "methods": "Method",
    "parents": "Parent",
    "derived": "Derived",
    "satisfied_by": "Satisfied by (verdict)",
    "verification_cases": "Verification cases",
    "issues": "Issues",
    "commits": "Commits",
    "tests": "Tests",
}
"""The heading of each column of a row after the requirement, in rendering order."""


class Component(NamedTuple):
    """A component section: an element stereotyped as a component or named by a satisfy claim."""

    component: Labeled
    """The element."""
    requirements: tuple[Labeled, ...]
    """The requirements its satisfy claims name."""
    dictionary: tuple[Entry, ...]
    """The entries of the paired dictionaries that it defines by ``dict:definedBy``."""


COMPONENT_COLUMNS: Mapping[str, str] = {
    "requirements": "Satisfies",
    "dictionary": "Dictionary rows",
}
"""The heading of each column of a component after the component, in rendering order."""


class Gap(NamedTuple):
    """One entry of the gap analysis."""

    kind: str
    """The name of its ``GapKind``."""
    subject: Labeled
    """The requirement or component the entry is about."""
    element: Labeled | None = None
    """The satisfying element of a violated claim, and ``None`` for every other kind."""


class Analysis(NamedTuple):
    """The traceability matrix, the component sections, and the gap analysis of a graph."""

    rows: tuple[Row, ...]
    """One row per requirement, by label."""
    components: tuple[Component, ...]
    """One section per component, by label."""
    gaps: tuple[Gap, ...]
    """The gaps, by kind in ``GAP_KINDS`` order and then by label."""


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
    configuration_commit: str | None = None
    """The commit whose ``weft.toml`` the ref was derived with, or ``None`` when its
    commit holds none."""
    working_tree: WorkingTreeConfiguration | None = None
    """The working tree's ``weft.toml``, when the ref's configuration or its ``[model]``
    settings were read from it, as the version holon's context records it."""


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
    return f"{gap.subject.label} by {gap.element.label}"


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
        return f"{value.target.label} ({value.basis})"
    if isinstance(value, Entry):
        return f"{value.entry.label} ({value.kind})"
    if isinstance(value, Gap):
        return gap_text(value)
    return str(value)


def sort_key(value: Any) -> tuple[str, ...]:
    """Return the key values are sorted by: their rendered text, then their IRIs."""
    return (cell_value(value), *iris(value))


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


def analyze(graph: Graph) -> Analysis:
    """Return the traceability matrix (R8.1), the component sections, and the gap
    analysis (R8.2) of the union of a ref's graphs.

    Args:
        graph: A projection, its report graph, and the interiors of the source
            holons paired with it, in one graph.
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
    for solution in select(graph, "requirement-links.rq"):
        link = Link(label(graph, solution["target"]), str(solution["basis"]))
        columns[str(solution["requirement"])][str(solution["column"])].add(link)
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
            key=lambda row: (row.requirement.label, row.requirement.iri),
        )
    )
    stereotyped = {str(solution["component"]) for solution in select(graph, "components.rq")}
    satisfies: dict[str, set[Labeled]] = defaultdict(set)
    for requirement, claimed in claims.items():
        for element, _ in claimed:
            satisfies[str(element)].add(label(graph, URIRef(requirement)))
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
                )
                for iri in stereotyped | set(satisfies)
            ),
            key=lambda component: (component.component.label, component.component.iri),
        )
    )
    by_kind: dict[str, set[Gap]] = defaultdict(set)
    for row in rows:
        for kind, missing in (
            ("unsatisfied", not row.satisfied_by),
            ("unverified", not row.verification_cases),
            ("untested", "test" in row.methods and not row.tests),
            ("untracked", not row.issues),
        ):
            if missing:
                by_kind[kind].add(Gap(kind, row.requirement))
    for component in components:
        if component.component.iri in stereotyped and not component.requirements:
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
    gaps = tuple(gap for kind in GAP_KINDS for gap in ordered(by_kind[kind.name]))
    return Analysis(rows, components, gaps)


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
    model = dataset.get_holon(model_holon(base))
    if model is None:
        raise ValueError(f"the dataset holds no model holon for the base {base}")
    description = Graph()
    for graph_iri in model.interior_graphs:
        description += dataset.backend.get_graph(graph_iri)
    version = URIRef(version_holon(base, ref))
    commit = description.value(version, MODEL.commit)
    holon = dataset.get_holon(str(version))
    if (URIRef(model.iri), MODEL.recordedRef, version) not in description or holon is None:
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


def report(dataset: HolonicDataset, base: str, ref: RecordedRef) -> Report:
    """Return the traceability matrix, the component sections, and the gap analysis of ``ref``.

    The arguments and errors are those of :func:`ref_graph`.
    """
    graph, commit, sources = ref_graph(dataset, base, ref)
    origin = configuration_origin(dataset, base, ref)
    return Report(ref.full_name, commit, tuple(sources), *analyze(graph), *origin)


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

    Items are matched by their IRI, the key of each mapping.
    """
    changed = []
    for iri, item in after.items():
        if iri in before:
            found = changes(rendered(before[iri]), rendered(item))
            if found:
                changed.append(Changed(subject(item), found))
    return (
        tuple(item for iri, item in after.items() if iri not in before),
        tuple(item for iri, item in before.items() if iri not in after),
        tuple(changed),
    )


def gap_key(gap: Gap) -> tuple[str, str, str | None]:
    """Return what identifies a gap across refs: its kind and the IRIs it names."""
    return gap.kind, gap.subject.iri, None if gap.element is None else gap.element.iri


def compare(base: Report, other: Report) -> Comparison:
    """Return what differs between the reports of two refs.

    Rows are matched by the requirement's IRI, components by the component's
    IRI, and gaps by their kind and the IRIs they name. A column differs when
    its rendered values differ.
    """
    rows = differences(
        {row.requirement.iri: row for row in base.rows},
        {row.requirement.iri: row for row in other.rows},
        lambda row: row.requirement,
        cells,
    )
    components = differences(
        {component.component.iri: component for component in base.components},
        {component.component.iri: component for component in other.components},
        lambda component: component.component,
        component_cells,
    )
    base_gaps = {gap_key(gap) for gap in base.gaps}
    other_gaps = {gap_key(gap) for gap in other.gaps}
    return Comparison(
        base,
        other,
        *rows,
        *components,
        tuple(gap for gap in other.gaps if gap_key(gap) not in base_gaps),
        tuple(gap for gap in base.gaps if gap_key(gap) not in other_gaps),
    )


def inline_text(text: str) -> str:
    """Return ``text``, read as Markdown inline text, so that it opens no HTML element.

    A code span, which a run of backticks opens and the next run of the same
    length closes, is returned unchanged, because Markdown reads no HTML in
    one. Outside a code span, each ``<`` is written ``&lt;``, a backslash
    followed by an ASCII punctuation character is kept as the escape it is,
    and each backtick of a run that no later run closes is escaped, so that
    it cannot open a code span with a backtick of text joined after it.
    """
    written = []
    index = 0
    while index < len(text):
        character = text[index]
        if character == "\\" and text[index + 1 : index + 2] in ASCII_PUNCTUATION:
            written.append(text[index : index + 2])
            index += 2
            if written[-1] == "\\`":
                run = BACKTICKS.match(text, index)
                if run is not None:
                    written.append("\\`" * len(run.group()))
                    index = run.end()
        elif character == "`":
            run = BACKTICKS.match(text, index)
            assert run is not None
            closing = next(
                (
                    later.end()
                    for later in BACKTICKS.finditer(text, run.end())
                    if len(later.group()) == len(run.group())
                ),
                None,
            )
            if closing is None:
                written.append("\\`" * len(run.group()))
                index = run.end()
            else:
                written.append(text[index:closing])
                index = closing
        else:
            written.append("&lt;" if character == "<" else character)
            index += 1
    return "".join(written)


def markdown_cell(values: Iterable[str]) -> str:
    """Return values as one Markdown table cell, one value per line, each as
    :func:`inline_text` returns it and with each ``|`` escaped.
    """
    joined = "<br>".join(inline_text(value).replace("|", "\\|") for value in values)
    return joined or "none"


def table(headings: Iterable[str]) -> list[str]:
    """Return the heading and delimiter lines of a Markdown table."""
    headings = list(headings)
    return ["| " + " | ".join(headings) + " |", "|---" * len(headings) + "|"]


def working_tree_note(report: Report, of: str = "") -> str:
    """Return the sentence, with a leading space, that states what of ``report``'s ref was
    read from the working tree's ``weft.toml``, or the empty string when nothing was.

    Args:
        report: The report of one ref.
        of: Text that names the ref after the sentence's subject, with a leading space.
    """
    file = report.working_tree
    if file is None:
        return ""
    if report.configuration_commit is None:
        subject = f"The configuration{of} was"
    else:
        subject = f"The `[model]` settings{of} were"
    if file.head is None:
        head = "with no commit at `HEAD`"
    elif file.differs_from_head:
        head = f"which `HEAD` (`{file.head}`) does not hold"
    else:
        head = f"as `HEAD` (`{file.head}`) holds it"
    return f" {subject} read from the working tree's `weft.toml`, object id `{file.blob}`, {head}."


def render_report(report: Report) -> str:
    """Return the matrix, the component sections, and the gap analysis of one ref as Markdown.

    The line under the title names the ref's commit, then what the ref was
    derived with that its commit does not hold (:func:`working_tree_note`).
    """
    sources = ", ".join(report.sources) or "none"
    lines = [
        f"# Traceability of {report.ref}",
        "",
        f"Commit `{report.commit}`.{working_tree_note(report)} Source holons: {sources}.",
        "",
        "## Traceability matrix",
        "",
        *table(["Requirement", *COLUMNS.values()]),
    ]
    for row in report.rows:
        values = cells(row)
        lines.append(
            f"| {markdown_cell([row.requirement.label])} | "
            + " | ".join(markdown_cell(values[column]) for column in COLUMNS)
            + " |"
        )
    lines += ["", "## Components", "", *table(["Component", *COMPONENT_COLUMNS.values()])]
    for component in report.components:
        values = component_cells(component)
        lines.append(
            f"| {markdown_cell([component.component.label])} | "
            + " | ".join(markdown_cell(values[column]) for column in COMPONENT_COLUMNS)
            + " |"
        )
    lines += ["", "## Gap analysis", "", *table(["Gap", "Count", "Entries"])]
    for kind in GAP_KINDS:
        entries = [gap_text(gap) for gap in report.gaps if gap.kind == kind.name]
        lines.append(f"| {kind.title} | {len(entries)} | {markdown_cell(entries)} |")
    lines += ["", NOT_COMPUTED, ""]
    return "\n".join(lines)


def described(changed: Changed, headings: Mapping[str, str]) -> str:
    """Return the changes of one requirement or component as one Markdown table cell."""
    return markdown_cell(
        f"{headings[change.column]}: "
        + ", ".join(
            [f"+{value}" for value in change.added] + [f"-{value}" for value in change.removed]
        )
        for change in changed.changes
    )


def render_comparison(comparison: Comparison) -> str:
    """Return what differs between two refs' reports as Markdown."""
    base, other = comparison.base, comparison.other
    lines = [
        f"# Comparison of {base.ref} with {other.ref}",
        "",
        f"From commit `{base.commit}` to commit `{other.commit}`."
        + working_tree_note(base, f" of {base.ref}")
        + working_tree_note(other, f" of {other.ref}"),
        "",
        "## Requirements",
        "",
        *table(["Change", "Requirement", "Columns"]),
    ]
    for change, rows in (("new", comparison.added), ("removed", comparison.removed)):
        for row in rows:
            lines.append(f"| {change} | {markdown_cell([row.requirement.label])} | |")
    for changed in comparison.changed:
        subject = markdown_cell([changed.subject.label])
        lines.append(f"| changed | {subject} | {described(changed, COLUMNS)} |")
    lines += ["", "## Components", "", *table(["Change", "Component", "Columns"])]
    for change, components in (
        ("new", comparison.added_components),
        ("removed", comparison.removed_components),
    ):
        for component in components:
            lines.append(f"| {change} | {markdown_cell([component.component.label])} | |")
    for changed in comparison.changed_components:
        subject = markdown_cell([changed.subject.label])
        lines.append(f"| changed | {subject} | {described(changed, COMPONENT_COLUMNS)} |")
    titles = {kind.name: kind.title for kind in GAP_KINDS}
    lines += ["", "## Gaps", "", *table(["Change", "Gap", "Entry"])]
    for change, found in (("new", comparison.opened), ("closed", comparison.closed)):
        for gap in found:
            lines.append(f"| {change} | {titles[gap.kind]} | {markdown_cell([gap_text(gap)])} |")
    lines.append("")
    return "\n".join(lines)


def as_data(value: Any) -> Any:
    """Return a report, a comparison, or any value they hold as JSON-serializable data.

    A named tuple becomes an object keyed by its field names, and any other
    tuple a list.
    """
    if isinstance(value, tuple) and hasattr(value, "_asdict"):
        return {key: as_data(item) for key, item in value._asdict().items()}
    if isinstance(value, tuple):
        return [as_data(item) for item in value]
    return value
