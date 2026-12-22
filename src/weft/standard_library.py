"""Find and install the SysML v2 standard library a derivation resolves against (decision 0021).

:func:`resolve` reads only the local file system. :func:`install` makes
network requests, and only ``weft library install`` calls it.
"""

from __future__ import annotations

import os
import sys
import tomllib
from collections.abc import Callable, Mapping
from pathlib import Path, PureWindowsPath

from weft.refs import git

VARIABLE = "WEFT_SYSML_LIBRARY"
"""The environment variable that names the standard library directory."""

REPOSITORY = "https://github.com/Systems-Modeling/SysML-v2-Release"
"""The repository the standard library is checked out from."""

DIRECTORY = "sysml.library"
"""The standard library's directory in :data:`REPOSITORY`."""

NAMED_FILES = ("ScalarValues.kerml", "SysML.sysml")
"""The files of the standard library that :func:`resolve` looks for in a directory."""

SEARCH_DEPTH = 8
"""How many levels below a directory :func:`resolve` looks for :data:`NAMED_FILES`."""

DEEP_OPTION = "--deep-library-search"
"""The command-line option that lifts :data:`SEARCH_DEPTH`."""

DEEP_VARIABLE = "WEFT_SYSML_LIBRARY_DEEP_SEARCH"
"""The environment variable that lifts :data:`SEARCH_DEPTH` when it is ``1``."""

PINS = Path(__file__).with_name("data") / "pins.toml"
"""The packaged copy of ``toolkit/pins.toml``."""


class LibraryError(ValueError):
    """No standard library directory is found, or the one named or installed is refused."""


def pinned_commit() -> str:
    """Return the full hash of the SysML-v2-Release commit decision 0002 pins."""
    return str(tomllib.loads(PINS.read_text(encoding="utf-8"))["library"])


def data_directory(
    environment: Mapping[str, str] | None = None,
    platform: str | None = None,
    home: Path | None = None,
) -> Path:
    """Return the per-user data directory of the platform.

    Args:
        environment: The environment variables; the process's by default.
        platform: A ``sys.platform`` value; the running platform's by default.
        home: The user's home directory; ``Path.home()`` by default.

    Returns:
        ``%LOCALAPPDATA%`` on Windows when it is an absolute path, or
        ``AppData/Local`` under the home directory; ``Library/Application Support``
        under the home directory on macOS; and elsewhere ``$XDG_DATA_HOME``
        when it is an absolute path, or ``.local/share`` under the home
        directory.
    """
    environment = os.environ if environment is None else environment
    platform = sys.platform if platform is None else platform
    home = Path.home() if home is None else home
    if platform == "win32":
        local = environment.get("LOCALAPPDATA")
        if local and PureWindowsPath(local).is_absolute():
            return Path(local)
        return home / "AppData" / "Local"
    if platform == "darwin":
        return home / "Library" / "Application Support"
    configured = environment.get("XDG_DATA_HOME")
    if configured and Path(configured).is_absolute():
        return Path(configured)
    return home / ".local" / "share"


def checkout_directory() -> Path:
    """Return the per-user directory :func:`install` checks the pinned commit out into."""
    return data_directory() / "weft" / "sysml-v2-release" / pinned_commit()


def installed_directory() -> Path:
    """Return the standard library directory :func:`install` fills."""
    return checkout_directory() / DIRECTORY


def listing(path: str) -> tuple[set[str], list[str]]:
    """Return the names of the files in the directory ``path``, and the paths of the
    directories in it, symbolic links to directories included.

    Raises:
        OSError: ``path`` cannot be read.
    """
    files: set[str] = set()
    directories: list[str] = []
    with os.scandir(path) as entries:
        for entry in entries:
            try:
                is_directory = entry.is_dir()
            except OSError:
                is_directory = False
            if is_directory:
                directories.append(entry.path)
            else:
                files.add(entry.name)
    return files, directories


def is_new(path: str, visited: set[tuple[int, int]]) -> bool:
    """Return whether ``visited`` lacks the device and inode of the directory ``path``, and
    add them. A directory that no longer exists or that cannot be identified is new.
    """
    try:
        status = os.stat(path)
    except OSError:
        return True
    # st_ino is 0 on a file system that identifies no file.
    if status.st_ino == 0:
        return True
    identity = (status.st_dev, status.st_ino)
    if identity in visited:
        return False
    visited.add(identity)
    return True


