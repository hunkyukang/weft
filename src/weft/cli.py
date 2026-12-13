"""The ``weft`` command.

``weft report`` derives every ref a project's configuration records from a
git checkout, each with the configuration at its commit, builds the holons
with the source holons the ``[source.<name>]`` tables name, and writes the
traceability matrix, the component sections, and the gap analysis of one
ref, and with ``--compare`` what differs from another ref, as Markdown or
JSON. ``weft mcp`` serves the capture tools, ``validate``, and the serve tools of
the MCP service on a project's checkout over standard input and output (decision
0017); it needs the extra ``weft[mcp]``. Neither makes a network request.
``weft init`` writes a project's first ``weft.toml``, and ``weft library`` finds
and installs the standard library (decision 0021). ``weft sync issues`` reads the
state of the project's issues from GitHub and writes it as a snapshot file into
the checkout (R5.4). ``weft library install`` and ``weft sync issues`` are the
commands that make network requests, and validation and reports make none.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple, TypeVar

from weft import standard_library
from weft.configuration import (
    CONFIGURATION_FILE,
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
    read_project,
)
from weft.standard_library import LibraryError

DEFAULT_SOURCES = ("*.sysml",)
"""The source patterns ``weft init`` writes when it is given none."""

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
            'whose adapter is "issues" and that sets no "at". Sends the token of '
            "$GITHUB_TOKEN or $GH_TOKEN when one is set."
        ),
    )
    syncing.add_argument("system", choices=[ISSUES_ADAPTER], help="what to synchronize")
    add_project_options(syncing)


def parser() -> argparse.ArgumentParser:
    """Return the parser of the ``weft`` command's arguments."""
    command = argparse.ArgumentParser(prog="weft", description=__doc__.splitlines()[0])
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
    serving = commands.add_parser(
        "mcp",
        help="serve the MCP service's tools over standard input and output",
        description=(
            "Serve the MCP service's capture tools, validate, and serve tools on a project's "
            "checkout over standard input and output. Requires the extra weft[mcp]."
        ),
    )
    add_project_options(serving)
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


def run_report(arguments: argparse.Namespace) -> str:
    """Return the output of ``weft report``.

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
    (``weft.holons.configured_sources``).

    Raises:
        CommandError: The command cannot start; the error holds each of: no
            standard library directory is found, no configuration file is
            found, the configuration is invalid, no source pattern is given
            or configured, the configuration names no repository, and a ref
            is not recorded.
        weft.configuration.ConfigurationError: A configuration at a commit is
            invalid, or its sources are malformed.
        weft.refs.RefError: A ref, a configuration, or a source file cannot be
            read from the checkout.
        weft.toolkit.ToolkitError: The toolkit cannot export the sources.
        weft.normative.DerivationError: The derivation fails.
        weft.adapters.AdapterError: A source file does not hold what its adapter reads.
        OSError: A configuration file cannot be read.
    """
    from weft.adapters import SourceGraph
    from weft.holons import build_holons
    from weft.sources import read_sources
    from weft.versions import derive_refs

    checks = Preconditions()
    selected = selection(arguments)
    library = checks.attempt(lambda: standard_library.resolve(arguments.library))
    located = checks.attempt(lambda: locate(arguments))
    own = None
    if located is not None:
        file = located.configuration_file
        own = checks.attempt(lambda: read_configuration(file))
    if own is not None:
        stated = own
        checks.attempt(lambda: selected.over(stated.model, str(file)))
        checks.attempt(stated.repository_iri)
        checks.attempt(lambda: recorded(stated, arguments.ref))
        if arguments.compare is not None:
            checks.attempt(lambda: recorded(stated, arguments.compare))
    if library is None or located is None or checks.problems:
        raise checks.error()
    configuration, _ = read_project(located.configuration_file, selected)
    ref = recorded(configuration, arguments.ref)
    base_ref = None if arguments.compare is None else recorded(configuration, arguments.compare)
    versions = derive_refs(
        located.root, configuration, located.configuration_file, selected, library
    )
    sources = read_sources(located.root, configuration, versions)
    for source in sources:
        if isinstance(source.graph, SourceGraph):
            for unresolved in source.graph.unresolved:
                print(
                    f"weft: {source.configured.name}: the key {unresolved.key!r} of "
                    f"{unresolved.record} names {len(unresolved.matches)} elements and links none",
                    file=sys.stderr,
                )
    dataset = build_holons(configuration, versions, sources)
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
    return render_report(rendered, keys) + "\n" + render_comparison(comparison)


