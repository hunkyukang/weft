"""The measurement scripts of zwelz3/weft#127."""

import csv
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from weft.configuration import read_configuration
from weft.report import INVENTORIED, NO_RESULT, Labeled, Link, cell_value
from weft.test._checkout import ROOT, needs_checkout

pytestmark = needs_checkout

SOURCE = ROOT / "data" / "fprime-comccsds" / "source"
MAIN_INVENTORY = ROOT / "data" / "fprime-comccsds" / "trace" / "tests.csv"


@pytest.fixture(scope="module")
def measurement():
    spec = importlib.util.spec_from_file_location("measurement", ROOT / "scripts/measurement.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules[spec.name]


def inventory_names(path):
    with path.open(encoding="utf-8", newline="") as file:
        return [row["test"] for row in csv.DictReader(file)]


def test_the_stripped_test_source_keeps_every_test_and_no_tag_or_comment(measurement, tmp_path):
    written = measurement.write_stripped(tmp_path)
    assert [path.relative_to(tmp_path).as_posix() for path in written] == list(
        measurement.TEST_SOURCES
    )
    for path in measurement.TEST_SOURCES:
        original = (SOURCE / path).read_text(encoding="utf-8")
        stripped = (tmp_path / path).read_text(encoding="utf-8")
        assert "REQUIREMENT" not in stripped
        assert "COMMENT" not in stripped
        assert measurement.test_names(stripped) == measurement.test_names(original)
    main = (tmp_path / measurement.TEST_MAIN).read_text(encoding="utf-8")
    names = measurement.test_names(main)
    assert len(names) == len(set(names)) == 31
    assert names == inventory_names(MAIN_INVENTORY)
    original_lines = (SOURCE / measurement.TEST_MAIN).read_text(encoding="utf-8").splitlines()
    assert len(original_lines) - len(main.splitlines()) == 10
    assert sum(line.strip().startswith("REQUIREMENT(") for line in original_lines) == 5
    assert sum(line.strip().startswith("COMMENT(") for line in original_lines) == 5


def test_only_the_tags_and_comments_are_removed(measurement, tmp_path):
    measurement.write_stripped(tmp_path)
    for path in measurement.TEST_SOURCES:
        original = (SOURCE / path).read_text(encoding="utf-8").splitlines(keepends=True)
        kept = [
            line for line in original if not line.strip().startswith(("REQUIREMENT(", "COMMENT("))
        ]
        assert (tmp_path / path).read_text(encoding="utf-8") == "".join(kept)


def test_the_stripped_inventory_is_derived_from_the_stripped_source(measurement):
    stripped = measurement.stripped_sources()[measurement.TEST_MAIN]
    committed = measurement.STRIPPED_INVENTORY.read_text(encoding="utf-8")
    assert committed == measurement.inventory_table(stripped)
    with measurement.STRIPPED_INVENTORY.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["test"] for row in rows] == inventory_names(MAIN_INVENTORY)
    assert {row["requirements"] for row in rows} == {""}


@pytest.mark.parametrize(
    "text",
    [
        'TEST(A, B) {\n    run(); REQUIREMENT("X");\n}\n',
        'TEST(A, B) {\n    COMMENT(\n        "spans lines");\n}\n',
    ],
)
def test_a_tag_or_comment_that_is_not_a_line_of_its_own_is_refused(measurement, text):
    with pytest.raises(measurement.MeasurementError, match="keeps a REQUIREMENT or COMMENT"):
        measurement.strip_text(text)


def test_the_inputs_of_arms_b_c_and_d_hold_no_tag_comment_or_trace_table(measurement, tmp_path):
    record = measurement.read_record()
    manifest = measurement.assemble(tmp_path / "inputs", record, ["B", "C", "D"], None)
    assert set(manifest["arms"]) == {"B", "C", "D"}
    c = tmp_path / "inputs" / "C" / "workdir"
    stripped = measurement.stripped_sources()
    documents = sorted(f"documents/{path}" for path in measurement.TEST_SOURCES)
    assert sorted(manifest["arms"]["B"]["files"]) == sorted(
        ["workdir/Svc/ComQueue/docs/sdd.md", *documents]
    )
    assert sorted(name for name in manifest["arms"]["C"]["files"] if "workdir/" not in name) == (
        documents
    )
    assert sorted(manifest["arms"]["D"]["files"]) == ["documents/requirements.md"]
    assert not any((tmp_path / "inputs" / "D" / "workdir").iterdir())
    sdd = (SOURCE / "Svc/ComQueue/docs/sdd.md").read_text(encoding="utf-8")
    table = (tmp_path / "inputs" / "D" / "documents" / "requirements.md").read_text(
        encoding="utf-8"
    )
    lines = table.splitlines(keepends=True)
    assert len(lines) == 15 and lines[0].startswith("| Requirement ")
    assert table in sdd
    assert not any(test in table for test in measurement.declared_tests("HEAD"))
    for arm in ("B", "C"):
        for path, text in stripped.items():
            document = tmp_path / "inputs" / arm / "documents" / path
            assert document.read_bytes() == text.encode("utf-8")
    c_files = {path.relative_to(c).as_posix() for path in c.rglob("*") if path.is_file()}
    assert not any("trace" in name.split("/") for name in c_files)
    assert "README.md" not in c_files
    assert "source/Svc/ComQueue/docs/sdd.md" not in c_files
    assert not any(name.startswith("source/Svc/ComQueue/test/") for name in c_files)
    assert "generate.py" not in c_files
    assert {"requirements.csv", "instance/comccsds-dictionary.csv"} <= c_files
    assert "source/Svc/Subtopologies/ComCcsds/docs/sdd.md" in c_files
    assert {
        "at/fprime-base/instance/comccsds-dictionary.csv",
        "at/fprime-capture/instance/comccsds-dictionary.csv",
    } <= c_files
    assert not any(measurement.SNAPSHOT_COMMITS.search(name) for name in c_files)
    for arm in ("B", "C", "D"):
        assert measurement.leaks(tmp_path / "inputs" / arm) == []


ARMS_RUN = ("A-gap", "B", "C", "D")


