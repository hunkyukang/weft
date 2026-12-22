"""The issue synchronization and the issue adapter (docs/SPEC.md R5.4)."""

import csv
import http.client
import io
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path

import pytest
from rdflib import OWL, RDF, RDFS, Graph, Literal, URIRef

from weft import issues, profile
from weft.adapters import AdapterError, Document, read_issues, read_test_inventory
from weft.adapters import vocabulary as adapter_vocabulary
from weft.cli import main
from weft.configuration import (
    ADAPTERS,
    CONFIGURATION_FILE,
    Configuration,
    ConfigurationError,
    read_configuration,
)
from weft.holons import build_holons, source_holon
from weft.issues import Issue, Page, SyncError
from weft.normative import resolve_key
from weft.report import render_report, report
from weft.sources import read_sources
from weft.test._checkout import ROOT, needs_checkout
from weft.test._fprime import FPRIME_CONFIGURATION, git
from weft.test._model import CORPUS
from weft.versions import derive_versions
from weft.vocabulary import ISSUE, MODEL, TEST, TOOLKIT_PROPERTY

REPOSITORY = "https://github.com/example/pump"
FIRST_URL = "https://api.github.com/repos/example/pump/issues?state=all&per_page=100"
SECOND_URL = f"{FIRST_URL}&page=2"
BASE = "https://github.com/example/pump/issues/"
CONFIGURATION = Configuration("https://example.org/pump/", {}, {"issue": BASE})
TRACKED_BY = URIRef("http://open-services.net/ns/rm#trackedBy")
SYNCHRONIZED_AT = "2026-12-13T08:30:00Z"
STRING = URIRef("http://www.w3.org/2001/XMLSchema#string")
DATE_TIME = URIRef("http://www.w3.org/2001/XMLSchema#dateTime")


def recorded(number, state="open", **fields):
    return {
        "number": number,
        "state": state,
        "state_reason": None,
        "title": f"Issue {number}",
        "labels": [],
        "closed_at": None,
        "html_url": f"{BASE}{number}",
        **fields,
    }


PAGES = {
    FIRST_URL: Page(
        json.dumps(
            [
                recorded(
                    7,
                    "closed",
                    state_reason="completed",
                    title='Hold the "dry" mass, and the wet',
                    labels=[{"name": "requirement"}, {"name": "mass"}],
                    closed_at="2026-12-01T09:00:00Z",
                ),
                recorded(5, "closed", pull_request={"url": "u"}, closed_at="2026-11-30T10:00:00Z"),
            ]
        ).encode(),
        f'<{FIRST_URL}&page=0>; rel="prev", <{SECOND_URL}>; rel="next"',
    ),
    SECOND_URL: Page(
        json.dumps([recorded(2, state_reason="reopened")]).encode(),
        f'<{FIRST_URL}>; rel="prev"',
    ),
}
SNAPSHOT = f"""# synchronized-at: {SYNCHRONIZED_AT}
# synchronized-from: {BASE}
key,state,state_reason,title,labels,pull_request,closed_at
2,open,reopened,Issue 2,,false,
5,closed,,Issue 5,,true,2026-11-30T10:00:00Z
7,closed,completed,"Hold the ""dry"" mass, and the wet",mass;requirement,false,2026-12-01T09:00:00Z
"""
NUMBERED_SNAPSHOT = SNAPSHOT.replace("\nkey,", "\nnumber,")
"""The snapshot ``weft sync issues`` wrote before it named the key column ``key``."""
TICKET = "https://example.org/pump/ticket/"
TICKETS = Configuration("https://example.org/pump/", {}, {"issue": BASE, "ticket": TICKET})


def responses(pages, requests):
    def fetch(url, token):
        requests.append((url, token))
        return pages[url]

    return fetch


def snapshot(
    *rows,
    first=f"# synchronized-at: {SYNCHRONIZED_AT}",
    second=f"# synchronized-from: {BASE}",
    header="key,state,state_reason,title,labels,pull_request,closed_at",
):
    lines = [first, second, header, *rows]
    return Document("0123:issues.csv", ("\n".join(lines) + "\n").encode())


def test_a_synchronization_pages_through_every_issue_and_pull_request():
    requests: list[tuple[str, str | None]] = []
    found = issues.read_issues(BASE, "secret", responses(PAGES, requests))
    assert requests == [(FIRST_URL, "secret"), (SECOND_URL, "secret")]
    assert [read.number for read in found] == [2, 5, 7]
    assert found[1] == Issue(5, "closed", "", "Issue 5", (), True, "2026-11-30T10:00:00Z")
    assert found[2].labels == ("mass", "requirement")
    assert issues.render_snapshot(found, SYNCHRONIZED_AT, BASE) == SNAPSHOT


