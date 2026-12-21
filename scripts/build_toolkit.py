"""Build the sysml-toolkit Python bindings Weft runs against.

Clones sysml-toolkit at the commit in ``toolkit/pins.toml``, checks that its
standard-library submodule resolves to the pinned commit, applies the patch
series in ``toolkit/patches/`` in name order (decision 0011), and builds an
abi3 wheel with maturin into ``build/toolkit/wheelhouse``. maturin runs in the
toolkit checkout, so rustup selects the toolchain the checkout's
``rust-toolchain.toml`` names.

The wheel is a modified build of an Apache-2.0 work (decision 0011), so the
script then places in it the toolkit's license, a notice that names the pinned
commit and each patch with the files it changes, the license files of every
crate the wheel's SBOM lists, and the Rust standard library's copyright notices
where the toolchain carries them, and prepends a modification notice to the
wheel's description. It refuses a crate whose declared license is not in
``PERMITTED_LICENSES`` (AGENTS.md rule 13), and a crate with a license file
that neither consists of permitted texts and recorded notices nor is recorded
by its SHA-256 in ``toolkit/licenses.toml``.

Usage::

    python scripts/build_toolkit.py [--install] [--out DIR] [--local-version LABEL]
                                    [--manylinux VERSION]
    python scripts/build_toolkit.py --library DIR

``--local-version`` gives the wheel's version the local version label
``LABEL``, so ``--local-version weft.4`` turns ``0.13.0`` into
``0.13.0+weft.4``. Without it the wheel keeps the toolkit's version.

``--manylinux VERSION`` links the extension with zig against glibc
``VERSION`` and tags the wheel ``manylinux_VERSION``, so ``--manylinux 2_28``
gives a wheel that installs on glibc 2.28 or later. It requires the Python
package ``ziglang`` in the environment that runs maturin, and it is refused
on a system other than Linux. Without it the wheel is tagged for the oldest
manylinux policy that covers the glibc symbol versions the extension refers
to on the machine that builds it.

``--install`` installs the wheel into the running interpreter's environment,
with ``python -m pip`` when that environment has pip and with ``uv pip`` when
it does not and ``uv`` is on the path. Requires git, rustup or a Rust toolchain at
the version the toolkit's ``rust-toolchain.toml`` names, and a maturin that
writes an SBOM into the wheel.

``--library`` builds nothing: it checks out only the ``sysml.library``
directory of SysML-v2-Release at the pinned library commit into ``DIR`` and
prints the library's path. Requires git.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import json
import re
import shlex
import shutil
import string
import subprocess
import sys
import tomllib
import unicodedata
import warnings
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REPOSITORY = "https://github.com/Open-MBEE/sysml-toolkit"
LIBRARY_SUBMODULE = "spec-refs/SysML-v2-Release"
LIBRARY_REPOSITORY = "https://github.com/Systems-Modeling/SysML-v2-Release"
LIBRARY_DIRECTORY = "sysml.library"


ALLOWED_PUNCTUATION = frozenset(
    string.punctuation + "\u00a9\u2010\u2011\u2012\u2013\u2014\u2018\u2019\u201c\u201d"
)
COPYRIGHT_LINE = re.compile(r"copyright\b|\(c\)\s*\d|\u00a9|all rights reserved", re.IGNORECASE)
LINE_PREFIX = re.compile(r"^[^\w(]+")
LINE_END_HYPHEN = re.compile(r"(?<=[^\W_])[-\u2010-\u2013]+[ \t]*\n\s*(?=[^\W_])")
WORD_HYPHEN = re.compile(r"(?<=[^\W_])[-\u2010-\u2013](?=[^\W_])")
EQUIVALENT_WORDS = {
    "licence": "license",
    "licences": "licenses",
    "licenced": "licensed",
    "https": "http",
}
FIELD = re.compile(r"<<(.+?)>>")
LIST_LABEL = re.compile(r"^(\s*)(\([0-9a-z]+\)|[0-9]+\.)(?=\s)", re.MULTILINE | re.IGNORECASE)
LABEL_MARK = re.compile(r" listlabel([0-9a-z]+)mark")
RECORDING_GUIDE = "CONTRIBUTING.md, section Recording a license file the build refuses"


def disallowed(text: str) -> list[str]:
    """Return each character of ``text``, once and in order, that a license comparison refuses.

    A comparison reads letters, digits, whitespace, and ``ALLOWED_PUNCTUATION``,
    and a byte order mark at the start of ``text``; any other character refuses
    the file.
    """
    found = dict.fromkeys(
        character
        for character in text.removeprefix("\ufeff")
        if not (character.isalnum() or character.isspace() or character in ALLOWED_PUNCTUATION)
    )
    return list(found)


def letterless(text: str) -> bool:
    """Return whether ``text`` holds no letter and no digit."""
    return not any(character.isalnum() for character in text)


def drawn_in_punctuation(text: str) -> list[str]:
    """Return each part of ``text``, once and in order, that could draw text without letters.

    A part is a line that holds no letter or digit and is neither blank nor one
    run of one repeated character, or two adjacent whitespace-separated tokens
    that hold no letter or digit. When every non-blank line begins with the same
    token without a letter or digit, that token is left out of each line first.
    """
    lines = text.removeprefix("\ufeff").splitlines()
    firsts = {line.split()[0] for line in lines if line.split()}
    if len(firsts) == 1 and letterless(prefix := firsts.pop()):
        lines = [line.replace(prefix, "", 1) for line in lines]
    found = [
        line.strip()
        for line in lines
        if line.strip() and letterless(line) and len(set(line.strip())) > 1
    ]
    tokens = "\n".join(lines).split()
    found += [
        f"{first} {second}"
        for first, second in zip(tokens, tokens[1:], strict=False)
        if letterless(first) and letterless(second)
    ]
    return list(dict.fromkeys(found))


def plain_words(text: str) -> str:
    """Return ``text`` as lower-case words separated by single spaces.

    A word is a run of letters and digits, so a list label such as ``1.`` or
    ``(a)`` is the word ``1`` or ``a``. Whitespace, punctuation, and a hyphen
    inside a word or at a line break do not count, and each spelling in
    ``EQUIVALENT_WORDS`` reads as its value.
    """
    lines = [LINE_PREFIX.sub("", line) for line in text.lower().splitlines()]
    joined = WORD_HYPHEN.sub("", LINE_END_HYPHEN.sub("", "\n".join(lines)))
    return " ".join(EQUIVALENT_WORDS.get(word, word) for word in re.findall(r"[^\W_]+", joined))


def notice_forms(line: str) -> set[str]:
    """Return the ``plain_words`` of ``line``, and of ``line`` with each ``\u00a9`` as ``(c)``."""
    return {plain_words(line), plain_words(line.replace("\u00a9", "(c)"))}


LICENSE_RECORD = tomllib.loads((ROOT / "toolkit" / "licenses.toml").read_text(encoding="utf-8"))
NOTICES = frozenset().union(*(notice_forms(notice["text"]) for notice in LICENSE_RECORD["notice"]))
"""The ``notice_forms`` of each copyright or rights notice ``toolkit/licenses.toml`` records."""


def recorded_notice(line: str) -> bool:
    """Return whether one of the ``notice_forms`` of ``line`` is in ``NOTICES``."""
    return not notice_forms(line).isdisjoint(NOTICES)


def words(text: str) -> str:
    """Return ``text`` as ``plain_words`` reads it, less each line ``recorded_notice`` accepts."""
    return plain_words("\n".join(line for line in text.splitlines() if not recorded_notice(line)))


def license_pattern(
    text: str,
    titles: Sequence[str] = (),
    optional: Sequence[str] = (),
    optional_tail: str | None = None,
    fields: Sequence[dict[str, Any]] = (),
    open_fields: bool = False,
) -> re.Pattern[str]:
    """Return the pattern that matches ``text`` as words, each word preceded by a space.

    A match may begin with one of ``titles`` and may omit each passage of
    ``optional`` and everything from ``optional_tail`` on. In the ``passage`` of
    each field, the words between ``<<`` and ``>>`` may be replaced by the words of
    one of the field's recorded ``values``, or by any words when ``open_fields`` is
    true, which the match holds in the group ``field<n>`` for the ``n``-th field.
    A list label at the start of a line of ``text``, such as ``1.`` or ``(a)``,
    may be omitted.

    Raises:
        ValueError: A title, passage, or tail does not occur in ``text`` where it
            must, or occurs more than once.
    """
    body = " " + words(
        LIST_LABEL.sub(lambda label: f"{label[1]}listlabel{label[2].strip('(.)')}mark", text)
    )
    for title in sorted(titles, key=len, reverse=True):
        if body.startswith(" " + words(title) + " "):
            body = body[len(words(title)) + 1 :]
            break

    def place(passage: str, replacement: str, pattern: str) -> str:
        if pattern.count(passage) != 1:
            raise ValueError(f"{passage.strip()!r} does not occur exactly once in the text")
        return pattern.replace(passage, replacement)

    pattern = body
    for number, field in enumerate(fields):
        before, original, after = FIELD.split(field["passage"])
        passage = " " + words(" ".join((before, original, after)))
        choices = (
            f"(?P<field{number}>[^ ]+(?: [^ ]+)*?)"
            if open_fields
            else "|".join(
                sorted({plain_words(value) for value in [original, *field.get("values", [])]})
            )
        )
        replacement = f" {words(before)} (?:{choices}) {words(after)}"
        pattern = place(passage, replacement.replace("  ", " "), pattern)
    for passage in optional:
        pattern = place(" " + words(passage), f"(?: {words(passage)})?", pattern)
    if optional_tail is not None:
        head, tail_start, tail = pattern.partition(" " + words(optional_tail))
        if not tail_start or tail_start in tail:
            raise ValueError(f"{optional_tail!r} does not occur exactly once in the text")
        pattern = f"{head}(?:{tail_start}{tail})?"
    title_words = "|".join(words(title) for title in sorted(titles, key=len, reverse=True))
    pattern = LABEL_MARK.sub(r"(?: \1)?", pattern)
    return re.compile((f"(?: (?:{title_words}))?" if titles else "") + pattern)


LICENSE_PATTERNS = {
    name: license_pattern(
        (ROOT / "toolkit" / text["file"]).read_text(encoding="utf-8"),
        text.get("titles", ()),
        text.get("optional", ()),
        text.get("optional-tail"),
        text.get("fields", ()),
    )
    for name, text in LICENSE_RECORD["text"].items()
}
"""Each license text in ``toolkit/licenses.toml`` as the pattern its comparison uses."""
OPEN_FIELD_PATTERNS = {
    name: license_pattern(
        (ROOT / "toolkit" / text["file"]).read_text(encoding="utf-8"),
        text.get("titles", ()),
        text.get("optional", ()),
        text.get("optional-tail"),
        text["fields"],
        open_fields=True,
    )
    for name, text in LICENSE_RECORD["text"].items()
    if "fields" in text
}
"""Each license text with fields as ``license_pattern`` makes it with ``open_fields``."""
EXCEPTION_TO = {
    name: text["exception-to"]
    for name, text in LICENSE_RECORD["text"].items()
    if "exception-to" in text
}
REVIEWED_FILES = {
    reviewed["sha256"]: frozenset(reviewed["carries"]) for reviewed in LICENSE_RECORD["reviewed"]
}
PERMITTED_LICENSES = frozenset(
    f"{EXCEPTION_TO[name]} WITH {name}" if name in EXCEPTION_TO else name
    for name in LICENSE_PATTERNS
)
LICENSE_FILE = re.compile(r"(licen[sc]e|copying|notice|unlicense|copyright)", re.IGNORECASE)
# r-efi is compiled only for UEFI targets, and its package holds no license file.
WITHOUT_LICENSE_FILE = frozenset({"r-efi"})
LICENSE_TERM = re.compile(r"\(|\)|\bAND\b|\bOR\b|[^\s()]+(?: WITH [^\s()]+)?")
LOCAL_VERSION_LABEL = re.compile(r"[A-Za-z0-9]+(\.[A-Za-z0-9]+)*")
MANYLINUX_VERSION = re.compile(r"[0-9]+_[0-9]+")
ON_LINUX = sys.platform.startswith("linux")
ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)
STANDARD_LIBRARY_NOTICES = "COPYRIGHT-library.html"


def run(*args: str | Path, cwd: Path | None = None) -> str:
    """Run a command and return its standard output.

    Raises:
        SystemExit: The command exited with a non-zero status. The message names
            the command and carries its standard error.
    """
    command = [str(a) for a in args]
    result = subprocess.run(command, cwd=cwd, check=False, capture_output=True, text=True)
    if result.returncode:
        sys.exit(
            f"{shlex.join(command)} exited with status {result.returncode}:\n"
            f"{result.stderr.strip()}"
        )
    return result.stdout.strip()


def checkout(source: Path, commit: str, library: str) -> None:
    """Fetch the pinned toolkit commit and its pinned standard library into ``source``."""
    if not (source / ".git").is_dir():
        source.mkdir(parents=True, exist_ok=True)
        run("git", "init", "-q", cwd=source)
        run("git", "remote", "add", "origin", REPOSITORY, cwd=source)
    run("git", "fetch", "-q", "--depth", "1", "origin", commit, cwd=source)
    run("git", "checkout", "-q", "--force", "FETCH_HEAD", cwd=source)
    run("git", "clean", "-q", "-fdx", "-e", "target", cwd=source)
    run("git", "submodule", "update", "-q", "--init", "--depth", "1", LIBRARY_SUBMODULE, cwd=source)
    actual = run("git", "-C", LIBRARY_SUBMODULE, "rev-parse", "HEAD", cwd=source)
    if actual != library:
        sys.exit(f"{LIBRARY_SUBMODULE} is at {actual}; toolkit/pins.toml pins {library}")


def fetch_library(destination: Path, library: str) -> Path:
    """Check out the pinned standard library into ``destination`` and return its directory."""
    if not (destination / ".git").is_dir():
        destination.mkdir(parents=True, exist_ok=True)
        run("git", "init", "-q", cwd=destination)
        run("git", "remote", "add", "origin", LIBRARY_REPOSITORY, cwd=destination)
        run("git", "sparse-checkout", "set", LIBRARY_DIRECTORY, cwd=destination)
    run(
        "git",
        "fetch",
        "-q",
        "--depth",
        "1",
        "--filter=blob:none",
        "origin",
        library,
        cwd=destination,
    )
    run("git", "checkout", "-q", "--force", "FETCH_HEAD", cwd=destination)
    return destination / LIBRARY_DIRECTORY


def apply_patches(source: Path) -> list[Path]:
    """Apply every patch in ``toolkit/patches`` in name order and return them."""
    patches = sorted((ROOT / "toolkit" / "patches").glob("*.patch"))
    for patch in patches:
        run("git", "apply", "--index", patch, cwd=source)
    return patches


def permitted(expression: str, licenses: frozenset[str] = PERMITTED_LICENSES) -> bool:
    """Return whether an SPDX license expression is satisfied by ``licenses`` alone."""
    words = {"(": "(", ")": ")", "AND": "and", "OR": "or"}
    terms = [words.get(term, str(term in licenses)) for term in LICENSE_TERM.findall(expression)]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return bool(terms) and bool(eval(" ".join(terms), {"__builtins__": {}}))
    except (SyntaxError, TypeError):
        return False


def license_texts(
    text: str, patterns: dict[str, re.Pattern[str]] = LICENSE_PATTERNS
) -> list[str] | None:
    """Return the names of the license texts ``text`` consists of, in order.

    Returns:
        The names, from ``patterns``, of texts that together make up all of
        ``text`` as ``words`` reads it, or ``None`` when ``text`` holds anything
        else, including a character ``disallowed`` names or a part
        ``drawn_in_punctuation`` names.
    """
    if disallowed(text) or drawn_in_punctuation(text):
        return None
    read = "".join(f" {word}" for word in words(text).split())

    def parse(start: int) -> list[str] | None:
        if start == len(read):
            return []
        for name, pattern in patterns.items():
            match = pattern.match(read, start)
            end = match.end() if match else start
            if end > start and (end == len(read) or read[end] == " "):
                rest = parse(end)
                if rest is not None:
                    return [name, *rest]
        return None

    return parse(0)


def carried(paths: list[Path]) -> frozenset[str]:
    """Return each permitted license whose text one of the files at ``paths`` holds.

    A file holds the texts ``license_texts`` finds in it, or the licenses
    ``toolkit/licenses.toml`` records for a reviewed file with its SHA-256. An
    exception's text counts only directly after the text of the license it is an
    exception to, in the same file, and then that file holds both the license and
    the license with the exception.
    """
    held: set[str] = set()
    for path in paths:
        content = path.read_bytes()
        reviewed = REVIEWED_FILES.get(hashlib.sha256(content).hexdigest())
        if reviewed is not None:
            held |= reviewed
            continue
        names = license_texts(content.decode("utf-8", "replace")) or []
        for previous, name in zip([None, *names], names, strict=False):
            if name not in EXCEPTION_TO:
                held.add(name)
            elif previous == EXCEPTION_TO[name]:
                held.add(f"{previous} WITH {name}")
    return frozenset(held)


def unrecorded_fields(text: str) -> list[str]:
    """Return each field of a license text that ``text`` fills with words no record holds.

    Each entry names the license, the field's wording, and the words ``text``
    holds in its place. The list is empty unless ``text`` consists of license
    texts once any field may hold any words.
    """
    if not license_texts(text, {**LICENSE_PATTERNS, **OPEN_FIELD_PATTERNS}):
        return []
    read = " " + words(text)
    found = []
    for name, pattern in OPEN_FIELD_PATTERNS.items():
        for match in pattern.finditer(read):
            for number, field in enumerate(LICENSE_RECORD["text"][name]["fields"]):
                value = match.group(f"field{number}")
                _, original, _ = FIELD.split(field["passage"])
                if value not in {plain_words(v) for v in [original, *field.get("values", [])]}:
                    found.append(f"{name} field {original!r} reads {value!r}")
    return found


def unaccepted(path: Path) -> str | None:
    """Return why the license file at ``path`` is refused, or ``None`` when it is accepted.

    A license file is accepted when ``toolkit/licenses.toml`` records its SHA-256 as
    read, or when it consists of one or more permitted license texts and recorded
    notices alone. The reason names the file's SHA-256, each refused character, each part
    ``drawn_in_punctuation`` names, each line that looks like a copyright or rights notice
    and is not recorded, each field ``unrecorded_fields`` names, and the file's full text.
    """
    content = path.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    text = content.decode("utf-8", "replace")
    if digest in REVIEWED_FILES or license_texts(text):
        return None
    lines = [f"  SHA-256: {digest}"]
    lines += [
        f"  refused character: U+{ord(character):04X} {unicodedata.name(character, '')}"
        for character in disallowed(text)
    ]
    lines += [f"  text without letters or digits: {part!r}" for part in drawn_in_punctuation(text)]
    lines += [
        f"  unrecorded notice: {line.strip()!r}"
        for line in text.splitlines()
        if COPYRIGHT_LINE.search(LINE_PREFIX.sub("", line)[:40])
        and not recorded_notice(line)
        and not any(plain_words(line) in pattern.pattern for pattern in LICENSE_PATTERNS.values())
    ]
    lines += [
        f"  unrecorded holder field: {field}, which toolkit/licenses.toml does not record"
        for field in unrecorded_fields(text)
    ]
    if len(lines) == 1:
        lines.append(
            "  the file holds no license text"
            if license_texts(text) == []
            else "  the text is no permitted license text and no recorded notice"
        )
    lines.append(f"  to record what a person has read: {RECORDING_GUIDE}")
    return "\n".join([*lines, "  --- full text ---", text.rstrip("\n"), "  --- end ---"])


def crate_directories(source: Path) -> dict[tuple[str, str], Path | None]:
    """Return each package cargo resolves for the toolkit workspace, by name and version.

    The value is the package's directory, or ``None`` for a member of the workspace.
    """
    metadata = json.loads(run("cargo", "metadata", "--format-version", "1", "--locked", cwd=source))
    return {
        (package["name"], package["version"]): (
            Path(package["manifest_path"]).parent if package["source"] else None
        )
        for package in metadata["packages"]
    }


def modification_notice(toolkit: str, patches: list[Path]) -> str:
    """Return the notice that states which commit the wheel was built from and what was changed."""
    if not patches:
        return (
            "This wheel is a build of sysml-toolkit, whose license is in the file LICENSE beside\n"
            "this one.\n"
            "\n"
            f"Source: {REPOSITORY} at commit {toolkit}.\n"
            "\n"
            "Weft (https://github.com/zwelz3/weft) built that source without changing it.\n"
            "\n"
            "No patch was applied.\n"
        )
    lines = [
        "This wheel is a modified build of sysml-toolkit, whose license is in the file LICENSE",
        "beside this one.",
        "",
        f"Source: {REPOSITORY} at commit {toolkit}.",
        "",
        "Weft (https://github.com/zwelz3/weft) changed that source before the build by",
        "applying the patches of its directory toolkit/patches, listed below in the order",
        "they were applied. Each patch changed the files listed under it. No other file of",
        "the source was changed.",
    ]
    for patch in patches:
        content = patch.read_bytes()
        changed = sorted(
            set(re.findall(r"^diff --git a/(\S+) b/", content.decode("utf-8"), re.MULTILINE))
        )
        lines += ["", f"{patch.name} (SHA-256 {hashlib.sha256(content).hexdigest()})"]
        lines += [f"    {path}" for path in changed]
    return "\n".join(lines) + "\n"


def third_party_notices(
    components: list[dict], crates: dict[tuple[str, str], Path | None]
) -> tuple[str, dict[str, bytes]]:
    """Return the index of the wheel's crates and their license files by path under ``licenses``.

    Prints one summary line of the comparison: the SBOM components, the crates
    with license files, the license files, and each file accepted by its
    recorded SHA-256.

    Raises:
        SystemExit: A crate's declared license is not permitted, cargo does not
            know the crate, its package holds no license file, one of its license
            files is refused (``unaccepted``), or its license files hold no
            permitted license that satisfies the declaration. The message names
            every such crate of ``components``, not only the first.
    """
    index = [
        "The crates listed below are those the wheel's SBOM names. The extension module in",
        "this wheel is compiled from some of them, and the SBOM also names crates used only",
        "while building and crates compiled only for other targets. Each line gives a crate,",
        "its version, and the license its package declares. The license files of each crate",
        "that is not part of sysml-toolkit are in the directory third-party, under the crate's",
        "name and version.",
        "",
    ]
    files: dict[str, bytes] = {}
    refused: list[str] = []
    for component in sorted(components, key=lambda c: (c["name"], c["version"])):
        name, version = component["name"], component["version"]
        entries = [
            entry.get("expression") or entry.get("license", {}).get("id", "")
            for entry in component.get("licenses", [])
        ]
        declared = (
            " AND ".join(f"({entry})" for entry in entries)
            if len(entries) > 1
            else "".join(entries)
        )
        if not all(permitted(entry) for entry in entries) or not permitted(declared):
            refused.append(
                f"{name} {version} declares the license {declared!r}, which is not permitted"
            )
            continue
        if (name, version) not in crates:
            refused.append(
                f"the wheel's SBOM lists {name} {version}, which cargo metadata does not"
            )
            continue
        directory = crates[name, version]
        if directory is None:
            index.append(f"{name} {version}: {declared} (sysml-toolkit, see LICENSE)")
            continue
        found = sorted(
            path for path in directory.iterdir() if path.is_file() and LICENSE_FILE.match(path.name)
        )
        if name not in WITHOUT_LICENSE_FILE:
            if not found:
                refused.append(f"{name} {version} has no license file in {directory}")
            for path in found:
                reason = unaccepted(path)
                if reason is not None:
                    refused.append(
                        f"{name} {version} has the license file {path}, which holds text that is "
                        f"neither a permitted license text nor recorded in toolkit/licenses.toml:\n"
                        f"{reason}"
                    )
            if found and not permitted(declared, carried(found)):
                refused.append(
                    f"{name} {version} declares the license {declared!r}, and the license files "
                    f"in {directory} hold the text of no permitted license that satisfies it"
                )
        index.append(f"{name} {version}: {declared}" + ("" if found else " (no license file)"))
        for path in found:
            files[f"third-party/{name}-{version}/{path.name}"] = path.read_bytes()
    if refused:
        sys.exit("\n\n".join(refused))
    reviewed = sorted(
        path
        for path, content in files.items()
        if hashlib.sha256(content).hexdigest() in REVIEWED_FILES
    )
    print(
        f"license check: {len(components)} SBOM components, "
        f"{len({path.split('/')[1] for path in files})} crates with license files, "
        f"{len(files)} license files, {len(reviewed)} accepted by recorded SHA-256"
        + "".join(f"\n  reviewed: {path}" for path in reviewed)
    )
    return "\n".join(index) + "\n", files


def standard_library_notices(source: Path) -> tuple[str, dict[str, bytes]]:
    """Return the index line for the Rust standard library and its notices by path.

    The notices are the file the toolchain that builds ``source`` carries under
    ``share/doc/rust``, and the mapping is empty when the toolchain carries none.
    """
    sysroot = Path(run("rustc", "--print", "sysroot", cwd=source))
    notices = sysroot / "share" / "doc" / "rust" / STANDARD_LIBRARY_NOTICES
    line = "\nThe extension module also links the Rust standard library (MIT OR Apache-2.0). "
    if not notices.is_file():
        return line + f"The toolchain that built it carries no {STANDARD_LIBRARY_NOTICES}.\n", {}
    path = f"rust-standard-library/{STANDARD_LIBRARY_NOTICES}"
    return line + f"Its copyright notices are in {path}.\n", {path: notices.read_bytes()}


def record_line(name: str, content: bytes) -> str:
    """Return the line of a wheel's ``RECORD`` for a file with this content."""
    digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=").decode()
    return f"{name},sha256={digest},{len(content)}"


