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

    [source.results-ci-42]
    adapter = "test-results"
    path = "data/results.xml"
    at = "0123456789abcdef0123456789abcdef01234567"
    tested-commit = "89abcdef0123456789abcdef0123456789abcdef"

A project's file can also name the intents the model offers, each an intent
Weft ships, and close an intent's input from a source holon the file names
(decision 0010, Intents; Guidance, not enforcement)::

    [intent.verification-task]
    closed = ["tests-v1"]

A library package is keyed by its qualified name, a key kind by the prefix a
trace key carries in the model (``issue:42``), a recorded ref by its name
without ``refs/heads/`` or ``refs/tags/``, a source holon and an intent by
their names. A
path or pattern is ``/``-separated and relative to the top level of the git
repository. Weft has no default base.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Mapping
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
KEY_KIND = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
BASE_KEY = "base"
IDENTIFIER_KEY = "identifier"
IDENTIFIER_FORMS = (PYTEST_NODE_ID,)
"""The values of a key kind's ``identifier`` key."""
REPOSITORY_KEY = "repository"
CURRENT_KEY = "current"
COMMIT_KEY = "commit"
SHAPES_KEY = "shapes"
ADAPTER_KEY = "adapter"
PATH_KEY = "path"
REF_KEY = "ref"
AT_KEY = "at"
TESTED_COMMIT_KEY = "tested-commit"
CLOSED_KEY = "closed"
SOURCE_KEYS = frozenset({ADAPTER_KEY, PATH_KEY, REF_KEY, AT_KEY, TESTED_COMMIT_KEY})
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
EXCLUDED_IRI_CHARACTERS = frozenset('<>"{}|\\^`')
REF_NAME_EXCLUDED_CHARACTERS = frozenset("~^:?*[\\ \x7f") | {chr(code) for code in range(0x20)}
REF_NAME_EXCLUDED_SEQUENCES = ("..", "@{", "//")
HOST_SCHEMES = frozenset({"http", "https"})


class ConfigurationError(ValueError):
    """A configuration file is malformed, or a setting a derivation needs is missing."""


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

    key_identifiers: Mapping[str, str] = field(default_factory=dict)
    """The identifier form of each key kind that states one, keyed by the kind's
    name, each one of :data:`IDENTIFIER_FORMS`."""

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


def table_base(
    table: Any, setting: str, path: str, keys: frozenset[str] = frozenset({BASE_KEY})
) -> str:
    """Return the base a configuration table holds.

    Raises:
        ConfigurationError: The table is not a table, holds a key outside
            ``keys``, or holds no valid base.
    """
    prefix = setting.rsplit(".", 1)[0]
    if not isinstance(table, dict):
        raise ConfigurationError(f"{path}: {prefix} must be a table")
    unknown = sorted(set(table) - keys)
    if unknown:
        raise ConfigurationError(f"{path}: {prefix} has unknown keys {unknown}")
    if BASE_KEY not in table:
        raise ConfigurationError(f"{path}: {setting} is not set")
    return checked_base(table[BASE_KEY], setting, path)


