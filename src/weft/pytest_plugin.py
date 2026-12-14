"""A pytest plugin that writes the test inventory of a collected suite (R5.2).

``--weft-inventory=PATH`` writes one row per collected test in the format
``weft.adapters.read_test_inventory`` reads: the columns ``test``, ``file``,
and ``requirements``. A test's identifier is the one pytest's JUnit XML gives
it, ``{classname}.{name}``, so the inventory and ``weft.adapters.read_test_results``
mint one IRI for a test. Its requirements are the arguments of its
``requirement`` markers::

    @pytest.mark.requirement("R7.1", "R7.2")
    def test_dry_mass(): ...

The inventory is written when collection finishes, so ``--collect-only``
writes it without running a test. Without the option the plugin registers the
marker and does nothing else. The module imports nothing of Weft, the SysML
library, or the bindings.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest

OPTION = "--weft-inventory"
MARKER = "requirement"
COLLECTED = pytest.StashKey[bool]()
"""Whether pytest collected every argument of the session without stopping."""
COLUMNS = ("test", "file", "requirements")
SEPARATOR = ";"
PYTHON_SUFFIX = re.compile(r"\.py$")


def junit_identifier(nodeid: str, prefix: str | None = None) -> str:
    """Return ``{classname}.{name}`` as pytest's JUnit XML reports the test ``nodeid``.

    Args:
        nodeid: The test's node ID, such as ``pump/test_mass.py::TestDry::test_mass[kg]``.
        prefix: The value of pytest's ``--junit-prefix``, which the report
            puts before the class name.
    """
    path, bracket, parameters = nodeid.partition("[")
    names = path.split("::")
    names[0] = PYTHON_SUFFIX.sub("", names[0].replace("/", "."))
    names[-1] += bracket + parameters
    return ".".join([*([prefix] if prefix else []), *names])


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add ``--weft-inventory``."""
    parser.getgroup("weft").addoption(
        OPTION,
        metavar="PATH",
        help="write the collected tests and their requirement markers as a Weft test inventory",
    )


def pytest_configure(config: pytest.Config) -> None:
    """Register the ``requirement`` marker."""
    config.addinivalue_line(
        "markers",
        f"{MARKER}(identifier, ...): the requirements the test validates, by declared short "
        f"name; {OPTION} writes them to the test inventory",
    )


def pytest_sessionstart(session: pytest.Session) -> None:
    """Refuse ``--weft-inventory`` in a run pytest-xdist distributes.

    Raises:
        pytest.UsageError: The option is given and pytest-xdist distributes
            the run, so the session that would write the inventory collects no test.
    """
    config = session.config
    if config.getoption("weft_inventory") and config.pluginmanager.hasplugin("dsession"):
        raise pytest.UsageError(
            f"{OPTION} needs a run pytest-xdist does not distribute; add --collect-only or -n 0"
        )


def pytest_collection_modifyitems(config: pytest.Config) -> None:
    """Record that the session's collection was not stopped."""
    config.stash[COLLECTED] = True


def pytest_collection_finish(session: pytest.Session) -> None:
    """Write the inventory of the collected tests, by identifier.

    Nothing is written when a file failed to collect or pytest stopped the
    collection, as it does for an argument that names no file. A
    ``requirement`` marker takes its identifiers as positional arguments, and
    one with a keyword argument is a usage error as well.

    Raises:
        pytest.UsageError: A ``requirement`` marker has an argument that is
            not a string, or one that holds ``;``, which separates the
            identifiers of a row.
    """
    target = session.config.getoption("weft_inventory")
    if not target or hasattr(session.config, "workerinput"):
        return
    if session.testsfailed or not session.config.stash.get(COLLECTED, False):
        return
    prefix = session.config.getoption("junitprefix", None)
    tests: dict[str, tuple[str, set[str]]] = {}
    for item in session.items:
        keywords = sorted(key for marker in item.iter_markers(MARKER) for key in marker.kwargs)
        if keywords:
            raise pytest.UsageError(
                f"{item.nodeid}: the {MARKER} marker takes identifiers as positional "
                f"arguments, not the keyword {keywords}"
            )
        identifiers = {argument for marker in item.iter_markers(MARKER) for argument in marker.args}
        for identifier in identifiers:
            if not isinstance(identifier, str) or SEPARATOR in identifier:
                raise pytest.UsageError(
                    f"{item.nodeid}: the {MARKER} marker names {identifier!r}, which is not a "
                    f"string without {SEPARATOR!r}"
                )
        file = item.nodeid.partition("::")[0]
        tests.setdefault(junit_identifier(item.nodeid, prefix), (file, set()))[1].update(
            identifiers
        )
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as inventory:
        table = csv.writer(inventory, lineterminator="\n")
        table.writerow(COLUMNS)
        for test, (file, identifiers) in sorted(tests.items()):
            table.writerow([test, file, SEPARATOR.join(sorted(identifiers))])
