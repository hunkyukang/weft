"""Run sysml-toolkit's Python bindings over a project's sources.

Requires the bindings (import name ``sysmlv2``), which ``scripts/build_toolkit.py``
builds from the pinned commit (decision 0002).
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

import sysmlv2

from weft.normative import REQUIREMENT_METACLASSES
from weft.projection import ClaimVerdict

if TYPE_CHECKING:
    from weft.configuration import Configuration

VIEWS = ("tree", "interconnection", "state", "action", "sequence", "case")
"""The views :func:`plantuml_views` renders: each view of the toolkit that covers one
aspect of the model."""


ERROR = "error"
"""The severity the toolkit's check, and Weft's own check, give a finding that is an error."""

PARSE = "parse"
"""The stage of the toolkit's check that parses the sources."""


class ToolkitError(RuntimeError):
    """The toolkit cannot produce a project's full interchange JSON."""


class Export(NamedTuple):
    """What the toolkit gives for a project's sources."""

    elements: list[dict[str, Any]]
    """The full interchange JSON, one object per element."""
    verdicts: list[ClaimVerdict]
    """The verdict of every ``satisfy`` usage in the project's sources, in model order."""


class Declaration(NamedTuple):
    """A requirement that declares a short name, and where its name is."""

    qualified_name: str
    """The requirement's qualified name."""
    unit: str
    """The source name of the source that declares it."""
    line: int
    """The 1-based line of its name."""
    column: int
    """The 1-based column of its name, counted in UTF-8 bytes, as the toolkit counts it."""


class Collision(NamedTuple):
    """A requirement whose short name an earlier requirement of the same base declares."""

    short_name: str
    """The short name both declare."""
    first: Declaration
    """The earlier requirement, by source name, line, and column."""
    second: Declaration
    """The later requirement."""

    def message(self) -> str:
        """Return the finding's message."""
        first = self.first
        return (
            f"the requirement short name {self.short_name!r} of {self.second.qualified_name} "
            f"is declared by {first.qualified_name} at {first.unit}:{first.line}:{first.column} "
            f"too, and both would be minted as requirement/{self.short_name}"
        )

    def line(self) -> str:
        """Return the finding as ``weft check`` writes one, at the later requirement."""
        at = self.second
        return f"{at.unit}:{at.line}:{at.column}: {ERROR}: {self.message()}"


class RequirementCollisionError(ToolkitError):
    """Requirements of the sources declare one short name under one base."""

    collisions: tuple[Collision, ...]
    """Each such requirement after the first, in the order the message lists them."""
    read_at: str | None = None
    """The recorded ref the sources were read from and its commit, as ``{ref} at {commit}``,
    or ``None`` when no recorded ref is known; the message does not hold it."""

    def __init__(self, collisions: Iterable[Collision]) -> None:
        self.collisions = tuple(collisions)
        super().__init__(
            "requirement short names declared twice:\n"
            + "\n".join(collision.line() for collision in self.collisions)
        )


def library_package_owner(session: Any, element: Any) -> str | None:
    """Return the qualified name of the nearest library package that owns ``element``."""
    owner = session.owner(element)
    while owner is not None:
        if session.metaclass(owner) == "LibraryPackage":
            return str(session.qualified_name(owner))
        owner = session.owner(owner)
    return None


def minting_base(
    package: str | None, configuration: Configuration | None
) -> tuple[str, str | None]:
    """Return what identifies the base a requirement is minted under, given the qualified
    name of its nearest library package, or ``None`` when no library package owns it.

    Returns:
        ``("base", base)`` when ``configuration`` sets the base of that library
        package, or the project's base for ``None``; ``("package", package)``
        otherwise.
    """
    if configuration is not None:
        base = configuration.base if package is None else configuration.library_bases.get(package)
        if base is not None:
            return "base", base
    return "package", package


def requirement_collisions(
    session: Any, configuration: Configuration | None = None
) -> list[Collision]:
    """Return each requirement of the session's own sources whose declared short name an
    earlier requirement declares under the same base (:func:`minting_base`).

    A requirement is an element of a metaclass of
    ``weft.normative.REQUIREMENT_METACLASSES``, which the derivation mints
    from its declared short name. Earlier is in the order of source name,
    line, and column; each later requirement is paired with the first.
    """
    declared: dict[tuple[tuple[str, str | None], str], list[Declaration]] = {}
    for metaclass in sorted(REQUIREMENT_METACLASSES):
        for element in session.elements_of_metaclass(metaclass):
            if session.is_library_element(element) or session.metaclass(element) != metaclass:
                continue
            short_name = json.loads(session.property_json(element, "declaredShortName"))
            nodes = json.loads(session.tree_json(root=element, depth=0, references=False))
            site = nodes[0].get("site") if nodes else None
            if not short_name or site is None:
                continue
            key = (minting_base(library_package_owner(session, element), configuration), short_name)
            declaration = Declaration(
                str(session.qualified_name(element)), site["file"], site["line"], site["col"]
            )
            declared.setdefault(key, []).append(declaration)
    collisions: list[Collision] = []
    for (_, short_name), declarations in declared.items():
        first, *later = sorted(declarations, key=lambda found: found[1:])
        collisions.extend(Collision(short_name, first, second) for second in later)
    return sorted(collisions, key=lambda collision: collision.second[1:])


def source_name(root: Path, path: Path) -> str:
    """Return the name a source is given to the toolkit: its path relative to ``root``, with ``/``.

    Both paths are made absolute and normalized without following symbolic links,
    and the name keeps the case ``path`` is spelled in.

    Raises:
        ValueError: ``path`` is not under ``root``.
    """
    absolute = Path(os.path.normpath(path.absolute()))
    return absolute.relative_to(os.path.normpath(root.absolute())).as_posix()


