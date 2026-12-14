"""The script that generates the documentation's untracked pages (docs/SPEC.md R1.6)."""

import importlib.util
import shutil

import pytest

from weft.configuration import parse_configuration
from weft.reference import configuration_reference
from weft.standard_library import VARIABLE
from weft.test._checkout import ROOT, needs_checkout

pytestmark = needs_checkout


@pytest.fixture
def script(tmp_path, monkeypatch):
    """The script as a module that writes its pages under ``tmp_path``."""
    spec = importlib.util.spec_from_file_location(
        "build_docs_pages", ROOT / "scripts/build_docs_pages.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "REFERENCE", tmp_path / "weft-toml.md")
    monkeypatch.setattr(module, "MODEL_PAGES", tmp_path / "models")
    monkeypatch.delenv(module.REQUIRE, raising=False)
    return module


def test_a_model_is_a_directory_of_models_that_holds_a_configuration(script, tmp_path, monkeypatch):
    assert [path.name for path in script.models()] == sorted(
        path.name for path in (ROOT / "models").iterdir() if (path / "weft.toml").is_file()
    )
    for name in ("b-model", "a-model", "not-a-model"):
        (tmp_path / "found" / name).mkdir(parents=True)
    for name in ("b-model", "a-model"):
        (tmp_path / "found" / name / "weft.toml").write_text("", encoding="utf-8")
    monkeypatch.setattr(script, "MODELS", tmp_path / "found")
    assert [path.name for path in script.models()] == ["a-model", "b-model"]


def test_the_index_lists_each_generated_model_and_states_each_note(script):
    index = script.model_index(["a-model", "b-model"], ["The pages of `c` are not generated: x."])
    assert "```{warning}\nThe pages of `c` are not generated: x.\n```" in index
    assert "a-model <a-model/index>\nb-model <b-model/index>" in index
    assert "*/traceability\n*/views\n*/packages/*" in index
    assert "*/packages/*\nb-model/unpackaged\n```" in script.model_index(
        ["a-model", "b-model"], [], ["b-model"]
    )
    assert "{warning}" not in script.model_index(["a-model"], [])
    assert "{toctree}" not in script.model_index([], ["Nothing is generated."])


def test_without_the_bindings_the_index_says_so_and_the_other_pages_build(
    script, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(script.importlib.util, "find_spec", lambda name: None)
    (tmp_path / "models" / "stale").mkdir(parents=True)
    assert script.main() == 0
    note = "The model pages are not generated in this build: the sysml-toolkit bindings"
    assert note in capsys.readouterr().err
    assert [path.name for path in (tmp_path / "models").iterdir()] == ["index.md"]
    index = (tmp_path / "models" / "index.md").read_text(encoding="utf-8")
    assert index.startswith("# Models\n")
    assert "```{warning}\n" + note in index
    assert (tmp_path / "weft-toml.md").read_text(encoding="utf-8") == configuration_reference()
    monkeypatch.setenv(script.REQUIRE, "1")
    assert script.main() == 1


def test_without_a_standard_library_the_index_names_the_ways_to_get_one(
    script, tmp_path, monkeypatch
):
    pytest.importorskip("sysmlv2")
    monkeypatch.delenv(VARIABLE, raising=False)
    monkeypatch.setattr(script.standard_library, "data_directory", lambda: tmp_path / "none")
    monkeypatch.setattr(script, "BUILT_LIBRARY", tmp_path / "none")
    assert script.main() == 0
    index = (tmp_path / "models" / "index.md").read_text(encoding="utf-8")
    assert "no SysML v2 standard library is found" in index
    assert "`weft library install`" in index


def test_the_pages_of_the_profile_corpus_are_those_of_the_checkouts_head(
    script, tmp_path, monkeypatch, library
):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    monkeypatch.setenv(VARIABLE, str(library))
    monkeypatch.setattr(script, "models", lambda: [ROOT / "models" / "profile-corpus"])
    assert script.build_model_pages() == []
    pages = tmp_path / "models"
    assert "profile-corpus <profile-corpus/index>" in (pages / "index.md").read_text(
        encoding="utf-8"
    )
    index = (pages / "profile-corpus" / "index.md").read_text(encoding="utf-8")
    assert (
        "Repository: [https://github.com/zwelz3/weft](<https://github.com/zwelz3/weft>)." in index
    )
    assert sorted(path.name for path in (pages / "profile-corpus" / "packages").iterdir()) == [
        "Plant.md",
        "PlantRequirements.md",
        "WeftProfile.md",
    ]


def test_a_recorded_commit_the_history_lacks_is_named_and_the_other_pages_build(
    script, tmp_path, monkeypatch, library, capsys
):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    monkeypatch.setenv(VARIABLE, str(library))
    absent = "0123456789abcdef0123456789abcdef01234567"
    model = tmp_path / "found" / "tagged"
    model.mkdir(parents=True)
    (model / "weft.toml").write_text(
        '[project]\nbase = "https://example.org/tagged/"\n'
        'repository = "https://example.org/tagged.git"\n\n'
        f'[branch.main]\ncurrent = true\n\n[tag.baseline]\ncommit = "{absent}"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(script, "MODELS", tmp_path / "found")
    assert script.main() == 0
    note = f"the checkout's history does not hold the recorded commits {absent}"
    assert note in capsys.readouterr().err
    assert note in (tmp_path / "models" / "index.md").read_text(encoding="utf-8")
    assert (tmp_path / "weft-toml.md").is_file()
    monkeypatch.setenv(script.REQUIRE, "1")
    assert script.main() == 1


def test_without_git_the_index_says_so(script, tmp_path, monkeypatch, library):
    monkeypatch.setenv(VARIABLE, str(library))

    def missing(*arguments, **options):
        raise FileNotFoundError("git")

    monkeypatch.setattr(script.subprocess, "run", missing)
    assert script.main() == 0
    index = (tmp_path / "models" / "index.md").read_text(encoding="utf-8")
    assert "The model pages are not generated in this build: git is not on the path." in index


def test_the_clone_is_at_the_checkouts_head_with_each_recorded_branch_at_it(script, tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    recorded = parse_configuration(
        (
            "weft.toml",
            '[project]\nbase = "https://example.org/p/"\n\n[branch.documented]\ncurrent = true\n',
        )
    )
    head = script.git(ROOT, "rev-parse", "HEAD")
    clone = script.clone(tmp_path, [recorded])
    assert script.git(clone, "rev-parse", "HEAD") == head
    assert script.git(clone, "rev-parse", "refs/heads/documented") == head
