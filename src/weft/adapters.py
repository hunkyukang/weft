"""Turn a source outside the model into the graph a source holon holds.

``docs/graph-contract.md`` (Adapters) states the IRIs each adapter mints, the
triples it emits, and the range of each property. Each adapter reads one file,
from a path or as a :class:`Document` read from git, and returns one graph, in
which each record is minted as the target of the trace key ``kind:identifier``
that names it.
"""

from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ElementTree
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from rdflib import RDF, XSD, Graph, Literal, Namespace, URIRef

from weft.configuration import ISSUE_KIND, Configuration, key_kind_setting
from weft.normative import REQUIREMENT_METACLASSES, escape_name, resolve_key
from weft.vocabulary import DICTIONARY, ISSUE, TEST, TOOLKIT_PROPERTY

SYSML = Namespace("https://www.omg.org/spec/SysML/20250201/")

VOCABULARIES: Mapping[str, Path] = {
    str(DICTIONARY): Path(__file__).with_name("vocabularies") / "dictionary.ttl",
    str(TEST): Path(__file__).with_name("vocabularies") / "test.ttl",
    str(ISSUE): Path(__file__).with_name("vocabularies") / "issue.ttl",
}
"""The file declaring each adapter vocabulary, by namespace; every term is labeled draft."""

PREFIXES: Mapping[str, Namespace] = {"dict": DICTIONARY, "tst": TEST, "iss": ISSUE}
"""The prefix each adapter vocabulary is bound to."""

DICTIONARY_CLASSES: Mapping[str, URIRef] = {
    "command": DICTIONARY.Command,
    "event": DICTIONARY.Event,
    "telemetry": DICTIONARY.TelemetryChannel,
}
"""The class of a dictionary entry by its ``kind`` column, which is also its key kind."""

DICTIONARY_COLUMNS = ("kind", "name", "id")
INVENTORY_COLUMNS = ("test", "requirements")
TAG_SEPARATOR = ";"
DIGITS = re.compile(r"[0-9]+")

TEST_KIND = "test"
"""The key kind a test is minted under."""

COMMIT_KIND = "commit"
"""The key kind a commit is minted under."""

ISSUE_COLUMNS = (
    "key",
    "state",
    "state_reason",
    "title",
    "labels",
    "pull_request",
    "closed_at",
)
"""The columns of an issue snapshot, in the order ``weft sync issues`` writes them."""

NUMBER_COLUMN = "number"
"""The older spelling of an issue snapshot's ``key`` column, whose keys are ASCII digits."""

SYNCHRONIZED_AT = "# synchronized-at: "
"""What the first line of an issue snapshot holds before the synchronization time."""

SYNCHRONIZED_FROM = "# synchronized-from: "
"""What the second line of an issue snapshot holds before the base of the IRIs of the
issue system's issues."""

ISSUE_STATES = ("open", "closed")
BOOLEANS: Mapping[str, bool] = {"true": True, "false": False}
UTC_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
"""A time as an issue snapshot holds it: UTC, to the second, with the suffix ``Z``."""
UTC_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
REPORT_ROOTS = ("testsuites", "testsuite")
TEST_CASE = "testcase"
TIMESTAMP = "timestamp"
RESULT_SEGMENT = "/result/"
"""What a result's IRI holds between its run's IRI and its test's escaped identifier."""

FAILED_CHILDREN = (("error", "error"), ("failure", "failed"))
SKIPPED_CHILD = "skipped"
NOT_RUN_STATUS = "notrun"
NOT_RUN_RESULTS = frozenset({"suppressed", "skipped"})
SKIPPED = "skipped"
PASSED = "passed"


class AdapterError(ValueError):
    """A source file does not hold what its adapter reads."""


class Document(NamedTuple):
    """The contents of a file an adapter reads, with the name its errors give the file."""

    name: str
    """The file's name in error messages, such as ``{commit}:{path}``."""
    data: bytes
    """The file's contents."""