def stand_in_inputs(measurement, inputs):
    """Inputs for arm A with a stand-in gap report and model, and arms B, C, and D as
    assembled."""
    record = measurement.read_record()
    manifest = measurement.assemble(inputs, record, ["B", "C", "D"], None)
    arm = inputs / "A-gap"
    (arm / "workdir").mkdir(parents=True)
    measurement.write_stripped(arm / "documents")
    (arm / "documents" / "gap-report.md").write_text("# Traceability\n", encoding="utf-8")
    (arm / "model").mkdir()
    manifest["arms"]["A-gap"] = {
        "files": {
            path.relative_to(arm).as_posix(): measurement.digest(path.read_bytes())
            for path in measurement.files_under(arm)
        }
    }
    (inputs / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


MEMORY_PHRASES = ("only from", "what you know", "memory", "your knowledge", "prior knowledge")
"""Phrases that would tell an arm to use or to avoid what the model knows."""


def test_every_arm_but_d_receives_the_test_source_in_its_prompt_the_same_way(measurement, tmp_path):
    record = measurement.read_record()
    inputs = tmp_path / "inputs"
    stand_in_inputs(measurement, inputs)
    prompts = {name: measurement.prompt(record, record.arm(name), inputs) for name in ARMS_RUN}
    source = measurement.documents_text(inputs / "B" / "documents")
    assert source.startswith(f'<document path="{measurement.TEST_MAIN}">')
    for name in ("A-gap", "B", "C"):
        assert source in prompts[name], name
        assert prompts[name].index(record.arm(name).inputs) < prompts[name].index(source)
    assert source not in prompts["D"]
    assert prompts["D"].count("<document") == 1
    table = (inputs / "D" / "documents" / "requirements.md").read_text(encoding="utf-8")
    assert f'<document path="requirements.md">\n{table.rstrip()}\n</document>' in prompts["D"]
    assert prompts["D"].index(record.arm("D").inputs) < prompts["D"].index(table)
    for name, text in prompts.items():
        template = record.prompt.replace("{choice}", record.arm(name).choice)
        before, _, after = template.partition("{inputs}")
        assert text.startswith(before) and text.endswith(after), name
    assert {record.arm(name).choice for name in ("A-gap", "A-service", "B", "C")} == {
        "Choose only among the ComQueue unit tests that the test source declares with "
        "`TEST(Suite, Name)`, and name each test `Suite.Name`."
    }
    assert "test source declares" not in prompts["D"]
    for name, arm in record.arms.items():
        instructions = record.prompt.replace("{choice}", arm.choice).replace("{inputs}", arm.inputs)
        for phrase in MEMORY_PHRASES:
            assert phrase not in instructions.lower(), (name, phrase)
    assert "ComQueue unit tests" in record.arm("D").choice
    assert "`Suite.Name`" in record.arm("D").choice


def test_each_arm_allows_or_withholds_every_tool_the_weft_service_offers(
    measurement, tmp_path, monkeypatch
):
    pytest.importorskip("mcp")
    import anyio

    from weft import service

    monkeypatch.setenv(service.LIBRARY_CACHE_VARIABLE, "off")
    served = service.server(service.Project(tmp_path, tmp_path / "weft.toml", (), tmp_path))
    offered = {f"mcp__weft__{tool.name}" for tool in anyio.run(served.list_tools)}
    for name, arm in measurement.read_record().arms.items():
        allowed = {tool for tool in arm.allowed if tool.startswith("mcp__")}
        withheld = set(arm.disallowed)
        if arm.mcp:
            assert allowed | withheld == offered, name
            assert not allowed & withheld, name
        else:
            assert not allowed | withheld, name
    assert measurement.read_record().arm("A-gap").offered == {
        "mcp__weft__check",
        "mcp__weft__describe_element",
        "mcp__weft__list_members",
        "mcp__weft__render_view",
        "mcp__weft__validate",
    }
    assert measurement.read_record().arm("A-service").offered == {
        "mcp__weft__list_intents",
        "mcp__weft__run_intent",
    }


def tagged_test(state: str | None) -> str:
    test = Labeled("https://example.org/test/OffNominal%2EA", "OffNominal.BufferAsyncIngressDrop")
    return cell_value(Link(test, "tag", state))


@pytest.mark.parametrize(
    "state", [None, NO_RESULT, "passed at https://example.org/commit/1", INVENTORIED]
)
def test_the_leak_check_finds_a_tagged_test_as_the_report_renders_it(measurement, state):
    line = f"| SVC-COMQUEUE-013 | {tagged_test(state)} |\n"
    assert measurement.text_leaks("report.md", line, set()) == [
        "report.md: a test traced by its tag"
    ]


def test_the_leak_check_finds_each_way_a_link_could_reach_an_arm(measurement, tmp_path):
    (tmp_path / "Svc").mkdir()
    (tmp_path / "Svc" / "TestMain.cpp").write_bytes((SOURCE / measurement.TEST_MAIN).read_bytes())
    (tmp_path / "at" / "trace").mkdir(parents=True)
    (tmp_path / "at" / "trace" / "tests.csv").write_text("test\n", encoding="utf-8")
    (tmp_path / "commits.csv").write_bytes(
        (ROOT / "data" / "fprime-comccsds" / "trace" / "commits.csv").read_bytes()
    )
    (tmp_path / "report.md").write_text(
        f"| SVC-COMQUEUE-013 | {tagged_test(None)} |\n", encoding="utf-8"
    )
    (tmp_path / "clean.md").write_text("TEST(Nominal, Send) {\n}\n", encoding="utf-8")
    (tmp_path / "at" / "fbdc473").mkdir()
    (tmp_path / "at" / "fbdc473" / "table.csv").write_text("name\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text("Pinned at fa2fe56.\n", encoding="utf-8")
    assert measurement.leaks(tmp_path) == [
        "Svc/TestMain.cpp: a REQUIREMENT or COMMENT call",
        "at/fbdc473/table.csv: a path naming a commit of the SVC-COMQUEUE-013 tests",
        "at/trace/tests.csv: a trace table",
        "commits.csv: a commit of the SVC-COMQUEUE-013 tests",
        "commits.csv: the header of a trace table",
        "notes.md: a commit of the SVC-COMQUEUE-013 tests",
        "report.md: a test traced by its tag",
    ]


def test_an_arms_copy_names_each_snapshot_without_its_commit(measurement):
    text = 'path = "data/fprime-comccsds/at/fa2fe56/instance/x.csv"\nat/fbdc473/y\nfa2fe56 alone\n'
    assert measurement.renamed_snapshots(text) == (
        'path = "data/fprime-comccsds/at/fprime-capture/instance/x.csv"\n'
        "at/fprime-base/y\nfa2fe56 alone\n"
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda table: table.replace("| SVC-COMQUEUE-007 |", "| SVC-COMQUEUE-070 |"),
            "does not list",
        ),
        (
            lambda table: table.replace("flush queued items", "flush queued items (Nominal.Flush)"),
            r"names the tests \['Nominal.Flush'\]",
        ),
        (
            lambda table: table.replace("flush queued items", "flush queued items (FlushAll)"),
            r"names the tests \['Nominal.FlushAll'\]",
        ),
        (lambda table: table.replace("| Requirement ", "| Identifier "), "has no line starting"),
    ],
)
def test_arm_ds_requirements_table_is_refused_when_it_is_not_the_requirements_alone(
    measurement, change, message
):
    sdd = (SOURCE / "Svc/ComQueue/docs/sdd.md").read_text(encoding="utf-8")
    tests = measurement.declared_tests("HEAD")
    assert measurement.requirements_table(sdd, tests) in sdd
    with pytest.raises(measurement.MeasurementError, match=message):
        measurement.requirements_table(change(sdd), tests)


def test_the_inputs_refuse_a_directory_in_the_repository(measurement):
    with pytest.raises(measurement.MeasurementError, match="inside the repository"):
        measurement.assemble(ROOT / "build" / "inputs", measurement.read_record(), ["B"], None)


MEASUREMENT_REF = "fprime-measurement"


