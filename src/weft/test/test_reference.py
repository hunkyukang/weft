"""The reference page of ``weft.toml`` names a key exactly when the reader accepts it."""

import dataclasses

import pytest

from weft import configuration
from weft.configuration import (
    KEY_KIND_TABLE,
    MODEL_TABLE,
    SCHEMA,
    ConfigurationError,
    Key,
    parse_configuration,
)
from weft.reference import configuration_reference

COMMIT = "0123456789abcdef0123456789abcdef01234567"
EVERY_KEY = f"""
[project]
base = "https://example.org/reference/"
repository = "https://example.org/reference.git"
shapes = ["policy/*.ttl"]
intents = "intents"

[model]
sources = ["*.sysml"]
profile = true

[branch.main]
current = true

[tag.v1]
current = false
commit = "{COMMIT}"

[key-kind.issue]
base = "https://example.org/reference/issues/"
identifier = "pytest-node-id"

[library-package.Parts]
base = "https://example.org/parts/"

[source.dictionary]
adapter = "dictionary"
path = "data/dictionary.csv"
ref = "main"
at = "{COMMIT}"

[source.issues]
adapter = "issues"
path = "data/issues.csv"
ref = "main"
kind = "issue"

[source.results]
adapter = "test-results"
path = "data/results.xml"
at = "{COMMIT}"
tested-commit = "{COMMIT}"

[intent.verification-task]
closed = ["dictionary"]
"""


def stated_keys():
    return {(table.name, key.name) for table in SCHEMA for key in table.keys}


def used_keys(document):
    import tomllib

    used = set()
    for table, content in tomllib.loads(document).items():
        entries = content.values() if configuration.schema_table(table).entry else [content]
        used |= {(table, key) for entry in entries for key in entry}
    return used


def test_a_file_that_uses_every_key_of_the_schema_is_accepted():
    assert used_keys(EVERY_KEY) == stated_keys()
    parse_configuration(("weft.toml", EVERY_KEY))


def test_the_reader_refuses_a_table_and_a_key_the_schema_does_not_name():
    for table in SCHEMA:
        if table.entry is None:
            header = f"[{table.name}]\n"
            document = EVERY_KEY.replace(header, f"{header}unstated = 1\n")
        else:
            document = f"{EVERY_KEY}\n[{table.name}.another]\nunstated = 1\n"
        with pytest.raises(ConfigurationError) as refused:
            parse_configuration(("weft.toml", document))
        assert any("unstated" in problem for problem in refused.value.problems), table.name
    with pytest.raises(ConfigurationError, match="unknown tables"):
        parse_configuration(("weft.toml", f"{EVERY_KEY}\n[unstated]\n"))


def test_every_key_the_reader_names_is_a_key_of_the_schema():
    named = {value for name, value in vars(configuration).items() if name.endswith("_KEY")}
    assert named == {key for _, key in stated_keys()}
    tables = {value for name, value in vars(configuration).items() if name.endswith("_TABLE")}
    assert tables == {table.name for table in SCHEMA} == configuration.TABLES


def test_the_page_states_every_table_and_key_with_its_type_requirement_and_default():
    page = configuration_reference().splitlines()
    for table in SCHEMA:
        header = f"[{table.name}]" if table.entry is None else f"[{table.name}.<name>]"
        start = page.index(f"## `{header}`")
        section = page[start : start + 6 + len(table.keys)]
        assert section[4] == "| Key | Type | Required | Default | Meaning |"
        for key in table.keys:
            (row,) = [line for line in section if line.startswith(f"| `{key.name}` | ")]
            assert f"| {key.type} | {key.required} | " in row
            assert row.endswith(f"| {key.description} |")
    assert "| `profile` | boolean | no | `false` | " in "\n".join(page)
    assert "| `sources` | " in "\n".join(page) and "| `[]` | " in "\n".join(page)
    assert "## Precedence of command-line options" in page
    precedence = page[page.index("## Precedence of command-line options") + 2]
    for option in ("--sources", "--profile", "--no-profile", "--configuration", "--root"):
        assert f"`{option}`" in precedence


def test_a_key_added_to_the_schema_is_accepted_and_is_on_the_page(monkeypatch):
    added = Key("stated-once", "string", "A key only this test states.")
    document = EVERY_KEY.replace("profile = true", 'profile = true\nstated-once = "x"')
    with pytest.raises(ConfigurationError, match="stated-once"):
        parse_configuration(("weft.toml", document))
    extended = tuple(
        dataclasses.replace(table, keys=(*table.keys, added))
        if table.name in (MODEL_TABLE, KEY_KIND_TABLE)
        else table
        for table in SCHEMA
    )
    monkeypatch.setattr(configuration, "SCHEMA", extended)
    monkeypatch.setattr("weft.reference.SCHEMA", extended)
    parse_configuration(("weft.toml", document))
    assert configuration_reference().count("| `stated-once` | string | no | none | ") == 2
