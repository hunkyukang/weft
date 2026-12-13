import re
import tomllib

import pytest

import weft
from weft.test._checkout import ROOT, needs_checkout

RELEASE_HEADING = re.compile(r"^## \[(?P<version>\d+\.\d+\.\d+(\.dev\d+)?)\].*$", re.MULTILINE)
NEXT_HEADING = re.compile(r"^#{1,2} ", re.MULTILINE)
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
NOT_ENTRY_TEXT = re.compile(r"^\s*(#+(\s|$)|\[[^\]]+\]:\s)")
VERSION_BEFORE_THE_FIRST_RELEASE = "0.0.3"
NO_BINDINGS = (
    "the sysml-toolkit bindings (sysmlv2) are not installed: run "
    "`python scripts/build_toolkit.py --install`, or install the sysmlv2 wheel of a Weft release"
)


def test_package_imports_and_has_a_pep440_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+(\.dev\d+)?", weft.__version__)


def test_the_installed_bindings_are_built_with_the_patch_series():
    sysmlv2 = pytest.importorskip("sysmlv2", reason=NO_BINDINGS)
    assert callable(sysmlv2.check)
    assert hasattr(sysmlv2.Session, "satisfaction_claims")


@needs_checkout
def test_the_installed_bindings_are_the_release_the_versions_table_names():
    sysmlv2 = pytest.importorskip("sysmlv2", reason=NO_BINDINGS)
    row = next(
        line
        for line in (ROOT / "docs/VERSIONS.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("| [sysml-toolkit]")
    )
    assert row.split("|")[2].strip().startswith(f"{sysmlv2.__version__}, pinned at ")


@needs_checkout
def test_pytest_puts_src_on_path():
    # A bare checkout runs the suite without `pip install -e .`, so the
    # src layout must be on pytest's path or `import weft` fails at collection.
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "src" in config["tool"]["pytest"]["ini_options"]["pythonpath"]


def newest_released_entry(changelog: str) -> tuple[str, str] | None:
    """Return the version and entry text of the first released heading, or None.

    The entry text omits subsection headings, link reference definitions, and HTML comments.
    """
    heading = RELEASE_HEADING.search(changelog)
    if heading is None:
        return None
    following = NEXT_HEADING.search(changelog, heading.end())
    entry = changelog[heading.end() : following.start() if following else len(changelog)]
    lines = HTML_COMMENT.sub("", entry).splitlines()
    text = [line.strip() for line in lines if line.strip() and not NOT_ENTRY_TEXT.match(line)]
    return heading["version"], "\n".join(text)


def test_the_newest_released_entry_is_the_first_version_heading():
    changelog = "## [Unreleased]\n\n## [0.1.0] - 2027-01-04\n\nAdded.\n\n## [0.0.9]\n\nFixed.\n"
    assert newest_released_entry(changelog) == ("0.1.0", "Added.")
    assert newest_released_entry("# Changelog\n\n## [Unreleased]\n") is None
    assert newest_released_entry("## [Next]\n\n## [unreleased]\n\nText.\n") is None
    assert newest_released_entry("## [Unreleased]\n\n## [0.0.4]\n\n## [0.0.3]\n\nA.\n") == (
        "0.0.4",
        "",
    )


def test_an_entry_of_only_subsections_links_or_comments_is_empty():
    assert newest_released_entry("## [0.0.4]\n\n### Added\n\n## [0.0.3]\n\nA.\n") == ("0.0.4", "")
    assert newest_released_entry("## [0.0.4]\n\n[0.0.4]: https://example.org/v0.0.4\n") == (
        "0.0.4",
        "",
    )
    assert newest_released_entry("## [0.0.4]\n\n<!--\nTo do.\n-->\n") == ("0.0.4", "")
    assert newest_released_entry("## [0.0.4]\n\n### Added\n\n- A [link][x].\n") == (
        "0.0.4",
        "- A [link][x].",
    )
    assert newest_released_entry("## [0.0.4]\n\n#52 made the guard stricter.\n") == (
        "0.0.4",
        "#52 made the guard stricter.",
    )


@needs_checkout
def test_the_version_is_the_newest_released_changelog_heading():
    released = newest_released_entry((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    if released is None:
        assert weft.__version__ == VERSION_BEFORE_THE_FIRST_RELEASE, (
            f"__version__ is {weft.__version__}, and CHANGELOG.md has no released heading, "
            f"so the version stays {VERSION_BEFORE_THE_FIRST_RELEASE} until the release commit "
            "that adds the first release entry (AGENTS.md rule 16)"
        )
    else:
        version, entry = released
        assert weft.__version__ == version, (
            f"__version__ is {weft.__version__}, and the newest released heading of "
            f"CHANGELOG.md is {version}; the version changes only in the release commit "
            "that adds its entry (AGENTS.md rule 16)"
        )
        assert entry, f"CHANGELOG.md's heading for {version} has no entry (AGENTS.md rule 10)"