def test_the_inputs_of_arm_a_hold_the_measurement_refs_model_and_no_traced_test(
    measurement, tmp_path, library
):
    record = measurement.read_record()
    head = measurement.git("rev-parse", "HEAD").strip()
    tags = measurement.recorded_tags(head)
    if MEASUREMENT_REF not in tags:
        pytest.skip(f"{measurement.CONFIGURATION} at HEAD records no tag {MEASUREMENT_REF}")
    manifest = measurement.assemble(tmp_path / "inputs", record, ["A-gap"], library)
    arm = tmp_path / "inputs" / "A-gap"
    assert manifest["arms"]["A-gap"]["ref"] == MEASUREMENT_REF
    assert manifest["arms"]["A-gap"]["commit"] == tags[MEASUREMENT_REF]
    assert measurement.leaks(arm) == []
    assert not any((arm / "workdir").iterdir())
    report = (arm / "documents" / "gap-report.md").read_text(encoding="utf-8")
    assert report.startswith(f"# Traceability of refs/tags/{MEASUREMENT_REF}\n")
    for commit in ("fa2fe56", "433db6e", "fbdc473"):
        assert commit not in report, commit
    for requirement in record.ground_truth:
        (row,) = [line for line in report.splitlines() if line.startswith(f"| {requirement} |")]
        assert row.endswith("| none |")
    tracked = measurement.git("ls-files", cwd=arm / "model").split()
    assert all(name.endswith(".sysml") or name == measurement.CONFIGURATION for name in tracked)
    case = (arm / "model" / measurement.MODEL_DIRECTORY / "comqueue-verification.sysml").read_text(
        encoding="utf-8"
    )
    stripped = measurement.stripped_sources()[measurement.TEST_MAIN]
    assert re.findall(r'"test:([^"]+)"', case) == measurement.test_names(stripped)
    configuration = (arm / "model" / measurement.CONFIGURATION).read_text(encoding="utf-8")
    assert (
        "data/fprime-comccsds/at/fprime-capture/instance/comccsds-dictionary.csv" in configuration
    )
    assert measurement.SNAPSHOT_COMMITS.search(configuration) is None
    served = read_configuration(arm / "model" / measurement.CONFIGURATION)
    assert [intent.name for intent in served.intents] == ["verification-task"]
    for document in (arm / "documents").rglob("*"):
        if document.is_file():
            assert "stripped" not in document.read_text(encoding="utf-8").lower(), document
    for source in (arm / "model").rglob("*.sysml"):
        assert "stripped" not in source.read_text(encoding="utf-8").lower(), source


KEY = "sk-ant-test-0123456789abcdef"
"""A stand-in for the API key."""

HAND_MADE_ANSWER = {
    "SVC-COMQUEUE-001": ["Nominal.Send"],
    "SVC-COMQUEUE-011": ["Nominal.Flush", "Nominal.Send", " Nominal.Flush"],
    "SVC-COMQUEUE-012 ": ["test:Nominal.DepthZeroQueue", 12],
    "SVC-COMQUEUE-013": [
        "OffNominal.ComPacketAsyncIngressDrop",
        "OffNominal.BufferAsyncIngressDrop",
        "OffNominal.NoSuchTest",
    ],
    "SVC-COMQUEUE-005": "Nominal.Send",
    "notes": [],
}
"""Four of the nine ground-truth links, two links outside it for 011 to 013, one for 001, a
duplicate, a test in the model's key form, and three entries the scorer does not read."""


def hand_made_stream(model="claude-opus-5-5", tools=("Glob", "Grep", "Read"), servers=()):
    answer = json.dumps(HAND_MADE_ANSWER)
    events = [
        {"type": "active_goal", "value": None},
        {
            "type": "system",
            "subtype": "init",
            "model": model,
            "claude_code_version": "2.1.340",
            "apiKeySource": "ANTHROPIC_API_KEY",
            "tools": list(tools),
            "mcp_servers": [{"name": name, "status": "connected"} for name in servers],
        },
        {
            "type": "assistant",
            "message": {
                "id": "msg_1",
                "content": [{"type": "tool_use", "id": "toolu_1", "name": "Read", "input": {}}],
                "usage": {
                    "input_tokens": 1000,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 500,
                    "output_tokens": 40,
                },
            },
        },
        {
            "type": "assistant",
            "message": {
                "id": "msg_1",
                "content": [{"type": "tool_use", "id": "toolu_2", "name": "Grep", "input": {}}],
                "usage": {
                    "input_tokens": 1000,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 500,
                    "output_tokens": 60,
                },
            },
        },
        {"type": "user", "message": {"content": [{"type": "tool_result"}]}},
        {
            "type": "assistant",
            "message": {
                "id": "msg_2",
                "content": [{"type": "tool_use", "id": "toolu_3", "name": "Read", "input": {}}],
                "usage": {
                    "input_tokens": 300,
                    "cache_creation_input_tokens": 2200,
                    "cache_read_input_tokens": 1500,
                    "output_tokens": 30,
                },
            },
        },
        {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "num_turns": 3,
            "duration_ms": 12000,
            "total_cost_usd": 0.25,
            "result": f"The links:\n\n```json\n{{}}\n```\n\nFinal:\n\n```json\n{answer}\n```\n",
            "usage": {
                "input_tokens": 1300,
                "cache_creation_input_tokens": 2200,
                "cache_read_input_tokens": 2000,
                "output_tokens": 130,
            },
        },
    ]
    return [json.dumps(event) for event in events]


def hand_made_run(measurement, directory, name="run-01", record_commit="0" * 40, inputs=None):
    directory.mkdir(parents=True)
    data = {
        "arm": "B",
        "run": name,
        "status": "done",
        "record_commit": record_commit,
        "inputs_commit": inputs or measurement.git("rev-parse", "HEAD").strip(),
        **measurement.summary(measurement.read_transcript(hand_made_stream())),
    }
    (directory / "run.json").write_text(json.dumps(data), encoding="utf-8")
    return data


def only(record, *names):
    """``record`` with the arms ``names`` alone."""
    return replace(record, arms={name: record.arms[name] for name in names})


def test_a_hand_made_run_scores_its_known_recall(measurement, tmp_path):
    record = only(replace(measurement.read_record(), runs=1), "B")
    hand_made_run(measurement, tmp_path / "B" / "run-01")
    (tmp_path / "B" / "run-02.failed-1").mkdir()
    review = tmp_path / "review.toml"
    review.write_text(
        '[[link]]\nrequirement = "SVC-COMQUEUE-011"\ntest = "Nominal.Send"\n'
        'verdict = "unconfirmed"\n',
        encoding="utf-8",
    )
    results = measurement.score(tmp_path, record, review)
    (scored,) = results["arms"]["B"]["runs"]
    assert scored["recall"] == pytest.approx(4 / 9)
    assert scored["found"] == [
        ["SVC-COMQUEUE-011", "Nominal.Flush"],
        ["SVC-COMQUEUE-012", "Nominal.DepthZeroQueue"],
        ["SVC-COMQUEUE-013", "OffNominal.BufferAsyncIngressDrop"],
        ["SVC-COMQUEUE-013", "OffNominal.ComPacketAsyncIngressDrop"],
    ]
    assert len(scored["missed"]) == 5
    assert scored["outside"] == [
        ["SVC-COMQUEUE-011", "Nominal.Send"],
        ["SVC-COMQUEUE-013", "OffNominal.NoSuchTest"],
    ]
    assert scored["undeclared"] == ["OffNominal.NoSuchTest"]
    assert scored["unparsed"] == [
        "SVC-COMQUEUE-012: 12 is not a string",
        "SVC-COMQUEUE-005: 'Nominal.Send' is not a list",
        "the key 'notes'",
    ]
    assert scored["context"] == {
        "peak_tokens": 4000,
        "requests": 2,
        "input_tokens": 5500,
        "output_tokens": 130,
    }
    assert scored["tool_calls"] == {"total": 3, "by_tool": {"Grep": 1, "Read": 2}}
    arm = results["arms"]["B"]
    assert arm["failed_runs"] == ["run-02.failed-1"]
    assert arm["recall"] == {"mean": 4 / 9, "min": 4 / 9, "max": 4 / 9}
    assert [(entry["test"], entry["review"]) for entry in arm["outside"]] == [
        ("Nominal.Send", "unconfirmed"),
        ("OffNominal.NoSuchTest", "pending"),
    ]
    assert results["ground_truth"] == [list(link) for link in sorted(record.links)]
    assert "| B | 1 (0) | 0.444, 0.444, 0.444 | 2 (0, 1, 1) | 4000 | 3.0 |" in (
        measurement.results_table(results)
    )


