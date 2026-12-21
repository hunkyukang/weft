"""Derive the version of each recorded ref from the commit it resolves to (decision 0010).

Each ref is derived with the configuration and the project's policy shapes as
they are at the ref's commit. When the commit holds no configuration file at
the project's configuration path, the working tree's configuration and policy
shapes are used, and the version records it. :func:`derive_refs` also takes
each ref's sources and profile use from the ``[model]`` table at the ref's
commit (decision 0021).
"""

from __future__ import annotations

import os
import shlex
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from rdflib import Graph

from weft.configuration import (
    Configuration,
    ConfigurationError,
    ModelSettings,
    RecordedRef,
    parse_configuration,
    shapes_setting,
)
from weft.holons import Version, WorkingTreeConfiguration
from weft.normative import derive, element_iris
from weft.projection import project
from weft.refs import (
    FILE_MODES,
    NoSources,
    RefError,
    commit_named,
    entry_at,
    file_at,
    files_at,
    git,
    index_modes,
    matches,
    resolve,
    root_prefix,
    source_names,
    source_text,
    sources_at,
    staged_entry,
    top_level,
    utf8,
)
from weft.settings import Selection, library_configurations, packaged_sources
from weft.toolkit import Export, export_texts


def caseless(path: str) -> str:
    """Return ``path`` with its letter case and its Unicode normalization folded."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", path).casefold())


def check_tracked_file(top: Path, modes: Mapping[str, str], path: str) -> None:
    """Refuse a tracked path that is not a regular file in the index and in the working tree.

    Args:
        top: The top level of the working tree, resolved.
        modes: The index's modes, as ``weft.refs.index_modes`` returns them.
        path: A path ``modes`` holds.

    Raises:
        weft.refs.RefError: ``path`` is not a regular file in the index, is a
            symbolic link or lies under one in the working tree, is missing
            from the working tree, or is not a regular file there.
    """
    located = top / path
    if modes[path] not in FILE_MODES:
        raise RefError(
            f"{path} in the working tree at {top} is not a regular file (index mode {modes[path]})"
        )
    if Path(os.path.realpath(located)) != located:
        raise RefError(f"{path} in the working tree at {top} is a symbolic link or lies under one")
    if not os.path.lexists(located):
        raise RefError(f"{path} is tracked but missing from the working tree at {top}")
    if not located.is_file():
        raise RefError(f"{path} in the working tree at {top} is not a regular file")


def configuration_path(root: Path, configuration_file: str | Path) -> str:
    """Return the ``/``-separated path at which git tracks the project's ``weft.toml``.

    ``configuration_file`` is followed one segment at a time, and the
    location it reaches is made relative to the top level and looked up
    among the paths the index holds by exact match. Directories outside the
    working tree are resolved as the operating system resolves them; a path
    that names a directory inside the working tree through a symbolic link
    is refused.
    The path returned is therefore the one git reads at each commit. An
    untracked file is refused, as the working tree fallback reads only
    tracked files.

    Args:
        root: A directory inside the project's git working tree.
        configuration_file: The path of the working tree's ``weft.toml``,
            absolute or relative to the top level of the repository.

    Returns:
        The path the index holds the file at, relative to the top level.

    Raises:
        weft.refs.RefError: ``root`` is not in a git working tree;
            ``configuration_file`` lies outside it or names no file the
            index holds; the index holds the path only in another letter
            case or Unicode normalization, and the message names the
            index's spelling; or the file is refused as
            :func:`check_tracked_file` states; or the path names a directory
            inside the working tree through a symbolic link. Each message
            names ``configuration_file``.
    """
    top = top_level(root).resolve()
    given = Path(configuration_file)
    named = f"the configuration file {str(configuration_file)!r}"
    candidate = given if given.is_absolute() else top / given
    located = Path(candidate.anchor)
    for index, segment in enumerate(candidate.parts[1:], start=2):
        following = located / segment
        if segment == "..":
            located = located.parent
        elif index == len(candidate.parts):
            located = following
        elif not located.is_relative_to(top):
            located = Path(os.path.realpath(following))
        elif os.path.islink(following):
            raise RefError(
                f"{named} passes through {following.relative_to(top).as_posix()}, a symbolic "
                f"link in the working tree at {top}; git does not follow links when it reads "
                "a commit's files"
            )
        else:
            located = following
    untracked = RefError(
        f"{named} names no file git tracks in the working tree at {top}; a relative "
        "path is read from that top level"
    )
    if not located.is_relative_to(top):
        raise untracked
    path = located.relative_to(top).as_posix()
    modes = index_modes(root)
    if path not in modes:
        spellings = sorted(tracked for tracked in modes if caseless(tracked) == caseless(path))
        if spellings:
            raise RefError(
                f"{named} is {path} from the top level of the working tree at {top}, which "
                f"git tracks only as {', '.join(spellings)}; git reads a commit's files only "
                "at the paths the index holds"
            )
        raise untracked
    try:
        check_tracked_file(top, modes, path)
    except RefError as error:
        raise RefError(f"{named} is refused: {error}") from error
    return path


def configuration_at(
    root: Path, commit: str, configuration_file: str | Path, libraries: Sequence[Path] = ()
) -> Configuration | None:
    """Return the project's configuration as it is at ``commit``.

    Args:
        root: A directory inside the project's git working tree.
        commit: The commit to read.
        configuration_file: The path of the working tree's ``weft.toml``, as
            :func:`configuration_path` takes it. The file is read at
            ``commit`` at the path it has in the working tree.
        libraries: The configuration files of the library packages the
            project uses, read from the installed package, as
            ``weft.configuration.read_configuration`` takes them.

    Returns:
        The configuration, or ``None`` when the tree of ``commit`` holds no
        file at that path.

    Raises:
        weft.refs.RefError: ``configuration_file`` is refused as
            :func:`configuration_path` states, the commit cannot be read,
            or the entry at ``commit`` is not a regular file or not UTF-8.
        weft.configuration.ConfigurationError: The configuration is invalid; the
            message names the file as ``{commit}:{path}``.
    """
    path = configuration_path(root, configuration_file)
    data = file_at(root, commit, path)
    if data is None:
        return None
    name = f"{commit}:{path}"
    return parse_configuration(
        (name, utf8(data, name)),
        *((str(path), path.read_text(encoding="utf-8")) for path in libraries),
    )


def working_tree_configuration(
    root: Path, configuration_file: str | Path
) -> WorkingTreeConfiguration:
    """Return the working tree's ``weft.toml`` as git identifies it.

    Args:
        root: A directory inside the project's git working tree.
        configuration_file: The path of the working tree's ``weft.toml``, as
            :func:`configuration_path` takes it.

    Returns:
        The object id ``weft.refs.staged_entry`` gives the file against
        ``HEAD``'s tree, the commit ``HEAD`` names, and whether the mode and
        object id ``weft.refs.staged_entry`` gives differ from ``HEAD``'s
        entry at the file's path.

    Raises:
        weft.refs.RefError: ``configuration_file`` is refused as
            :func:`configuration_path` states, or git cannot read ``HEAD``'s
            tree or stage the file.
    """
    path = configuration_path(root, configuration_file)
    head = commit_named(root, "HEAD")
    mode, staged = staged_entry(top_level(root), head, path)
    at_head = None if head is None else entry_at(root, head, path)
    return WorkingTreeConfiguration(staged, head, at_head != (mode, staged))


def parsed_shapes(files: Iterable[tuple[str, bytes]]) -> Graph:
    """Return the union of Turtle files, each given as ``(name, contents)``.

    Raises:
        weft.configuration.ConfigurationError: A file is not Turtle; the message
            names it and the setting that selects it.
    """
    graph = Graph()
    for name, data in files:
        try:
            graph.parse(data=data, format="turtle", publicID=name)
        except Exception as error:
            raise ConfigurationError(
                f"{name}, which {shapes_setting()} selects, is not Turtle: {error}"
            ) from error
    return graph


def working_tree_files(root: Path, patterns: Sequence[str]) -> list[tuple[str, bytes]]:
    """Return the tracked files ``patterns`` select, with their working tree contents.

    Patterns are relative to the top level of the working tree and matched as
    ``weft.refs.matches`` states, against the paths the index holds, so an
    untracked or ignored file is never selected.

    Raises:
        weft.refs.RefError: ``root`` is not in a git working tree; no
            pattern selects a file; or a selected file is not a regular file
            in the index, is a symbolic link or lies under one in the working
            tree, is missing from the working tree, or is not a regular file
            there.
    """
    top = top_level(root).resolve()
    modes = index_modes(root)
    paths = sorted(path for path in modes if any(matches(path, pattern) for pattern in patterns))
    if not paths:
        raise RefError(f"no tracked file in the working tree at {top} matches {list(patterns)}")
    for path in paths:
        check_tracked_file(top, modes, path)
    return [(path, (top / path).read_bytes()) for path in paths]


def untracked_sources(root: Path, patterns: Sequence[str]) -> list[str]:
    """Return the files under ``root`` that git neither tracks nor ignores and
    that ``patterns`` select as :func:`working_tree_sources` selects tracked files.

    Returns:
        Each file's ``/``-separated path from the top level, in path order.

    Raises:
        weft.refs.RefError: A pattern contains ``**``, or ``root`` is not in a
            git working tree.
    """
    prefix = root_prefix(root)
    listing = git(root, "ls-files", "--others", "--exclude-standard", "-z", "--full-name", ":/")
    paths = [path.decode("utf-8", "surrogateescape") for path in listing.split(b"\0") if path]
    return [
        f"{prefix}{name}".encode("utf-8", "surrogateescape").decode("utf-8", "replace")
        for name in source_names(paths, prefix, patterns)
    ]


def working_tree_sources(root: Path, patterns: Sequence[str]) -> list[tuple[str, bytes]]:
    """Return the project's sources as they are in the working tree.

    The sources are selected and named as ``weft.refs.sources_at`` selects
    and names them at a commit, from the files the index tracks under
    ``root`` in place of a commit's tree, so an untracked or ignored file is
    never selected.

    Args:
        root: The project's root directory, inside a git working tree.
        patterns: ``/``-separated patterns, relative to ``root``, that select
            the project's source files.

    Returns:
        ``(source name, contents)`` pairs in name order, each named by its
        path relative to ``root``, with the bytes read from the working tree.

    Raises:
        weft.refs.RefError: A pattern contains ``**``; ``root`` is not in a
            git working tree; the path of a selected file is not UTF-8; no
            pattern selects a tracked file, in which case the message gives
            the ``git add`` that tracks the untracked files the patterns
            select; or a selected file is refused as
            :func:`check_tracked_file` states.
    """
    top = top_level(root).resolve()
    prefix = root_prefix(root)
    modes = index_modes(root)
    names = source_names(modes, prefix, patterns)
    if not names:
        message = (
            f"no tracked file under {root} in the working tree at {top} matches {list(patterns)}"
        )
        untracked = untracked_sources(root, patterns)
        if untracked:
            message += (
                "; git does not track the files the patterns select: "
                f"run `git add -- {shlex.join(untracked)}` in {top}"
            )
        raise RefError(message)
    for name in names:
        utf8(name.encode("utf-8", "surrogateescape"), f"the path {name!r} in the working tree")
        check_tracked_file(top, modes, f"{prefix}{name}")
    return [(name, (top / f"{prefix}{name}").read_bytes()) for name in names]


def policy_at(root: Path, commit: str | None, configuration: Configuration) -> Graph | None:
    """Return the project's policy shapes that ``configuration`` selects.

    Args:
        root: A directory inside the project's git working tree.
        commit: The commit to read the shapes at, or ``None`` to read them from
            the working tree.
        configuration: The configuration whose ``shapes`` patterns select the files.

    Returns:
        The union of the selected Turtle files, or ``None`` when the
        configuration selects none.

    Raises:
        weft.refs.RefError: A file cannot be read, or no pattern selects one.
        weft.configuration.ConfigurationError: A selected file is not Turtle.
    """
    if not configuration.shapes:
        return None
    if commit is None:
        return parsed_shapes(working_tree_files(root, configuration.shapes))
    return parsed_shapes(files_at(root, commit, configuration.shapes))


class Derivation(NamedTuple):
    """The project's sources at a commit, derived and not projected."""

    exported: Export
    """What the toolkit gives for the sources."""
    normative: Graph
    """The normative graph."""
    configuration: Configuration
    """The configuration the sources were derived with."""
    configured_at: str | None
    """As :attr:`weft.holons.Version.configured_at`."""
    policy: Graph | None
    """As :attr:`weft.holons.Version.policy`."""
    working_tree: WorkingTreeConfiguration | None
    """As :attr:`weft.holons.Version.working_tree`."""


