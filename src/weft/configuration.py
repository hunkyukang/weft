"""A project's Weft configuration: the IRI bases of decision 0009.

A configuration file is TOML. A project's file names the project's base, and
the file shipped with a library package names that package's base::

    [project]
    base = "https://example.org/pump-system/"

    [library-package.PumpLibrary]
    base = "https://example.org/pump-library/"

    [key-kind.issue]
    base = "https://gitlab.example.org/pump/-/issues/"

A key kind can state that its keys hold pytest node IDs, which the derivation
maps to the identifier pytest's JUnit XML gives the test (decision 0022)::

    [key-kind.test]
    base = "https://example.org/pump-system/test/"
    identifier = "pytest-node-id"

A project's file can also name the project's repository and record the git
refs whose versions the model holon describes (decision 0010)::

    [project]
    base = "https://example.org/pump-system/"
    repository = "https://gitlab.example.org/pump"

    [branch.main]
    current = true

    [tag.baseline-1]
    commit = "0123456789abcdef0123456789abcdef01234567"

A project's file can also name the files that hold the project's policy shapes
and the source holons the model draws on (decision 0010)::

    [project]
    base = "https://example.org/pump-system/"
    shapes = ["policy/*.ttl"]

    [source.tests-v1]
    adapter = "test-inventory"
    path = "data/tests.csv"
    ref = "baseline-1"

    [source.issues-main]
    adapter = "issues"
    path = "data/issues.csv"
    ref = "main"

    [source.tickets-main]
    adapter = "issues"
    path = "data/tickets.csv"
    ref = "main"
    kind = "ticket"

    [source.results-ci-42]
    adapter = "test-results"
    path = "data/results.xml"
    at = "0123456789abcdef0123456789abcdef01234567"
    tested-commit = "89abcdef0123456789abcdef0123456789abcdef"

A project's file can also name the intents the model offers, each an intent
Weft ships or one of the project's own, and close an intent's input from a
source holon the file names (decision 0010, Intents; Guidance, not
enforcement)::

    [intent.verification-task]
    closed = ["tests-v1"]

The project table can also name the directory that holds the project's own
intents (decision 0010, Project intents). The reader checks only that the
value is a string; :func:`weft.intent.intent_directories` checks it as a path::

    [project]
    base = "https://example.org/pump-system/"
    intents = "intents"

A library package is keyed by its qualified name, a key kind by the prefix a
trace key carries in the model (``issue:42``), a recorded ref by its name
without ``refs/heads/`` or ``refs/tags/``, a source holon and an intent by
their names. A
path or pattern is ``/``-separated and relative to the top level of the git
repository. Weft has no default base.

A project's file can also state which files hold the model and whether the
model uses the profile the Weft package ships (decision 0021)::

    [model]
    sources = ["*.sysml", "parts/*.sysml"]
    profile = true

A ``sources`` pattern is relative to the project's root directory.

Every problem a file holds is reported in one :class:`ConfigurationError`.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from weft.junit import PYTEST_NODE_ID

CONFIGURATION_FILE = "weft.toml"
"""The name of a project's configuration file; :func:`read_configuration` takes its path."""

PROJECT_TABLE = "project"
LIBRARY_TABLE = "library-package"
KEY_KIND_TABLE = "key-kind"
BRANCH_TABLE = "branch"
TAG_TABLE = "tag"
REF_TABLES = (BRANCH_TABLE, TAG_TABLE)
SOURCE_TABLE = "source"
INTENT_TABLE = "intent"
MODEL_TABLE = "model"
KEY_KIND = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
BASE_KEY = "base"
IDENTIFIER_KEY = "identifier"
IDENTIFIER_FORMS = (PYTEST_NODE_ID,)
"""The values of a key kind's ``identifier`` key."""
REPOSITORY_KEY = "repository"
CURRENT_KEY = "current"
COMMIT_KEY = "commit"
SHAPES_KEY = "shapes"
INTENTS_KEY = "intents"
ADAPTER_KEY = "adapter"
PATH_KEY = "path"
REF_KEY = "ref"
AT_KEY = "at"
TESTED_COMMIT_KEY = "tested-commit"
KIND_KEY = "kind"
CLOSED_KEY = "closed"
SOURCES_KEY = "sources"
PROFILE_KEY = "profile"
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
FULL_REF_PREFIXES = ("refs/heads/", "refs/tags/")

DICTIONARY_ADAPTER = "dictionary"
TEST_INVENTORY_ADAPTER = "test-inventory"
TEST_RESULTS_ADAPTER = "test-results"
ISSUES_ADAPTER = "issues"
PAIRED_ADAPTERS = (DICTIONARY_ADAPTER, TEST_INVENTORY_ADAPTER, ISSUES_ADAPTER)
"""The adapters whose source holon pairs with a recorded ref: those that resolve keys
against the ref's normative graph, and the issue adapter, whose snapshot is read at
the ref's commit."""
ADAPTERS = (*PAIRED_ADAPTERS, TEST_RESULTS_ADAPTER)
ISSUE_KIND = "issue"
"""The key kind an issue snapshot's keys resolve under when its source states no ``kind``."""
TEST_KIND = "test"
"""The key kind a test is minted under."""
COMMIT_KIND = "commit"
"""The key kind a commit is minted under."""
MINTED_KINDS: Mapping[str, tuple[str, ...]] = {
    DICTIONARY_ADAPTER: ("command", "event", "telemetry"),
    TEST_INVENTORY_ADAPTER: (TEST_KIND,),
    TEST_RESULTS_ADAPTER: (TEST_KIND, COMMIT_KIND),
}
"""The key kinds each adapter other than ``issues`` mints its records under."""
EXCLUDED_IRI_CHARACTERS = frozenset('<>"{}|\\^`')
REF_NAME_EXCLUDED_CHARACTERS = frozenset("~^:?*[\\ \x7f") | {chr(code) for code in range(0x20)}
REF_NAME_EXCLUDED_SEQUENCES = ("..", "@{", "//")
HOST_SCHEMES = frozenset({"http", "https"})


REPOSITORY_TOP = "the top level of the repository"
PROJECT_ROOT = "the project's root directory"


@dataclass(frozen=True)
class Key:
    """A key a configuration table can hold."""

    name: str
    """The key."""
    type: str
    """The kind of value the key takes, as the reference page states it."""
    description: str
    """One sentence on what the key states."""
    required: str = "no"
    """``"yes"``, ``"no"``, or the condition under which the key is required."""
    default: Any = None
    """The value an absent key has, or ``None`` when an absent key has none."""