@pytest.mark.parametrize(
    "base",
    [
        "https://gitlab.example.org/pump/skid/issues/",
        "https://github.com/example/issues/",
        "http://github.com/example/pump/issues/",
        "https://github.com/example/pump/",
        "https://github.com/example/pump/issues",
        "https://user:secret@github.com/example/pump/issues/",
        "https://github.com:8443/example/pump/issues/",
        "https://github.com/example/pump/issues/?state=open",
        "https://github.com/example/pump.git/issues/",
        "https://github.com/example/pump.GIT/issues/",
        "https://github.com/example/pump.Git/issues/",
        "https://github.com/example/../issues/",
        "https://github.com/example/./issues/",
    ],
)
def test_an_issue_base_that_names_no_repository_on_github_is_refused(base):
    requests: list[tuple[str, str | None]] = []
    message = (
        r"reads only GitHub's REST API, for the repository whose issues "
        rf'key-kind\."issue"\.base names, and that base is {re.escape(base)}, not '
        r"https://github\.com/\{owner\}/\{name\}/issues/$"
    )
    with pytest.raises(SyncError, match=message):
        issues.read_issues(base, None, responses(PAGES, requests))
    assert requests == []


def test_an_issue_base_names_its_repository_as_written():
    base = "https://github.com/Example_emu/.Pump-2.git.io/issues/"
    assert issues.repository(base) == (
        "https://github.com/Example_emu/.Pump-2.git.io",
        "Example_emu/.Pump-2.git.io",
    )


@pytest.mark.parametrize(
    ("page", "message"),
    [
        (Page(b"[]", '<https://example.org/next>; rel="next"'), "which is not under https://api"),
        (Page(b"[]", f'<{FIRST_URL}>; rel="next"'), "which was already read"),
        (Page(b"<html>", None), "did not answer with JSON"),
        (Page(b'{"message": "Not Found"}', None), "did not answer with a list of issues"),
        (Page(b'["text"]', None), "in place of an issue"),
        (Page(json.dumps([recorded(1, "merged")]).encode(), None), "not as GitHub's REST API"),
        (Page(json.dumps([recorded("1")]).encode(), None), "not as GitHub's REST API"),
        (
            Page(
                json.dumps([recorded(1, "closed", closed_at="2026-02-30T13:27:48Z")]).encode(), None
            ),
            "not as GitHub's REST API",
        ),
    ],
)
def test_a_response_that_is_not_githubs_issue_list_fails(page, message):
    with pytest.raises(SyncError, match=message):
        issues.read_issues(BASE, None, lambda url, token: page)


def test_the_token_is_github_token_then_gh_token():
    assert issues.token({"GITHUB_TOKEN": "a", "GH_TOKEN": "b"}) == "a"
    assert issues.token({"GITHUB_TOKEN": "", "GH_TOKEN": "b"}) == "b"
    assert issues.token({}) is None


class Opener:
    def __init__(self, answer):
        self.answer = answer
        self.sent = []

    def open(self, request, timeout):
        self.sent.append((request, timeout))
        return self.answer(request)


def test_a_request_sends_the_token_and_reads_the_link_header(monkeypatch):
    class Response(io.BytesIO):
        headers = {"Link": '<https://api.github.com/next>; rel="next"'}

    opener = Opener(lambda request: Response(b"[]"))
    handlers = []

    def build_opener(*given):
        handlers.append(given)
        return opener

    monkeypatch.setattr(urllib.request, "build_opener", build_opener)
    assert issues.request_page(FIRST_URL, "secret") == Page(
        b"[]", '<https://api.github.com/next>; rel="next"'
    )
    assert issues.request_page(FIRST_URL, None).body == b"[]"
    assert handlers == [(issues.ApiRedirects,)] * 2
    (first, timeout), (second, _) = opener.sent
    assert timeout == issues.TIMEOUT_SECONDS
    assert first.full_url == FIRST_URL
    assert first.get_header("Authorization") == "Bearer secret"
    assert second.get_header("Authorization") is None
    assert second.get_header("Accept") == "application/vnd.github+json"


def test_a_redirect_is_followed_only_under_githubs_rest_api():
    request = urllib.request.Request(FIRST_URL, headers={"Authorization": "Bearer secret"})
    moved = "https://api.github.com/repositories/1/issues?state=all&per_page=100"
    followed = issues.ApiRedirects().redirect_request(request, None, 301, "Moved", {}, moved)
    assert followed is not None
    assert followed.full_url == moved
    for elsewhere in ("http://evil.example/x", "https://api.github.com.evil.example/x"):
        with pytest.raises(SyncError, match=rf"redirected {re.escape(FIRST_URL)} to {elsewhere}"):
            issues.ApiRedirects().redirect_request(request, None, 302, "Found", {}, elsewhere)


def limited(remaining, reset):
    headers = Message()
    headers["X-RateLimit-Remaining"] = remaining
    headers["X-RateLimit-Reset"] = reset
    return headers


class TruncatedBody(io.BytesIO):
    def read(self, size=-1):
        raise http.client.IncompleteRead(b"{")


def raising(error):
    def answer(request):
        raise error(request) if callable(error) else error

    return answer


