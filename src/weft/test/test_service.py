"""The MCP service's capture tools, driven through the SDK's client in the same process.

Decision 0017 states the tool contract, the write scope, and the tests of the
line-end mapping and of R9.4 that this module holds. The tools run on the F
Prime stand-in and the profile corpus, read from this checkout, and on copies
of them and small models in temporary repositories when a test writes.
"""

import importlib.util
import json
import logging
import os
import re
import shlex
import sys
import threading
import time
import tomllib

import pytest

pytest.importorskip("sysmlv2")
mcp = pytest.importorskip("mcp")

import anyio  # noqa: E402
import jsonschema  # noqa: E402

from weft import profile, service  # noqa: E402
from weft.cli import main  # noqa: E402
from weft.configuration import ModelSettings  # noqa: E402
from weft.normative import DerivationError, element_iris  # noqa: E402
from weft.refs import RefError, sources_at  # noqa: E402
from weft.service import Project, mapped, server  # noqa: E402
from weft.settings import read_project  # noqa: E402
from weft.test._checkout import ROOT, needs_checkout  # noqa: E402
from weft.test._fprime import (  # noqa: E402
    FPRIME_CAPTURE_COMMIT,
    FPRIME_CONFIGURATION,
    FPRIME_PATTERNS,
    FPRIME_WITHHELD,
    SVC_COMQUEUE_013,
    clone,
    git,
)
from weft.test._model import CORPUS, FPRIME, model_sources  # noqa: E402
from weft.toolkit import source_name  # noqa: E402
from weft.versions import untracked_sources, working_tree_sources  # noqa: E402

TOOLS = {
    "check",
    "describe_element",
    "list_members",
    "apply_transformation",
    "render_view",
    "validate",
    "list_intents",
    "run_intent",
}
CLIENT = mcp.types.Implementation(name="weft-tests", version="1.0")
REQUIREMENTS = "models/fprime-comccsds/comqueue-requirements.sysml"
SMALL_CONFIGURATION = b'[project]\nbase = "https://example.org/weft/service-test/"\n'

pytestmark = pytest.mark.filterwarnings("error::pytest.PytestUnraisableExceptionWarning")


@pytest.fixture(autouse=True)
def library_cache(tmp_path_factory, monkeypatch):
    monkeypatch.setenv(service.CACHE_DIRECTORY_VARIABLE, str(tmp_path_factory.getbasetemp()))


def call(project, tool, arguments=None, client_info=CLIENT, mode="auto"):
    async def calling():
        async with mcp.Client(server(project), client_info=client_info, mode=mode) as client:
            return await client.call_tool(tool, arguments or {})

    return anyio.run(calling)


def output(project, tool, arguments=None, client_info=CLIENT, mode="auto"):
    result = call(project, tool, arguments, client_info, mode)
    assert not result.is_error, result.content
    return result.structured_content


def refusal(project, tool, arguments=None, client_info=CLIENT, mode="auto"):
    result = call(project, tool, arguments, client_info, mode)
    assert result.is_error, result.structured_content
    return result.content[0].text


def listed(project):
    async def listing():
        async with mcp.Client(server(project)) as client:
            return (await client.list_tools()).tools

    return anyio.run(listing)


def repository(directory, files):
    """Return a git repository in ``directory`` whose index holds ``files``, a map from
    ``/``-separated paths to contents."""
    directory.mkdir(parents=True)
    git(directory, "init", "-q")
    git(directory, "config", "core.autocrlf", "false")
    git(directory, "config", "core.symlinks", "true")
    for path, data in files.items():
        (directory / path).parent.mkdir(parents=True, exist_ok=True)
        (directory / path).write_bytes(data)
    git(directory, "add", "-A")
    return directory


def small(tmp_path, library, files):
    """Return a project on ``files`` under ``models/`` in a new repository."""
    checkout = repository(
        tmp_path / "checkout",
        {
            "weft.toml": SMALL_CONFIGURATION,
            **{f"models/{name}": data for name, data in files.items()},
        },
    )
    return Project(checkout, checkout / "weft.toml", ("models/*.sysml",), library)


def contents(directory):
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if ".git" not in path.relative_to(directory).parts and path.is_file()
    }


def symlink(link, target):
    try:
        os.symlink(target, link)
    except OSError as error:
        pytest.skip(f"symbolic links cannot be created here: {error}")


@pytest.fixture
def fprime(library):
    if not FPRIME.is_dir():
        pytest.skip(f"no F Prime model under {ROOT}")
    return Project(ROOT, ROOT / FPRIME_CONFIGURATION, FPRIME_PATTERNS, library, True)


@pytest.fixture
def fprime_copy(tmp_path, library):
    """A repository holding a copy of the F Prime model at the paths it has in this checkout."""
    if not FPRIME.is_dir():
        pytest.skip(f"no F Prime model under {ROOT}")
    files = {
        f"models/fprime-comccsds/{path.name}": path.read_bytes()
        for path in sorted(FPRIME.glob("*"))
        if path.suffix in {".sysml", ".toml"}
    }
    checkout = repository(tmp_path / "checkout", files)
    return Project(checkout, checkout / FPRIME_CONFIGURATION, FPRIME_PATTERNS, library, True)


@pytest.fixture
def corpus(library):
    if not CORPUS.is_dir():
        pytest.skip(f"no corpus model under {ROOT}")
    return Project(CORPUS, CORPUS / "weft.toml", ("*.sysml",), library, True)


def shape(schema, definitions):
    """Return a JSON schema in decision 0017's notation: a type name, ``[item]`` for an
    array, a dict whose optional keys end with ``?`` for an object, ``("enum", values)``,
    ``("anyOf", alternatives)``, and ``("map", value)`` for an object of arbitrary keys."""
    if "$ref" in schema:
        return shape(definitions[schema["$ref"].rsplit("/", 1)[1]], definitions)
    if "anyOf" in schema:
        return ("anyOf", [shape(alternative, definitions) for alternative in schema["anyOf"]])
    if "enum" in schema:
        return ("enum", schema["enum"])
    if schema["type"] == "array":
        return [shape(schema["items"], definitions)]
    if schema["type"] == "object" and "properties" not in schema:
        return ("map", shape(schema["additionalProperties"], definitions))
    if schema["type"] == "object":
        required = set(schema.get("required", []))
        return {
            name if name in required else f"{name}?": shape(field, definitions)
            for name, field in schema["properties"].items()
        }
    return schema["type"]


def nullable(type_):
    return ("anyOf", [type_, "null"])


def enum(*values):
    return ("enum", list(values))


POINT = {"line": "integer", "column": "integer"}
POSITION = {"path": "string", "line": "integer", "column": "integer", "packaged?": "boolean"}
SPAN = {"path": "string", "start": POINT, "end": POINT, "packaged?": "boolean"}
SUMMARY = {
    "qualified_name": nullable("string"),
    "name": nullable("string"),
    "short_name": nullable("string"),
    "metaclass": "string",
    "site": nullable(POSITION),
}
CONTRACT = {
    "check": (
        {"paths?": nullable(["string"])},
        {
            "passed": "boolean",
            "findings": [
                {
                    "severity": enum("error", "warning"),
                    "stage": enum("parse", "context", "referential", "semantic"),
                    "rule": nullable("string"),
                    "message": "string",
                    "span": SPAN,
                }
            ],
            "untracked": ["string"],
            "notes": ["string"],
        },
    ),
    "describe_element": (
        {"element": "string"},
        {
            **SUMMARY,
            "iri": nullable("string"),
            "owner": nullable(SUMMARY),
            "features": [SUMMARY],
            "typed_by": [SUMMARY],
            "specializes": [SUMMARY],
            "referenced_from": [SPAN],
            "trace_links": nullable([{"property": "string", "target": "string"}]),
            "notes": ["string"],
        },
    ),
    "list_members": ({"element": "string"}, {"element": SUMMARY, "members": [SUMMARY]}),
    "apply_transformation": (
        {
            "operation": enum("rename", "insert_member", "remove", "extract_definition"),
            "element": "string",
            "new_name?": nullable("string"),
            "text?": nullable("string"),
            "definition_name?": nullable("string"),
        },
        {
            "changed": [{"path": "string", "diff": "string"}],
            "moved_ids": [{"old": "string", "new": "string"}],
            "notes": ["string"],
        },
    ),
    "render_view": (
        {
            "view": enum("tree", "interconnection", "state", "action", "sequence", "case", "mixed"),
            "element?": nullable("string"),
            "horizontal?": "boolean",
            "show_values?": "boolean",
            "show_notes?": "boolean",
            "show_metadata?": "boolean",
            "show_inherited?": "boolean",
        },
        {"plantuml": "string"},
    ),
    "validate": (
        {"ref?": nullable("string")},
        {
            "holon": nullable("string"),
            "commit": nullable("string"),
            "configured_at": nullable("string"),
            "passed": "boolean",
            "conforms": "boolean",
            "health": enum("intact", "weakened", "compromised"),
            "results": [
                {
                    "severity": enum("Violation", "Warning"),
                    "shape": nullable("string"),
                    "focus_node": nullable("string"),
                    "path": nullable("string"),
                    "value": nullable("string"),
                    "message": "string",
                }
            ],
            "infos": ["string"],
            "focus_node_counts": ("map", "integer"),
            "untargeted": {"count": "integer", "severity": enum("Violation", "Warning", "Info")},
            "untracked": ["string"],
        },
    ),
    "list_intents": (
        {},
        {
            "refs": ["string"],
            "intents": [
                {
                    "name": "string",
                    "origin": enum("shipped", "project"),
                    "label": "string",
                    "shape_graph": "string",
                    "focus_shape": "string",
                    "properties": [
                        {
                            "shape": "string",
                            "path": "string",
                            "min_count": nullable("integer"),
                            "has_value": ["string"],
                            "severity": enum("Violation", "Warning", "Info"),
                            "messages": ["string"],
                        }
                    ],
                }
            ],
        },
    ),
    "run_intent": (
        {"intent": "string", "ref": "string", "focus?": nullable("string")},
        {
            "intent": "string",
            "origin": enum("shipped", "project"),
            "ref": "string",
            "commit": "string",
            "focus": "string",
            "agent": {"iri": "string", "name": "string", "version": "string"},
            "passed": "boolean",
            "health": nullable(enum("intact", "weakened", "compromised")),
            "findings": [
                {
                    "severity": enum("Violation", "Warning"),
                    "shape": nullable("string"),
                    "focus_node": "string",
                    "path": nullable("string"),
                    "message": "string",
                }
            ],
            "content": nullable("string"),
            "provenance": "string",
            "denial": nullable({"template": "string", "source": "string"}),
        },
    ),
}


def test_the_tools_and_their_schemas_are_the_contract(fprime):
    tools = {tool.name: tool for tool in listed(fprime)}
    assert set(tools) == TOOLS
    schemas = {
        name: (
            shape(tool.input_schema, tool.input_schema.get("$defs", {})),
            shape(tool.output_schema, tool.output_schema.get("$defs", {})),
        )
        for name, tool in tools.items()
    }
    assert schemas == CONTRACT
    defaults = {
        name: field["default"]
        for name, field in tools["render_view"].input_schema["properties"].items()
        if name != "view"
    }
    assert defaults == {
        "element": None,
        "horizontal": False,
        "show_values": True,
        "show_notes": True,
        "show_metadata": True,
        "show_inherited": False,
    }
    for name, tool in tools.items():
        writes = name == "apply_transformation"
        assert tool.annotations.read_only_hint is not writes
        assert tool.description
    assert tools["apply_transformation"].annotations.destructive_hint is True
    assert tools["apply_transformation"].annotations.idempotent_hint is False


def test_lint_is_not_offered_until_its_binding_exists(fprime):
    # Provisional (zwelz3/weft#126).
    assert "lint" not in {tool.name for tool in listed(fprime)}


def test_check_finds_nothing_in_the_stand_in_model(fprime):
    assert output(fprime, "check") == {
        "passed": True,
        "findings": [],
        "untracked": [],
        "notes": [],
    }


def test_check_reports_a_known_error_with_its_span(fprime_copy):
    path = fprime_copy.root / REQUIREMENTS
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("subject queue : ComQueue;", "subject queue : NoSuchType;", 1))
    checked = output(fprime_copy, "check")
    assert checked["passed"] is False
    [finding] = checked["findings"]
    assert finding["severity"] == "warning"
    assert finding["stage"] == "referential"
    assert finding["rule"] is None
    assert "unresolved reference" in finding["message"]
    # Provisional (zwelz3/weft#125): the span ends where it starts.
    start = {"line": 13, "column": 19}
    assert finding["span"] == {"path": REQUIREMENTS, "start": start, "end": start}


def test_check_limits_its_findings_to_the_paths_given(tmp_path, library):
    project = small(
        tmp_path,
        library,
        {
            "a.sysml": b"package A { part a : Nope; }\n",
            "b.sysml": b"package B { part b : Nope; }\n",
        },
    )
    checked = output(project, "check", {"paths": ["models/b.sysml"]})
    assert checked["passed"] is False
    assert [finding["span"]["path"] for finding in checked["findings"]] == ["models/b.sysml"]
    assert "models/c.sysml" in refusal(project, "check", {"paths": ["models/c.sysml"]})


def test_check_fails_on_a_finding_outside_the_paths_given(tmp_path, library):
    project = small(
        tmp_path,
        library,
        {"a.sysml": b"package A { part a : Nope; }\n", "b.sysml": b"package B;\n"},
    )
    checked = output(project, "check", {"paths": ["models/b.sysml"]})
    assert checked == {"passed": False, "findings": [], "untracked": [], "notes": []}