def checked_path(value: Any, setting: str, path: str, *, pattern: bool = False) -> str:
    """Return ``value`` if it is a ``/``-separated path relative to the repository's top level.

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
            f"{path}: {setting} must be a /-separated {kind} relative to the top level of "
            f"the repository{' and without **' if pattern else ''}, not {value!r}"
        )
    return value


def project_table(table: Any, path: str) -> tuple[str, str | None, tuple[str, ...]]:
    """Return the base, the repository, and the shape patterns the ``[project]`` table holds.

    Raises:
        ConfigurationError: The table is not a table, holds a key other than
            ``base``, ``repository``, and ``shapes``, holds no valid base,
            holds a repository that is not an absolute IRI, or holds a
            ``shapes`` value that is not a list of patterns
            :func:`checked_path` accepts.
    """
    if not isinstance(table, dict):
        raise ConfigurationError(f"{path}: {PROJECT_TABLE} must be a table")
    unknown = sorted(set(table) - {BASE_KEY, REPOSITORY_KEY, SHAPES_KEY})
    if unknown:
        raise ConfigurationError(f"{path}: {PROJECT_TABLE} has unknown keys {unknown}")
    if BASE_KEY not in table:
        raise ConfigurationError(f"{path}: {project_setting()} is not set")
    base = checked_base(table[BASE_KEY], project_setting(), path)
    repository = table.get(REPOSITORY_KEY)
    if repository is not None and not (isinstance(repository, str) and is_absolute_iri(repository)):
        raise ConfigurationError(
            f"{path}: {repository_setting()} must be an absolute IRI, not {repository!r}"
        )
    patterns = table.get(SHAPES_KEY, [])
    if not isinstance(patterns, list):
        raise ConfigurationError(f"{path}: {shapes_setting()} must be a list of patterns")
    shapes = tuple(
        checked_path(pattern, shapes_setting(), path, pattern=True) for pattern in patterns
    )
    return base, repository, shapes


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
    for table in REF_TABLES:
        entries = document.get(table, {})
        if not isinstance(entries, dict):
            raise ConfigurationError(f"{path}: {table} must be a table")
        allowed = {CURRENT_KEY, COMMIT_KEY} if table == TAG_TABLE else {CURRENT_KEY}
        for name, entry in sorted(entries.items()):
            prefix = f'{table}."{name}"'
            if not is_ref_name(name):
                raise ConfigurationError(
                    f"{path}: {prefix} does not name a {table} git can create "
                    "(git check-ref-format)"
                )
            if not isinstance(entry, dict):
                raise ConfigurationError(f"{path}: {prefix} must be a table")
            unknown = sorted(set(entry) - allowed)
            if unknown:
                raise ConfigurationError(f"{path}: {prefix} has unknown keys {unknown}")
            current = entry.get(CURRENT_KEY, False)
            if not isinstance(current, bool):
                raise ConfigurationError(
                    f"{path}: {ref_setting(table, name, CURRENT_KEY)} must be a boolean"
                )
            commit = entry.get(COMMIT_KEY)
            if table == TAG_TABLE and not (isinstance(commit, str) and COMMIT.fullmatch(commit)):
                raise ConfigurationError(
                    f"{path}: {ref_setting(table, name, COMMIT_KEY)} must be the full "
                    f"lowercase hash of a commit, not {commit!r}"
                )
            refs.append(RecordedRef(table, name, commit, current))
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


def configured_source(name: str, entry: Any, path: str) -> ConfiguredSource:
    """Return the source holon one ``[source.<name>]`` table names.

    Raises:
        ConfigurationError: The name is empty; the entry is not a table, holds
            a key other than ``adapter``, ``path``, ``ref``, ``at``, and
            ``tested-commit``, or names an adapter outside :data:`ADAPTERS`; its
            path is not one :func:`checked_path` accepts; a dictionary, test
            inventory, or issue snapshot names no ref, or a ref
            :func:`is_ref_reference` refuses;
            a test report names a ref, or has no ``at`` or ``tested-commit``;
            another adapter has a ``tested-commit``; or an ``at`` or
            ``tested-commit`` is not the full lowercase hash of a commit.
    """
    prefix = f'{SOURCE_TABLE}."{name}"'
    if not name:
        raise ConfigurationError(f"{path}: {prefix} has an empty name")
    if not isinstance(entry, dict):
        raise ConfigurationError(f"{path}: {prefix} must be a table")
    unknown = sorted(set(entry) - SOURCE_KEYS)
    if unknown:
        raise ConfigurationError(f"{path}: {prefix} has unknown keys {unknown}")
    adapter = entry.get(ADAPTER_KEY)
    if adapter not in ADAPTERS:
        raise ConfigurationError(
            f"{path}: {source_setting(name, ADAPTER_KEY)} must be one of {list(ADAPTERS)}, "
            f"not {adapter!r}"
        )
    file = checked_path(entry.get(PATH_KEY), source_setting(name, PATH_KEY), path)
    ref, at, tested = entry.get(REF_KEY), entry.get(AT_KEY), entry.get(TESTED_COMMIT_KEY)
    if adapter in PAIRED_ADAPTERS:
        if not is_ref_reference(ref):
            raise ConfigurationError(
                f"{path}: {source_setting(name, REF_KEY)} must name the recorded ref a "
                f"{adapter} source is paired with, by a name git creates, not {ref!r}"
            )
        if tested is not None:
            raise ConfigurationError(
                f"{path}: {source_setting(name, TESTED_COMMIT_KEY)} is set for a {adapter}"
            )
    else:
        if ref is not None:
            raise ConfigurationError(
                f"{path}: {source_setting(name, REF_KEY)} is set for a {adapter}, which "
                "resolves no key against a ref"
            )
        if at is None:
            raise ConfigurationError(f"{path}: {source_setting(name, AT_KEY)} is not set")
        tested = checked_commit(tested, source_setting(name, TESTED_COMMIT_KEY), path)
    if at is not None:
        at = checked_commit(at, source_setting(name, AT_KEY), path)
    return ConfiguredSource(name, adapter, file, ref, at, tested)


def configured_sources(document: Mapping[str, Any], path: str) -> list[ConfiguredSource]:
    """Return the source holons the ``[source.<name>]`` tables of one file name, in name order.

    Raises:
        ConfigurationError: ``source`` is not a table, or an entry is malformed
            as :func:`configured_source` states.
    """
    entries = document.get(SOURCE_TABLE, {})
    if not isinstance(entries, dict):
        raise ConfigurationError(f"{path}: {SOURCE_TABLE} must be a table")
    return [configured_source(name, entry, path) for name, entry in sorted(entries.items())]


def configured_intents(
    document: Mapping[str, Any], path: str, sources: list[ConfiguredSource]
) -> list[ConfiguredIntent]:
    """Return the intents the ``[intent.<name>]`` tables of one file name, in name order.

    Args:
        document: The file's parsed contents.
        path: The file's name in error messages.
        sources: The source holons the same file names.

    Raises:
        ConfigurationError: ``intent`` is not a table; an entry has an empty
            name, is not a table, or holds a key other than ``closed``; or
            ``closed`` is not a list of names of source holons the file names.
            A name of a ref the file records is refused, because the input
            that reads a ref's version holon cannot be closed.
    """
    entries = document.get(INTENT_TABLE, {})
    if not isinstance(entries, dict):
        raise ConfigurationError(f"{path}: {INTENT_TABLE} must be a table")
    named = {source.name for source in sources}
    refs = {ref.name for ref in recorded_refs(document, path)}
    intents = []
    for name, entry in sorted(entries.items()):
        if not name:
            raise ConfigurationError(f"{path}: {intent_setting(name)} has an empty name")
        if not isinstance(entry, dict):
            raise ConfigurationError(f"{path}: {intent_setting(name)} must be a table")
        unknown = sorted(set(entry) - {CLOSED_KEY})
        if unknown:
            raise ConfigurationError(f"{path}: {intent_setting(name)} has unknown keys {unknown}")
        setting = intent_setting(name, CLOSED_KEY)
        closed = entry.get(CLOSED_KEY, [])
        if not isinstance(closed, list) or not all(isinstance(item, str) for item in closed):
            raise ConfigurationError(f"{path}: {setting} must be a list of source holon names")
        for item in closed:
            if item in named:
                continue
            if short_ref_name(item) in refs:
                raise ConfigurationError(
                    f"{path}: {setting} names the recorded ref {item!r}; the input that reads "
                    "the selected ref's version holon cannot be closed"
                )
            raise ConfigurationError(
                f"{path}: {setting} names {item!r}, which no {SOURCE_TABLE} table of this "
                "file names"
            )
        intents.append(ConfiguredIntent(name, tuple(sorted(set(closed)))))
    return intents


def merge_bases(
    bases: dict[str, str],
    tables: Any,
    table: str,
    setting: Callable[[str], str],
    path: str,
    keys: frozenset[str] = frozenset({BASE_KEY}),
) -> None:
    """Add the base of each entry of one table of named bases to ``bases``.

    Raises:
        ConfigurationError: The table is not a table of valid bases whose
            entries hold only ``keys``, or names an entry ``bases`` already
            holds with a different base.
    """
    if not isinstance(tables, dict):
        raise ConfigurationError(f"{path}: {table} must be a table")
    for name, entry in tables.items():
        base = table_base(entry, setting(name), path, keys)
        if bases.setdefault(name, base) != base:
            raise ConfigurationError(
                f"{path}: {setting(name)} differs from its value in another file"
            )


def merge_identifier_forms(forms: dict[str, str | None], kinds: dict[str, Any], path: str) -> None:
    """Add the identifier form of each key kind of one file to ``forms``, ``None`` without one.

    Raises:
        ConfigurationError: A form is not one of :data:`IDENTIFIER_FORMS`, or
            another file gives the kind another form or none.
    """
    for kind, entry in kinds.items():
        form = entry.get(IDENTIFIER_KEY)
        setting = key_identifier_setting(kind)
        if form is not None and form not in IDENTIFIER_FORMS:
            raise ConfigurationError(
                f"{path}: {setting} must be one of {list(IDENTIFIER_FORMS)}, not {form!r}"
            )
        if forms.setdefault(kind, form) != form:
            raise ConfigurationError(f"{path}: {setting} differs from its value in another file")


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
            repository, or shape pattern, names a key kind outside
            ``[A-Za-z][A-Za-z0-9_-]*``, records a ref malformed as
            :func:`recorded_refs` states, names a source holon malformed as
            :func:`configured_source` states, names an intent malformed as
            :func:`configured_intents` states, records refs or names source
            holons or intents without a ``[project]`` table, or records refs of which not
            exactly one is marked current; more than one document sets the
            project's base; two documents set different bases for one
            library package or one key kind; or a key kind's ``identifier`` is
            not one of :data:`IDENTIFIER_FORMS` or differs between two documents.
    """
    base: str | None = None
    repository: str | None = None
    shapes: tuple[str, ...] = ()
    libraries: dict[str, str] = {}
    keys: dict[str, str] = {}
    forms: dict[str, str | None] = {}
    refs: list[RecordedRef] = []
    sources: list[ConfiguredSource] = []
    intents: list[ConfiguredIntent] = []
    for path, text in documents:
        try:
            document = tomllib.loads(text)
        except tomllib.TOMLDecodeError as error:
            raise ConfigurationError(f"{path}: {error}") from error
        unknown = sorted(
            set(document)
            - {
                PROJECT_TABLE,
                LIBRARY_TABLE,
                KEY_KIND_TABLE,
                SOURCE_TABLE,
                INTENT_TABLE,
                *REF_TABLES,
            }
        )
        if unknown:
            raise ConfigurationError(f"{path}: unknown tables {unknown}")
        if PROJECT_TABLE in document:
            if base is not None:
                raise ConfigurationError(f"{path}: {project_setting()} is set in another file")
            base, repository, shapes = project_table(document[PROJECT_TABLE], path)
        file_refs = recorded_refs(document, path)
        file_sources = configured_sources(document, path)
        file_intents = configured_intents(document, path, file_sources)
        if (file_refs or file_sources or file_intents) and PROJECT_TABLE not in document:
            raise ConfigurationError(
                f"{path}: {BRANCH_TABLE}, {TAG_TABLE}, {SOURCE_TABLE}, and {INTENT_TABLE} "
                f"tables belong in the file that holds the {PROJECT_TABLE} table"
            )
        sources.extend(file_sources)
        intents.extend(file_intents)
        checked_current(file_refs, path)
        refs.extend(file_refs)
        merge_bases(
            libraries, document.get(LIBRARY_TABLE, {}), LIBRARY_TABLE, library_setting, path
        )
        kinds = document.get(KEY_KIND_TABLE, {})
        merge_bases(
            keys,
            kinds,
            KEY_KIND_TABLE,
            key_kind_setting,
            path,
            frozenset({BASE_KEY, IDENTIFIER_KEY}),
        )
        merge_identifier_forms(forms, kinds, path)
        invalid = sorted(kind for kind in kinds if not KEY_KIND.fullmatch(kind))
        if invalid:
            raise ConfigurationError(f"{path}: key kinds {invalid} do not match {KEY_KIND.pattern}")
    return Configuration(
        base,
        libraries,
        keys,
        repository,
        tuple(refs),
        tuple(sources),
        shapes,
        tuple(intents),
        {kind: form for kind, form in forms.items() if form is not None},
    )


def read_configuration(*paths: Path) -> Configuration:
    """Read and combine configuration files.

    Args:
        paths: A project's configuration file and the files shipped with the
            library packages it uses, in any order, among them
            ``weft.profile.CONFIGURATION`` when the project imports the profile.

    Returns:
        The combined configuration.

    Raises:
        ConfigurationError: As :func:`parse_configuration` states, each error
            message naming the file's path.
        OSError: A file cannot be read.
    """
    return parse_configuration(*((str(path), path.read_text(encoding="utf-8")) for path in paths))