@dataclass(frozen=True)
class Table:
    """A table a configuration file can hold, and every key the reader accepts in it."""

    name: str
    """The table's name."""
    description: str
    """One sentence on what the table states."""
    keys: tuple[Key, ...]
    """The keys of the table, or of each of its entries when :attr:`entry` is set."""
    entry: str | None = None
    """What names an entry ``[<table>.<name>]``, or ``None`` for a table with no entries."""

    def key_names(self) -> frozenset[str]:
        """Return the names of the keys the table accepts."""
        return frozenset(key.name for key in self.keys)

    def key(self, name: str) -> Key:
        """Return the key named ``name``.

        Raises:
            KeyError: The table has no such key.
        """
        for key in self.keys:
            if key.name == name:
                return key
        raise KeyError(name)


CURRENT = Key(
    CURRENT_KEY,
    "boolean",
    "Whether this ref is the current one; exactly one recorded ref is marked current.",
    default=False,
)

SCHEMA = (
    Table(
        PROJECT_TABLE,
        "The project's identity.",
        (
            Key(
                BASE_KEY,
                "absolute IRI ending in `/` or `#`",
                "The base the project's elements and holons are minted under.",
                required="yes",
            ),
            Key(
                REPOSITORY_KEY,
                "absolute IRI",
                "The project's repository, which the model holon names and a report needs.",
                required=(
                    "for `weft report`, `weft docs`, `weft intent run`, and the service's "
                    "`run_intent`"
                ),
            ),
            Key(
                SHAPES_KEY,
                f"list of patterns relative to {REPOSITORY_TOP}",
                "The Turtle files that hold the project's policy shapes.",
                default=[],
            ),
            Key(
                INTENTS_KEY,
                f"path relative to {REPOSITORY_TOP}",
                (
                    "The directory that holds the directories of the project's own intents "
                    "(decision 0010), read from the working tree's file only."
                ),
            ),
        ),
    ),
    Table(
        MODEL_TABLE,
        "Which files hold the model and whether it uses the packaged profile (decision 0021).",
        (
            Key(
                SOURCES_KEY,
                f"list of patterns relative to {PROJECT_ROOT}",
                "The SysML files of the model; `*` does not cross `/`, and `**` is refused.",
                required="unless every command is given `--sources`",
                default=[],
            ),
            Key(
                PROFILE_KEY,
                "boolean",
                "Whether the model is derived with the `WeftProfile` library package Weft ships.",
                default=False,
            ),
        ),
    ),
    Table(
        BRANCH_TABLE,
        "A branch whose version the model holon describes (decision 0010).",
        (CURRENT,),
        entry="the branch's name without `refs/heads/`",
    ),
    Table(
        TAG_TABLE,
        "A tag, which is a baseline, whose version the model holon describes (decision 0010).",
        (
            CURRENT,
            Key(
                COMMIT_KEY,
                "full lowercase commit hash",
                "The commit the tag must resolve to.",
                required="yes",
            ),
        ),
        entry="the tag's name without `refs/tags/`",
    ),
    Table(
        KEY_KIND_TABLE,
        "A kind of trace key, such as `issue` in the key `issue:42` (decision 0013).",
        (
            Key(
                BASE_KEY,
                "absolute IRI ending in `/` or `#`",
                "The base a key of this kind resolves under.",
                required="yes",
            ),
            Key(
                IDENTIFIER_KEY,
                "one of " + ", ".join(f"`{form}`" for form in IDENTIFIER_FORMS),
                "The form of the identifiers the keys of this kind hold (decision 0022).",
            ),
        ),
        entry=(
            "the prefix a trace key of the kind carries in the model, which matches "
            f"`{KEY_KIND.pattern}`"
        ),
    ),
    Table(
        LIBRARY_TABLE,
        "A library package among the model's sources (decisions 0009 and 0014).",
        (
            Key(
                BASE_KEY,
                "absolute IRI ending in `/` or `#`",
                "The base the library package's elements are minted under.",
                required="yes",
            ),
        ),
        entry="the library package's qualified name",
    ),
    Table(
        SOURCE_TABLE,
        "A source holon: a file an adapter reads into a graph (decision 0010).",
        (
            Key(
                ADAPTER_KEY,
                "one of " + ", ".join(f"`{adapter}`" for adapter in ADAPTERS),
                "The adapter that reads the file.",
                required="yes",
            ),
            Key(
                PATH_KEY,
                f"path relative to {REPOSITORY_TOP}",
                "The file the adapter reads.",
                required="yes",
            ),
            Key(
                REF_KEY,
                "name or full name of a recorded ref",
                (
                    "The ref whose normative graph the file's keys are resolved against, "
                    "or at whose commit an issue snapshot is read."
                ),
                required=(
                    "for " + " and ".join(f"`{adapter}`" for adapter in PAIRED_ADAPTERS) + "; "
                    "refused for "
                    + " and ".join(
                        f"`{adapter}`" for adapter in ADAPTERS if adapter not in PAIRED_ADAPTERS
                    )
                ),
            ),
            Key(
                AT_KEY,
                "full lowercase commit hash",
                "The commit the file is read at, in place of the commit `ref` resolves to.",
                required=f"for `{TEST_RESULTS_ADAPTER}`",
            ),
            Key(
                TESTED_COMMIT_KEY,
                "full lowercase commit hash",
                "The commit the test run tested.",
                required=f"for `{TEST_RESULTS_ADAPTER}`; refused for the other adapters",
            ),
            Key(
                KIND_KEY,
                "name of a configured key kind",
                "The key kind the keys of an issue snapshot resolve under.",
                required=f"no; refused for adapters other than `{ISSUES_ADAPTER}`",
                default=ISSUE_KIND,
            ),
        ),
        entry="the source holon's name",
    ),
    Table(
        INTENT_TABLE,
        "An intent the model offers, which Weft ships or the project defines (decision 0010).",
        (
            Key(
                CLOSED_KEY,
                "list of source holon names",
                "The source holons of this file whose input to the intent is closed.",
                default=[],
            ),
        ),
        entry="the intent's name",
    ),
)
"""Every table and key a configuration file can hold. The reader refuses a table or a
key this does not name, and ``weft.reference`` renders the reference page from it."""