@pytest.mark.parametrize(
    ("error", "token", "message"),
    [
        (
            lambda request: urllib.error.HTTPError(
                request.full_url, 404, "Not Found", Message(), None
            ),
            None,
            "GitHub answered 404 Not Found for .*; set GITHUB_TOKEN",
        ),
        (
            lambda request: urllib.error.HTTPError(
                request.full_url, 404, "Not Found", Message(), None
            ),
            "secret",
            r"GitHub answered 404 Not Found for \S+$",
        ),
        (
            lambda request: urllib.error.HTTPError(
                request.full_url,
                403,
                "rate limit exceeded",
                limited("0", "1797152400"),
                io.BytesIO(b'{"message": "API rate limit exceeded for user ID 1."}'),
            ),
            "secret",
            r"GitHub answered 403 rate limit exceeded for \S+: API rate limit exceeded for "
            r"user ID 1\.; the rate limit resets at 2026-12-13T09:00:00Z$",
        ),
        (
            lambda request: urllib.error.HTTPError(
                request.full_url,
                403,
                "Forbidden",
                limited("12", "1797152400"),
                io.BytesIO(json.dumps({"message": "long " * 60}).encode()),
            ),
            "secret",
            r"GitHub answered 403 Forbidden for \S+$",
        ),
        (
            lambda request: urllib.error.HTTPError(
                request.full_url,
                403,
                "Forbidden",
                Message(),
                io.BytesIO(json.dumps({"message": "Bad\rcredentials\x1b[0m"}).encode()),
            ),
            "secret",
            r"GitHub answered 403 Forbidden for \S+$",
        ),
        (
            lambda request: urllib.error.HTTPError(
                request.full_url, 429, "Too Many Requests", limited("0", "soon"), io.BytesIO(b"<")
            ),
            "secret",
            r"GitHub answered 429 Too Many Requests for \S+$",
        ),
        (
            lambda request: urllib.error.HTTPError(
                request.full_url, 502, "Bad Gateway", Message(), TruncatedBody()
            ),
            "secret",
            r"GitHub answered 502 Bad Gateway for \S+$",
        ),
        (urllib.error.URLError("no route"), None, "cannot be read: no route"),
        (TimeoutError("timed out"), None, "cannot be read: timed out"),
        (http.client.IncompleteRead(b"["), None, r"cannot be read: IncompleteRead\(1 bytes read\)"),
        (http.client.InvalidURL("nonnumeric port"), None, "cannot be read: nonnumeric port"),
    ],
)
def test_a_request_github_refuses_or_that_cannot_be_made_fails(monkeypatch, error, token, message):
    monkeypatch.setattr(urllib.request, "build_opener", lambda *given: Opener(raising(error)))
    with pytest.raises(SyncError, match=message):
        issues.request_page(FIRST_URL, token)


def test_an_issue_is_minted_as_the_target_of_its_key_with_its_state():
    read = read_issues(Document("0123:issues.csv", SNAPSHOT.encode()), CONFIGURATION)
    assert read.synchronized_at == SYNCHRONIZED_AT
    assert read.synchronized_from == BASE
    graph = read.graph
    assert set(graph.subjects(RDF.type, ISSUE.Issue)) == {
        resolve_key(f"issue:{number}", CONFIGURATION, "") for number in (2, 5, 7)
    }
    seven = URIRef(f"{BASE}7")
    assert set(graph.predicate_objects(seven)) == {
        (RDF.type, ISSUE.Issue),
        (ISSUE.key, Literal("7")),
        (ISSUE.number, Literal(7)),
        (ISSUE.state, Literal("closed")),
        (ISSUE.stateReason, Literal("completed")),
        (ISSUE.title, Literal('Hold the "dry" mass, and the wet')),
        (ISSUE.label, Literal("mass")),
        (ISSUE.label, Literal("requirement")),
        (ISSUE.isPullRequest, Literal(False)),
        (ISSUE.closedAt, Literal("2026-12-01T09:00:00Z", datatype=DATE_TIME)),
    }
    two = URIRef(f"{BASE}2")
    assert graph.value(two, ISSUE.closedAt) is None
    assert graph.value(URIRef(f"{BASE}5"), ISSUE.isPullRequest) == Literal(True)
    assert graph.value(URIRef(f"{BASE}5"), ISSUE.stateReason) is None


def test_a_snapshot_is_read_from_a_file_as_from_its_contents(tmp_path):
    path = tmp_path / "issues.csv"
    path.write_bytes(SNAPSHOT.encode("utf-8-sig").replace(b"\n", b"\r\n"))
    from_file = read_issues(path, CONFIGURATION)
    from_document = read_issues(Document("0123:issues.csv", SNAPSHOT.encode()), CONFIGURATION)
    assert from_file.synchronized_at == from_document.synchronized_at
    assert set(from_file.graph) == set(from_document.graph)


