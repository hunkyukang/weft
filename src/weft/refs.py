"""Resolve a project's recorded refs and read its files at a commit, from a git checkout.

Every function reads the local repository through the ``git`` executable and
makes no network request.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from fnmatch import fnmatchcase
from pathlib import Path

from weft.configuration import BRANCH_TABLE, COMMIT_KEY, TAG_TABLE, RecordedRef, ref_setting

REMOTE = "origin"
RECURSIVE_WILDCARD = "**"
SYMBOLIC_LINK_MODE = "120000"
FILE_MODES = frozenset({"100644", "100755"})


class RefError(ValueError):
    """A recorded ref or a source cannot be read from the checkout, or a baseline tag
    resolves elsewhere.
    """


class GitError(RefError):
    """git exits with a nonzero status."""

    stderr: str
    """What git wrote to its standard error, without the whitespace at its ends."""

    def __init__(self, message: str, stderr: str) -> None:
        super().__init__(message)
        self.stderr = stderr


class NoSources(RefError):
    """No source pattern selects a file at a commit."""


def git(
    root: Path, *arguments: str, index: Path | None = None, untranslated: bool = False
) -> bytes:
    """Return the standard output of ``git -C root <arguments>``.

    Args:
        root: The directory git runs in.
        arguments: The arguments after ``git -C root``.
        index: The index file git reads and writes in place of the
            repository's, or ``None`` for the repository's.
        untranslated: Whether git writes its messages in English whatever the
            process's locale is.

    Raises:
        GitError: ``git`` exits with a nonzero status; the message holds its
            standard error.
        RefError: ``git`` is not on the path.
    """
    environment = dict(os.environ)
    if index is not None:
        environment["GIT_INDEX_FILE"] = str(index)
    if untranslated:
        environment["LC_ALL"] = "C"
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), *arguments],
            capture_output=True,
            check=False,
            env=environment,
        )
    except FileNotFoundError as error:
        raise RefError("git is not on the path") from error
    if completed.returncode != 0:
        stderr = completed.stderr.decode("utf-8", errors="replace").strip()
        raise GitError(f"git {' '.join(arguments)} failed in {root}: {stderr}", stderr)
    return completed.stdout


def candidate_names(ref: RecordedRef) -> list[str]:
    """Return the full ref names ``ref`` is looked up as, in order.

    A tag is ``refs/tags/{name}``. A branch is ``refs/heads/{name}``, then
    ``refs/remotes/origin/{name}`` for a checkout that has no local branch of
    that name.
    """
    if ref.kind == BRANCH_TABLE:
        return [ref.full_name, f"refs/remotes/{REMOTE}/{ref.name}"]
    return [ref.full_name]


def commit_named(root: Path, name: str) -> str | None:
    """Return the full hash of the commit the full ref name ``name`` names, or ``None``.

    Raises:
        RefError: ``git`` is not on the path.
    """
    try:
        output = git(root, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
    except RefError as error:
        if isinstance(error.__cause__, FileNotFoundError):
            raise
        return None
    return output.decode("ascii").strip()


def resolve(root: Path, ref: RecordedRef) -> str:
    """Return the full hash of the commit ``ref`` resolves to in the checkout at ``root``.

    The ref resolves under the first name :func:`candidate_names` returns
    that names a commit.

    Raises:
        RefError: No candidate name names a commit, or the ref is a tag whose
            configuration records another commit; the message names the
            names looked up, and for a tag the setting, the recorded commit,
            and the commit the tag resolves to.
    """
    names = candidate_names(ref)
    commit = next(filter(None, (commit_named(root, name) for name in names)), None)
    if commit is None:
        raise RefError(f"no commit in {root} is named {' or '.join(names)}")
    if ref.commit is not None and commit != ref.commit:
        raise RefError(
            f"{ref_setting(TAG_TABLE, ref.name, COMMIT_KEY)} records {ref.commit}, "
            f"but {ref.full_name} resolves to {commit}"
        )
    return commit


def matches(path: str, pattern: str) -> bool:
    """Return whether ``path`` matches ``pattern`` segment by segment.

    Both are ``/``-separated; each segment of ``pattern`` is an
    :func:`fnmatch.fnmatchcase` pattern, so ``*`` never matches a ``/``, and
    ``path`` has as many segments as ``pattern``.
    """
    segments, wanted = path.split("/"), pattern.split("/")
    return len(segments) == len(wanted) and all(map(fnmatchcase, segments, wanted))


def utf8(data: bytes, what: str) -> str:
    """Return ``data`` decoded as UTF-8.

    Raises:
        RefError: ``data`` is not UTF-8; the message names ``what``.
    """
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise RefError(f"{what} is not UTF-8") from error


def source_text(blob: bytes, name: str) -> str:
    """Return a source's text as ``weft.toolkit.export`` reads a file.

    The text is decoded as UTF-8 without a leading byte order mark, and its
    line ends are folded to LF.

    Raises:
        RefError: The blob is not UTF-8.
    """
    try:
        text = blob.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise RefError(f"{name} is not UTF-8") from error
    return text.replace("\r\n", "\n").replace("\r", "\n")


def tree_modes(root: Path, commit: str) -> dict[str, str]:
    """Return the mode of every file in the tree of ``commit``, keyed by its full path.

    A path is decoded as UTF-8 with ``surrogateescape``, so a path that is not
    UTF-8 keeps its bytes as lone surrogates.

    Raises:
        RefError: The commit cannot be read.
    """
    listing = git(root, "ls-tree", "-r", "-z", "--full-tree", commit)
    modes = {}
    for entry in filter(None, listing.split(b"\0")):
        header, path = entry.split(b"\t", 1)
        modes[path.decode("utf-8", "surrogateescape")] = header.split(b" ", 1)[0].decode("ascii")
    return modes


def index_modes(root: Path) -> dict[str, str]:
    """Return the mode of every file in the index of the working tree that holds ``root``.

    Paths are full paths from the top level, decoded as :func:`tree_modes`
    decodes them.

    Raises:
        RefError: ``root`` is not in a git working tree.
    """
    listing = git(root, "ls-files", "-s", "-z", "--full-name", ":/")
    modes = {}
    for entry in filter(None, listing.split(b"\0")):
        header, path = entry.split(b"\t", 1)
        modes[path.decode("utf-8", "surrogateescape")] = header.split(b" ", 1)[0].decode("ascii")
    return modes


def check_tracked_file(top: Path, modes: Mapping[str, str], path: str) -> None:
    """Refuse a tracked path that is not a regular file in the index and in the working tree.

    Args:
        top: The top level of the working tree, resolved.
        modes: The index's modes, as :func:`index_modes` returns them.
        path: A path ``modes`` holds.

    Raises:
        RefError: ``path`` is not a regular file in the index, is a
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