def schema_table(name: str) -> Table:
    """Return the table of :data:`SCHEMA` named ``name``.

    Raises:
        KeyError: :data:`SCHEMA` names no such table.
    """
    for table in SCHEMA:
        if table.name == name:
            return table
    raise KeyError(name)


def unknown_keys(table: str, entry: Mapping[str, Any]) -> list[str]:
    """Return the keys of ``entry`` that the table ``table`` of :data:`SCHEMA` does not name."""
    return sorted(set(entry) - schema_table(table).key_names())


def default(table: str, key: str) -> Any:
    """Return the value an absent ``key`` of ``table`` has in :data:`SCHEMA`."""
    return schema_table(table).key(key).default


class ConfigurationError(ValueError):
    """A configuration file is malformed, or a setting a derivation needs is missing.

    The message holds one problem per line.
    """

    problems: tuple[str, ...]
    """Each problem found, in the order found."""

    def __init__(self, *problems: str) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


class Problems:
    """The problems found so far in one pass over a configuration."""

    def __init__(self) -> None:
        self.found: list[str] = []

    def add(self, problem: str) -> None:
        """Record ``problem``."""
        self.found.append(problem)

    @contextmanager
    def collecting(self) -> Iterator[None]:
        """Record the problems of a :class:`ConfigurationError` the block raises, and go on."""
        try:
            yield
        except ConfigurationError as error:
            self.found.extend(error.problems)
            # The traceback holds the frame that threw the error into this
            # generator, and that frame holds the error: a cycle that keeps
            # every calling frame's locals until a collection.
            error.__traceback__ = None

    def check(self) -> None:
        """Raise the problems recorded.

        Raises:
            ConfigurationError: A problem was recorded; the error holds every one.
        """
        if self.found:
            raise ConfigurationError(*self.found)


def project_setting() -> str:
    """Return the dotted TOML key of the project's base."""
    return f"{PROJECT_TABLE}.{BASE_KEY}"


def library_setting(package: str) -> str:
    """Return the dotted TOML key of a library package's base."""
    return f'{LIBRARY_TABLE}."{package}".{BASE_KEY}'


def key_kind_setting(kind: str) -> str:
    """Return the dotted TOML key of a key kind's base."""
    return f'{KEY_KIND_TABLE}."{kind}".{BASE_KEY}'


def key_identifier_setting(kind: str) -> str:
    """Return the dotted TOML key of a key kind's identifier form."""
    return f'{KEY_KIND_TABLE}."{kind}".{IDENTIFIER_KEY}'


def repository_setting() -> str:
    """Return the dotted TOML key of the project's repository."""
    return f"{PROJECT_TABLE}.{REPOSITORY_KEY}"


def ref_setting(table: str, name: str, key: str) -> str:
    """Return the dotted TOML key ``key`` of the recorded branch or tag ``name``."""
    return f'{table}."{name}".{key}'


def source_setting(name: str, key: str) -> str:
    """Return the dotted TOML key ``key`` of the source holon ``name``."""
    return f'{SOURCE_TABLE}."{name}".{key}'


def intent_setting(name: str, key: str | None = None) -> str:
    """Return the dotted TOML key of the intent ``name``'s table, or of its key ``key``."""
    table = f'{INTENT_TABLE}."{name}"'
    return table if key is None else f"{table}.{key}"


def shapes_setting() -> str:
    """Return the dotted TOML key of the patterns that select the project's policy shapes."""
    return f"{PROJECT_TABLE}.{SHAPES_KEY}"


def intents_setting() -> str:
    """Return the dotted TOML key of the directory that holds the project's intents."""
    return f"{PROJECT_TABLE}.{INTENTS_KEY}"


def model_setting(key: str) -> str:
    """Return the dotted TOML key ``key`` of the ``[model]`` table."""
    return f"{MODEL_TABLE}.{key}"


def is_ref_name(name: str) -> bool:
    """Return whether ``name`` is a name ``git branch`` and ``git tag`` create.

    That is, ``git check-ref-format`` accepts ``refs/heads/{name}`` and
    ``refs/tags/{name}``, ``name`` does not begin with ``-``, and ``name`` is
    not ``HEAD``.
    """
    if not name or name.startswith("-") or name == "HEAD":
        return False
    if name.startswith("/") or name.endswith(("/", ".")):
        return False
    if any(sequence in name for sequence in REF_NAME_EXCLUDED_SEQUENCES):
        return False
    if any(character in REF_NAME_EXCLUDED_CHARACTERS for character in name):
        return False
    return not any(
        component.startswith(".") or component.endswith(".lock") for component in name.split("/")
    )


@dataclass(frozen=True)
class RecordedRef:
    """A git branch or tag whose version the model holon describes (decision 0010)."""

    kind: str
    """``"branch"`` or ``"tag"``, the configuration table that records the ref."""
    name: str
    """The ref's name without ``refs/heads/`` or ``refs/tags/``."""
    commit: str | None = None
    """The commit a tag, which is a baseline, must resolve to; ``None`` for a branch."""
    current: bool = False
    """Whether the configuration marks this ref current."""

    @property
    def full_name(self) -> str:
        """Return the ref's full name, ``refs/heads/{name}`` or ``refs/tags/{name}``."""
        return f"refs/{'heads' if self.kind == BRANCH_TABLE else 'tags'}/{self.name}"


@dataclass(frozen=True)
class ConfiguredSource:
    """A source holon a ``[source.<name>]`` table names (decision 0010)."""

    name: str
    """The source holon's name, from which its IRI is minted."""
    adapter: str
    """The adapter that reads the file, one of :data:`ADAPTERS`."""
    path: str
    """The file's path, relative to the top level of the git repository."""
    ref: str | None = None
    """The recorded ref, by its name or its full name, whose normative graph the
    adapter resolves the file's keys against, or at whose commit an issue snapshot
    is read; ``None`` for a test report."""
    at: str | None = None
    """The full hash of the commit the file is read at; ``None`` to read it at the
    commit ``ref`` resolves to."""
    tested_commit: str | None = None
    """The full hash of the commit a test report's run tested; ``None`` for the other
    adapters."""
    kind: str | None = None
    """The key kind an issue snapshot's keys resolve under; ``None`` for the other
    adapters."""

    def names(self, ref: RecordedRef) -> bool:
        """Return whether :attr:`ref` names ``ref``, by its name or its full name."""
        return self.ref in (ref.name, ref.full_name)


