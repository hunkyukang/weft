"""Render the reference page of ``weft.toml`` from the schema the reader checks a file against.

The page is Markdown. It lists every table and key of
``weft.configuration.SCHEMA``, so it names a key exactly when
``weft.configuration.parse_configuration`` accepts it.
"""

from __future__ import annotations

import json
from typing import Any

from weft.configuration import CONFIGURATION_FILE, MODEL_TABLE, SCHEMA, Key, Table
from weft.report import markdown_cell, table

PRECEDENCE = (
    "## Precedence of command-line options",
    "",
    f"A command-line option overrides the `[{MODEL_TABLE}]` table (decision 0021). "
    f"`--sources` replaces `{MODEL_TABLE}.sources`, and `--profile` or `--no-profile` replaces "
    f"`{MODEL_TABLE}.profile`, for every ref the command derives. "
    "A setting no option gives is read, for each recorded ref, from the table of the "
    f"`{CONFIGURATION_FILE}` at the ref's own commit. "
    "When that commit holds no configuration file, or its file holds no "
    f"`[{MODEL_TABLE}]` table, the working tree's table is read. "
    "`--configuration` names the file in place of the one found from the working directory, "
    "`--root` names the project's root in place of the file's directory, and `--library` names "
    "the standard library directory before the environment variable `WEFT_SYSML_LIBRARY` and "
    "the directory `weft library install` fills.",
)


def toml_value(value: Any) -> str:
    """Return ``value``, a boolean, a string, or a list of strings, as TOML."""
    return json.dumps(value)


def heading(described: Table) -> str:
    """Return the TOML header a table, or an entry of it, is written under."""
    return f"[{described.name}]" if described.entry is None else f"[{described.name}.<name>]"


def key_row(key: Key) -> str:
    """Return the row of the keys table that states ``key``."""
    stated = "none" if key.default is None else f"`{toml_value(key.default)}`"
    cells = [f"`{key.name}`", key.type, key.required, stated, key.description]
    return "| " + " | ".join(markdown_cell([cell]) for cell in cells) + " |"


def table_section(described: Table) -> list[str]:
    """Return the section of the page that states one table and its keys."""
    lines = [f"## `{heading(described)}`", "", described.description]
    if described.entry is not None:
        lines[-1] += f" One table per entry; `<name>` is {described.entry}."
    lines += ["", *table(["Key", "Type", "Required", "Default", "Meaning"])]
    lines += [key_row(key) for key in described.keys]
    return [*lines, ""]


def configuration_reference() -> str:
    """Return the reference page of ``weft.toml`` as Markdown.

    The page has one section per table of ``weft.configuration.SCHEMA``, in
    its order, each with one row per key, and a section on the precedence of
    command-line options over the ``[model]`` table.
    """
    lines = [
        f"# `{CONFIGURATION_FILE}` reference",
        "",
        f"A project's `{CONFIGURATION_FILE}` is a TOML file. "
        "Weft refuses a table or a key this page does not list, and reports every problem "
        "of a file in one error. "
        "This page is generated from `weft.configuration.SCHEMA`, which the reader checks "
        "a file against.",
        "",
    ]
    for described in SCHEMA:
        lines += table_section(described)
    lines += [*PRECEDENCE, ""]
    return "\n".join(lines)