def document(source: Path | Document) -> Document:
    """Return ``source`` as a :class:`Document`, reading it when it is a path.

    Raises:
        OSError: The file cannot be read.
    """
    return source if isinstance(source, Document) else Document(str(source), source.read_bytes())


class UnresolvedKey(NamedTuple):
    """A key in a source file that names no element of the model, or several."""

    record: URIRef
    """The record that would link to the element."""
    key: str
    """The key as the source file holds it."""
    matches: tuple[URIRef, ...]
    """The elements the key names: none, or more than one."""


class IssueSnapshot(NamedTuple):
    """The graph the issue adapter writes, and the time its snapshot was synchronized."""

    graph: Graph
    """The source holon's triples."""
    synchronized_at: str
    """The synchronization time the snapshot records, as :func:`utc_time` reads it."""
    synchronized_from: str
    """The issue system the snapshot records, as the base of the IRIs of its issues."""


class SourceGraph(NamedTuple):
    """The graph an adapter writes, and the keys it could not resolve."""

    graph: Graph
    """The source holon's triples."""
    unresolved: list[UnresolvedKey]
    """Each key that names no element of the model or several, in file order;
    the graph holds no link for it."""


def vocabulary(namespace: Namespace) -> Graph:
    """Return the vocabulary graph of one of ``DICTIONARY``, ``TEST``, and ``ISSUE``."""
    return Graph().parse(VOCABULARIES[str(namespace)], format="turtle")


def new_graph(prefix: str) -> Graph:
    """Return an empty graph with one adapter vocabulary's prefix bound."""
    graph = Graph()
    graph.bind(prefix, PREFIXES[prefix])
    return graph


def short_named(normative: Graph, metaclasses: Iterable[str]) -> dict[str, list[URIRef]]:
    """Return the elements of the given metaclasses by declared short name."""
    found: dict[str, list[URIRef]] = defaultdict(list)
    for metaclass in sorted(metaclasses):
        for element in normative.subjects(RDF.type, SYSML[metaclass]):
            for name in normative.objects(element, TOOLKIT_PROPERTY.declaredShortName):
                if isinstance(element, URIRef):
                    found[str(name)].append(element)
    return found


def link(
    source: SourceGraph,
    record: URIRef,
    predicate: URIRef,
    key: str,
    elements: Mapping[str, Sequence[URIRef]],
) -> None:
    """Link ``record`` to the one element ``key`` names, or report the key."""
    matches = tuple(sorted(elements.get(key, ())))
    if len(matches) == 1:
        source.graph.add((record, predicate, matches[0]))
    else:
        source.unresolved.append(UnresolvedKey(record, key, matches))


def rows(
    table: Document, columns: Sequence[str], *, may_be_empty: bool = False
) -> Iterator[tuple[int, dict[str, str]]]:
    """Yield each data row of a CSV file with its line number.

    The file is read as UTF-8 with an optional byte order mark. Each header
    and value is stripped of surrounding whitespace, and a missing value is ``""``.

    Raises:
        AdapterError: The file is not UTF-8, its header lacks one of ``columns``
            or names one of them more than once, or it holds no data row and
            ``may_be_empty`` is false.
    """
    path = table.name
    try:
        text = table.data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise AdapterError(f"{path} is not UTF-8") from error
    reader = csv.DictReader(io.StringIO(text, newline=""))
    header = [column.strip() for column in reader.fieldnames or []]
    missing = [column for column in columns if column not in header]
    if missing:
        raise AdapterError(f"{path}: the header has no column {', '.join(missing)}")
    repeated = [column for column in columns if header.count(column) > 1]
    if repeated:
        raise AdapterError(
            f"{path}: the header names the column {', '.join(repeated)} more than once"
        )
    reader.fieldnames = header
    empty = True
    for row in reader:
        empty = False
        yield reader.line_num, {column: (row[column] or "").strip() for column in columns}
    if empty and not may_be_empty:
        raise AdapterError(f"{path} holds no data row")


