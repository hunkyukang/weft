"""Find a project's configuration and settle the model settings a command runs with
(decision 0021).

A command line option overrides the ``[model]`` table of ``weft.toml``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

from weft import profile
from weft.configuration import (
    BASE_KEY,
    BRANCH_TABLE,
    CONFIGURATION_FILE,
    CURRENT_KEY,
    MODEL_TABLE,
    PROFILE_KEY,
    PROJECT_TABLE,
    REPOSITORY_KEY,
    SOURCES_KEY,
    Configuration,
    ConfigurationError,
    ModelSettings,
    model_setting,
    parse_configuration,
)
from weft.refs import RefError, top_level


class Selection(NamedTuple):
    """The model settings a command line gives; ``None`` leaves one to the configuration."""

    sources: tuple[str, ...] | None = None
    """The ``--sources`` patterns."""
    profile: bool | None = None
    """Whether ``--profile`` or ``--no-profile`` is given, and which."""

    def over(self, model: ModelSettings | None, named: str) -> ModelSettings:
        """Return the settings of ``model`` with those this selection gives in their place.

        Args:
            model: What a ``[model]`` table states, or ``None`` for no table.
            named: The configuration file's name in the error message.

        Raises:
            weft.configuration.ConfigurationError: Neither names a source pattern.
        """
        stated = ModelSettings() if model is None else model
        sources = stated.sources if self.sources is None else self.sources
        if not sources:
            raise ConfigurationError(
                f"{named}: {model_setting(SOURCES_KEY)} is not set, and no --sources is given"
            )
        return ModelSettings(sources, stated.profile if self.profile is None else self.profile)


def library_configurations(model: ModelSettings) -> list[Path]:
    """Return the configuration files of the packaged library packages ``model`` uses."""
    return [profile.CONFIGURATION] if model.profile else []


def packaged_sources(model: ModelSettings) -> list[tuple[str, str]]:
    """Return the packaged library packages ``model`` uses, as ``(source name, text)`` pairs."""
    return [profile.source()] if model.profile else []


def parse_project(
    name: str, text: str, selection: Selection = Selection()
) -> tuple[Configuration, ModelSettings]:
    """Return a project's configuration and the model settings a command runs with.

    The configuration is combined with the configuration of each packaged
    library package the settings use.

    Args:
        name: The configuration file's name in error messages.
        text: The file's text.
        selection: What the command line gives.

    Raises:
        weft.configuration.ConfigurationError: The configuration is invalid, or
            neither it nor ``selection`` names a source pattern.
    """
    own = parse_configuration((name, text))
    model = selection.over(own.model, name)
    libraries = library_configurations(model)
    if not libraries:
        return own, model
    combined = parse_configuration(
        (name, text), *((str(path), path.read_text(encoding="utf-8")) for path in libraries)
    )
    return combined, model


def read_project(
    path: Path, selection: Selection = Selection()
) -> tuple[Configuration, ModelSettings]:
    """Read a project's ``weft.toml`` as :func:`parse_project` parses it.

    Raises:
        weft.configuration.ConfigurationError: As :func:`parse_project` states.
        OSError: The file cannot be read.
    """
    return parse_project(str(path), path.read_text(encoding="utf-8"), selection)


def discover(start: Path) -> Path:
    """Return the ``weft.toml`` in ``start`` or in its nearest ancestor that holds one.

    The search stops at the top level of the git working tree that holds
    ``start``, and looks only in ``start`` outside a git working tree.

    Raises:
        weft.configuration.ConfigurationError: No such file exists; the message
            names ``weft init`` and ``--configuration``, and ``git init`` when git
            reports that ``start`` is in no repository.
    """
    start = start.resolve()
    in_repository = True
    try:
        top = top_level(start).resolve()
    except RefError as error:
        top = start
        in_repository = "not a git repository" not in str(error)
    for directory in (start, *start.parents):
        if (directory / CONFIGURATION_FILE).is_file():
            return directory / CONFIGURATION_FILE
        if directory == top:
            break
    if not in_repository:
        raise ConfigurationError(
            f"no {CONFIGURATION_FILE} in {start}, which is not in a git working tree; run git "
            "init and then weft init to write one, or give --configuration"
        )
    raise ConfigurationError(
        f"no {CONFIGURATION_FILE} in {start} or a directory above it in its git working "
        f"tree; run weft init to write one, or give --configuration"
    )


BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


def toml_string(value: str) -> str:
    """Return ``value`` as a TOML basic string."""
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def toml_key(value: str) -> str:
    """Return ``value`` as a TOML key, bare when TOML allows it."""
    return value if BARE_KEY.fullmatch(value) else toml_string(value)


def initial_configuration(
    base: str, repository: str, sources: Sequence[str], profile: bool, branch: str, named: str
) -> str:
    """Return the text of a project's first ``weft.toml``.

    The file holds the ``[project]`` table with ``base`` and ``repository``,
    the ``[model]`` table with ``sources`` and ``profile``, and
    ``[branch.<branch>]`` marked current.

    Args:
        base: The project's base.
        repository: The IRI of the project's repository.
        sources: The patterns, relative to the file's directory, that select the sources.
        profile: Whether the model uses the profile the Weft package ships.
        branch: The name of the branch to record.
        named: The file's name in error messages.

    Raises:
        weft.configuration.ConfigurationError: ``weft.configuration.parse_configuration``
            refuses the text; the error holds every value it refuses.
    """
    patterns = ", ".join(toml_string(pattern) for pattern in sources)
    text = (
        f"[{PROJECT_TABLE}]\n"
        f"{BASE_KEY} = {toml_string(base)}\n"
        f"{REPOSITORY_KEY} = {toml_string(repository)}\n"
        f"\n[{MODEL_TABLE}]\n"
        f"{SOURCES_KEY} = [{patterns}]\n"
        f"{PROFILE_KEY} = {'true' if profile else 'false'}\n"
        f"\n[{BRANCH_TABLE}.{toml_key(branch)}]\n"
        f"{CURRENT_KEY} = true\n"
    )
    parse_configuration((named, text))
    return text