def one_line(message: str) -> str:
    """Return ``message`` as one line.

    A message of several lines becomes its first line, followed by its second
    when the first ends with a colon, and a count of the lines left out.
    """
    lines = [line.strip() for line in message.splitlines() if line.strip()]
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
            each of: no standard library directory is found, and no
            configuration file is found; or the root is not in a git working
            tree.
    """
    if importlib.util.find_spec("mcp") is None:
        raise CommandError("weft mcp needs the MCP Python SDK; install the extra weft[mcp]")
    from weft.service import Project, serve

    checks = Preconditions()
    selected = selection(arguments)
    library = checks.attempt(lambda: standard_library.resolve(arguments.library))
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
        weft.standard_library.LibraryError: ``weft library path`` finds no directory.
        weft.refs.RefError: ``weft library install`` cannot check the library out.
        OSError: The per-user directory cannot be created.
    """
    if arguments.action == "install":
        return str(standard_library.install())
    return str(standard_library.resolve())


def run_sync(arguments: argparse.Namespace) -> str:
    """Write the issue snapshot of ``weft sync issues``, and return what was written.

    The snapshot goes to the path, from the top level of the repository, of
    each ``[source.<name>]`` table of the project's configuration whose
    adapter is ``issues`` and that names no ``at`` commit. The configuration
    and the root are found as for ``weft report``, and the configuration is
    combined with the profile's when ``--profile``, or else the ``[model]``
    table's ``profile`` key, states that the model uses it. A file that cannot
    be written whole keeps its earlier content.

    Raises:
        CommandError: The root is not in a git working tree, or no such
            table names a path.
        weft.configuration.ConfigurationError: No configuration file is
            found, the configuration is invalid, sets no ``issue`` key-kind
            base, or pairs two issue snapshots with one ref, which
            ``weft.holons.configured_sources`` refuses.
        weft.issues.SyncError: The ``issue`` key-kind base names no repository
            on github.com, or GitHub cannot be read.
        OSError: A configuration file cannot be read, or a snapshot cannot be written.
    """
    from weft import issues
    from weft.adapters import ISSUE_KIND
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
            if source.adapter == ISSUES_ADAPTER and source.at is None
        }
    )
    if not paths:
        raise CommandError(
            f"{file} names no snapshot to write: no [source.<name>] table "
            f'has adapter = "{ISSUES_ADAPTER}" and no "at"'
        )
    refuse_two_issue_snapshots(
        (source, ref)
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


COMMANDS: dict[str, Callable[[argparse.Namespace], str]] = {
    "report": run_report,
    "mcp": run_mcp,
    "init": run_init,
    "library": run_library,
    "sync": run_sync,
}
"""The function that runs each subcommand and returns its output."""


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``weft`` command.

    Returns:
        0 on success, and 1 when the command fails; the error is written to
        standard error, one line per problem.
    """
    arguments = parser().parse_args(argv)
    from weft.toolkit import ToolkitError

    try:
        output = COMMANDS[arguments.command](arguments)
    except OSError as error:
        described = f"{error.filename}: {error.strerror}" if error.filename else str(error)
        print(f"weft: {one_line(described)}", file=sys.stderr)
        return 1
    except (CommandError, ConfigurationError) as error:
        for problem in error.problems:
            print(f"weft: {one_line(problem)}", file=sys.stderr)
        return 1
    except (ValueError, ToolkitError) as error:
        print(f"weft: {one_line(str(error))}", file=sys.stderr)
        return 1
    if output:
        sys.stdout.write(output if output.endswith("\n") else output + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
