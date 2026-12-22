"""Finding and installing the standard library (decision 0021)."""

import ast
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from weft import standard_library
from weft.cli import COMMANDS
from weft.standard_library import (
    DEEP_VARIABLE,
    DIRECTORY,
    NAMED_FILES,
    SEARCH_DEPTH,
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
    monkeypatch.delenv(DEEP_VARIABLE, raising=False)
    return tmp_path / "data"


def directory(path):
    path.mkdir(parents=True)
    return path


def library_directory(path):
    """Make a directory that holds the files :func:`resolve` looks for, below its top level."""
    for name in NAMED_FILES:
        (directory(path / Path(name).stem) / name).touch()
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
    option = library_directory(tmp_path / "option")
    variable = library_directory(tmp_path / "variable")
    installed = library_directory(installed_directory())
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


def refusal(directory, absent):
    return (
        f"the standard library directory {directory} does not hold the SysML v2 standard "
        f"library: no {absent} is at or below it"
    )


def test_a_directory_that_does_not_hold_the_library_is_refused(user_data, tmp_path, monkeypatch):
    installed = directory(installed_directory())
    with pytest.raises(LibraryError) as raised:
        resolve()
    both = "ScalarValues.kerml or SysML.sysml"
    assert str(raised.value) == (
        f"{refusal(installed, both)}; run weft library install to complete it"
    )
    other = directory(tmp_path / "other")
    (other / "model.sysml").touch()
    monkeypatch.setenv(VARIABLE, str(other))
    with pytest.raises(LibraryError) as raised:
        resolve()
    assert str(raised.value) == refusal(other, both)
    partial = directory(tmp_path / "partial")
    (partial / "ScalarValues.kerml").touch()
    with pytest.raises(LibraryError) as raised:
        resolve(partial)
    assert str(raised.value) == refusal(partial, "SysML.sysml")


def test_a_library_below_a_symbolic_link_is_found(user_data, tmp_path):
    held = library_directory(tmp_path / "held")
    linking = directory(tmp_path / "linking")
    try:
        (linking / "library").symlink_to(held, target_is_directory=True)
    except OSError:
        pytest.skip("the user cannot create a symbolic link")
    assert resolve(linking) == linking


def test_a_directory_with_two_cycles_of_symbolic_links_is_refused(user_data, tmp_path):
    looped = directory(tmp_path / "looped")
    try:
        for name in ("a", "b"):
            (looped / name).symlink_to(looped, target_is_directory=True)
    except OSError:
        pytest.skip("the user cannot create a symbolic link")
    script = "import sys, pathlib, weft.standard_library as s; s.resolve(pathlib.Path(sys.argv[1]))"
    completed = subprocess.run(
        [sys.executable, "-c", script, str(looped)],
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )
    assert refusal(looped, "ScalarValues.kerml or SysML.sysml") in completed.stderr


def test_a_directory_that_cannot_be_read_is_named_with_the_reason(user_data, tmp_path):
    held = library_directory(tmp_path / "held")
    closed = held / "SysML"
    closed.chmod(0)
    try:
        if os.access(closed, os.R_OK):
            pytest.skip("the user can read every directory")
        with pytest.raises(LibraryError) as raised:
            resolve(held)
    finally:
        closed.chmod(0o700)
    assert str(raised.value) == (
        f"the standard library directory {held} does not hold the SysML v2 standard library: "
        f"no SysML.sysml is found at or below it, and {closed} cannot be read: Permission denied"
    )


def files_at(top, levels):
    """Make a directory whose files :func:`resolve` looks for are ``levels`` levels below it."""
    held = top.joinpath(*(str(level) for level in range(1, levels + 1)))
    directory(held)
    for name in NAMED_FILES:
        (held / name).touch()
    return top


def not_limited(top):
    return (
        f"the search of {top} for the standard library is not limited in depth and can take "
        "minutes in a large directory"
    )


def test_the_search_reads_the_directories_at_most_eight_levels_below_the_one_given(
    user_data, tmp_path
):
    assert SEARCH_DEPTH == 8
    announced: list[str] = []
    for levels in (0, 8):
        top = files_at(tmp_path / f"held-{levels}", levels)
        for deep in (False, True):
            assert resolve(top, deep, announced.append) == top
    beyond = files_at(tmp_path / "beyond", 9)
    with pytest.raises(LibraryError) as raised:
        resolve(beyond, announce=announced.append)
    assert str(raised.value) == (
        f"the standard library directory {beyond} does not hold the SysML v2 standard library: "
        "no ScalarValues.kerml or SysML.sysml is in it or at most 8 levels below it; give "
        "--deep-library-search or set WEFT_SYSML_LIBRARY_DEEP_SEARCH=1 to search below that"
    )
    assert announced == []


def test_the_option_or_the_variable_lifts_the_limit_after_one_line_says_so(
    user_data, tmp_path, monkeypatch
):
    beyond = files_at(tmp_path / "beyond", 10)
    announced: list[str] = []
    assert resolve(beyond, True, announced.append) == beyond
    assert announced == [not_limited(beyond)]
    monkeypatch.setenv(DEEP_VARIABLE, "1")
    monkeypatch.setenv(VARIABLE, str(beyond))
    assert resolve(announce=announced.append) == beyond
    assert announced == [not_limited(beyond)] * 2
    monkeypatch.setenv(DEEP_VARIABLE, "0")
    with pytest.raises(LibraryError, match="at most 8 levels below it"):
        resolve()


def test_a_directory_is_read_when_another_device_has_its_inode(user_data, tmp_path, monkeypatch):
    held = library_directory(tmp_path / "held")
    stat = os.stat
    devices = {str(held / Path(name).stem): device for device, name in enumerate(NAMED_FILES)}

    def numbered(path, **options):
        if str(path) in devices:
            return SimpleNamespace(st_dev=devices[str(path)], st_ino=1)
        return stat(path, **options)

    monkeypatch.setattr(standard_library, "os", SimpleNamespace(**{**vars(os), "stat": numbered}))
    assert resolve(held) == held


def test_a_directory_that_disappears_during_the_search_is_not_named(
    user_data, tmp_path, monkeypatch
):
    searched = directory(tmp_path / "searched")
    gone = directory(searched / "gone")
    scandir = os.scandir

    def disappearing(path):
        if str(path) == str(gone):
            gone.rmdir()
        return scandir(path)

    monkeypatch.setattr(
        standard_library, "os", SimpleNamespace(**{**vars(os), "scandir": disappearing})
    )
    with pytest.raises(LibraryError) as raised:
        resolve(searched)
    assert not gone.exists()
    assert str(raised.value) == refusal(searched, "ScalarValues.kerml or SysML.sysml")


def test_the_named_files_are_in_the_pinned_library(library):
    assert set(NAMED_FILES) <= {path.name for path in library.rglob("*")}
    assert resolve(library) == library
    assert resolve(library.parent) == library.parent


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


def imported(tree, package="weft"):
    """Return the modules ``tree`` imports, each with every package above it.

    A relative import is resolved against ``package``, the package of the
    module ``tree`` was parsed from.
    """
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            parts = package.split(".")
            above = parts[: len(parts) - node.level + 1] if node.level else []
            parent = ".".join([*above, *([node.module] if node.module else [])])
            modules = [f"{parent}.{alias.name}" for alias in node.names]
        else:
            continue
        for module in modules:
            parts = module.split(".")
            names |= {".".join(parts[: count + 1]) for count in range(len(parts))}
    return names


@pytest.mark.parametrize(
    ("source", "package", "expected"),
    [
        ("from .http import x", "weft", {"weft", "weft.http", "weft.http.x"}),
        ("from . import issues", "weft", {"weft", "weft.issues"}),
        ("from ..http import x", "weft.test", {"weft", "weft.http", "weft.http.x"}),
        ("from urllib import request", "weft", {"urllib", "urllib.request"}),
        ("import http.client as c", "weft", {"http", "http.client"}),
    ],
)
def test_imported_resolves_a_relative_import_against_the_package(source, package, expected):
    assert imported(ast.parse(source), package) == expected


def functions(tree):
    """Yield each function of ``tree`` with the name of the function it is, or ``None``
    for the statements outside every function."""
    outside = [node for node in tree.body if not isinstance(node, ast.FunctionDef)]
    yield None, ast.Module(body=outside, type_ignores=[])
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            yield node.name, node


def test_only_install_and_weft_issues_reach_a_remote_and_only_their_commands_call_them():
    package = Path(standard_library.__file__).parent
    importing, reaching, calling, synchronizing = set(), set(), set(), set()
    for path in sorted(package.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if imported(tree) & NETWORK_MODULES:
            importing.add(path.name)
        for name, function in functions(tree):
            if "weft.issues" in imported(function):
                synchronizing.add((path.name, name))
            for call in ast.walk(function):
                if not isinstance(call, ast.Call):
                    continue
                called = getattr(call.func, "attr", getattr(call.func, "id", None))
                if called == "install":
                    calling.add((path.name, name))
                if called == "git" and any(
                    isinstance(argument, ast.Constant) and argument.value in REMOTE_GIT_COMMANDS
                    for argument in call.args
                ):
                    reaching.add((path.name, name))
    assert importing == {"issues.py"}
    assert reaching == {("standard_library.py", "install")}
    assert calling == {("cli.py", "run_library")}
    assert synchronizing == {("cli.py", "run_sync")}
    assert (COMMANDS["library"].__name__, COMMANDS["sync"].__name__) == ("run_library", "run_sync")