def root_prefix(root: Path) -> str:
    """Return the path of ``root`` from the top level of its git working tree.

    Returns:
        The ``/``-separated path with a trailing ``/``, or ``""`` when ``root``
        is the top level.

    Raises:
        RefError: ``root`` is not in a git working tree, or its path is not UTF-8.
    """
    return utf8(git(root, "rev-parse", "--show-prefix"), f"the path of {root}").strip()


def source_names(paths: Iterable[str], prefix: str, patterns: Sequence[str]) -> list[str]:
    """Return the source names that ``patterns`` select among ``paths``.

    Args:
        paths: Full paths from the top level of the repository.
        prefix: The project root's path from the top level, as
            :func:`root_prefix` returns it.
        patterns: ``/``-separated patterns relative to the project root,
            matched as :func:`matches` states.

    Returns:
        The path of each selected file relative to the project root, in name order.

    Raises:
        RefError: A pattern contains ``**``.
    """
    recursive = [pattern for pattern in patterns if RECURSIVE_WILDCARD in pattern]
    if recursive:
        raise RefError(f"the source patterns {recursive} contain {RECURSIVE_WILDCARD}")
    return sorted(
        path[len(prefix) :]
        for path in paths
        if path.startswith(prefix) and any(matches(path[len(prefix) :], p) for p in patterns)
    )


