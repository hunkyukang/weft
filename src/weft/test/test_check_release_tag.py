"""The release tag check, on a clone whose origin holds a released commit on ``main``."""

import importlib.util

import pytest

import weft
from weft.test._checkout import ROOT, find_checkout, needs_checkout
from weft.test._fprime import git
from weft.test.test_package import newest_released_entry

if find_checkout() is None:
    pytest.skip("not running from a source checkout", allow_module_level=True)

pytestmark = needs_checkout


def commit_all(directory, message):
    git(directory, "add", ".")
    git(directory, "commit", "-q", "--allow-empty", "-m", message)
    return git(directory, "rev-parse", "HEAD")


def commit_release(directory, version, heading):
    package = directory / "src" / "weft" / "__init__.py"
    package.parent.mkdir(parents=True, exist_ok=True)
    package.write_text(f'"""Weft."""\n\n__version__ = "{version}"\n', encoding="utf-8")
    (directory / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## [Unreleased]\n\n{heading}\n\nAdded §.\n\n## [0.0.1] - 2026-01-02\n",
        encoding="utf-8",
    )
    return commit_all(directory, f"Release {version}")


@pytest.fixture
def script():
    spec = importlib.util.spec_from_file_location(
        "check_release_tag", ROOT / "scripts/check_release_tag.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Check:
    """The script run in ``clone``, whose origin is ``origin``."""

    def __init__(self, script, origin, clone, capsys):
        self.script = script
        self.origin = origin
        self.clone = clone
        self.capsys = capsys

    def __call__(self, *arguments):
        """Return the script's exit status and its lines on standard error."""
        status = self.script.main(list(arguments))
        return status, self.capsys.readouterr().err.splitlines()


@pytest.fixture
def check(script, tmp_path, monkeypatch, capsys):
    """The check in a clone of an origin whose ``main`` holds release 0.0.2."""
    origin = tmp_path / "origin"
    clone = tmp_path / "clone"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    commit_release(origin, "0.0.1", "")
    commit_release(origin, "0.0.2", "## [0.0.2] - 2026-02-03")
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    monkeypatch.setattr(script, "ROOT", clone)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    return Check(script, origin, clone, capsys)


def test_a_tag_of_the_released_version_on_main_passes(check):
    assert check("v0.0.2") == (0, [])


def test_a_commit_that_main_has_moved_past_passes(check):
    released = git(check.clone, "rev-parse", "HEAD")
    commit_release(check.origin, "0.0.3", "## [0.0.3]")
    assert check("v0.0.2", released) == (0, [])


@pytest.mark.parametrize("tag", ["v0.0.3", "V0.0.2", "0.0.2", "v0.0.2.1"])
def test_a_tag_that_is_not_v_and_the_version_is_refused(check, tag):
    status, errors = check(tag)
    assert status == 1
    assert errors == [f"error: tag {tag} does not match __version__ 0.0.2, whose tag is v0.0.2"]


def test_a_commit_that_is_not_on_main_is_refused(check):
    commit = commit_release(check.clone, "0.0.3", "## [0.0.3]")
    assert check("v0.0.3", commit) == (
        1,
        [f"error: the commit {commit} is not on the first-parent history of main"],
    )


def test_the_merge_commit_of_a_release_branch_passes_and_the_head_of_the_branch_is_refused(check):
    git(check.origin, "switch", "-q", "-c", "release")
    head = commit_release(check.origin, "0.0.3", "## [0.0.3]")
    git(check.origin, "switch", "-q", "main")
    git(check.origin, "merge", "-q", "--no-ff", "-m", "Merge the release", "release")
    git(check.clone, "pull", "-q", "--ff-only")
    assert check("v0.0.3") == (0, [])
    assert check("v0.0.3", head) == (
        1,
        [f"error: the commit {head} is not on the first-parent history of main"],
    )


def test_a_commit_after_the_release_is_refused(check):
    later = commit_all(check.origin, "Fix")
    git(check.clone, "pull", "-q", "--ff-only")
    assert check("v0.0.2") == (
        1,
        [
            f"error: the commit {later} does not release 0.0.2, "
            "because CHANGELOG.md at its first parent already holds that release"
        ],
    )


def test_a_release_that_is_reverted_and_made_again_passes(check):
    git(check.origin, "revert", "--no-edit", "HEAD")
    commit_all(check.origin, "Fix")
    commit_release(check.origin, "0.0.2", "## [0.0.2] - 2026-02-04")
    git(check.clone, "pull", "-q", "--ff-only")
    assert check("v0.0.2") == (0, [])


def test_a_first_release_whose_version_was_already_set_passes(check):
    (check.origin / "CHANGELOG.md").write_text("## [Unreleased]\n", encoding="utf-8")
    commit_all(check.origin, "No release")
    (check.origin / "CHANGELOG.md").write_text("## [0.0.2]\n", encoding="utf-8")
    commit_all(check.origin, "Release 0.0.2")
    git(check.clone, "pull", "-q", "--ff-only")
    assert check("v0.0.2") == (0, [])


def test_a_package_without_a_version_is_refused_by_the_name_of_its_file(check):
    (check.origin / "src/weft/__init__.py").write_text("", encoding="utf-8")
    (check.origin / "CHANGELOG.md").write_text("## [Unreleased]\n", encoding="utf-8")
    commit = commit_all(check.origin, "No version")
    git(check.clone, "pull", "-q", "--ff-only")
    assert check("vNone") == (
        1,
        [f"error: no __version__ is found in src/weft/__init__.py at {commit}"],
    )


def test_a_changelog_without_a_released_heading_is_refused(check):
    (check.origin / "CHANGELOG.md").write_text("## [Unreleased]\n", encoding="utf-8")
    commit_all(check.origin, "No release")
    commit_all(check.origin, "Still no release")
    git(check.clone, "pull", "-q", "--ff-only")
    assert check("v0.0.2") == (
        1,
        ["error: CHANGELOG.md has no released heading, and __version__ is 0.0.2"],
    )


def test_a_checkout_without_the_first_parent_is_refused(check, script, tmp_path, monkeypatch):
    shallow = tmp_path / "shallow"
    git(tmp_path, "clone", "-q", "--depth", "1", check.origin.as_uri(), str(shallow))
    monkeypatch.setattr(script, "ROOT", shallow)
    with pytest.raises(SystemExit, match="needs full history"):
        check("v0.0.2")


def test_main_is_fetched_from_origin(check):
    released = commit_release(check.origin, "0.0.3", "## [0.0.3]")
    git(check.clone, "fetch", "-q", str(check.origin), released)
    assert git(check.clone, "rev-parse", "origin/main") != released
    assert check("v0.0.3", released) == (0, [])


@pytest.mark.parametrize(
    ("heading", "newest"), [("## [0.0.3] - 2026-02-03", "0.0.3"), ("", "0.0.1")]
)
def test_a_changelog_whose_newest_release_is_another_version_is_refused(check, heading, newest):
    commit_release(check.origin, "0.0.4", "## [0.0.4]")
    commit_release(check.origin, "0.0.2", heading)
    git(check.clone, "pull", "-q", "--ff-only")
    assert check("v0.0.2") == (
        1,
        [
            f"error: the newest released heading of CHANGELOG.md is {newest}, "
            "and __version__ is 0.0.2"
        ],
    )


def test_every_failed_condition_is_an_annotation_in_a_github_actions_run(check, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    commit = commit_release(check.clone, "0.0.3", "## [0.0.4]")
    status, errors = check("V0.0.3", commit)
    assert status == 1
    assert len(errors) == 3
    assert all(line.startswith("::error::") for line in errors)


def test_a_commit_the_checkout_does_not_hold_is_named(check):
    with pytest.raises(SystemExit) as exit_info:
        check("v0.0.2", "0" * 40)
    assert "0" * 40 in str(exit_info.value.code)


def test_the_script_reads_the_version_and_heading_this_repository_writes(script):
    package = (ROOT / "src/weft/__init__.py").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert script.VERSION.search(package)["version"] == weft.__version__
    released = newest_released_entry(changelog)
    assert released is not None
    assert script.RELEASED_HEADING.search(changelog)["version"] == released[0]