def test_a_run_without_an_answer_has_recall_zero(measurement):
    record = measurement.read_record()
    lines = hand_made_stream()[:-1]
    data = {
        "run": "run-01",
        "inputs_commit": measurement.git("rev-parse", "HEAD").strip(),
        **measurement.summary(measurement.read_transcript(lines)),
    }
    scored = measurement.score_run(data, record)
    assert scored["answered"] is False
    assert scored["recall"] == 0


@pytest.mark.parametrize(
    ("second", "message"),
    [
        ({"record_commit": "1" * 40}, "several record commits"),
        ({"inputs": "1" * 40}, "several inputs commits"),
        (None, "has 1 completed runs; the record fixes 2"),
    ],
)
def test_the_scorer_refuses_runs_the_record_does_not_cover(measurement, tmp_path, second, message):
    record = only(replace(measurement.read_record(), runs=2), "B")
    hand_made_run(measurement, tmp_path / "B" / "run-01")
    if second is not None:
        hand_made_run(measurement, tmp_path / "B" / "run-02", "run-02", **second)
    with pytest.raises(measurement.MeasurementError, match=message):
        measurement.score(tmp_path, record)


@pytest.mark.parametrize(
    ("layout", "message"),
    [
        ({"A-gap": 1, "B": 1, "C": 1}, "the arm D has 0 completed runs"),
        ({"A-gap": 1, "B": 1, "C": 0, "D": 1}, "the arm C has 0 completed runs"),
        ({"A-gap": 1, "B": 1, "C": 1, "D": 1, "A-service": 1}, r"holds \['A-service'\]"),
    ],
)
def test_the_scorer_refuses_a_ready_arm_without_its_runs_and_a_directory_of_another_arm(
    measurement, tmp_path, layout, message
):
    record = replace(measurement.read_record(), runs=1)
    for name, completed in layout.items():
        if completed:
            hand_made_run(measurement, tmp_path / name / "run-01")
        else:
            (tmp_path / name / "run-01.failed-1").mkdir(parents=True)
    with pytest.raises(measurement.MeasurementError, match=message):
        measurement.score(tmp_path, record)


def final_message(text):
    return {"type": "result", "is_error": False, "result": text}


@pytest.mark.parametrize(
    ("result", "problem"),
    [
        (None, "the session gave no final message"),
        (
            final_message('```JSON\n{"SVC-COMQUEUE-011": []}\n```'),
            "the final message holds no fenced code block marked json",
        ),
        (
            final_message('```\n{"SVC-COMQUEUE-011": []}\n```'),
            "the final message holds no fenced code block marked json",
        ),
        (
            final_message('```json\n{"SVC-COMQUEUE-011": []}\n```\n```json\n{"SVC\n```'),
            "the last json block is not JSON",
        ),
        (
            final_message('```json\n["SVC-COMQUEUE-011"]\n```'),
            "the last json block is not an object",
        ),
    ],
)
def test_an_answer_that_is_not_read_states_why(measurement, result, problem):
    proposed, unparsed = measurement.answer(result)
    assert proposed is None
    (reason,) = unparsed
    assert reason.startswith(problem)


def test_a_repeated_requirement_key_is_listed_and_not_read(measurement):
    text = (
        '```json\n{"SVC-COMQUEUE-011": ["Nominal.Flush", "Nominal.FlushAll"],'
        ' "SVC-COMQUEUE-011": [], "SVC-COMQUEUE-011 ": ["Nominal.Send"]}\n```'
    )
    proposed, unparsed = measurement.answer(final_message(text))
    assert proposed == {"SVC-COMQUEUE-011": ["Nominal.Flush", "Nominal.FlushAll"]}
    assert unparsed == [
        "the key 'SVC-COMQUEUE-011' repeats SVC-COMQUEUE-011",
        "the key 'SVC-COMQUEUE-011 ' repeats SVC-COMQUEUE-011",
    ]


@pytest.mark.parametrize(
    ("block", "unparsed"),
    [
        (
            '{"SVC-COMQUEUE-011": {}, "SVC-COMQUEUE-012": {"SVC-COMQUEUE-013": []}}',
            [
                "SVC-COMQUEUE-011: {} is not a list",
                "SVC-COMQUEUE-012: {'SVC-COMQUEUE-013': []} is not a list",
            ],
        ),
        (
            '{"SVC-COMQUEUE-011 ": "x", "SVC-COMQUEUE-011": ["Nominal.Flush"]}',
            [
                "SVC-COMQUEUE-011: 'x' is not a list",
                "the key 'SVC-COMQUEUE-011' repeats SVC-COMQUEUE-011",
            ],
        ),
        (
            '{"SVC-COMQUEUE-011": [{"test": "Nominal.Flush"}]}',
            ["SVC-COMQUEUE-011: {'test': 'Nominal.Flush'} is not a string"],
        ),
    ],
)
def test_a_key_whose_value_is_not_a_list_names_its_requirement_and_is_not_read(
    measurement, block, unparsed
):
    proposed, found = measurement.answer(final_message(f"```json\n{block}\n```"))
    assert not any(proposed.values())
    assert found == unparsed
    record = only(measurement.read_record(), "B")
    data = {
        "run": "run-01",
        "inputs_commit": measurement.git("rev-parse", "HEAD").strip(),
        "answer": proposed,
        "unparsed": found,
        "context": {},
        "tool_calls": {},
        "result": {},
    }
    assert measurement.score_run(data, record)["recall"] == 0


INIT_CHANGES = {
    "model": ("claude-other", "the model is 'claude-other'"),
    "claude_code_version": ("2.1.999", "Claude Code is '2.1.999'"),
    "apiKeySource": ("/login managed key", "the API key comes from '/login managed key'"),
    "tools": (["Bash", "Glob", "Grep", "Read"], "the tools offered are"),
    "mcp_servers": ([{"name": "weft", "status": "connected"}], "the MCP servers are"),
}


