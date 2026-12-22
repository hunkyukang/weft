"""The ``weft`` command on a project that states its own settings (decision 0021;
docs/SPEC.md R10.2 to R10.6), and its ``check`` and ``validate`` (R10.1)."""

import argparse
import gc
import io
import json
import logging
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING, cast
from unittest import mock

import pytest

from weft import cli, standard_library, versions
from weft.cli import main, parser, records_as_lines
from weft.configuration import ModelSettings, RecordedRef, read_configuration
from weft.standard_library import VARIABLE
from weft.test._checkout import ROOT, needs_checkout
from weft.test._fprime import FPRIME_CONFIGURATION, clone, git

if TYPE_CHECKING:
    from weft.service import CheckOutput, RulesNotRun, ValidationOutput

BASE = "https://example.org/weft/cli-test/"
REPOSITORY = "https://example.org/cli-test.git"
MODEL = (
    "package Pump {\n"
    "\tprivate import WeftProfile::*;\n"
    "\tpart <'CMP-1'> pump {\n"
    "\t\t@Component { bearer = material; }\n"
    "\t}\n"
    "\trequirement <'R-1'> mass {\n"
    "\t\tdoc /* The pump shall have a mass of no more than 40 kg. */\n"
    "\t}\n"
    "}\n"
)
INIT = ["init", "--base", BASE, "--repository", REPOSITORY]


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A new git repository on the unborn branch ``main``, holding one source that uses the
    profile, as the working directory."""
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    directory = tmp_path.resolve() / "project"
    directory.mkdir()
    git(directory, "init", "-q")
    git(directory, "symbolic-ref", "HEAD", "refs/heads/main")
    (directory / "pump.sysml").write_text(MODEL, encoding="utf-8")
    monkeypatch.chdir(directory)
    monkeypatch.delenv(VARIABLE, raising=False)
    monkeypatch.delenv(standard_library.DEEP_VARIABLE, raising=False)
    monkeypatch.setattr(standard_library, "data_directory", lambda: tmp_path / "user-data")
    return directory


def commit(directory, message="Add the model"):
    git(directory, "add", "-A")
    git(directory, "commit", "-q", "-m", message)


def errors(capsys):
    return capsys.readouterr().err.splitlines()


def test_init_then_report_needs_no_other_option(project, library, monkeypatch, capsys):
    monkeypatch.setenv(VARIABLE, str(library))
    assert main([*INIT, "--profile"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == f"wrote {project / 'weft.toml'}"
    commit(project)
    assert main(["report", "main"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "# Traceability of refs/heads/main"
    assert any(line.startswith("| R-1 ") for line in lines)
    assert any("CMP-1" in line for line in lines)


def test_report_finds_the_configuration_from_a_directory_below_it(
    project, library, monkeypatch, capsys
):
    monkeypatch.setenv(VARIABLE, str(library))
    assert main([*INIT, "--profile"]) == 0
    (project / "notes").mkdir()
    (project / "notes" / "pump.sysml").write_text("package Unselected {\n", encoding="utf-8")
    commit(project)
    monkeypatch.chdir(project / "notes")
    capsys.readouterr()
    assert main(["report", "main"]) == 0
    assert capsys.readouterr().out.startswith("# Traceability of refs/heads/main\n")


@pytest.mark.parametrize(
    "command",
    [[], ["report"], ["docs"], ["mcp"], ["check"], ["validate"], ["init"], ["library"], ["sync"]],
)
def test_the_help_holds_no_restructuredtext_markup(capsys, command):
    with pytest.raises(SystemExit) as exited:
        main([*command, "--help"])
    assert exited.value.code == 0
    assert "`" not in capsys.readouterr().out


def test_an_option_overrides_the_model_table(project, library, monkeypatch, capsys):
    monkeypatch.setenv(VARIABLE, str(library))
    assert main([*INIT, "--profile"]) == 0
    (project / "plain.sysml").write_text(
        "package Plain {\n\trequirement <'R-2'> plain;\n}\n", encoding="utf-8"
    )
    commit(project)
    capsys.readouterr()
    assert main(["report", "main", "--sources", "plain.sysml", "--no-profile"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith("| R-2 ") for line in lines)
    assert not any(line.startswith("| R-1 ") for line in lines)
    assert main(["report", "main", "--no-profile"]) == 1
    assert errors(capsys)[0].startswith("weft: unresolved references: pump.sysml:")


def test_init_writes_the_project_the_model_and_the_current_branch(project, capsys):
    git(project, "symbolic-ref", "HEAD", "refs/heads/feature/pump")
    assert main([*INIT, "--sources", "*.sysml", "--sources", "parts/*.sysml"]) == 0
    configuration = read_configuration(project / "weft.toml")
    assert configuration.base == BASE
    assert configuration.repository == REPOSITORY
    assert configuration.model == ModelSettings(("*.sysml", "parts/*.sysml"), False)
    assert configuration.refs == (RecordedRef("branch", "feature/pump", current=True),)
    assert sorted(path.name for path in project.iterdir() if path.name != ".git") == [
        "pump.sysml",
        "weft.toml",
    ]
    printed = capsys.readouterr().out
    assert "git add" in printed and "weft report feature/pump" in printed


def test_init_selects_the_sources_of_the_working_directory_by_default(project):
    assert main(INIT) == 0
    assert read_configuration(project / "weft.toml").model == ModelSettings(("*.sysml",), False)


def test_init_does_not_write_over_a_configuration(project, capsys):
    (project / "weft.toml").write_text("kept", encoding="utf-8")
    assert main(INIT) == 1
    assert errors(capsys) == [
        f"weft: {project / 'weft.toml'} exists; weft init does not write over it"
    ]
    assert (project / "weft.toml").read_text(encoding="utf-8") == "kept"


def test_init_invents_no_base(project, capsys):
    with pytest.raises(SystemExit) as exited:
        main(["init", "--repository", REPOSITORY])
    assert exited.value.code == 2
    assert "--base" in capsys.readouterr().err
    assert not (project / "weft.toml").exists()


@pytest.mark.parametrize("base", ["https://example.org/no-separator", "relative/", "x:/"])
def test_init_refuses_a_base_that_is_not_an_absolute_iri_ending_in_a_separator(
    project, capsys, base
):
    assert main(["init", "--base", base, "--repository", REPOSITORY]) == 1
    (error,) = errors(capsys)
    assert "project.base must be an absolute IRI ending in '/' or '#'" in error
    assert not (project / "weft.toml").exists()


def test_init_reports_every_value_it_refuses(project, capsys):
    (project / "weft.toml").write_text("kept", encoding="utf-8")
    git(project, "commit", "-q", "--allow-empty", "-m", "Empty")
    git(project, "checkout", "-q", "--detach")
    arguments = ["init", "--base", "relative/", "--repository", "none", "--sources", "/a.sysml"]
    assert main(arguments) == 1
    found = errors(capsys)
    assert len(found) == 5
    assert "exists; weft init does not write over it" in found[0]
    assert "HEAD names no branch" in found[1]
    assert "project.base must be" in found[2]
    assert "project.repository must be an absolute IRI" in found[3]
    assert "model.sources must be a /-separated pattern" in found[4]


@pytest.mark.parametrize(
    ("remote", "iri"),
    [
        ("git@github.com:o/r.git", "ssh://git@github.com/~/o/r.git"),
        ("git@[::1]:o/r.git", "ssh://git@[::1]/~/o/r.git"),
        ("git@host:/srv/r.git", "ssh://git@host/srv/r.git"),
        ("git@host:~/r.git", "ssh://git@host/~/r.git"),
        ("git@host:~other/r.git", "ssh://git@host/~other/r.git"),
        ("git@[fe80::1%eth0]:/srv/r.git", "ssh://git@[fe80::1%25eth0]/srv/r.git"),
    ],
)
def test_init_names_the_iri_forms_for_gits_short_ssh_remote(project, capsys, remote, iri):
    assert main(["init", "--base", BASE, "--repository", remote]) == 1
    assert errors(capsys) == [
        f"weft: --repository {remote} is git's short form of an SSH remote and "
        f"not an IRI; give {iri} or the https:// form"
    ]
    assert not (project / "weft.toml").exists()
    assert main(["init", "--base", BASE, "--repository", iri]) == 0


def test_init_in_a_bare_repository_does_not_name_git_init(tmp_path, monkeypatch, capsys):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    bare = tmp_path / "bare.git"
    bare.mkdir()
    git(bare, "init", "-q", "--bare")
    monkeypatch.chdir(bare)
    assert main(INIT) == 1
    (error,) = errors(capsys)
    assert error.endswith("or a bare repository, which has no working tree")
    assert not (bare / "weft.toml").exists()


def test_init_names_git_init_outside_a_git_working_tree(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.resolve()))
    directory = tmp_path / "plain"
    directory.mkdir()
    monkeypatch.chdir(directory)
    assert main(INIT) == 1
    (error,) = errors(capsys)
    assert error.endswith("is not in a git working tree; run git init first")
    assert not (directory / "weft.toml").exists()


def test_a_command_outside_a_git_working_tree_names_git_init_before_weft_init(
    tmp_path, library, monkeypatch, capsys
):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    monkeypatch.setenv(VARIABLE, str(library))
    monkeypatch.setenv("LC_ALL", "C")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.resolve()))
    directory = tmp_path.resolve() / "plain"
    directory.mkdir()
    monkeypatch.chdir(directory)
    for arguments in (["report", "main"], ["sync", "issues"]):
        assert main(arguments) == 1
        assert errors(capsys) == [
            f"weft: no weft.toml in {directory}, which is not in a git working tree; run git "
            "init and then weft init to write one, or give --configuration"
        ]


def test_a_command_in_a_bare_repository_does_not_name_git_init(
    tmp_path, library, monkeypatch, capsys
):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    monkeypatch.setenv(VARIABLE, str(library))
    git(tmp_path, "init", "-q", "--bare")
    monkeypatch.chdir(tmp_path)
    assert main(["report", "main"]) == 1
    (error,) = errors(capsys)
    assert "git init" not in error and "--configuration" in error


def test_a_command_without_a_configuration_names_weft_init(project, library, monkeypatch, capsys):
    monkeypatch.setenv(VARIABLE, str(library))
    assert main(["report", "main"]) == 1
    (error,) = errors(capsys)
    assert error.startswith(f"weft: no weft.toml in {project} ")
    assert "run weft init" in error and "--configuration" in error


def test_report_states_every_problem_that_stops_it_at_once(project, capsys):
    (project / "weft.toml").write_text(
        f'[project]\nbase = "{BASE}"\n\n[branch.main]\ncurrent = true\n', encoding="utf-8"
    )
    assert main(["report", "trunk", "--compare", "v1"]) == 1
    found = errors(capsys)
    assert len(found) == 5
    for way in ("--library", VARIABLE, "weft library install"):
        assert way in found[0]
    assert found[1] == (
        f"weft: {project / 'weft.toml'}: model.sources is not set, and no --sources is given"
    )
    assert found[2] == "weft: project.repository is not set"
    assert found[3].startswith("weft: 'trunk' is not a recorded ref")
    assert found[4].startswith("weft: 'v1' is not a recorded ref")


def test_report_states_every_problem_of_the_configuration_at_once(
    project, library, monkeypatch, capsys
):
    monkeypatch.setenv(VARIABLE, str(library))
    (project / "weft.toml").write_text(
        '[project]\nbase = "relative/"\n\n[model]\nsources = "*.sysml"\n\n[branch."a..b"]\n',
        encoding="utf-8",
    )
    assert main(["report", "main"]) == 1
    found = errors(capsys)
    assert len(found) == 3
    assert all(error.startswith(f"weft: {project / 'weft.toml'}: ") for error in found)


def test_the_root_is_the_directory_of_the_configuration(project, library, monkeypatch, capsys):
    monkeypatch.setenv(VARIABLE, str(library))
    assert main([*INIT, "--profile"]) == 0
    commit(project)
    (project / "empty").mkdir()
    monkeypatch.chdir(project / "empty")
    capsys.readouterr()
    assert main(["report", "main", "--configuration", "../weft.toml"]) == 0
    assert any(line.startswith("| R-1 ") for line in capsys.readouterr().out.splitlines())
    assert main(["report", "main", "--configuration", "../weft.toml", "--root", "."]) == 1
    assert errors(capsys)[0].endswith("under . matches ['*.sysml']")


def test_weft_mcp_leaves_the_settings_it_is_not_given_to_the_configuration(
    project, library, monkeypatch
):
    pytest.importorskip("mcp")
    from weft import service

    served: list[service.Project] = []
    monkeypatch.setattr(service, "serve", served.append)
    monkeypatch.setenv(VARIABLE, str(library))
    assert main(INIT) == 0
    assert main(["mcp"]) == 0
    assert main(["mcp", "--sources", "a.sysml", "--profile", "--root", "."]) == 0
    assert served[0] == service.Project(project, project / "weft.toml", None, library, None)
    assert served[1].patterns == ("a.sysml",) and served[1].profile is True
    assert str(served[1].root) == "."


def test_weft_mcp_states_a_missing_library_and_a_missing_configuration_at_once(project, capsys):
    pytest.importorskip("mcp")
    assert main(["mcp"]) == 1
    found = errors(capsys)
    assert len(found) == 2
    assert "weft library install" in found[0]
    assert "run weft init" in found[1]


def test_weft_mcp_does_not_start_without_a_library(project, monkeypatch, capsys):
    pytest.importorskip("mcp")
    from weft import service

    served: list[service.Project] = []
    monkeypatch.setattr(service, "serve", served.append)
    assert main(INIT) == 0
    assert main(["mcp"]) == 1
    (error,) = errors(capsys)
    assert "weft library install" in error
    assert served == []


def fill(directory):
    """Make ``directory`` with the files a command looks for in a standard library."""
    directory.mkdir(parents=True)
    for name in standard_library.NAMED_FILES:
        (directory / name).touch()


def test_every_command_refuses_a_directory_that_does_not_hold_the_library(
    project, tmp_path, monkeypatch, capsys
):
    pytest.importorskip("sysmlv2")
    pytest.importorskip("mcp")
    other = tmp_path / "other"
    other.mkdir()
    refused = [
        f"weft: the standard library directory {other} does not hold the SysML v2 standard "
        "library: no ScalarValues.kerml or SysML.sysml is at or below it"
    ]
    assert main(INIT) == 0
    commit(project)
    capsys.readouterr()
    option = ["--library", str(other)]
    for arguments, status in (
        (["check"], 2),
        (["validate"], 2),
        (["report", "main"], 1),
        (["docs", "main", "--output", str(tmp_path / "site")], 1),
        (["mcp"], 1),
    ):
        assert main([*arguments, *option]) == status
        assert errors(capsys) == refused
    monkeypatch.setenv(VARIABLE, str(other))
    assert main(["library", "path"]) == 1
    assert errors(capsys) == refused


def subparsers(command):
    """Yield ``command`` and each parser below it, with its program name."""
    yield command.prog, command
    for action in command._actions:
        if isinstance(action, argparse._SubParsersAction):
            for below in action.choices.values():
                yield from subparsers(below)


def test_every_command_that_takes_a_library_takes_the_deep_search():
    taking = {
        name
        for name, command in subparsers(cli.parser())
        if "--library" in command._option_string_actions
    }
    assert taking >= {f"weft {name}" for name in ("report", "docs", "mcp", "check", "validate")}
    assert taking == {
        name
        for name, command in subparsers(cli.parser())
        if standard_library.DEEP_OPTION in command._option_string_actions
    }


@pytest.fixture
def nested(tmp_path, library):
    """A directory nine levels above a copy of the standard library's directory."""
    top = tmp_path / "nested"
    above = top.joinpath("a", "b", "c", "d", "e", "f", "g", "h")
    above.mkdir(parents=True)
    shutil.copytree(library, above / "i")
    return top