def test_a_snapshot_with_no_row_is_one_of_a_repository_with_no_issue():
    read = read_issues(snapshot(), CONFIGURATION)
    assert len(read.graph) == 0
    assert read.synchronized_at == SYNCHRONIZED_AT
    assert issues.render_snapshot((), SYNCHRONIZED_AT, BASE).encode() == snapshot().data


def test_a_label_that_holds_the_separator_or_a_quote_is_read_as_it_was_synchronized():
    names = ["a;b", 'say "when"', "plain", "status: blocked"]
    page = Page(json.dumps([recorded(1, labels=[{"name": name} for name in names])]).encode(), None)
    found = issues.read_issues(BASE, None, lambda url, token: page)
    rendered = issues.render_snapshot(found, SYNCHRONIZED_AT, BASE)
    assert rendered.splitlines()[3] == (
        '1,open,,Issue 1,"""a;b"";plain;""say """"when"""""";status: blocked",false,'
    )
    graph = read_issues(Document("0123:issues.csv", rendered.encode()), CONFIGURATION).graph
    assert set(graph.objects(URIRef(f"{BASE}1"), ISSUE.label)) == set(map(Literal, names))


NUMBER_HEADER = "number,state,state_reason,title,labels,pull_request,closed_at"


def test_a_number_with_leading_zeros_names_the_issue_its_key_names():
    graph = read_issues(snapshot("007,open,,Seven,,false,", header=NUMBER_HEADER), CONFIGURATION)
    assert set(graph.graph.subjects(RDF.type, ISSUE.Issue)) == {URIRef(f"{BASE}7")}
    assert graph.graph.value(URIRef(f"{BASE}7"), ISSUE.key) == Literal("7")


def n_triples(graph):
    return set(graph.serialize(format="nt").splitlines()) - {""}


def corpus_source(configuration, adapter, kind=None):
    (source,) = [
        source
        for source in configuration.sources
        if source.adapter == adapter and kind in (None, source.kind)
    ]
    return ROOT / source.path


@needs_checkout
def test_a_snapshot_written_before_the_key_column_gives_its_triples_and_each_issues_key(
    corpus_configuration,
):
    path = corpus_source(corpus_configuration, "issues", "issue")
    assert path.read_text(encoding="utf-8").splitlines()[2].startswith("number,")
    graph = read_issues(path, corpus_configuration).graph
    before = (Path(__file__).parent / "data" / "corpus-issues-0.15.1.nt").read_text("utf-8")
    keys = Graph()
    for issue, number in graph.subject_objects(ISSUE.number):
        keys.add((issue, ISSUE.key, Literal(str(number))))
    assert len(keys) == len(set(graph.subjects(RDF.type, ISSUE.Issue))) == 5
    assert n_triples(graph) == set(before.splitlines()) | n_triples(keys)
    numbered = read_issues(Document("0123:issues.csv", NUMBERED_SNAPSHOT.encode()), CONFIGURATION)
    keyed = read_issues(Document("0123:issues.csv", SNAPSHOT.encode()), CONFIGURATION)
    assert n_triples(numbered.graph) == n_triples(keyed.graph)


def test_a_header_that_names_number_reads_its_keys_from_number_beside_a_key_column():
    both = snapshot("7,open,,Seven,,false,,PROJ-7", header=f"{NUMBER_HEADER},key")
    graph = read_issues(both, CONFIGURATION).graph
    assert set(graph.subject_objects(ISSUE.key)) == {(URIRef(f"{BASE}7"), Literal("7"))}


def test_a_key_that_is_not_a_number_resolves_under_the_key_kind_its_source_names():
    rows = (
        "PROJ-123,open,,Size the pump,,false,",
        "PROJ 7/a,closed,,,,false,",
        "0012,open,,,,false,",
    )
    read = read_issues(snapshot(*rows, second=f"# synchronized-from: {TICKET}"), TICKETS, "ticket")
    graph = read.graph
    project = URIRef(f"{TICKET}PROJ-123")
    assert project == resolve_key("ticket:PROJ-123", TICKETS, "")
    assert set(graph.predicate_objects(project)) == {
        (RDF.type, ISSUE.Issue),
        (ISSUE.key, Literal("PROJ-123")),
        (ISSUE.state, Literal("open")),
        (ISSUE.title, Literal("Size the pump")),
        (ISSUE.isPullRequest, Literal(False)),
    }
    escaped = URIRef(f"{TICKET}PROJ%207%2Fa")
    assert graph.value(escaped, ISSUE.key) == Literal("PROJ 7/a")
    assert graph.value(escaped, ISSUE.title) == Literal("")
    assert graph.value(escaped, ISSUE.number) is None
    padded = URIRef(f"{TICKET}0012")
    assert (graph.value(padded, ISSUE.key), graph.value(padded, ISSUE.number)) == (
        Literal("0012"),
        Literal(12),
    )
    assert read.synchronized_from == TICKET