def test_check_counts_columns_in_code_points(tmp_path, library):
    line = "package 'Grüße' { part 'für' : Nope; }"
    project = small(tmp_path, library, {"a.sysml": (line + "\n").encode("utf-8")})
    [finding] = output(project, "check")["findings"]
    assert finding["span"]["start"] == {"line": 1, "column": line.index("Nope") + 1}


def test_check_lists_untracked_sources_and_does_not_read_them(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": b"package A;\n"})
    checkout = project.root
    (checkout / "models" / "new.sysml").write_text("package N { part n : Nope; }\n")
    (checkout / "models" / "ignored.sysml").write_text("package I { part i : Nope; }\n")
    (checkout / ".gitignore").write_text("models/ignored.sysml\n")
    (checkout / "models" / "notes.txt").write_text("not a source\n")
    checked = output(project, "check")
    assert checked == {
        "passed": True,
        "findings": [],
        "untracked": ["models/new.sysml"],
        "notes": [],
    }


PER_PACKAGE = (
    "requirement short-name collisions were checked within each library package only, "
    "because the configuration could not be read: "
)


def checked_output(project, tool, arguments):
    """Return a tool's structured output after validating it against the tool's
    ``outputSchema`` from ``tools/list``."""
    described = output(project, tool, arguments)
    [schema] = [
        listed_tool.output_schema for listed_tool in listed(project) if listed_tool.name == tool
    ]
    jsonschema.validate(described, schema)
    return described


@pytest.mark.parametrize(
    ("configuration", "reason"),
    [
        ("missing.toml", "No such file or directory"),
        ("weft.toml", "project.base must be an absolute IRI ending in '/' or '#', not 3"),
    ],
)
def test_check_notes_that_collisions_were_checked_per_package_without_a_configuration(
    tmp_path, library, configuration, reason
):
    project = small(
        tmp_path,
        library,
        {
            "lib.sysml": b"library package Lib {\n\trequirement <'R-1'> r;\n}\n"
            b"library package Other {\n\trequirement <'R-1'> r;\n}\n"
        },
    )
    (project.root / "weft.toml").write_bytes(b"[project]\nbase = 3\n")
    unread = Project(project.root, project.root / configuration, project.patterns, library)
    note = f"{PER_PACKAGE}{unread.configuration_file}: {reason}"
    assert checked_output(unread, "check", {}) == {
        "passed": True,
        "findings": [],
        "untracked": [],
        "notes": [note],
    }


def test_a_note_holds_the_reason_neither_folded_nor_escaped(tmp_path, library, monkeypatch):
    project = small(tmp_path, library, {"a.sysml": b"package A;\n"})

    def unreadable(project):
        raise FileNotFoundError(2, "No such file or directory", "c\x1b\n.toml")

    monkeypatch.setattr(service, "project_configuration", unreadable)
    assert service.check(project)["notes"] == [
        f"{PER_PACKAGE}c\x1b\n.toml: No such file or directory"
    ]


def test_validate_and_describe_element_give_a_requirement_short_name_two_requirements_declare(
    tmp_path, library
):
    project = small(
        tmp_path,
        library,
        {"a.sysml": b"package P {\n\trequirement <'R-1'> r;\n\trequirement <'R-1'> s;\n}\n"},
    )
    message = (
        "requirement short names declared twice:\nmodels/a.sysml:3:22: error: the requirement "
        "short name 'R-1' of P::s is declared by P::r at models/a.sysml:2:22 too, and both "
        "would be minted as requirement/R-1"
    )
    assert refusal(project, "validate").endswith(message)
    [note] = output(project, "describe_element", {"element": "P::s"})["notes"]
    assert note.endswith(message)


UNPARSABLE = b"package A { part def X \n"


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("describe_element", {"element": "A::X"}),
        ("list_members", {"element": "A"}),
        ("render_view", {"view": "tree"}),
        ("apply_transformation", {"operation": "rename", "element": "A::X", "new_name": "Y"}),
    ],
)
def test_a_source_that_does_not_parse_refuses_a_tool_that_needs_a_model(
    tmp_path, library, tool, arguments
):
    project = small(tmp_path, library, {"a.sysml": UNPARSABLE})
    untouched = contents(project.root)
    assert "models/a.sysml does not parse" in refusal(project, tool, arguments)
    assert contents(project.root) == untouched


