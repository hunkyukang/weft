"""Render the documentation of one recorded ref of a model as Markdown pages.

The pages are an index, the traceability matrix and the gap analysis as
``weft.report.render_report`` renders them, one page per package that lists
the elements the package declares by name, and the PlantUML text of each view
sysml-toolkit renders of the whole model. The package pages are read with the
SELECT queries in ``src/weft/queries/documentation/`` from the union of the
ref's normative graph, its projection, and its report graph;
``queries/README.md`` states each column.

The pages hold no date and no version of Weft, and every list is sorted, so
two runs on one commit with one configuration write the same bytes.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote

from rdflib import Graph, URIRef, Variable
from rdflib.term import Node

from weft.configuration import Configuration
from weft.holons import Version
from weft.projection import prepared
from weft.report import GAP_KINDS, Report, markdown_cell, render_report, table

QUERIES = Path(__file__).with_name("queries") / "documentation"
"""The directory of the documentation's SELECT queries, one ``.rq`` file per question."""

INDEX = "index.md"
TRACEABILITY = "traceability.md"
VIEWS = "views.md"
PACKAGES = "packages"
"""The directory of the package pages, below the output directory."""

EMPTY_DIAGRAM = "@startuml\n@enduml"
"""The text sysml-toolkit renders for a view the model has no content for."""

UNSAFE_FILE_CHARACTER = re.compile(r"[^A-Za-z0-9_.-]")

VIEW_CONTENT = {
    "tree": "packages, definitions, and usages, with composition, typing, and specialization",
    "interconnection": "parts as nested blocks with their ports, connections, and interfaces",
    "state": "state machines and their transitions",
    "action": "action flows, control nodes, and successions",
    "sequence": "lifelines and the messages between their events",
    "case": "cases with their actors, subjects, and objectives",
}
"""What each view of ``weft.toolkit.VIEWS`` shows, as the views page states it."""

RELATIONS = (
    "method",
    "satisfied by",
    "satisfies",
    "verified by",
    "verifies",
    "issue",
    "commit",
    "test",
    "test script",
    "decision",
)
"""The relations ``links.rq`` binds, in the order a row lists them."""


class Element(NamedTuple):
    """An element the model declares by name."""

    iri: str
    """The element's IRI."""
    kind: str
    """The element's SysML metaclass, such as ``PartDefinition``."""
    qualified_name: str
    """The element's qualified name."""
    short_name: str | None
    """The element's declared short name."""
    package: str
    """The IRI of the nearest package among the element's owners."""


class End(NamedTuple):
    """An end of an interface."""

    name: str
    """The end's name, or its IRI when it has none."""
    type: str | None
    """The qualified name of the end's type."""
    connected: str | None
    """The qualified name of the feature an interface usage connects the end to."""


class Model(NamedTuple):
    """What the package pages state of one ref."""

    packages: Mapping[str, str]
    """The qualified name of each package, by its IRI."""
    elements: tuple[Element, ...]
    """The named elements, by qualified name and then IRI."""
    documentation: Mapping[str, tuple[str, ...]]
    """Each element's documentation texts, whitespace collapsed, by its IRI."""
    metadata: Mapping[str, tuple[str, ...]]
    """The names of the metadata definitions that annotate each element, by its IRI."""
    links: Mapping[str, Mapping[str, tuple[Node, ...]]]
    """Each element's link targets, by its IRI and then by relation (:data:`RELATIONS`)."""
    ends: Mapping[str, tuple[End, ...]]
    """Each interface's ends, by the interface's IRI."""


def select(graph: Graph, query: str) -> list[dict[str, Node]]:
    """Return the solutions of the query file ``query`` of :data:`QUERIES` over ``graph``.

    Each solution maps a bound variable's name to its value. Not safe to call
    from more than one thread at a time, because the parsed queries are shared
    within the process.
    """
    return [
        {str(name): value for name, value in solution.items() if isinstance(name, Variable)}
        for solution in graph.query(prepared(QUERIES / query)).bindings
    ]


def documentation_queries() -> list[Path]:
    """Return the documentation query files in name order."""
    return sorted(QUERIES.glob("*.rq"))


def collapsed(text: str) -> str:
    """Return ``text`` with each run of whitespace as one space and none at its ends."""
    return " ".join(text.split())


def nearest_package(
    element: str, owners: Mapping[str, str], packages: Mapping[str, str]
) -> str | None:
    """Return the IRI of the nearest package among the owners of ``element``, if any."""
    seen = {element}
    owner = owners.get(element)
    while owner is not None and owner not in seen:
        if owner in packages:
            return owner
        seen.add(owner)
        owner = owners.get(owner)
    return None


