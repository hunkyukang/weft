"""Generate the documentation pages the Sphinx build reads and git does not track.

Writes ``docs/weft-toml.md``, the reference page of ``weft.toml``
(``weft.reference``), and ``docs/models/``, the pages ``weft docs`` writes for
each model in ``models/`` with an index page that links them.

Usage::

    python scripts/build_docs_pages.py

A model is a directory of ``models/`` that holds a ``weft.toml``. Its pages
are those of the ref its configuration marks current. ``weft docs`` reads
commits, so the script runs it in a temporary clone of this checkout in which
every recorded branch is at the checkout's ``HEAD`` and every recorded tag is
at the commit its table records. A model whose configuration holds a
``[model]`` table is derived with it, and any other model with the repository
as its root, its ``*.sysml`` files as its sources, and the profile.

Without the sysml-toolkit bindings, a standard library directory, git, or a
recorded commit in the checkout's history, the index page states what is
absent and the script exits with status 0, so the rest of the documentation
builds. With the environment variable ``WEFT_DOCS_REQUIRE_MODELS`` set to a
non-empty value it exits with status 1 in that case. The script makes no
network request.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from weft import standard_library
from weft.cli import main as weft
from weft.configuration import (
    BRANCH_TABLE,
    CONFIGURATION_FILE,
    Configuration,
    ConfigurationError,
    read_configuration,
)
from weft.documentation import UNPACKAGED
from weft.reference import configuration_reference
from weft.standard_library import LibraryError

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
DOCS = ROOT / "docs"
REFERENCE = DOCS / "weft-toml.md"
MODEL_PAGES = DOCS / "models"
REQUIRE = "WEFT_DOCS_REQUIRE_MODELS"
BUILT_LIBRARY = ROOT / "build/toolkit/sysml-toolkit/spec-refs/SysML-v2-Release/sysml.library"
"""The standard library in the toolkit checkout ``scripts/build_toolkit.py`` makes."""


class Absent(Exception):
    """Something the model pages need is absent from the build environment."""


def git(directory: Path, *arguments: str) -> str:
    """Run git in ``directory`` and return its standard output.

    Raises:
        Absent: git is not on the path.
        subprocess.CalledProcessError: git exits with a non-zero status.
    """
    try:
        completed = subprocess.run(
            ["git", "-C", str(directory), *arguments], capture_output=True, check=True, text=True
        )
    except FileNotFoundError:
        raise Absent("git is not on the path") from None
    return completed.stdout.strip()


def library() -> Path:
    """Return the standard library directory.

    Raises:
        Absent: ``weft.standard_library.resolve`` finds none, and the toolkit
            checkout under ``build/`` holds none.
    """
    try:
        return standard_library.resolve(announce=lambda text: print(text, file=sys.stderr))
    except LibraryError:
        if BUILT_LIBRARY.is_dir():
            return BUILT_LIBRARY
    raise Absent(
        f"no SysML v2 standard library is found; set {standard_library.VARIABLE}, or run "
        "`weft library install` or `scripts/build_toolkit.py`"
    )


def models() -> list[Path]:
    """Return each directory of ``models/`` that holds a configuration file, in name order."""
    return sorted(path.parent for path in MODELS.glob(f"*/{CONFIGURATION_FILE}"))


def has_commit(commit: str) -> bool:
    """Return whether the checkout's history holds ``commit``."""
    found = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "-e", f"{commit}^{{commit}}"],
        capture_output=True,
        check=False,
    )
    return found.returncode == 0


def clone(directory: Path, configurations: list[Configuration]) -> Path:
    """Return a clone of this checkout at its ``HEAD``, with the recorded refs of
    ``configurations`` as the module's docstring states them.

    Raises:
        Absent: git is not on the path, the checkout is not a git working
            tree, or its history does not hold a commit a tag records.
    """
    try:
        head = git(ROOT, "rev-parse", "HEAD")
    except subprocess.CalledProcessError:
        raise Absent(f"{ROOT} is not a git working tree with a commit") from None
    refs = [ref for configuration in configurations for ref in configuration.refs]
    missing = sorted({ref.commit for ref in refs if ref.commit and not has_commit(ref.commit)})
    if missing:
        raise Absent(
            f"the checkout's history does not hold the recorded commits {', '.join(missing)}; "
            "a shallow clone is deepened with `git fetch --unshallow`"
        )
    target = directory / "clone"
    git(ROOT, "clone", "-q", "--shared", "--no-checkout", str(ROOT), str(target))
    git(target, "checkout", "-q", "--detach", head)
    for ref in refs:
        if ref.kind == BRANCH_TABLE:
            git(target, "update-ref", ref.full_name, head)
        else:
            git(target, "update-ref", ref.full_name, str(ref.commit))
    return target