def derive_at(
    root: Path,
    commit: str,
    patterns: Sequence[str],
    library: Path,
    configuration: Configuration,
    configuration_file: str | Path,
    packaged: Iterable[tuple[str, str]] = (),
    libraries: Sequence[Path] = (),
) -> Derivation:
    """Derive the normative graph of the project's sources at ``commit`` as
    :func:`derive_version` derives it, without the projection.

    The arguments and the errors are those of :func:`derive_version`.
    """
    own = configuration_at(root, commit, configuration_file, libraries)
    used = configuration if own is None else own
    configured_at = None if own is None else commit
    working_tree = working_tree_configuration(root, configuration_file) if own is None else None
    texts = sources_at(root, commit, patterns)
    policy = policy_at(root, configured_at, used)
    exported = export_texts(texts, library, packaged, used)
    normative = derive(exported.elements, used)
    return Derivation(exported, normative, used, configured_at, policy, working_tree)


def projected(ref: RecordedRef, commit: str, derivation: Derivation) -> Version:
    """Return the version of ``ref`` at ``commit`` with the projection of ``derivation``."""
    used = derivation.configuration
    iris = element_iris(derivation.exported.elements, used)
    projection = project(
        derivation.normative, derivation.exported.verdicts, iris, used.project_base()
    )
    return Version(
        ref,
        commit,
        derivation.normative,
        projection,
        used,
        derivation.configured_at,
        derivation.policy,
        derivation.working_tree,
    )