def refuse_repeated(graph: Graph, record: URIRef, where: str) -> None:
    """Refuse a record the graph already holds.

    Raises:
        AdapterError: ``record`` is already a subject of ``graph``.
    """
    if (record, None, None) in graph:
        raise AdapterError(f"{where} repeats the record {record}")


def read_dictionary(
    path: Path | Document, normative: Graph, configuration: Configuration
) -> SourceGraph:
    """Read an F Prime dictionary table into the graph of its source holon.

    Each row is an entry named ``{component instance}.{entry name}``. It is
    minted as the target of the key ``{kind}:{name}`` and linked by
    ``dict:definedBy`` to the part usage of ``normative`` whose declared short
    name is the component instance.

    Args:
        path: A CSV file, or its contents, with the columns ``kind``
            (``command``, ``event``, or ``telemetry``), ``name``, and ``id``.
        normative: The model's normative graph.
        configuration: The project's configuration, which gives each kind's base.

    Returns:
        The graph, and each component instance that names no part usage or several.

    Raises:
        AdapterError: The table is not UTF-8, lacks a column or names one more
            than once, or holds no data row; or a row has another kind, a name
            without a component instance, an ``id`` that is not a string of
            ASCII digits, or the kind and name of an earlier row.
        weft.configuration.ConfigurationError: A kind has no configured base.
        OSError: The file cannot be read.
    """
    table = document(path)
    components = short_named(normative, ["PartUsage"])
    source = SourceGraph(new_graph("dict"), [])
    for line, row in rows(table, DICTIONARY_COLUMNS):
        where = f"{table.name}:{line}"
        kind, name, identifier = row["kind"], row["name"], row["id"]
        if kind not in DICTIONARY_CLASSES:
            raise AdapterError(
                f"{where} has the kind {kind!r}, not one of {sorted(DICTIONARY_CLASSES)}"
            )
        instance, _, entry = name.rpartition(".")
        if not (instance and entry):
            raise AdapterError(f"{where} names {name!r}, which has no component instance")
        if not DIGITS.fullmatch(identifier):
            raise AdapterError(f"{where} has the id {identifier!r}, which is not ASCII digits")
        record = resolve_key(f"{kind}:{name}", configuration, where)
        refuse_repeated(source.graph, record, where)
        source.graph.add((record, RDF.type, DICTIONARY_CLASSES[kind]))
        source.graph.add((record, DICTIONARY.name, Literal(name)))
        source.graph.add((record, DICTIONARY.identifier, Literal(int(identifier))))
        link(source, record, DICTIONARY.definedBy, instance, components)
    return source


def read_test_inventory(
    path: Path | Document, normative: Graph, configuration: Configuration
) -> SourceGraph:
    """Read a test inventory into the graph of its source holon.

    Each row is a test, minted as the target of the key ``test:{test}`` and
    linked by ``tst:taggedWith`` to the requirement of ``normative`` whose
    declared short name is each identifier the row tags it with.

    Args:
        path: A CSV file, or its contents, with the columns ``test`` and
            ``requirements``, which holds requirement identifiers separated by ``;``.
        normative: The model's normative graph.
        configuration: The project's configuration, which gives the ``test`` base.

    Returns:
        The graph, and each identifier that names no requirement or several.

    Raises:
        AdapterError: The table is not UTF-8, lacks a column or names one more
            than once, or holds no data row; or a row names no test or the test
            of an earlier row.
        weft.configuration.ConfigurationError: The ``test`` kind has no configured base.
        OSError: The file cannot be read.
    """
    table = document(path)
    requirements = short_named(normative, REQUIREMENT_METACLASSES)
    source = SourceGraph(new_graph("tst"), [])
    for line, row in rows(table, INVENTORY_COLUMNS):
        where = f"{table.name}:{line}"
        test = row["test"]
        if not test:
            raise AdapterError(f"{where} names no test")
        record = resolve_key(f"{TEST_KIND}:{test}", configuration, where)
        refuse_repeated(source.graph, record, where)
        source.graph.add((record, RDF.type, TEST.Test))
        source.graph.add((record, TEST.name, Literal(test)))
        tags = (tag.strip() for tag in row["requirements"].split(TAG_SEPARATOR))
        for tag in filter(None, tags):
            link(source, record, TEST.taggedWith, tag, requirements)
    return source