@dataclass(frozen=True)
class ConfiguredIntent:
    """An intent an ``[intent.<name>]`` table names as one the model offers (decision 0010)."""

    name: str
    """The name of an intent Weft ships, from which its capability's IRI is minted."""
    closed: tuple[str, ...] = ()
    """The names of the source holons whose input to the intent is closed, in name order."""


@dataclass(frozen=True)
class ModelSettings:
    """Which files hold a project's model, and whether it uses the profile (decision 0021)."""

    sources: tuple[str, ...] = ()
    """The patterns, relative to the project's root directory, that select the sources."""
    profile: bool = False
    """Whether the model is derived with the profile the Weft package ships."""


@dataclass(frozen=True)
class Configuration:
    """One project's configuration: its IRI bases, its repository, and its recorded refs."""

    base: str | None = None
    """The project's base, or ``None`` when no file sets it."""

    library_bases: Mapping[str, str] = field(default_factory=dict)
    """The base of each library package, keyed by qualified name."""

    key_bases: Mapping[str, str] = field(default_factory=dict)
    """The base of each key kind, keyed by the kind's name."""

    repository: str | None = None
    """The IRI of the project's repository, or ``None`` when no file sets it."""

    refs: tuple[RecordedRef, ...] = ()
    """The recorded refs, branches before tags, each in name order."""

    sources: tuple[ConfiguredSource, ...] = ()
    """The source holons the configuration names, in name order."""

    shapes: tuple[str, ...] = ()
    """The patterns that select the files holding the project's policy shapes."""

    intents: tuple[ConfiguredIntent, ...] = ()
    """The intents the model offers, in name order."""

    model: ModelSettings | None = None
    """What the ``[model]`` table states, or ``None`` when no file holds the table."""

    key_identifiers: Mapping[str, str] = field(default_factory=dict)
    """The identifier form of each key kind that states one, keyed by the kind's
    name, each one of :data:`IDENTIFIER_FORMS`."""

    intents_directory: str | None = None
    """What the project table's ``intents`` key states, not checked as a path, or
    ``None`` when no file sets it. :func:`weft.intent.intent_directories` checks it."""

    def project_base(self) -> str:
        """Return the project's base.

        Raises:
            ConfigurationError: No base is configured; the message names the setting.
        """
        if self.base is None:
            raise ConfigurationError(f"{project_setting()} is not set; Weft has no default base")
        return self.base

    def library_base(self, package: str) -> str:
        """Return the base of the library package with qualified name ``package``.

        Raises:
            ConfigurationError: No base is configured for the package; the message
                names the setting.
        """
        try:
            return self.library_bases[package]
        except KeyError:
            raise ConfigurationError(
                f"{library_setting(package)} is not set; library package {package} has no "
                "base, and Weft has no default base"
            ) from None

    def key_base(self, kind: str) -> str:
        """Return the base trace keys of kind ``kind`` resolve under.

        Raises:
            ConfigurationError: No base is configured for the kind; the message
                names the setting.
        """
        try:
            return self.key_bases[kind]
        except KeyError:
            raise ConfigurationError(
                f"{key_kind_setting(kind)} is not set; trace keys of kind {kind!r} "
                "resolve to no IRI"
            ) from None

    def repository_iri(self) -> str:
        """Return the IRI of the project's repository.

        Raises:
            ConfigurationError: No repository is configured; the message names the setting.
        """
        if self.repository is None:
            raise ConfigurationError(f"{repository_setting()} is not set")
        return self.repository

    def current_ref(self) -> RecordedRef:
        """Return the recorded ref the configuration marks current.

        Raises:
            ConfigurationError: No recorded ref is marked current.
        """
        for ref in self.refs:
            if ref.current:
                return ref
        raise ConfigurationError("no recorded ref is marked current")

    def recorded_ref(self, source: ConfiguredSource) -> RecordedRef | None:
        """Return the recorded ref ``source`` is resolved against.

        Returns:
            The ref, or ``None`` when ``source`` names no ref or a ref this
            configuration does not record.

        Raises:
            ConfigurationError: ``source`` names a branch and a tag that are
                both recorded; the message names the setting.
        """
        found = [ref for ref in self.refs if source.names(ref)]
        if len(found) > 1:
            raise ConfigurationError(
                f"{source_setting(source.name, REF_KEY)} names "
                f"{' and '.join(ref.full_name for ref in found)}; give the full name"
            )
        return found[0] if found else None


def is_absolute_iri(value: str) -> bool:
    """Return whether ``value`` is an absolute IRI.

    A one-letter scheme is refused, and an ``http`` or ``https`` IRI needs a host.
    """
    parts = urlsplit(value)
    return (
        len(parts.scheme) > 1
        and (parts.scheme not in HOST_SCHEMES or bool(parts.netloc))
        and not any(
            character.isspace()
            or character in EXCLUDED_IRI_CHARACTERS
            or not character.isprintable()
            for character in value
        )
    )


def checked_base(value: Any, setting: str, path: str) -> str:
    """Return ``value`` if it is an absolute IRI that ends in ``/`` or ``#``.

    Raises:
        ConfigurationError: The value is not such an IRI.
    """
    if not isinstance(value, str) or not is_absolute_iri(value) or not value.endswith(("/", "#")):
        raise ConfigurationError(
            f"{path}: {setting} must be an absolute IRI ending in '/' or '#', not {value!r}"
        )
    return value


def table_base(table: Any, setting: str, path: str, named: str) -> str:
    """Return the base an entry of the configuration table ``named`` holds.

    Raises:
        ConfigurationError: The table is not a table, holds a key the table
            ``named`` of :data:`SCHEMA` does not name, or holds no valid base.
    """
    prefix = setting.rsplit(".", 1)[0]
    if not isinstance(table, dict):
        raise ConfigurationError(f"{path}: {prefix} must be a table")
    problems = Problems()
    unknown = unknown_keys(named, table)
    if unknown:
        problems.add(f"{path}: {prefix} has unknown keys {unknown}")
    if BASE_KEY not in table:
        problems.add(f"{path}: {setting} is not set")
    else:
        with problems.collecting():
            checked_base(table[BASE_KEY], setting, path)
    problems.check()
    return str(table[BASE_KEY])