def member(name: str) -> zipfile.ZipInfo:
    """Return the archive entry of a file this script adds to a wheel."""
    info = zipfile.ZipInfo(name, ZIP_EPOCH)
    info.external_attr = 0o644 << 16
    return info


def renamed(info: zipfile.ZipInfo, name: str) -> zipfile.ZipInfo:
    """Return ``info`` with its file name set to ``name``."""
    info.filename = name
    return info


MODIFIED_DESCRIPTION = (
    "Modified by Weft (https://github.com/zwelz3/weft): this is a modified build of "
    "sysml-toolkit, and licenses/MODIFICATIONS.txt in this wheel's dist-info directory "
    "lists the changed files.\n\n"
)


def metadata(content: bytes, version: str, license_files: list[str], modified: bool) -> bytes:
    """Return a wheel's ``METADATA`` with this version and a ``License-File`` field per file.

    With ``modified``, the description begins with ``MODIFIED_DESCRIPTION``.
    """
    head, _, body = content.decode("utf-8").partition("\n\n")
    head = re.sub(r"^Version: .*$", f"Version: {version}", head, flags=re.MULTILINE)
    head += "".join(f"\nLicense-File: {name}" for name in license_files)
    return (head + "\n\n" + (MODIFIED_DESCRIPTION if modified else "") + body).encode("utf-8")