def derive_version(
    root: Path,
    ref: RecordedRef,
    commit: str,
    patterns: Sequence[str],
    library: Path,
    configuration: Configuration,
    configuration_file: str | Path,
    packaged: Iterable[tuple[str, str]] = (),
    libraries: Sequence[Path] = (),
) -> Version:
    """Derive the normative graph and the projection of the project's sources at ``commit``.

    The derivation uses the configuration and the policy shapes at
    ``commit``, or, when ``commit`` holds no file at ``configuration_file``,
    ``configuration`` and the policy shapes it selects among the files the
    index tracks, read from the working tree. In that case the version
    records the working tree's configuration file as
    :func:`working_tree_configuration` identifies it.

    Args:
        root: The project's root directory, inside a git working tree.
        ref: The recorded ref ``commit`` resolved from.
        commit: The full hash of the commit to read the sources at.
        patterns: The patterns that select the project's sources, as
            ``weft.refs.sources_at`` reads them.
        library: The standard library directory.
        configuration: The project's configuration, read from the working tree.
        configuration_file: The path of the working tree's ``weft.toml``, as
            :func:`configuration_path` takes it.
        packaged: Library packages the Weft package ships, as for
            ``weft.toolkit.export``.
        libraries: The configuration files of the library packages the
            project uses, as for :func:`configuration_at`.

    Returns:
        The version of ``ref`` at ``commit``.

    Raises:
        weft.refs.RefError: ``configuration_file`` is refused as
            :func:`configuration_path` states; the sources, the
            configuration, or the policy shapes cannot be read at
            ``commit``; the policy shapes cannot be read from the working
            tree, as :func:`working_tree_files` states; or the working tree's
            configuration file cannot be identified, as
            :func:`working_tree_configuration` states.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources.
        weft.configuration.ConfigurationError: The configuration at ``commit``
            is invalid, a base the derivation needs is not set, or a policy
            shapes file is not Turtle.
        weft.normative.DerivationError: The derivation fails.
    """
    return projected(
        ref,
        commit,
        derive_at(
            root, commit, patterns, library, configuration, configuration_file, packaged, libraries
        ),
    )