def checked_path(
    value: Any,
    setting: str,
    path: str,
    *,
    pattern: bool = False,
    relative_to: str = REPOSITORY_TOP,
) -> str:
    """Return ``value`` if it is a ``/``-separated path relative to ``relative_to``.

    With ``pattern``, the path may hold the wildcards of ``weft.refs.matches``
    and not ``**``.

    Raises:
        ConfigurationError: The value is not such a path: it is not a string,
            is empty, begins with ``/``, holds a backslash, or has a segment that is
            empty, ``.``, or ``..``; or it is a pattern that holds ``**``.
    """
    segments = value.split("/") if isinstance(value, str) else []
    if (
        not isinstance(value, str)
        or "\\" in value
        or any(segment in ("", ".", "..") for segment in segments)
        or (pattern and "**" in value)
    ):
        kind = "pattern" if pattern else "path"
        raise ConfigurationError(
            f"{path}: {setting} must be a /-separated {kind} relative to {relative_to}"
            f"{' and without **' if pattern else ''}, not {value!r}"
        )
    return value


def checked_patterns(value: Any, setting: str, path: str, relative_to: str) -> tuple[str, ...]:
    """Return ``value`` if it is a list of patterns :func:`checked_path` accepts.

    Raises:
        ConfigurationError: The value is not a list, or an item is not such a pattern.
    """
    if not isinstance(value, list):
        raise ConfigurationError(f"{path}: {setting} must be a list of patterns")
    problems = Problems()
    for item in value:
        with problems.collecting():
            checked_path(item, setting, path, pattern=True, relative_to=relative_to)
    problems.check()
    return tuple(value)


def project_table(table: Any, path: str) -> tuple[str, str | None, tuple[str, ...], str | None]:
    """Return the base, the repository, the shape patterns, and the intents directory the
    ``[project]`` table holds.

    Raises:
        ConfigurationError: The table is not a table, holds a key other than
            ``base``, ``repository``, ``shapes``, and ``intents``, holds no
            valid base, holds a repository that is not an absolute IRI, holds
            a ``shapes`` value that is not a list of patterns
            :func:`checked_path` accepts, or holds an ``intents`` value that
            is not a string.
    """
    if not isinstance(table, dict):
        raise ConfigurationError(f"{path}: {PROJECT_TABLE} must be a table")
    problems = Problems()
    unknown = unknown_keys(PROJECT_TABLE, table)
    if unknown:
        problems.add(f"{path}: {PROJECT_TABLE} has unknown keys {unknown}")
    if BASE_KEY not in table:
        problems.add(f"{path}: {project_setting()} is not set")
    else:
        with problems.collecting():
            checked_base(table[BASE_KEY], project_setting(), path)
    repository = table.get(REPOSITORY_KEY)
    if repository is not None and not (isinstance(repository, str) and is_absolute_iri(repository)):
        problems.add(f"{path}: {repository_setting()} must be an absolute IRI, not {repository!r}")
    shapes: tuple[str, ...] = ()
    with problems.collecting():
        shapes = checked_patterns(
            table.get(SHAPES_KEY, default(PROJECT_TABLE, SHAPES_KEY)),
            shapes_setting(),
            path,
            REPOSITORY_TOP,
        )
    intents = table.get(INTENTS_KEY)
    if intents is not None and not isinstance(intents, str):
        problems.add(f"{path}: {intents_setting()} must be a string, not {intents!r}")
    problems.check()
    return table[BASE_KEY], repository, shapes, intents


def model_table(table: Any, path: str) -> ModelSettings:
    """Return what the ``[model]`` table holds.

    Raises:
        ConfigurationError: The table is not a table, holds a key other than
            ``sources`` and ``profile``, holds a ``sources`` value that is not
            a list of patterns :func:`checked_path` accepts, or holds a
            ``profile`` that is not a boolean.
    """
    if not isinstance(table, dict):
        raise ConfigurationError(f"{path}: {MODEL_TABLE} must be a table")
    problems = Problems()
    unknown = unknown_keys(MODEL_TABLE, table)
    if unknown:
        problems.add(f"{path}: {MODEL_TABLE} has unknown keys {unknown}")
    sources: tuple[str, ...] = ()
    with problems.collecting():
        sources = checked_patterns(
            table.get(SOURCES_KEY, default(MODEL_TABLE, SOURCES_KEY)),
            model_setting(SOURCES_KEY),
            path,
            PROJECT_ROOT,
        )
    profile = table.get(PROFILE_KEY, default(MODEL_TABLE, PROFILE_KEY))
    if not isinstance(profile, bool):
        problems.add(f"{path}: {model_setting(PROFILE_KEY)} must be a boolean")
    problems.check()
    return ModelSettings(sources, profile)


def checked_commit(value: Any, setting: str, path: str) -> str:
    """Return ``value`` if it is the full lowercase hash of a commit.

    Raises:
        ConfigurationError: It is not.
    """
    if not (isinstance(value, str) and COMMIT.fullmatch(value)):
        raise ConfigurationError(
            f"{path}: {setting} must be the full lowercase hash of a commit, not {value!r}"
        )
    return value


def recorded_ref(table: str, name: str, entry: Any, path: str) -> RecordedRef:
    """Return the ref one ``[branch.<name>]`` or ``[tag.<name>]`` table records.

    Raises:
        ConfigurationError: As :func:`recorded_refs` states of one table.
    """
    prefix = f'{table}."{name}"'
    problems = Problems()
    if not is_ref_name(name):
        problems.add(
            f"{path}: {prefix} does not name a {table} git can create (git check-ref-format)"
        )
    if not isinstance(entry, dict):
        problems.add(f"{path}: {prefix} must be a table")
        problems.check()
    unknown = unknown_keys(table, entry)
    if unknown:
        problems.add(f"{path}: {prefix} has unknown keys {unknown}")
    current = entry.get(CURRENT_KEY, default(table, CURRENT_KEY))
    if not isinstance(current, bool):
        problems.add(f"{path}: {ref_setting(table, name, CURRENT_KEY)} must be a boolean")
    commit = entry.get(COMMIT_KEY)
    if table == TAG_TABLE:
        with problems.collecting():
            checked_commit(commit, ref_setting(table, name, COMMIT_KEY), path)
    problems.check()
    return RecordedRef(table, name, commit, current)