def test_check_reports_a_source_that_does_not_parse_as_a_finding(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": UNPARSABLE})
    checked = output(project, "check")
    assert checked["passed"] is False
    assert checked["findings"]
    assert {finding["stage"] for finding in checked["findings"]} == {"parse"}
    assert {finding["span"]["path"] for finding in checked["findings"]} == {"models/a.sysml"}


def test_describe_element_by_a_qualified_name_and_by_a_short_name(fprime):
    described = output(fprime, "describe_element", {"element": "SVC-COMQUEUE-001"})
    assert described == output(
        fprime, "describe_element", {"element": "ComQueueRequirements::queueIncomingBuffers"}
    )
    assert described["qualified_name"] == "ComQueueRequirements::queueIncomingBuffers"
    assert described["short_name"] == "SVC-COMQUEUE-001"
    assert described["metaclass"] == "RequirementUsage"
    assert described["site"] == {"path": REQUIREMENTS, "line": 11, "column": 35}
    assert (
        described["iri"] == "https://example.org/weft/fprime-comccsds/requirement/SVC-COMQUEUE-001"
    )
    assert described["owner"]["qualified_name"] == "ComQueueRequirements"
    assert [feature["name"] for feature in described["features"]] == ["queue"]
    assert described["referenced_from"] == [
        {
            "path": REQUIREMENTS,
            "start": {"line": 17, "column": 10},
            "end": {"line": 17, "column": 30},
        }
    ]
    assert described["trace_links"] == []
    assert described["notes"] == []
    subject = output(
        fprime, "describe_element", {"element": "ComQueueRequirements::queueIncomingBuffers::queue"}
    )
    assert [typing["qualified_name"] for typing in subject["typed_by"]] == ["Svc::ComQueue"]


def test_describe_element_gives_specializations_and_library_iris(fprime):
    described = output(fprime, "describe_element", {"element": "ComCcsds::Topologies::SpacePacket"})
    assert [general["qualified_name"] for general in described["specializes"]] == [
        "ComCcsds::Topologies::SpacePacketFraming"
    ]
    integer = output(fprime, "describe_element", {"element": "ScalarValues::Integer"})
    assert integer["iri"].startswith("urn:uuid:")
    assert integer["trace_links"] == []
    assert integer["notes"] == []
    assert integer["site"] is None
    assert integer["referenced_from"]
    assert {span["path"] for span in integer["referenced_from"]} == {
        "models/fprime-comccsds/comccsds.sysml",
        "models/fprime-comccsds/fprime-dictionary.sysml",
    }


def test_describe_element_names_a_packaged_source_by_its_fixed_name(fprime):
    described = output(fprime, "describe_element", {"element": "WeftProfile::TraceLinks"})
    assert described["site"]["path"] == profile.SOURCE_NAME
    assert described["site"]["packaged"] is True


def test_describe_element_gives_trace_links_and_iris_under_a_root_below_the_top_level(
    corpus, corpus_elements, corpus_configuration
):
    described = output(corpus, "describe_element", {"element": "SYS-001"})
    assert described["iri"] == "https://example.org/weft/profile-corpus/requirement/SYS-001"
    assert described["site"]["path"] == "models/profile-corpus/requirements.sysml"
    assert described["trace_links"] == [
        {
            "property": "http://open-services.net/ns/rm#implementedBy",
            "target": "https://github.com/zwelz3/weft/commit/fee09d3824ce3b779af326e49a16b442bea487ba",
        },
        {
            "property": "http://open-services.net/ns/rm#trackedBy",
            "target": "https://github.com/zwelz3/weft/issues/21",
        },
        {
            "property": "http://open-services.net/ns/rm#validatedBy",
            "target": "https://example.org/weft/profile-corpus/test/pump%2Etest_mass%2Etest_dry_mass",
        },
        {
            "property": "http://open-services.net/ns/rm#validatedBy",
            "target": "https://example.org/weft/profile-corpus/test/pump%2Etest_mass%2Etest_wet_mass",
        },
        {
            "property": "https://example.org/weft/profile-vocab#decidedBy",
            "target": "https://example.org/weft/decision/0008",
        },
    ]
    assert described["notes"] == []
    mass_limit = output(corpus, "describe_element", {"element": "PlantRequirements::MassLimit"})
    [element] = [
        element
        for element in corpus_elements
        if element.get("qualifiedName") == "PlantRequirements::MassLimit"
    ]
    iris = element_iris(corpus_elements, corpus_configuration)
    assert mass_limit["iri"] == str(iris[element["@id"]])
    assert "/element/" in mass_limit["iri"]


DEFINED = b"package A {\n\tpart def X;\n}\n"
MID_EDIT = b"package B {\n\tpart y : A::NotYetDefined;\n}\n"
DERIVED = ("iri", "trace_links", "notes")


def without_derived(described):
    return {key: value for key, value in described.items() if key not in DERIVED}


def test_describe_element_derives_iris_when_every_reference_resolves(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": DEFINED})
    described = output(project, "describe_element", {"element": "A::X"})
    assert described["iri"].startswith("https://example.org/weft/service-test/element/")
    assert described["trace_links"] == []
    assert described["notes"] == []


def test_describe_element_describes_an_element_while_a_reference_does_not_resolve(
    tmp_path, library
):
    whole = output(
        small(tmp_path / "whole", library, {"a.sysml": DEFINED}),
        "describe_element",
        {"element": "A::X"},
    )
    project = small(tmp_path / "mid-edit", library, {"a.sysml": DEFINED, "b.sysml": MID_EDIT})
    for element in ("A::X", "B::y"):
        described = output(project, "describe_element", {"element": element})
        assert described["iri"] is None
        assert described["trace_links"] is None
        note = described["notes"][0]
        assert "derivation of the working tree failed" in note
        assert "models/b.sysml:2" in note
        assert "NotYetDefined" in note
    described = output(project, "describe_element", {"element": "A::X"})
    assert without_derived(described) == without_derived(whole)
    holding = output(project, "describe_element", {"element": "B::y"})
    assert holding["qualified_name"] == "B::y"
    assert holding["metaclass"] == "PartUsage"
    assert holding["site"] == {"path": "models/b.sysml", "line": 2, "column": 7}
    assert holding["owner"]["qualified_name"] == "B"
    assert holding["typed_by"] == []
    assert holding["notes"][1:] == ["is typed by A::NotYetDefined, which does not resolve"]
    assert described["notes"][1:] == []


SPECIALIZING = b"package A {\n\tpart def X;\n\tpart def Y { part w; }\n}\n"


@pytest.mark.parametrize(
    ("source", "element", "unresolved", "resolved"),
    [
        (
            b"package B {\n\tpart def Z :> A::Y { part v :>> nosuch; }\n}\n",
            "B::Z::v",
            "redefines nosuch",
            [],
        ),
        (
            b"package B {\n\tpart def Z { part v :> nosuch; }\n}\n",
            "B::Z::v",
            "subsets nosuch",
            [],
        ),
        (
            b"package B {\n\tpart def Z :> A::Undefined, A::X;\n}\n",
            "B::Z",
            "specializes A::Undefined",
            ["A::X"],
        ),
        (
            b"package B {\n\tpart z : A::X :> nosuch;\n}\n",
            "B::z",
            "subsets nosuch",
            [],
        ),
        (
            b"package B {\n\tpart def Z { ref part r ::> nosuch; }\n}\n",
            "B::Z::r",
            "subsets nosuch",
            [],
        ),
        (
            b"package B {\n\tconnection def C { end part x crosses nosuch; end part y; }\n}\n",
            "B::C::x",
            "subsets nosuch",
            [],
        ),
        (
            b"package B {\n\tpart def Z { port p : ~A::Undefined; }\n}\n",
            "B::Z::p",
            "is typed by A::Undefined",
            [],
        ),
    ],
)
def test_describe_element_leaves_out_and_notes_a_specialization_target_that_does_not_resolve(
    tmp_path, library, source, element, unresolved, resolved
):
    project = small(tmp_path, library, {"a.sysml": SPECIALIZING, "b.sysml": source})
    described = checked_output(project, "describe_element", {"element": element})
    assert described["qualified_name"] == element
    assert described["iri"] is None
    assert described["trace_links"] is None
    assert "derivation of the working tree failed" in described["notes"][0]
    assert described["notes"][1:] == [f"{unresolved}, which does not resolve"]
    assert [general["qualified_name"] for general in described["specializes"]] == resolved
    typed = [typing["qualified_name"] for typing in described["typed_by"]]
    assert typed == (["A::X"] if element == "B::z" else [])


def test_describe_element_lists_a_conjugated_port_typing_as_a_typing(tmp_path, library):
    project = small(
        tmp_path,
        library,
        {"a.sysml": b"package A {\n\tport def P;\n\tpart def Z { port p : ~A::P; }\n}\n"},
    )
    described = checked_output(project, "describe_element", {"element": "A::Z::p"})
    assert [typing["qualified_name"] for typing in described["typed_by"]] == ["A::P::'~P'"]
    assert described["specializes"] == []
    assert described["notes"] == []


def test_every_relationship_with_an_unresolved_target_has_its_note():
    verbs = {
        "Specialization": "specializes",
        "Subclassification": "specializes",
        "Subsetting": "subsets",
        "ReferenceSubsetting": "subsets",
        "CrossSubsetting": "subsets",
        "Redefinition": "redefines",
        "FeatureTyping": "is typed by",
        "ConjugatedPortTyping": "is typed by",
    }
    targets = [(metaclass, {"spelling": "nosuch"}) for metaclass in verbs]
    targets.append(("Subsetting", {"metaclass": "PartUsage", "id": "resolved"}))
    targets.append(("OwningMembership", {"spelling": "nosuch"}))
    assert service.unresolved_targets(targets) == [
        f"{verb} nosuch, which does not resolve" for verb in verbs.values()
    ]


def test_describe_element_degrades_on_a_derivation_error(tmp_path, library, monkeypatch):
    def refused(*arguments):
        raise DerivationError("the derivation refused an element")

    monkeypatch.setattr(service, "derive", refused)
    project = small(tmp_path, library, {"a.sysml": DEFINED})
    described = checked_output(project, "describe_element", {"element": "A::X"})
    assert described["iri"] is None
    assert described["trace_links"] is None
    [note] = described["notes"]
    assert note.endswith(": the derivation refused an element")


def test_describe_element_does_not_degrade_on_a_failure_outside_the_derivation(
    tmp_path, library, monkeypatch
):
    def failed(*arguments):
        raise OSError("not a derivation failure")

    monkeypatch.setattr(service, "derive", failed)
    project = small(tmp_path, library, {"a.sysml": DEFINED})
    assert refusal(project, "describe_element", {"element": "A::X"}).endswith(
        ": not a derivation failure"
    )


def test_describe_element_describes_an_element_without_a_base(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": DEFINED})
    project.configuration_file.write_bytes(b"")
    described = output(project, "describe_element", {"element": "A::X"})
    assert described["iri"] is None
    assert described["trace_links"] is None
    [note] = described["notes"]
    assert "derivation of the working tree failed" in note
    assert "project.base is not set" in note
    assert described["qualified_name"] == "A::X"
    assert described["site"] == {"path": "models/a.sysml", "line": 2, "column": 11}


def test_describe_element_refuses_an_invalid_configuration(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": DEFINED})
    project.configuration_file.write_bytes(b"[project\n")
    assert "weft.toml" in refusal(project, "describe_element", {"element": "A::X"})


USES_TEST_SCRIPT = "http://open-services.net/ns/qm#usesTestScript"


def test_describe_element_gives_the_test_scripts_of_a_verification_case(corpus):
    described = output(corpus, "describe_element", {"element": "VER-003"})
    assert described["trace_links"] == [
        {
            "property": USES_TEST_SCRIPT,
            "target": "https://example.org/weft/profile-corpus/test/skid%2Etest_transfer%2Etest_transfer_rate",
        }
    ]


def test_describe_element_gives_the_31_test_scripts_of_the_stand_in_case(fprime):
    described = output(
        fprime, "describe_element", {"element": "ComQueueVerification::comQueueUnitTests"}
    )
    assert len(described["trace_links"]) == 31
    assert {link["property"] for link in described["trace_links"]} == {USES_TEST_SCRIPT}


def test_source_names_under_a_root_are_the_derivations(corpus):
    names = [name for name, _ in working_tree_sources(corpus.root, corpus.patterns)]
    assert names == [name for name, _ in sources_at(corpus.root, "HEAD", corpus.patterns)]
    assert names == [source_name(CORPUS, path) for path in model_sources(CORPUS)]


def test_working_tree_sources_refuse_recursive_patterns_and_nothing_selected(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": b"package A;\n"})
    with pytest.raises(RefError, match=r"\*\*"):
        working_tree_sources(project.root, ["models/**/*.sysml"])
    with pytest.raises(RefError, match="no tracked file"):
        working_tree_sources(project.root, ["other/*.sysml"])
    assert untracked_sources(project.root, ["models/*.sysml"]) == []


def test_check_says_to_git_add_a_source_the_patterns_select_and_git_does_not_track(
    tmp_path, library
):
    checkout = repository(tmp_path / "checkout", {"weft.toml": SMALL_CONFIGURATION})
    (checkout / "models").mkdir()
    (checkout / "models" / "new model.sysml").write_bytes(b"package A;\n")
    project = Project(checkout, checkout / "weft.toml", ("models/*.sysml",), library)
    message = refusal(project, "check")
    assert "no tracked file" in message
    assert message.count("models/new model.sysml") == 1
    assert f"run `git add -- 'models/new model.sysml'` in {checkout.resolve()}" in message


def test_the_git_add_check_names_tracks_a_source_whose_name_starts_with_a_hyphen(tmp_path, library):
    checkout = repository(tmp_path / "checkout", {"weft.toml": SMALL_CONFIGURATION})
    (checkout / "-n.sysml").write_bytes(b"package A;\n")
    project = Project(checkout, checkout / "weft.toml", ("*.sysml",), library)
    (command,) = re.findall(r"run `(git add [^`]*)`", refusal(project, "check"))
    git(checkout, *shlex.split(command)[1:])
    assert git(checkout, "ls-files", "--", "*.sysml") == "-n.sysml"


def test_an_element_name_that_matches_no_element_or_two_is_refused(tmp_path, library):
    project = small(
        tmp_path,
        library,
        {"a.sysml": b"package A {\n\tpart def <'X-1'> One;\n\tpart def <'X-1'> Two;\n}\n"},
    )
    refused = refusal(project, "describe_element", {"element": "X-1"})
    assert "A::One" in refused and "A::Two" in refused
    assert "X-2" in refusal(project, "list_members", {"element": "X-2"})


def test_list_members_gives_every_owned_member_in_source_order(fprime):
    listed_members = output(fprime, "list_members", {"element": "ComQueueRequirements"})
    assert listed_members["element"]["metaclass"] == "Package"
    members = listed_members["members"]
    assert len(members) == 26
    assert [member["metaclass"] for member in members] == [
        "RequirementUsage",
        "SatisfyRequirementUsage",
    ] * 13
    assert members[0]["short_name"] == "SVC-COMQUEUE-001"
    assert members[1] == {
        "qualified_name": None,
        "name": None,
        "short_name": None,
        "metaclass": "SatisfyRequirementUsage",
        "site": None,
    }
    definition = output(fprime, "list_members", {"element": "Svc::ComQueue"})
    assert definition["element"]["metaclass"] == "PartDefinition"
    assert "neither a package nor a definition" in refusal(
        fprime, "list_members", {"element": "ComCcsds::comQueue"}
    )


def test_render_view_gives_plantuml(fprime):
    tree = output(fprime, "render_view", {"view": "tree", "element": "ComCcsds"})["plantuml"]
    assert tree.startswith("@startuml")
    assert '"ComCcsds"' in tree
    interconnection = output(
        fprime, "render_view", {"view": "interconnection", "element": "ComCcsds"}
    )["plantuml"]
    assert interconnection != tree
    whole = output(fprime, "render_view", {"view": "tree"})["plantuml"]
    assert len(whole) > len(tree)
    assert output(fprime, "render_view", {"view": "tree", "element": "SVC-COMQUEUE-001"})[
        "plantuml"
    ]


def test_a_rename_changes_only_the_element_and_its_references(fprime_copy):
    path = fprime_copy.root / REQUIREMENTS
    before = path.read_bytes().splitlines(keepends=True)
    untouched = contents(fprime_copy.root)
    transformed = output(
        fprime_copy,
        "apply_transformation",
        {
            "operation": "rename",
            "element": "SVC-COMQUEUE-001",
            "new_name": "queueIncomingData",
        },
    )
    after = path.read_bytes().splitlines(keepends=True)
    assert [changed["path"] for changed in transformed["changed"]] == [REQUIREMENTS]
    changed = [number + 1 for number, (old, new) in enumerate(zip(before, after)) if old != new]
    assert len(after) == len(before)
    assert changed == [11, 17]
    for number in changed:
        assert (
            before[number - 1].replace(b"queueIncomingBuffers", b"queueIncomingData")
            == after[number - 1]
        )
    assert {
        name: data for name, data in contents(fprime_copy.root).items() if name != REQUIREMENTS
    } == {name: data for name, data in untouched.items() if name != REQUIREMENTS}
    assert (
        "-\trequirement <'SVC-COMQUEUE-001'> queueIncomingBuffers {"
        in transformed["changed"][0]["diff"]
    )
    assert transformed["moved_ids"]
    assert output(fprime_copy, "check")["passed"] is True


def test_a_rename_keeps_crlf_line_ends(tmp_path, library):
    project = small(
        tmp_path, library, {"a.sysml": b"package P {\r\n\tpart def A;\r\n\tpart a : A;\r\n}\r\n"}
    )
    output(
        project,
        "apply_transformation",
        {"operation": "rename", "element": "P::A", "new_name": "Alpha"},
    )
    assert (project.root / "models/a.sysml").read_bytes() == (
        b"package P {\r\n\tpart def Alpha;\r\n\tpart a : Alpha;\r\n}\r\n"
    )


def test_a_rename_keeps_a_byte_order_mark(tmp_path, library):
    project = small(
        tmp_path,
        library,
        {"a.sysml": b"\xef\xbb\xbfpackage P {\n\tpart def A;\n\tpart a : A;\n}\n"},
    )
    output(
        project,
        "apply_transformation",
        {"operation": "rename", "element": "P::A", "new_name": "Alpha"},
    )
    assert (project.root / "models/a.sysml").read_bytes() == (
        b"\xef\xbb\xbfpackage P {\n\tpart def Alpha;\n\tpart a : Alpha;\n}\n"
    )


MIXED = b"package P {\r\n\tpart def A;\n\tpart def B;\r\tpart c : A;\r\n}\n"


def test_an_insert_member_keeps_the_line_ends_of_unchanged_lines(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": MIXED})
    output(
        project,
        "apply_transformation",
        {"operation": "insert_member", "element": "P", "text": "part def C;"},
    )
    assert (project.root / "models/a.sysml").read_bytes() == (
        b"package P {\r\n\tpart def A;\n\tpart def B;\r\tpart c : A;\r\n\tpart def C;\r\n}\n"
    )


def test_a_remove_keeps_the_line_ends_of_unchanged_lines(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": MIXED})
    output(project, "apply_transformation", {"operation": "remove", "element": "P::B"})
    assert (project.root / "models/a.sysml").read_bytes() == (
        b"package P {\r\n\tpart def A;\n\tpart c : A;\r\n}\n"
    )


def test_a_rename_on_a_last_line_without_a_line_end_leaves_it_without_one(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": b"package Q {\n}\npackage P { part def A; }"})
    renamed = output(
        project, "apply_transformation", {"operation": "rename", "element": "P::A", "new_name": "B"}
    )
    assert (project.root / "models/a.sysml").read_bytes() == (
        b"package Q {\n}\npackage P { part def B; }"
    )
    assert renamed["changed"] == [
        {
            "path": "models/a.sysml",
            "diff": (
                "--- models/a.sysml\n"
                "+++ models/a.sysml\n"
                "@@ -1,3 +1,3 @@\n"
                " package Q {\n"
                " }\n"
                "-package P { part def A; }\n"
                "\\ No newline at end of file\n"
                "+package P { part def B; }\n"
                "\\ No newline at end of file\n"
            ),
        }
    ]


def test_the_diff_ends_lines_at_line_ends_only(tmp_path, library):
    text = "package P {\n\tpart def A; // a\u2028b\x0cc\x85d\n}\n"
    project = small(tmp_path, library, {"a.sysml": text.encode("utf-8")})
    renamed = output(
        project, "apply_transformation", {"operation": "rename", "element": "P::A", "new_name": "B"}
    )
    assert renamed["changed"][0]["diff"] == (
        "--- models/a.sysml\n"
        "+++ models/a.sysml\n"
        "@@ -1,3 +1,3 @@\n"
        " package P {\n"
        "-\tpart def A; // a\u2028b\x0cc\x85d\n"
        "+\tpart def B; // a\u2028b\x0cc\x85d\n"
        " }\n"
    )


def test_the_mapping_gives_a_last_line_without_a_line_end_one_when_a_line_follows():
    assert mapped(b"a\r\nb", "a\nb\nc") == b"a\r\nb\r\nc"
    assert mapped(b"a\r\nb", "a\nb\nc\n") == b"a\r\nb\r\nc\r\n"


def test_the_mapping_ends_added_lines_with_lf_in_a_file_without_line_ends():
    assert mapped(b"a", "a\nb") == b"a\nb"
    assert mapped(b"\xef\xbb\xbfa", "b") == b"\xef\xbb\xbfb"
    assert mapped(b"a\rb\r", "a\nc\n") == b"a\rc\r"
    assert mapped(b"", "") == b""


def test_an_edit_that_adds_or_drops_a_unit_is_refused():
    tree = service.WorkingTree(
        ROOT, (service.Source("a.sysml", "models/a.sysml", "package A;\n", b"package A;\n"),)
    )
    assert service.changed_texts(tree, [(0, "a.sysml", "package B;\n")]) == [
        (tree.sources[0], "package B;\n")
    ]
    assert service.changed_texts(tree, [(0, "a.sysml", "package A;\n")]) == []
    with pytest.raises(service.ServiceError, match=r"adds the units \['b.sysml'\]"):
        service.changed_texts(tree, [(0, "a.sysml", "package A;\n"), (1, "b.sysml", "")])
    with pytest.raises(service.ServiceError, match=r"drops the units \['a.sysml'\]"):
        service.changed_texts(tree, [])


def test_an_insert_member_folds_the_line_ends_of_its_text(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": b"package P {\n\tpart def A;\n}\n"})
    output(
        project,
        "apply_transformation",
        {"operation": "insert_member", "element": "P", "text": "part def B;\r\npart def C;"},
    )
    assert b"\r" not in (project.root / "models/a.sysml").read_bytes()


def test_a_transformation_refuses_arguments_that_do_not_fit_its_operation(tmp_path, library):
    project = small(tmp_path, library, {"a.sysml": b"package P {\n\tpart def A;\n}\n"})
    untouched = contents(project.root)
    assert "requires new_name" in refusal(
        project, "apply_transformation", {"operation": "rename", "element": "P::A"}
    )
    assert "requires text" in refusal(
        project, "apply_transformation", {"operation": "insert_member", "element": "P"}
    )
    assert "does not take" in refusal(
        project,
        "apply_transformation",
        {"operation": "remove", "element": "P::A", "new_name": "B"},
    )
    assert contents(project.root) == untouched


def test_a_refused_transformation_writes_no_file(fprime_copy):
    untouched = contents(fprime_copy.root)
    refused = refusal(
        fprime_copy,
        "apply_transformation",
        {"operation": "extract_definition", "element": "ComCcsds::comQueue"},
    )
    assert "refused" in refused
    assert contents(fprime_copy.root) == untouched


def test_an_edit_of_a_packaged_source_is_refused(fprime_copy):
    untouched = contents(fprime_copy.root)
    refused = refusal(
        fprime_copy,
        "apply_transformation",
        {"operation": "insert_member", "element": "WeftProfile", "text": "attribute def Extra;"},
    )
    assert "a source the Weft package ships" in refused
    assert contents(fprime_copy.root) == untouched


def test_a_tracked_symbolic_link_to_a_file_outside_the_checkout_refuses_every_tool(
    tmp_path, library
):
    outside = tmp_path / "outside.sysml"
    outside.write_bytes(b"package Outside {\n\tpart def A;\n}\n")
    project = small(tmp_path, library, {"a.sysml": b"package P {\n\tpart def B;\n}\n"})
    symlink(project.root / "models" / "outside.sysml", outside)
    git(project.root, "add", "models/outside.sysml")
    untouched = contents(project.root)
    for tool, arguments in (
        ("check", {}),
        ("describe_element", {"element": "P::B"}),
        ("list_members", {"element": "P"}),
        ("render_view", {"view": "tree"}),
        (
            "apply_transformation",
            {"operation": "rename", "element": "Outside::A", "new_name": "Inside"},
        ),
    ):
        assert "index mode 120000" in refusal(project, tool, arguments), tool
    assert outside.read_bytes() == b"package Outside {\n\tpart def A;\n}\n"
    assert contents(project.root) == untouched


def test_a_source_swapped_for_a_symbolic_link_before_the_write_is_refused(
    tmp_path, library, monkeypatch
):
    outside = tmp_path / "outside.sysml"
    outside.write_bytes(b"package P {\n\tpart def A;\n}\n")
    project = small(
        tmp_path,
        library,
        {
            "a.sysml": b"package P {\n\tpart def A;\n}\n",
            "b.sysml": b"package Q {\n\tpart b : P::A;\n}\n",
        },
    )
    source = project.root / "models" / "a.sysml"
    original_mapped = service.mapped

    def swapping(data, edited):
        if not source.is_symlink():
            source.unlink()
            symlink(source, outside)
        return original_mapped(data, edited)

    monkeypatch.setattr(service, "mapped", swapping)
    refused = refusal(
        project, "apply_transformation", {"operation": "rename", "element": "P::A", "new_name": "B"}
    )
    assert "no longer a regular file" in refused
    assert outside.read_bytes() == b"package P {\n\tpart def A;\n}\n"
    assert source.is_symlink()
    assert (
        project.root / "models" / "b.sysml"
    ).read_bytes() == b"package Q {\n\tpart b : P::A;\n}\n"


PAIR = {
    "a.sysml": b"package P {\n\tpart def A;\n}\n",
    "b.sysml": b"package Q {\n\tpart b : P::A;\n}\n",
}


def swap_directory(directory, target):
    """Move ``directory`` aside and put a symbolic link to ``target`` in its place."""
    directory.rename(directory.with_name(f"{directory.name}-moved"))
    symlink(directory, target)


@pytest.mark.parametrize("inside", [True, False], ids=["inside", "outside"])
def test_a_source_directory_swapped_for_a_symbolic_link_before_the_write_is_refused(
    tmp_path, library, monkeypatch, inside
):
    project = small(tmp_path, library, PAIR)
    other = project.root / "other" if inside else tmp_path / "other"
    other.mkdir()
    for name, data in PAIR.items():
        (other / name).write_bytes(data)
    if inside:
        git(project.root, "add", "other")
    untouched = contents(other)
    models = project.root / "models"
    original_mapped = service.mapped

    def swapping(data, edited):
        if not models.is_symlink():
            swap_directory(models, other)
        return original_mapped(data, edited)

    monkeypatch.setattr(service, "mapped", swapping)
    refused = refusal(
        project, "apply_transformation", {"operation": "rename", "element": "P::A", "new_name": "B"}
    )
    assert "no longer a regular file" in refused
    assert contents(other) == untouched
    assert contents(project.root / "models-moved") == PAIR


def test_a_source_directory_swapped_after_the_first_check_is_refused_before_the_rename(
    tmp_path, library, monkeypatch
):
    project = small(tmp_path, library, PAIR)
    other = tmp_path / "other"
    other.mkdir()
    for name, data in PAIR.items():
        (other / name).write_bytes(data)
    models = project.root / "models"
    mkstemp = service.tempfile.mkstemp

    def swapping(*arguments, **keywords):
        if not models.is_symlink():
            swap_directory(models, other)
        return mkstemp(*arguments, **keywords)

    monkeypatch.setattr(service.tempfile, "mkstemp", swapping)
    refused = refusal(
        project, "apply_transformation", {"operation": "rename", "element": "P::A", "new_name": "B"}
    )
    assert "no longer a regular file" in refused
    assert contents(other) == PAIR
    assert contents(project.root / "models-moved") == PAIR


def test_every_changed_source_is_checked_before_any_is_written(tmp_path, library, monkeypatch):
    project = small(tmp_path, library, PAIR)
    first = project.root / "models" / "a.sysml"
    second = project.root / "models" / "b.sysml"
    inode = first.stat().st_ino
    original_mapped = service.mapped

    def editing(data, edited):
        second.write_bytes(PAIR["b.sysml"] + b"package R;\n")
        return original_mapped(data, edited)

    monkeypatch.setattr(service, "mapped", editing)
    refused = refusal(
        project, "apply_transformation", {"operation": "rename", "element": "P::A", "new_name": "B"}
    )
    assert "models/b.sysml changed on disk" in refused
    assert first.read_bytes() == PAIR["a.sysml"]
    assert first.stat().st_ino == inode


def test_a_source_changed_on_disk_before_the_write_is_refused(tmp_path, library, monkeypatch):
    project = small(tmp_path, library, {"a.sysml": b"package P {\n\tpart def A;\n}\n"})
    source = project.root / "models" / "a.sysml"
    original_mapped = service.mapped

    def editing(data, edited):
        source.write_bytes(b"package P {\n\tpart def A;\n\tpart def Z;\n}\n")
        return original_mapped(data, edited)

    monkeypatch.setattr(service, "mapped", editing)
    refused = refusal(
        project, "apply_transformation", {"operation": "rename", "element": "P::A", "new_name": "B"}
    )
    assert "changed on disk" in refused
    assert source.read_bytes() == b"package P {\n\tpart def A;\n\tpart def Z;\n}\n"


def test_a_failed_rename_restores_the_files_already_written(tmp_path, library, monkeypatch):
    project = small(
        tmp_path,
        library,
        {
            "a.sysml": b"package P {\n\tpart def A;\n}\n",
            "b.sysml": b"package Q {\n\tpart b : P::A;\n}\n",
        },
    )
    untouched = contents(project.root)
    replace = os.replace
    replaced: list[str] = []

    def failing(source, target):
        if replaced:
            raise OSError("the disk is full")
        replaced.append(target)
        replace(source, target)

    monkeypatch.setattr(service.os, "replace", failing)
    assert "the disk is full" in refusal(
        project, "apply_transformation", {"operation": "rename", "element": "P::A", "new_name": "B"}
    )
    assert replaced
    assert contents(project.root) == untouched


def test_the_library_cache_is_off_unless_its_directory_is_named(fprime, monkeypatch):
    monkeypatch.setenv(service.LIBRARY_CACHE_VARIABLE, "on")
    monkeypatch.delenv(service.LIBRARY_CACHE_VARIABLE)
    server(fprime)
    assert service.LIBRARY_CACHE_VARIABLE not in os.environ
    monkeypatch.delenv(service.CACHE_DIRECTORY_VARIABLE)
    server(fprime)
    assert os.environ[service.LIBRARY_CACHE_VARIABLE] == "off"


def test_the_service_runs_one_call_at_a_time_on_one_thread(fprime, monkeypatch):
    running: list[bool] = []
    overlapped: list[bool] = []
    threads: set[int] = set()

    def checking(project, paths=None):
        """Record the calls that overlap."""
        threads.add(threading.get_ident())
        overlapped.append(bool(running))
        running.append(True)
        time.sleep(0.2)
        running.pop()
        return {"passed": True, "findings": [], "untracked": [], "notes": []}

    monkeypatch.setattr(service, "check", checking)

    async def calling():
        async with mcp.Client(server(fprime)) as client, anyio.create_task_group() as group:
            for _ in range(4):
                group.start_soon(client.call_tool, "check", {})

    anyio.run(calling)
    assert overlapped == [False] * 4
    assert len(threads) == 1


CAPTURED_REQUEST = {
    "intent": "verification-task",
    "ref": "fprime-capture",
    "focus": "SVC-COMQUEUE-013",
}
"""The request of the demonstration's step 6."""
WITHHELD_REQUEST = {**CAPTURED_REQUEST, "ref": FPRIME_WITHHELD}
"""The request of the demonstration's step 7."""
HANDSHAKE_CLIENT = mcp.types.Implementation(name="claude-code", version="2.1.341")
"""A client that names itself only in ``initialize``, as Claude Code does in legacy mode."""


def test_every_tool_runs_on_a_model_in_this_repository(fprime, fprime_copy, fprime_refs):
    calls = {
        "list_intents": (fprime_refs, {}),
        "run_intent": (fprime_refs, CAPTURED_REQUEST),
        "check": (fprime, {}),
        "describe_element": (fprime, {"element": "SVC-COMQUEUE-002"}),
        "list_members": (fprime, {"element": "Svc::ComQueue"}),
        "render_view": (fprime, {"view": "interconnection", "element": "ComCcsds"}),
        "validate": (fprime, {}),
        "apply_transformation": (
            fprime_copy,
            {
                "operation": "insert_member",
                "element": "Svc::ComQueue",
                "text": "item FLUSH_NONE : Command;",
            },
        ),
    }
    assert set(calls) == {tool.name for tool in listed(fprime)}
    for tool, (project, arguments) in calls.items():
        output(project, tool, arguments)


@needs_checkout
def test_weft_mcp_serves_the_tools_over_standard_input_and_output(fprime):
    parameters = mcp.StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "weft.cli",
            "mcp",
            "--root",
            str(ROOT),
            "--configuration",
            str(ROOT / FPRIME_CONFIGURATION),
            "--sources",
            FPRIME_PATTERNS[0],
            "--library",
            str(fprime.library),
            "--profile",
        ],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
    )

    async def serving():
        async with mcp.Client(parameters) as client:
            names = {tool.name for tool in (await client.list_tools()).tools}
            checked = await client.call_tool("check", {})
            return names, checked

    names, checked = anyio.run(serving)
    assert names == TOOLS
    assert checked.structured_content["passed"] is True


def test_weft_mcp_names_the_extra_when_the_sdk_is_missing(monkeypatch, capsys):
    find_spec = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name, *rest: None if name == "mcp" else find_spec(name, *rest),
    )
    status = main(["mcp", "--configuration", "weft.toml", "--sources", "*.sysml"])
    assert status == 1
    assert "mdd-weft[mcp]" in capsys.readouterr().err


@needs_checkout
def test_the_mcp_extra_is_declared_alike_in_pyproject_and_pixi():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pixi = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))
    extras = pyproject["project"]["optional-dependencies"]
    assert extras["mcp"] == ["mcp>=2.3,<3"]
    assert "mcp" in extras["dev"][0]
    assert pixi["feature"]["deps-mcp"]["pypi-dependencies"] == {"mcp": ">=2.3,<3"}
    for environment in ("dev", "py311", "py312", "py313"):
        assert "deps-mcp" in pixi["environments"][environment]["features"]
    versions = (ROOT / "docs" / "VERSIONS.md").read_text(encoding="utf-8")
    assert "| [MCP Python SDK]" in versions and "2.3.0 from PyPI" in versions


def test_sources_and_untracked_files_are_named_under_the_root(tmp_path):
    checkout = repository(
        tmp_path / "checkout", {"models/a.sysml": b"package A;\n", "models/sub/b.sysml": b""}
    )
    root = checkout / "models"
    (checkout / "c.sysml").write_text("package C;\n")
    (root / "d.sysml").write_text("package D;\n")
    assert [name for name, _ in working_tree_sources(root, ["*.sysml"])] == ["a.sysml"]
    assert untracked_sources(root, ["*.sysml"]) == ["models/d.sysml"]


SERVICE_BASE = "https://example.org/weft/service-test/"
PROFILE = "https://example.org/weft/shapes#"
PROFILE_SHAPES = {
    f"{PROFILE}{name}"
    for name in (
        "ComponentBearerShape",
        "StereotypedElementShortNameShape",
        "LinkedRequirementShortNameShape",
        "RequirementDocumentationShape",
        "RequirementVerificationMethodShape",
        "RequirementVerificationCaseShape",
        "RequirementShortNameShape",
        "ImplementationValueShape",
        "ImplementationDefinitionValueShape",
    )
}
METHOD_MESSAGE = "A requirement has no verification method."
CASE_MESSAGE = "No verification case verifies the requirement."
MEASURED = b"""package P {
    private import VerificationCases::*;
    requirement <'R-1'> measured {
        doc /* Measured by a test. */
        @VerificationMethod { kind = VerificationMethodKind::test; }
    }
    requirement <'R-2'> unmeasured { doc /* Measured by nothing. */ }
}
"""
REMEASURED = MEASURED.replace(
    b"requirement <'R-2'> unmeasured { doc /* Measured by nothing. */ }",
    b"requirement <'R-2'> unmeasured {\n        doc /* Measured by a test. */\n"
    b"        @VerificationMethod { kind = VerificationMethodKind::test; }\n    }",
)
POLICY = b"""@prefix ex: <https://example.org/weft/service-test/policy#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix sysml: <https://www.omg.org/spec/SysML/20250201/> .
@prefix tk: <https://example.org/weft/toolkit-vocab#> .

ex:AbsentShape a sh:NodeShape ;
    sh:targetClass sysml:StateUsage ;
    sh:severity sh:Violation ;
    sh:property [ sh:path tk:declaredName ; sh:minCount 1 ; sh:severity sh:Violation ] .

ex:ShortNamedShape a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:severity sh:Info ;
    sh:property [
        sh:path tk:declaredShortName ;
        sh:maxCount 0 ;
        sh:severity sh:Info ;
        sh:message "A requirement has a declared short name." ;
    ] .

ex:EitherShape a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:severity sh:Violation ;
    sh:or ( ex:MemberShape [ sh:path tk:declaredShortName ; sh:minCount 1 ] ) .

ex:MemberShape a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:severity sh:Violation ;
    sh:property [ sh:path tk:declaredName ; sh:minCount 1 ; sh:severity sh:Violation ] .
"""
UNPROJECTED_TARGET = b"""@prefix ex: <https://example.org/weft/service-test/policy#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .

ex:UnprojectedTargetShape a sh:NodeShape ;
    sh:target [ a sh:SPARQLTarget ; sh:select "SELECT ?node WHERE { ?node a ?type }" ] ;
    sh:severity sh:Violation .
"""


def policy_project(tmp_path, library, policy):
    """Return a project on ``MEASURED`` whose configuration selects ``policy`` as its
    policy shapes."""
    checkout = repository(
        tmp_path / "checkout",
        {
            "weft.toml": SMALL_CONFIGURATION + b'shapes = ["policy/*.ttl"]\n',
            "policy/project.ttl": policy,
            "models/p.sysml": MEASURED,
        },
    )
    return Project(checkout, checkout / "weft.toml", ("models/*.sysml",), library)


def foci(validated, message):
    return {result["focus_node"] for result in validated["results"] if result["message"] == message}


def test_validate_reports_a_requirement_without_a_verification_method(tmp_path, library):
    project = small(tmp_path, library, {"p.sysml": MEASURED})
    assert output(project, "check")["passed"] is True
    validated = output(project, "validate")
    assert foci(validated, METHOD_MESSAGE) == {f"{SERVICE_BASE}requirement/R-2"}
    assert foci(validated, CASE_MESSAGE) == {
        f"{SERVICE_BASE}requirement/{name}" for name in ("R-1", "R-2")
    }
    assert {result["severity"] for result in validated["results"]} == {"Warning"}
    assert (validated["passed"], validated["conforms"], validated["health"]) == (
        True,
        False,
        "weakened",
    )
    shapes = {(result["message"], result["shape"]) for result in validated["results"]}
    assert shapes == {
        (METHOD_MESSAGE, f"{PROFILE}RequirementVerificationMethodShape"),
        (CASE_MESSAGE, f"{PROFILE}RequirementVerificationCaseShape"),
    }


def test_validate_counts_two_thread_requirements_and_a_shape_that_targets_nothing(
    tmp_path, library
):
    counts = output(small(tmp_path, library, {"p.sysml": MEASURED}), "validate")[
        "focus_node_counts"
    ]
    assert set(counts) == PROFILE_SHAPES
    assert counts["https://example.org/weft/shapes#RequirementVerificationMethodShape"] == 2
    assert counts["https://example.org/weft/shapes#ComponentBearerShape"] == 0


def test_validate_applies_the_project_policy_and_counts_no_member_of_an_or_list(tmp_path, library):
    validated = output(policy_project(tmp_path, library, POLICY), "validate")
    policy = "https://example.org/weft/service-test/policy#"
    counts = validated["focus_node_counts"]
    assert set(counts) == PROFILE_SHAPES | {
        f"{policy}{name}" for name in ("AbsentShape", "ShortNamedShape", "EitherShape")
    }
    assert counts[f"{policy}AbsentShape"] == 0
    assert counts[f"{policy}EitherShape"] == 2
    assert sorted(validated["infos"]) == validated["infos"]
    assert len(validated["infos"]) == 2
    assert all(
        info.startswith("Info: A requirement has a declared short name.; focus=")
        for info in validated["infos"]
    )
    assert {result["severity"] for result in validated["results"]} == {"Warning"}
    assert validated["passed"] is True


def test_validate_gives_the_untargeted_nodes_count_and_severity(tmp_path, library):
    untargeted = output(small(tmp_path, library, {"p.sysml": MEASURED}), "validate")["untargeted"]
    assert untargeted["count"] > 0
    assert untargeted["severity"] == "Info"


def test_validate_refuses_a_shape_whose_targets_cannot_be_evaluated(tmp_path, library):
    refused = refusal(policy_project(tmp_path, library, UNPROJECTED_TARGET), "validate")
    assert "https://example.org/weft/service-test/policy#UnprojectedTargetShape" in refused
    assert "the shapes cannot be applied" not in refused


UNLOADABLE = {
    "a count that is not an integer": (
        b"ex:CountShape a sh:NodeShape ; sh:targetClass sysml:RequirementUsage ;\n"
        b'    sh:property [ sh:path tk:declaredShortName ; sh:minCount "one" ] .\n',
        "ConstraintLoadError: MinCountConstraintComponent sh:minCount must be a literal",
    ),
    "a SPARQL constraint that does not parse": (
        b"ex:QueryShape a sh:NodeShape ; sh:targetClass sysml:RequirementUsage ;\n"
        b"    sh:sparql [ a sh:SPARQLConstraint ;\n"
        b'        sh:select "SELECT $this WHERE { $this ?p }" ] .\n',
        "ParseException: Expected SelectQuery",
    ),
}


@pytest.mark.parametrize("case", UNLOADABLE)
def test_validate_refuses_a_policy_shape_pyshacl_cannot_load_and_states_why(
    tmp_path, library, case, caplog
):
    shape, reason = UNLOADABLE[case]
    policy = POLICY.split(b"\n\n")[0] + b"\n\n" + shape
    refused = refusal(policy_project(tmp_path, library, policy), "validate")
    assert f"the shapes cannot be applied to the working tree: {reason}" in refused
    assert [
        record.exc_info is not None
        for record in caplog.records
        if record.name == "weft.service" and record.levelname == "WARNING"
    ] == [True]


VIOLATING_POLICY = POLICY.split(b"\n\n")[0] + (
    b"""
ex:UnnamedShape a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:property [
        sh:path tk:declaredShortName ;
        sh:maxCount 0 ;
        sh:message "A requirement has a declared short name." ;
    ] .

ex:AlternativeShape a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:property [
        sh:path [ sh:alternativePath ( tk:declaredShortName tk:declaredName ) ] ;
        sh:maxCount 0 ;
        sh:severity sh:Warning ;
        sh:message "A requirement has a declared name or short name." ;
    ] .
"""
)


def policed(tmp_path, library, policy):
    """Return a project whose branch ``main`` records ``MEASURED`` and ``policy`` as its
    policy shapes in one commit."""
    checkout = repository(
        tmp_path / "checkout",
        {
            "weft.toml": SMALL_CONFIGURATION
            + b'shapes = ["policy/*.ttl"]\n\n[branch.main]\ncurrent = true\n',
            "policy/project.ttl": policy,
            "models/p.sysml": MEASURED,
        },
    )
    git(checkout, "symbolic-ref", "HEAD", "refs/heads/main")
    git(checkout, "commit", "-q", "-m", "Add P and its policy")
    return Project(checkout, checkout / "weft.toml", ("models/*.sysml",), library)


def test_validate_refuses_a_policy_shape_pyshacl_cannot_load_on_a_ref(tmp_path, library):
    shape, reason = UNLOADABLE["a count that is not an integer"]
    policy = POLICY.split(b"\n\n")[0] + b"\n\n" + shape
    refused = refusal(policed(tmp_path, library, policy), "validate", {"ref": "main"})
    assert f"the shapes cannot be applied to refs/heads/main: {reason}" in refused


OWNERS_POLICY = POLICY.split(b"\n\n")[0] + (
    b"""
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

ex:NestedShape a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:property [
        sh:path rdf:type ;
        sh:property [ sh:path tk:noSuchProperty ; sh:minCount 1 ; sh:message "nested" ] ;
    ] .

ex:A a sh:NodeShape ; sh:targetClass sysml:StateUsage ; sh:property _:shared .
ex:Z a sh:NodeShape ; sh:targetClass sysml:RequirementUsage ; sh:property _:shared .
_:shared sh:path tk:declaredShortName ; sh:maxCount 0 ; sh:message "shared" .

ex:AAA rdfs:seeAlso _:seen .
ex:Y a sh:NodeShape ; sh:targetClass sysml:RequirementUsage ; sh:property _:seen .
_:seen sh:path tk:declaredShortName ; sh:maxCount 0 ; sh:message "seen" .
"""
)


def test_validate_names_the_one_shape_whose_property_chain_reaches_a_blank_shape(tmp_path, library):
    validated = output(policy_project(tmp_path, library, OWNERS_POLICY), "validate")
    policy = f"{SERVICE_BASE}policy#"
    owners = {
        message: {
            result["shape"] for result in validated["results"] if result["message"] == message
        }
        for message in ("nested", "shared", "seen")
    }
    assert owners == {
        "nested": {f"{policy}NestedShape"},
        "shared": {None},
        "seen": {f"{policy}Y"},
    }


RULES_POLICY = b"""@prefix ex: <https://example.org/weft/service-test/policy#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix sysml: <https://www.omg.org/spec/SysML/20250201/> .
@prefix tk: <https://example.org/weft/toolkit-vocab#> .

ex:RuledShape a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:rule
        [ a sh:TripleRule ; sh:subject sh:this ; sh:predicate ex:first ; sh:object true ] ,
        [ a sh:TripleRule ; sh:subject sh:this ; sh:predicate ex:second ; sh:object true ] ,
        ex:SharedRule .

ex:SharedRule a sh:TripleRule ; sh:subject sh:this ; sh:predicate ex:shared ; sh:object true .

ex:OuterShape a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:rule ex:SharedRule ;
    sh:property [
        sh:path tk:declaredName ;
        sh:rule [ a sh:TripleRule ; sh:subject sh:this ; sh:predicate ex:third ; sh:object true ] ;
    ] .
"""


def membrane_rule_counts(records):
    return [
        record.args[0]
        for record in records
        if record.name == "holonic._membrane" and record.levelno == logging.WARNING
    ]


def test_validate_counts_the_rules_holonic_does_not_run(tmp_path, library, caplog):
    project = policy_project(tmp_path, library, RULES_POLICY)
    with caplog.at_level(logging.WARNING, logger="holonic"):
        validated = service.validation(project)
    policy = f"{SERVICE_BASE}policy#"
    assert validated.rules_not_run == {
        "count": 4,
        "shapes": [f"{policy}OuterShape", f"{policy}RuledShape"],
    }
    assert membrane_rule_counts(caplog.records) == [4]


def test_validate_counts_no_rule_for_shapes_without_one(tmp_path, library, caplog):
    project = small(tmp_path, library, {"p.sysml": MEASURED})
    with caplog.at_level(logging.WARNING, logger="holonic"):
        validated = service.validation(project)
    assert validated.rules_not_run == {"count": 0, "shapes": []}
    assert membrane_rule_counts(caplog.records) == []


def test_validate_fails_a_ref_whose_policy_gives_a_violation_and_orders_the_results(
    tmp_path, library
):
    validated = output(policed(tmp_path, library, VIOLATING_POLICY), "validate", {"ref": "main"})
    violations = [result for result in validated["results"] if result["severity"] == "Violation"]
    assert violations == [
        {
            "severity": "Violation",
            "shape": f"{SERVICE_BASE}policy#UnnamedShape",
            "focus_node": f"{SERVICE_BASE}requirement/{name}",
            "path": "https://example.org/weft/toolkit-vocab#declaredShortName",
            "value": None,
            "message": "A requirement has a declared short name.",
        }
        for name in ("R-1", "R-2")
    ]
    alternatives = [
        result
        for result in validated["results"]
        if result["shape"] == f"{SERVICE_BASE}policy#AlternativeShape"
    ]
    assert [(result["severity"], result["path"]) for result in alternatives] == [
        ("Warning", None),
        ("Warning", None),
    ]
    assert len(validated["results"]) > len(violations) + len(alternatives)
    assert validated["results"] == sorted(
        validated["results"],
        key=lambda result: (
            ["Violation", "Warning"].index(result["severity"]),
            result["shape"],
            result["focus_node"],
            result["path"] or "",
            result["value"] or "",
            result["message"],
        ),
    )
    assert (validated["passed"], validated["conforms"], validated["health"]) == (
        False,
        False,
        "compromised",
    )
    assert validated["untargeted"]["severity"] == "Info"


def untargeted_policy(severity):
    return (
        POLICY.split(b"\n\n")[0]
        + (
            f"""
@prefix cga: <urn:holonic:ontology:> .

<{SERVICE_BASE}holon/branch/main> cga:untargetedTypeSeverity {severity} .
"""
        ).encode()
    )


@pytest.mark.parametrize(
    ("declared", "severity"),
    [
        ("sh:Violation", "Violation"),
        ("sh:Warning", "Warning"),
        ("sh:Info", "Info"),
        ("ex:Severe", "Violation"),
    ],
)
def test_validate_gives_the_untargeted_severity_a_ref_declares(
    tmp_path, library, declared, severity
):
    project = policed(tmp_path, library, untargeted_policy(declared))
    validated = output(project, "validate", {"ref": "main"})
    assert validated["untargeted"]["count"] > 0
    assert validated["untargeted"]["severity"] == severity
    assert {result["severity"] for result in validated["results"]} == {"Warning"}
    assert validated["passed"] is (severity != "Violation")
    assert validated["health"] == ("compromised" if severity == "Violation" else "weakened")


def test_validate_refuses_a_ref_whose_policy_declares_two_untargeted_severities(tmp_path, library):
    policy = (
        untargeted_policy("sh:Info")
        + (
            f"<{SERVICE_BASE}holon/branch/main> cga:untargetedTypeSeverity sh:Violation .\n"
        ).encode()
    )
    refused = refusal(policed(tmp_path, library, policy), "validate", {"ref": "main"})
    assert "the shapes cannot be applied to refs/heads/main: ValueError: " in refused
    assert "declares 2 values of cga:untargetedTypeSeverity" in refused


CURRENT_MAIN = b"\n[branch.alpha]\n\n[branch.main]\ncurrent = true\n\n[branch.zeta]\n"


def working_tree_validated(tmp_path, library, refs, declarations):
    """Return ``validate`` on the working tree of a project on ``MEASURED`` whose
    configuration records ``refs`` and whose policy declares each untargeted severity
    of ``declarations``, a map from a holon's path under the project base to a term."""
    policy = POLICY.split(b"\n\n")[0] + b"\n@prefix cga: <urn:holonic:ontology:> .\n\n"
    for holon, severity in declarations.items():
        policy += f"<{SERVICE_BASE}{holon}> cga:untargetedTypeSeverity {severity} .\n".encode()
    checkout = repository(
        tmp_path / "checkout",
        {
            "weft.toml": SMALL_CONFIGURATION + b'shapes = ["policy/*.ttl"]\n' + refs,
            "policy/project.ttl": policy,
            "models/p.sysml": MEASURED,
        },
    )
    project = Project(checkout, checkout / "weft.toml", ("models/*.sysml",), library)
    validated = output(project, "validate")
    assert (checkout / "policy" / "project.ttl").read_bytes() == policy
    assert "holon/working-tree" not in json.dumps(validated)
    return validated


def assert_untargeted_agrees(validated, severity):
    assert validated["untargeted"]["count"] > 0
    assert validated["untargeted"]["severity"] == severity
    assert {result["severity"] for result in validated["results"]} == {"Warning"}
    assert validated["passed"] is (severity != "Violation")
    assert validated["health"] == ("compromised" if severity == "Violation" else "weakened")


@pytest.mark.parametrize(
    ("refs", "declarations", "severity"),
    [
        (CURRENT_MAIN, {"holon/branch/main": "sh:Violation"}, "Violation"),
        (CURRENT_MAIN, {"holon/branch/main": "sh:Warning"}, "Warning"),
        (
            CURRENT_MAIN,
            {"holon/branch/alpha": "sh:Violation", "holon/branch/zeta": "sh:Violation"},
            "Info",
        ),
        (b"", {"holon/branch/main": "sh:Violation"}, "Info"),
    ],
    ids=["current-violation", "current-warning", "not-current", "no-ref"],
)
def test_the_working_tree_takes_the_untargeted_severity_of_the_current_ref(
    tmp_path, library, refs, declarations, severity
):
    validated = working_tree_validated(tmp_path, library, refs, declarations)
    assert_untargeted_agrees(validated, severity)


def two_severities(tmp_path, library, more=b""):
    """A project on ``MEASURED`` whose policy declares ``sh:Info`` and ``sh:Violation``
    for the holon of ``main``, the current ref, followed by ``more``."""
    main = f"<{SERVICE_BASE}holon/branch/main> cga:untargetedTypeSeverity"
    policy = (
        POLICY.split(b"\n\n")[0]
        + b"\n@prefix cga: <urn:holonic:ontology:> .\n\n"
        + f"{main} sh:Info .\n{main} sh:Violation .\n".encode()
        + more
    )
    checkout = repository(
        tmp_path / "checkout",
        {
            "weft.toml": SMALL_CONFIGURATION + b'shapes = ["policy/*.ttl"]\n' + CURRENT_MAIN,
            "policy/project.ttl": policy,
            "models/p.sysml": MEASURED,
        },
    )
    return Project(checkout, checkout / "weft.toml", ("models/*.sysml",), library)


def test_validate_refuses_the_working_tree_when_the_current_ref_declares_two_untargeted_severities(
    tmp_path, library
):
    refused = refusal(two_severities(tmp_path, library), "validate")
    assert "the shapes cannot be applied to the working tree: " in refused
    assert "declares 2 values of cga:untargetedTypeSeverity" in refused
    assert f"{SERVICE_BASE}holon/branch/main" in refused
    assert "http://www.w3.org/ns/shacl#Info, http://www.w3.org/ns/shacl#Violation" in refused


def test_one_severity_for_the_working_trees_holon_precedes_two_for_the_current_refs(
    tmp_path, library
):
    declared = f"<{SERVICE_BASE}holon/working-tree> cga:untargetedTypeSeverity sh:Warning .\n"
    validated = output(two_severities(tmp_path, library, declared.encode()), "validate")
    assert_untargeted_agrees(validated, "Warning")


def test_a_severity_declared_for_the_working_trees_holon_precedes_the_current_refs(
    tmp_path, library
):
    from rdflib import Graph, URIRef
    from rdflib.namespace import SH

    from weft.configuration import read_configuration
    from weft.holons import CGA

    declarations = {"holon/branch/main": "sh:Violation", "holon/working-tree": "sh:Warning"}
    validated = working_tree_validated(tmp_path, library, CURRENT_MAIN, declarations)
    assert_untargeted_agrees(validated, "Warning")
    configuration = read_configuration(tmp_path / "checkout" / "weft.toml")
    holon = URIRef(f"{SERVICE_BASE}holon/working-tree")
    policy = Graph()
    policy.add(
        (URIRef(f"{SERVICE_BASE}holon/branch/main"), CGA.untargetedTypeSeverity, SH.Violation)
    )
    policy.add((holon, CGA.untargetedTypeSeverity, SH.Warning))
    restated = service.working_tree_policy(policy, SERVICE_BASE, configuration)
    assert restated is not None
    assert set(restated.objects(holon, CGA.untargetedTypeSeverity)) == {SH.Warning}


def test_validate_names_no_holon_for_the_working_tree_and_lists_untracked_sources(
    tmp_path, library, monkeypatch
):
    project = small(tmp_path, library, {"p.sysml": MEASURED})
    (project.root / "models" / "new.sysml").write_text("package N { part n : Nope; }\n")
    built = []
    original = service.build_version_holon

    def recording(base, holon, *arguments):
        built.append(holon)
        return original(base, holon, *arguments)

    monkeypatch.setattr(service, "build_version_holon", recording)
    validated = output(project, "validate")
    assert built == [f"{SERVICE_BASE}holon/working-tree"]
    assert (validated["holon"], validated["commit"], validated["configured_at"]) == (
        None,
        None,
        None,
    )
    assert validated["untracked"] == ["models/new.sysml"]
    assert "holon/working-tree" not in json.dumps(validated)


@pytest.fixture
def recorded(tmp_path, library):
    """A project whose tag ``v1`` holds ``MEASURED`` and no configuration, and whose
    branch ``main`` holds ``REMEASURED`` and the configuration that records both."""
    checkout = repository(tmp_path / "checkout", {"models/p.sysml": MEASURED})
    git(checkout, "symbolic-ref", "HEAD", "refs/heads/main")
    git(checkout, "commit", "-q", "-m", "Add R-1 and R-2")
    first = git(checkout, "rev-parse", "HEAD")
    git(checkout, "tag", "v1")
    (checkout / "models" / "p.sysml").write_bytes(REMEASURED)
    (checkout / "weft.toml").write_bytes(
        SMALL_CONFIGURATION
        + f'\n[branch.main]\ncurrent = true\n\n[tag.v1]\ncommit = "{first}"\n'.encode()
    )
    git(checkout, "add", "-A")
    git(checkout, "commit", "-q", "-m", "Give R-2 a method and configure the project")
    second = git(checkout, "rev-parse", "HEAD")
    project = Project(checkout, checkout / "weft.toml", ("models/*.sysml",), library)
    return project, first, second


def test_validate_derives_a_recorded_ref_and_only_that_ref(recorded, monkeypatch):
    from weft import versions

    project, first, second = recorded
    (project.root / "models" / "new.sysml").write_text("package N;\n")
    exported = []
    original = versions.export_texts

    def counting(texts, *arguments):
        exported.append(texts)
        return original(texts, *arguments)

    monkeypatch.setattr(versions, "export_texts", counting)
    tagged = output(project, "validate", {"ref": "v1"})
    assert len(exported) == 1
    assert (tagged["holon"], tagged["commit"], tagged["configured_at"]) == (
        f"{SERVICE_BASE}holon/tag/v1",
        first,
        None,
    )
    assert foci(tagged, METHOD_MESSAGE) == {f"{SERVICE_BASE}requirement/R-2"}
    assert tagged["untracked"] == []
    branch = output(project, "validate", {"ref": "refs/heads/main"})
    assert (branch["holon"], branch["commit"], branch["configured_at"]) == (
        f"{SERVICE_BASE}holon/branch/main",
        second,
        second,
    )
    assert foci(branch, METHOD_MESSAGE) == set()


def test_validate_refuses_a_ref_the_configuration_does_not_record(recorded):
    project, _, _ = recorded
    refused = refusal(project, "validate", {"ref": "v2"})
    assert "'v2' is not a recorded ref" in refused
    assert "refs/tags/v1" in refused


def test_validate_passes_the_stand_in_models_working_tree_with_warnings(fprime):
    validated = output(fprime, "validate")
    assert validated["holon"] is None
    assert set(validated["focus_node_counts"]) == PROFILE_SHAPES
    assert validated["results"]
    assert {result["severity"] for result in validated["results"]} == {"Warning"}
    assert (validated["passed"], validated["conforms"], validated["health"]) == (
        True,
        False,
        "weakened",
    )
    assert validated["untargeted"]["count"] > 0


def test_the_working_tree_derives_what_a_commit_derives_from_the_same_text(tmp_path, library):
    from rdflib.compare import isomorphic

    from weft.configuration import RecordedRef, read_configuration
    from weft.versions import derive_version, derive_working_tree

    text = b"\xef\xbb\xbf" + MEASURED.replace(b"\n", b"\r\n")
    project = small(tmp_path, library, {"p.sysml": text})
    git(project.root, "commit", "-q", "-m", "Add P")
    commit = git(project.root, "rev-parse", "HEAD")
    configuration = read_configuration(project.configuration_file)
    working = derive_working_tree(project.root, project.patterns, library, configuration)
    version = derive_version(
        project.root,
        RecordedRef("branch", "main", None, True),
        commit,
        project.patterns,
        library,
        configuration,
        project.configuration_file,
    )
    assert working.policy is None
    assert isomorphic(working.normative, version.normative)


def test_a_version_holon_built_alone_registers_its_interior_and_policy_boundaries():
    from rdflib import Graph, Literal, URIRef
    from rdflib.compare import isomorphic
    from rdflib.namespace import RDFS

    from weft.holons import CGA, build_version_holon

    holon = f"{SERVICE_BASE}holon/working-tree"
    normative = Graph()
    normative.add((URIRef(f"{SERVICE_BASE}element/a"), RDFS.label, Literal("a")))
    policy = Graph()
    policy.add((URIRef(f"{SERVICE_BASE}policy#Shape"), RDFS.label, Literal("shape")))
    dataset = build_version_holon(SERVICE_BASE, holon, "working tree", normative, policy)
    registry = dataset.backend.get_graph(dataset.registry_iri)
    assert set(registry.objects(URIRef(holon), CGA.hasInterior)) == {URIRef(f"{holon}/interior")}
    assert set(registry.objects(URIRef(holon), CGA.hasBoundary)) == {
        URIRef(f"{SERVICE_BASE}holon/boundary/policy"),
        URIRef(f"{holon}/boundary/policy"),
    }
    assert set(dataset.backend.get_graph(f"{holon}/interior")) == set(normative)
    assert set(dataset.backend.get_graph(f"{holon}/boundary/policy")) == set(policy)
    assert isomorphic(
        dataset.backend.get_graph(f"{SERVICE_BASE}holon/boundary/policy"), profile.shapes()
    )
    assert set(registry.subjects(CGA.hasInterior, None)) == {URIRef(holon)}


WITHHELD = "dictionary-fa2fe56"


def tree_files(directory):
    """Every file under ``directory``, ``.git`` included, with its bytes."""
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


@pytest.fixture
def fprime_refs(fprime_clone, library):
    """The F Prime model in a clone whose tags are the refs its configuration records."""
    return Project(
        fprime_clone, fprime_clone / FPRIME_CONFIGURATION, FPRIME_PATTERNS, library, True
    )


@pytest.fixture(scope="module")
def captured_run(fprime_clone, library, tmp_path_factory):
    """The demonstration's step 6 through the service: the run's output and the clone's files
    before and after it."""
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv(service.CACHE_DIRECTORY_VARIABLE, str(tmp_path_factory.getbasetemp()))
    project = Project(
        fprime_clone, fprime_clone / FPRIME_CONFIGURATION, FPRIME_PATTERNS, library, True
    )
    before = tree_files(fprime_clone)
    ran = output(project, "run_intent", CAPTURED_REQUEST)
    after = tree_files(fprime_clone)
    monkeypatch.undo()
    return ran, before, after


@pytest.fixture(scope="module")
def withheld_run(fprime_clone, library, tmp_path_factory):
    """The demonstration's step 7 through the service, from a client on the legacy handshake."""
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv(service.CACHE_DIRECTORY_VARIABLE, str(tmp_path_factory.getbasetemp()))
    project = Project(
        fprime_clone, fprime_clone / FPRIME_CONFIGURATION, FPRIME_PATTERNS, library, True
    )
    ran = output(project, "run_intent", WITHHELD_REQUEST, HANDSHAKE_CLIENT, "legacy")
    monkeypatch.undo()
    return ran


def provenance_of(ran):
    from rdflib import Graph

    return Graph().parse(data=ran["provenance"], format="turtle")


def test_list_intents_gives_the_offered_intents_their_required_properties_and_the_refs(
    fprime_refs,
):
    listed_intents = output(fprime_refs, "list_intents")
    assert listed_intents["refs"] == [
        "refs/heads/main",
        "refs/tags/fprime-base",
        "refs/tags/fprime-capture",
        "refs/tags/fprime-measurement",
        "refs/tags/fprime-withheld",
    ]
    (task,) = listed_intents["intents"]
    shapes = "https://example.org/weft/intent/verification-task"
    assert (task["name"], task["label"], task["shape_graph"], task["focus_shape"]) == (
        "verification-task",
        "Verification task for a requirement",
        shapes,
        f"{shapes}#RequirementShape",
    )
    properties = {entry["shape"].rsplit("#", 1)[1]: entry for entry in task["properties"]}
    assert len(properties) == 15
    shapes_listed = [entry["shape"] for entry in task["properties"]]
    assert shapes_listed == sorted(shapes_listed)
    assert properties["EntryShape"] == {
        "shape": f"{shapes}#EntryShape",
        "path": (
            "^<https://example.org/weft/projection-vocab#requirement>"
            "/<https://example.org/weft/projection-vocab#satisfiedBy>"
            "/^<https://example.org/weft/dictionary-vocab#definedBy>"
        ),
        "min_count": 1,
        "has_value": [],
        "severity": "Violation",
        "messages": ["The satisfying component defines no dictionary entry."],
    }
    assert properties["RequirementTypeShape"]["has_value"] == [
        "https://example.org/weft/projection-vocab#Requirement"
    ]
    assert properties["RequirementTextShape"]["min_count"] is None
    assert properties["RequirementTextShape"]["messages"] == []
    required = {name for name, entry in properties.items() if entry["min_count"]}
    assert required == {
        "RequirementShortNameShape",
        "RequirementMethodShape",
        "ClaimShape",
        "ComponentShape",
        "EntryShape",
    }


def test_list_intents_gives_a_severity_a_property_shape_declares(monkeypatch, fprime_refs):
    from rdflib import URIRef
    from rdflib.namespace import SH

    from weft import intent

    definitions = intent.shipped_definitions()
    task = definitions["verification-task"]
    text = URIRef(f"{task.iri}#RequirementTextShape")
    task.shapes.add((text, SH.severity, SH.Warning))
    monkeypatch.setattr(service, "shipped_definitions", lambda: definitions)
    (listed_task,) = output(fprime_refs, "list_intents")["intents"]
    severities = {entry["shape"]: entry["severity"] for entry in listed_task["properties"]}
    assert severities[str(text)] == "Warning"
    assert set(severities.values()) == {"Violation", "Warning"}


def test_list_intents_refuses_an_intent_weft_does_not_ship(tmp_path, library):
    configuration = SMALL_CONFIGURATION + b"\n[intent.no-such-intent]\n"
    checkout = repository(tmp_path / "checkout", {"weft.toml": configuration})
    project = Project(checkout, checkout / "weft.toml", ("models/*.sysml",), library)
    refused = refusal(project, "list_intents")
    assert 'intent."no-such-intent"' in refused
    assert "verification-task" in refused


def test_a_run_on_a_recorded_ref_returns_the_content_the_shape_reaches(captured_run):
    from rdflib import Graph, URIRef

    from weft.test._fprime import DROP_COUNT_CHANNELS
    from weft.vocabulary import DICTIONARY, PROJECTION

    ran, _, _ = captured_run
    assert ran["intent"] == "verification-task"
    assert ran["ref"] == "refs/tags/fprime-capture"
    assert ran["focus"] == SVC_COMQUEUE_013
    assert (ran["passed"], ran["health"], ran["findings"], ran["denial"]) == (
        True,
        "intact",
        [],
        None,
    )
    assert "@prefix proj: <https://example.org/weft/projection-vocab#> ." in ran["content"]
    assert "@prefix dict: <https://example.org/weft/dictionary-vocab#> ." in ran["content"]
    content = Graph().parse(data=ran["content"], format="turtle")
    channels = {
        str(content.value(entry, DICTIONARY.name))
        for entry in content.subjects(DICTIONARY.definedBy, None)
    }
    assert DROP_COUNT_CHANNELS <= channels
    assert (URIRef(SVC_COMQUEUE_013), PROJECTION.verificationMethod, PROJECTION.test) in content


def test_a_successful_runs_provenance_names_the_agent_and_the_commit(captured_run):
    from rdflib import Literal, Namespace, URIRef

    from weft.vocabulary import MODEL

    ran, _, _ = captured_run
    agent = "https://example.org/weft/fprime-comccsds/agent/weft-tests%2F1%2E0"
    assert ran["agent"] == {"iri": agent, "name": "weft-tests", "version": "1.0"}
    assert ran["commit"] == FPRIME_CAPTURE_COMMIT
    assert "@prefix prov: <http://www.w3.org/ns/prov#> ." in ran["provenance"]
    assert "@prefix mdl: <https://example.org/weft/model-vocab#> ." in ran["provenance"]
    record = provenance_of(ran)
    rows = record.query(
        """SELECT ?activity WHERE {
          ?activity a prov:Activity .
          { ?activity prov:wasAssociatedWith ?agent }
          UNION { ?activity prov:qualifiedAssociation/prov:agent ?agent }
        }""",
        initNs={"prov": Namespace("http://www.w3.org/ns/prov#")},
        initBindings={"agent": URIRef(agent)},
    )
    assert len({row.activity for row in rows}) == 4
    version = URIRef("https://example.org/weft/fprime-comccsds/holon/tag/fprime-capture")
    assert record.value(version, MODEL.commit) == Literal(FPRIME_CAPTURE_COMMIT)
    assert record.value(version, MODEL.refName) == Literal("refs/tags/fprime-capture")


def test_a_run_writes_no_file_in_the_checkout(captured_run):
    _, before, after = captured_run
    assert before == after


def test_a_run_on_a_ref_no_dictionary_is_paired_with_names_the_missing_property(withheld_run):
    from rdflib import URIRef

    ran = withheld_run
    assert (ran["ref"], ran["commit"]) == ("refs/tags/fprime-withheld", FPRIME_CAPTURE_COMMIT)
    assert (ran["passed"], ran["health"], ran["content"], ran["denial"]) == (
        False,
        "compromised",
        None,
        None,
    )
    (violation,) = [finding for finding in ran["findings"] if finding["severity"] == "Violation"]
    assert violation == {
        "severity": "Violation",
        "shape": "https://example.org/weft/intent/verification-task#EntryShape",
        "focus_node": SVC_COMQUEUE_013,
        "path": (
            "^<https://example.org/weft/projection-vocab#requirement>"
            "/<https://example.org/weft/projection-vocab#satisfiedBy>"
            "/^<https://example.org/weft/dictionary-vocab#definedBy>"
        ),
        "message": "The satisfying component defines no dictionary entry.",
    }
    plans = {
        str(plan)
        for plan in provenance_of(ran).objects(None, URIRef("http://www.w3.org/ns/prov#hadPlan"))
    }
    template = "https://example.org/weft/fprime-comccsds/holon/model/template/verification-task"
    assert plans == {f"{template}/tag/fprime-withheld"}


def test_a_client_on_the_legacy_handshake_is_named_by_its_initialize_request(withheld_run):
    from rdflib import URIRef
    from rdflib.namespace import PROV

    agent = "https://example.org/weft/fprime-comccsds/agent/claude-code%2F2%2E1%2E341"
    assert withheld_run["agent"] == {"iri": agent, "name": "claude-code", "version": "2.1.341"}
    assert (None, PROV.wasAssociatedWith, URIRef(agent)) in provenance_of(withheld_run)


def test_a_run_reports_a_warning_finding_and_returns_the_content(monkeypatch, fprime_refs):
    from rdflib import URIRef
    from rdflib.namespace import SH

    from weft import intent

    definitions = intent.shipped_definitions()
    task = definitions["verification-task"]
    entry = URIRef(f"{task.iri}#EntryShape")
    task.shapes.add((entry, SH.severity, SH.Warning))
    monkeypatch.setattr(service, "shipped_definitions", lambda: definitions)
    ran = output(fprime_refs, "run_intent", WITHHELD_REQUEST)
    (finding,) = ran["findings"]
    assert (finding["severity"], finding["shape"]) == ("Warning", str(entry))
    assert (ran["passed"], ran["health"], ran["denial"]) == (True, "weakened", None)
    assert ran["content"] is not None


def test_a_run_without_a_focus_is_refused_and_names_the_focus_shape(fprime_refs):
    request = {key: value for key, value in CAPTURED_REQUEST.items() if key != "focus"}
    refused = refusal(fprime_refs, "run_intent", request)
    assert "no focus was given" in refused
    assert "https://example.org/weft/intent/verification-task#RequirementShape" in refused


def test_a_run_on_a_ref_the_configuration_does_not_record_is_refused(fprime_refs):
    refused = refusal(fprime_refs, "run_intent", {**CAPTURED_REQUEST, "ref": "fprime-other"})
    assert "'fprime-other' is not a recorded ref" in refused
    assert "refs/tags/fprime-capture" in refused


def test_a_run_of_an_intent_the_model_does_not_offer_is_refused(fprime_refs):
    refused = refusal(fprime_refs, "run_intent", {**CAPTURED_REQUEST, "intent": "status"})
    assert refused.endswith("the model offers no intent 'status'; it offers ['verification-task']")


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_a_run_from_a_client_the_sdk_names_by_default_is_refused(fprime_refs, mode):
    refused = refusal(fprime_refs, "run_intent", CAPTURED_REQUEST, None, mode)
    assert "the client 'mcp'" in refused
    assert "configure the client's name" in refused
    assert service.CLIENT_INFO_KEY == mcp.types.CLIENT_INFO_META_KEY


def test_a_run_of_an_intent_the_configuration_does_not_offer_is_refused(tmp_path, library):
    checkout = repository(tmp_path / "checkout", {"weft.toml": SMALL_CONFIGURATION})
    project = Project(checkout, checkout / "weft.toml", ("models/*.sysml",), library)
    refused = refusal(project, "run_intent", CAPTURED_REQUEST)
    assert refused.endswith("the model offers no intent 'verification-task'; it offers []")


@pytest.mark.parametrize(
    ("main", "refused"),
    [
        (None, "no file at {commit} under {root} matches ['models/*.sysml']"),
        (
            b"package P {\n\trequirement <'R-1'> r;\n\trequirement <'R-1'> s;\n}\n",
            "requirement short names declared twice:",
        ),
    ],
)
def test_a_run_is_refused_when_another_recorded_ref_does_not_derive(
    tmp_path, library, main, refused
):
    checkout = repository(
        tmp_path / "checkout",
        {
            "weft.toml": SMALL_CONFIGURATION
            + b'repository = "https://example.org/service-test.git"\n'
            + b"\n[branch.main]\ncurrent = true\n\n[branch.feature]\n"
            + b"\n[intent.verification-task]\n",
            **({} if main is None else {"models/p.sysml": main}),
        },
    )
    git(checkout, "checkout", "-q", "-b", "main")
    git(checkout, "commit", "-q", "-m", "main")
    commit = git(checkout, "rev-parse", "HEAD")
    git(checkout, "checkout", "-q", "-b", "feature")
    (checkout / "models").mkdir(exist_ok=True)
    (checkout / "models" / "p.sysml").write_bytes(b"package P {\n\trequirement <'R-1'> r;\n}\n")
    git(checkout, "add", "-A")
    git(checkout, "commit", "-q", "-m", "feature")
    project = Project(checkout, checkout / "weft.toml", ("models/*.sysml",), library)
    request = {"intent": "verification-task", "ref": "feature", "focus": "R-1"}
    assert refused.format(commit=commit, root=checkout) in refusal(project, "run_intent", request)


NAMELESS = [
    None,
    {},
    "weft-tests",
    {"name": "weft-tests"},
    {"version": "1.0"},
    {"name": " ", "version": "1.0"},
    {"name": "weft-tests", "version": ""},
    {"name": "weft-tests", "version": "  "},
    {"name": "weft-tests", "version": 1},
]


@pytest.mark.parametrize("info", NAMELESS)
@pytest.mark.parametrize("meta_info", NAMELESS)
def test_a_request_whose_meta_and_handshake_name_no_client_is_refused(meta_info, info):
    meta = None if meta_info is None else {service.CLIENT_INFO_KEY: meta_info}
    with pytest.raises(service.ServiceError, match="configure the MCP client's name and version"):
        service.client_agent(meta, info)


def test_a_client_is_named_by_its_meta_before_its_handshake():
    meta = {service.CLIENT_INFO_KEY: {"name": "claude-code", "version": "2.1.0", "title": "x"}}
    handshake = {"name": "other", "version": "9"}
    assert service.client_agent(meta, handshake) == ("claude-code", "2.1.0")
    assert service.client_agent(meta) == ("claude-code", "2.1.0")
    assert service.client_agent({}, handshake) == ("other", "9")
    assert service.client_agent(None, handshake) == ("other", "9")
    nameless = {service.CLIENT_INFO_KEY: {"name": "claude-code"}}
    assert service.client_agent(nameless, handshake) == ("other", "9")


@pytest.mark.parametrize(
    ("meta", "handshake"),
    [
        ({service.CLIENT_INFO_KEY: {"name": "mcp", "version": "0.1.0"}}, None),
        (None, {"name": "mcp", "version": "0.1.0"}),
        (
            {service.CLIENT_INFO_KEY: {"name": "mcp", "version": "0.1.0"}},
            {"name": "x", "version": "1"},
        ),
    ],
)
def test_a_client_named_as_an_sdk_names_one_by_default_is_refused(meta, handshake):
    with pytest.raises(service.ServiceError, match="the client 'mcp'"):
        service.client_agent(meta, handshake)


def focus_version(*names):
    from rdflib import Graph, Literal, URIRef

    from weft.configuration import Configuration, RecordedRef
    from weft.holons import Version
    from weft.projection import Projection
    from weft.vocabulary import TOOLKIT_PROPERTY

    graph = Graph()
    for iri, term, name in names:
        graph.add((URIRef(iri), TOOLKIT_PROPERTY[term], Literal(name)))
    tag = RecordedRef("tag", "v1", "b" * 40)
    configuration = Configuration(SERVICE_BASE, refs=(tag,))
    return Version(tag, "b" * 40, graph, Projection(Graph(), Graph(), []), configuration, None)


NAMED_REQUIREMENTS = (
    ("https://example.org/r1", "declaredShortName", "R-1"),
    ("https://example.org/r1", "qualifiedName", "Requirements::r1"),
    ("https://example.org/r2", "qualifiedName", "Requirements::r2"),
    ("https://example.org/p", "declaredShortName", "REQ"),
    ("https://example.org/p", "qualifiedName", "Requirements"),
    ("urn:x::y", "qualifiedName", "Other"),
    ("https://example.org/r4", "qualifiedName", "Requirements::'~r4'"),
    ("https://example.org/r5", "qualifiedName", "Requirements::r5"),
    ("https://example.org/r5", "declaredShortName", "R'5\\"),
)


@pytest.mark.parametrize(
    ("focus", "element"),
    [
        ("R-1", "https://example.org/r1"),
        ("Requirements::r1", "https://example.org/r1"),
        ("Requirements::'R-1'", "https://example.org/r1"),
        ("REQ::r1", "https://example.org/r1"),
        ("'REQ'::'R-1'", "https://example.org/r1"),
        ("Requirements", "https://example.org/p"),
        ("https://example.org/r2", "https://example.org/r2"),
        ("Requirements::'~r4'", "https://example.org/r4"),
        ("Requirements::~r4", "https://example.org/r4"),
        ("Requirements::'R\\'5\\\\'", "https://example.org/r5"),
        ("'R\\'5\\\\'", "https://example.org/r5"),
    ],
)
def test_a_focus_is_a_short_name_a_qualified_name_or_an_iri(focus, element):
    assert service.focus_element(focus_version(*NAMED_REQUIREMENTS), focus) == element


@pytest.mark.parametrize(
    "focus",
    [
        "R-3",
        "'R-3\\'",
        "Requirements::r3",
        "REQ::r3",
        "Other::'R-1'",
        "r1::Requirements",
        "x:R-1",
        "https://example.org/r9",
        "urn:x::y",
        "r1",
    ],
)
def test_a_focus_that_names_no_element_of_the_ref_is_refused(focus):
    message = f"{focus!r} is not the declared short name or qualified name of an element of "
    with pytest.raises(service.ServiceError, match=re.escape(message)):
        service.focus_element(focus_version(*NAMED_REQUIREMENTS), focus)


@pytest.mark.parametrize(
    ("escape", "character"),
    [("b", "\b"), ("t", "\t"), ("n", "\n"), ("f", "\f"), ("r", "\r"), ('"', '"')],
)
def test_a_quoted_segment_reads_each_escape_the_toolkit_writes(escape, character):
    version = focus_version(
        ("https://example.org/r1", "qualifiedName", "Requirements::r1"),
        ("https://example.org/r1", "declaredShortName", f"R{character}1"),
    )
    for focus in (f"'R\\{escape}1'", f"Requirements::'R\\{escape}1'"):
        assert service.focus_element(version, focus) == "https://example.org/r1", focus


def test_a_quoted_segment_with_an_escape_the_toolkit_does_not_accept_is_refused():
    version = focus_version(
        ("https://example.org/r1", "qualifiedName", "Requirements::'a\\\\qb'"),
        ("https://example.org/r1", "declaredShortName", "aqb"),
    )
    for focus in ("'a\\qb'", "Requirements::'a\\qb'"):
        with pytest.raises(service.ServiceError, match=re.escape("holds the escape \\q")):
            service.focus_element(version, focus)


def test_a_segment_may_be_the_short_name_of_any_element_its_prefix_names():
    version = focus_version(
        ("https://example.org/p1", "qualifiedName", "Requirements"),
        ("https://example.org/p1", "declaredShortName", "REQ"),
        ("https://example.org/p2", "qualifiedName", "Requirements"),
        ("https://example.org/p2", "declaredShortName", "PKG"),
        ("https://example.org/r1", "qualifiedName", "Requirements::r1"),
    )
    for focus in ("REQ::r1", "PKG::r1"):
        assert service.focus_element(version, focus) == "https://example.org/r1", focus


def test_a_focus_that_names_several_elements_is_refused():
    version = focus_version(
        ("https://example.org/r1", "declaredShortName", "R-1"),
        ("https://example.org/r2", "qualifiedName", "R-1"),
    )
    with pytest.raises(service.ServiceError, match=re.escape("'R-1' names 2 elements of")):
        service.focus_element(version, "R-1")


def test_a_focus_on_the_fprime_model_resolves_by_qualified_name_or_is_refused(fprime_graph):
    version = focus_version()._replace(normative=fprime_graph)
    for focus in (
        "SVC-COMQUEUE-013",
        "ComQueueRequirements::reportDropCounts",
        "ComQueueRequirements::'SVC-COMQUEUE-013'",
        "ComQueueRequirements::SVC-COMQUEUE-013",
        SVC_COMQUEUE_013,
    ):
        assert service.focus_element(version, focus) == SVC_COMQUEUE_013, focus
    conjugated = service.focus_element(version, "Fw::Com::'~Com'")
    assert conjugated.startswith("https://example.org/weft/fprime-fw/element/")
    assert service.focus_element(version, "Fw::Com::~Com") == conjugated
    with pytest.raises(service.ServiceError, match="'ComQueueRequirements::reportDropCountz' is"):
        service.focus_element(version, "ComQueueRequirements::reportDropCountz")


def test_a_focus_is_resolved_in_the_selected_ref(fprime_refs):
    refused = refusal(fprime_refs, "run_intent", {**CAPTURED_REQUEST, "ref": "fprime-base"})
    assert refused.endswith(
        "'SVC-COMQUEUE-013' is not the declared short name or qualified name of an element of "
        "refs/tags/fprime-base, nor the IRI of one"
    )


def test_a_run_whose_input_the_configuration_closes_returns_the_denial_and_no_content(
    tmp_path, library
):
    checkout = clone(tmp_path)
    path = checkout / FPRIME_CONFIGURATION
    text = path.read_text(encoding="utf-8")
    assert "[intent.verification-task]\n" in text
    path.write_text(
        text.replace(
            "[intent.verification-task]\n",
            f'[intent.verification-task]\nclosed = ["{WITHHELD}"]\n',
        ),
        encoding="utf-8",
    )
    project = Project(checkout, path, FPRIME_PATTERNS, library, True)
    ran = output(project, "run_intent", CAPTURED_REQUEST)
    model = "https://example.org/weft/fprime-comccsds/holon/model"
    assert ran["denial"] == {
        "template": f"{model}/template/verification-task/source/{WITHHELD}",
        "source": f"https://example.org/weft/fprime-comccsds/holon/source/{WITHHELD}",
    }
    assert (ran["passed"], ran["health"], ran["findings"], ran["content"]) == (
        False,
        None,
        [],
        None,
    )
    assert ran["commit"] == FPRIME_CAPTURE_COMMIT


MODEL_TABLE = b'\n[model]\nsources = ["models/*.sysml"]\n'


def configured(tmp_path, library, files, table=MODEL_TABLE):
    """Return a project that leaves its sources and its profile use to ``weft.toml``."""
    checkout = repository(
        tmp_path / "checkout", {"weft.toml": SMALL_CONFIGURATION + table, **files}
    )
    return Project(checkout, checkout / "weft.toml", None, library, None)


def test_a_project_without_options_reads_its_sources_from_the_model_table(tmp_path, library):
    project = configured(
        tmp_path, library, {"models/p.sysml": b"package P;\n", "other/q.sysml": b"package Q {\n"}
    )
    assert output(project, "check")["passed"] is True
    (project.root / "weft.toml").write_bytes(
        SMALL_CONFIGURATION + b'\n[model]\nsources = ["other/*.sysml"]\n'
    )
    checked = output(project, "check")
    assert checked["passed"] is False
    assert {finding["span"]["path"] for finding in checked["findings"]} == {"other/q.sysml"}


def test_a_project_without_options_reads_its_profile_use_from_the_model_table(tmp_path, library):
    profiled = b"package P {\n    private import WeftProfile::*;\n}\n"
    project = configured(tmp_path, library, {"models/p.sysml": profiled})
    assert output(project, "check")["passed"] is False
    (project.root / "weft.toml").write_bytes(
        SMALL_CONFIGURATION + MODEL_TABLE + b"profile = true\n"
    )
    assert output(project, "check")["passed"] is True
    assert output(project, "validate")["passed"] is True


def test_a_project_without_options_or_a_model_table_names_the_setting(tmp_path, library):
    project = configured(tmp_path, library, {"models/p.sysml": b"package P;\n"}, b"")
    for tool in ("check", "validate", "list_intents"):
        assert "model.sources is not set, and no --sources is given" in refusal(project, tool)


def test_validate_reads_a_ref_with_the_model_table_of_its_commit(tmp_path, library):
    project = configured(
        tmp_path,
        library,
        {"models/p.sysml": MEASURED, "other/q.sysml": REMEASURED},
        MODEL_TABLE + b"\n[branch.main]\ncurrent = true\n",
    )
    git(project.root, "symbolic-ref", "HEAD", "refs/heads/main")
    git(project.root, "commit", "-q", "-m", "Select models")
    (project.root / "weft.toml").write_bytes(
        SMALL_CONFIGURATION
        + b'\n[model]\nsources = ["other/*.sysml"]\n\n[branch.main]\ncurrent = true\n'
    )
    assert foci(output(project, "validate"), METHOD_MESSAGE) == set()
    committed = output(project, "validate", {"ref": "main"})
    assert foci(committed, METHOD_MESSAGE) == {f"{SERVICE_BASE}requirement/R-2"}
    overridden = Project(project.root, project.configuration_file, ("other/*.sysml",), library)
    assert foci(output(overridden, "validate", {"ref": "main"}), METHOD_MESSAGE) == set()


def test_the_corpus_states_its_model_settings_and_checks_without_options(corpus):
    assert read_project(corpus.configuration_file)[1] == ModelSettings(("*.sysml",), True)
    project = Project(corpus.root, corpus.configuration_file, None, corpus.library, None)
    assert service.read_working_tree(project) == service.read_working_tree(corpus)
    assert output(project, "check")["passed"] is True