def test_a_snapshot_is_read_under_the_base_of_its_key_kind():
    message = (
        rf"^0123:issues\.csv:2 holds the issues of {re.escape(BASE)}, and "
        rf'key-kind\."ticket"\.base is {re.escape(TICKET)}'
    )
    with pytest.raises(AdapterError, match=message):
        read_issues(Document("0123:issues.csv", SNAPSHOT.encode()), TICKETS, "ticket")
    with pytest.raises(ConfigurationError, match=r'key-kind\."bug"\.base is not set'):
        read_issues(Document("0123:issues.csv", SNAPSHOT.encode()), TICKETS, "bug")


@pytest.mark.parametrize(
    ("given", "message"),
    [
        (snapshot(first="number,state"), r"^0123:issues\.csv:1 is not '# synchronized-at: '"),
        (snapshot(first="# synchronized-at: yesterday"), r"issues\.csv:1 is not"),
        (snapshot(first="# synchronized-at: 2026-12-13T08:30:00+01:00"), r"issues\.csv:1 is not"),
        (snapshot(first="# synchronized-at: 2026-02-30T08:30:00Z"), r"issues\.csv:1 is not"),
        (snapshot(first="# synchronized-at: 2026-12-13T08:30:60Z"), r"issues\.csv:1 is not"),
        (Document("0123:issues.csv", b"\xff\n"), r"issues\.csv is not UTF-8"),
        (
            snapshot(second="number,state"),
            r"^0123:issues\.csv:2 is not '# synchronized-from: ' .*; "
            r"weft sync issues writes the line$",
        ),
        (snapshot(second="# synchronized-from: "), r"issues\.csv:2 is not"),
        (snapshot(header="number"), "the header has no column state"),
        (snapshot(header="title,state"), "the header has no column key, state_reason"),
        (snapshot("x1,open,,T,,false,", header=NUMBER_HEADER), r"csv:4 has the number 'x1'"),
        (snapshot(",open,,T,,false,"), r"^0123:issues\.csv:4 has an empty key$"),
        (snapshot('"  ",open,,T,,false,'), r"^0123:issues\.csv:4 has an empty key$"),
        (
            snapshot("PROJ-1,open,,T,,false,", " PROJ-1 ,open,,T,,false,"),
            r"issues\.csv:5 repeats the record https://github\.com/example/pump/issues/PROJ-1$",
        ),
        (snapshot("1,merged,,T,,false,"), r"issues\.csv:4 has the state 'merged'"),
        (snapshot("1,open,,T,,no,"), r"issues\.csv:4 has the pull_request 'no'"),
        (snapshot("1,closed,,T,,false,today"), r"issues\.csv:4 has the closed_at 'today'"),
        (
            snapshot("1,closed,,T,,false,2026-02-30T13:27:48Z"),
            r"issues\.csv:4 has the closed_at '2026-02-30T13:27:48Z'",
        ),
        (
            snapshot("1,open,,T,,false,", "01,open,,T,,false,", header=NUMBER_HEADER),
            r"issues\.csv:5 repeats the record https://github\.com/example/pump/issues/1$",
        ),
    ],
)
def test_a_malformed_snapshot_fails_naming_the_file_and_the_line(given, message):
    with pytest.raises(AdapterError, match=message):
        read_issues(given, CONFIGURATION)


def test_an_issue_kind_without_a_base_names_the_setting():
    with pytest.raises(ConfigurationError, match=r'key-kind\."issue"\.base is not set'):
        read_issues(snapshot("1,open,,T,,false,"), Configuration("https://example.org/p/"))


def repository_with(tmp_path, tables, repository=REPOSITORY, base=BASE):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    top = tmp_path / "checkout"
    project = top / "model"
    project.mkdir(parents=True)
    git(top, "init", "-q")
    (project / CONFIGURATION_FILE).write_text(
        f'[project]\nbase = "https://example.org/pump/"\nrepository = "{repository}"\n\n'
        f'[key-kind.issue]\nbase = "{base}"\n\n[branch.main]\ncurrent = true\n{tables}',
        encoding="utf-8",
    )
    return top, project


def sync_arguments(project):
    return ["sync", "issues", "--configuration", str(project / CONFIGURATION_FILE)]


ISSUE_TABLES = """
[source.issues-main]
adapter = "issues"
path = "data/issues.csv"
ref = "main"

[branch.feature]

[branch.fixed]

[source.issues-feature]
adapter = "issues"
path = "data/issues.csv"
ref = "refs/heads/feature"

[source.issues-fixed]
adapter = "issues"
path = "data/fixed.csv"
ref = "fixed"
at = "0123456789abcdef0123456789abcdef01234567"
"""