@pytest.mark.parametrize("key", sorted(INIT_CHANGES))
def test_each_init_check_finds_a_session_that_differs_from_the_record(measurement, key):
    record = measurement.read_record()
    lines = hand_made_stream()
    assert (
        measurement.start_problems(measurement.read_transcript(lines), record, record.arm("B"))
        == []
    )
    init = json.loads(lines[1])
    value, message = INIT_CHANGES[key]
    init[key] = value
    lines[1] = json.dumps(init)
    (problem,) = measurement.start_problems(
        measurement.read_transcript(lines), record, record.arm("B")
    )
    assert problem.startswith(message)


def test_an_arm_served_by_weft_must_have_the_server_connected(measurement):
    record = measurement.read_record()
    arm = record.arm("A-gap")
    tools = sorted(arm.offered)
    connected = hand_made_stream(tools=tools, servers=("weft",))
    assert measurement.start_problems(measurement.read_transcript(connected), record, arm) == []
    missing = hand_made_stream(tools=tools)
    (problem,) = measurement.start_problems(measurement.read_transcript(missing), record, arm)
    assert problem == "the MCP servers are {}, not {'weft': 'connected'}"


STUB = """\
import json, os, sys, time
from pathlib import Path

settings = json.loads(Path(__file__).with_name("stub.json").read_text())
argv = sys.argv[1:]
if argv == ["--version"]:
    print(f"{settings['version']} (Claude Code)")
    sys.exit(0)
log = Path(settings["log"])
calls = sorted(log.glob("call-*.json"))
record = {
    "argv": argv,
    "prompt": sys.stdin.read(),
    "cwd": os.getcwd(),
    "files": sorted(path.name for path in Path.cwd().rglob("*") if path.is_file()),
    "home": os.environ["HOME"],
    "home_exists": Path(os.environ["HOME"]).is_dir(),
    "userprofile": os.environ.get("USERPROFILE"),
    "configuration": os.environ.get("CLAUDE_CONFIG_DIR"),
    "environment": sorted(os.environ),
    "key": os.environ.get("ANTHROPIC_API_KEY"),
}
(log / f"call-{len(calls) + 1:02d}.json").write_text(json.dumps(record))
tools = argv[argv.index("--tools") + 1]
offered = [tool for tool in tools.split(",") if tool]
servers = []
if "--mcp-config" in argv:
    allowed = argv[argv.index("--allowedTools") + 1].split(",")
    offered += [tool for tool in allowed if tool.startswith("mcp__")]
    servers = ["weft"]
for line in Path(settings["stream"]).read_text().splitlines():
    event = json.loads(line)
    if event.get("subtype") == "init":
        if not settings["init"]:
            continue
        event["model"] = settings["model"] or argv[argv.index("--model") + 1]
        event["tools"] = sorted(offered)
        event["mcp_servers"] = [{"name": name, "status": "connected"} for name in servers]
    if event.get("type") == "result":
        time.sleep(settings["sleep"])
    print(json.dumps(event), flush=True)
time.sleep(settings["linger"])
sys.exit(settings["exit"])
"""


class Stub:
    """A stand-in for Claude Code, started by the Python running the tests."""

    def __init__(self, directory):
        self.program = directory / "bin" / "claude.py"
        self.program.parent.mkdir()
        self.program.write_text(STUB, encoding="utf-8")
        self.log = directory / "log"
        self.log.mkdir()
        stream = directory / "stream.jsonl"
        stream.write_text("\n".join(hand_made_stream()) + "\n", encoding="utf-8")
        self.settings = {
            "log": str(self.log),
            "stream": str(stream),
            "model": None,
            "version": "2.1.340",
            "sleep": 0,
            "linger": 0,
            "exit": 0,
            "init": True,
        }
        self.set()

    @property
    def command(self):
        return [sys.executable, str(self.program)]

    def set(self, **settings):
        self.settings.update(settings)
        self.program.with_name("stub.json").write_text(json.dumps(self.settings), encoding="utf-8")

    def calls(self):
        return [json.loads(path.read_text()) for path in sorted(self.log.glob("call-*.json"))]


@pytest.fixture
def stub(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    return Stub(tmp_path)


def committed_record(measurement, directory, status="fixed", runs=2, prompt=None):
    directory.mkdir()
    text = measurement.RECORD.read_text(encoding="utf-8")
    text = text.replace('status = "draft"', f'status = "{status}"')
    text = text.replace("per-arm = 10", f"per-arm = {runs}")
    if prompt is not None:
        text = text.replace("No one will answer a question, so do not ask one.", prompt)
    (directory / "parameters.toml").write_text(text, encoding="utf-8")
    identity = ("-c", "user.name=Weft tests", "-c", "user.email=tests@example.org")
    measurement.git("init", "-q", cwd=directory)
    measurement.git("add", "parameters.toml", cwd=directory)
    measurement.git(*identity, "-c", "commit.gpgsign=false", "commit", "-qm", "r", cwd=directory)
    return measurement.read_record(directory / "parameters.toml")


def test_the_runner_runs_each_arm_in_an_isolated_session(measurement, tmp_path, stub, monkeypatch):
    for name in ("CLAUDE_CODE_MAX_OUTPUT_TOKENS", "CCR_SESSION_NOTE", "MAX_THINKING_TOKENS"):
        monkeypatch.setenv(name, "1")
    record = committed_record(measurement, tmp_path / "record")
    inputs, transcripts = tmp_path / "inputs", tmp_path / "transcripts"
    stand_in_inputs(measurement, inputs)
    arms = ["A-gap", "B", "D"]
    done = measurement.run_arms(inputs, transcripts, record, arms, stub.command, tmp_path)
    assert [(data["arm"], data["run"]) for data in done] == [
        (arm, run) for arm in arms for run in ("run-01", "run-02")
    ]
    calls = stub.calls()
    assert len(calls) == 6
    passed = {name.upper() for name in (*record.environment, *measurement.SESSION_VARIABLES)}
    for call, data in zip(calls, done, strict=True):
        run = transcripts / data["arm"] / data["run"]
        assert data["status"] == "done"
        assert (
            data["record_commit"]
            == measurement.git("rev-parse", "HEAD", cwd=tmp_path / "record").strip()
        )
        session = Path(call["cwd"])
        assert session.name == "work"
        assert not {"inputs", "workdir", *arms} & set(session.parts)
        assert call["home"] == str(session.parent / "home") and call["home_exists"]
        assert call["userprofile"] == call["home"]
        assert call["configuration"] == str(Path(call["home"]) / ".claude")
        assert not session.parent.exists()
        assert {name.upper() for name in call["environment"]} <= passed
        assert call["key"] == KEY
        assert call["prompt"] == (run / "prompt.txt").read_text(encoding="utf-8")
        assert "{inputs}" not in call["prompt"]
        common = len(record.arguments)
        assert call["argv"][:common] == list(record.arguments)
        assert call["argv"][common : common + 4] == [
            "--model",
            "claude-opus-5-5",
            "--effort",
            record.effort,
        ]
        assert data["command"] == call["argv"]
        assert data["answer"]["SVC-COMQUEUE-011"] == ["Nominal.Flush", "Nominal.Send"]
        for path in run.rglob("*"):
            if path.is_file():
                assert KEY not in path.read_text(encoding="utf-8")
    a, b, d = calls[0], calls[2], calls[4]
    assert a["files"] == [] and d["files"] == []
    assert b["files"] == ["sdd.md"]
    mcp_file = transcripts / "A-gap" / "run-01" / "mcp.json"
    assert a["argv"][common + 4 : common + 8] == ["--tools", "", "--mcp-config", str(mcp_file)]
    assert "--disallowedTools" in a["argv"]
    assert '<document path="gap-report.md">' in a["prompt"]
    assert a["prompt"].index("gap-report.md") < a["prompt"].index(measurement.TEST_MAIN)
    assert b["argv"][common + 4 : common + 6] == ["--tools", "Read,Grep,Glob"]
    assert "--mcp-config" not in b["argv"]
    assert f'<document path="{measurement.TEST_MAIN}">' in b["prompt"]
    assert d["argv"][common + 4 : common + 6] == ["--tools", ""]
    assert "--mcp-config" not in d["argv"]
    assert '<document path="requirements.md">' in d["prompt"]
    assert measurement.TEST_MAIN not in d["prompt"]
    for name, call in zip(arms, (a, b, d), strict=True):
        template = record.prompt.replace("{choice}", record.arm(name).choice)
        assert call["prompt"].startswith(template.partition("{inputs}")[0])
        assert call["prompt"].endswith(template.partition("{inputs}")[2])
    mcp = json.loads(mcp_file.read_text())
    assert mcp["mcpServers"]["weft"]["args"][:3] == ["-m", "weft.cli", "mcp"]
    again = measurement.run_arms(inputs, transcripts, record, arms, stub.command, None)
    assert again == []
    assert len(stub.calls()) == 6
    results = measurement.score(transcripts, only(record, *arms))
    assert set(results["arms"]) == set(arms)
    archive = tmp_path / "transcripts.tar.gz"
    assert len(measurement.pack(transcripts, archive)) == 64
    with tarfile.open(archive) as packed:
        names = packed.getnames()
    assert "transcripts/B/run-02/stream.jsonl" in names


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"model": "claude-other"}, "the model is 'claude-other'"),
        ({"init": False}, "the transcript holds no init event"),
    ],
)
def test_the_runner_sets_aside_a_run_whose_session_differs_from_the_record_and_stops(
    measurement, tmp_path, stub, settings, message
):
    record = committed_record(measurement, tmp_path / "record")
    inputs, transcripts = tmp_path / "inputs", tmp_path / "transcripts"
    stand_in_inputs(measurement, inputs)
    stub.set(**settings)
    with pytest.raises(measurement.MeasurementError, match=message):
        measurement.run_arms(inputs, transcripts, record, ["B"], stub.command, None)
    assert sorted(path.name for path in (transcripts / "B").iterdir()) == ["run-01.failed-1"]
    assert len(stub.calls()) == 1
    stub.set(model=None, init=True)
    measurement.run_arms(inputs, transcripts, record, ["B"], stub.command, None)
    assert measurement.completed(transcripts / "B" / "run-01")
    assert sorted(path.name for path in (transcripts / "B").iterdir()) == [
        "run-01",
        "run-01.failed-1",
        "run-02",
    ]


