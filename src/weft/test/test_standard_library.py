"""Finding and installing the standard library (decision 0021)."""

import ast
import shutil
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
from weft.test._fprime import git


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
    assert data_directory({"LOCALAPPDATA": "relative"}, "win32", home) == (
        home / "AppData" / "Local"
    )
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
        (
            "config",
            "remote.origin.url",
            "https://github.com/Systems-Modeling/SysML-v2-Release",
        ),
        ("sparse-checkout", "set", "sysml.library"),
        ("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", pinned_commit()),
        ("checkout", "-q", "--force", "FETCH_HEAD"),
    ]


@pytest.fixture
def release(tmp_path, monkeypatch):
    """A local repository in the place of SysML-v2-Release, with its head commit pinned."""
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    origin = directory(tmp_path / "release")
    git(origin, "init", "-q")
    for name in ("sysml.library/Kernel/Base.kerml", "doc/guide.txt", "LICENSE"):
        (origin / name).parent.mkdir(parents=True, exist_ok=True)
        (origin / name).write_text(name, encoding="utf-8")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "Release")
    git(origin, "config", "uploadpack.allowFilter", "true")
    git(origin, "config", "uploadpack.allowReachableSHA1InWant", "true")
    commit = git(origin, "rev-parse", "HEAD")
    monkeypatch.setattr(standard_library, "REPOSITORY", origin.as_uri())
    monkeypatch.setattr(standard_library, "pinned_commit", lambda: commit)
    return origin


def checked_out(checkout):
    return sorted(
        path.relative_to(checkout).as_posix()
        for path in checkout.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(checkout).parts
    )


def test_install_checks_out_the_library_and_no_other_directory(user_data, release):
    assert install() == installed_directory()
    checkout = installed_directory().parent
    assert checked_out(checkout) == ["LICENSE", "sysml.library/Kernel/Base.kerml"]
    (installed_directory() / "Kernel" / "Base.kerml").unlink()
    install()
    assert checked_out(checkout) == ["LICENSE", "sysml.library/Kernel/Base.kerml"]


def test_install_completes_a_checkout_that_stopped_after_git_init(user_data, release):
    checkout = directory(installed_directory().parent)
    git(checkout, "init", "-q")
    install()
    assert checked_out(checkout) == ["LICENSE", "sysml.library/Kernel/Base.kerml"]


NETWORK_MODULES = {
    "aiohttp",
    "ftplib",
    "http",
    "httpx",
    "requests",
    "smtplib",
    "socket",
    "ssl",
    "urllib.request",
    "urllib3",
}
REMOTE_GIT_COMMANDS = {"clone", "fetch", "ls-remote", "pull", "push", "submodule"}


def imported(tree):
    """Return the modules ``tree`` imports, each with every package above it."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules = [f"{node.module}.{alias.name}" for alias in node.names]
        else:
            continue
        for module in modules:
            parts = module.split(".")
            names |= {".".join(parts[: count + 1]) for count in range(len(parts))}
    return names


def test_install_is_the_one_function_that_reaches_a_remote_and_only_the_cli_calls_it():
    package = Path(standard_library.__file__).parent
    reaching, calling = set(), set()
    for path in sorted(package.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert not imported(tree) & NETWORK_MODULES, path.name
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef):
                continue
            for call in ast.walk(function):
                if not isinstance(call, ast.Call):
                    continue
                name = getattr(call.func, "attr", getattr(call.func, "id", None))
                if name == "install":
                    calling.add((path.name, function.name))
                if name == "git" and any(
                    isinstance(argument, ast.Constant) and argument.value in REMOTE_GIT_COMMANDS
                    for argument in call.args
                ):
                    reaching.add((path.name, function.name))
    assert reaching == {("standard_library.py", "install")}
    assert calling == {("cli.py", "run_library")}
