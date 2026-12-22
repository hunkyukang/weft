"""The ``weft`` command.

``weft report`` derives every ref a project's configuration records from a
git checkout, each with the configuration at its commit, skips a ref whose
commit holds no model, builds the holons
with the source holons the ``[source.<name>]`` tables name, and writes the
traceability matrix, the component sections, and the gap analysis of one
ref, and with ``--compare`` what differs from another ref, as Markdown or
JSON. ``weft docs`` writes the documentation of one ref as Markdown pages:
the same matrix and gap analysis, one page per package, and the PlantUML text
of the model's views. ``weft mcp`` serves the capture tools, ``validate``, and the serve tools of
the MCP service on a project's checkout over standard input and output (decision
0017); it needs the extra ``mdd-weft[mcp]`` and makes no network request.
``weft check`` and ``weft validate`` run the service's ``check`` and
``validate``, and ``weft intent run`` runs an intent as the service's
``run_intent`` does (decision 0010, Project intents), without the MCP Python SDK.
``weft init`` writes a project's first ``weft.toml``, and ``weft library`` finds
and installs the standard library (decision 0021). ``weft sync issues`` reads the
state of the project's issues from GitHub and writes it as a snapshot file into
the checkout (R5.4). ``weft library install`` and ``weft sync issues`` are the
commands that make network requests, and validation, checks, and reports make none.

``weft check`` and ``weft validate`` exit with status 0 when the model passes,
1 when it does not, and 2 when the command cannot run. ``weft intent run`` exits
with 0 when the run passes, and with 1 when it does not or the command cannot
run. Every other command exits with 0 on success and 1 on failure. A command that cannot run writes
one line per problem, and ``weft --traceback`` raises the exception instead,
which exits with 1. Without ``--traceback``, while a command other than ``weft mcp``
runs, each warning a dependency logs is written as one line on standard error,
``weft: LEVEL from LOGGER: MESSAGE``, and no traceback is written.
"""

from __future__ import annotations

import argparse
import gc
import importlib.util
import json
import logging
import os
import re
import sys
import threading
import unicodedata
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple, TypeVar

from weft import standard_library
from weft.configuration import (
    CONFIGURATION_FILE,
    ISSUE_KIND,
    ISSUES_ADAPTER,
    Configuration,
    ConfigurationError,
    ModelSettings,
    RecordedRef,
    read_configuration,
)
from weft.refs import RefError, git, top_level
from weft.report import as_data, compare, render_comparison, render_report, report
from weft.settings import (
    Selection,
    discover,
    initial_configuration,
    library_configurations,
    packaged_sources,
    read_project,
)
from weft.standard_library import LibraryError

if TYPE_CHECKING:
    from holonic import HolonicDataset

    from weft.holons import Version
    from weft.service import CheckOutput, Project, Validation

DEFAULT_SOURCES = ("*.sysml",)
"""The source patterns ``weft init`` writes when it is given none."""

FOUND = 1
"""The exit status of ``weft check`` and ``weft validate`` on a model that does not pass, and
of ``weft intent run`` on a run that does not."""

FAILURE = {"check": 2, "validate": 2}
"""The exit status of each subcommand that cannot run, where it is not 1."""

COLLECTOR_THRESHOLDS = (100_000, 50, 100)
"""The thresholds ``gc.set_threshold`` is given while a subcommand runs."""

EXIT_STATUSES = (
    "Exit status: 0 when the model passes, 1 when it does not, and 2 when the command cannot run."
)

Checked = TypeVar("Checked")


class CommandError(ValueError):
    """The command cannot run on what it was given.

    The message holds one problem per line.
    """

    problems: tuple[str, ...]
    """Each problem found, in the order found."""

    def __init__(self, *problems: str) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


class Preconditions:
    """The problems found so far among the checks a command makes before it runs."""

    def __init__(self) -> None:
        self.problems: list[str] = []

    @contextmanager
    def checking(self) -> Iterator[None]:
        """Record the problems of a precondition failure the block raises, and go on."""
        try:
            yield
        except (CommandError, ConfigurationError) as error:
            self.problems.extend(error.problems)
        except LibraryError as error:
            self.problems.append(str(error))

    def attempt(self, check: Callable[[], Checked]) -> Checked | None:
        """Return what ``check`` returns, or ``None`` when it fails as :meth:`checking` records."""
        with self.checking():
            return check()
        return None

    def error(self) -> CommandError:
        """Return the error that holds every problem recorded."""
        return CommandError(*self.problems)


def recorded(configuration: Configuration, name: str) -> RecordedRef:
    """Return the recorded ref named ``name``, by its name or its full name.

    Raises:
        CommandError: No recorded ref, or more than one, has that name.
    """
    found = [ref for ref in configuration.refs if name in (ref.name, ref.full_name)]
    if not found:
        recorded_names = sorted(ref.full_name for ref in configuration.refs)
        raise CommandError(
            f"{name!r} is not a recorded ref; the recorded refs are {recorded_names}"
        )
    if len(found) > 1:
        raise CommandError(f"{name!r} names more than one recorded ref; give its full name")
    return found[0]


def add_project_options(command: argparse.ArgumentParser) -> None:
    """Add the options that name a project and its sources to ``command``."""
    command.add_argument(
        "--configuration",
        type=Path,
        help=(
            f"the project's {CONFIGURATION_FILE} (default: the one in the working directory "
            "or the nearest directory above it in the git working tree)"
        ),
    )
    command.add_argument(
        "--root",
        type=Path,
        help=(
            "the project's root directory, in a git working tree "
            "(default: the configuration file's directory)"
        ),
    )
    command.add_argument(
        "--sources",
        action="append",
        metavar="PATTERN",
        help=(
            "a pattern relative to the root that selects the model's sources; repeatable "
            "(default: model.sources of the configuration)"
        ),
    )
    command.add_argument(
        "--library",
        type=Path,
        help=(
            f"the standard library directory (default: ${standard_library.VARIABLE}, then "
            "the directory weft library install fills)"
        ),
    )
    command.add_argument(
        standard_library.DEEP_OPTION,
        action="store_true",
        help=(
            "search the standard library directory for the library's files at every depth, "
            f"in place of at most {standard_library.SEARCH_DEPTH} levels below it, which can "
            f"take minutes (default: as ${standard_library.DEEP_VARIABLE}=1 states)"
        ),
    )
    command.add_argument(
        "--profile",
        action=argparse.BooleanOptionalAction,
        help=(
            "derive with, or without, the WeftProfile library package the Weft package "
            "ships (default: model.profile of the configuration)"
        ),
    )


