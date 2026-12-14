"""Run sysml-toolkit's Python bindings over a project's sources.

Requires the bindings (import name ``sysmlv2``), which ``scripts/build_toolkit.py``
builds from the pinned commit (decision 0002).
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any, NamedTuple

import sysmlv2

from weft.projection import ClaimVerdict

VIEWS = ("tree", "interconnection", "state", "action", "sequence", "case")
"""The views :func:`plantuml_views` renders: each view of the toolkit that covers one
aspect of the model."""


class ToolkitError(RuntimeError):
    """The toolkit cannot produce a project's full interchange JSON."""


class Export(NamedTuple):
    """What the toolkit gives for a project's sources."""

    elements: list[dict[str, Any]]
    """The full interchange JSON, one object per element."""
    verdicts: list[ClaimVerdict]
    """The verdict of every ``satisfy`` usage in the project's sources, in model order."""


def source_name(root: Path, path: Path) -> str:
    """Return the name a source is given to the toolkit: its path relative to ``root``, with ``/``.

    Both paths are made absolute and normalized without following symbolic links,
    and the name keeps the case ``path`` is spelled in.

    Raises:
        ValueError: ``path`` is not under ``root``.
    """
    absolute = Path(os.path.normpath(path.absolute()))
    return absolute.relative_to(os.path.normpath(root.absolute())).as_posix()


def export_texts(
    project: Iterable[tuple[str, str]],
    library: Path,
    packaged: Iterable[tuple[str, str]] = (),
) -> Export:
    """Return what :func:`export` returns for sources given as text.

    Args:
        project: ``(source name, text)`` pairs of the project's sources, each
            named as :func:`source_name` names it, with LF line ends and no
            byte order mark.
        library: The standard library directory (``sysml.library``) to resolve against.
        packaged: ``(source name, text)`` pairs of library packages the Weft
            package ships, as for :func:`export`.

    Raises:
        ValueError: A project source has the name of a packaged source.
        ToolkitError: A source does not parse, the toolkit reports a reference
            it cannot resolve, or the toolkit fails.
    """
    project = list(project)
    packaged = list(packaged)
    clashes = sorted({name for name, _ in project} & {name for name, _ in packaged})
    if clashes:
        raise ValueError(f"project sources {clashes} have the names of packaged sources")
    sources = sorted(project + packaged)
    try:
        unresolved = [
            f"{finding.unit}:{finding.line}:{finding.col}: {finding.message}"
            for finding in sysmlv2.check(sources, lib=str(library))
            if finding.stage == "referential"
        ]
        if unresolved:
            raise ToolkitError("unresolved references:\n" + "\n".join(unresolved))
        session = sysmlv2.Session.from_sources(sources)
        session.load_library(str(library))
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
