"""Check that a release tag names the version of the commit it is on.

Usage::

    python scripts/check_release_tag.py TAG [COMMIT]

``COMMIT`` is the commit the tag is on or is about to be placed on, ``HEAD`` when it is not
given. The check passes when all of these hold:

- ``TAG`` is ``v`` followed by the ``__version__`` that ``src/weft/__init__.py`` holds at
  ``COMMIT``.
- The first released heading of ``CHANGELOG.md`` at ``COMMIT``, ``## [x.y.z]``, is that version.
- ``COMMIT`` is on the branch ``main`` of the remote ``origin``, which the script fetches.

The script writes one line on standard error per condition that does not hold, as an error
annotation in a GitHub Actions run, and exits with 1. It reads both files from the commit and
not from the working tree. Requires git, and in a shallow checkout reports a commit whose
history is absent as not on ``main``.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = re.compile(r'^__version__ = "(?P<version>[^"]+)"$', re.MULTILINE)
RELEASED_HEADING = re.compile(r"^## \[(?P<version>\d[^\]]*)\]", re.MULTILINE)


def git(*arguments: str, permitted: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess[str]:
    """Run git in ``ROOT``, exiting with its standard error on a status not in ``permitted``."""
    completed = subprocess.run(
        ["git", *arguments], cwd=ROOT, capture_output=True, encoding="utf-8", check=False
    )
    if completed.returncode not in permitted:
        sys.exit(f"git {' '.join(arguments)} failed: {completed.stderr.strip()}")
    return completed


def version_in(pattern: re.Pattern[str], commit: str, path: str) -> str | None:
    """Return the version of the first match of ``pattern`` in ``path`` at ``commit``, if any."""
    found = pattern.search(git("show", f"{commit}:{path}").stdout)
    return found["version"] if found else None


def is_on_main(commit: str) -> bool:
    """Return whether ``commit`` is the head of ``origin``'s ``main`` or an ancestor of it."""
    git("fetch", "--quiet", "origin", "main")
    ancestry = git("merge-base", "--is-ancestor", commit, "FETCH_HEAD", permitted=(0, 1))
    return ancestry.returncode == 0


def problems(tag: str, commit: str) -> list[str]:
    """Return one message per condition of a release that ``tag`` on ``commit`` does not meet."""
    found = []
    version = version_in(VERSION, commit, "src/weft/__init__.py")
    released = version_in(RELEASED_HEADING, commit, "CHANGELOG.md")
    if tag != f"v{version}":
        found.append(f"tag {tag} does not match __version__ {version}, whose tag is v{version}")
    if released != version:
        found.append(
            f"the newest released heading of CHANGELOG.md is {released}, "
            f"and __version__ is {version}"
        )
    if not is_on_main(commit):
        found.append(f"the commit {commit} of tag {tag} is not on main")
    return found


def main(argv: list[str] | None = None) -> int:
    """Check the tag the command line names and return the exit status."""
    parser = argparse.ArgumentParser(description="Check a release tag against its commit.")
    parser.add_argument("tag")
    parser.add_argument("commit", nargs="?", default="HEAD")
    arguments = parser.parse_args(argv)
    found = problems(arguments.tag, arguments.commit)
    prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") == "true" else "error: "
    for problem in found:
        print(f"{prefix}{problem}", file=sys.stderr)
    if not found:
        print(f"tag {arguments.tag} matches the version and changelog of {arguments.commit}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