def recorded_refs(document: Mapping[str, Any], path: str) -> list[RecordedRef]:
    """Return the refs the ``[branch.<name>]`` and ``[tag.<name>]`` tables of one file record.

    Raises:
        ConfigurationError: A table is not a table, is named with a name
            :func:`is_ref_name` refuses, holds a key other than ``current``
            (and ``commit`` for a tag), has a ``current`` that is not a
            boolean, or is a tag without a ``commit`` that is a full lowercase
            hexadecimal hash.
    """
    refs = []
    problems = Problems()
    for table in REF_TABLES:
        entries = document.get(table, {})
        if not isinstance(entries, dict):
            problems.add(f"{path}: {table} must be a table")
            continue
        for name, entry in sorted(entries.items()):
            with problems.collecting():
                refs.append(recorded_ref(table, name, entry, path))
    problems.check()
    return refs


def checked_current(refs: list[RecordedRef], path: str) -> None:
    """Refuse recorded refs of which none, or more than one, is marked current.

    Raises:
        ConfigurationError: Refs are recorded and not exactly one is marked current.
    """
    current = [ref_setting(ref.kind, ref.name, CURRENT_KEY) for ref in refs if ref.current]
    if refs and len(current) != 1:
        raise ConfigurationError(
            f"{path}: exactly one recorded ref must be marked current; "
            f"marked by: {', '.join(current) or 'none'}"
        )


def is_ref_reference(value: Any) -> bool:
    """Return whether ``value`` names a ref by a name :func:`is_ref_name` accepts.

    The name may be prefixed with ``refs/heads/`` or ``refs/tags/``.
    """
    if not isinstance(value, str):
        return False
    for prefix in FULL_REF_PREFIXES:
        if value.startswith(prefix):
            return is_ref_name(value[len(prefix) :])
    return is_ref_name(value)


def short_ref_name(value: str) -> str:
    """Return ``value`` without a leading ``refs/heads/`` or ``refs/tags/``."""
    for prefix in FULL_REF_PREFIXES:
        if value.startswith(prefix):
            return value[len(prefix) :]
    return value


def configured_source(name: str, entry: Any, path: str) -> ConfiguredSource:
    """Return the source holon one ``[source.<name>]`` table names.

    Raises:
        ConfigurationError: The name is empty; the entry is not a table, holds
            a key other than ``adapter``, ``path``, ``ref``, ``at``,
            ``tested-commit``, and ``kind``, or names an adapter outside :data:`ADAPTERS`; its
            path is not one :func:`checked_path` accepts; a dictionary, test
            inventory, or issue snapshot names no ref, or a ref
            :func:`is_ref_reference` refuses;
            a test report names a ref, or has no ``at`` or ``tested-commit``;
            another adapter has a ``tested-commit``; an ``at`` or
            ``tested-commit`` is not the full lowercase hash of a commit; or a
            source whose adapter is not ``issues`` has a ``kind``, or an issue
            snapshot's ``kind`` is not a string that matches ``KEY_KIND``.
    """
    prefix = f'{SOURCE_TABLE}."{name}"'
    if not name:
        raise ConfigurationError(f"{path}: {prefix} has an empty name")
    if not isinstance(entry, dict):
        raise ConfigurationError(f"{path}: {prefix} must be a table")
    problems = Problems()
    unknown = unknown_keys(SOURCE_TABLE, entry)
    if unknown:
        problems.add(f"{path}: {prefix} has unknown keys {unknown}")
    adapter = entry.get(ADAPTER_KEY)
    if adapter not in ADAPTERS:
        problems.add(
            f"{path}: {source_setting(name, ADAPTER_KEY)} must be one of {list(ADAPTERS)}, "
            f"not {adapter!r}"
        )
    with problems.collecting():
        checked_path(entry.get(PATH_KEY), source_setting(name, PATH_KEY), path)
    ref, at, tested = entry.get(REF_KEY), entry.get(AT_KEY), entry.get(TESTED_COMMIT_KEY)
    if adapter in PAIRED_ADAPTERS:
        if not is_ref_reference(ref):
            problems.add(
                f"{path}: {source_setting(name, REF_KEY)} must name the recorded ref a "
                f"{adapter} source is paired with, by a name git creates, not {ref!r}"
            )
        if tested is not None:
            problems.add(
                f"{path}: {source_setting(name, TESTED_COMMIT_KEY)} is set for a {adapter}"
            )
    elif adapter in ADAPTERS:
        if ref is not None:
            problems.add(
                f"{path}: {source_setting(name, REF_KEY)} is set for a {adapter}, which "
                "resolves no key against a ref"
            )
        if at is None:
            problems.add(f"{path}: {source_setting(name, AT_KEY)} is not set")
        with problems.collecting():
            checked_commit(tested, source_setting(name, TESTED_COMMIT_KEY), path)
    if at is not None:
        with problems.collecting():
            checked_commit(at, source_setting(name, AT_KEY), path)
    kind = entry.get(KIND_KEY)
    if adapter == ISSUES_ADAPTER:
        kind = ISSUE_KIND if kind is None else kind
        if not isinstance(kind, str) or not KEY_KIND.fullmatch(kind):
            problems.add(
                f"{path}: {source_setting(name, KIND_KEY)} must name a key kind, which "
                f"matches {KEY_KIND.pattern}, not {kind!r}"
            )
    elif kind is not None and adapter in ADAPTERS:
        problems.add(
            f"{path}: {source_setting(name, KIND_KEY)} is set for a {adapter}; only an "
            f"{ISSUES_ADAPTER} source names the key kind of its keys"
        )
    problems.check()
    return ConfiguredSource(name, entry[ADAPTER_KEY], entry[PATH_KEY], ref, at, tested, kind)


def configured_sources(document: Mapping[str, Any], path: str) -> list[ConfiguredSource]:
    """Return the source holons the ``[source.<name>]`` tables of one file name, in name order.

    Raises:
        ConfigurationError: ``source`` is not a table, or an entry is malformed
            as :func:`configured_source` states.
    """
    entries = document.get(SOURCE_TABLE, {})
    if not isinstance(entries, dict):
        raise ConfigurationError(f"{path}: {SOURCE_TABLE} must be a table")
    sources = []
    problems = Problems()
    for name, entry in sorted(entries.items()):
        with problems.collecting():
            sources.append(configured_source(name, entry, path))
    problems.check()
    return sources


def table_names(document: Mapping[str, Any], table: str) -> set[str]:
    """Return the names of the entries of ``table`` in ``document``, when it is a table."""
    entries = document.get(table, {})
    return set(entries) if isinstance(entries, dict) else set()


