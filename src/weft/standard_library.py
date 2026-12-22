"""Find and install the SysML v2 standard library a derivation resolves against (decision 0021).

:func:`resolve` reads only the local file system. :func:`install` makes
network requests, and only ``weft library install`` calls it.
"""

from __future__ import annotations

import os
import sys
import tomllib
from collections.abc import Mapping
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


def holding_the_library(directory: Path) -> Path:
    """Return ``directory`` when each of :data:`NAMED_FILES` is at or below it.

    Symbolic links to directories are followed, and the search enters no
    directory twice.

    Raises:
        LibraryError: One of the files is not found; the message names the
            directory, each such file, and the first directory that could
            not be read, with the reason.
    """
    absent = set(NAMED_FILES)
    visited: set[tuple[int, int]] = set()
    unread: list[OSError] = []
    for parent, below, files in os.walk(directory, onerror=unread.append, followlinks=True):
        absent -= set(files)
        if not absent:
            return directory
        try:
            status = os.stat(parent)
        except OSError as error:
            unread.append(error)
            below.clear()
            continue
        # st_ino is 0 on a file system that identifies no file.
        if status.st_ino and (status.st_dev, status.st_ino) in visited:
            below.clear()
        visited.add((status.st_dev, status.st_ino))
    missing = " or ".join(sorted(absent))
    problem = f"no {missing} is at or below it"
    refused = [error for error in unread if not isinstance(error, FileNotFoundError)]
    if refused:
        problem = (
            f"no {missing} is found at or below it, and {refused[0].filename} cannot be read: "
            f"{refused[0].strerror}"
        )
    raise LibraryError(
        f"the standard library directory {directory} does not hold the SysML v2 standard "
        f"library: {problem}"
    )


def resolve(option: Path | None = None) -> Path:
    """Return the standard library directory.

    The directory is ``option`` when it is given, else the one
    :data:`VARIABLE` names when it is set, else :func:`installed_directory`
    when it exists.

    Raises:
        LibraryError: ``option`` or the variable names no directory; or
            neither is given and :func:`installed_directory` does not exist,
            and that message names the three ways to give a library; or the
            directory does not hold the library (:func:`holding_the_library`).
    """
    named = option or os.environ.get(VARIABLE)
    if named:
        if not Path(named).is_dir():
            raise LibraryError(f"the standard library directory {named} is not a directory")
        return holding_the_library(Path(named))
    installed = installed_directory()
    if not installed.is_dir():
        raise LibraryError(
            f"no standard library is found: give --library, set {VARIABLE}, or run "
            f"weft library install, which checks out {DIRECTORY} at the pinned commit "
            f"{pinned_commit()} into {installed.parent}"
        )
    try:
        return holding_the_library(installed)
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
