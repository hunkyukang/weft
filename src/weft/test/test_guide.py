"""The getting-started guide in ``docs/guide/`` runs as written (zwelz3/weft#156).

The pages are read in the order of ``PAGES``, and each fenced block is carried
out in a new git repository:

- A ``literalinclude`` of a file under ``docs/guide/example/`` whose caption is
  a file name writes that file into the project, its directory created. The
  caption ``NAME (append)`` appends to it, and ``NAME (as weft init writes it)``
  compares the project's file with the included one.
- A ``console`` block runs each line that starts with ``$``: ``weft`` through
  ``weft.cli.main``, ``git`` as a subprocess, ``pytest`` as a subprocess with
  only the plugin of this package, no cache or bytecode files, and the standard
  library ``weft library install`` put in the per-user directory, and ``cd``.
  A ``weft`` command exits with status 0 unless the next command is
  ``echo $?``, whose quoted line is then the status. A ``git`` or ``pytest``
  command exits with status 0. The lines after a command are the output the
  guide quotes. Each must equal a line the command wrote, in order;
  ``<path>``, ``<iri>``, ``<count>``, and ``<short-hash>`` stand for a value that
  differs between runs. A name ending in ``-commit`` between angle brackets stands for a commit
  hash; quoted alone after a ``git`` command, it names that command's hash,
  which a later included file holds in place of the name. A line ``...``
  stands for lines left out, and without one the quoted lines are all that a
  ``weft`` command wrote.
- A ``json`` block is the MCP client configuration, started by its own test.

``troubleshooting.md`` gives, in the last ``console`` block before its first
section, the commands that return the project to the state each section starts
from. The test runs that block again before each section, as the page tells
the reader. ``weft library install`` copies the tests' standard library in
place of fetching it.
"""

import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import weft
from weft import standard_library
from weft.cli import main, parser
from weft.standard_library import VARIABLE
from weft.test._checkout import ROOT, needs_checkout
from weft.test._fprime import GIT_IDENTITY

pytestmark = needs_checkout

GUIDE = ROOT / "docs" / "guide"
EXAMPLE = GUIDE / "example"
PAGES = (
    "index.md",
    "first-model.md",
    "reporting.md",
    "tests-and-issues.md",
    "project-intents.md",
    "agent.md",
    "publishing-model-documentation.md",
    "troubleshooting.md",
)
RESET_AT_EACH_SECTION = "troubleshooting.md"
PROJECT = "thermostat"
FENCE = re.compile(r"^(`{3,})(.*)$")
OPTION = re.compile(r"^:(\w[\w-]*):\s*(.*)$")
INCLUDE = re.compile(r"^\{literalinclude\}\s+(\S+)$")
APPEND = " (append)"
EXPECT = " (as weft init writes it)"
ELISION = "..."
STATUS = "echo $?"
PLACEHOLDERS = {
    "<path>": r"\S+",
    "<iri>": r"\S+",
    "<count>": r"\d+",
    "<short-hash>": r"[0-9a-f]{7,40}",
}
COMMIT_NAME = re.compile(r"<[a-z]+(?:-[a-z]+)*-commit>")
COMMIT = re.compile(r"[0-9a-f]{40}")
PYTEST_ENVIRONMENT = {
    "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    "PYTEST_PLUGINS": "weft.pytest_plugin",
    "PYTEST_ADDOPTS": "-p no:cacheprovider",
    "PYTHONDONTWRITEBYTECODE": "1",
}
UNRUN_LANGUAGES = {"json", "markdown"}
KEYWORDS = ("metadata", "decide", "allocation", "verification", "entry", "exit")
TOOLS = (
    "check",
    "describe_element",
    "list_members",
    "apply_transformation",
    "render_view",
    "validate",
    "list_intents",
    "run_intent",
)


def blocks(page):
    """Return the page's headings and fenced blocks in order.

    Each is ``("heading", text, line)`` for a second-level heading, or
    ``(info string, lines, line)`` for a block.
    """
    found = []
    lines = (GUIDE / page).read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        opened = FENCE.match(line)
        if opened:
            body = []
            start = index + 1
            index += 1
            while lines[index] != opened.group(1):
                body.append(lines[index])
                index += 1
            found.append((opened.group(2).strip(), body, start))
        elif line.startswith("## "):
            found.append(("heading", line[3:], index + 1))
        index += 1
    return found