def test_the_deep_search_writes_one_line_to_standard_error_before_the_result(
    configured, nested, monkeypatch, capsys
):
    monkeypatch.setenv(VARIABLE, str(nested))
    announced = (
        f"weft: the search of {nested} for the standard library is not limited in depth and "
        "can take minutes in a large directory"
    )
    assert main(["check", "--json"]) == 2
    (refused,) = errors(capsys)
    assert "at most 8 levels below it; give --deep-library-search or set " in refused
    assert main(["check", "--json", "--deep-library-search"]) == 0
    captured = capsys.readouterr()
    assert captured.err.splitlines() == [announced]
    assert json.loads(captured.out)["passed"] is True
    assert json.loads(captured.out)["warnings"] == []
    monkeypatch.setenv(standard_library.DEEP_VARIABLE, "1")
    assert main(["library", "path"]) == 0
    captured = capsys.readouterr()
    assert (captured.out, captured.err.splitlines()) == (f"{nested}\n", [announced])


def test_the_deep_search_of_weft_mcp_writes_nothing_to_standard_output(
    configured, nested, monkeypatch, capsys
):
    pytest.importorskip("mcp")
    from weft import service

    served: list[service.Project] = []
    monkeypatch.setattr(service, "serve", served.append)
    monkeypatch.setenv(VARIABLE, str(nested))
    monkeypatch.setenv(standard_library.DEEP_VARIABLE, "1")
    assert main(["mcp"]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith(f"weft: the search of {nested} ")
    assert [project.library for project in served] == [nested]
    monkeypatch.setattr(sys, "stderr", None)
    assert main(["mcp"]) == 0
    assert capsys.readouterr().out == ""


def test_library_path_prints_the_directory_a_command_would_use(
    project, tmp_path, monkeypatch, capsys
):
    assert main(["library", "path"]) == 1
    (error,) = errors(capsys)
    for way in ("--library", VARIABLE, "weft library install"):
        assert way in error
    installed = standard_library.installed_directory()
    fill(installed)
    assert main(["library", "path"]) == 0
    assert capsys.readouterr().out == f"{installed}\n"
    named = tmp_path / "named"
    fill(named)
    monkeypatch.setenv(VARIABLE, str(named))
    assert main(["library", "path"]) == 0
    assert capsys.readouterr().out == f"{named}\n"


def test_library_install_fills_the_per_user_directory_and_prints_it(project, monkeypatch, capsys):
    fetched = []

    def checkout(root, *arguments):
        fetched.append(arguments)
        if arguments[0] == "checkout":
            fill(root / standard_library.DIRECTORY)
        return b""

    monkeypatch.setattr(standard_library, "git", checkout)
    assert main(["library", "install"]) == 0
    installed = standard_library.installed_directory()
    assert capsys.readouterr().out == f"{installed}\n"
    assert standard_library.pinned_commit() in fetched[-2]
    assert main(["library", "path"]) == 0
    assert capsys.readouterr().out == f"{installed}\n"


BROKEN = "package Broken {\n\tpart valve : Missing;\n}\n"
UNRESOLVED = "broken.sysml:2:15: warning: unresolved reference `Missing`"
SATISFIED_BY_A_DEFINITION = (
    "package Claim {\n"
    "\tpart def <'x'> X;\n"
    "\tpart <'x'> x : X;\n"
    "\trequirement <'R-2'> r;\n"
    "\tsatisfy r by x;\n"
    "}\n"
)
NOT_A_FEATURE = (
    "claim.sysml:5:15: error: A feature reference expression must name a feature "
    "[validateFeatureReferenceExpressionReferentIsFeature]"
)
POLICY = """@prefix ex: <https://example.org/weft/cli-test/policy#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix sysml: <https://www.omg.org/spec/SysML/20250201/> .
@prefix tk: <https://example.org/weft/toolkit-vocab#> .

ex:RationaleShape a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:property [
        sh:path tk:declaredName ;
        sh:hasValue "rationale" ;
        sh:severity sh:Violation ;
        sh:message "A requirement is not named rationale." ;
    ] .
"""
RULE_POLICY = """@prefix ex: <https://example.org/weft/cli-test/policy#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix sysml: <https://www.omg.org/spec/SysML/20250201/> .

ex:MarkedShape a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:rule [
        a sh:TripleRule ;
        sh:subject sh:this ;
        sh:predicate ex:marked ;
        sh:object true ;
    ] .
"""
BLOCKED_SDK = """
import sys

class Blocked:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in ("mcp", "typing_extensions", "pydantic"):
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)

sys.meta_path.insert(0, Blocked())
from weft.cli import main

status = main(sys.argv[1:])
assert not {"mcp", "typing_extensions", "pydantic"} & set(sys.modules)
sys.exit(status)
"""


@pytest.fixture
def configured(project, library, monkeypatch, capsys):
    """The project with its first configuration, the standard library named, and its
    files in the index."""
    pytest.importorskip("sysmlv2")
    monkeypatch.setenv(VARIABLE, str(library))
    assert main([*INIT, "--profile"]) == 0
    git(project, "add", "-A")
    capsys.readouterr()
    return project


def served(directory, library):
    from weft.service import Project

    return Project(directory, directory / "weft.toml", None, library, None)


def test_check_passes_a_model_without_findings(configured, capsys):
    assert main(["check"]) == 0
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "")


