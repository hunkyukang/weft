"""Finding and installing the standard library (decision 0021)."""

import tomllib
from pathlib import Path

import pytest

from weft import standard_library
from weft.standard_library import (
    DIRECTORY,
    VARIABLE,
    LibraryError,
    data_directory,
    install,
    installed_directory,
    pinned_commit,
    resolve,
)


@pytest.fixture
def user_data(tmp_path, monkeypatch):
    """Point the per-user data directory at a temporary directory on every platform."""
    monkeypatch.setattr(standard_library, "data_directory", lambda: tmp_path / "data")
    monkeypatch.delenv(VARIABLE, raising=False)
    return tmp_path / "data"


def directory(path):
    path.mkdir(parents=True)
    return path


def test_the_per_user_data_directory_follows_the_platform():
    home = Path("/home/u")
    assert data_directory({}, "linux", home) == home / ".local" / "share"
    absolute = str(Path("/data").absolute())
    assert data_directory({"XDG_DATA_HOME": absolute}, "linux", home) == Path(absolute)
    assert data_directory({"XDG_DATA_HOME": "relative"}, "linux", home) == (
        home / ".local" / "share"
    )
    assert data_directory({"XDG_DATA_HOME": absolute}, "darwin", home) == (
        home / "Library" / "Application Support"
    )
    assert data_directory({"LOCALAPPDATA": "C:/L"}, "win32", home) == Path("C:/L")
    assert data_directory({}, "win32", home) == home / "AppData" / "Local"


def test_the_installed_directory_is_keyed_by_the_pinned_commit(user_data):
    pins = tomllib.loads(standard_library.PINS.read_text(encoding="utf-8"))
    assert pinned_commit() == pins["library"]
    assert installed_directory() == (
        user_data / "weft" / "sysml-v2-release" / pins["library"] / DIRECTORY
    )


def test_the_option_comes_before_the_variable_and_the_variable_before_the_installed_directory(
    user_data, tmp_path, monkeypatch
):
    option = directory(tmp_path / "option")
    variable = directory(tmp_path / "variable")
    installed = directory(installed_directory())
    assert resolve() == installed
    monkeypatch.setenv(VARIABLE, str(variable))
    assert resolve() == variable
    assert resolve(option) == option


def test_a_named_library_that_is_not_a_directory_is_refused(user_data, tmp_path, monkeypatch):
    directory(installed_directory())
    missing = tmp_path / "missing"
    with pytest.raises(LibraryError, match="is not a directory"):
        resolve(missing)
    monkeypatch.setenv(VARIABLE, str(missing))
    with pytest.raises(LibraryError) as raised:
        resolve()
    assert str(raised.value) == f"the standard library directory {missing} is not a directory"


def test_a_missing_library_names_the_three_ways_to_give_one(user_data):
    with pytest.raises(LibraryError) as raised:
        resolve()
    message = str(raised.value)
    for way in ("--library", VARIABLE, "weft library install"):
        assert way in message
    assert str(installed_directory().parent) in message
    assert pinned_commit() in message


def test_install_checks_out_only_the_library_at_the_pinned_commit(user_data, monkeypatch):
    commands = []

    def record(root, *arguments):
        commands.append((root, arguments))
        return b""

    monkeypatch.setattr(standard_library, "git", record)
    assert install() == installed_directory()
    checkout = installed_directory().parent
    assert checkout.is_dir()
    assert {root for root, _ in commands} == {checkout}
    assert [arguments for _, arguments in commands] == [
        ("init", "-q"),
        ("remote", "add", "origin", "https://github.com/Systems-Modeling/SysML-v2-Release"),
        ("sparse-checkout", "set", "sysml.library"),
        ("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", pinned_commit()),
        ("checkout", "-q", "--force", "FETCH_HEAD"),
    ]


def test_install_fetches_again_into_a_directory_it_filled(user_data, monkeypatch):
    directory(installed_directory().parent / ".git")
    commands = []

    def record(root, *arguments):
        commands.append(arguments[0])
        return b""

    monkeypatch.setattr(standard_library, "git", record)
    install()
    assert commands == ["fetch", "checkout"]