def quoted_pattern(line):
    pattern = re.escape(line)
    for placeholder, expression in PLACEHOLDERS.items():
        pattern = pattern.replace(re.escape(placeholder), expression)
    for name in set(COMMIT_NAME.findall(line)):
        pattern = pattern.replace(re.escape(name), COMMIT.pattern)
    return re.compile(pattern)


def assert_quoted(quoted, written, where, complete):
    """Assert that the lines of ``quoted`` are lines of ``written``, in order, and with
    ``complete`` and no elision that they are every line."""
    remaining = iter(written)
    for line in quoted:
        if line == ELISION:
            continue
        pattern = quoted_pattern(line)
        assert any(pattern.fullmatch(candidate) for candidate in remaining), (
            f"{where}: the guide quotes {line!r}, and the command wrote {written}"
        )
    if complete and ELISION not in quoted:
        assert len(quoted) == len(written), (
            f"{where}: the guide quotes {quoted} with no elision, and the command wrote {written}"
        )


class Guide:
    """A reader who carries out the guide in a directory."""

    def __init__(self, directory, monkeypatch):
        self.directory = directory
        self.monkeypatch = monkeypatch
        self.project = directory / PROJECT
        self.recipe: tuple[list[str], str] | None = None
        self.status = 0
        self.commits: dict[str, str] = {}
        monkeypatch.chdir(directory)

    def git(self, *arguments):
        completed = subprocess.run(
            ["git", *GIT_IDENTITY, *arguments], capture_output=True, check=False, text=True
        )
        assert completed.returncode == 0, completed.stderr
        return (completed.stdout + completed.stderr).splitlines()

    def pytest(self, arguments):
        path = os.pathsep.join(
            [str(Path(weft.__file__).parent.parent), *filter(None, [os.environ.get("PYTHONPATH")])]
        )
        completed = subprocess.run(
            [sys.executable, "-m", "pytest", *arguments],
            capture_output=True,
            check=False,
            text=True,
            env={
                **os.environ,
                **PYTEST_ENVIRONMENT,
                "PYTHONPATH": path,
                VARIABLE: str(standard_library.installed_directory()),
            },
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        return (completed.stdout + completed.stderr).splitlines()

    def weft(self, arguments):
        written = io.StringIO()
        with contextlib.redirect_stdout(written), contextlib.redirect_stderr(written):
            try:
                self.status = main(arguments)
            except SystemExit as exited:
                self.status = exited.code if isinstance(exited.code, int) else 1
        return written.getvalue().splitlines()

    def run(self, command, where):
        words = shlex.split(command)
        if words[0] == "weft":
            return self.weft(words[1:])
        if words[0] == "git":
            return self.git(*words[1:])
        if words[0] == "pytest":
            return self.pytest(words[1:])
        if words == ["echo", "$?"]:
            return [str(self.status)]
        if words[0] == "cd" and len(words) == 2:
            self.monkeypatch.chdir(words[1])
            return []
        pytest.fail(f"{where}: the guide shows a command this test does not run: {command}")

    def console(self, lines, where):
        commands: list[tuple[str, list[str]]] = []
        for line in lines:
            if line.startswith("$ "):
                commands.append((line[2:], []))
            else:
                assert commands, f"{where}: output before the first command"
                commands[-1][1].append(line)
        for index, (command, quoted) in enumerate(commands):
            written = self.run(command, where)
            assert_quoted(quoted, written, f"{where}: {command}", command.startswith("weft "))
            if command.startswith("git ") and len(quoted) == 1 and COMMIT_NAME.fullmatch(quoted[0]):
                self.commits[quoted[0]] = written[-1]
            stated = commands[index + 1 : index + 2] == [(STATUS, [str(self.status)])]
            if command.startswith("weft ") and not stated:
                assert self.status == 0, (
                    f"{where}: {command} exits with {self.status}, and the guide does not "
                    f"follow it with `{STATUS}`: {written}"
                )

    def include(self, source, options, where):
        included = (GUIDE / source).resolve()
        assert EXAMPLE in included.parents, f"{where}: {source} is outside the example"
        text = included.read_text(encoding="utf-8")
        for name in set(COMMIT_NAME.findall(text)):
            assert name in self.commits, f"{where}: no command before it gives {name}"
            text = text.replace(name, self.commits[name])
        caption = options["caption"]
        if caption.endswith(EXPECT):
            written = (self.project / caption.removesuffix(EXPECT)).read_text(encoding="utf-8")
            assert written == text, where
        elif caption.endswith(APPEND):
            with (self.project / caption.removesuffix(APPEND)).open("a", encoding="utf-8") as file:
                file.write(text)
        else:
            (self.project / caption).parent.mkdir(parents=True, exist_ok=True)
            (self.project / caption).write_text(text, encoding="utf-8")

    def reset(self):
        self.monkeypatch.chdir(self.project)
        assert self.recipe is not None, "no console block before the first section"
        self.console(*self.recipe)
        assert self.git("status", "--porcelain") == [], "the recipe leaves a change"

    def follow(self, page, sections=True):
        """Carry out the blocks of ``page``, or with ``sections`` false those before its
        first second-level heading."""
        sectioned = False
        for info, body, line in blocks(page):
            where = f"{page}:{line}"
            included = INCLUDE.match(info)
            if info == "heading":
                if not sections:
                    return
                sectioned = True
                if page == RESET_AT_EACH_SECTION:
                    self.reset()
            elif info == "console":
                self.console(body, where)
                if page == RESET_AT_EACH_SECTION and not sectioned:
                    self.recipe = (body, where)
            elif included:
                options = {found[1]: found[2] for found in map(OPTION.match, body) if found}
                self.include(included.group(1), options, where)
            else:
                assert info in UNRUN_LANGUAGES, f"{where}: a block this test does not carry out"


def reader(directory, monkeypatch, library):
    """Return a reader in an empty directory under ``directory``, with no standard
    library but the one ``weft library install`` puts in the per-user directory."""
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    monkeypatch.delenv(VARIABLE, raising=False)
    monkeypatch.setattr(standard_library, "data_directory", lambda: directory / "user-data")

    def checkout(root, *arguments):
        if arguments[0] == "checkout":
            shutil.copytree(library, root / standard_library.DIRECTORY, dirs_exist_ok=True)
        return b""

    monkeypatch.setattr(standard_library, "git", checkout)
    work = directory.resolve() / "work"
    work.mkdir()
    return Guide(work, monkeypatch)


@pytest.fixture
def guide(tmp_path, monkeypatch, library):
    return reader(tmp_path, monkeypatch, library)


@pytest.fixture(scope="module")
def followed(tmp_path_factory, library):
    """The guide's project as the pages before the troubleshooting page, and that page
    before its first section, leave it."""
    with pytest.MonkeyPatch.context() as monkeypatch:
        guide = reader(tmp_path_factory.mktemp("guide"), monkeypatch, library)
        for page in PAGES:
            if page != RESET_AT_EACH_SECTION:
                guide.follow(page)
        guide.follow(RESET_AT_EACH_SECTION, sections=False)
        yield guide


@pytest.fixture
def finished(followed):
    """``followed``, returned to the finished project as the troubleshooting page tells
    the reader."""
    followed.reset()
    return followed


def test_every_command_and_model_of_the_guide_runs_and_writes_what_the_guide_quotes(guide):
    for page in PAGES:
        guide.follow(page)


def test_the_guides_pages_are_the_pages_the_site_lists():
    index = (ROOT / "docs" / "index.md").read_text(encoding="utf-8")
    listed = re.findall(r"^guide/(\S+)$", index, re.MULTILINE)
    assert [f"{name}.md" for name in listed] == list(PAGES)
    assert sorted(path.name for path in GUIDE.glob("*.md")) == sorted(PAGES)


def test_every_example_file_is_shown_by_the_guide():
    shown = {
        (GUIDE / included[1]).resolve()
        for page in PAGES
        for info, _, _ in blocks(page)
        if (included := INCLUDE.match(info))
    }
    assert shown == {path for path in EXAMPLE.rglob("*") if path.is_file()}


def test_the_documentation_of_the_guides_project_lists_its_elements_and_links(finished):
    finished.weft(["docs", "main", "--output", "site/model"])
    model = finished.project / "site" / "model"
    assert sorted(path.relative_to(model).as_posix() for path in model.rglob("*.md")) == [
        "index.md",
        "packages/Thermostat.md",
        "packages/ThermostatRequirements.md",
        "packages/WeftProfile.md",
        "traceability.md",
        "views.md",
    ]
    head = finished.git("rev-parse", "HEAD")[0]
    report = "\n".join(finished.weft(["report", "main"])).replace(f"Commit `{head}`. ", "")
    assert (model / "traceability.md").read_text(encoding="utf-8").splitlines() == (
        report.splitlines()
    )
    requirements = (model / "packages" / "ThermostatRequirements.md").read_text(encoding="utf-8")
    (row,) = [line for line in requirements.splitlines() if line.startswith("| holdTemperature |")]
    for cell in (
        "| RequirementUsage | REQ-1 | TraceLinks |",
        "The thermostat shall hold the room within 1 K of the setpoint.",
        "method: test",
        "satisfied by: CMP-2",
        "verified by: VER-1",
        "issue: [issue:1](<https://example.org/thermostat/issues/1>)",
        "test: [test:tests.test_control.test_hold](<https://example.org/thermostat/tests/",
        "decision: [decision:0001](<https://example.org/thermostat/decisions/0001>)",
    ):
        assert cell in row
    architecture = (model / "packages" / "Thermostat.md").read_text(encoding="utf-8")
    rows = {line.split(" | ")[0]: line for line in architecture.splitlines()}
    assert (
        "| PartUsage | CMP-2 | Component | none | satisfies: REQ-1 |" in rows["| Unit::controller"]
    )
    assert "| InterfaceUsage | IF-2 | Interface |" in rows["| Unit::wiring"]
    assert "connected to Thermostat::Sensor::reading" in rows["| Unit::wiring"]
    assert "connected to Thermostat::Controller::reading" in rows["| Unit::wiring"]


def test_the_agent_configuration_starts_the_service_on_the_guides_project(finished, monkeypatch):
    mcp = pytest.importorskip("mcp")
    import anyio

    from weft import service

    page = (GUIDE / "agent.md").read_text(encoding="utf-8")
    (snippet,) = [body for info, body, _ in blocks("agent.md") if info == "json"]
    (configured,) = json.loads("\n".join(snippet))["mcpServers"].values()
    assert configured["command"] == "weft"
    arguments = [
        argument.replace(f"/path/to/{PROJECT}", str(finished.project))
        for argument in configured["args"]
    ]
    assert parser().parse_args(arguments).command == "mcp"
    served: list[service.Project] = []
    monkeypatch.setattr(service, "serve", served.append)
    monkeypatch.chdir(finished.directory)
    assert main(arguments) == 0
    (project,) = served
    assert project.root == finished.project

    async def calling():
        async with mcp.Client(service.server(project)) as client:
            names = {tool.name for tool in (await client.list_tools()).tools}
            checked = await client.call_tool("check", {})
            return names, checked.structured_content

    names, checked = anyio.run(calling)
    assert names == set(TOOLS)
    assert all(f"| `{tool}` |" in page for tool in TOOLS)
    assert checked["passed"] is True


@pytest.mark.parametrize("keyword", KEYWORDS)
def test_each_keyword_the_guide_names_is_refused_as_a_name(finished, keyword):
    page = (GUIDE / "troubleshooting.md").read_text(encoding="utf-8")
    assert f"`{keyword}`" in page
    source = (EXAMPLE / "troubleshooting" / "keyword-name.sysml").read_text(encoding="utf-8")
    (finished.project / "valves.sysml").write_text(
        source.replace("entry", keyword), encoding="utf-8"
    )
    finished.git("add", "valves.sysml")
    assert finished.weft(["check"]) == [
        f"valves.sysml:3:13: error: expected `;` or `{{`, found `{keyword}`"
    ]