def outcome(case: ElementTree.Element) -> str:
    """Return a JUnit test case's outcome.

    The outcome is ``"error"`` with an ``error`` child, otherwise ``"failed"``
    with a ``failure`` child, otherwise ``"skipped"`` with a ``skipped`` child,
    a ``status`` of ``notrun``, or a ``result`` of ``suppressed`` or
    ``skipped`` (GoogleTest's attributes), and otherwise ``"passed"``.
    """
    for tag, name in FAILED_CHILDREN:
        if case.find(tag) is not None:
            return name
    if (
        case.find(SKIPPED_CHILD) is not None
        or case.get("status") == NOT_RUN_STATUS
        or case.get("result") in NOT_RUN_RESULTS
    ):
        return SKIPPED
    return PASSED


def start_time(timestamp: str | None) -> Literal | None:
    """Return a JUnit ``timestamp`` as an ``xsd:dateTime`` in UTC.

    Returns:
        ``None`` without a timestamp, and for one that is not an ISO 8601 date
        and time with a UTC offset, or whose time in UTC is outside the years
        1 to 9999.
    """
    try:
        moment = datetime.fromisoformat((timestamp or "").strip())
    except ValueError:
        return None
    if moment.tzinfo is None:
        return None
    try:
        return Literal(moment.astimezone(UTC))
    except OverflowError:
        return None


def timed_cases(
    element: ElementTree.Element, inherited: str | None = None
) -> Iterator[tuple[ElementTree.Element, str | None]]:
    """Yield each test case under ``element`` in document order, with its ``timestamp``.

    A case without one has that of the nearest element around it that has
    one, and ``inherited`` when none has.
    """
    for child in element:
        timestamp = child.get(TIMESTAMP) or inherited
        if child.tag == TEST_CASE:
            yield child, timestamp
        yield from timed_cases(child, timestamp)


def read_test_results(
    path: Path | Document, commit: str, configuration: Configuration, run: str
) -> Graph:
    """Read a JUnit XML test report into the graph of its source holon.

    Each ``testcase`` is a test identified as ``{classname}.{name}``, or
    ``{name}`` without a class name, each stripped of surrounding whitespace,
    and minted as the target of the key ``test:{identifier}``. Its result in
    the run is a node of its own, ``{run}/result/{identifier}`` with the
    identifier escaped as a name is, which carries the outcome and the run's
    start time and is linked to the test and to the commit, minted as the
    target of ``commit:{commit}``.

    Args:
        path: A JUnit XML report of one run, or its contents.
        commit: The full hash of the commit the run tested; JUnit XML records none.
        configuration: The project's configuration, which gives the ``test`` and
            ``commit`` bases.
        run: The IRI that identifies the run, under which its results are
            minted: the IRI of the report's source holon.

    Returns:
        The graph.

    Raises:
        AdapterError: The commit is not a full lowercase hexadecimal hash; the
            report is not well-formed XML, its root is not an unqualified
            ``testsuites`` or ``testsuite``, or it holds no test case; or a test
            case has no name or the identifier of an earlier one.
        weft.configuration.ConfigurationError: The ``test`` or ``commit`` kind has
            no configured base.
        OSError: The file cannot be read.
    """
    if not COMMIT.fullmatch(commit):
        raise AdapterError(f"{commit!r} is not the full lowercase hash of a commit")
    xml = document(path)
    where = xml.name
    try:
        report = ElementTree.parse(io.BytesIO(xml.data)).getroot()
    except ElementTree.ParseError as error:
        raise AdapterError(f"{where}: {error}") from error
    if report.tag not in REPORT_ROOTS:
        raise AdapterError(f"{where} has the root {report.tag!r}, not one of {list(REPORT_ROOTS)}")
    graph = new_graph("tst")
    ran_at = resolve_key(f"{COMMIT_KIND}:{commit}", configuration, where)
    graph.add((ran_at, RDF.type, TEST.Commit))
    cases = 0
    for case, timestamp in timed_cases(report, report.get(TIMESTAMP)):
        name, classname = (case.get("name") or "").strip(), (case.get("classname") or "").strip()
        if not name:
            raise AdapterError(f"{where} has a test case with no name")
        test = f"{classname}.{name}" if classname else name
        record = resolve_key(f"{TEST_KIND}:{test}", configuration, where)
        refuse_repeated(graph, record, where)
        graph.add((record, RDF.type, TEST.Test))
        graph.add((record, TEST.name, Literal(test)))
        result = URIRef(f"{run}{RESULT_SEGMENT}{escape_name(test)}")
        graph.add((result, RDF.type, TEST.Result))
        graph.add((result, TEST.resultOf, record))
        graph.add((result, TEST.outcome, Literal(outcome(case))))
        graph.add((result, TEST.ranAt, ran_at))
        started = start_time(timestamp)
        if started is not None:
            graph.add((result, TEST.startedAt, started))
        cases += 1
    if not cases:
        raise AdapterError(f"{where} holds no test case")
    return graph