def add_sync_command(commands: Any) -> None:
    """Add the ``sync`` subcommand to the subparsers ``commands``."""
    syncing = commands.add_parser(
        "sync",
        help="write a snapshot of the project's issues into the checkout",
        description=(
            "Read the state of every issue and pull request of the repository on github.com "
            'whose issues key-kind."issue".base names (https://github.com/{owner}/{name}/issues/) '
            "from GitHub's REST API, and write it to the path of each [source.<name>] table "
            'whose adapter is "issues", whose kind is "issue", as it is when the table states '
            'no kind, and that sets no "at". A table of another kind is left as it is. Sends '
            "the token of "
            "$GITHUB_TOKEN or $GH_TOKEN when one is set."
        ),
    )
    syncing.add_argument("system", choices=[ISSUES_ADAPTER], help="what to synchronize")
    add_project_options(syncing)


def add_intent_command(commands: Any) -> None:
    """Add the ``intent`` subcommand to the subparsers ``commands``."""
    intent = commands.add_parser(
        "intent",
        help="run an intent on a recorded ref and a focus element",
        description="Run an intent the project offers.",
    )
    actions = intent.add_subparsers(dest="action", required=True)
    running = actions.add_parser(
        "run",
        help="run one intent and write its result as JSON",
        description=(
            "Run an intent the configuration offers, one Weft ships or one the project "
            "defines, on a recorded ref and a focus element, and write one JSON object with "
            "the fields of the MCP service's run_intent. The model is read at the ref's "
            "commit, and the definition of a project's intent from the working tree. Exit "
            "status: 0 when the run passes, and 1 when an input is closed, a result is at "
            "Violation, or the run cannot start, in which case nothing is written on standard "
            "output."
        ),
    )
    running.add_argument("intent", help="the intent, by the name of its [intent.<name>] table")
    running.add_argument("ref", help="the recorded ref, by its name or its full name")
    running.add_argument(
        "--focus",
        required=True,
        metavar="FOCUS",
        help=(
            "the element of the ref the run is about, by its declared short name, its "
            "qualified name, or its IRI"
        ),
    )
    running.add_argument(
        "--json",
        action="store_true",
        help="write JSON, which the command writes without the option too",
    )
    add_project_options(running)


def parser() -> argparse.ArgumentParser:
    """Return the parser of the ``weft`` command's arguments."""
    command = argparse.ArgumentParser(
        prog="weft",
        description="Check, validate, report on, and document a SysML v2 model kept in git.",
    )
    command.add_argument(
        "--traceback",
        action="store_true",
        help="raise the exception that stops a command, with its traceback, in place of one line",
    )
    commands = command.add_subparsers(dest="command", required=True)
    reporting = commands.add_parser(
        "report",
        help="render the traceability matrix and the gap analysis of a ref",
        description="Render the traceability matrix and the gap analysis of a recorded ref.",
    )
    reporting.add_argument("ref", help="the recorded ref, by its name or its full name")
    add_project_options(reporting)
    reporting.add_argument("--compare", metavar="REF", help="the ref to compare the ref with")
    reporting.add_argument("--json", action="store_true", help="write JSON, not Markdown")
    documenting = commands.add_parser(
        "docs",
        help="write the documentation of a ref as Markdown pages",
        description=(
            "Write the documentation of a recorded ref as Markdown pages: an index, the "
            "traceability matrix and the gap analysis, one page per package, and the PlantUML "
            "text of the model's views. The pages hold no date of the run and no hash of the "
            "commit they document, so two runs on one model write the same files."
        ),
    )
    documenting.add_argument("ref", help="the recorded ref, by its name or its full name")
    documenting.add_argument(
        "--output",
        type=Path,
        required=True,
        metavar="DIR",
        help=(
            "the directory the pages are written to; its file .weft-docs lists them, and a "
            "page that file lists from an earlier run and this run does not write is removed"
        ),
    )
    add_project_options(documenting)
    serving = commands.add_parser(
        "mcp",
        help="serve the MCP service's tools over standard input and output",
        description=(
            "Serve the MCP service's capture tools, validate, and serve tools on a project's "
            "checkout over standard input and output. Requires the extra mdd-weft[mcp]."
        ),
    )
    add_project_options(serving)
    checking = commands.add_parser(
        "check",
        help="check the working tree's sources with sysml-toolkit",
        description=(
            "Check the sources of the working tree with sysml-toolkit and the standard "
            "library, and write one line per finding as path:line:column: severity: message. "
            + EXIT_STATUSES
        ),
    )
    checking.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help=(
            "a source, by its path from the checkout's top level, to limit the findings "
            "written to; every source is still checked"
        ),
    )
    add_project_options(checking)
    checking.add_argument("--json", action="store_true", help="write the check tool's JSON")
    validating = commands.add_parser(
        "validate",
        help="run the profile's shapes and the project's policy shapes",
        description=(
            "Run the profile's shapes and the project's policy shapes over the working "
            "tree, or over a recorded ref at its commit, and write the results by severity. "
            "A Warning does not fail the validation. " + EXIT_STATUSES
        ),
    )
    validating.add_argument(
        "ref",
        nargs="?",
        help="the recorded ref, by its name or its full name (default: the working tree)",
    )
    add_project_options(validating)
    validating.add_argument("--json", action="store_true", help="write the validate tool's JSON")
    add_intent_command(commands)
    starting = commands.add_parser(
        "init",
        help=f"write a project's first {CONFIGURATION_FILE} in the working directory",
        description=(
            f"Write {CONFIGURATION_FILE} in the working directory, with the project's base "
            "and repository, the model's sources, and the current branch as the recorded "
            "ref marked current. An existing file is not written over."
        ),
    )
    starting.add_argument(
        "--base", required=True, help="the project's base, an absolute IRI ending in / or #"
    )
    starting.add_argument("--repository", required=True, help="the IRI of the project's repository")
    starting.add_argument(
        "--sources",
        action="append",
        metavar="PATTERN",
        help=(
            "a pattern relative to the working directory that selects the model's sources; "
            f"repeatable (default: {' '.join(DEFAULT_SOURCES)})"
        ),
    )
    starting.add_argument(
        "--profile",
        action="store_true",
        help="state that the model uses the WeftProfile library package",
    )
    library = commands.add_parser(
        "library",
        help="find or install the SysML v2 standard library",
        description="Find or install the SysML v2 standard library a derivation resolves against.",
    )
    actions = library.add_subparsers(dest="action", required=True)
    actions.add_parser(
        "install",
        help="check out the pinned standard library into the per-user directory",
        description=(
            f"Check out {standard_library.DIRECTORY} of {standard_library.REPOSITORY} at the "
            "pinned commit into the per-user directory, over the network, and print the "
            "library's directory."
        ),
    )
    actions.add_parser(
        "path",
        help="print the standard library directory a command would use",
        description=(
            f"Print the standard library directory: the one ${standard_library.VARIABLE} "
            "names, or the one weft library install fills."
        ),
    )
    add_sync_command(commands)
    return command