def sources_at(root: Path, commit: str, patterns: Sequence[str]) -> list[tuple[str, str]]:
    """Return the project's sources as they are at ``commit``.

    Args:
        root: The project's root directory, inside a git working tree.
        commit: The commit to read.
        patterns: ``/``-separated patterns, relative to ``root``, that select
            the project's source files, such as ``models/*.sysml``.

    Returns:
        ``(source name, text)`` pairs in name order, each named by its path
        relative to ``root``, for ``weft.toolkit.export_texts``.

    Raises:
        RefError: A pattern contains ``**``; ``root`` is not in a git working
            tree; the commit cannot be read; the path or the contents of a
            selected file is not UTF-8; or a selected file is a symbolic link.
        NoSources: No pattern selects a file.
    """
    prefix = root_prefix(root)
    modes = tree_modes(root, commit)
    names = source_names(modes, prefix, patterns)
    if not names:
        raise NoSources(f"no file at {commit} under {root} matches {list(patterns)}")
    for name in names:
        utf8(name.encode("utf-8", "surrogateescape"), f"the path {name!r} at {commit}")
        if modes[f"{prefix}{name}"] == SYMBOLIC_LINK_MODE:
            raise RefError(f"the source {name!r} at {commit} is a symbolic link")
    return [
        (name, source_text(git(root, "cat-file", "blob", f"{commit}:{prefix}{name}"), name))
        for name in names
    ]


def blob(root: Path, commit: str, path: str) -> bytes:
    """Return the contents of the file ``path`` at ``commit``.

    Raises:
        RefError: The commit or the file cannot be read.
    """
    return git(root, "cat-file", "blob", f"{commit}:{path}")


def entry_at(root: Path, commit: str, path: str) -> tuple[str, str] | None:
    """Return the mode and the object id of the entry at ``path`` in the tree of ``commit``.

    Args:
        root: A directory inside the git working tree.
        commit: The commit to read.
        path: The entry's ``/``-separated path from the top level of the repository.

    Returns:
        ``(mode, object id)``, or ``None`` when the tree of ``commit`` holds no
        entry at ``path``.

    Raises:
        RefError: The commit cannot be read.
    """
    listing = git(root, "--literal-pathspecs", "ls-tree", "-z", "--full-tree", commit, "--", path)
    for entry in filter(None, listing.split(b"\0")):
        header, name = entry.split(b"\t", 1)
        if name.decode("utf-8", "surrogateescape") == path:
            mode, _, object_id = header.decode("ascii").split(" ")
            return mode, object_id
    return None


def writes_only_the_index_file(hooks: Path) -> tuple[str, ...]:
    """Return the ``git`` options that keep a command run against a temporary index
    from writing a shared index, an untracked cache, or a file monitor's state, and
    that run hooks only from the empty directory ``hooks``.
    """
    return (
        "-c",
        "core.splitIndex=false",
        "-c",
        "core.untrackedCache=false",
        "-c",
        "core.fsmonitor=false",
        "-c",
        f"core.hooksPath={hooks}",
    )


