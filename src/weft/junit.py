"""The identifier pytest's JUnit XML report gives a test (decision 0022).

``docs/graph-contract.md`` (Identity of tests and commits across the model
and the adapters) states the rule. The module imports only the standard
library, so ``weft.pytest_plugin`` loads it without the rest of Weft.
"""

from __future__ import annotations

import re

PYTEST_NODE_ID = "pytest-node-id"
"""The identifier form of a key kind whose keys can hold pytest node IDs."""

NODE_ID_SEPARATOR = "::"
PYTHON_SUFFIX = re.compile(r"\.py$")
NOT_XML = re.compile("[^\u0009\u000a\u000d -~\u0080-퟿-�\U00010000-\U0010ffff]")
"""A character pytest's JUnit XML report writes as ``#x`` and its code point in hexadecimal."""


def visible(match: re.Match[str]) -> str:
    """Return the text pytest's JUnit XML report writes for a character XML cannot hold."""
    code = ord(match.group())
    return f"#x{code:02X}" if code <= 0xFF else f"#x{code:04X}"


def junit_identifier(nodeid: str, prefix: str | None = None) -> str:
    """Return ``{classname}.{name}`` as pytest's JUnit XML reports the test ``nodeid``.

    The path before the first ``::`` loses a final ``.py`` and has each ``/``
    replaced by ``.``. The names after it, up to the first ``[``, are split at
    ``::``, and the parameters from that ``[`` stay with the last name. The
    parts are joined by ``.``.

    Args:
        nodeid: The test's node ID, such as ``pump/test_mass.py::TestDry::test_mass[kg]``.
        prefix: The value of pytest's ``--junit-prefix``, which the report
            puts before the class name.
    """
    path, separator, tail = nodeid.partition(NODE_ID_SEPARATOR)
    names = [PYTHON_SUFFIX.sub("", path.replace("/", "."))]
    if separator:
        plain, bracket, parameters = tail.partition("[")
        names += plain.split(NODE_ID_SEPARATOR)
        if bracket:
            names[-1] += f"[{parameters.removesuffix(']')}]"
    names[-1] = NOT_XML.sub(visible, names[-1])
    return ".".join([*([prefix] if prefix else []), *names])


def is_pytest_node_id(identifier: str) -> bool:
    """Return whether ``identifier`` names a pytest class or function by its node ID."""
    return NODE_ID_SEPARATOR in identifier