class WorkingTreeDerivation(NamedTuple):
    """The project's sources as they are in the working tree, derived."""

    normative: Graph
    """The normative graph."""
    policy: Graph | None
    """The project's policy shapes the working tree's configuration selects, or
    ``None`` when it selects none."""


def derive_working_tree(
    root: Path,
    patterns: Sequence[str],
    library: Path,
    configuration: Configuration,
    packaged: Iterable[tuple[str, str]] = (),
) -> WorkingTreeDerivation:
    """Derive the normative graph of the project's sources as they are in the working tree.

    The sources are those :func:`working_tree_sources` selects, read as
    ``weft.refs.source_text`` reads a source, so the derivation mints the
    identifiers :func:`derive_version` mints from the same text at a commit.
    The policy shapes are those ``configuration`` selects among the files the
    index tracks, read from the working tree.

    Args:
        root: The project's root directory, inside a git working tree.
        patterns: The patterns, relative to ``root``, that select the
            project's sources.
        library: The standard library directory.
        configuration: The project's configuration, read from the working tree.
        packaged: Library packages the Weft package ships, as for
            ``weft.toolkit.export``.

    Returns:
        The normative graph and the project's policy shapes.

    Raises:
        weft.refs.RefError: The sources are refused as
            :func:`working_tree_sources` states, a source is not UTF-8, or
            the policy shapes cannot be read as :func:`working_tree_files`
            states.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources.
        weft.configuration.ConfigurationError: A base the derivation needs is
            not set, or a policy shapes file is not Turtle.
        weft.normative.DerivationError: The derivation fails.
        ValueError: A project source has the name of a packaged source.
    """
    texts = [(name, source_text(data, name)) for name, data in working_tree_sources(root, patterns)]
    policy = policy_at(root, None, configuration)
    exported = export_texts(texts, library, packaged, configuration)
    return WorkingTreeDerivation(derive(exported.elements, configuration), policy)