def utc_time(text: str) -> datetime | None:
    """Return the time ``text`` gives, or ``None`` when it is not a time of an issue snapshot.

    A time is one :data:`UTC_TIME` matches whose date and time of day exist.
    """
    if UTC_TIME.fullmatch(text) is None:
        return None
    try:
        return datetime.strptime(text, UTC_TIME_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        return None


def labels(cell: str) -> list[str]:
    """Return the label names a snapshot's ``labels`` cell holds.

    The cell is one CSV record whose delimiter is ``;``, so a name that holds
    ``;`` or ``"`` is quoted in it.
    """
    names = next(csv.reader([cell], delimiter=TAG_SEPARATOR), [])
    return [name.strip() for name in names if name.strip()]


def issue_key_column(table: Document) -> str:
    """Return the column that holds an issue snapshot's keys: ``number`` when the
    header names it, whatever other columns it names, and ``key`` otherwise.

    Args:
        table: The snapshot's CSV table, the lines after its two first lines.
    """
    try:
        text = table.data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ISSUE_COLUMNS[0]
    header = {column.strip() for column in next(csv.reader(io.StringIO(text, newline="")), [])}
    return NUMBER_COLUMN if NUMBER_COLUMN in header else ISSUE_COLUMNS[0]


def read_issues(
    path: Path | Document, configuration: Configuration, kind: str = ISSUE_KIND
) -> IssueSnapshot:
    """Read an issue snapshot into the graph of its source holon.

    Each row is an issue or a pull request, minted as the target of the key
    ``{kind}:{key}`` with its key, state, title, and labels at the
    synchronization. A key is the ``key`` cell as :func:`rows` strips it, any
    text but the empty one. A snapshot whose header names ``number`` names its
    keys in ``number``, each ASCII digits, and an issue's key is that number
    written without leading zeros; a ``key`` column it also names is not read.
    An issue whose key is ASCII digits also carries the key as its number.

    Args:
        path: A snapshot as ``weft sync issues`` writes it, or its contents:
            a first line ``# synchronized-at: {time}``, a second line
            ``# synchronized-from: {base}``, which names the issue system by
            the base of the IRIs of its issues, then a CSV table with
            the columns of :data:`ISSUE_COLUMNS`, whose ``labels`` cell is
            read by :func:`labels`. A snapshot with no data row is one of an issue
            system that holds no issue.
        configuration: The project's configuration, which gives the base of ``kind``.
        kind: The key kind the snapshot's keys resolve under, the ``kind`` of
            its ``[source.<name>]`` table.

    Returns:
        The graph, the synchronization time, and the issue system.

    Raises:
        AdapterError: The snapshot is not UTF-8, has no first line that gives
            a time :func:`utc_time` reads, has no second line that names an
            issue system, names another issue system than the one whose
            issues the base of ``kind`` identifies, or lacks a column or names
            one more than once; or a row has an empty key, a number that is not ASCII
            digits, a state other than ``open`` and ``closed``, a
            ``pull_request`` other than ``true`` and ``false``, a
            ``closed_at`` that is not such a time, or the key of an earlier row.
        weft.configuration.ConfigurationError: ``kind`` has no configured base.
        OSError: The file cannot be read.
    """
    snapshot = document(path)
    first, _, rest = snapshot.data.removeprefix(b"\xef\xbb\xbf").partition(b"\n")
    second, _, table = rest.partition(b"\n")
    try:
        heading, origin = first.decode("utf-8").strip(), second.decode("utf-8").strip()
    except UnicodeDecodeError as error:
        raise AdapterError(f"{snapshot.name} is not UTF-8") from error
    synchronized_at = heading.removeprefix(SYNCHRONIZED_AT)
    if not heading.startswith(SYNCHRONIZED_AT) or utc_time(synchronized_at) is None:
        raise AdapterError(
            f"{snapshot.name}:1 is not {SYNCHRONIZED_AT!r} followed by a UTC time such as "
            "2026-12-13T08:30:00Z"
        )
    synchronized_from = origin.removeprefix(SYNCHRONIZED_FROM)
    if not origin.startswith(SYNCHRONIZED_FROM) or not synchronized_from:
        raise AdapterError(
            f"{snapshot.name}:2 is not {SYNCHRONIZED_FROM!r} followed by the base of the IRIs "
            "of the issue system's issues, such as https://github.com/{owner}/{name}/issues/; "
            "weft sync issues writes the line"
        )
    base = configuration.key_base(kind)
    if synchronized_from != base:
        raise AdapterError(
            f"{snapshot.name}:2 holds the issues of {synchronized_from}, and "
            f"{key_kind_setting(kind)} is {base}; a snapshot is read only under the "
            "base of the issue system it was synchronized from"
        )
    graph = new_graph("iss")
    named = Document(snapshot.name, table)
    column = issue_key_column(named)
    for line, row in rows(named, (column, *ISSUE_COLUMNS[1:]), may_be_empty=True):
        where = f"{snapshot.name}:{line + 2}"
        key, state, closed_at = row[column], row["state"], row["closed_at"]
        if column == NUMBER_COLUMN:
            if not DIGITS.fullmatch(key):
                raise AdapterError(f"{where} has the number {key!r}, which is not ASCII digits")
            key = str(int(key))
        elif not key:
            raise AdapterError(f"{where} has an empty key")
        if state not in ISSUE_STATES:
            raise AdapterError(f"{where} has the state {state!r}, not one of {list(ISSUE_STATES)}")
        if row["pull_request"] not in BOOLEANS:
            raise AdapterError(
                f"{where} has the pull_request {row['pull_request']!r}, not one of "
                f"{sorted(BOOLEANS)}"
            )
        if closed_at and utc_time(closed_at) is None:
            raise AdapterError(f"{where} has the closed_at {closed_at!r}, which is not a UTC time")
        record = resolve_key(f"{kind}:{key}", configuration, where)
        refuse_repeated(graph, record, where)
        graph.add((record, RDF.type, ISSUE.Issue))
        graph.add((record, ISSUE.key, Literal(key)))
        if DIGITS.fullmatch(key):
            graph.add((record, ISSUE.number, Literal(int(key))))
        graph.add((record, ISSUE.state, Literal(state)))
        graph.add((record, ISSUE.title, Literal(row["title"])))
        graph.add((record, ISSUE.isPullRequest, Literal(BOOLEANS[row["pull_request"]])))
        if row["state_reason"]:
            graph.add((record, ISSUE.stateReason, Literal(row["state_reason"])))
        if closed_at:
            graph.add((record, ISSUE.closedAt, Literal(closed_at, datatype=XSD.dateTime)))
        for name in labels(row["labels"]):
            graph.add((record, ISSUE.label, Literal(name)))
    return IssueSnapshot(graph, synchronized_at, synchronized_from)
