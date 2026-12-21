"""Read the source holons a project's configuration names (decision 0010).

Each source's file is read from git at the commit the configuration names, or
at the commit of the ref it pairs with, and turned into a graph by its adapter
(``weft.adapters``).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from rdflib import Graph

from weft.adapters import (
    AdapterError,
    Document,
    SourceGraph,
    read_dictionary,
    read_issues,
    read_test_inventory,
    read_test_results,
)
from weft.configuration import (
    AT_KEY,
    DICTIONARY_ADAPTER,
    ISSUE_KIND,
    ISSUES_ADAPTER,
    TEST_INVENTORY_ADAPTER,
    TEST_RESULTS_ADAPTER,
    Configuration,
    ConfiguredSource,
    source_setting,
)
from weft.holons import Source, Version, configured_sources, source_holon
from weft.refs import RefError, commit_named, file_at

PAIRED_READERS: Mapping[str, Callable[[Document, Graph, Configuration], SourceGraph]] = {
    DICTIONARY_ADAPTER: read_dictionary,
    TEST_INVENTORY_ADAPTER: read_test_inventory,
}
"""The adapter function of each adapter kind that resolves keys against a ref's
normative graph."""


def read_source(
    root: Path, source: ConfiguredSource, version: Version | None, configuration: Configuration
) -> Source:
    """Read one configured source with its adapter.

    Args:
        root: A directory inside the project's git working tree.
        source: The source as a configuration names it.
        version: The version of the ref the source pairs with, whose
            normative graph a dictionary's or a test inventory's keys resolve
            against and whose configuration gives the key-kind bases; ``None``
            for a test report.
        configuration: The configuration that gives a test report's key-kind
            bases and the project's base, under which the report's source
            holon and its results are minted: the project's configuration
            from the working tree.

    Returns:
        The source holon's graph, read at ``source.at`` or, when that is not
        set, at the commit ``version`` resolved to.

    Raises:
        weft.refs.RefError: No commit is named to read the file at, the
            commit ``source.at`` names is not in the clone, or the file is
            absent at that commit or is not a regular file.
        weft.adapters.AdapterError: The file does not hold what its adapter
            reads, or the adapter needs a version and none is given.
        weft.configuration.ConfigurationError: A key kind has no configured base,
            or a test report is read and the project has none.
    """
    at = source.at if source.at is not None else None if version is None else version.commit
    if at is None:
        raise RefError(f"source {source.name!r} names no commit to read {source.path} at")
    if source.at is not None and commit_named(root, source.at) is None:
        raise RefError(
            f"{source_setting(source.name, AT_KEY)} names {source.at}, "
            f"which is not a commit in the clone at {root}"
        )
    data = file_at(root, at, source.path)
    if data is None:
        raise RefError(f"source {source.name!r}: no file {source.path} at {at}")
    document = Document(f"{at}:{source.path}", data)
    if source.adapter == TEST_RESULTS_ADAPTER:
        run = source_holon(configuration.project_base(), source.name)
        graph = read_test_results(document, source.tested_commit or "", configuration, run)
        return Source(source, graph, at)
    if version is None:
        raise AdapterError(f"source {source.name!r} is a {source.adapter} paired with no ref")
    if source.adapter == ISSUES_ADAPTER:
        snapshot = read_issues(document, version.configuration, source.kind or ISSUE_KIND)
        return Source(
            source,
            snapshot.graph,
            at,
            version.ref,
            snapshot.synchronized_at,
            snapshot.synchronized_from,
        )
    reader = PAIRED_READERS[source.adapter]
    return Source(
        source, reader(document, version.normative, version.configuration), at, version.ref
    )


def read_sources(
    root: Path, configuration: Configuration, versions: Sequence[Version]
) -> list[Source]:
    """Read every source holon ``weft.holons.configured_sources`` names, in name order.

    Args:
        root: A directory inside the project's git working tree.
        configuration: The project's configuration, read from the working tree.
        versions: One derived version per recorded ref.

    Returns:
        The sources, for ``weft.holons.build_holons``. A dictionary's or test
        inventory's graph is a ``weft.adapters.SourceGraph``, which lists the
        keys that resolved to no element or to several. An issue snapshot's
        source carries its synchronization time.

    Raises:
        weft.configuration.ConfigurationError: The configured sources are
            malformed as ``weft.holons.configured_sources`` states, or a key
            kind has no configured base.
        weft.refs.RefError: A file cannot be read.
        weft.adapters.AdapterError: A file does not hold what its adapter reads.
    """
    return [
        read_source(root, source, version, configuration)
        for source, version in configured_sources(configuration, versions)
    ]
