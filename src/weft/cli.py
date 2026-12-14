"""The ``weft`` command.

``weft report`` derives every ref a project's configuration records from a
git checkout, each with the configuration at its commit, builds the holons
with the source holons the ``[source.<name>]`` tables name, and writes the
traceability matrix, the component sections, and the gap analysis of one
ref, and with ``--compare`` what differs from another ref, as Markdown or
JSON. ``weft mcp`` serves the capture tools, ``validate``, and the serve tools of
the MCP service on a project's checkout over standard input and output (decision
0017); it needs the extra ``mdd-weft[mcp]``. Neither makes a network request.
``weft sync issues`` reads the state of the project's issues from GitHub and
writes it as a snapshot file into the checkout (R5.4); it is a command that
makes network requests, and validation and reports make none.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from weft import profile
from weft.configuration import ISSUES_ADAPTER, Configuration, RecordedRef, read_configuration
from weft.report import as_data, compare, render_comparison, render_report, report

LIBRARY_VARIABLE = "WEFT_SYSML_LIBRARY"
"""The environment variable that names the standard library directory by default."""


class CommandError(ValueError):
    """The command cannot run on what it was given."""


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
        "--configuration", type=Path, required=True, help="the project's weft.toml"
    )
    command.add_argument(
        "--root",
        type=Path,
        default=Path(),
        help="the project's root directory, in a git working tree (default: .)",
    )
    command.add_argument(
        "--sources",
        action="append",
        required=True,
        metavar="PATTERN",
        help="a pattern relative to the root that selects the model's sources; repeatable",
    )
    command.add_argument(
        "--library",
        type=Path,
        help=f"the standard library directory (default: ${LIBRARY_VARIABLE})",
    )
    command.add_argument(
        "--profile",
        action="store_true",
        help="derive with the WeftProfile library package the Weft package ships",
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
            "checkout over standard input and output. Requires the extra mdd-weft[mcp]."
        ),
    )
    add_project_options(serving)
    add_sync_command(commands)
    return command


def library_directory(arguments: argparse.Namespace) -> Path:
    """Return the standard library directory ``--library`` or ``$WEFT_SYSML_LIBRARY`` names.

    Raises:
        CommandError: Neither names one, or it is not a directory.
    """
    library = arguments.library or os.environ.get(LIBRARY_VARIABLE)
    if not library:
        raise CommandError(f"give --library or set {LIBRARY_VARIABLE}")
    if not Path(library).is_dir():
        raise CommandError(f"the standard library directory {library} is not a directory")
    return Path(library)


def run_report(arguments: argparse.Namespace) -> str:
    """Return the output of ``weft report``.

    Each ref is derived with the configuration at its commit, and with the
    configuration ``--configuration`` names when its commit holds none, so an
    uncommitted edit to a ref's shapes, library package bases, or paired
    sources changes only the refs whose commits hold no configuration. The
    recorded refs, the ``[source]`` tables' refs, the project base the holons
    are minted under, and the key-kind bases of the test reports are read from
    the file ``--configuration`` names for every ref. Each source holon is read as the
    configuration that pairs it with a ref names it, and a test report as the
    configuration ``--configuration`` names it
    (``weft.holons.configured_sources``).

    Raises:
        CommandError: No standard library directory is given or it is not a
            directory, or a ref is not recorded.
        weft.configuration.ConfigurationError: A configuration is invalid, or
            its sources are malformed.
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
    from weft.versions import derive_versions

    library = library_directory(arguments)
    libraries = [profile.CONFIGURATION] if arguments.profile else []
    configuration = read_configuration(arguments.configuration, *libraries)
    ref = recorded(configuration, arguments.ref)
    base_ref = None if arguments.compare is None else recorded(configuration, arguments.compare)
    versions = derive_versions(
        arguments.root,
        configuration,
        arguments.configuration,
        arguments.sources,
        library,
        [profile.source()] if arguments.profile else [],
        libraries,
    )
    sources = read_sources(arguments.root, configuration, versions)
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

    Raises:
        CommandError: The MCP Python SDK is not installed, no standard library
            directory is given or it is not a directory, or ``--root`` is not
            in a git working tree.
    """
    if importlib.util.find_spec("mcp") is None:
        raise CommandError("weft mcp needs the MCP Python SDK; install the extra mdd-weft[mcp]")
    from weft.refs import RefError, top_level
    from weft.service import Project, serve

    project = Project(
        arguments.root,
        arguments.configuration,
        tuple(arguments.sources),
        library_directory(arguments),
        arguments.profile,
    )
    try:
        top_level(arguments.root)
    except RefError as error:
        raise CommandError(str(error)) from error
    serve(project)
    return ""


def run_sync(arguments: argparse.Namespace) -> str:
    """Write the issue snapshot of ``weft sync issues``, and return what was written.

    The snapshot goes to the path, from the top level of the repository, of
    each ``[source.<name>]`` table of the file ``--configuration`` names whose
    adapter is ``issues`` and that names no ``at`` commit. A file that cannot
    be written whole keeps its earlier content.

    Raises:
        CommandError: ``--root`` is not in a git working tree, or no such
            table names a path.
        weft.configuration.ConfigurationError: The configuration is invalid,
            sets no ``issue`` key-kind base, or pairs two issue snapshots with
            one ref, which ``weft.holons.configured_sources`` refuses.
        weft.issues.SyncError: The ``issue`` key-kind base names no repository
            on github.com, or GitHub cannot be read.
        OSError: A configuration file cannot be read, or a snapshot cannot be written.
    """
    from weft import issues
    from weft.adapters import ISSUE_KIND
    from weft.holons import refuse_two_issue_snapshots
    from weft.refs import RefError, top_level

    libraries = [profile.CONFIGURATION] if arguments.profile else []
    configuration = read_configuration(arguments.configuration, *libraries)
    paths = sorted(
        {
            source.path
            for source in configuration.sources
            if source.adapter == ISSUES_ADAPTER and source.at is None
        }
    )
    if not paths:
        raise CommandError(
            f"{arguments.configuration} names no snapshot to write: no [source.<name>] table "
            f'has adapter = "{ISSUES_ADAPTER}" and no "at"'
        )
    refuse_two_issue_snapshots(
        (source, ref)
        for source in configuration.sources
        if (ref := configuration.recorded_ref(source)) is not None
    )
    try:
        top = top_level(arguments.root)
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
    "sync": run_sync,
}
"""The function that runs each subcommand and returns its output."""


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``weft`` command.

    Returns:
        0 on success, and 1 when the command fails; the error is written to
        standard error.
    """
    arguments = parser().parse_args(argv)
    from weft.toolkit import ToolkitError

    try:
        output = COMMANDS[arguments.command](arguments)
    except OSError as error:
        described = f"{error.filename}: {error.strerror}" if error.filename else str(error)
        print(f"weft: {one_line(described)}", file=sys.stderr)
        return 1
    except (ValueError, ToolkitError) as error:
        print(f"weft: {one_line(str(error))}", file=sys.stderr)
        return 1
    if output:
        sys.stdout.write(output if output.endswith("\n") else output + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