def read_model(graph: Graph) -> Model:
    """Return what the package pages state, read from ``graph``.

    Args:
        graph: A ref's normative graph, its projection, and its report graph, in one graph.
    """
    packages = {
        str(solution["package"]): str(solution["qualifiedName"])
        for solution in select(graph, "packages.rq")
    }
    owners = {
        str(solution["element"]): str(solution["owner"]) for solution in select(graph, "owners.rq")
    }
    elements = []
    for solution in select(graph, "elements.rq"):
        iri = str(solution["element"])
        package = nearest_package(iri, owners, packages)
        if package is not None:
            short_name = solution.get("shortName")
            elements.append(
                Element(
                    iri,
                    str(solution["kind"]).rsplit("/", 1)[-1],
                    str(solution["qualifiedName"]),
                    None if short_name is None else str(short_name),
                    package,
                )
            )
    documentation: dict[str, set[str]] = defaultdict(set)
    for solution in select(graph, "documentation.rq"):
        documentation[str(solution["element"])].add(collapsed(str(solution["text"])))
    metadata: dict[str, set[str]] = defaultdict(set)
    for solution in select(graph, "metadata.rq"):
        metadata[str(solution["element"])].add(str(solution["name"]))
    links: dict[str, dict[str, set[Node]]] = defaultdict(lambda: defaultdict(set))
    for solution in select(graph, "links.rq"):
        links[str(solution["element"])][str(solution["relation"])].add(solution["target"])
    ends: dict[str, set[End]] = defaultdict(set)
    for solution in select(graph, "interface-ends.rq"):
        name = solution.get("name", solution["end"])
        type_name, connected = solution.get("type"), solution.get("connected")
        ends[str(solution["interface"])].add(
            End(
                str(name),
                None if type_name is None else str(type_name),
                None if connected is None else str(connected),
            )
        )
    return Model(
        packages,
        tuple(sorted(elements, key=lambda element: (element.qualified_name, element.iri))),
        {iri: tuple(sorted(texts)) for iri, texts in documentation.items()},
        {iri: tuple(sorted(names)) for iri, names in metadata.items()},
        {
            iri: {relation: tuple(sorted(targets, key=str)) for relation, targets in found.items()}
            for iri, found in links.items()
        },
        {
            iri: tuple(sorted(found, key=lambda end: tuple(part or "" for part in end)))
            for iri, found in ends.items()
        },
    )


def code(text: str) -> str:
    """Return ``text`` as a Markdown code span."""
    fence = "``" if "`" in text else "`"
    return f"{fence}{text}{fence}"


def key_label(iri: str, configuration: Configuration) -> str | None:
    """Return the trace key ``kind:identifier`` that resolves to ``iri``, if a key kind's
    base is a prefix of it; the kind with the longest such base.
    """
    for kind, base in sorted(
        configuration.key_bases.items(), key=lambda item: (-len(item[1]), item[0])
    ):
        if iri.startswith(base) and len(iri) > len(base):
            return f"{kind}:{unquote(iri[len(base) :])}"
    return None


def target_text(target: Node, labels: Mapping[str, str], configuration: Configuration) -> str:
    """Return the Markdown a link target is rendered as.

    An element of the model is its label, an IRI under a key kind's base is a
    link whose text is the trace key, a literal is its lexical form, and any
    other IRI is a link to itself.
    """
    if not isinstance(target, URIRef):
        return str(target)
    iri = str(target)
    if iri in labels:
        return labels[iri]
    text = (key_label(iri, configuration) or iri).replace("[", "\\[").replace("]", "\\]")
    return f"[{text}](<{iri}>)"


def end_text(end: End) -> str:
    """Return the text one end of an interface is rendered as."""
    text = f"end {end.name}"
    if end.type is not None:
        text += f": {end.type}"
    if end.connected is not None:
        text += f", connected to {end.connected}"
    return text


def file_names(packages: Mapping[str, str]) -> dict[str, str]:
    """Return the file name of each package's page, by the package's IRI.

    A name is the package's qualified name with ``::`` as ``.`` and each
    character outside ``[A-Za-z0-9_.-]`` as ``_``, and ``.md``. Packages whose
    names would be equal, compared without case, are numbered from the second
    in the order of qualified name and then IRI.
    """
    names: dict[str, str] = {}
    used: dict[str, int] = defaultdict(int)
    for iri, qualified_name in sorted(packages.items(), key=lambda item: (item[1], item[0])):
        stem = UNSAFE_FILE_CHARACTER.sub("_", qualified_name.replace("::", "."))
        used[stem.lower()] += 1
        count = used[stem.lower()]
        names[iri] = f"{stem}.md" if count == 1 else f"{stem}-{count}.md"
    return names


def relative_name(element: Element, package_name: str) -> str:
    """Return the element's qualified name without the qualified name of its package."""
    prefix = f"{package_name}::"
    if element.qualified_name.startswith(prefix):
        return element.qualified_name[len(prefix) :]
    return element.qualified_name