def generate(model: Path, configuration: Configuration, checkout: Path, output: Path) -> None:
    """Write the pages of the current ref of ``model`` to ``output`` with ``weft docs``.

    Raises:
        SystemExit: ``weft docs`` fails; the message holds what it wrote to standard error.
    """
    relative = model.relative_to(ROOT)
    arguments = [
        "docs",
        configuration.current_ref().full_name,
        "--output",
        str(output),
        "--configuration",
        str(checkout / relative / CONFIGURATION_FILE),
        "--library",
        str(library()),
    ]
    if configuration.model is None:
        arguments += ["--root", str(checkout), "--sources", f"{relative.as_posix()}/*.sysml"]
        arguments.append("--profile")
    errors = io.StringIO()
    with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
        status = weft(arguments)
    if status:
        sys.exit(f"weft docs failed on {relative}:\n{errors.getvalue().strip()}")


def model_index(generated: list[str], notes: list[str], unpackaged: Sequence[str] = ()) -> str:
    """Return the index page of ``docs/models/``.

    Args:
        generated: The names of the models whose pages were written.
        notes: One sentence per model, or for the whole build, whose pages were not.
        unpackaged: The names of the generated models that have an ``unpackaged.md`` page.
    """
    lines = [
        "# Models",
        "",
        "`weft docs` writes these pages from each model in `models/`, at the commit the "
        "documentation is built from. "
        "Each model's pages are an index, the traceability matrix and the gap analysis, one "
        "page per package, and the PlantUML text of the model's views.",
        "",
    ]
    if notes:
        lines += ["```{warning}", *notes, "```", ""]
    if generated:
        lines += ["```{toctree}", ":maxdepth: 1", ""]
        lines += [f"{name} <{name}/index>" for name in generated]
        lines += ["```", "", "```{toctree}", ":hidden:", ":glob:", ""]
        lines += ["*/traceability", "*/views", "*/packages/*"]
        lines += [f"{name}/unpackaged" for name in unpackaged]
        lines += ["```", ""]
    return "\n".join(lines)


def build_model_pages() -> list[str]:
    """Write ``docs/models/`` anew, and return the notes on what was not generated."""
    if MODEL_PAGES.is_dir():
        shutil.rmtree(MODEL_PAGES)
    MODEL_PAGES.mkdir(parents=True)
    generated: list[str] = []
    notes: list[str] = []
    recorded: dict[Path, Configuration] = {}
    for model in models():
        configuration = read_configuration(model / CONFIGURATION_FILE)
        try:
            configuration.current_ref()
            configuration.repository_iri()
        except ConfigurationError as error:
            notes.append(f"The pages of `{model.name}` are not generated: {error}.")
        else:
            recorded[model] = configuration
    try:
        if importlib.util.find_spec("sysmlv2") is None:
            raise Absent("the sysml-toolkit bindings (`sysmlv2`) are not installed")
        library()
        with tempfile.TemporaryDirectory() as directory:
            checkout = clone(Path(directory), list(recorded.values()))
            for model, configuration in recorded.items():
                generate(model, configuration, checkout, MODEL_PAGES / model.name)
                generated.append(model.name)
    except Absent as absent:
        notes.append(f"The model pages are not generated in this build: {absent}.")
    index = MODEL_PAGES / "index.md"
    unpackaged = [name for name in generated if (MODEL_PAGES / name / UNPACKAGED).is_file()]
    index.write_text(model_index(generated, notes, unpackaged), encoding="utf-8", newline="\n")
    return notes


def main() -> int:
    """Write the generated pages, and return the exit status."""
    REFERENCE.write_text(configuration_reference(), encoding="utf-8", newline="\n")
    notes = build_model_pages()
    for note in notes:
        print(note, file=sys.stderr)
    return 1 if notes and os.environ.get(REQUIRE) else 0


if __name__ == "__main__":
    sys.exit(main())