def derive_versions(
    root: Path,
    configuration: Configuration,
    configuration_file: str | Path,
    patterns: Sequence[str],
    library: Path,
    packaged: Iterable[tuple[str, str]] = (),
    libraries: Sequence[Path] = (),
) -> list[Version]:
    """Derive every ref the configuration records, in the configuration's order.

    ``configuration`` is the project's configuration read from the working
    tree; its recorded refs are the refs derived. Every ref is resolved
    before any is derived, so a baseline tag that resolves to a commit other
    than the one the configuration records fails the derivation before the
    toolkit runs. The arguments and the other errors are those of
    :func:`derive_version`.

    Returns:
        One version per recorded ref.

    Raises:
        weft.refs.RefError: ``configuration_file`` is refused as
            :func:`configuration_path` states, a ref does not resolve, or a
            tag resolves to a commit other than the one the configuration
            records.
    """
    packaged = list(packaged)
    path = configuration_path(root, configuration_file)
    commits = [(ref, resolve(root, ref)) for ref in configuration.refs]
    return [
        derive_version(
            root,
            ref,
            commit,
            patterns,
            library,
            configuration,
            path,
            packaged,
            libraries,
        )
        for ref, commit in commits
    ]


def settled_model(
    own: Configuration | None,
    root: Path,
    commit: str,
    selection: Selection,
    configuration: Configuration,
    configuration_file: str | Path,
) -> ModelSettings:
    """Return the model settings of :func:`model_at`, given ``own``, the configuration at
    ``commit`` as :func:`configuration_at` returns it.

    Raises:
        weft.configuration.ConfigurationError: As :func:`model_at` states.
        weft.refs.RefError: ``configuration_file`` is refused as
            :func:`configuration_path` states.
    """
    if own is None or own.model is None:
        return selection.over(configuration.model, str(configuration_file))
    return selection.over(own.model, f"{commit}:{configuration_path(root, configuration_file)}")


def model_at(
    root: Path,
    commit: str,
    selection: Selection,
    configuration: Configuration,
    configuration_file: str | Path,
) -> ModelSettings:
    """Return the model settings a ref is derived with at ``commit`` (decision 0021).

    The settings are those of the ``[model]`` table of the configuration at
    ``commit``, or of ``configuration`` when ``commit`` holds no configuration
    file or its file holds no ``[model]`` table, each replaced by the one
    ``selection`` gives.

    Args:
        root: The project's root directory, inside a git working tree.
        commit: The full hash of the commit.
        selection: The model settings the command line gives.
        configuration: The project's configuration, read from the working tree.
        configuration_file: The path of the working tree's ``weft.toml``, as
            :func:`configuration_path` takes it.

    Raises:
        weft.configuration.ConfigurationError: Neither the settings nor
            ``selection`` names a source pattern; the message names the
            configuration that holds the settings. Or the configuration at
            ``commit`` is invalid.
        weft.refs.RefError: ``configuration_file`` is refused as
            :func:`configuration_path` states, or the configuration cannot be
            read at ``commit``.
    """
    own = configuration_at(root, commit, configuration_file)
    return settled_model(own, root, commit, selection, configuration, configuration_file)


def derive_ref_at(
    root: Path,
    commit: str,
    selection: Selection,
    library: Path,
    configuration: Configuration,
    configuration_file: str | Path,
) -> Derivation:
    """Derive the normative graph of a ref at ``commit`` as :func:`derive_ref` derives it,
    without the projection.

    The arguments and the errors are those of :func:`derive_ref`.
    """
    own = configuration_at(root, commit, configuration_file)
    model = settled_model(own, root, commit, selection, configuration, configuration_file)
    derivation = derive_at(
        root,
        commit,
        model.sources,
        library,
        configuration,
        configuration_file,
        packaged_sources(model),
        library_configurations(model),
    )
    reads_working_tree_table = (
        own is not None
        and own.model is None
        and configuration.model is not None
        and (selection.sources is None or selection.profile is None)
    )
    if not reads_working_tree_table:
        return derivation
    return derivation._replace(working_tree=working_tree_configuration(root, configuration_file))