def test_weft_sync_issues_writes_the_snapshot_the_configuration_names(
    tmp_path, monkeypatch, capsys
):
    top, project = repository_with(tmp_path, ISSUE_TABLES)
    requests: list[tuple[str, str | None]] = []
    monkeypatch.setattr(issues, "request_page", responses(PAGES, requests))
    monkeypatch.setenv("GITHUB_TOKEN", "")
    monkeypatch.setenv("GH_TOKEN", "from-gh")
    assert main(sync_arguments(project)) == 0
    assert requests == [(FIRST_URL, "from-gh"), (SECOND_URL, "from-gh")]
    written = (top / "data" / "issues.csv").read_bytes().decode()
    time = written.splitlines()[0].removeprefix("# synchronized-at: ")
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", time)
    assert written == SNAPSHOT.replace(SYNCHRONIZED_AT, time)
    assert written.splitlines()[1] == f"# synchronized-from: {BASE}"
    assert not (top / "data" / "fixed.csv").exists()
    assert capsys.readouterr().out == (
        f"Wrote the state of 3 issues of {REPOSITORY} at {time} to data/issues.csv\n"
    )
    read = read_issues(top / "data" / "issues.csv", read_configuration(project / "weft.toml"))
    assert (read.synchronized_at, read.synchronized_from) == (time, BASE)
    assert len(set(read.graph.subjects(RDF.type, ISSUE.Issue))) == 3


def test_the_help_of_weft_sync_states_which_tables_it_leaves(capsys):
    with pytest.raises(SystemExit) as exited:
        main(["sync", "--help"])
    assert exited.value.code == 0
    described = " ".join(capsys.readouterr().out.split())
    assert 'whose kind is "issue", as it is when the table states no kind,' in described
    assert "A table of another kind is left as it is." in described


def test_weft_sync_issues_finds_the_configuration_above_the_working_directory(
    tmp_path, monkeypatch, capsys
):
    top, project = repository_with(tmp_path, ISSUE_TABLES)
    (project / "parts").mkdir()
    monkeypatch.chdir(project / "parts")
    monkeypatch.setattr(issues, "request_page", responses(PAGES, []))
    assert main(["sync", "issues"]) == 0, capsys.readouterr().err
    written = (top / "data" / "issues.csv").read_text(encoding="utf-8")
    assert written.splitlines()[1] == f"# synchronized-from: {BASE}"
    assert capsys.readouterr().out.endswith(" to data/issues.csv\n")
    monkeypatch.chdir(top)
    assert main(["sync", "issues"]) == 1
    assert "run weft init to write one, or give --configuration" in capsys.readouterr().err


def test_a_snapshot_that_cannot_be_written_whole_keeps_its_earlier_content(
    tmp_path, monkeypatch, capsys
):
    top, project = repository_with(tmp_path, ISSUE_TABLES)
    target = top / "data" / "issues.csv"
    target.parent.mkdir()
    target.write_text("earlier", encoding="utf-8")
    monkeypatch.setattr(issues, "request_page", responses(PAGES, []))
    write_text = Path.write_text

    def interrupted(path, text, **keywords):
        write_text(path, text[:20], **keywords)
        raise OSError("No space left on device")

    monkeypatch.setattr(Path, "write_text", interrupted)
    assert main(sync_arguments(project)) == 1
    assert "No space left on device" in capsys.readouterr().err
    assert [path.name for path in target.parent.iterdir()] == ["issues.csv"]
    assert target.read_text(encoding="utf-8") == "earlier"


@pytest.mark.skipif(
    sys.platform == "win32", reason="st_ino is not a stable file identity on Windows"
)
def test_a_snapshot_is_replaced_and_its_file_is_never_written_in_place(
    tmp_path, monkeypatch, capsys
):
    top, project = repository_with(tmp_path, ISSUE_TABLES)
    target = top / "data" / "issues.csv"
    target.parent.mkdir()
    target.write_text("earlier", encoding="utf-8")
    earlier = target.stat().st_ino
    monkeypatch.setattr(issues, "request_page", responses(PAGES, []))
    assert main(sync_arguments(project)) == 0, capsys.readouterr().err
    assert target.stat().st_ino != earlier
    assert target.read_text(encoding="utf-8").splitlines()[1] == f"# synchronized-from: {BASE}"
    assert [path.name for path in target.parent.iterdir()] == ["issues.csv"]


def test_weft_sync_issues_refuses_two_snapshots_of_one_ref_before_any_request(
    tmp_path, monkeypatch, capsys
):
    tables = (
        '\n[source.issues-main]\nadapter = "issues"\npath = "data/issues.csv"\nref = "main"\n'
        '\n[source.issues-older]\nadapter = "issues"\npath = "data/older.csv"\n'
        'ref = "refs/heads/main"\n'
    )
    top, project = repository_with(tmp_path, tables)
    requests: list[tuple[str, str | None]] = []
    monkeypatch.setattr(issues, "request_page", responses(PAGES, requests))
    assert main(sync_arguments(project)) == 1
    assert capsys.readouterr().err == (
        "weft: the sources 'issues-main' and 'issues-older' are issue snapshots paired with "
        "refs/heads/main whose key kinds 'issue' and 'issue' resolve to one base, "
        f"{BASE}; a ref pairs with one issue snapshot of each base, so that a report shows "
        "one state of an issue\n"
    )
    assert requests == []
    assert not (top / "data").exists()