def test_check_writes_one_line_per_finding_and_fails(configured, capsys):
    (configured / "broken.sysml").write_text(BROKEN, encoding="utf-8")
    assert main(["check"]) == 0
    assert errors(capsys) == ["weft: broken.sysml is not tracked by git and was not read"]
    git(configured, "add", "-A")
    assert main(["check"]) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == (f"{UNRESOLVED}\n", "")


def test_a_parse_error_in_an_imported_package_is_named_with_its_position(configured, capsys):
    (configured / "valves.sysml").write_text(
        "package Valves {\n\tpart def Valve\n}\n", encoding="utf-8"
    )
    (configured / "use.sysml").write_text(
        "package Use {\n\tprivate import Valves::*;\n\tpart v : Valve;\n}\n", encoding="utf-8"
    )
    commit(configured)
    for arguments, status in (
        (["validate"], 2),
        (["validate", "main"], 2),
        (["report", "main"], 1),
    ):
        assert main(arguments) == status
        assert errors(capsys) == [
            "weft: sources that do not parse: valves.sysml:2:16: missing `;` at end of declaration"
        ]


def test_check_reports_a_satisfy_target_that_names_a_definition_at_the_target(configured, capsys):
    (configured / "claim.sysml").write_text(SATISFIED_BY_A_DEFINITION, encoding="utf-8")
    git(configured, "add", "-A")
    assert main(["check"]) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == (f"{NOT_A_FEATURE}\n", "")


def test_check_writes_the_tools_output_as_json(configured, library, capsys):
    from weft.service import check

    (configured / "broken.sysml").write_text(BROKEN, encoding="utf-8")
    git(configured, "add", "-A")
    assert main(["check", "--json"]) == 1
    written = json.loads(capsys.readouterr().out)
    assert written.pop("warnings") == []
    assert written == check(served(configured, library))
    assert written["passed"] is False and len(written["findings"]) == 1
    assert written["notes"] == []


