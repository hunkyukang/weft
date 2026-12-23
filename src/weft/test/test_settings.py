"""Model settings, configuration discovery, and a project's first configuration (decision 0021)."""

import shutil
import subprocess
import tomllib

import pytest
from rdflib import URIRef

from weft import profile, refs
from weft.configuration import (
    ConfigurationError,
    ModelSettings,
    RecordedRef,
    parse_configuration,
)
from weft.holons import WorkingTreeConfiguration
from weft.settings import (
    Selection,
    discover,
    initial_configuration,
    parse_project,
    read_project,
    toml_string,
)
from weft.test._fprime import git

BASE = "https://example.org/weft/settings-test/"
PROJECT = f'[project]\nbase = "{BASE}"\nrepository = "https://example.org/settings.git"\n'
REFS = "[branch.main]\ncurrent = true\n\n[branch.old]\n"
PLAIN = "package Plain {\n\trequirement <'R-PLAIN'> plain;\n}\n"
PROFILED = (
    "package Profiled {\n"
    "\tprivate import WeftProfile::*;\n"
    "\tpart <'CMP-1'> pump {\n"
    "\t\t@Component { bearer = material; }\n"
    "\t}\n"
    "\trequirement <'R-PROFILED'> profiled;\n"
    "}\n"
)


def model(sources, profiled):
    listed = ", ".join(f'"{pattern}"' for pattern in sources)
    return f"[model]\nsources = [{listed}]\nprofile = {'true' if profiled else 'false'}\n"


def test_an_option_overrides_the_model_table():
    stated = ModelSettings(("*.sysml",), True)
    assert Selection().over(stated, "weft.toml") == stated
    assert Selection(("a.sysml",)).over(stated, "weft.toml") == ModelSettings(("a.sysml",), True)
    assert Selection(profile=False).over(stated, "weft.toml") == ModelSettings(("*.sysml",), False)
    assert Selection(("a.sysml",), True).over(None, "weft.toml") == ModelSettings(
        ("a.sysml",), True
    )


@pytest.mark.parametrize("stated", [None, ModelSettings(), ModelSettings(profile=True)])
def test_sources_neither_given_nor_configured_are_refused(stated):
    with pytest.raises(ConfigurationError) as raised:
        Selection(profile=True).over(stated, "models/weft.toml")
    assert str(raised.value) == (
        "models/weft.toml: model.sources is not set, and no --sources is given"
    )


def test_a_project_that_uses_the_profile_is_read_with_the_profiles_configuration():
    text = PROJECT + model(["*.sysml"], True)
    configuration, settled = parse_project("weft.toml", text)
    assert settled == ModelSettings(("*.sysml",), True)
    assert set(configuration.library_bases) == {profile.PACKAGE}
    configuration, settled = parse_project("weft.toml", text, Selection(profile=False))
    assert settled == ModelSettings(("*.sysml",), False)
    assert configuration.library_bases == {}


def test_read_project_names_the_file_in_its_errors(tmp_path):
    path = tmp_path / "weft.toml"
    path.write_text(PROJECT, encoding="utf-8")
    with pytest.raises(ConfigurationError, match="model.sources is not set") as raised:
        read_project(path)
    assert str(raised.value).startswith(f"{path}: ")
    assert read_project(path, Selection(("*.sysml",)))[1] == ModelSettings(("*.sysml",), False)


def test_read_project_refuses_a_file_that_is_not_utf8_and_reads_past_a_byte_order_mark(tmp_path):
    path = tmp_path / "weft.toml"
    path.write_bytes(b"# caf\xe9\n" + PROJECT.encode("utf-8"))
    with pytest.raises(ConfigurationError) as raised:
        read_project(path, Selection(("*.sysml",)))
    assert raised.value.problems == (f"{path}: not valid UTF-8",)
    path.write_bytes(b"\xef\xbb\xbf" + PROJECT.encode("utf-8"))
    assert read_project(path, Selection(("*.sysml",)))[1] == ModelSettings(("*.sysml",), False)