@pytest.mark.parametrize(
    ("settings", "ended"),
    [
        ({"exit": 3}, "Claude Code exited with status 3"),
        ({"sleep": 30}, "the session exceeded 2 seconds"),
    ],
)
def test_a_run_ended_by_a_timeout_or_an_exit_status_counts_with_recall_zero(
    measurement, tmp_path, stub, settings, ended
):
    record = replace(committed_record(measurement, tmp_path / "record"), timeout=2)
    inputs, transcripts = tmp_path / "inputs", tmp_path / "transcripts"
    stand_in_inputs(measurement, inputs)
    stub.set(**settings)
    done = measurement.run_arms(inputs, transcripts, record, ["B"], stub.command, None)
    assert [(data["status"], data["ended"], data["answer"]) for data in done] == [
        ("done", ended, None),
        ("done", ended, None),
    ]
    assert sorted(path.name for path in (transcripts / "B").iterdir()) == ["run-01", "run-02"]
    results = measurement.score(transcripts, only(record, "B"))
    arm = results["arms"]["B"]
    assert arm["ended_runs"] == ["run-01", "run-02"]
    assert [(entry["ended"], entry["recall"]) for entry in arm["runs"]] == [(ended, 0), (ended, 0)]
    assert "| B | 2 (2) | 0.000, 0.000, 0.000 |" in measurement.results_table(results)


def test_a_run_that_times_out_after_writing_its_answer_counts_with_recall_zero(
    measurement, tmp_path, stub
):
    record = replace(committed_record(measurement, tmp_path / "record", runs=1), timeout=2)
    inputs, transcripts = tmp_path / "inputs", tmp_path / "transcripts"
    stand_in_inputs(measurement, inputs)
    stub.set(linger=30)
    (done,) = measurement.run_arms(inputs, transcripts, record, ["B"], stub.command, None)
    assert (done["status"], done["ended"], done["answer"]) == (
        "done",
        "the session exceeded 2 seconds",
        None,
    )
    stream = (transcripts / "B" / "run-01" / "stream.jsonl").read_text(encoding="utf-8")
    assert measurement.answer(measurement.read_transcript(stream.splitlines()).result)[0]
    (run,) = measurement.score(transcripts, only(record, "B"))["arms"]["B"]["runs"]
    assert (run["ended"], run["recall"]) == ("the session exceeded 2 seconds", 0)


INVALID_KEY = {
    "type": "result",
    "subtype": "success",
    "is_error": True,
    "num_turns": 1,
    "duration_ms": 1713,
    "total_cost_usd": 0,
    "terminal_reason": "api_error",
    "api_error_status": 401,
    "api_error_type": "authentication_error",
    "result": "Invalid API key \u00b7 Fix external API key",
    "usage": {"input_tokens": 0, "output_tokens": 0},
}
"""The result event Claude Code 2.1.341 gave for a session started with a key the API does not
accept."""

INVALID_KEY_MESSAGE: dict[str, Any] = {
    "type": "assistant",
    "message": {
        "id": "5d7521af-b73d-4e6d-ba85-5d0d80f3c4e5",
        "model": "<synthetic>",
        "role": "assistant",
        "content": [{"type": "text", "text": "Invalid API key \u00b7 Fix external API key"}],
        "usage": {"input_tokens": 0, "output_tokens": 0},
    },
    "error": "authentication_failed",
    "is_api_error_message": True,
    "api_error_status": 401,
    "api_error_type": "authentication_error",
}
"""The assistant message Claude Code 2.1.341 wrote itself before that result event."""

NEUTRAL = "API Error: something went wrong"
"""Error text that matches no part of the refusal rule."""


def error_result(status=None, kind=None, text=NEUTRAL, **changes):
    return {
        **INVALID_KEY,
        "api_error_status": status,
        "api_error_type": kind,
        "result": text,
        **changes,
    }


FAILED_ON_ITS_OWN = error_result(400, "invalid_request_error", "API Error: 400 prompt is too long")

REFUSED = "the API refused the session"
NEVER = "the session never reached the model"


