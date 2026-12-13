"""Synchronize a snapshot of a project's issues from GitHub (R5.4, OQ13).

``weft sync issues`` makes network requests. It reads the state of every issue
and pull request of the repository whose issues the ``issue`` key-kind base
names from GitHub's REST API and writes it as a snapshot file, which the issue
adapter (``weft.adapters.read_issues``) reads from git. Validation and reports
read the snapshot, never call this module, and make no network request.
"""

from __future__ import annotations

import csv
import http.client
import io
import json
import re
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, NamedTuple

from weft.adapters import (
    ISSUE_COLUMNS,
    ISSUE_STATES,
    SYNCHRONIZED_AT,
    SYNCHRONIZED_FROM,
    TAG_SEPARATOR,
    UTC_TIME_FORMAT,
    utc_time,
)

ISSUE_BASE = re.compile(
    r"(https://github\.com/([A-Za-z0-9_-]+/(?!\.{1,2}/)(?![^/]*(?i:\.git)/)[A-Za-z0-9._-]+))/issues/"
)
"""The base of the issue IRIs of a repository on github.com, the repository's URL, and
its ``{owner}/{name}``. A name is not ``.`` or ``..`` and does not end with ``.git`` in any
letter case."""

API = "https://api.github.com/"
"""The base of GitHub's REST API, under which every request of a synchronization is made."""

PAGE_SIZE = 100
TIMEOUT_SECONDS = 30
"""How long one request waits for GitHub before it fails."""
MESSAGE_LENGTH = 200
"""The most characters of GitHub's message that an error repeats."""
EPOCH_DIGITS = 11
"""The most digits of a rate limit reset time, in seconds since the epoch, that an error reads."""
NEXT_PAGE = re.compile(r'<([^<>]+)>\s*;[^,]*\brel="next"')
TOKEN_VARIABLES = ("GITHUB_TOKEN", "GH_TOKEN")
"""The environment variables that hold a GitHub token, in order of preference."""


class SyncError(ValueError):
    """An issue system cannot be read, or does not answer as its API states."""


class Page(NamedTuple):
    """One response of GitHub's REST API."""

    body: bytes
    """The response's body."""
    link: str | None
    """The response's ``Link`` header, or ``None`` when it has none."""


class Issue(NamedTuple):
    """The state of one issue or pull request, one row of a snapshot."""

    number: int
    state: str
    """``"open"`` or ``"closed"``."""
    state_reason: str
    """The reason GitHub gives for the state, or ``""`` when it gives none."""
    title: str
    labels: tuple[str, ...]
    """The names of the issue's labels, sorted."""
    pull_request: bool
    closed_at: str
    """The time the issue was closed, as ``weft.adapters.utc_time`` reads it, or ``""``."""


Fetch = Callable[[str, str | None], Page]
"""A function that requests one URL of GitHub's REST API with an optional token."""


def repository(issue_base: str) -> tuple[str, str]:
    """Return the repository on github.com whose issues ``issue_base`` names.

    Returns:
        The repository's URL, ``https://github.com/{owner}/{name}``, and its
        ``{owner}/{name}``.

    Raises:
        SyncError: ``issue_base`` is not
            ``https://github.com/{owner}/{name}/issues/``.
    """
    named = ISSUE_BASE.fullmatch(issue_base)
    if named is None:
        raise SyncError(
            "weft sync issues reads only GitHub's REST API, for the repository whose issues "
            'key-kind."issue".base names, and that base is '
            f"{issue_base}, not https://github.com/{{owner}}/{{name}}/issues/"
        )
    return named[1], named[2]


class ApiRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect to a URL under :data:`API` and refuses any other."""

    def redirect_request(
        self, req: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> urllib.request.Request | None:
        """Return the request ``urllib`` makes of ``newurl``.

        Raises:
            SyncError: ``newurl`` is not under :data:`API`.
        """
        if not newurl.startswith(API):
            raise SyncError(
                f"GitHub redirected {req.full_url} to {newurl}, which is not under {API}"
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def snapshot_time(moment: datetime) -> str:
    """Return ``moment`` in UTC to the second, as ``weft.adapters.utc_time`` reads it."""
    return moment.astimezone(UTC).strftime(UTC_TIME_FORMAT)


def refusal(error: urllib.error.HTTPError) -> str:
    """Return what GitHub says of a request it refused, to follow the status in an error.

    The text holds the ``message`` of the response's JSON body when it is at
    most :data:`MESSAGE_LENGTH` characters and holds no control character, and the
    time the rate limit resets when the response says that no request remains.
    """
    try:
        answer = json.loads(error.read())
    except (ValueError, OSError, http.client.HTTPException):
        answer = None
    message = answer.get("message") if isinstance(answer, dict) else None
    stated = ""
    if isinstance(message, str) and message.strip():
        text = message.strip()
        if len(text) <= MESSAGE_LENGTH and not any(unicodedata.category(c) == "Cc" for c in text):
            stated = f": {text}"
    reset = error.headers.get("X-RateLimit-Reset") or ""
    exhausted = error.headers.get("X-RateLimit-Remaining") == "0"
    if exhausted and reset.isascii() and reset.isdigit() and len(reset) <= EPOCH_DIGITS:
        moment = datetime.fromtimestamp(int(reset), UTC)
        stated += f"; the rate limit resets at {snapshot_time(moment)}"
    return stated


def request_page(url: str, token: str | None) -> Page:
    """Request ``url`` from GitHub's REST API.

    The request goes through the proxy the environment names and is verified
    against the system's certificate authorities, as ``urllib`` does by default.

    Raises:
        SyncError: The request fails or gets no answer within
            :data:`TIMEOUT_SECONDS`, the response's status is not 200, or the
            response redirects to a URL outside GitHub's REST API.
    """
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "weft-sync-issues",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    opener = urllib.request.build_opener(ApiRedirects)
    try:
        with opener.open(
            urllib.request.Request(url, headers=headers), timeout=TIMEOUT_SECONDS
        ) as response:
            return Page(response.read(), response.headers.get("Link"))
    except urllib.error.HTTPError as error:
        hint = (
            f"; set {TOKEN_VARIABLES[0]} to read a private repository or to raise the rate limit"
            if not token
            else ""
        )
        raise SyncError(
            f"GitHub answered {error.code} {error.reason} for {url}{refusal(error)}{hint}"
        ) from error
    except (urllib.error.URLError, OSError, http.client.HTTPException) as error:
        raise SyncError(f"{url} cannot be read: {getattr(error, 'reason', error)}") from error


def issue(record: Any, url: str) -> Issue:
    """Return the state one object of GitHub's issue list gives.

    Raises:
        SyncError: The object lacks a field a snapshot holds or gives it
            another type.
    """
    if not isinstance(record, dict):
        raise SyncError(f"{url} holds {record!r} in place of an issue")
    number, state, title = record.get("number"), record.get("state"), record.get("title")
    reason, closed_at = record.get("state_reason") or "", record.get("closed_at") or ""
    labels = record.get("labels")
    names: list[Any] = [
        label.get("name") if isinstance(label, dict) else label for label in labels or []
    ]
    if not (
        isinstance(number, int)
        and not isinstance(number, bool)
        and state in ISSUE_STATES
        and isinstance(labels, list)
        and all(isinstance(text, str) for text in (title, reason, closed_at, *names))
        and (not closed_at or utc_time(closed_at) is not None)
    ):
        raise SyncError(f"{url} holds an issue that is not as GitHub's REST API states: {record}")
    return Issue(
        number,
        state,
        reason,
        str(title),
        tuple(sorted(map(str, names))),
        record.get("pull_request") is not None,
        closed_at,
    )


def read_issues(
    issue_base: str, token: str | None = None, fetch: Fetch | None = None
) -> tuple[Issue, ...]:
    """Return the state of every issue and pull request of a repository on github.com.

    Args:
        issue_base: The base of the repository's issue IRIs,
            ``https://github.com/{owner}/{name}/issues/``.
        token: A GitHub token, or ``None`` to make the requests without one.
        fetch: The function that makes each request; :func:`request_page` by default.

    Returns:
        The issues, by number.

    Raises:
        SyncError: ``issue_base`` names no repository on github.com, a request fails, a
            response is not a JSON list of issues, or a response names a next
            page outside GitHub's REST API or one already read.
    """
    _, path = repository(issue_base)
    url: str | None = f"{API}repos/{path}/issues?state=all&per_page={PAGE_SIZE}"
    found: dict[int, Issue] = {}
    requested: set[str] = set()
    while url is not None:
        requested.add(url)
        page = (fetch or request_page)(url, token)
        try:
            records = json.loads(page.body)
        except ValueError as error:
            raise SyncError(f"{url} did not answer with JSON: {error}") from error
        if not isinstance(records, list):
            raise SyncError(f"{url} did not answer with a list of issues")
        for record in records:
            read = issue(record, url)
            found[read.number] = read
        following = NEXT_PAGE.search(page.link or "")
        url = None if following is None else following[1]
        if url is not None and not url.startswith(API):
            raise SyncError(f"GitHub named the next page {url}, which is not under {API}")
        if url in requested:
            raise SyncError(f"GitHub named the next page {url}, which was already read")
    return tuple(found[number] for number in sorted(found))


def labels_cell(names: Sequence[str]) -> str:
    """Return the ``labels`` cell ``weft.adapters.labels`` reads ``names`` from."""
    cell = io.StringIO(newline="")
    csv.writer(cell, delimiter=TAG_SEPARATOR, lineterminator="").writerow(names)
    return cell.getvalue()


def render_snapshot(issues: Sequence[Issue], synchronized_at: str, issue_base: str) -> str:
    """Return the snapshot ``weft.adapters.read_issues`` reads.

    The first line holds ``synchronized_at`` and the second ``issue_base``, the
    base of the issues' IRIs. The table that follows has the
    columns of ``weft.adapters.ISSUE_COLUMNS`` and one row per issue, by
    number. Each line ends with a line feed.
    """
    text = io.StringIO(newline="")
    text.write(f"{SYNCHRONIZED_AT}{synchronized_at}\n{SYNCHRONIZED_FROM}{issue_base}\n")
    table = csv.writer(text, lineterminator="\n")
    table.writerow(ISSUE_COLUMNS)
    for read in sorted(issues):
        table.writerow(
            [
                read.number,
                read.state,
                read.state_reason,
                read.title,
                labels_cell(read.labels),
                "true" if read.pull_request else "false",
                read.closed_at,
            ]
        )
    return text.getvalue()


def token(environment: Mapping[str, str]) -> str | None:
    """Return the GitHub token ``environment`` holds, or ``None`` when it holds none."""
    for variable in TOKEN_VARIABLES:
        if environment.get(variable):
            return environment[variable]
    return None
