"""Write Markdown in which text from a model or a configuration is text and never markup.

A page is a list of :class:`Markup` lines, and :func:`page` refuses any other
string. A ``Markup`` is made only here: by :func:`text`, which writes a value
so that no Markdown parser reads markup in it, and by the functions that place
such text in a template the caller writes as a literal. A value is therefore
escaped once, wherever it is written, and a writer that interpolates a value
without :func:`text` fails when its page is assembled.

:func:`text` does not track what a parser would do with a value. It writes a
value on one line, and writes each character CommonMark or MyST can read as
markup as a numeric character reference, which neither reads as markup in any
position outside a code span or a code block. No value is written inside a code
span. :func:`fenced` writes a code block whose fence is longer than any run of
backticks in its content, so the content cannot close it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import quote

ACTIVE = "&<>`~|\\{}*[]#$"
"""The ASCII characters written as a numeric character reference wherever they stand.

Each opens or closes a construct in the middle of a line: an entity, an HTML
element or an autolink, a code span, a tilde fence or a strikethrough, a table
cell, a backslash escape, a MyST role or substitution, an emphasis, a link, a
heading's closing sequence, or dollar math. The other ASCII punctuation
characters are markup only at the start of a line or after one of these, and
:func:`text` writes the first character of a value as a reference when it is
punctuation.
"""

ORDERED_LIST_MARKER = re.compile(r"(\d{1,9})([.)])")
BACKTICKS = re.compile(r"`+")
LINKED_SCHEMES = ("http://", "https://")
DESTINATION_SAFE = ":/?#[]@!$&'()*+,;=%~-._"
"""The characters of an IRI a link destination holds as they are."""


class Markup(str):
    """Markdown that is written to a page as it is."""

    __slots__ = ()


BLANK = Markup("")
"""An empty line."""


def reference(character: str) -> str:
    """Return the numeric character reference of ``character``."""
    return f"&#{ord(character)};"


def text(value: object) -> Markup:
    """Return ``value`` as Markdown that every position of a page reads as that text.

    Each run of whitespace, line breaks among it, is written as one space, and
    none is written at either end. Each character of :data:`ACTIVE` is
    written as a numeric character reference. So is an underscore unless a
    letter or a digit stands on each side of it, the first character when it
    is ASCII punctuation, and the ``.`` or ``)`` that follows leading digits.
    """
    plain = " ".join(str(value).split())
    written = []
    for index, character in enumerate(plain):
        if character in ACTIVE:
            written.append(reference(character))
        elif character == "_" and not (
            plain[index - 1 : index].isalnum() and plain[index + 1 : index + 2].isalnum()
        ):
            written.append(reference(character))
        elif index == 0 and character.isascii() and not character.isalnum():
            written.append(reference(character))
        else:
            written.append(character)
    marker = ORDERED_LIST_MARKER.match(plain)
    if marker is not None:
        written[marker.end(1)] = reference(marker[2])
    return Markup("".join(written))


def markup(template: str, *values: object) -> Markup:
    """Return ``template`` with each ``{}`` replaced by a value, each as :func:`text`
    writes it unless it is :class:`Markup` already.

    Args:
        template: Markdown the caller writes as a string literal, never text
            from a model or a configuration. A brace it holds is written
            ``{{`` or ``}}``.
        values: One value per ``{}``.
    """
    return Markup(
        template.format(*(value if isinstance(value, Markup) else text(value) for value in values))
    )


def joined(separator: str, parts: Iterable[object]) -> Markup:
    """Return ``parts``, each as :func:`markup` writes a value, with ``separator`` between
    them; the separator is Markdown the caller writes as a string literal.
    """
    return Markup(
        separator.join(part if isinstance(part, Markup) else text(part) for part in parts)
    )


def hash_code(value: str) -> Markup:
    """Return a git object id as a code span, or as :func:`text` when ``value`` is not
    hexadecimal digits.
    """
    if re.fullmatch(r"[0-9a-f]+", value):
        return Markup(f"`{value}`")
    return text(value)


def link(label: object, destination: str) -> Markup:
    """Return a link whose text is ``label`` as :func:`markup` writes a value.

    The destination is written between ``<`` and ``>`` with every character
    outside those of an IRI percent-encoded and each ``&`` as ``&amp;``, so it
    holds no ``<``, ``>``, backslash, whitespace, or character reference of
    its own. A destination that is not an ``http`` or ``https`` IRI is not
    linked, and the label is written alone.
    """
    written = markup("{}", label)
    if not destination.startswith(LINKED_SCHEMES):
        return written
    encoded = quote(destination, safe=DESTINATION_SAFE).replace("&", "&amp;")
    return Markup(f"[{written}](<{encoded}>)")


def page_link(label: object, path: str) -> Markup:
    """Return a link to another page, whose text is ``label`` as :func:`markup` writes a
    value.

    Args:
        label: The link's text.
        path: The page's ``/``-separated path relative to the linking page, which
            the caller makes of file names it writes. Every character outside
            letters, digits, and ``/_.-`` is percent-encoded.
    """
    return Markup(f"[{markup('{}', label)}](<{quote(path, safe='/')}>)")


def cell(values: Iterable[object]) -> Markup:
    """Return values as one table cell, one value per line, each as :func:`markup` writes
    a value, or ``none`` when there is none.
    """
    return joined("<br>", values) or Markup("none")


def table_row(cells: Iterable[object]) -> Markup:
    """Return one table row whose cells are each as :func:`markup` writes a value; an
    empty cell is written with no text.
    """
    written = [cell if isinstance(cell, Markup) else text(cell) for cell in cells]
    return Markup("|" + "".join(f" {cell} |" if cell else " |" for cell in written))


def table(headings: Iterable[object]) -> list[Markup]:
    """Return the heading and delimiter lines of a table."""
    headings = list(headings)
    return [table_row(headings), Markup("|---" * len(headings) + "|")]


def fenced(language: str, content: str) -> list[Markup]:
    """Return the lines of a code block that holds ``content`` unchanged.

    The fence is longer than every run of backticks in ``content``, so no line
    of the content closes the block.

    Args:
        language: The block's info string, which the caller writes as a string literal.
        content: The block's text.
    """
    longest = max((len(run) for run in BACKTICKS.findall(content)), default=0)
    fence = "`" * max(3, longest + 1)
    return [
        Markup(f"{fence}{language}"),
        *(Markup(line) for line in content.split("\n")),
        Markup(fence),
    ]


def trusted(markdown: str) -> Markup:
    """Return Markdown that this package's source holds, such as a description of
    ``weft.configuration.SCHEMA``, as it is. It is never given text from a model, a
    configuration file, or git.
    """
    return Markup(markdown)


def page(lines: Iterable[str]) -> str:
    """Return a page of ``lines``.

    Raises:
        TypeError: A line is not :class:`Markup`, so text reached the page without
            :func:`text`.
    """
    lines = list(lines)
    for line in lines:
        if not isinstance(line, Markup):
            raise TypeError(f"a page line is not Markup: {line!r}")
    return "\n".join(lines)