class Located(NamedTuple):
    """Where a project is."""

    configuration_file: Path
    """The project's ``weft.toml``."""
    root: Path
    """The project's root directory."""


def locate(arguments: argparse.Namespace) -> Located:
    """Return the configuration file and the root directory a command runs on.

    The configuration file is the one ``--configuration`` names, made
    absolute, else the one ``weft.settings.discover`` finds from the working
    directory. The root is the one ``--root`` names, else the configuration
    file's directory.

    Raises:
        weft.configuration.ConfigurationError: ``--configuration`` is not
            given and no configuration file is found.
    """
    given = arguments.configuration
    file = discover(Path.cwd()) if given is None else given.absolute()
    return Located(file, arguments.root or file.parent)


def selection(arguments: argparse.Namespace) -> Selection:
    """Return the model settings ``--sources`` and ``--profile`` give."""
    sources = None if arguments.sources is None else tuple(arguments.sources)
    return Selection(sources, arguments.profile)


BIDIRECTIONAL_CONTROLS = frozenset(
    "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)
"""The bidirectional controls :func:`escaped` writes as ``\\uNNNN``."""

SEPARATORS = frozenset("\u2028\u2029")
"""The line and paragraph separators, which :func:`escaped` writes as ``\\uNNNN``."""


def escaped(text: str) -> str:
    r"""Return ``text`` with each control character but tab written as ``\xNN``, its code
    in two lowercase hexadecimal digits, and each of :data:`BIDIRECTIONAL_CONTROLS` and
    :data:`SEPARATORS`, and each lone surrogate, written as ``\uNNNN``, its code in four
    lowercase hexadecimal digits.
    """
    return "".join(
        f"\\x{ord(character):02x}"
        if character != "\t" and unicodedata.category(character) == "Cc"
        else f"\\u{ord(character):04x}"
        if character in BIDIRECTIONAL_CONTROLS
        or character in SEPARATORS
        or unicodedata.category(character) == "Cs"
        else character
        for character in text
    )


class Derived(NamedTuple):
    """A project's recorded refs, derived, and the holons built from them."""

    located: Located
    """Where the project is."""
    selection: Selection
    """The model settings the command line gives."""
    library: Path
    """The standard library directory."""
    configuration: Configuration
    """The working tree's configuration, with that of each packaged library package."""
    versions: Sequence[Version]
    """One version per recorded ref that holds a model."""
    dataset: HolonicDataset
    """The version holons, the source holons, and the model holon."""


def write_line(text: str) -> None:
    """Write ``text`` to standard error as one of Weft's lines, unless it is closed."""
    if sys.stderr is not None:
        print(escaped(f"weft: {text}"), file=sys.stderr, flush=True)


def library_directory(arguments: argparse.Namespace) -> Path:
    """Return the standard library directory the options of :func:`add_project_options` and
    the environment give.

    Raises:
        weft.standard_library.LibraryError: As ``weft.standard_library.resolve`` states.
    """
    return standard_library.resolve(arguments.library, arguments.deep_library_search, write_line)


def derived_project(arguments: argparse.Namespace, refs: Sequence[str]) -> Derived:
    """Derive every recorded ref of the project a command runs on that holds a model, and
    build its holons.

    A recorded ref at whose commit the model settings select no source file
    holds no model. It has no version and no version holon
    (``weft.versions.derive_models``, ``weft.holons.build_holons``), and a line
    on standard error names it and the reason.

    Each ref is derived with the configuration at its commit, and with the
    working tree's configuration when its commit holds none, so an
    uncommitted edit to a ref's shapes, library package bases, or paired
    sources changes only the refs whose commits hold no configuration. Each
    ref's sources and profile use are those ``weft.versions.derive_ref``
    settles. The recorded refs, the ``[source]`` tables' refs, the project
    base the holons are minted under, and the key-kind bases of the test
    reports are read from the working tree's configuration for every ref.
    Each source holon is read as the configuration that pairs it with a ref
    names it, and a test report as the working tree's configuration names it
    (``weft.holons.configured_sources``). A trace key of a source holon that
    links no element is named on standard error. The model holon offers the
    intents Weft ships that the configuration names and none of the project's own,
    whose definitions are not read (decision 0010, Project intents).

    Args:
        arguments: The command's arguments, with the project options.
        refs: The names the command is given for recorded refs.

    Raises:
        CommandError: The command cannot start; the error holds each of: no
            standard library directory is found, or the one found does not
            hold the library, no configuration file is found, the
            configuration is invalid, no source pattern is given or
            configured, the configuration names no repository, and a ref of
            ``refs`` is not recorded; or a ref of ``refs`` holds no model.
        weft.configuration.ConfigurationError: A configuration at a commit is
            invalid, or its sources are malformed; or the intents are refused
            as ``weft.intent.intents_left_out`` states.
        weft.refs.RefError: A ref, a configuration, or a source file cannot be
            read from the checkout.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources.
        weft.normative.DerivationError: The derivation fails.
        weft.adapters.AdapterError: A source file does not hold what its adapter reads.
        OSError: A configuration file cannot be read.
    """
    from weft.adapters import SourceGraph
    from weft.holons import build_holons
    from weft.intent import intents_left_out
    from weft.sources import read_sources
    from weft.versions import derive_models

    checks = Preconditions()
    selected = selection(arguments)
    library = checks.attempt(lambda: library_directory(arguments))
    located = checks.attempt(lambda: locate(arguments))
    own = None
    if located is not None:
        file = located.configuration_file
        own = checks.attempt(lambda: read_configuration(file))
    if own is not None:
        stated = own
        checks.attempt(lambda: selected.over(stated.model, str(file)))
        checks.attempt(stated.repository_iri)
        for name in refs:
            checks.attempt(partial(recorded, stated, name))
    if library is None or located is None or checks.problems:
        raise checks.error()
    configuration, _ = read_project(located.configuration_file, selected)
    left_out = intents_left_out(located.root, configuration, str(located.configuration_file))
    versions, skipped = derive_models(
        located.root, configuration, located.configuration_file, selected, library
    )
    named = {recorded(configuration, name) for name in refs}
    empty = [item for item in skipped if item.ref in named]
    if empty:
        raise CommandError(
            *(f"{item.ref.full_name} holds no model: {item.reason}" for item in empty)
        )
    for item in skipped:
        print(
            escaped(f"weft: {item.ref.full_name} holds no model and was skipped: {item.reason}"),
            file=sys.stderr,
        )
    sources = read_sources(located.root, configuration, versions)
    for source in sources:
        if isinstance(source.graph, SourceGraph):
            for unresolved in source.graph.unresolved:
                print(
                    escaped(
                        f"weft: {source.configured.name}: the key {unresolved.key!r} of "
                        f"{unresolved.record} names {len(unresolved.matches)} elements and "
                        "links none"
                    ),
                    file=sys.stderr,
                )
    dataset = build_holons(
        configuration,
        versions,
        sources,
        skipped=[item.ref for item in skipped],
        left_out=left_out,
    )
    return Derived(located, selected, library, configuration, versions, dataset)


def run_report(arguments: argparse.Namespace) -> str:
    """Return the output of ``weft report``.

    The refs are derived and the holons built as :func:`derived_project` states.

    Raises:
        CommandError: As :func:`derived_project` states.
        weft.configuration.ConfigurationError: As :func:`derived_project` states.
        weft.refs.RefError: As :func:`derived_project` states.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources.
        weft.normative.DerivationError: The derivation fails.
        weft.adapters.AdapterError: A source file does not hold what its adapter reads.
        OSError: A configuration file cannot be read.
    """
    refs = [arguments.ref] if arguments.compare is None else [arguments.ref, arguments.compare]
    derived = derived_project(arguments, refs)
    configuration, dataset = derived.configuration, derived.dataset
    ref = recorded(configuration, arguments.ref)
    base_ref = None if arguments.compare is None else recorded(configuration, arguments.compare)
    base = configuration.project_base()
    keys = configuration.key_bases
    rendered = report(dataset, base, ref, keys)
    if base_ref is None:
        if arguments.json:
            return json.dumps({"report": as_data(rendered)}, indent=2)
        return render_report(rendered, keys)
    comparison = compare(report(dataset, base, base_ref, keys), rendered)
    if arguments.json:
        return json.dumps(
            {"report": as_data(rendered), "comparison": as_data(comparison)}, indent=2
        )
    return render_report(rendered, keys) + "\n" + render_comparison(comparison, keys)


def run_docs(arguments: argparse.Namespace) -> str:
    """Write the documentation pages of a recorded ref, and return what ``weft docs`` prints.

    The refs are derived and the holons built as :func:`derived_project`
    states. The pages are those ``weft.documentation.pages`` returns for the
    ref, with the views ``weft.toolkit.plantuml_views`` renders of the ref's
    sources at its commit, written as ``weft.documentation.write_pages``
    writes them.

    Returns:
        One line that counts the pages and names the output directory with ``/``
        between its parts on every platform.

    Raises:
        CommandError: As :func:`derived_project` states.
        weft.configuration.ConfigurationError: As :func:`derived_project` states.
        weft.refs.RefError: As :func:`derived_project` states.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources or render a view.
        weft.normative.DerivationError: The derivation fails.
        weft.adapters.AdapterError: A source file does not hold what its adapter reads.
        OSError: A configuration file cannot be read, or a page cannot be written.
    """
    from weft.documentation import pages, write_pages
    from weft.refs import sources_at
    from weft.toolkit import plantuml_views
    from weft.versions import model_at

    derived = derived_project(arguments, [arguments.ref])
    configuration, located = derived.configuration, derived.located
    ref = recorded(configuration, arguments.ref)
    version = next(version for version in derived.versions if version.ref == ref)
    model = model_at(
        located.root,
        version.commit,
        derived.selection,
        configuration,
        located.configuration_file,
    )
    views = plantuml_views(
        sources_at(located.root, version.commit, model.sources),
        derived.library,
        packaged_sources(model),
    )
    keys = configuration.key_bases
    rendered = report(derived.dataset, configuration.project_base(), ref, keys)
    written = write_pages(pages(rendered, version, views, keys), arguments.output)
    return f"wrote {len(written)} pages of {ref.full_name} to {arguments.output.as_posix()}"


LINE_END = re.compile(r"\r\n|\r|\n")
"""What ends a line of a text :func:`one_line` shortens."""


def one_line(message: str) -> str:
    """Return ``message`` as one line.

    A message of several lines becomes its first line, followed by its second
    when the first ends with a colon, and a count of the lines left out. A
    line ends at each :data:`LINE_END`, and every other control character and
    separator is kept for :func:`escaped` to write.
    """
    lines = [line.strip(" \t") for line in LINE_END.split(message) if line.strip()]
    if len(lines) <= 1:
        return lines[0] if lines else message
    shown = 2 if lines[0].endswith(":") else 1
    text = " ".join(lines[:shown])
    left = len(lines) - shown
    return f"{text} (and {left} more)" if left else text


def run_mcp(arguments: argparse.Namespace) -> str:
    """Serve the MCP service's tools until the client closes the connection, and return ``""``.

    The service reads the model settings ``--sources`` and ``--profile`` do
    not give from the configuration at each call.

    Raises:
        CommandError: The MCP Python SDK is not installed; or the error holds
            each of: no standard library directory is found, or the one
            found does not hold the library, and no configuration file is
            found; or the root is not in a git working tree.
    """
    if importlib.util.find_spec("mcp") is None:
        raise CommandError("weft mcp needs the MCP Python SDK; install the extra mdd-weft[mcp]")
    from weft.service import Project, serve

    checks = Preconditions()
    selected = selection(arguments)
    library = checks.attempt(lambda: library_directory(arguments))
    located = checks.attempt(lambda: locate(arguments))
    if library is None or located is None:
        raise checks.error()
    try:
        top_level(located.root)
    except RefError as error:
        raise CommandError(str(error)) from error
    serve(
        Project(
            located.root, located.configuration_file, selected.sources, library, selected.profile
        )
    )
    return ""


class Outcome(NamedTuple):
    """What a subcommand writes, and the status it exits with."""

    output: str
    status: int = 0


def served_project(arguments: argparse.Namespace) -> Project:
    """Return the project that ``weft check``, ``weft validate``, and ``weft intent run`` run on.

    Raises:
        CommandError: The error holds each of: no standard library directory
            is found, or the one found does not hold the library, no
            configuration file is found, and, when the command line leaves a
            model setting to the configuration, the configuration is invalid
            or names no source pattern.
    """
    from weft.service import Project

    checks = Preconditions()
    selected = selection(arguments)
    library = checks.attempt(lambda: library_directory(arguments))
    located = checks.attempt(lambda: locate(arguments))
    if located is not None and None in selected:
        file = located.configuration_file
        checks.attempt(lambda: selected.over(read_configuration(file).model, str(file)))
    if library is None or located is None or checks.problems:
        raise checks.error()
    return Project(
        located.root, located.configuration_file, selected.sources, library, selected.profile
    )


def note_untracked(untracked: Sequence[str]) -> None:
    """Write to standard error each source git does not track, which the command did not read."""
    for path in untracked:
        print(escaped(f"weft: {path} is not tracked by git and was not read"), file=sys.stderr)


def render_check(checked: CheckOutput) -> str:
    """Return the findings of ``check`` as text, one line per finding.

    The path and the message of a finding are each :func:`one_line`, and
    each line is :func:`escaped`.
    """
    return "\n".join(
        escaped(
            f"{one_line(finding['span']['path'])}:{finding['span']['start']['line']}:"
            f"{finding['span']['start']['column']}: {finding['severity']}: "
            f"{one_line(finding['message'])}"
        )
        for finding in checked["findings"]
    )


COMMAND_THREADS: dict[int, list[str]] = {}


def warnings_written() -> list[str]:
    """Return the lines :func:`write_warning` wrote for the calling thread's command, in the
    order written, and an empty list outside :func:`records_as_lines`.
    """
    return list(COMMAND_THREADS.get(threading.get_ident(), []))


def reported_failures() -> tuple[type[Exception], ...]:
    """Return the exceptions :func:`main` writes as one line each.

    Returns:
        ``ValueError``, and the toolkit's exceptions when its bindings are installed.
    """
    try:
        import sysmlv2

        from weft.toolkit import ToolkitError
    except ImportError:
        return (ValueError,)
    return (ValueError, ToolkitError, sysmlv2.Error)


BINDINGS = "sysmlv2"
"""The import name of sysml-toolkit's Python bindings."""


def unnamed_failure(error: Exception) -> str:
    """Return the problem :func:`main` writes for an exception it does not name."""
    if isinstance(error, ModuleNotFoundError) and error.name == BINDINGS:
        return (
            f"the sysml-toolkit bindings (the Python package {BINDINGS}) are not installed; "
            "build and install them with scripts/build_toolkit.py --install in a checkout of Weft"
        )
    return f"{type(error).__name__}: {error}"


def problems_of(error: Exception) -> Sequence[str]:
    """Return the problems :func:`main` writes for an exception a subcommand raises."""
    if isinstance(error, OSError):
        return [f"{error.filename}: {error.strerror}" if error.filename else str(error)]
    if isinstance(error, CommandError | ConfigurationError):
        return error.problems
    if isinstance(error, reported_failures()):
        read_at = getattr(error, "read_at", None)
        if read_at is not None:
            return [f"{read_at}: {error}"]
        if len(getattr(error, "collisions", ())) > 1:
            return [f"{one_line(str(error))}; weft check lists each one in the working tree"]
        return [str(error)]
    return [unnamed_failure(error)]


def run_check(arguments: argparse.Namespace) -> Outcome:
    """Return the output and the exit status of ``weft check``.

    The check is the one the MCP service's ``check`` tool runs
    (``weft.service.checking``). The status is 0 when it passes and 1 when it
    finds anything, in a source the paths select or in another. When every
    finding is in another source, a line on standard error names those sources.
    Each note of the check (``weft.service.check``) is written on standard
    error as one line, with ``--json`` too.

    Raises:
        CommandError: As :func:`served_project` states.
        ValueError: A path names no source, or the sources are refused.
        OSError: A source or the configuration cannot be read.
        sysmlv2.Error: The standard library cannot be loaded.
    """
    from weft.service import checking

    checked, elsewhere = checking(served_project(arguments), arguments.paths or None)
    status = 0 if checked["passed"] else FOUND
    for note in checked["notes"]:
        print(escaped(f"weft: {one_line(note)}"), file=sys.stderr)
    if arguments.json:
        return Outcome(json.dumps({**checked, "warnings": warnings_written()}, indent=2), status)
    note_untracked(checked["untracked"])
    if not checked["passed"] and not checked["findings"]:
        named = f": {', '.join(elsewhere)}" if elsewhere else ""
        print(
            escaped(f"weft: the findings are in sources outside the paths given{named}"),
            file=sys.stderr,
        )
    return Outcome(render_check(checked), status)


def render_validation(validated: Validation, ref: str | None) -> str:
    """Return the output of ``validate`` on ``ref``, or on the working tree, as text.

    The first line names what was validated and whether it passed. The
    results follow by severity, each with its focus element as
    ``weft.service.element_label`` gives it, its message, its shape when the
    shape has an IRI, its path, and its value when that is not the focus
    element. The Info results follow as holonic words them. When a
    typed node is the target of no shape, a last line counts those nodes.
    When the shapes hold an ``sh:rule`` value, the second line counts those
    values, none of which ran, and names the shapes that declare them. Each
    text a result or an Info gives is :func:`one_line`, and each line is
    :func:`escaped`.
    """
    from weft.service import SEVERITIES, WORKING_TREE, element_label

    output = validated.output
    subject = WORKING_TREE if ref is None else f"{ref} at {output['commit']}"
    lines = [
        f"{subject}: {'passed' if output['passed'] else 'failed'} "
        f"(health {output['health']}, conforms {str(output['conforms']).lower()})"
    ]
    rules = validated.rules_not_run
    if rules["count"]:
        declared = f", declared by {', '.join(rules['shapes'])}" if rules["shapes"] else ""
        values = "value" if rules["count"] == 1 else "values"
        lines.append(f"SHACL rules not run: {rules['count']} sh:rule {values}{declared}")
    for severity in SEVERITIES:
        results = [result for result in output["results"] if result["severity"] == severity]
        if results:
            lines.append(f"{severity} ({len(results)})")
        for result in results:
            focus = result["focus_node"]
            label = "no focus node" if focus is None else element_label(validated.normative, focus)
            lines.append(f"  {one_line(label)}: {one_line(result['message'])}")
            for detail in ("shape", "path", "value"):
                value = result[detail]
                if value is not None and (detail, value) != ("value", focus):
                    lines.append(f"    {detail}: {one_line(value)}")
    if output["infos"]:
        lines.append(f"Info ({len(output['infos'])})")
        lines.extend(f"  {one_line(info)}" for info in output["infos"])
    untargeted = output["untargeted"]
    if untargeted["count"]:
        lines.append(
            f"Untargeted nodes ({untargeted['severity']}): {untargeted['count']} typed nodes "
            "are the target of no shape"
        )
    return "\n".join(escaped(line) for line in lines)


def run_validate(arguments: argparse.Namespace) -> Outcome:
    """Return the output and the exit status of ``weft validate``.

    The validation is the one the MCP service's ``validate`` tool runs
    (``weft.service.validation``). The status is 0 when it passes and 1 when
    a result or the untargeted nodes are at Violation. The JSON is the tool's
    output with the key ``rules_not_run`` added.

    Raises:
        CommandError: As :func:`served_project` states.
        ValueError: The ref is not recorded, the configuration is invalid, or
            the ref, the sources, or the policy shapes cannot be read or applied.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources.
        OSError: The configuration cannot be read.
    """
    from weft.service import validation

    validated = validation(served_project(arguments), arguments.ref)
    status = 0 if validated.output["passed"] else FOUND
    if arguments.json:
        written = {
            **validated.output,
            "rules_not_run": validated.rules_not_run,
            "warnings": warnings_written(),
        }
        return Outcome(json.dumps(written, indent=2), status)
    note_untracked(validated.output["untracked"])
    return Outcome(render_validation(validated, arguments.ref), status)


def run_intent(arguments: argparse.Namespace) -> Outcome:
    """Return the output and the exit status of ``weft intent run``.

    The run is the one ``weft.runner.run_in_checkout`` makes with its default
    agent. The status is 0 when the run passes and 1 when it is denied or
    has a result at Violation.

    Raises:
        CommandError: As :func:`served_project` states.
        ValueError: The run cannot start, as ``weft.runner.run_in_checkout`` states.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources.
        OSError: The configuration or a definition cannot be read.
    """
    from weft import __version__, runner
    from weft.service import run_output

    project = served_project(arguments)
    ran = runner.run_in_checkout(
        project.root,
        arguments.intent,
        arguments.ref,
        arguments.focus,
        configuration=project.configuration_file,
        selection=project.selection,
        library=project.library,
    )
    output = run_output(ran, runner.AGENT_NAME, __version__)
    return Outcome(json.dumps(output, indent=2), 0 if output["passed"] else FOUND)


def current_branch(directory: Path) -> str:
    """Return the name of the branch ``HEAD`` names in the working tree that holds ``directory``.

    Raises:
        CommandError: ``directory`` is not in a git working tree, and the
            message names ``git init`` unless ``directory`` is in a bare
            repository or a repository's own directory; or ``HEAD`` names no
            branch.
    """
    try:
        top_level(directory)
    except RefError as error:
        try:
            inside = git(directory, "rev-parse", "--is-inside-git-dir").strip() == b"true"
        except RefError:
            inside = False
        if inside:
            raise CommandError(
                f"{directory} is inside a git repository's own directory or a bare "
                "repository, which has no working tree"
            ) from error
        raise CommandError(
            f"{directory} is not in a git working tree; run git init first"
        ) from error
    try:
        return git(directory, "symbolic-ref", "--quiet", "--short", "HEAD").decode().strip()
    except RefError as error:
        raise CommandError(
            f"HEAD names no branch in {directory}; weft init records the current branch"
        ) from error


SCP_LIKE_REMOTE = re.compile(
    r"(?P<host>[^/:@\s]+@(?:\[[^\]\s]+\]|[^/:\[\s]+)):(?P<absolute>/)?(?P<path>[^/\s]\S*)"
)
"""A remote in the form ``user@host:path``, which git reads as SSH and which is no IRI.

git reads a ``path`` that starts with neither ``/`` nor ``~`` from the remote
user's home directory."""


def run_init(arguments: argparse.Namespace) -> str:
    """Write ``weft.toml`` in the working directory, and return what ``weft init`` prints.

    Raises:
        CommandError: The error holds each of: the file exists, the working
            directory is not in a git working tree or ``HEAD`` names no
            branch, the repository is given as ``user@host:path``, and a
            value ``weft.settings.initial_configuration`` refuses.
        OSError: The file cannot be written.
    """
    directory = Path.cwd()
    target = directory / CONFIGURATION_FILE
    checks = Preconditions()
    if target.exists():
        checks.problems.append(f"{target} exists; weft init does not write over it")
    branch = checks.attempt(lambda: current_branch(directory))
    repository = arguments.repository
    remote = SCP_LIKE_REMOTE.fullmatch(repository)
    if remote is not None:
        home = "" if remote["absolute"] or remote["path"].startswith("~") else "~/"
        repository = f"ssh://{remote['host'].replace('%', '%25')}/{home}{remote['path']}"
        checks.problems.append(
            f"--repository {arguments.repository} is git's short form of an SSH remote and "
            f"not an IRI; give {repository} or the https:// form"
        )
    sources = arguments.sources or DEFAULT_SOURCES
    text = checks.attempt(
        lambda: initial_configuration(
            arguments.base,
            repository,
            sources,
            arguments.profile,
            branch or "main",
            str(target),
        )
    )
    if text is None or checks.problems:
        raise checks.error()
    with target.open("x", encoding="utf-8", newline="\n") as file:
        file.write(text)
    return (
        f"wrote {target}\n"
        f"weft reads the files git tracks: add {CONFIGURATION_FILE} and the sources "
        f"{' '.join(sources)} with git add, and commit them before weft report {branch}"
    )


def run_library(arguments: argparse.Namespace) -> str:
    """Return the standard library directory, after installing it for ``weft library install``.

    Raises:
        weft.standard_library.LibraryError: ``weft library path`` finds no
            directory, or one that does not hold the library.
        weft.refs.RefError: ``weft library install`` cannot check the library out.
        OSError: The per-user directory cannot be created.
    """
    if arguments.action == "install":
        return str(standard_library.install())
    return str(standard_library.resolve(announce=write_line))


def run_sync(arguments: argparse.Namespace) -> str:
    """Write the issue snapshot of ``weft sync issues``, and return what was written.

    The snapshot goes to the path, from the top level of the repository, of
    each ``[source.<name>]`` table of the project's configuration whose
    adapter is ``issues``, whose key kind is ``issue``, and that names no ``at``
    commit. A snapshot of another key kind is written by the project's own
    synchronization step, and the command leaves it as it is. The configuration
    and the root are found as for ``weft report``, and the configuration is
    combined with the profile's when ``--profile``, or else the ``[model]``
    table's ``profile`` key, states that the model uses it. A file that cannot
    be written whole keeps its earlier content.

    Raises:
        CommandError: The root is not in a git working tree, or no such
            table names a path.
        weft.configuration.ConfigurationError: No configuration file is
            found, the configuration is invalid, sets no ``issue`` key-kind
            base, or pairs two issue snapshots with one ref as
            ``weft.holons.refuse_two_issue_snapshots`` refuses.
        weft.issues.SyncError: The ``issue`` key-kind base names no repository
            on github.com, or GitHub cannot be read.
        OSError: A configuration file cannot be read, or a snapshot cannot be written.
    """
    from weft import issues
    from weft.holons import refuse_two_issue_snapshots

    located = locate(arguments)
    file = located.configuration_file
    stated = read_configuration(file).model or ModelSettings()
    uses_profile = stated.profile if arguments.profile is None else arguments.profile
    configuration = read_configuration(
        file, *library_configurations(ModelSettings(profile=uses_profile))
    )
    paths = sorted(
        {
            source.path
            for source in configuration.sources
            if source.adapter == ISSUES_ADAPTER and source.kind == ISSUE_KIND and source.at is None
        }
    )
    if not paths:
        raise CommandError(
            f"{file} names no snapshot to write: no [source.<name>] table "
            f'has adapter = "{ISSUES_ADAPTER}", the key kind "{ISSUE_KIND}", and no "at"'
        )
    refuse_two_issue_snapshots(
        (source, ref, configuration)
        for source in configuration.sources
        if (ref := configuration.recorded_ref(source)) is not None
    )
    try:
        top = top_level(located.root)
    except RefError as error:
        raise CommandError(str(error)) from error
    issue_base = configuration.key_base(ISSUE_KIND)
    repository, _ = issues.repository(issue_base)
    found = issues.read_issues(issue_base, issues.token(os.environ))
    synchronized_at = issues.snapshot_time(datetime.now(UTC))
    snapshot = issues.render_snapshot(found, synchronized_at, issue_base)
    for path in paths:
        target = top.joinpath(*path.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(f".{target.name}.partial")
        try:
            partial.write_text(snapshot, encoding="utf-8", newline="")
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)
    return (
        f"Wrote the state of {len(found)} issues of {repository} at {synchronized_at} "
        f"to {', '.join(paths)}"
    )


COMMANDS: dict[str, Callable[[argparse.Namespace], str | Outcome]] = {
    "report": run_report,
    "docs": run_docs,
    "mcp": run_mcp,
    "check": run_check,
    "validate": run_validate,
    "intent": run_intent,
    "init": run_init,
    "library": run_library,
    "sync": run_sync,
}
"""The function that runs each subcommand and returns its output, with its exit
status when that is not 0."""


REPLACED: dict[str, Any] = globals().get("REPLACED", {})
REPLACING = threading.Lock()


def warning_line(level: str, origin: str, message: str) -> str:
    """Return the line a command writes for a warning: ``weft: LEVEL from ORIGIN: MESSAGE``.

    ``level`` is lowercased, the lines of ``message`` are joined by one space,
    and the control characters left are :func:`escaped`.
    """
    folded = " ".join(line.strip() for line in message.splitlines() if line.strip())
    return escaped(f"weft: {level.lower()} from {origin}: {folded}")


def write_warning(line: str) -> None:
    """Write ``line`` to standard error and add it to the calling thread's
    :func:`warnings_written`, unless the thread's command wrote it already.

    Nothing is written when standard error is closed or a write fails, and a
    character the stream cannot encode is written as a backslash escape.
    """
    written = COMMAND_THREADS[threading.get_ident()]
    if line in written:
        return
    written.append(line)
    if sys.stderr is None:
        return
    try:
        print(line, file=sys.stderr)
    except UnicodeEncodeError:
        with suppress(Exception):
            print(line.encode("ascii", "backslashreplace").decode("ascii"), file=sys.stderr)
    except Exception:
        pass


def handle_as_line(logger: logging.Logger, record: logging.LogRecord) -> None:
    """Stand in for :meth:`logging.Logger.callHandlers`.

    On a thread in :data:`COMMAND_THREADS`, no handler receives ``record``. A
    record at WARNING or above, of a logger outside ``weft``, is written as
    one :func:`warning_line` naming the logger. On any other thread the
    replaced method handles the record.
    """
    if threading.get_ident() not in COMMAND_THREADS:
        REPLACED["callHandlers"](logger, record)
        return
    if record.levelno < logging.WARNING or record.name.split(".")[0] == "weft":
        return
    try:
        message = record.getMessage()
    except Exception:
        message = str(record.msg)
    write_warning(warning_line(record.levelname, record.name, message))


@contextmanager
def records_as_lines(command: str) -> Iterator[None]:
    """Write each log record of the calling thread at WARNING or above as one line on
    standard error while ``command`` runs, unless it is ``mcp``.

    A record becomes ``weft: LEVEL from LOGGER: MESSAGE``, without its traceback
    (:func:`handle_as_line`), and a command writes the same line once. No log
    handler receives a record of the calling thread, and records below WARNING and
    the records of Weft's own loggers are dropped. Other threads' records are
    handled as before, and Python warnings are left to :mod:`warnings`.

    The first call replaces :meth:`logging.Logger.callHandlers` with
    :func:`handle_as_line` for the life of the process, a reload of
    :mod:`weft.cli` included, and a later call puts it back only where the
    method is the original again. No logger, handler, level, filter, or
    :func:`logging.disable` threshold is changed.
    """
    if command == "mcp":
        yield
        return
    thread = threading.get_ident()
    with REPLACING:
        REPLACED.setdefault("callHandlers", logging.Logger.callHandlers)
        if logging.Logger.callHandlers is REPLACED["callHandlers"]:
            setattr(logging.Logger, "callHandlers", handle_as_line)
        entered = thread not in COMMAND_THREADS
        if entered:
            COMMAND_THREADS[thread] = []
    try:
        yield
    finally:
        if entered:
            with REPLACING:
                del COMMAND_THREADS[thread]


def written(output: str) -> bool:
    """Write ``output`` to standard output, and return whether it was written.

    When the process has no standard output, a line on standard error says so.
    When a write fails, the stream is pointed at the null device, so that the
    interpreter's flush at exit raises nothing, and a line on standard error
    gives the error, unless the error is that the reader closed the stream.
    """
    if sys.stdout is None:
        print("weft: standard output is closed", file=sys.stderr)
        return False
    try:
        sys.stdout.write(output if output.endswith("\n") else output + "\n")
        sys.stdout.flush()
    except OSError as error:
        if not isinstance(error, BrokenPipeError):
            print(escaped(f"weft: standard output: {error.strerror or error}"), file=sys.stderr)
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return False
    return True


@contextmanager
def collector_thresholds() -> Iterator[None]:
    """Set the cyclic garbage collector's thresholds to :data:`COLLECTOR_THRESHOLDS` for the
    block, and restore the thresholds it had before when the block exits.
    """
    before = gc.get_threshold()
    gc.set_threshold(*COLLECTOR_THRESHOLDS)
    try:
        yield
    finally:
        gc.set_threshold(*before)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``weft`` command.

    Returns:
        The status the subcommand's outcome gives, 0 otherwise; and when the
        subcommand cannot run, whatever exception it raises, or its output
        cannot be written to standard output, its status in :data:`FAILURE`,
        or 1. The error is written to standard error, one line per problem,
        except that a reader closing standard output is not reported. While a
        subcommand other than ``mcp`` runs, each log record of its thread at
        WARNING or above is one line (:func:`records_as_lines`), so standard
        error holds those lines, the lines the subcommand writes itself, and
        no traceback. While the subcommand runs and its output is written, the
        cyclic garbage collector's thresholds are :data:`COLLECTOR_THRESHOLDS`;
        the thresholds before the call are restored when it returns.

    Raises:
        Exception: With ``--traceback``, the exception that stops the
            subcommand; log records are handled as configured.
    """
    arguments = parser().parse_args(argv)
    failure = FAILURE.get(arguments.command, 1)
    with collector_thresholds():
        if arguments.traceback:
            ran = COMMANDS[arguments.command](arguments)
        else:
            try:
                with records_as_lines(arguments.command):
                    ran = COMMANDS[arguments.command](arguments)
            except Exception as error:
                for problem in problems_of(error):
                    print(escaped(f"weft: {one_line(problem)}"), file=sys.stderr)
                return failure
        outcome = Outcome(ran) if isinstance(ran, str) else ran
        if outcome.output and not written(outcome.output):
            return failure
        return outcome.status


if __name__ == "__main__":
    sys.exit(main())