def staged_entries(
    top: Path, commit: str | None, paths: Sequence[str]
) -> dict[str, tuple[str, str]]:
    """Return the mode and object id ``git add`` would give the working tree's file at
    each of ``paths`` in an index read from the tree of ``commit``.

    The index is a temporary file outside the repository, the files are added
    with ``git update-index --info-only``, and the repository's hooks do not
    run, so neither the repository's index nor its object store is written.

    Args:
        top: The top level of the git working tree.
        commit: The commit whose tree the index is read from, or ``None`` for
            an empty index.
        paths: Each file's ``/``-separated path from ``top``, at least one.

    Returns:
        ``(mode, object id)`` by path.

    Raises:
        RefError: ``git`` cannot read the tree of ``commit`` or add a file.
    """
    with tempfile.TemporaryDirectory() as directory:
        index = Path(directory) / "index"
        hooks = Path(directory) / "hooks"
        hooks.mkdir()
        options = writes_only_the_index_file(hooks)
        if commit is not None:
            git(top, *options, "read-tree", commit, index=index)
        git(
            top,
            *options,
            "update-index",
            "--add",
            "--replace",
            "--info-only",
            "--",
            *paths,
            index=index,
        )
        listing = git(
            top,
            *options,
            "--literal-pathspecs",
            "ls-files",
            "--stage",
            "-z",
            "--full-name",
            "--",
            *paths,
            index=index,
        )
    entries = {}
    for entry in filter(None, listing.split(b"\0")):
        header, path = entry.split(b"\t", 1)
        mode, object_id, _ = header.decode("ascii").split(" ")
        entries[path.decode("utf-8", "surrogateescape")] = (mode, object_id)
    return entries


def staged_entry(top: Path, commit: str | None, path: str) -> tuple[str, str]:
    """Return the mode and object id :func:`staged_entries` gives the file at ``path``.

    Raises:
        RefError: As :func:`staged_entries` states.
    """
    return staged_entries(top, commit, [path])[path]


def file_at(root: Path, commit: str, path: str) -> bytes | None:
    """Return the contents of the file at ``path`` in the tree of ``commit``, or ``None``.

    Args:
        root: A directory inside the git working tree.
        commit: The commit to read.
        path: The file's ``/``-separated path from the top level of the repository.

    Returns:
        The contents, or ``None`` when the tree of ``commit`` holds no entry at ``path``.

    Raises:
        RefError: The commit cannot be read, or the entry at ``path`` is a
            symbolic link, a directory, or a submodule.
    """
    entry = entry_at(root, commit, path)
    if entry is None:
        return None
    mode, _ = entry
    if mode not in FILE_MODES:
        raise RefError(f"{path} at {commit} is not a regular file (mode {mode})")
    return blob(root, commit, path)


def files_at(root: Path, commit: str, patterns: Sequence[str]) -> list[tuple[str, bytes]]:
    """Return the files that ``patterns`` select in the tree of ``commit``.

    Args:
        root: A directory inside the git working tree.
        commit: The commit to read.
        patterns: ``/``-separated patterns from the top level of the
            repository, matched as :func:`matches` states.

    Returns:
        ``(path, contents)`` pairs in path order.

    Raises:
        RefError: The commit cannot be read, a selected file is not a regular
            file, or no pattern selects a file.
    """
    modes = tree_modes(root, commit)
    paths = sorted(path for path in modes if any(matches(path, pattern) for pattern in patterns))
    if not paths:
        raise RefError(f"no file at {commit} matches {list(patterns)}")
    for path in paths:
        if modes[path] not in FILE_MODES:
            raise RefError(f"{path} at {commit} is not a regular file (mode {modes[path]})")
    return [(path, blob(root, commit, path)) for path in paths]


def in_no_repository(directory: Path) -> bool:
    """Return whether ``directory`` is in no git repository.

    The answer is false when ``directory`` or a directory above it holds an
    entry ``.git``, a file that names a missing repository included, and when
    git fails for any reason but finding no repository.
    """
    if any(os.path.lexists(holder / ".git") for holder in (directory, *directory.parents)):
        return False
    try:
        git(directory, "rev-parse", "--git-dir", untranslated=True)
    except GitError as error:
        return error.stderr.startswith("fatal: not a git repository")
    except RefError:
        return False
    return False


def top_level(root: Path) -> Path:
    """Return the top level of the git working tree that holds ``root``.

    Raises:
        RefError: ``root`` is not in a git working tree.
    """
    return Path(utf8(git(root, "rev-parse", "--show-toplevel"), f"the top level of {root}").strip())