def derive_ref(
    root: Path,
    ref: RecordedRef,
    commit: str,
    selection: Selection,
    library: Path,
    configuration: Configuration,
    configuration_file: str | Path,
) -> Version:
    """Derive ``ref`` at ``commit`` with the model settings of that commit (decision 0021).

    The settings are those :func:`model_at` returns. The version is the one
    :func:`derive_version` returns for those sources and the packaged library
    packages those settings use.
    When ``commit`` holds a configuration file with no ``[model]`` table and a
    setting is taken from the ``[model]`` table of ``configuration``, the
    version also records the working tree's configuration file as
    :func:`working_tree_configuration` identifies it.

    Args:
        root: The project's root directory, inside a git working tree.
        ref: The recorded ref ``commit`` resolved from.
        commit: The full hash of the commit to read the sources at.
        selection: The model settings the command line gives.
        library: The standard library directory.
        configuration: The project's configuration, read from the working
            tree as ``weft.settings.read_project`` reads it with ``selection``.
        configuration_file: The path of the working tree's ``weft.toml``, as
            :func:`configuration_path` takes it.

    Raises:
        weft.configuration.ConfigurationError: Neither the settings nor
            ``selection`` names a source pattern; the message names the
            configuration that holds the settings. Otherwise as
            :func:`derive_version` states.
        weft.refs.RefError: As :func:`derive_version` states.
        weft.toolkit.ToolkitError: As :func:`derive_version` states.
        weft.normative.DerivationError: As :func:`derive_version` states.
    """
    return projected(
        ref,
        commit,
        derive_ref_at(root, commit, selection, library, configuration, configuration_file),
    )


def derive_refs(
    root: Path,
    configuration: Configuration,
    configuration_file: str | Path,
    selection: Selection,
    library: Path,
) -> list[Version]:
    """Derive every ref the configuration records as :func:`derive_ref` derives one.

    Every ref is resolved before any is derived, as :func:`derive_versions`
    resolves them. The arguments and the other errors are those of
    :func:`derive_ref`.

    Returns:
        One version per recorded ref, in the configuration's order.

    Raises:
        weft.refs.RefError: ``configuration_file`` is refused as
            :func:`configuration_path` states, a ref does not resolve, or a
            tag resolves to a commit other than the one the configuration
            records.
    """
    path = configuration_path(root, configuration_file)
    commits = [(ref, resolve(root, ref)) for ref in configuration.refs]
    return [
        derive_ref(root, ref, commit, selection, library, configuration, path)
        for ref, commit in commits
    ]


class Skipped(NamedTuple):
    """A recorded ref whose commit holds no model."""

    ref: RecordedRef
    """The ref."""
    commit: str
    """The full hash of the commit the ref resolved to."""
    reason: str
    """Why the commit holds no model: the message of the ``weft.refs.NoSources`` error."""


class RecordedVersions(NamedTuple):
    """The recorded refs that hold a model, derived, and those that hold none."""

    versions: list[Version]
    """One version per recorded ref whose commit holds a model, in the configuration's order."""
    skipped: list[Skipped]
    """The recorded refs whose commits hold none, in the configuration's order."""


def derive_models(
    root: Path,
    configuration: Configuration,
    configuration_file: str | Path,
    selection: Selection,
    library: Path,
) -> RecordedVersions:
    """Derive every ref the configuration records as :func:`derive_refs` does, and skip each
    ref at whose commit the model settings select no source file.

    The arguments and the errors are those of :func:`derive_refs`, except
    that ``weft.refs.NoSources`` is not raised.
    """
    path = configuration_path(root, configuration_file)
    commits = [(ref, resolve(root, ref)) for ref in configuration.refs]
    versions, skipped = [], []
    for ref, commit in commits:
        try:
            versions.append(derive_ref(root, ref, commit, selection, library, configuration, path))
        except NoSources as error:
            skipped.append(Skipped(ref, commit, str(error)))
    return RecordedVersions(versions, skipped)