def test_weft_sync_issues_fails_without_a_snapshot_to_write_or_an_issue_base_on_github(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(issues, "request_page", responses({}, []))
    top, project = repository_with(tmp_path, "")
    assert main(sync_arguments(project)) == 1
    assert (
        'names no snapshot to write: no [source.<name>] table has adapter = "issues", the key '
        'kind "issue", and no "at"'
    ) in capsys.readouterr().err
    gitlab = "https://gitlab.example.org/pump/skid/-/issues/"
    _, project = repository_with(tmp_path / "gitlab", ISSUE_TABLES, base=gitlab)
    assert main(sync_arguments(project)) == 1
    assert capsys.readouterr().err == (
        "weft: weft sync issues reads only GitHub's REST API, for the repository whose issues "
        f'key-kind."issue".base names, and that base is {gitlab}, not '
        "https://github.com/{owner}/{name}/issues/\n"
    )


TICKET_TABLES = f"""
[key-kind.ticket]
base = "{TICKET}"

[source.tickets-main]
adapter = "issues"
path = "data/tickets.csv"
ref = "main"
kind = "ticket"
"""


def test_weft_sync_issues_writes_only_the_snapshots_of_the_issue_key_kind(
    tmp_path, monkeypatch, capsys
):
    top, project = repository_with(tmp_path, ISSUE_TABLES + TICKET_TABLES)
    requests: list[tuple[str, str | None]] = []
    monkeypatch.setattr(issues, "request_page", responses(PAGES, requests))
    assert main(sync_arguments(project)) == 0, capsys.readouterr().err
    assert [url for url, _ in requests] == [FIRST_URL, SECOND_URL]
    assert capsys.readouterr().out.endswith(" to data/issues.csv\n")
    assert (top / "data" / "issues.csv").read_text(encoding="utf-8").splitlines()[2] == (
        "key,state,state_reason,title,labels,pull_request,closed_at"
    )
    assert not (top / "data" / "tickets.csv").exists()
    _, alone = repository_with(tmp_path / "alone", TICKET_TABLES)
    assert main(sync_arguments(alone)) == 1
    assert 'the key kind "issue", and no "at"' in capsys.readouterr().err
    assert len(requests) == 2


def test_weft_sync_issues_reads_the_repository_whose_issues_the_issue_base_names(
    tmp_path, monkeypatch, capsys
):
    top, project = repository_with(tmp_path, ISSUE_TABLES, "https://github.com/example/skid")
    requests: list[tuple[str, str | None]] = []
    monkeypatch.setattr(issues, "request_page", responses(PAGES, requests))
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert main(sync_arguments(project)) == 0
    assert requests == [(FIRST_URL, None), (SECOND_URL, None)]
    written = (top / "data" / "issues.csv").read_text(encoding="utf-8")
    assert written.splitlines()[1] == f"# synchronized-from: {BASE}"
    assert f"Wrote the state of 3 issues of {REPOSITORY} at " in capsys.readouterr().out


def test_a_snapshot_is_refused_under_the_base_of_another_issue_system():
    skid = "https://github.com/example/skid/issues/"
    configuration = Configuration("https://example.org/pump/", {}, {"issue": skid})
    message = (
        rf"^0123:issues\.csv:2 holds the issues of {re.escape(BASE)}, and "
        rf'key-kind\."issue"\.base is {re.escape(skid)}'
    )
    with pytest.raises(AdapterError, match=message):
        read_issues(Document("0123:issues.csv", SNAPSHOT.encode()), configuration)


@needs_checkout
def test_the_repositorys_models_name_a_source_of_every_adapter():
    named = {
        source.adapter
        for path in (ROOT / FPRIME_CONFIGURATION, CORPUS / CONFIGURATION_FILE)
        for source in read_configuration(path).sources
    }
    assert named == set(ADAPTERS)


@needs_checkout
def test_the_corpus_snapshots_hold_the_issues_the_model_tracks_and_use_every_issue_term(
    corpus_graph, corpus_configuration
):
    graph = Graph()
    for source in corpus_configuration.sources:
        if source.adapter == "issues":
            graph += read_issues(ROOT / source.path, corpus_configuration, source.kind).graph
    assert {source.kind for source in corpus_configuration.sources} >= {"issue", "ticket"}
    tracked = set(corpus_graph.objects(None, TRACKED_BY))
    assert tracked and tracked <= set(graph.subjects(RDF.type, ISSUE.Issue))
    keys = {str(key) for key in graph.objects(None, ISSUE.key)}
    assert {"21", "PROJ-7"} <= keys
    ticket = resolve_key("ticket:PROJ-7", corpus_configuration, "")
    assert ticket in tracked
    assert graph.value(ticket, ISSUE.number) is None
    assert Literal("") in set(graph.objects(None, ISSUE.title))
    declared = adapter_vocabulary(ISSUE)
    properties = set(declared.subjects(RDF.type, OWL.DatatypeProperty))
    assert not set(declared.subjects(RDF.type, OWL.ObjectProperty))
    used = {value if predicate == RDF.type else predicate for _, predicate, value in graph}
    assert used == properties | set(declared.subjects(RDF.type, OWL.Class))
    for _, predicate, value in graph:
        if predicate in properties:
            assert isinstance(value, Literal), (predicate, value)
            assert (value.datatype or STRING) == declared.value(predicate, RDFS.range)
    assert {str(state) for state in graph.objects(None, ISSUE.state)} == {"open", "closed"}
    assert {bool(value) for value in graph.objects(None, ISSUE.isPullRequest)} == {True, False}


@needs_checkout
def test_the_corpus_inventory_tags_each_test_with_a_requirement_of_the_model(
    corpus_graph, corpus_configuration
):
    path = corpus_source(corpus_configuration, "test-inventory")
    read = read_test_inventory(path, corpus_graph, corpus_configuration)
    assert read.unresolved == []
    tagged = {
        str(read.graph.value(test, TEST.name)): {
            str(corpus_graph.value(requirement, TOOLKIT_PROPERTY.declaredShortName))
            for requirement in read.graph.objects(test, TEST.taggedWith)
        }
        for test in read.graph.subjects(RDF.type, TEST.Test)
    }
    assert tagged == {
        "pump.test_mass.test_dry_mass": {"SYS-001"},
        "pump.test_mass.test_wet_mass": {"SYS-001"},
        "skid.test_transfer.test_the_pump_starts": set(),
        "skid.test_transfer.test_transfer_rate": {"SYS-003", "SYS-004"},
    }


@needs_checkout
def test_the_corpus_source_holons_load_and_a_report_shows_the_tracked_issues_state(
    library, tmp_path
):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    inside = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--verify", "-q", "HEAD^{commit}"],
        capture_output=True,
        check=False,
    )
    if inside.returncode:
        pytest.skip(f"{ROOT} is not a git checkout with a commit")
    top = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", "--no-checkout", "--shared", str(ROOT), str(top)],
        capture_output=True,
        check=True,
    )
    git(top, "update-ref", "refs/heads/main", git(ROOT, "rev-parse", "HEAD"))
    path = top / CORPUS.relative_to(ROOT) / CONFIGURATION_FILE
    path.parent.mkdir(parents=True)
    path.write_bytes(git(ROOT, "show", f"HEAD:{path.relative_to(top).as_posix()}").encode())
    git(top, "add", path.relative_to(top).as_posix())
    configuration = read_configuration(path, profile.CONFIGURATION)
    patterns = [f"{CORPUS.relative_to(ROOT).as_posix()}/*.sysml"]
    versions = derive_versions(
        top, configuration, path, patterns, library, [profile.source()], [profile.CONFIGURATION]
    )
    dataset = build_holons(
        configuration,
        versions,
        read_sources(top, configuration, versions),
        left_out=["issue-status"],
    )
    base = configuration.project_base()
    holon = URIRef(source_holon(base, "issues-main"))
    info = dataset.get_holon(str(holon))
    assert info is not None
    context = Graph()
    for graph in info.context_graphs:
        context += dataset.backend.get_graph(graph)
    assert set(context.predicates(holon)) == {MODEL.synchronizedAt, MODEL.synchronizedFrom}
    assert context.value(holon, MODEL.synchronizedFrom) == URIRef(configuration.key_base("issue"))
    synchronized = context.value(holon, MODEL.synchronizedAt)
    assert isinstance(synchronized, Literal)
    assert synchronized.datatype == DATE_TIME
    interior = Graph()
    for graph in info.interior_graphs:
        interior += dataset.backend.get_graph(graph)
    (snapshot,) = [source.path for source in configuration.sources if source.kind == "issue"]
    rows = list(csv.DictReader(git(top, "show", f"HEAD:{snapshot}").splitlines()[2:]))
    assert rows
    assert set(interior.subjects(RDF.type, ISSUE.Issue)) == {
        URIRef(resolve_key(f"issue:{row['number']}", configuration, "")) for row in rows
    }
    for record in rows:
        issue = URIRef(resolve_key(f"issue:{record['number']}", configuration, ""))
        assert interior.value(issue, ISSUE.state) == Literal(record["state"])
        reason = interior.value(issue, ISSUE.stateReason)
        assert reason == (Literal(record["state_reason"]) if record["state_reason"] else None)
    lines = render_report(report(dataset, base, configuration.current_ref())).splitlines()
    time = synchronized.toPython().strftime("%Y-%m-%dT%H:%M:%SZ")
    assert f"Issue state as synchronized at {time} (source holon issues-main)." in lines
    assert "Issue state as synchronized at 2026-12-20T09:00:00Z (source holon tickets-main)." in (
        lines
    )
    (row,) = [line for line in lines if line.startswith("| SYS-001 |")]
    assert f"{configuration.key_base('issue')}21 (trackedBy, closed: completed)" in row
    (row,) = [line for line in lines if line.startswith("| SYS-002 |")]
    assert f"{configuration.key_base('ticket')}PROJ-7 (trackedBy, open)" in row