def configured_intent(
    name: str, entry: Any, path: str, sources: set[str] | None, refs: set[str]
) -> ConfiguredIntent:
    """Return the intent one ``[intent.<name>]`` table names.

    Args:
        name: The table's name.
        entry: The table.
        path: The file's name in error messages.
        sources: The names of the source holons the same file names, or
            ``None`` when its ``source`` is not a table, and then no name is
            refused for being absent from it.
        refs: The names of the refs the same file records.

    Raises:
        ConfigurationError: As :func:`configured_intents` states of one table.
    """
    if not name:
        raise ConfigurationError(f"{path}: {intent_setting(name)} has an empty name")
    if not isinstance(entry, dict):
        raise ConfigurationError(f"{path}: {intent_setting(name)} must be a table")
    problems = Problems()
    unknown = unknown_keys(INTENT_TABLE, entry)
    if unknown:
        problems.add(f"{path}: {intent_setting(name)} has unknown keys {unknown}")
    setting = intent_setting(name, CLOSED_KEY)
    closed = entry.get(CLOSED_KEY, default(INTENT_TABLE, CLOSED_KEY))
    if not isinstance(closed, list) or not all(isinstance(item, str) for item in closed):
        problems.add(f"{path}: {setting} must be a list of source holon names")
        problems.check()
    choices = (
        f"the {SOURCE_TABLE} tables of this file are {sorted(sources)}"
        if sources
        else f"this file has no {SOURCE_TABLE} table"
    )
    for item in closed:
        if sources is None or item in sources:
            continue
        if short_ref_name(item) in refs:
            problems.add(
                f"{path}: {setting} names the recorded ref {item!r}; the input that reads "
                f"the selected ref's version holon cannot be closed; {choices}"
            )
        else:
            problems.add(
                f"{path}: {setting} names {item!r}, which no {SOURCE_TABLE} table of this "
                f"file names; {choices}"
            )
    problems.check()
    return ConfiguredIntent(name, tuple(sorted(set(closed))))


def configured_intents(document: Mapping[str, Any], path: str) -> list[ConfiguredIntent]:
    """Return the intents the ``[intent.<name>]`` tables of one file name, in name order.

    Args:
        document: The file's parsed contents.
        path: The file's name in error messages.

    Raises:
        ConfigurationError: ``intent`` is not a table; an entry has an empty
            name, is not a table, or holds a key other than ``closed``; or
            ``closed`` is not a list of names of ``[source.<name>]`` tables of
            the file. A name of a ``[branch.<name>]`` or ``[tag.<name>]``
            table of the file is refused, because the input that reads a
            ref's version holon cannot be closed.
    """
    entries = document.get(INTENT_TABLE, {})
    if not isinstance(entries, dict):
        raise ConfigurationError(f"{path}: {INTENT_TABLE} must be a table")
    named = document.get(SOURCE_TABLE, {})
    sources = set(named) if isinstance(named, dict) else None
    refs = {name for table in REF_TABLES for name in table_names(document, table)}
    intents = []
    problems = Problems()
    for name, entry in sorted(entries.items()):
        with problems.collecting():
            intents.append(configured_intent(name, entry, path, sources, refs))
    problems.check()
    return intents


def merge_bases(
    bases: dict[str, str],
    tables: Any,
    table: str,
    setting: Callable[[str], str],
    path: str,
) -> None:
    """Add the base of each entry of one table of named bases to ``bases``.

    Raises:
        ConfigurationError: The table is not a table of valid bases whose
            entries hold only the keys :data:`SCHEMA` names for it, or names an
            entry ``bases`` already holds with a different base.
    """
    if not isinstance(tables, dict):
        raise ConfigurationError(f"{path}: {table} must be a table")
    problems = Problems()
    for name, entry in tables.items():
        with problems.collecting():
            base = table_base(entry, setting(name), path, table)
            if bases.setdefault(name, base) != base:
                problems.add(f"{path}: {setting(name)} differs from its value in another file")
    problems.check()


def merge_identifier_forms(forms: dict[str, str | None], kinds: Any, path: str) -> None:
    """Add the identifier form of each key kind of one file to ``forms``, ``None`` without one.

    Raises:
        ConfigurationError: A form is not one of :data:`IDENTIFIER_FORMS`, or
            another file gives the kind another form or none. The error holds
            every such problem of the file.
    """
    if not isinstance(kinds, dict):
        return
    problems = Problems()
    for kind, entry in kinds.items():
        if not isinstance(entry, dict):
            continue
        form = entry.get(IDENTIFIER_KEY)
        setting = key_identifier_setting(kind)
        if form is not None and form not in IDENTIFIER_FORMS:
            problems.add(f"{path}: {setting} must be one of {list(IDENTIFIER_FORMS)}, not {form!r}")
        elif forms.setdefault(kind, form) != form:
            problems.add(f"{path}: {setting} differs from its value in another file")
    problems.check()


def checked_issue_kind(
    source: ConfiguredSource,
    sources: list[ConfiguredSource],
    bases: Mapping[str, str],
    forms: Mapping[str, str | None],
    path: str,
) -> None:
    """Refuse an issue snapshot's key kind that its keys cannot resolve under as the
    model's keys of that kind do, or under which another source mints its records.

    Args:
        source: A source holon; one whose ``kind`` is ``None`` or
            :data:`ISSUE_KIND` is not checked.
        sources: Every source holon of the configuration.
        bases: The base of each key kind.
        forms: The identifier form of each key kind, ``None`` for one without.
        path: The name of the file that names ``source``.

    Raises:
        ConfigurationError: The kind has no base; its identifier form is
            ``pytest-node-id``; or its base is the base
            of a key kind of :data:`MINTED_KINDS` that another source's adapter
            mints its records under.
    """
    kind = source.kind
    if kind in (None, ISSUE_KIND):
        return
    setting = source_setting(source.name, KIND_KEY)
    base = bases.get(kind)
    if base is None:
        raise ConfigurationError(
            f"{path}: {setting} names the key kind {kind!r}, and "
            f"{key_kind_setting(kind)} is not set"
        )
    if forms.get(kind) == PYTEST_NODE_ID:
        raise ConfigurationError(
            f"{path}: {setting} names the key kind {kind!r}, whose identifier is "
            f"{PYTEST_NODE_ID}; an issue snapshot's keys resolve as written, and the model's "
            "keys of that kind do not"
        )
    for other in sources:
        for minted in MINTED_KINDS.get(other.adapter, ()):
            if bases.get(minted) == base:
                raise ConfigurationError(
                    f"{path}: {setting} names the key kind {kind!r}, whose base {base} is the "
                    f"base of the key kind {minted!r}, under which the {other.adapter} source "
                    f"{other.name!r} mints its records"
                )