def add_notices(
    wheel: Path,
    source: Path,
    toolkit: str,
    patches: list[Path],
    local_version: str | None = None,
) -> Path:
    """Rewrite ``wheel`` with the license, modification notice, and third-party notices.

    The files go under ``licenses`` in the wheel's ``dist-info`` directory, and the
    wheel's metadata names each. With ``local_version`` the wheel's version takes
    that local version label, in its metadata and in its file name.

    Returns:
        The rewritten wheel's path, which differs from ``wheel`` only with a label.

    Raises:
        SystemExit: The wheel holds no CycloneDX SBOM, or ``third_party_notices``
            refuses one of its components.
    """
    distribution, version, tags = wheel.name.split("-", 2)
    labelled = f"{version}+{local_version}" if local_version else version
    old, new = f"{distribution}-{version}.dist-info/", f"{distribution}-{labelled}.dist-info/"
    with zipfile.ZipFile(wheel) as archive:
        members = [
            (info.filename, info, archive.read(info))
            for info in archive.infolist()
            if not info.is_dir()
        ]
    boms = [content for name, _, content in members if name.endswith(".cyclonedx.json")]
    if not boms:
        sys.exit(f"{wheel.name} holds no CycloneDX SBOM; build it with a maturin that writes one")
    components = [component for bom in boms for component in json.loads(bom)["components"]]
    index, licenses = third_party_notices(components, crate_directories(source))
    standard_library, notices = standard_library_notices(source)
    licenses |= notices | {
        "LICENSE": (source / "LICENSE").read_bytes(),
        "MODIFICATIONS.txt": modification_notice(toolkit, patches).encode("utf-8"),
        "THIRD-PARTY.txt": (index + standard_library).encode("utf-8"),
    }
    written = [
        (
            renamed(info, name.replace(old, new, 1)) if name.startswith(old) else info,
            metadata(content, labelled, sorted(licenses), bool(patches))
            if name == f"{old}METADATA"
            else content,
        )
        for name, info, content in members
        if name != f"{old}RECORD"
    ]
    written += [(member(f"{new}licenses/{name}"), licenses[name]) for name in sorted(licenses)]
    record = [record_line(info.filename, content) for info, content in written]
    record.append(f"{new}RECORD,,")
    written.append((member(f"{new}RECORD"), ("\n".join(record) + "\n").encode("utf-8")))
    rewritten = wheel.with_name(f"{distribution}-{labelled}-{tags}")
    wheel.unlink()
    with zipfile.ZipFile(rewritten, "w", zipfile.ZIP_DEFLATED) as archive:
        for info, content in written:
            archive.writestr(info, content, zipfile.ZIP_DEFLATED)
    return rewritten