def character_column(lines: Sequence[str], line: int, byte_column: int) -> int:
    """Return the 1-based column in characters of a 1-based ``byte_column`` in UTF-8 bytes,
    on the 1-based ``line`` of ``lines``; 1 when there is no such line.
    """
    text = lines[line - 1] if 0 < line <= len(lines) else ""
    preceding = text.encode("utf-8")[: max(byte_column - 1, 0)]
    return len(preceding.decode("utf-8", "replace")) + 1


def export_texts(
    project: Iterable[tuple[str, str]],
    library: Path,
    packaged: Iterable[tuple[str, str]] = (),
    configuration: Configuration | None = None,
) -> Export:
    """Return what :func:`export` returns for sources given as text.

    Args:
        project: ``(source name, text)`` pairs of the project's sources, each
            named as :func:`source_name` names it, with LF line ends and no
            byte order mark.
        library: The standard library directory (``sysml.library``) to resolve against.
        packaged: ``(source name, text)`` pairs of library packages the Weft
            package ships, as for :func:`export`.
        configuration: The configuration whose bases the requirements are
            minted under, for :func:`requirement_collisions`.

    Raises:
        ValueError: A project source has the name of a packaged source.
        ToolkitError: A source does not parse, the toolkit reports a reference
            it cannot resolve, two requirements share a short name
            (:func:`requirement_collisions`), each written as
            :meth:`Collision.line` writes it, or the toolkit fails. The
            message holds only the parse errors when a source does not parse,
            and the column of a parse error or a reference counts characters.
    """
    project = list(project)
    packaged = list(packaged)
    clashes = sorted({name for name, _ in project} & {name for name, _ in packaged})
    if clashes:
        raise ValueError(f"project sources {clashes} have the names of packaged sources")
    sources = sorted(project + packaged)
    try:
        findings = sysmlv2.check(sources, lib=str(library))
        lines = {name: text.split("\n") for name, text in sources}
        for stage, heading in (
            (PARSE, "sources that do not parse"),
            ("referential", "unresolved references"),
        ):
            found = [
                f"{finding.unit}:{finding.line}:"
                f"{character_column(lines[finding.unit], finding.line, finding.col)}: "
                f"{finding.message}"
                for finding in findings
                if finding.stage == stage
            ]
            if found:
                raise ToolkitError(f"{heading}:\n" + "\n".join(found))
        session = sysmlv2.Session.from_sources(sources)
        session.load_library(str(library))
        collisions = requirement_collisions(session, configuration)
        if collisions:
            raise RequirementCollisionError(collisions)
        elements: list[dict[str, Any]] = json.loads(session.to_full_json())
        verdicts = [
            ClaimVerdict(session.element_id(claim.element), claim.verdict)
            for claim in session.satisfaction_claims()
        ]
    except sysmlv2.Error as error:
        raise ToolkitError(str(error)) from error
    return Export(elements, verdicts)


def plantuml_views(
    project: Iterable[tuple[str, str]],
    library: Path,
    packaged: Iterable[tuple[str, str]] = (),
) -> dict[str, str]:
    """Return the PlantUML text of each view of :data:`VIEWS` over the whole of a project.

    The arguments are those of :func:`export_texts`.

    Returns:
        The text the toolkit renders for each view, by the view's name, in
        the order of :data:`VIEWS`. A view the model has no content for is
        the text of an empty diagram.

    Raises:
        ToolkitError: A source does not parse, or the toolkit cannot render a view.
    """
    sources = sorted([*project, *packaged])
    try:
        session = sysmlv2.Session.from_sources(sources)
        session.load_library(str(library))
        return {view: session.to_plantuml(view=view) for view in VIEWS}
    except sysmlv2.Error as error:
        raise ToolkitError(str(error)) from error


def export(
    root: Path,
    paths: Iterable[Path],
    library: Path,
    packaged: Iterable[tuple[str, str]] = (),
) -> Export:
    """Return the toolkit's full interchange JSON for a project's sources and the
    verdict of each ``satisfy`` usage in them.

    Each source is read as UTF-8, without a leading byte order mark and with its
    line ends folded to LF, and named by :func:`source_name`, so a project
    derives the same element identifiers from any checkout location.

    Args:
        root: The project's root directory.
        paths: The project's ``.sysml`` and ``.kerml`` files, each under ``root``.
        library: The standard library directory (``sysml.library``) to resolve against.
        packaged: ``(source name, text)`` pairs of library packages the Weft
            package ships, such as ``weft.profile.source()``, each under the
            fixed name it gives.

    Returns:
        The elements, and the verdict ``verify`` gives each ``satisfy`` usage,
        named by the usage's ``@id``.

    Raises:
        ValueError: A path is not under ``root``, or a project source has the
            name of a packaged source.
        ToolkitError: A source does not parse, the toolkit reports a reference
            it cannot resolve, or the toolkit fails.
    """
    project = [(source_name(root, path), path.read_text(encoding="utf-8-sig")) for path in paths]
    return export_texts(project, library, packaged)


def full_json(
    root: Path,
    paths: Iterable[Path],
    library: Path,
    packaged: Iterable[tuple[str, str]] = (),
) -> list[dict[str, Any]]:
    """Return the toolkit's full interchange JSON for a project's sources.

    The arguments and errors are those of :func:`export`.

    Returns:
        One object per element of the project's sources.
    """
    return export(root, paths, library, packaged).elements
