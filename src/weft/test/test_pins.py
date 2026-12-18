"""The pinned commits and the required holonic release agree wherever they are stated.

Decision 0002 pins sysml-toolkit and the standard library, and docs/VERSIONS.md
records both. ``toolkit/pins.toml`` is the file CI and
``scripts/build_toolkit.py`` read the toolkit pins from, and
``src/weft/data/pins.toml`` is the copy the package ships, which
``weft library install`` reads (decision 0021). The packaged metaclass
table records the toolkit commit it was generated at. Weft installs holonic
from a PyPI release (decision 0003): docs/VERSIONS.md records the release,
``pyproject.toml`` and ``pixi.toml`` require it with the same rdflib range, and
decision 0010's probe states it in its install line. The lint tools are pinned to
one release each in ``pyproject.toml`` and ``pixi.toml``. Each pin is compared with the
other artifacts, so a change to one without the others fails here. The check
reads only the checkout (AGENTS.md rule 9).
"""

import re
import tomllib

from weft import standard_library
from weft.metamodel import load_metamodel
from weft.test._checkout import ROOT, needs_checkout

pytestmark = needs_checkout

HASH = re.compile(r"`([0-9a-f]{40})`")


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def decision_hash(rel, row_marker):
    for line in read(rel).splitlines():
        if row_marker in line:
            found = HASH.findall(line)
            if found:
                return found[0]
    raise AssertionError(f"no pinned hash on a line containing {row_marker!r} in {rel}")


def versions_row_hashes(project):
    """The hashes in the Version cell and in the review cell of a project's row."""
    for row in read("docs/VERSIONS.md").splitlines():
        if row.startswith(f"| [{project}]"):
            _, _, version, review, _ = row.split("|")
            return HASH.findall(version), HASH.findall(review)
    raise AssertionError(f"docs/VERSIONS.md has no row for {project}")


def holonic_release():
    """The release the Version cell of docs/VERSIONS.md's holonic row names, checked
    against the requirement and the wheel the same cell states."""
    for row in read("docs/VERSIONS.md").splitlines():
        if row.startswith("| [holonic]"):
            version = row.split("|")[2]
            match = re.match(r" (\d+\.\d+\.\d+) from PyPI ", version)
            assert match, "docs/VERSIONS.md names no holonic release"
            release = match.group(1)
            assert re.findall(r"`holonic==([^`]+)`", version) == [release]
            assert re.findall(r"`holonic-([^-`]+)-py3-none-any\.whl`", version) == [release]
            return release
    raise AssertionError("docs/VERSIONS.md has no row for holonic")


def test_toolkit_and_library_pins_agree():
    decision = "docs/decisions/0002-sysml-toolkit-for-parsing-and-checking.md"
    toolkit = decision_hash(decision, "| sysml-toolkit |")
    library = decision_hash(decision, "| SysML-v2-Release")
    pins = tomllib.loads(read("toolkit/pins.toml"))
    assert pins == {"toolkit": toolkit, "library": library}
    pinned, reviewed = versions_row_hashes("sysml-toolkit")
    assert pinned == [toolkit, library]
    assert {toolkit, library} <= set(reviewed)


def test_the_packaged_pins_are_the_pin_file():
    pins = tomllib.loads(read("toolkit/pins.toml"))
    assert tomllib.loads(standard_library.PINS.read_text(encoding="utf-8")) == pins
    assert standard_library.pinned_commit() == pins["library"]


def test_the_build_script_and_the_package_check_out_the_library_from_one_repository():
    script = read("scripts/build_toolkit.py")
    assert f'LIBRARY_REPOSITORY = "{standard_library.REPOSITORY}"' in script
    assert f'LIBRARY_DIRECTORY = "{standard_library.DIRECTORY}"' in script


def test_the_metaclass_table_was_generated_at_the_toolkit_pin():
    pins = tomllib.loads(read("toolkit/pins.toml"))
    assert load_metamodel().toolkit == pins["toolkit"]


def test_ci_and_the_build_script_read_the_pin_file():
    assert "toolkit/pins.toml" in read(".github/workflows/ci.yml")
    assert '"toolkit" / "pins.toml"' in read("scripts/build_toolkit.py")


def exact_version(specifier):
    """The release an exact ``==`` specifier names, with trailing zero components dropped."""
    match = re.fullmatch(r"==(\d+(?:\.\d+)*)", specifier)
    assert match, f"{specifier!r} names no exact release"
    parts = [int(part) for part in match.group(1).split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return parts


def test_holonic_release_agrees():
    release = exact_version(f"=={holonic_release()}")
    dependencies = tomllib.loads(read("pyproject.toml"))["project"]["dependencies"]
    holonic = [d for d in dependencies if d.startswith("holonic")]
    assert len(holonic) == 1
    assert exact_version(holonic[0].removeprefix("holonic")) == release
    pixi = tomllib.loads(read("pixi.toml"))
    assert exact_version(pixi["pypi-dependencies"]["holonic"]) == release
    probe = re.findall(r'pip install "holonic(==[^"]+)"', read("spike/holons/model_holon_probe.py"))
    assert [exact_version(specifier) for specifier in probe] == [release]


def test_the_rdflib_range_agrees():
    dependencies = tomllib.loads(read("pyproject.toml"))["project"]["dependencies"]
    rdflib = [d.removeprefix("rdflib") for d in dependencies if d.startswith("rdflib")]
    assert rdflib == [tomllib.loads(read("pixi.toml"))["dependencies"]["rdflib"]]


def test_each_lint_tool_is_pinned_to_one_release_in_both_files():
    extra = tomllib.loads(read("pyproject.toml"))["project"]["optional-dependencies"]["lint"]
    pinned = {
        name: exact_version(extra_requirement.removeprefix(name))
        for extra_requirement in extra
        for name in [re.split(r"[=<>!~ ]", extra_requirement, maxsplit=1)[0]]
    }
    pixi = tomllib.loads(read("pixi.toml"))["feature"]["deps-lint"]["dependencies"]
    assert {name: exact_version(specifier) for name, specifier in pixi.items()} == pinned
    assert set(pinned) == {"mypy", "pyproject-fmt", "ruff", "ssort"}