@pytest.fixture
def working_tree(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    top = tmp_path / "outside" / "top"
    (top / "project" / "parts").mkdir(parents=True)
    git(top, "init", "-q")
    return top.resolve()


def test_the_configuration_is_found_in_the_directory_or_the_nearest_one_above_it(working_tree):
    above = working_tree / "weft.toml"
    above.write_text(PROJECT, encoding="utf-8")
    assert discover(working_tree) == above
    assert discover(working_tree / "project" / "parts") == above
    nearer = working_tree / "project" / "weft.toml"
    nearer.write_text(PROJECT, encoding="utf-8")
    assert discover(working_tree / "project" / "parts") == nearer
    assert discover(working_tree / "project") == nearer
    assert discover(working_tree) == above


def test_the_search_stops_at_the_top_level_of_the_git_working_tree(working_tree):
    (working_tree.parent / "weft.toml").write_text(PROJECT, encoding="utf-8")
    with pytest.raises(ConfigurationError) as raised:
        discover(working_tree / "project")
    message = str(raised.value)
    assert message.startswith(f"no weft.toml in {working_tree / 'project'} ")
    assert "weft init" in message and "--configuration" in message


def refused_configuration(directory):
    with pytest.raises(ConfigurationError) as raised:
        discover(directory)
    return str(raised.value)


@pytest.mark.parametrize("bare", [False, True])
def test_a_repository_whose_owner_git_refuses_is_not_given_git_init(tmp_path, monkeypatch, bare):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    directory = tmp_path / "not a git repository"
    directory.mkdir()
    git(directory, "init", "-q", *(["--bare"] if bare else []))
    (tmp_path / "gitconfig").write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    with pytest.raises(refs.RefError, match="dubious ownership"):
        refs.top_level(directory)
    assert "git init" not in refused_configuration(directory)


def test_a_git_file_that_names_a_missing_directory_is_not_given_git_init(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    (tmp_path / ".git").write_text(f"gitdir: {tmp_path / 'moved'}\n", encoding="utf-8")
    (tmp_path / "below").mkdir()
    for directory in (tmp_path, tmp_path / "below"):
        assert "git init" not in refused_configuration(directory)


def test_without_git_on_the_path_git_init_is_not_named(tmp_path, monkeypatch):
    directory = tmp_path / "project"
    directory.mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(refs.RefError, match="git is not on the path"):
        refs.top_level(directory)
    message = refused_configuration(directory)
    assert "run weft init" in message
    assert "git init" not in message


def test_git_init_is_named_whatever_language_git_writes_its_errors_in(tmp_path, monkeypatch):
    def translated(command, *, env=None, **options):
        written = (
            b"fatal: not a git repository (or any of the parent directories): .git\n"
            if (env or {}).get("LC_ALL") == "C"
            else b"Schwerwiegend: Kein Git-Repository: .git\n"
        )
        return subprocess.CompletedProcess(command, 128, b"", written)

    monkeypatch.setattr(refs.subprocess, "run", translated)
    assert "run git init and then weft init" in refused_configuration(tmp_path)


def test_outside_a_git_working_tree_only_the_directory_is_searched(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.resolve()))
    below = tmp_path / "below"
    below.mkdir()
    (tmp_path / "weft.toml").write_text(PROJECT, encoding="utf-8")
    with pytest.raises(ConfigurationError, match="weft init"):
        discover(below)
    (below / "weft.toml").write_text(PROJECT, encoding="utf-8")
    assert discover(below) == below.resolve() / "weft.toml"


def test_the_first_configuration_holds_the_project_the_model_and_the_current_branch():
    patterns = ["*.sysml", "parts/*.sysml"]
    text = initial_configuration(
        BASE, "https://example.org/settings.git", patterns, True, "feature/x", "weft.toml"
    )
    configuration = parse_configuration(("weft.toml", text))
    assert configuration.base == BASE
    assert configuration.repository == "https://example.org/settings.git"
    assert configuration.model == ModelSettings(("*.sysml", "parts/*.sysml"), True)
    assert configuration.refs == (RecordedRef("branch", "feature/x", current=True),)
    assert configuration.library_bases == configuration.key_bases == {}
    assert text.splitlines()[0] == "[project]"
    assert '[branch."feature/x"]' in text
    assert "[branch.main]" in initial_configuration(BASE, BASE, patterns, False, "main", "w")


def test_the_first_configuration_refuses_every_invalid_value_in_one_error():
    with pytest.raises(ConfigurationError) as raised:
        initial_configuration(
            "https://example.org/no-separator", "not an iri", ["../*.sysml"], False, "a..b", "w"
        )
    problems = raised.value.problems
    assert len(problems) == 4
    assert "project.base must be an absolute IRI ending in '/' or '#'" in problems[0]
    assert "project.repository must be an absolute IRI" in problems[1]
    assert "model.sources must be a /-separated pattern" in problems[2]
    assert 'branch."a..b" does not name a branch git can create' in problems[3]


@pytest.mark.parametrize("value", ['quo"te', "back\\slash", "line\nend", "del\x7f", "é𝄞"])
def test_a_value_is_written_as_the_string_it_is(value):
    assert tomllib.loads(f"key = {toml_string(value)}") == {"key": value}


@pytest.fixture
def two_commits(working_tree, library):
    """A repository whose branch ``old`` selects ``plain.sysml`` without the profile, and
    whose branch ``main`` selects ``profiled.sysml`` with it."""
    (working_tree / "plain.sysml").write_text(PLAIN, encoding="utf-8")
    (working_tree / "profiled.sysml").write_text(PROFILED, encoding="utf-8")
    configuration = working_tree / "weft.toml"
    configuration.write_text(PROJECT + model(["plain.sysml"], False) + REFS, encoding="utf-8")
    git(working_tree, "symbolic-ref", "HEAD", "refs/heads/main")
    git(working_tree, "add", "-A")
    git(working_tree, "commit", "-q", "-m", "Select the plain source")
    git(working_tree, "branch", "old")
    configuration.write_text(PROJECT + model(["profiled.sysml"], True) + REFS, encoding="utf-8")
    git(working_tree, "commit", "-q", "-am", "Select the profiled source")
    return working_tree


def subjects(version):
    return set(version.normative.subjects())


PLAIN_REQUIREMENT = URIRef(f"{BASE}requirement/R-PLAIN")
PROFILED_REQUIREMENT = URIRef(f"{BASE}requirement/R-PROFILED")


def derived(root, library, selection=Selection()):
    from weft.versions import derive_refs

    configuration, _ = read_project(root / "weft.toml", selection)
    versions = derive_refs(root, configuration, root / "weft.toml", selection, library)
    return {version.ref.name: version for version in versions}


def test_each_ref_is_derived_with_the_model_table_of_its_own_commit(two_commits, library):
    versions = derived(two_commits, library)
    assert PLAIN_REQUIREMENT in subjects(versions["old"])
    assert PROFILED_REQUIREMENT not in subjects(versions["old"])
    assert versions["old"].configuration.library_bases == {}
    assert PROFILED_REQUIREMENT in subjects(versions["main"])
    assert PLAIN_REQUIREMENT not in subjects(versions["main"])
    assert set(versions["main"].configuration.library_bases) == {profile.PACKAGE}


def test_an_option_applies_to_every_ref(two_commits, library):
    versions = derived(two_commits, library, Selection(("*.sysml",), True))
    for version in versions.values():
        assert {PLAIN_REQUIREMENT, PROFILED_REQUIREMENT} <= subjects(version)
        assert set(version.configuration.library_bases) == {profile.PACKAGE}


def test_a_commit_without_a_model_table_takes_the_working_trees(two_commits, library):
    configuration = two_commits / "weft.toml"
    configuration.write_text(PROJECT + REFS, encoding="utf-8")
    git(two_commits, "commit", "-q", "-am", "Drop the model table")
    configuration.write_text(PROJECT + model(["plain.sysml"], False) + REFS, encoding="utf-8")
    versions = derived(two_commits, library)
    assert PLAIN_REQUIREMENT in subjects(versions["main"])
    assert PROFILED_REQUIREMENT not in subjects(versions["main"])
    assert versions["main"].configured_at == git(two_commits, "rev-parse", "HEAD")


def test_a_ref_that_takes_the_working_trees_model_table_records_that_file(two_commits, library):
    configuration = two_commits / "weft.toml"
    configuration.write_text(PROJECT + REFS, encoding="utf-8")
    git(two_commits, "commit", "-q", "-am", "Drop the model table")
    head = git(two_commits, "rev-parse", "HEAD")
    configuration.write_text(PROJECT + model(["plain.sysml"], False) + REFS, encoding="utf-8")
    blob = git(two_commits, "hash-object", "weft.toml")
    versions = derived(two_commits, library)
    assert versions["main"].configured_at == head
    assert versions["main"].working_tree == WorkingTreeConfiguration(blob, head, True)
    assert versions["old"].working_tree is None
    git(two_commits, "commit", "-q", "-am", "Restore the model table")
    restored = derived(two_commits, library)["main"]
    assert (restored.configured_at, restored.working_tree) == (
        git(two_commits, "rev-parse", "HEAD"),
        None,
    )


@pytest.mark.parametrize(
    ("selection", "reads_the_table"),
    [
        (Selection(("plain.sysml",), False), False),
        (Selection(("plain.sysml",)), True),
        (Selection(profile=False), True),
    ],
)
def test_a_ref_whose_settings_the_options_give_records_no_working_tree_file(
    two_commits, library, selection, reads_the_table
):
    configuration = two_commits / "weft.toml"
    configuration.write_text(PROJECT + REFS, encoding="utf-8")
    git(two_commits, "commit", "-q", "-am", "Drop the model table")
    configuration.write_text(PROJECT + model(["plain.sysml"], False) + REFS, encoding="utf-8")
    version = derived(two_commits, library, selection)["main"]
    assert (version.working_tree is not None) == reads_the_table


def test_options_on_a_project_without_a_model_table_record_no_working_tree_file(
    two_commits, library
):
    configuration = two_commits / "weft.toml"
    configuration.write_text(PROJECT + REFS, encoding="utf-8")
    git(two_commits, "commit", "-q", "-am", "Drop the model table")
    version = derived(two_commits, library, Selection(("plain.sysml",)))["main"]
    assert version.working_tree is None


def test_a_commit_whose_model_table_names_no_source_is_named(two_commits, library):
    from weft.versions import derive_refs

    configuration = two_commits / "weft.toml"
    configuration.write_text(PROJECT + "[model]\nprofile = true\n" + REFS, encoding="utf-8")
    git(two_commits, "commit", "-q", "-am", "Name no source")
    commit = git(two_commits, "rev-parse", "HEAD")
    configuration.write_text(PROJECT + model(["plain.sysml"], False) + REFS, encoding="utf-8")
    read, _ = read_project(configuration)
    with pytest.raises(ConfigurationError) as raised:
        derive_refs(two_commits, read, configuration, Selection(), library)
    assert str(raised.value) == (
        f"{commit}:weft.toml: model.sources is not set, and no --sources is given"
    )