def package_page(
    package: str, model: Model, labels: Mapping[str, str], configuration: Configuration
) -> str:
    """Return the page of the package with the IRI ``package``."""
    name = model.packages[package]
    lines = [f"# Package {code(name)}", ""]
    for text in model.documentation.get(package, ()):
        lines += [text, ""]
    members = [element for element in model.elements if element.package == package]
    if not members:
        return "\n".join([*lines, "The package declares no element by name.", ""])
    lines += table(["Element", "Kind", "Short name", "Metadata", "Documentation", "Links"])
    for element in members:
        found = model.links.get(element.iri, {})
        links = [
            f"{relation}: "
            + ", ".join(
                sorted(target_text(target, labels, configuration) for target in found[relation])
            )
            for relation in RELATIONS
            if relation in found
        ]
        links += [end_text(end) for end in model.ends.get(element.iri, ())]
        cells = [
            [code(relative_name(element, name))],
            [element.kind],
            [] if element.short_name is None else [code(element.short_name)],
            model.metadata.get(element.iri, ()),
            model.documentation.get(element.iri, ()),
            links,
        ]
        lines.append("| " + " | ".join(markdown_cell(cell) for cell in cells) + " |")
    return "\n".join([*lines, ""])


def views_page(ref: str, views: Mapping[str, str]) -> str:
    """Return the page that holds the PlantUML text of each view that has content."""
    lines = [
        f"# Views of {ref}",
        "",
        "Each section holds the PlantUML text sysml-toolkit renders of one view of the whole "
        "model. "
        "The text is not rendered here. "
        "PlantUML draws a section's diagram from its text, with the `plantuml` command or a "
        "PlantUML extension of the site builder.",
        "",
    ]
    empty = []
    for view, text in views.items():
        if text.strip() == EMPTY_DIAGRAM:
            empty.append(view)
            continue
        lines += [
            f"## {view.capitalize()} view",
            "",
            f"The {view} view shows {VIEW_CONTENT.get(view, 'the model')}.",
            "",
            "```plantuml",
            text.rstrip("\n"),
            "```",
            "",
        ]
    if empty:
        lines += [f"The model has no content for these views: {', '.join(empty)}.", ""]
    return "\n".join(lines)


def index_page(
    report: Report, version: Version, model: Model, names: Mapping[str, str], views: bool
) -> str:
    """Return the index page, which links to every other page."""
    repository = version.configuration.repository
    origin = "" if repository is None else f" of <{repository}>"
    counts = {kind.name: 0 for kind in GAP_KINDS}
    for gap in report.gaps:
        counts[gap.kind] += 1
    lines = [
        f"# Model documentation of {report.ref}",
        "",
        f"Commit `{report.commit}`{origin}. "
        f"Rows of the traceability matrix: {len(report.rows)}. "
        f"Component sections: {len(report.components)}. "
        f"Gaps: {len(report.gaps)}.",
        "",
        f"- [Traceability matrix and gap analysis]({TRACEABILITY})",
    ]
    if views:
        lines.append(f"- [Views]({VIEWS})")
    lines += ["", "## Packages", "", *table(["Package", "Named elements", "Documentation"])]
    for iri, name in sorted(model.packages.items(), key=lambda item: (item[1], item[0])):
        count = sum(1 for element in model.elements if element.package == iri)
        link = f"[{code(name)}]({PACKAGES}/{names[iri]})"
        lines.append(f"| {link} | {count} | {markdown_cell(model.documentation.get(iri, ()))} |")
    lines += ["", "## Gaps", "", *table(["Gap", "Count"])]
    lines += [f"| {kind.title} | {counts[kind.name]} |" for kind in GAP_KINDS]
    return "\n".join([*lines, ""])


def pages(report: Report, version: Version, views: Mapping[str, str]) -> dict[str, str]:
    """Return the documentation pages of one ref.

    Args:
        report: The report of the ref, as ``weft.report.report`` returns it.
        version: The ref's derived version.
        views: The PlantUML text of each view, by the view's name, as
            ``weft.toolkit.plantuml_views`` returns them.

    Returns:
        The Markdown text of each page by its ``/``-separated path relative to
        the output directory: ``index.md``, ``traceability.md``, ``views.md``,
        and ``packages/<name>.md`` for each package (:func:`file_names`).
    """
    graph = version.normative + version.projection.graph + version.projection.report
    model = read_model(graph)
    labels = {
        element.iri: element.short_name or element.qualified_name for element in model.elements
    }
    names = file_names(model.packages)
    found = {
        INDEX: index_page(report, version, model, names, bool(views)),
        TRACEABILITY: render_report(report),
    }
    if views:
        found[VIEWS] = views_page(report.ref, views)
    for iri in model.packages:
        found[f"{PACKAGES}/{names[iri]}"] = package_page(iri, model, labels, version.configuration)
    return dict(sorted(found.items()))


def write_pages(found: Mapping[str, str], directory: Path) -> Sequence[Path]:
    """Write the pages :func:`pages` returns below ``directory``, and return their paths.

    The directory and ``packages`` below it are created when absent. A
    ``.md`` file of ``packages`` that is not among the pages is removed, so
    the page of a package the model no longer holds does not stay. Each file
    is UTF-8 with LF line ends.

    Raises:
        OSError: A directory cannot be created, or a file cannot be written or removed.
    """
    kept = {directory / path for path in found}
    (directory / PACKAGES).mkdir(parents=True, exist_ok=True)
    for stale in sorted((directory / PACKAGES).glob("*.md")):
        if stale not in kept:
            stale.unlink()
    written = []
    for path, text in found.items():
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8", newline="\n") as file:
            file.write(text)
        written.append(target)
    return written