def local_version_label(label: str) -> str:
    """Return ``label`` when it is a PEP 440 local version label.

    Raises:
        argparse.ArgumentTypeError: It is not one.
    """
    if not LOCAL_VERSION_LABEL.fullmatch(label):
        raise argparse.ArgumentTypeError(f"{label!r} is not a local version label")
    return label


def manylinux_version(version: str) -> str:
    """Return ``version`` when it is a glibc version written as in a manylinux tag, ``2_28``.

    Raises:
        argparse.ArgumentTypeError: It is not one.
    """
    if not MANYLINUX_VERSION.fullmatch(version):
        raise argparse.ArgumentTypeError(f"{version!r} is not a manylinux version such as 2_28")
    return version


def installer() -> list[str]:
    """Return the command prefix that installs a wheel into the running interpreter's environment.

    Raises:
        SystemExit: The environment has no pip and ``uv`` is not on the path.
    """
    if importlib.util.find_spec("pip") is not None:
        return [sys.executable, "-m", "pip", "install", "--force-reinstall"]
    uv = shutil.which("uv")
    if uv is not None:
        return [uv, "pip", "install", "--python", sys.executable, "--reinstall"]
    sys.exit(
        f"--install needs pip or uv: {sys.executable} has no pip module, and uv is not on the "
        "path. Install pip into the environment (python -m ensurepip) or install uv."
    )