def holding_the_library(
    directory: Path, deep: bool = False, announce: Callable[[str], None] | None = None
) -> Path:
    """Return ``directory`` when each of :data:`NAMED_FILES` is in it or below it.

    The search reads ``directory`` and the directories at most
    :data:`SEARCH_DEPTH` levels below it, and with ``deep`` every directory
    below it. Symbolic links to directories are followed, each directory is
    read once, and a directory is read before those below it.

    Args:
        directory: The directory to search.
        deep: Whether the search goes below :data:`SEARCH_DEPTH` levels.
        announce: Called with one line of text before the search goes below
            :data:`SEARCH_DEPTH` levels.

    Raises:
        LibraryError: One of the files is not found; the message names the
            directory, each such file, the first directory that could not be
            read, with the reason, and, when directories below the limit
            were not read, the limit and the ways to search below it.
    """
    absent = set(NAMED_FILES)
    visited: set[tuple[int, int]] = set()
    unread: list[OSError] = []
    level = [path for path in [str(directory)] if is_new(path, visited)]
    depth = 0
    while level and (deep or depth <= SEARCH_DEPTH):
        if depth == SEARCH_DEPTH + 1 and announce is not None:
            announce(
                f"the search of {directory} for the standard library is not limited in depth "
                "and can take minutes in a large directory"
            )
        below: list[str] = []
        for path in level:
            try:
                files, directories = listing(path)
            except OSError as error:
                unread.append(error)
                continue
            absent -= files
            if not absent:
                return directory
            below += [path for path in directories if is_new(path, visited)]
        level = below
        depth += 1
    missing = " or ".join(sorted(absent))
    where = f"in it or at most {SEARCH_DEPTH} levels below it" if level else "at or below it"
    problem = f"no {missing} is {where}"
    refused = [error for error in unread if not isinstance(error, FileNotFoundError)]
    if refused:
        problem = (
            f"no {missing} is found {where}, and {refused[0].filename} cannot be read: "
            f"{refused[0].strerror}"
        )
    if level:
        problem += f"; give {DEEP_OPTION} or set {DEEP_VARIABLE}=1 to search below that"
    raise LibraryError(
        f"the standard library directory {directory} does not hold the SysML v2 standard "
        f"library: {problem}"
    )


def resolve(
    option: Path | None = None,
    deep: bool = False,
    announce: Callable[[str], None] | None = None,
) -> Path:
    """Return the standard library directory.

    The directory is ``option`` when it is given, else the one
    :data:`VARIABLE` names when it is set, else :func:`installed_directory`
    when it exists. The search for the library's files in it is not limited
    in depth when ``deep`` is true or :data:`DEEP_VARIABLE` is ``1``, and
    ``announce`` is that of :func:`holding_the_library`.

    Raises:
        LibraryError: ``option`` or the variable names no directory; or
            neither is given and :func:`installed_directory` does not exist,
            and that message names the three ways to give a library; or the
            directory does not hold the library (:func:`holding_the_library`).
    """
    deep = deep or os.environ.get(DEEP_VARIABLE) == "1"
    named = option or os.environ.get(VARIABLE)
    if named:
        if not Path(named).is_dir():
            raise LibraryError(f"the standard library directory {named} is not a directory")
        return holding_the_library(Path(named), deep, announce)
    installed = installed_directory()
    if not installed.is_dir():
        raise LibraryError(
            f"no standard library is found: give --library, set {VARIABLE}, or run "
            f"weft library install, which checks out {DIRECTORY} at the pinned commit "
            f"{pinned_commit()} into {installed.parent}"
        )
    try:
        return holding_the_library(installed, deep, announce)
    except LibraryError as error:
        raise LibraryError(f"{error}; run weft library install to complete it") from error


def install() -> Path:
    """Check out :data:`DIRECTORY` of :data:`REPOSITORY` at the pinned commit into
    :func:`checkout_directory`, and return :func:`installed_directory`.

    The checkout holds :data:`DIRECTORY` and the files at the top level of
    the repository, and no other directory. Every step is run on each call,
    so a call completes a checkout that an earlier call left unfinished.

    Raises:
        weft.refs.RefError: ``git`` is not on the path, or a git command
            fails; the message holds its standard error.
        OSError: The directory cannot be created.
    """
    destination = checkout_directory()
    destination.mkdir(parents=True, exist_ok=True)
    git(destination, "init", "-q")
    git(destination, "config", "remote.origin.url", REPOSITORY)
    git(destination, "sparse-checkout", "set", DIRECTORY)
    git(destination, "fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", pinned_commit())
    git(destination, "checkout", "-q", "--force", "FETCH_HEAD")
    return installed_directory()