TABLES = frozenset(table.name for table in SCHEMA)
PROJECT_FILE_TABLES = (*REF_TABLES, SOURCE_TABLE, INTENT_TABLE)


def parse_configuration(*documents: tuple[str, str]) -> Configuration:
    """Combine configuration documents given as text.

    Args:
        documents: ``(name, text)`` pairs, one per file as
            :func:`read_configuration` takes them; each error message names
            the document by its name.

    Returns:
        The combined configuration.

    Raises:
        ConfigurationError: A document is not valid TOML, holds a table or
            key this format does not define, holds an invalid base,
            repository, or shape pattern, holds an ``intents`` value that is
            not a string, names a key kind outside
            ``[A-Za-z][A-Za-z0-9_-]*``, records a ref malformed as
            :func:`recorded_refs` states, names a source holon malformed as
            :func:`configured_source` states, names an intent malformed as
            :func:`configured_intents` states, holds a ``[model]`` table
            malformed as :func:`model_table` states, records refs, names source
            holons or intents, or holds a ``[model]`` table without a
            ``[project]`` table, or records refs of which not
            exactly one is marked current; more than one document sets the
            project's base; two documents set different bases for one
            library package or one key kind; a key kind's ``identifier`` is
            not one of :data:`IDENTIFIER_FORMS` or differs between two documents;
            or an issue snapshot's ``kind`` names a key kind other than
            :data:`ISSUE_KIND` that :func:`checked_issue_kind` refuses.
            The error holds every such problem of every document.
    """
    base: str | None = None
    repository: str | None = None
    shapes: tuple[str, ...] = ()
    intents_directory: str | None = None
    model: ModelSettings | None = None
    libraries: dict[str, str] = {}
    keys: dict[str, str] = {}
    forms: dict[str, str | None] = {}
    refs: list[RecordedRef] = []
    sources: list[ConfiguredSource] = []
    sourced_from: dict[str, str] = {}
    intents: list[ConfiguredIntent] = []
    project_seen = False
    problems = Problems()
    for path, text in documents:
        try:
            document = tomllib.loads(text)
        except tomllib.TOMLDecodeError as error:
            problems.add(f"{path}: {error}")
            continue
        unknown = sorted(set(document) - TABLES)
        if unknown:
            problems.add(f"{path}: unknown tables {unknown}")
        if PROJECT_TABLE in document:
            if project_seen:
                problems.add(f"{path}: {project_setting()} is set in another file")
            else:
                project_seen = True
                with problems.collecting():
                    base, repository, shapes, intents_directory = project_table(
                        document[PROJECT_TABLE], path
                    )
        else:
            if any(document.get(table) for table in PROJECT_FILE_TABLES):
                problems.add(
                    f"{path}: {BRANCH_TABLE}, {TAG_TABLE}, {SOURCE_TABLE}, and {INTENT_TABLE} "
                    f"tables belong in the file that holds the {PROJECT_TABLE} table"
                )
            if MODEL_TABLE in document:
                problems.add(
                    f"{path}: the {MODEL_TABLE} table belongs in the file that holds the "
                    f"{PROJECT_TABLE} table"
                )
        if MODEL_TABLE in document:
            with problems.collecting():
                model = model_table(document[MODEL_TABLE], path)
        with problems.collecting():
            file_refs = recorded_refs(document, path)
            checked_current(file_refs, path)
            refs.extend(file_refs)
        with problems.collecting():
            file_sources = configured_sources(document, path)
            sources.extend(file_sources)
            sourced_from.update((source.name, path) for source in file_sources)
        with problems.collecting():
            intents.extend(configured_intents(document, path))
        with problems.collecting():
            merge_bases(
                libraries, document.get(LIBRARY_TABLE, {}), LIBRARY_TABLE, library_setting, path
            )
        kinds = document.get(KEY_KIND_TABLE, {})
        with problems.collecting():
            merge_bases(keys, kinds, KEY_KIND_TABLE, key_kind_setting, path)
        with problems.collecting():
            merge_identifier_forms(forms, kinds, path)
        invalid = sorted(
            kind for kind in table_names(document, KEY_KIND_TABLE) if not KEY_KIND.fullmatch(kind)
        )
        if invalid:
            problems.add(f"{path}: key kinds {invalid} do not match {KEY_KIND.pattern}")
    for source in sources:
        with problems.collecting():
            checked_issue_kind(source, sources, keys, forms, sourced_from[source.name])
    problems.check()
    return Configuration(
        base,
        libraries,
        keys,
        repository,
        tuple(refs),
        tuple(sources),
        shapes,
        tuple(intents),
        model,
        {kind: form for kind, form in forms.items() if form is not None},
        intents_directory,
    )


UTF16_MARKS = (b"\xff\xfe", b"\xfe\xff")
"""The byte order marks a UTF-16 file begins with."""


def configuration_text(path: Path) -> str:
    """Return the text of a configuration file, without a leading byte order mark.

    Raises:
        ConfigurationError: The file is not valid UTF-8. The message names the
            file's path, and says so when the file begins with a UTF-16 byte
            order mark.
        OSError: The file cannot be read.
    """
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        with path.open("rb") as file:
            utf16 = file.read(2) in UTF16_MARKS
        hint = "; it begins with a UTF-16 byte order mark, so save it as UTF-8" if utf16 else ""
        raise ConfigurationError(f"{path}: not valid UTF-8{hint}") from error


def read_configuration(*paths: Path) -> Configuration:
    """Read and combine configuration files.

    Args:
        paths: A project's configuration file and the files shipped with the
            library packages it uses, in any order, among them
            ``weft.profile.CONFIGURATION`` when the project imports the profile.

    Returns:
        The combined configuration.

    Raises:
        ConfigurationError: A file is not valid UTF-8, as :func:`configuration_text`
            states, or its contents are invalid as :func:`parse_configuration`
            states. Each message names the file's path.
        OSError: A file cannot be read.
    """
    return parse_configuration(*[(str(path), configuration_text(path)) for path in paths])