def test_check_limits_the_findings_it_writes_to_the_paths_and_still_fails(configured, capsys):
    (configured / "broken.sysml").write_text(BROKEN, encoding="utf-8")
    git(configured, "add", "-A")
    assert main(["check", "pump.sysml"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "weft: the findings are in sources outside the paths given: broken.sysml\n"
    )
    assert main(["check", "broken.sysml"]) == 1
    assert capsys.readouterr().out == f"{UNRESOLVED}\n"


def test_check_exits_with_2_when_it_cannot_run(configured, monkeypatch, capsys):
    assert main(["check", "absent.sysml"]) == 2
    assert errors(capsys) == ["weft: ['absent.sysml'] name no source of the project"]
    (configured / "weft.toml").write_text("[project]\n", encoding="utf-8")
    assert main(["check"]) == 2
    assert errors(capsys) == [f"weft: {configured / 'weft.toml'}: project.base is not set"]
    monkeypatch.delenv(VARIABLE)
    (configured / "weft.toml").unlink()
    assert main(["check"]) == 2
    found = errors(capsys)
    assert len(found) == 2
    assert "weft library install" in found[0] and "run weft init" in found[1]
    with pytest.raises(SystemExit) as exited:
        main(["check", "--no-such-option"])
    assert exited.value.code == 2


def test_check_with_both_options_does_not_read_the_configuration(configured, capsys):
    (configured / "weft.toml").write_text("[project]\n", encoding="utf-8")
    assert main(["check", "--sources", "*.sysml", "--profile"]) == 0
    assert main(["check", "--sources", "*.sysml", "--no-profile"]) == 1
    assert capsys.readouterr().out.startswith("pump.sysml:2:")


def test_validate_passes_the_working_tree_with_warnings(configured, capsys):
    assert main(["validate"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "working tree: passed (health weakened, conforms false)"
    assert lines[1].startswith("Warning (")
    index = lines.index("  R-1: No verification case verifies the requirement.")
    assert lines[index + 1] == (
        "    shape: https://example.org/weft/shapes#RequirementVerificationCaseShape"
    )
    assert not any(line.startswith("Violation") for line in lines)


def with_policy(directory):
    """Add a policy shape at Violation that the requirement of ``MODEL`` does not meet."""
    (directory / "policy").mkdir()
    (directory / "policy" / "project.ttl").write_text(POLICY, encoding="utf-8")
    path = directory / "weft.toml"
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text.replace("[project]\n", '[project]\nshapes = ["policy/*.ttl"]\n'), encoding="utf-8"
    )
    git(directory, "add", "-A")


def test_validate_fails_on_a_violation_and_groups_the_results_by_severity(configured, capsys):
    with_policy(configured)
    assert main(["validate"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "working tree: failed (health compromised, conforms false)"
    assert lines[1:5] == [
        "Violation (1)",
        "  R-1: A requirement is not named rationale.",
        "    shape: https://example.org/weft/cli-test/policy#RationaleShape",
        "    path: https://example.org/weft/toolkit-vocab#declaredName",
    ]
    assert lines.index("Violation (1)") < next(
        index for index, line in enumerate(lines) if line.startswith("Warning (")
    )


UNNAMED_POLICY = """@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix sysml: <https://www.omg.org/spec/SysML/20250201/> .
@prefix tk: <https://example.org/weft/toolkit-vocab#> .

[] a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:not [ sh:property [ sh:path tk:declaredName ; sh:hasValue "mass" ] ] ;
    sh:severity sh:Violation ;
    sh:message "A requirement is named mass." .
"""


def test_validate_writes_no_shape_line_for_a_shape_without_an_iri(configured, capsys):
    with_policy(configured)
    (configured / "policy" / "project.ttl").write_text(UNNAMED_POLICY, encoding="utf-8")
    assert main(["validate"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[1:3] == ["Violation (1)", "  R-1: A requirement is named mass."]
    assert not lines[3].startswith("    shape:")
    assert "None" not in "\n".join(lines)


UNNAMED = """package Pumps {
	private import WeftProfile::*;
	part <'CMP-1'> pump { @Component; }
	part valve { @Component; }
	part { @Component; }
	part <'BOX'> box { metadata Component about pump, valve; }
	part rack { metadata Component about pump; }
	part { metadata Component about box; }
	part <'TANK'> tank { metadata Component about tank, pump; }
	requirement { doc /* The pump moves water. */ }
}
"""


@pytest.fixture
def unnamed(configured):
    """The project with ``UNNAMED`` as its only source."""
    (configured / "pump.sysml").write_text(UNNAMED, encoding="utf-8")
    git(configured, "add", "-A")
    return configured


def test_validate_names_an_unnamed_element_by_the_one_it_annotates_or_its_owner(unnamed, capsys):
    assert main(["validate"]) == 1
    lines = capsys.readouterr().out.splitlines()
    missing = "A Component metadata usage gives no bearer value."
    labels = {line.removesuffix(f": {missing}") for line in lines if line.endswith(missing)}
    by_iri = {label for label in labels if label.startswith(f"  {BASE}element/")}
    assert labels - by_iri == {
        "  Component metadata of CMP-1",
        "  Component metadata of Pumps::valve",
        "  Component metadata of CMP-1, Pumps::valve (in BOX)",
        "  Component metadata of CMP-1 (in Pumps::rack)",
        "  Component metadata of BOX",
        "  Component metadata of CMP-1, TANK",
    }
    assert len(by_iri) == 1
    assert "  RequirementUsage of Pumps: A requirement has no declared short name." in lines
    assert (
        "  PartUsage of Pumps: An element carrying a Weft stereotype has no declared short name."
        in lines
    )


METADATA_POLICY = """@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix sysml: <https://www.omg.org/spec/SysML/20250201/> .
@prefix tk: <https://example.org/weft/toolkit-vocab#> .

<https://example.org/weft/cli-test/policy#NamedMetadata> a sh:NodeShape ;
    sh:targetClass sysml:MetadataUsage ;
    sh:property [ sh:path tk:declaredName ; sh:minCount 1 ; sh:message "No name." ] .
"""


def test_validate_names_metadata_of_a_standard_library_definition_by_its_metaclass(
    configured, capsys
):
    with_policy(configured)
    (configured / "policy" / "project.ttl").write_text(METADATA_POLICY, encoding="utf-8")
    (configured / "pump.sysml").write_text(
        "package Pumps {\n"
        "\tprivate import VerificationCases::*;\n"
        "\trequirement <'R-1'> mass { @VerificationMethod { kind = "
        "VerificationMethodKind::test; } }\n"
        "}\n",
        encoding="utf-8",
    )
    assert main(["validate"]) == 1
    assert "  MetadataUsage of R-1: No name." in capsys.readouterr().out.splitlines()


def test_validate_writes_a_value_line_only_for_a_value_that_is_not_the_focus_node(
    configured, capsys
):
    with_policy(configured)
    (configured / "policy" / "project.ttl").write_text(
        UNNAMED_POLICY.replace(
            'sh:not [ sh:property [ sh:path tk:declaredName ; sh:hasValue "mass" ] ]',
            'sh:property [ sh:path tk:declaredName ; sh:pattern "^x" ; sh:message "Not x." ]',
        ),
        encoding="utf-8",
    )
    main(["validate"])
    lines = capsys.readouterr().out.splitlines()
    assert "  R-1: A requirement has no verification method." in lines
    assert [line for line in lines if line.startswith("    value:")] == ["    value: mass"]


def test_validate_as_json_names_an_unnamed_element_and_its_value_by_iri(unnamed, library, capsys):
    from weft.service import validate

    assert main(["validate", "--json"]) == 1
    written = capsys.readouterr().out
    expected = validate(served(unnamed, library))
    added = {"rules_not_run": {"count": 0, "shapes": []}, "warnings": []}
    assert written == json.dumps({**expected, **added}, indent=2) + "\n"
    first = expected["results"][0]
    assert str(first["focus_node"]).startswith(f"{BASE}element/")
    assert first == {
        "severity": "Violation",
        "shape": "https://example.org/weft/shapes#ComponentBearerShape",
        "focus_node": first["focus_node"],
        "path": None,
        "value": first["focus_node"],
        "message": "A Component metadata usage gives no bearer value.",
    }


def test_validate_escapes_a_lone_surrogate_in_a_message(configured, capsys):
    with_policy(configured)
    (configured / "policy" / "project.ttl").write_text(
        UNNAMED_POLICY.replace("A requirement is named mass.", "lone \\uD800 x"),
        encoding="utf-8",
    )
    assert main(["validate"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[1:3] == ["Violation (1)", "  R-1: lone \\ud800 x"]


def test_validate_sets_the_untargeted_nodes_apart_from_the_info_results(configured, capsys):
    assert main(["validate"]) == 0
    last = capsys.readouterr().out.splitlines()[-1]
    assert last.startswith("Untargeted nodes (Info): ")
    assert last.endswith(" typed nodes are the target of no shape")


def test_validate_writes_the_tools_output_as_json(configured, library, capsys):
    from weft.service import validate

    with_policy(configured)
    assert main(["validate", "--json"]) == 1
    written = json.loads(capsys.readouterr().out)
    assert written.pop("rules_not_run") == {"count": 0, "shapes": []}
    assert written.pop("warnings") == []
    assert written == validate(served(configured, library))
    assert written["passed"] is False
    assert [result["severity"] for result in written["results"]][0] == "Violation"


def test_validate_counts_the_rules_of_the_shapes_it_does_not_run(configured, capsys):
    with_policy(configured)
    (configured / "policy" / "rules.ttl").write_text(RULE_POLICY, encoding="utf-8")
    git(configured, "add", "-A")
    assert main(["validate"]) == 1
    captured = capsys.readouterr()
    assert captured.out.splitlines()[1] == (
        "SHACL rules not run: 1 sh:rule value, "
        "declared by https://example.org/weft/cli-test/policy#MarkedShape"
    )
    (warned,) = captured.err.splitlines()
    assert warned.startswith("weft: warning from holonic.")
    assert main(["validate", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["rules_not_run"] == {
        "count": 1,
        "shapes": ["https://example.org/weft/cli-test/policy#MarkedShape"],
    }


def test_validate_writes_no_rules_line_for_shapes_without_a_rule(configured, capsys):
    with_policy(configured)
    assert main(["validate"]) == 1
    assert not any(
        line.startswith("SHACL rules not run") for line in capsys.readouterr().out.splitlines()
    )


def test_validate_reads_a_recorded_ref_at_its_commit(configured, capsys):
    commit(configured)
    head = git(configured, "rev-parse", "HEAD")
    with_policy(configured)
    assert main(["validate", "main"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == (
        f"main at {head}: passed (health weakened, conforms false)"
    )
    assert main(["validate", "main", "--json"]) == 0
    written = json.loads(capsys.readouterr().out)
    assert (written["commit"], written["configured_at"]) == (head, head)
    assert written["holon"] == f"{BASE}holon/branch/main"
    assert main(["validate"]) == 1


def test_validate_of_a_recorded_ref_does_not_project_it(configured, monkeypatch, capsys):
    commit(configured)
    projected = []
    project = versions.project

    def recorded(*arguments, **keywords):
        projected.append(arguments)
        return project(*arguments, **keywords)

    monkeypatch.setattr(versions, "project", recorded)
    assert main(["validate", "main"]) == 0
    assert projected == []
    assert main(["report", "main"]) == 0
    assert len(projected) == 1


@pytest.mark.parametrize("command", ["check", "mcp"])
def test_a_subcommand_runs_with_the_collector_thresholds_and_restores_them(command, monkeypatch):
    before = gc.get_threshold()
    seen = []

    def recording(arguments):
        seen.append(gc.get_threshold())
        return ""

    monkeypatch.setitem(cli.COMMANDS, command, recording)
    assert main([command]) == 0
    assert seen == [(100_000, 50, 100)]
    assert gc.get_threshold() == before


@pytest.mark.parametrize(
    ("traceback", "raised"),
    [
        ([], RuntimeError("stop")),
        (["--traceback"], RuntimeError("stop")),
        ([], SystemExit(3)),
        (["--traceback"], SystemExit(3)),
    ],
)
def test_the_collector_thresholds_are_restored_when_a_subcommand_raises(
    traceback, raised, monkeypatch, capsys
):
    earlier = (700, 10, 10)
    before = gc.get_threshold()
    seen = []

    def raising(arguments):
        seen.append(gc.get_threshold())
        raise raised

    monkeypatch.setitem(cli.COMMANDS, "check", raising)
    gc.set_threshold(*earlier)
    try:
        if traceback or isinstance(raised, SystemExit):
            with pytest.raises(type(raised)):
                main([*traceback, "check"])
        else:
            assert main(["check"]) == 2
        assert gc.get_threshold() == earlier
    finally:
        gc.set_threshold(*before)
    assert seen == [cli.COLLECTOR_THRESHOLDS]
    capsys.readouterr()


def test_importing_weft_leaves_the_collector_thresholds():
    source = Path(cli.__file__).parents[1]
    script = (
        "import gc; before = gc.get_threshold(); import weft, weft.cli, weft.service; "
        "print(gc.get_threshold() == before)"
    )
    environment = {**os.environ, "PYTHONPATH": str(source)}
    ran = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env=environment,
        check=True,
    )
    assert ran.stdout.strip() == "True"


def test_check_and_validate_make_no_network_request(configured, monkeypatch, capsys):
    commit(configured)

    def refused(*arguments, **keywords):
        raise AssertionError("the command made a network request")

    monkeypatch.setattr(socket, "socket", refused)
    assert main(["check"]) == 0
    assert main(["validate"]) == 0
    assert main(["validate", "main"]) == 0
    assert capsys.readouterr().err == ""


ISSUE_BASE = "https://github.com/example/cli-test/issues/"
ISSUE_SNAPSHOT = (
    "# synchronized-at: 2026-12-13T08:30:00Z\n"
    f"# synchronized-from: {ISSUE_BASE}\n"
    "number,state,state_reason,title,labels,pull_request,closed_at\n"
    "1,closed,completed,Hold the mass,,false,2026-12-01T09:00:00Z\n"
)


def test_validation_and_a_report_neither_synchronize_issues_nor_make_a_network_request(
    configured, monkeypatch, capsys
):
    from weft import issues

    with (configured / "weft.toml").open("a", encoding="utf-8") as configuration:
        configuration.write(
            f'\n[key-kind.issue]\nbase = "{ISSUE_BASE}"\n\n'
            '[source.issues-main]\nadapter = "issues"\npath = "issues.csv"\nref = "main"\n'
        )
    (configured / "issues.csv").write_text(ISSUE_SNAPSHOT, encoding="utf-8", newline="")
    commit(configured)

    def refused(*arguments, **keywords):
        raise AssertionError("the command synchronized issues or made a network request")

    monkeypatch.setattr(socket, "socket", refused)
    monkeypatch.setattr(issues, "read_issues", refused)
    monkeypatch.setattr(issues, "request_page", refused)
    monkeypatch.setitem(cli.COMMANDS, "sync", refused)
    assert main(["check"]) == 0
    assert main(["validate"]) == 0
    assert main(["validate", "main"]) == 0
    assert main(["report", "main"]) == 0
    assert "Issue state as synchronized at 2026-12-13T08:30:00Z (source holon issues-main)." in (
        capsys.readouterr().out.splitlines()
    )
    assert (configured / "issues.csv").read_text(encoding="utf-8") == ISSUE_SNAPSHOT


def test_validate_names_a_focus_element_without_a_short_name_by_its_qualified_name(
    configured, capsys
):
    (configured / "plain.sysml").write_text(
        "package Plain {\n\trequirement plain;\n}\n", encoding="utf-8"
    )
    git(configured, "add", "-A")
    assert main(["validate"]) == 0
    assert "  Plain::plain: A requirement has no declared short name." in (
        capsys.readouterr().out.splitlines()
    )


def test_validate_exits_with_2_when_it_cannot_run(configured, capsys):
    assert main(["validate", "v9"]) == 2
    assert errors(capsys)[0].startswith("weft: 'v9' is not a recorded ref")
    (configured / "weft.toml").write_text(
        '[project]\nbase = "relative/"\n\n[model]\nsources = 1\n', encoding="utf-8"
    )
    assert main(["validate"]) == 2
    assert len(errors(capsys)) == 2


def test_the_other_commands_still_exit_with_1_when_they_cannot_run(configured, capsys):
    assert main(["report", "v9"]) == 1
    assert main(INIT) == 1
    assert main(["sync", "issues"]) == 1
    assert errors(capsys)[-1].endswith('has adapter = "issues", the key kind "issue", and no "at"')


@pytest.mark.parametrize("command", ["check", "validate"])
def test_check_and_validate_run_without_the_mcp_sdk(configured, command):
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    completed = subprocess.run(
        [sys.executable, "-c", BLOCKED_SDK, command],
        cwd=configured,
        env=environment,
        capture_output=True,
        check=False,
    )
    assert (completed.returncode, completed.stderr.decode()) == (0, "")


BLOCKED_BINDINGS = """
import sys

class Blocked:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] == "sysmlv2":
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)

sys.meta_path.insert(0, Blocked())
from weft.cli import main

sys.exit(main(sys.argv[1:]))
"""
CANNOT_RUN = [(["check"], 2), (["validate"], 2), (["report", "main"], 1), (["mcp"], 1)]


@pytest.mark.parametrize(("command", "status"), CANNOT_RUN)
def test_a_command_without_the_bindings_writes_one_line_and_no_traceback(
    configured, command, status
):
    if command == ["mcp"]:
        pytest.importorskip("mcp")
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    completed = subprocess.run(
        [sys.executable, "-c", BLOCKED_BINDINGS, *command],
        cwd=configured,
        env=environment,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == status
    (line,) = completed.stderr.decode().splitlines()
    assert line.startswith("weft: the sysml-toolkit bindings (the Python package sysmlv2)")
    assert completed.stdout == b""


@pytest.mark.parametrize(
    ("command", "status", "function"),
    [
        (["check"], 2, "weft.service.checking"),
        (["validate"], 2, "weft.service.validation"),
        (["report", "main"], 1, "weft.versions.derive_models"),
    ],
)
def test_an_exception_main_does_not_name_writes_one_line_and_no_traceback(
    configured, monkeypatch, capsys, command, status, function
):
    def fail(*arguments):
        raise RuntimeError("the first line\nthe second line")

    monkeypatch.setattr(function, fail)
    assert main(command) == status
    captured = capsys.readouterr()
    assert captured.err == "weft: RuntimeError: the first line (and 1 more)\n"
    assert captured.out == ""


UNPARSED_POLICY = """@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix sysml: <https://www.omg.org/spec/SysML/20250201/> .

<https://example.org/weft/cli-test/policy#Unparsed> a sh:NodeShape ;
    sh:targetClass sysml:RequirementUsage ;
    sh:sparql [ sh:select "SELECT $this WHERE { nonsense" ] .
"""
RUN_MAIN = "import sys; from weft.cli import main; sys.exit(main(sys.argv[1:]))"


def run_main(directory, *arguments, **options):
    """Run ``weft`` in a process of its own, where no test fixture handles its log records."""
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    streams = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, **options}
    return subprocess.Popen(
        [sys.executable, "-c", RUN_MAIN, *arguments], cwd=directory, env=environment, **streams
    )


@pytest.mark.parametrize(
    ("arguments", "subject"),
    [
        (["validate"], "the working tree"),
        (["validate", "--json"], "the working tree"),
        (["validate", "main"], "refs/heads/main"),
    ],
)
def test_validate_writes_one_line_for_a_policy_shape_that_cannot_be_applied(
    configured, arguments, subject
):
    with_policy(configured)
    (configured / "policy" / "project.ttl").write_text(UNPARSED_POLICY, encoding="utf-8")
    commit(configured)
    output, error = run_main(configured, *arguments).communicate()
    (line,) = error.decode().splitlines()
    assert line.startswith(f"weft: the shapes cannot be applied to {subject}: ")
    assert output == b""
    raised = run_main(configured, "--traceback", *arguments)
    output, error = raised.communicate()
    assert raised.returncode == 1
    assert "Traceback (most recent call last):" in error.decode()
    assert "ServiceError: the shapes cannot be applied" in error.decode()


def test_the_traceback_option_raises_what_stops_a_command(configured, monkeypatch):
    def fail(*arguments):
        raise RuntimeError("stopped")

    monkeypatch.setattr("weft.service.checking", fail)
    with pytest.raises(RuntimeError, match="stopped"):
        main(["--traceback", "check"])
    assert main(["check"]) == 2


@pytest.mark.skipif(sys.platform == "win32", reason="a closed pipe is no BrokenPipeError there")
@pytest.mark.parametrize(
    ("arguments", "status"), [(["validate"], 2), (["check"], 2), (["library", "path"], 1)]
)
def test_a_closed_standard_output_gives_the_cannot_run_status_and_no_traceback(
    configured, arguments, status
):
    if arguments == ["check"]:
        (configured / "broken.sysml").write_text(BROKEN, encoding="utf-8")
    with_policy(configured)
    running = run_main(configured, *arguments)
    running.stdout.close()
    error = running.stderr.read()
    assert (running.wait(), error) == (status, b"")


POLICY_PREFIXES = """@prefix ex: <https://example.org/weft/cli-test/policy#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix sysml: <https://www.omg.org/spec/SysML/20250201/> .
@prefix tk: <https://example.org/weft/toolkit-vocab#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

"""
INVALID_LITERALS = (
    "ex:Counted a sh:NodeShape ; sh:targetClass sysml:RequirementUsage ;\n"
    '    sh:property [ sh:path tk:declaredName ; sh:minCount "x"^^xsd:integer ;\n'
    '        sh:maxCount "2023-13-45"^^xsd:date ] .\n'
)
STRING_COUNT = (
    "ex:Counted a sh:NodeShape ; sh:targetClass sysml:RequirementUsage ;\n"
    '    sh:property [ sh:path tk:declaredName ; sh:maxCount "2"^^xsd:string ] .\n'
)
INVALID_COMMENT = (
    'ex:Commented a sh:NodeShape ; rdfs:comment "x"^^xsd:integer ;\n'
    "    sh:targetClass sysml:RequirementUsage ;\n"
    "    sh:property [ sh:path tk:declaredName ; sh:maxCount 1 ] .\n"
)
UNLOADED = (
    "ex:Unloaded a sh:NodeShape ; sh:targetClass sysml:RequirementUsage ;\n"
    "    sh:qualifiedValueShape [ sh:class ex:Nothing ] ; sh:qualifiedMinCount 1 ;\n"
    "    sh:severity sh:Violation .\n"
)
UNLOADED_LINE = (
    "weft: warning from pyshacl-validate: ConstraintLoadWarning: "
    "QualifiedValueShapeConstraintComponent can only be present on a PropertyShape, not a "
    "NodeShape. For reference, see https://www.w3.org/TR/shacl/#QualifiedValueShapeConstraintComponent"
)
INVALID_COMMENT_LINE = (
    "weft: warning from rdflib.term: Failed to convert Literal lexical form to value. "
    "Datatype=http://www.w3.org/2001/XMLSchema#integer, Converter=<class 'int'>"
)
STRING_COUNT_REFUSAL = (
    "weft: error from pyshacl-validate: ConstraintLoadError: MaxCountConstraintComponent "
    "sh:maxCount must be a literal with datatype xsd:integer. "
    "For reference, see https://www.w3.org/TR/shacl/#MaxCountConstraintComponent"
)
STRING_COUNT_LINE = (
    "the shapes cannot be applied to {}: ConstraintLoadError: MaxCountConstraintComponent "
    "sh:maxCount must be a literal with datatype xsd:integer. (and 1 more)"
)
DEPENDENCY_LINE = re.compile(r"weft: (warning|error|critical) from [^\s:]+: \S.*")
VALIDATIONS = [
    (["validate"], "the working tree"),
    (["validate", "--json"], "the working tree"),
    (["validate", "main"], "refs/heads/main"),
]


def committed_policy(directory, shape):
    with_policy(directory)
    (directory / "policy" / "project.ttl").write_text(POLICY_PREFIXES + shape, encoding="utf-8")
    commit(directory)


@pytest.mark.parametrize(("arguments", "subject"), VALIDATIONS)
def test_a_shape_whose_literals_rdflib_logs_writes_one_line_per_record(
    configured, arguments, subject
):
    committed_policy(configured, INVALID_LITERALS)
    running = run_main(configured, *arguments)
    output, error = running.communicate()
    *warned, line = error.decode().splitlines()
    assert all(DEPENDENCY_LINE.fullmatch(warning) for warning in warned)
    assert warned[0].startswith(
        "weft: warning from rdflib.term: Failed to convert Literal lexical form to value. "
    )
    assert line.startswith(f"weft: the shapes cannot be applied to {subject}: ")
    assert (running.returncode, output) == (2, b"")


@pytest.mark.parametrize(("arguments", "subject"), VALIDATIONS)
def test_a_shape_pyshacl_refuses_with_its_own_log_handler_writes_one_line_per_record(
    configured, arguments, subject
):
    committed_policy(configured, STRING_COUNT)
    running = run_main(configured, *arguments)
    output, error = running.communicate()
    assert error.decode().splitlines() == [
        STRING_COUNT_REFUSAL,
        f"weft: {STRING_COUNT_LINE.format(subject)}",
    ]
    assert (running.returncode, output) == (2, b"")


@pytest.mark.parametrize(
    "arguments", [["validate"], ["validate", "--json"], ["validate", "main"], ["report", "main"]]
)
def test_a_run_that_completes_writes_a_dependency_warning_as_one_line(configured, arguments):
    committed_policy(configured, INVALID_COMMENT)
    running = run_main(configured, *arguments)
    output, error = running.communicate()
    assert (running.returncode, error.decode().splitlines()) == (0, [INVALID_COMMENT_LINE])
    assert output
    traced = run_main(configured, "--traceback", *arguments)
    output, error = traced.communicate()
    assert traced.returncode == 0
    assert "Failed to convert Literal lexical form to value" in error.decode()
    assert "Traceback (most recent call last):" in error.decode()


@pytest.mark.parametrize("arguments", [["validate"], ["validate", "--json"], ["validate", "main"]])
def test_a_constraint_pyshacl_skips_is_one_warning_line_beside_a_passing_validation(
    configured, arguments
):
    committed_policy(configured, UNLOADED)
    running = run_main(configured, *arguments)
    output, error = running.communicate()
    assert (running.returncode, error.decode().splitlines()) == (0, [UNLOADED_LINE])
    if "--json" in arguments:
        written = json.loads(output)
        assert (written["passed"], written["warnings"]) == (True, [UNLOADED_LINE])
    else:
        assert ": passed (" in output.decode().splitlines()[0]


def logging_state():
    root = logging.getLogger()
    return (
        logging.root.manager.disable,
        logging.lastResort,
        list(root.handlers),
        root.level,
        dict(cli.COMMAND_THREADS),
    )


class Kept(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


def test_main_restores_the_logging_state_it_found(configured, monkeypatch, capsys):
    from weft.service import ServiceError

    committed_policy(configured, STRING_COUNT)
    kept = Kept()
    logging.getLogger().addHandler(kept)
    monkeypatch.setattr(logging, "lastResort", logging.NullHandler())
    logging.disable(logging.DEBUG)
    try:
        before = logging_state()
        assert main(["check"]) == 0
        assert logging_state() == before
        assert main(["validate"]) == 2
        assert logging_state() == before
        assert kept.records == []
        assert STRING_COUNT_REFUSAL in capsys.readouterr().err.splitlines()
        with pytest.raises(ServiceError, match="the shapes cannot be applied"):
            main(["--traceback", "validate"])
        assert logging_state() == before

        def interrupt(*arguments):
            raise KeyboardInterrupt

        def fail(*arguments):
            raise RuntimeError("stopped")

        monkeypatch.setattr("weft.service.validation", interrupt)
        with pytest.raises(KeyboardInterrupt):
            main(["validate"])
        assert logging_state() == before
        monkeypatch.setattr("weft.service.validation", fail)
        assert main(["validate"]) == 2
        assert logging_state() == before
        logging.getLogger("weft.service").warning("after main")
        assert [record.getMessage() for record in kept.records][-1] == "after main"
    finally:
        logging.disable(logging.NOTSET)
        logging.getLogger().removeHandler(kept)
    capsys.readouterr()


@pytest.fixture
def dependency():
    """A logger outside ``weft`` at DEBUG that does not propagate, with a handler that keeps
    its records."""
    logger = logging.getLogger("weft-test.dependency")
    kept = Kept()
    logger.addHandler(kept)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    yield logger, kept
    logger.removeHandler(kept)
    logger.setLevel(logging.NOTSET)
    logger.propagate = True


def test_a_record_below_warning_writes_nothing_and_reaches_no_handler(dependency, capsys):
    logger, kept = dependency
    with records_as_lines("validate"):
        logger.info("an info record")
        logger.debug("a debug record")
    assert capsys.readouterr().err == ""
    assert kept.records == []


def test_a_record_is_one_line_without_its_traceback_and_written_once(dependency, capsys):
    logger, kept = dependency
    with records_as_lines("validate"):
        try:
            raise ValueError("the first line\nthe second line")
        except ValueError:
            logger.warning("it failed:\n  %s", "the detail", exc_info=True)
        logger.error("an error")
        logger.error("an error")
        logging.getLogger("weft.service").warning("a record of Weft")
    assert capsys.readouterr().err == (
        "weft: warning from weft-test.dependency: it failed: the detail\n"
        "weft: error from weft-test.dependency: an error\n"
    )
    assert kept.records == []


def test_another_threads_records_reach_their_handlers(dependency, capsys):
    logger, kept = dependency
    with records_as_lines("validate"):
        other = threading.Thread(target=logger.warning, args=("from another thread",))
        other.start()
        other.join()
        logger.warning("from the command")
    assert [record.getMessage() for record in kept.records] == ["from another thread"]
    assert capsys.readouterr().err == "weft: warning from weft-test.dependency: from the command\n"


def test_weft_mcp_leaves_the_log_records_to_the_handlers(dependency, capsys):
    logger, kept = dependency
    with records_as_lines("mcp"):
        assert threading.get_ident() not in cli.COMMAND_THREADS
        logger.warning("served")
    with records_as_lines("validate"):
        assert threading.get_ident() in cli.COMMAND_THREADS
    assert threading.get_ident() not in cli.COMMAND_THREADS
    assert logging.Logger.callHandlers is cli.handle_as_line
    assert [record.getMessage() for record in kept.records] == ["served"]
    assert capsys.readouterr().err == ""


def test_a_wrapper_installed_during_a_command_keeps_working(dependency, monkeypatch, capsys):
    logger, kept = dependency
    wrapped = []
    with records_as_lines("validate"):
        inner = logging.Logger.callHandlers

        def wrapper(self, record):
            wrapped.append(record.getMessage())
            inner(self, record)

        monkeypatch.setattr(logging.Logger, "callHandlers", wrapper)
    logger.warning("after the first command")
    with records_as_lines("validate"):
        logger.warning("in the second command")
    logger.warning("after the second command")
    assert wrapped == [
        "after the first command",
        "in the second command",
        "after the second command",
    ]
    assert [record.getMessage() for record in kept.records] == [
        "after the first command",
        "after the second command",
    ]
    assert capsys.readouterr().err == (
        "weft: warning from weft-test.dependency: in the second command\n"
    )


def test_a_patch_started_in_a_command_and_stopped_after_it_leaves_logging_working(
    dependency, capsys
):
    logger, kept = dependency
    with records_as_lines("validate"):
        patch = mock.patch.object(logging.Logger, "callHandlers", lambda self, record: None)
        patch.start()
    patch.stop()
    with records_as_lines("validate"):
        logger.warning("in the second command")
    logger.warning("after the second command")
    assert [record.getMessage() for record in kept.records] == ["after the second command"]
    assert capsys.readouterr().err == (
        "weft: warning from weft-test.dependency: in the second command\n"
    )


RELOADED = """
import importlib, logging, sys, threading
import weft.cli as cli

class Kept(logging.Handler):
    def emit(self, record):
        print("handled:", record.getMessage())

log = logging.getLogger("dep.x")
log.addHandler(Kept())
log.propagate = False

def on_both_threads(message):
    log.warning(message)
    other = threading.Thread(target=log.warning, args=(message + " on another thread",))
    other.start()
    other.join()

with cli.records_as_lines("validate"):
    log.warning("in command 1")
importlib.reload(cli)
on_both_threads("before command 2")
with cli.records_as_lines("validate"):
    on_both_threads("in command 2")
on_both_threads("after command 2")
"""


def test_a_reload_of_the_module_after_a_command_leaves_logging_working():
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    completed = subprocess.run(
        [sys.executable, "-c", RELOADED], env=environment, capture_output=True, check=False
    )
    assert (completed.returncode, completed.stderr.decode().splitlines()) == (
        0,
        [
            "weft: warning from dep.x: in command 1",
            "weft: warning from dep.x: in command 2",
        ],
    )
    assert completed.stdout.decode().splitlines() == [
        "handled: before command 2",
        "handled: before command 2 on another thread",
        "handled: in command 2 on another thread",
        "handled: after command 2",
        "handled: after command 2 on another thread",
    ]


class Failing(io.StringIO):
    def write(self, text):
        raise RuntimeError("boom")


def test_a_warning_whose_write_raises_does_not_reach_the_logging_call(
    dependency, monkeypatch, capsys
):
    logger, _ = dependency
    monkeypatch.setattr(sys, "stderr", Failing())
    with records_as_lines("validate"):
        logger.warning("x")
        assert cli.warnings_written() == ["weft: warning from weft-test.dependency: x"]


def test_a_warning_line_escapes_control_characters(dependency, capsys):
    logger, _ = dependency
    with records_as_lines("validate"):
        logger.warning("caf\u00e9 \x1b[31mRED\x1b[0m\x00\x07\x9b\tend\u2028next\rfake")
    assert capsys.readouterr().err == (
        "weft: warning from weft-test.dependency: "
        "caf\u00e9 \\x1b[31mRED\\x1b[0m\\x00\\x07\\x9b\tend next fake\n"
    )


def test_an_error_line_of_weft_escapes_control_characters(configured, monkeypatch, capsys):
    def fail(*arguments):
        raise RuntimeError("an IRI \x1b]0;title\x07 here")

    monkeypatch.setattr("weft.service.checking", fail)
    assert main(["check"]) == 2
    assert capsys.readouterr().err == "weft: RuntimeError: an IRI \\x1b]0;title\\x07 here\n"


NOTE = (
    "requirement short-name collisions were checked within each library package only, "
    "because the configuration could not be read: "
)
PER_PACKAGE = f"weft: {NOTE}"


def test_the_notes_of_weft_escape_control_characters(configured, monkeypatch, capsys):
    cli.note_untracked(["a\x1b.sysml"])
    assert capsys.readouterr().err == "weft: a\\x1b.sysml is not tracked by git and was not read\n"
    checked = {
        "passed": False,
        "findings": [],
        "untracked": [],
        "notes": [f"{NOTE}c\x1b.toml: No such file or directory"],
    }
    monkeypatch.setattr("weft.service.checking", lambda *arguments: (checked, ["b\x1b.sysml"]))
    assert main(["check", "pump.sysml"]) == 1
    assert errors(capsys) == [
        f"{PER_PACKAGE}c\\x1b.toml: No such file or directory",
        "weft: the findings are in sources outside the paths given: b\\x1b.sysml",
    ]


def test_the_unresolved_key_note_escapes_control_characters(configured, monkeypatch, capsys):
    from types import SimpleNamespace

    from rdflib import Graph, URIRef

    from weft.adapters import SourceGraph, UnresolvedKey

    unresolved = UnresolvedKey(URIRef("urn:x:record"), "K-1", ())
    source = SimpleNamespace(
        configured=SimpleNamespace(name="tests\x1b"), graph=SourceGraph(Graph(), [unresolved])
    )
    monkeypatch.setattr("weft.sources.read_sources", lambda *arguments: [source])
    monkeypatch.setattr("weft.holons.build_holons", mock.Mock(side_effect=RuntimeError("stop")))
    commit(configured)
    assert main(["report", "main"]) == 1
    assert errors(capsys) == [
        "weft: tests\\x1b: the key 'K-1' of urn:x:record names 0 elements and links none",
        "weft: RuntimeError: stop",
    ]


BIDIRECTIONAL_CONTROLS = "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"


def test_escaped_writes_each_bidirectional_control_and_keeps_the_joiners():
    assert cli.escaped(f"a{BIDIRECTIONAL_CONTROLS}\u200c\u200d\tb") == (
        "a\\u061c\\u200e\\u200f\\u202a\\u202b\\u202c\\u202d\\u202e"
        "\\u2066\\u2067\\u2068\\u2069\u200c\u200d\tb"
    )


def test_escaped_writes_the_line_and_paragraph_separators():
    assert cli.escaped("a\u2028b\u2029c\x85d") == "a\\u2028b\\u2029c\\x85d"


SPLITLINES_BOUNDARIES = "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"
BOUNDARIES_ESCAPED = r"\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"


def test_a_finding_keeps_the_text_after_a_character_that_is_no_line_end():
    text = f"a{SPLITLINES_BOUNDARIES}b{SPLITLINES_BOUNDARIES}"
    written = f"a{BOUNDARIES_ESCAPED}b{BOUNDARIES_ESCAPED}"
    checked = {
        "findings": [
            {
                "span": {"path": text, "start": {"line": 3, "column": 1}},
                "severity": "error",
                "message": f"{text}\r\nsecond\rthird\nfourth",
            }
        ]
    }
    assert cli.render_check(cast("CheckOutput", checked)) == (
        f"{written}:3:1: error: {written} (and 3 more)"
    )


@pytest.mark.parametrize("blank", ["\u00a0", "\x1c"])
def test_a_first_line_that_holds_only_whitespace_does_not_hide_the_text(blank):
    assert cli.one_line(f"{blank}\nreal") == "real"
    assert cli.one_line(f" {blank}real\t\n{blank}\n") == f"{blank}real"


def test_validate_writes_the_whole_message_of_a_shape_that_holds_a_line_separator(
    configured, capsys
):
    committed_policy(
        configured,
        "ex:Named a sh:NodeShape ; sh:targetClass sysml:RequirementUsage ;\n"
        "    sh:property [ sh:path tk:declaredName ; sh:maxCount 0 ;\n"
        '        sh:message "no\\u2028name" ] .\n',
    )
    assert main(["validate"]) == 1
    assert "  R-1: no\\u2028name" in capsys.readouterr().out.splitlines()


def test_an_untracked_path_with_a_line_separator_is_named_escaped(configured, capsys):
    (configured / "a\u2028b.sysml").write_text("package Untracked;\n", encoding="utf-8")
    assert main(["check"]) == 0
    assert capsys.readouterr().err == (
        "weft: a\\u2028b.sysml is not tracked by git and was not read\n"
    )


def test_a_warning_line_escapes_a_right_to_left_override(dependency, capsys):
    logger, _ = dependency
    with records_as_lines("validate"):
        logger.warning("shape urn:x:\u202eabc")
    assert capsys.readouterr().err == (
        "weft: warning from weft-test.dependency: shape urn:x:\\u202eabc\n"
    )


def test_the_findings_of_check_escape_what_the_project_files_give():
    checked = {
        "findings": [
            {
                "span": {"path": "a\u202e.sysml", "start": {"line": 3, "column": 1}},
                "severity": "error",
                "message": "name \x1b[31mx\u2067\x1b[0m\nsecond line",
            }
        ]
    }
    assert cli.render_check(cast("CheckOutput", checked)) == (
        "a\\u202e.sysml:3:1: error: name \\x1b[31mx\\u2067\\x1b[0m (and 1 more)"
    )


def test_the_results_of_validate_escape_what_the_project_files_give():
    from rdflib import Graph, Literal, URIRef

    from weft.service import Validation
    from weft.vocabulary import TOOLKIT_PROPERTY

    normative = Graph()
    focus = "urn:x:element"
    normative.add((URIRef(focus), TOOLKIT_PROPERTY.declaredShortName, Literal("p\x1b\u200dq\nr")))
    output = {
        "commit": None,
        "passed": False,
        "health": "intact",
        "conforms": False,
        "results": [
            {
                "severity": "Violation",
                "shape": "urn:x:\u202eshape",
                "focus_node": focus,
                "path": None,
                "value": "v\x9b",
                "message": "\x1b]0;title\x07 message",
            }
        ],
        "infos": ["info \u2066x"],
        "untargeted": {"count": 0, "severity": "Info"},
    }
    rules = {"count": 1, "shapes": ["urn:x:\u202erule"]}
    validated = Validation(cast("ValidationOutput", output), normative, cast("RulesNotRun", rules))
    rendered = cli.render_validation(validated, None)
    assert rendered.splitlines() == [
        "working tree: failed (health intact, conforms false)",
        "SHACL rules not run: 1 sh:rule value, declared by urn:x:\\u202erule",
        "Violation (1)",
        "  p\\x1b\u200dq (and 1 more): \\x1b]0;title\\x07 message",
        "    shape: urn:x:\\u202eshape",
        "    value: v\\x9b",
        "Info (1)",
        "  info \\u2066x",
    ]


def test_an_error_writing_standard_output_is_escaped(tmp_path, monkeypatch, capsys):
    class Unwritable(io.StringIO):
        def write(self, text):
            raise OSError(5, "bad \x1b[31m device")

        def fileno(self):
            return target.fileno()

    with open(tmp_path / "target", "w", encoding="utf-8") as target:
        monkeypatch.setattr(sys, "stdout", Unwritable())
        assert cli.written("output") is False
    assert capsys.readouterr().err == "weft: standard output: bad \\x1b[31m device\n"


@pytest.mark.parametrize(
    ("stream", "written"),
    [
        (
            io.TextIOWrapper(io.BytesIO(), encoding="ascii", errors="strict", newline=""),
            "weft: warning from weft-test.dependency: caf\\xe9\n",
        ),
        (io.StringIO(), None),
    ],
)
def test_a_warning_that_cannot_be_written_does_not_reach_the_logging_call(
    dependency, monkeypatch, stream, written
):
    logger, _ = dependency
    if written is None:
        stream.close()
    monkeypatch.setattr(sys, "stderr", stream)
    with records_as_lines("validate"):
        logger.warning("caf\u00e9")
        assert cli.warnings_written() == ["weft: warning from weft-test.dependency: caf\u00e9"]
    if written is not None:
        stream.flush()
        assert stream.buffer.getvalue().decode("ascii") == written


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="no /dev/full")
def test_an_output_that_cannot_be_written_gives_the_cannot_run_status_in_one_line(configured):
    with open("/dev/full", "w", encoding="utf-8") as full:
        running = run_main(configured, "validate", stdout=full)
        _, error = running.communicate()
    assert (running.returncode, error.decode()) == (
        2,
        "weft: standard output: No space left on device\n",
    )


@pytest.mark.skipif(sys.platform == "win32", reason="no file descriptor can be closed at start")
def test_a_standard_output_closed_at_start_gives_the_cannot_run_status_in_one_line(configured):
    running = run_main(configured, "validate", stdout=None, preexec_fn=lambda: os.close(1))
    _, error = running.communicate()
    assert (running.returncode, error.decode()) == (2, "weft: standard output is closed\n")


def test_check_reports_a_requirement_short_name_two_requirements_share(configured, capsys):
    (configured / "shared.sysml").write_text(
        "package Shared {\n\trequirement def <'R-1'> Limit;\n}\n", encoding="utf-8"
    )
    git(configured, "add", "-A")
    assert main(["check"]) == 1
    captured = capsys.readouterr()
    assert captured.out.splitlines() == [
        "shared.sysml:2:26: error: the requirement short name 'R-1' of Shared::Limit is "
        "declared by Pump::mass at pump.sysml:6:22 too, and both would be minted as "
        "requirement/R-1"
    ]
    assert main(["check", "--json"]) == 1
    (finding,) = json.loads(capsys.readouterr().out)["findings"]
    assert (finding["severity"], finding["stage"], finding["rule"]) == (
        "error",
        "context",
        "weft-requirement-short-name",
    )
    assert finding["span"]["start"] == {"line": 2, "column": 26}


def test_check_reports_a_short_name_a_library_package_under_the_project_base_shares(
    configured, capsys
):
    (configured / "library.sysml").write_text(
        "library package Lib {\n\trequirement <'R-1'> r;\n}\n", encoding="utf-8"
    )
    with (configured / "weft.toml").open("a", encoding="utf-8") as file:
        file.write(f'\n[library-package.Lib]\nbase = "{BASE}"\n')
    git(configured, "add", "-A")
    assert main(["check"]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "pump.sysml:6:22: error: the requirement short name 'R-1' of Pump::mass is declared "
        "by Lib::r at library.sysml:2:22 too, and both would be minted as requirement/R-1"
    ]


def test_check_runs_without_a_configuration_file_it_can_read(configured, capsys):
    arguments = ["check", "--configuration", "missing.toml", "--root", ".", "--sources", "*.sysml"]
    assert main([*arguments, "--profile"]) == 0
    assert capsys.readouterr() == (
        "",
        f"{PER_PACKAGE}{configured / 'missing.toml'}: No such file or directory\n",
    )
    assert main([*arguments, "--profile", "--json"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {
        "passed": True,
        "findings": [],
        "untracked": [],
        "notes": [f"{NOTE}{configured / 'missing.toml'}: No such file or directory"],
        "warnings": [],
    }
    assert captured.err.startswith(PER_PACKAGE)


def test_check_says_collisions_were_checked_per_library_package_when_the_configuration_is_invalid(
    configured, capsys
):
    (configured / "library.sysml").write_text(
        "library package Lib {\n\trequirement <'R-1'> r;\n}\n"
        "library package Other {\n\trequirement <'R-1'> r;\n}\n",
        encoding="utf-8",
    )
    (configured / "weft.toml").write_text("[project]\nbase = 3\n", encoding="utf-8")
    git(configured, "add", "-A")
    assert main(["check", "--sources", "*.sysml", "--profile"]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    reason = (
        f"{configured / 'weft.toml'}: project.base must be an absolute IRI ending in '/' or '#', "
        "not 3"
    )
    assert captured.err == f"{PER_PACKAGE}{reason}\n"
    assert main(["check", "--sources", "*.sysml", "--profile", "--json"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["notes"] == [f"{NOTE}{reason}"]
    assert captured.err == f"{PER_PACKAGE}{reason}\n"


def shared_short_names(configured, *names):
    (configured / "pump.sysml").write_text(
        MODEL + "".join(f"package {name} {{ requirement <'R-1'> r; }}\n" for name in names),
        encoding="utf-8",
    )
    commit(configured)


SHARED_SHORT_NAME = (
    "requirement short names declared twice: pump.sysml:10:33: error: the requirement "
    "short name 'R-1' of A::r is declared by Pump::mass at pump.sysml:6:22 too, and both would "
    "be minted as requirement/R-1"
)


def test_a_line_that_counts_the_working_trees_collisions_names_the_command_that_lists_them(
    configured, capsys
):
    shared_short_names(configured, "A", "B")
    assert main(["validate"]) == 2
    assert errors(capsys) == [
        f"weft: {SHARED_SHORT_NAME} (and 1 more); weft check lists each one in the working tree"
    ]
    assert main(["check"]) == 1
    listed = capsys.readouterr().out.splitlines()
    assert [line.split(": ")[0] for line in listed] == ["pump.sysml:10:33", "pump.sysml:11:33"]


def test_a_line_that_gives_the_only_short_name_collision_names_no_command(configured, capsys):
    shared_short_names(configured, "A")
    assert main(["validate"]) == 2
    assert errors(capsys) == [f"weft: {SHARED_SHORT_NAME}"]


@pytest.mark.parametrize(("names", "count"), [("A", ""), ("AB", " (and 1 more)")])
@pytest.mark.parametrize("arguments", [["validate", "v1"], ["report", "main"], ["docs", "main"]])
def test_the_line_on_a_recorded_refs_collisions_names_the_ref_and_its_commit(
    configured, capsys, arguments, names, count
):
    if arguments[0] == "docs":
        arguments = [*arguments, "--output", str(configured.parent / "site")]
    shared_short_names(configured, *names)
    git(configured, "tag", "v1")
    tagged = git(configured, "rev-parse", "v1^{commit}")
    (configured / "pump.sysml").write_text(MODEL, encoding="utf-8")
    with (configured / "weft.toml").open("a", encoding="utf-8") as file:
        file.write(f'\n[tag.v1]\ncommit = "{tagged}"\n')
    commit(configured, "Give each requirement a short name of its own")
    assert main(["check"]) == 0
    capsys.readouterr()
    assert main(arguments) == (2 if arguments[0] == "validate" else 1)
    assert errors(capsys) == [f"weft: refs/tags/v1 at {tagged}: {SHARED_SHORT_NAME}{count}"]


@pytest.fixture
def modelless_main(configured):
    """The project with ``main`` at a commit that holds the configuration and no model, and
    the branch ``feature``, checked out, that adds the model and records itself."""
    (configured / "pump.sysml").rename(configured.parent / "pump.sysml")
    commit(configured, "Add the configuration")
    git(configured, "checkout", "-q", "-b", "feature")
    (configured.parent / "pump.sysml").rename(configured / "pump.sysml")
    with (configured / "weft.toml").open("a", encoding="utf-8") as file:
        file.write("\n[branch.feature]\n")
    commit(configured)
    return configured, git(configured, "rev-parse", "main")


def test_a_recorded_ref_that_holds_no_model_is_skipped_and_named(modelless_main, capsys):
    project, main_commit = modelless_main
    skipped = (
        f"weft: refs/heads/main holds no model and was skipped: no file at {main_commit} "
        f"under {project} matches ['*.sysml']"
    )
    assert main(["report", "feature"]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("# Traceability of refs/heads/feature\n")
    assert captured.err.splitlines() == [skipped]
    assert main(["docs", "feature", "--output", str(project.parent / "site")]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("wrote ")
    assert captured.err.splitlines() == [skipped]


@pytest.mark.parametrize(
    "arguments",
    [["report", "main"], ["report", "feature", "--compare", "main"], ["docs", "main"]],
)
def test_a_named_ref_that_holds_no_model_fails_report_and_docs(modelless_main, capsys, arguments):
    project, main_commit = modelless_main
    if arguments[0] == "docs":
        arguments = [*arguments, "--output", str(project.parent / "site")]
    assert main(arguments) == 1
    assert errors(capsys) == [
        f"weft: refs/heads/main holds no model: no file at {main_commit} under {project} "
        "matches ['*.sysml']"
    ]


@pytest.mark.parametrize("ref", ["main", "refs/heads/main"])
def test_validate_names_a_ref_that_holds_no_model(modelless_main, capsys, ref):
    project, main_commit = modelless_main
    assert main(["validate", ref]) == 2
    assert errors(capsys) == [
        f"weft: refs/heads/main holds no model: no file at {main_commit} under {project} "
        "matches ['*.sysml']"
    ]


def test_the_model_holon_holds_no_version_holon_for_a_skipped_ref(modelless_main, capsys):
    from rdflib.compare import isomorphic

    from weft.holons import version_holon
    from weft.report import model_description
    from weft.vocabulary import MODEL

    project, _ = modelless_main
    arguments = parser().parse_args(["report", "feature"])
    derived = cli.derived_project(arguments, ["feature"])
    feature, recorded_main = (
        RecordedRef("branch", "feature"),
        RecordedRef("branch", "main", current=True),
    )
    assert [version.ref for version in derived.versions] == [feature]
    assert derived.dataset.get_holon(version_holon(BASE, recorded_main)) is None
    description = model_description(derived.dataset, BASE)
    assert not [
        triple
        for triple in description
        if version_holon(BASE, recorded_main) in (str(triple[0]), str(triple[2]))
    ]
    assert {str(node) for node in description.objects(predicate=MODEL.recordedRef)} == {
        version_holon(BASE, feature)
    }
    text = (project / "weft.toml").read_text(encoding="utf-8")
    (project / "weft.toml").write_text(
        text.replace("[branch.main]\ncurrent = true\n", "").replace(
            "[branch.feature]\n", "[branch.feature]\ncurrent = true\n"
        ),
        encoding="utf-8",
    )
    alone = cli.derived_project(arguments, ["feature"])
    holon = version_holon(BASE, feature)
    for layer in ("interior_graphs", "projection_graphs", "boundary_graphs", "context_graphs"):
        graphs = [
            getattr(dataset.get_holon(holon), layer) for dataset in (derived.dataset, alone.dataset)
        ]
        assert graphs[0] == graphs[1]
        for graph in graphs[0]:
            assert isomorphic(
                derived.dataset.backend.get_graph(graph), alone.dataset.backend.get_graph(graph)
            )
    capsys.readouterr()


def test_a_report_names_the_working_tree_file_that_gave_a_refs_model_settings(
    project, library, monkeypatch, capsys
):
    monkeypatch.setenv(VARIABLE, str(library))
    (project / "pump.sysml").write_text(
        "package A {\n\trequirement <'R-A'> mass;\n}\n", encoding="utf-8"
    )
    (project / "drafts").mkdir()
    (project / "drafts" / "b.sysml").write_text(
        "package Draft {\n\trequirement <'R-DRAFT'> rejected;\n}\n", encoding="utf-8"
    )
    stated = (
        f'[project]\nbase = "{BASE}"\nrepository = "{REPOSITORY}"\n\n'
        "[branch.main]\ncurrent = true\n"
    )
    configuration = project / "weft.toml"
    configuration.write_text(stated, encoding="utf-8")
    commit(project)
    tagged = git(project, "rev-parse", "HEAD")
    git(project, "tag", "v1")
    stated += f'\n[tag.v1]\ncommit = "{tagged}"\n'
    configuration.write_text(stated + '\n[model]\nsources = ["*.sysml"]\n', encoding="utf-8")
    commit(project, "Record v1 and state the sources")
    head = git(project, "rev-parse", "HEAD")

    def header(*arguments):
        assert main(["report", "v1", *arguments]) == 0
        lines = capsys.readouterr().out.splitlines()
        return lines[2], any(line.startswith("| R-DRAFT ") for line in lines)

    blob = git(project, "hash-object", "weft.toml")
    assert header() == (
        f"Commit `{tagged}`. The `[model]` settings were read from the working tree's "
        f"`weft.toml`, object id `{blob}`, as `HEAD` (`{head}`) holds it. Source holons: none.",
        False,
    )
    assert header("--compare", "main") == header()
    assert main(["report", "main"]) == 0
    assert capsys.readouterr().out.splitlines()[2] == f"Commit `{head}`. Source holons: none."
    assert header("--sources", "*.sysml", "--no-profile") == (
        f"Commit `{tagged}`. Source holons: none.",
        False,
    )
    configuration.write_text(
        stated + '\n[model]\nsources = ["*.sysml", "drafts/*.sysml"]\n', encoding="utf-8"
    )
    blob = git(project, "hash-object", "weft.toml")
    assert header() == (
        f"Commit `{tagged}`. The `[model]` settings were read from the working tree's "
        f"`weft.toml`, object id `{blob}`, which `HEAD` (`{head}`) does not hold. "
        "Source holons: none.",
        True,
    )


DOCUMENTS = ("README.md", "queries/README.md")
SHELL_BLOCK = re.compile(r"^```(?:sh|console)\n(.*?)^```", re.MULTILINE | re.DOTALL)


def documented_commands():
    """Return the arguments of each ``weft`` command line in the documents' shell blocks."""
    commands = []
    for document in DOCUMENTS:
        text = (ROOT / document).read_text(encoding="utf-8")
        for block in SHELL_BLOCK.findall(text):
            for line in block.replace("\\\n", " ").splitlines():
                words = shlex.split(line)
                if words[:1] == ["weft"]:
                    commands.append(words[1:])
    return commands


@needs_checkout
def test_the_parser_accepts_each_weft_command_the_documents_give():
    commands = documented_commands()
    assert {command[0] for command in commands} >= {
        "report",
        "mcp",
        "check",
        "validate",
        "init",
        "library",
        "sync",
    }
    for command in commands:
        parser().parse_args(command)


@needs_checkout
def test_each_documented_report_of_the_f_prime_stand_in_runs_in_a_clone(
    library, tmp_path, monkeypatch, capsys
):
    commands = [
        command
        for command in documented_commands()
        if command[0] == "report" and FPRIME_CONFIGURATION in command
    ]
    assert commands
    monkeypatch.chdir(clone(tmp_path))
    monkeypatch.setenv(VARIABLE, str(library))
    for command in commands:
        assert main(command) == 0, capsys.readouterr().err
        assert capsys.readouterr().out.startswith(f"# Traceability of refs/tags/{command[1]}\n")