def main(argv: list[str] | None = None) -> int:
    """Build, and optionally install, the patched bindings."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "toolkit" / "wheelhouse")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--library", type=Path, metavar="DIR")
    parser.add_argument("--local-version", type=local_version_label, metavar="LABEL")
    parser.add_argument("--manylinux", type=manylinux_version, metavar="VERSION")
    args = parser.parse_args(argv)
    if args.manylinux and not ON_LINUX:
        parser.error("--manylinux applies only to a build on Linux")

    pins = tomllib.loads((ROOT / "toolkit" / "pins.toml").read_text(encoding="utf-8"))
    if args.library:
        print(fetch_library(args.library, pins["library"]))
        return 0
    install = installer() if args.install else None
    source = ROOT / "build" / "toolkit" / "sysml-toolkit"
    checkout(source, pins["toolkit"], pins["library"])
    patches = apply_patches(source)
    print(f"sysml-toolkit {pins['toolkit'][:12]} with {len(patches)} patch(es)")

    manifest = source / "crates" / "sysmlv2-py" / "Cargo.toml"
    out = args.out.resolve()
    compatibility = (
        ["--zig", "--compatibility", f"manylinux_{args.manylinux}"] if args.manylinux else []
    )
    subprocess.run(
        [
            "maturin",
            "build",
            "--release",
            "--manifest-path",
            str(manifest),
            "--out",
            str(out),
            *compatibility,
        ],
        check=True,
        cwd=source,
    )
    built = max(out.glob("sysmlv2-*.whl"), key=lambda p: p.stat().st_mtime)
    wheel = add_notices(built, source, pins["toolkit"], patches, args.local_version)
    print(wheel)
    if install is not None:
        subprocess.run([*install, str(wheel)], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