@pytest.mark.parametrize(
    ("result", "responded", "reason"),
    [
        (INVALID_KEY, False, REFUSED),
        (error_result(401), True, REFUSED),
        (error_result(429), True, REFUSED),
        (error_result(500), True, REFUSED),
        (error_result(529), True, REFUSED),
        (error_result(kind="authentication_error"), True, REFUSED),
        (error_result(kind="rate_limit_error"), True, REFUSED),
        (error_result(kind="api_error"), True, REFUSED),
        (error_result(kind="overloaded_error"), True, REFUSED),
        (error_result(text="Invalid API key"), True, REFUSED),
        (error_result(text="API Error: 401 unauthorized"), True, REFUSED),
        (error_result(text="API Error: 429 too many requests"), True, REFUSED),
        (error_result(text="API Error: 503 unavailable"), True, REFUSED),
        (error_result(text="Rate limit reached"), True, REFUSED),
        (error_result(text="The service is overloaded"), True, REFUSED),
        (error_result(text="API Error: Connection error."), False, NEVER),
        (
            error_result(400, "invalid_request_error", "Credit balance is too low"),
            False,
            NEVER,
        ),
        (error_result(403, "permission_error", "API Error: 403 forbidden"), False, NEVER),
        (None, False, NEVER),
        (None, True, None),
        (error_result(), True, None),
        (error_result(403, "permission_error"), True, None),
        (FAILED_ON_ITS_OWN, True, None),
        (error_result(subtype="error_max_turns", text=None), True, None),
        (
            {**final_message("The rate limit of ComQueue is overloaded."), "api_error_status": 529},
            True,
            None,
        ),
    ],
)
def test_a_run_aborts_when_the_api_refuses_it_or_it_never_reaches_the_model(
    measurement, result, responded, reason
):
    requests = {"msg_1": {"input_tokens": 10}} if responded else {}
    transcript = measurement.Transcript(result=result, requests=requests)
    found = measurement.abort_reason(transcript)
    if reason is None:
        assert found is None
    else:
        assert found is not None and found.startswith(reason)


def test_an_assistant_message_claude_code_writes_itself_is_not_a_model_response(measurement):
    lines = [json.dumps(INVALID_KEY_MESSAGE), json.dumps(INVALID_KEY)]
    transcript = measurement.read_transcript(lines)
    assert transcript.requests == {}
    synthetic = {**INVALID_KEY_MESSAGE, "is_api_error_message": False}
    assert measurement.read_transcript([json.dumps(synthetic)]).requests == {}
    flagged = {
        **INVALID_KEY_MESSAGE,
        "message": {**INVALID_KEY_MESSAGE["message"], "model": "claude-opus-5-5"},
    }
    assert measurement.read_transcript([json.dumps(flagged)]).requests == {}
    response = {**flagged, "is_api_error_message": False}
    assert list(measurement.read_transcript([json.dumps(response)]).requests) == [
        INVALID_KEY_MESSAGE["message"]["id"]
    ]


def stream_ending_with(result, responded):
    events = [json.loads(line) for line in hand_made_stream()]
    middle = events[2:-1] if responded else [INVALID_KEY_MESSAGE]
    return "\n".join(json.dumps(event) for event in [*events[:2], *middle, result]) + "\n"


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (
            INVALID_KEY,
            "the API refused the session (status 401, type authentication_error: "
            "Invalid API key \u00b7 Fix external API key)",
        ),
        (
            error_result(text="API Error: Connection error."),
            "the session never reached the model "
            "(status None, type None: API Error: Connection error.)",
        ),
    ],
)
def test_an_aborted_run_stops_the_measurement_and_no_run_is_scored(
    measurement, tmp_path, stub, result, reason
):
    record = committed_record(measurement, tmp_path / "record")
    inputs, transcripts = tmp_path / "inputs", tmp_path / "transcripts"
    stand_in_inputs(measurement, inputs)
    measurement.run_arms(inputs, transcripts, record, ["D"], stub.command, None)
    aborted = tmp_path / "aborted.jsonl"
    aborted.write_text(stream_ending_with(result, responded=False), encoding="utf-8")
    stub.set(stream=str(aborted), exit=1)
    with pytest.raises(measurement.MeasurementError, match="B run-01 aborted the measurement"):
        measurement.run_arms(inputs, transcripts, record, ["B", "C"], stub.command, None)
    assert len(stub.calls()) == 3
    data = json.loads((transcripts / "B" / "run-01" / "run.json").read_text(encoding="utf-8"))
    assert (data["status"], data["aborted"]) == ("aborted", reason)
    assert sorted(path.name for path in (transcripts / "B").iterdir()) == ["run-01"]
    with pytest.raises(measurement.MeasurementError, match=r"aborted the measurement; no run"):
        measurement.score(transcripts, only(record, "B", "D"))
    stub.set(stream=str(tmp_path / "stream.jsonl"), exit=0)
    with pytest.raises(measurement.MeasurementError, match=r"\['B/run-01'\] aborted"):
        measurement.run_arms(inputs, transcripts, record, ["D"], stub.command, None)
    assert len(stub.calls()) == 3


def test_an_aborted_run_whose_session_also_differs_from_the_record_aborts(
    measurement, tmp_path, stub
):
    record = committed_record(measurement, tmp_path / "record")
    inputs, transcripts = tmp_path / "inputs", tmp_path / "transcripts"
    stand_in_inputs(measurement, inputs)
    aborted = tmp_path / "aborted.jsonl"
    aborted.write_text(stream_ending_with(INVALID_KEY, responded=False), encoding="utf-8")
    stub.set(stream=str(aborted), exit=1, model="claude-other")
    with pytest.raises(measurement.MeasurementError, match="B run-01 aborted the measurement"):
        measurement.run_arms(inputs, transcripts, record, ["B"], stub.command, None)
    data = json.loads((transcripts / "B" / "run-01" / "run.json").read_text(encoding="utf-8"))
    assert data["status"] == "aborted"
    assert data["problems"] == ["the model is 'claude-other', not 'claude-opus-5-5'"]


def test_a_session_that_fails_on_its_own_counts_with_recall_zero(measurement, tmp_path, stub):
    record = committed_record(measurement, tmp_path / "record")
    inputs, transcripts = tmp_path / "inputs", tmp_path / "transcripts"
    stand_in_inputs(measurement, inputs)
    failed = tmp_path / "failed.jsonl"
    failed.write_text(stream_ending_with(FAILED_ON_ITS_OWN, responded=True), encoding="utf-8")
    stub.set(stream=str(failed), exit=1)
    done = measurement.run_arms(inputs, transcripts, record, ["B"], stub.command, None)
    assert [(data["status"], data["aborted"], data["ended"]) for data in done] == [
        ("done", None, "Claude Code exited with status 1")
    ] * 2
    arm = measurement.score(transcripts, only(record, "B"))["arms"]["B"]
    assert [entry["recall"] for entry in arm["runs"]] == [0, 0]


def test_a_run_that_times_out_before_the_model_responds_aborts(measurement, tmp_path, stub):
    record = replace(committed_record(measurement, tmp_path / "record"), timeout=2)
    inputs, transcripts = tmp_path / "inputs", tmp_path / "transcripts"
    stand_in_inputs(measurement, inputs)
    silent = tmp_path / "silent.jsonl"
    silent.write_text(stream_ending_with(INVALID_KEY, responded=False), encoding="utf-8")
    stub.set(stream=str(silent), sleep=30)
    with pytest.raises(measurement.MeasurementError, match="B run-01 aborted the measurement"):
        measurement.run_arms(inputs, transcripts, record, ["B"], stub.command, None)
    data = json.loads((transcripts / "B" / "run-01" / "run.json").read_text(encoding="utf-8"))
    assert (data["status"], data["ended"], data["aborted"]) == (
        "aborted",
        "the session exceeded 2 seconds",
        "the session never reached the model (no result event)",
    )


def test_the_runner_sets_aside_a_leftover_run_before_running_it_again(measurement, tmp_path, stub):
    record = committed_record(measurement, tmp_path / "record")
    inputs, transcripts = tmp_path / "inputs", tmp_path / "transcripts"
    stand_in_inputs(measurement, inputs)
    (transcripts / "B" / "run-01").mkdir(parents=True)
    (transcripts / "B" / "run-01" / "stream.jsonl").write_text("", encoding="utf-8")
    measurement.run_arms(inputs, transcripts, record, ["B"], stub.command, None)
    assert sorted(path.name for path in (transcripts / "B").iterdir()) == [
        "run-01",
        "run-01.failed-1",
        "run-02",
    ]
    assert measurement.completed(transcripts / "B" / "run-01")
    assert (transcripts / "B" / "run-01.failed-1" / "stream.jsonl").read_text() == ""


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("draft", "has status 'draft'"),
        ("uncommitted", "differs from its last commit"),
        ("key", "set ANTHROPIC_API_KEY"),
        ("version", r"--version gives \['2\.1\.999'"),
        ("inputs", "differs from the manifest"),
        ("instructions", "instruction files would reach the session"),
        ("temporary", "instruction files would reach the session"),
        ("prompt", "the prompt of arm B leaks links"),
        ("prompt of D", "the prompt of arm D leaks links"),
    ],
)
def test_the_runner_refuses_to_start_on_a_broken_control(
    measurement, tmp_path, stub, monkeypatch, change, message
):
    record = committed_record(
        measurement,
        tmp_path / "record",
        "draft" if change == "draft" else "fixed",
        prompt='Read REQUIREMENT("SVC-COMQUEUE-013") first.'
        if change.startswith("prompt")
        else None,
    )
    inputs = tmp_path / "inputs"
    stand_in_inputs(measurement, inputs)
    if change == "uncommitted":
        with record.path.open("a", encoding="utf-8") as file:
            file.write("\n")
    elif change == "key":
        monkeypatch.delenv("ANTHROPIC_API_KEY")
    elif change == "version":
        stub.set(version="2.1.999")
    elif change == "inputs":
        (inputs / "B" / "documents" / measurement.TEST_MAIN).write_text("", encoding="utf-8")
    elif change == "instructions":
        (inputs / "B" / "workdir" / "Svc" / "CLAUDE.md").write_text("", encoding="utf-8")
    elif change == "temporary":
        (tmp_path / "sessions").mkdir()
        (tmp_path / "AGENTS.md").write_text("", encoding="utf-8")
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "sessions"))
    with pytest.raises(measurement.MeasurementError, match=message):
        arms = ["D"] if change == "prompt of D" else ["B"]
        measurement.run_arms(inputs, tmp_path / "t", record, arms, stub.command, None)
    assert stub.calls() == []


def test_the_runner_refuses_an_arm_that_is_not_ready(measurement, tmp_path, stub):
    record = committed_record(measurement, tmp_path / "record")
    inputs = tmp_path / "inputs"
    stand_in_inputs(measurement, inputs)
    with pytest.raises(measurement.MeasurementError, match="A-service is not ready"):
        measurement.run_arms(inputs, tmp_path / "t", record, ["A-service"], stub.command, None)
    with pytest.raises(measurement.MeasurementError, match="A-service is not ready"):
        measurement.assemble(tmp_path / "more", record, ["A-service"], None)


def test_the_inputs_refuse_a_directory_that_is_not_empty(measurement, tmp_path):
    (tmp_path / "inputs").mkdir()
    (tmp_path / "inputs" / "left.txt").write_text("", encoding="utf-8")
    with pytest.raises(measurement.MeasurementError, match="is not empty"):
        measurement.assemble(tmp_path / "inputs", measurement.read_record(), ["B"], None)


@pytest.mark.parametrize(
    "name", ["CLAUDE_CODE_MAX_OUTPUT_TOKENS", "ANTHROPIC_BASE_URL", "ccr_note", "HOME"]
)
def test_the_record_cannot_pass_a_variable_that_configures_the_session(measurement, tmp_path, name):
    text = measurement.RECORD.read_text(encoding="utf-8")
    record = tmp_path / "parameters.toml"
    record.write_text(text.replace('  "PATH",\n', f'  "PATH",\n  "{name}",\n'), encoding="utf-8")
    with pytest.raises(measurement.MeasurementError, match="cannot pass"):
        measurement.read_record(record)


def test_pack_refuses_a_file_that_holds_the_api_key(measurement, tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    transcripts = tmp_path / "transcripts"
    (transcripts / "B" / "run-01").mkdir(parents=True)
    (transcripts / "B" / "run-01" / "stderr.txt").write_text(f"key {KEY}", encoding="utf-8")
    with pytest.raises(measurement.MeasurementError, match="holds the API key"):
        measurement.pack(transcripts, tmp_path / "transcripts.tar.gz")


def test_pack_refuses_to_run_without_the_api_key_or_with_a_session_home(
    measurement, tmp_path, monkeypatch
):
    transcripts = tmp_path / "transcripts"
    (transcripts / "B" / "run-01" / "home").mkdir(parents=True)
    (transcripts / "B" / "run-01" / "home" / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(measurement.MeasurementError, match="set ANTHROPIC_API_KEY"):
        measurement.pack(transcripts, tmp_path / "transcripts.tar.gz")
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    with pytest.raises(measurement.MeasurementError, match="in a session's home directory"):
        measurement.pack(transcripts, tmp_path / "transcripts.tar.gz")


def output(*argv):
    return subprocess.run(argv, check=False, capture_output=True, text=True).stdout


def test_the_records_flags_are_claude_codes_flags(measurement):
    """The flags the record and the runner pass are options of the installed Claude Code, when
    it is the version the record names."""
    record = measurement.read_record()
    program = shutil.which(record.program)
    if program is None:
        pytest.skip(f"{record.program} is not on the path")
    version = output(program, "--version")
    if version.split()[:1] != [record.version]:
        pytest.skip(f"{record.program} is {version.strip()!r}, not {record.version}")
    help_text = output(program, "--help")
    flags = [argument for argument in record.arguments if argument.startswith("--")]
    flags += ["--model", "--effort", "--tools", "--mcp-config", "--allowedTools"]
    flags += ["--disallowedTools"]
    for flag in flags:
        assert re.search(rf"(^|[ ,]){re.escape(flag)}\b", help_text, re.MULTILINE), flag
    assert "stream-json" in help_text and "none" in help_text
    assert re.search(rf"--effort .*\n.*\b{record.effort}\b", help_text)
