"""The Markdown writer every page and report is written with (docs/SPEC.md R8.4): a
value is written as text, by one function, and no writer reaches a page without it."""

import ast
import itertools
import random
from pathlib import Path

import pytest

from weft import documentation, markdown, reference, report
from weft.markdown import (
    BLANK,
    Markup,
    cell,
    fenced,
    hash_code,
    joined,
    link,
    markup,
    page,
    page_link,
    table,
    table_row,
    text,
)

WRITERS = (report, documentation)
ALPHABET = '\n\r`~<>{}|\\*_[]()#&-1.: a!$=+/"%'
CORE = "\n\r`~<{|\\a 1.-#"
HOSTILE = (
    "`\n<a>`",
    "`<a>\n`",
    "`\r<a>`",
    "~~~{raw} html",
    "~~~{eval-rst}",
    "```{raw} html",
    ":::{raw} html",
    "<script>alert(1)</script>",
    "\\<script>",
    "\\\\<script>",
    "a\\",
    "[x](javascript:alert(1))",
    "![i](https://example.org/i.png)",
    "<https://example.org>",
    "&lt;script&gt; &#60;b&#62;",
    "{raw}`<b>`",
    "{{ name }}",
    "$x$ and $$y$$",
    "# heading",
    "> quote",
    "- item",
    "+ item",
    "1. item",
    "12) item",
    "***",
    "---",
    "===",
    "[a]: https://example.org",
    "% comment",
    "(target)=",
    "+++",
    ":field: value",
    "a <b> c\u0085d\x0b<e>\x0cf\x1c<g>",
    "    indented <b>",
    "\t<b>",
    "__init__ and a_b_c and _x_",
    "**bold** and *emphasis* and ~~struck~~",
    "a | b | c",
    "| a |\n|---|\n| <b> |",
)


def values():
    """Return the texts the properties are asserted for."""
    generator = random.Random(84)
    found = [""]
    found += ["".join(pair) for size in (1, 2) for pair in itertools.product(ALPHABET, repeat=size)]
    found += ["".join(triple) for triple in itertools.product(CORE, repeat=3)]
    found += [
        "".join(generator.choice(ALPHABET) for _ in range(generator.randint(4, 14)))
        for _ in range(1500)
    ]
    return [*found, *HOSTILE]


def read(value):
    """Return the text a reader sees of ``value``: its runs of whitespace as one space."""
    return " ".join(value.split())


def contexts(value):
    """Return each kind of line a writer places ``value`` on, by a name, with the texts a
    reader is to see in it."""
    seen = read(value)
    return {
        "paragraph": (page([text(value), BLANK, markup("after")]), [seen, "after"]),
        "heading": (
            page([markup("# Of {}", value), BLANK, markup("after")]),
            [f"Of {seen}".strip(), "after"],
        ),
        "sentence": (
            page([markup("Commit {}. Sources: {}.", value, joined(", ", [value, value]))]),
            [f"Commit {seen}. Sources: {seen}, {seen}."],
        ),
        "link": (page([markup("- {}", link(value, "https://example.org/a b"))]), [seen]),
    }


BLOCKS = {
    "paragraph": ["paragraph_open", "paragraph_close", "paragraph_open", "paragraph_close"],
    "heading": ["heading_open", "heading_close", "paragraph_open", "paragraph_close"],
    "sentence": ["paragraph_open", "paragraph_close"],
    "link": [
        "bullet_list_open",
        "list_item_open",
        "paragraph_open",
        "paragraph_close",
        "list_item_close",
        "bullet_list_close",
    ],
}


def records(value):
    """Return the lines of a table of two records that hold ``value`` in a heading, in a
    cell alone, and as the first and the second value of a cell."""
    return [
        *table(["Name", "Values", value]),
        table_row([value, cell([value, "x"]), cell(["x", value])]),
        table_row(["last", cell([value]), BLANK]),
    ]


def inline_text(token, allowed=()):
    """Return the text of an inline token, after asserting that its children are text and
    the kinds ``allowed``, and that the one HTML among them is the writer's line break."""
    kinds = {child.type for child in token.children}
    assert kinds <= {"text", *allowed}, kinds
    assert all(child.content == "<br>" for child in token.children if child.type == "html_inline")
    return "".join(
        " / " if child.type == "html_inline" else child.content
        for child in token.children
        if child.type in ("text", "html_inline")
    )


def myst_doctree(written, extensions=()):
    """Return the docutils ``nodes`` module and the document MyST reads of ``written``
    with ``extensions`` enabled; the test is skipped where MyST is not installed."""
    nodes = pytest.importorskip("docutils.nodes")
    core = pytest.importorskip("docutils.core")
    parser = pytest.importorskip("myst_parser.parsers.docutils_").Parser()
    settings = {"myst_enable_extensions": list(extensions), "report_level": 5, "halt_level": 5}
    return nodes, core.publish_doctree(written, parser=parser, settings_overrides=settings)


@pytest.fixture(scope="module")
def commonmark():
    markdown_it = pytest.importorskip("markdown_it")
    return markdown_it.MarkdownIt("commonmark").enable("table")


def test_a_value_is_read_as_its_text_on_every_kind_of_line(commonmark):
    for value in values():
        for name, (written, expected) in contexts(value).items():
            assert len(written.splitlines()) == (1 if name in ("sentence", "link") else 3)
            tokens = commonmark.parse(written)
            blocks = [token.type for token in tokens if token.type != "inline"]
            if name == "paragraph" and not read(value):
                assert blocks == BLOCKS["sentence"]
            else:
                assert blocks == BLOCKS[name], (name, value, written)
            allowed = ("link_open", "link_close") if name == "link" else ()
            found = [inline_text(token, allowed) for token in tokens if token.type == "inline"]
            seen = expected if name == "link" else [line for line in expected if line]
            assert found == seen, (name, value, written)
            if name == "link":
                (opened,) = [child for child in tokens[3].children if child.type == "link_open"]
                assert opened.attrGet("href") == "https://example.org/a%20b"


def test_a_table_has_one_row_per_record_whatever_a_cell_holds(commonmark):
    for value in values():
        lines = records(value)
        assert all("\n" not in line and "\r" not in line for line in lines)
        tokens = commonmark.parse(page(lines))
        assert [token.type for token in tokens].count("tr_open") == 3, (value, lines)
        assert not any(token.type.startswith("html") for token in tokens)
        found = [inline_text(token, ("html_inline",)) for token in tokens if token.type == "inline"]
        seen = read(value)
        assert found == [
            "Name",
            "Values",
            seen,
            seen,
            f"{seen} / x",
            f"x / {seen}",
            "last",
            seen or "none",
            "",
        ], (value, lines)


@pytest.mark.parametrize(
    "extensions",
    [
        (),
        (
            "amsmath",
            "attrs_block",
            "attrs_inline",
            "colon_fence",
            "deflist",
            "dollarmath",
            "fieldlist",
            "html_admonition",
            "html_image",
            "strikethrough",
            "substitution",
            "tasklist",
        ),
    ],
    ids=["default", "extensions"],
)
def test_myst_reads_no_directive_no_role_and_no_html_in_a_value(extensions):
    found = values()
    paragraphs = [value for value in found if read(value)]
    lines = [markup("# Values"), BLANK]
    for value in paragraphs:
        lines += [text(value), BLANK]
    lines += table(["Name", "Values"])
    lines += [table_row([value, cell(["x", value])]) for value in found]
    nodes, doctree = myst_doctree(page([*lines, BLANK]), extensions)
    assert all(node.astext() == "<br>" for node in doctree.findall(nodes.raw))
    assert not list(doctree.findall(nodes.system_message))
    for kind in (
        nodes.literal,
        nodes.literal_block,
        nodes.emphasis,
        nodes.strong,
        nodes.reference,
        nodes.image,
        nodes.math,
        nodes.math_block,
        nodes.comment,
        nodes.target,
        nodes.substitution_reference,
        nodes.bullet_list,
        nodes.enumerated_list,
        nodes.definition_list,
        nodes.field_list,
        nodes.block_quote,
        nodes.transition,
    ):
        assert not list(doctree.findall(kind)), kind
    stated = [
        node.astext()
        for node in doctree.findall(nodes.paragraph)
        if not isinstance(node.parent, nodes.entry)
    ]
    assert stated == [read(value) for value in paragraphs]
    rows = list(doctree.findall(nodes.row))
    assert len(rows) == len(found) + 1
    for value, row in zip(found, rows[1:], strict=True):
        name, listed = (entry.astext() for entry in row.findall(nodes.entry))
        assert name == read(value), value
        assert listed == f"x<br>{read(value)}", value


@pytest.mark.parametrize(
    ("value", "written"),
    [
        ("Pump::controller", "Pump::controller"),
        ("tests/test_control.py::test_hold", "tests/test_control.py::test_hold"),
        ("CMP-2 (undecided)", "CMP-2 (undecided)"),
        ("a\nb\r\nc   d", "a b c d"),
        ("  padded  ", "padded"),
        ("<script>", "&#60;script&#62;"),
        ("`x` | y", "&#96;x&#96; &#124; y"),
        ("ends with \\", "ends with &#92;"),
        ("~~~{raw} html", "&#126;&#126;&#126;&#123;raw&#125; html"),
        ("- item", "&#45; item"),
        ("12. item", "12&#46; item"),
        ("3) item", "3&#41; item"),
        ("_x_ a_b", "&#95;x&#95; a_b"),
        ("a & b", "a &#38; b"),
        (7, "7"),
    ],
)
def test_text_writes_one_line_and_a_reference_for_each_markup_character(value, written):
    assert text(value) == written
    assert isinstance(text(value), Markup)


def test_a_value_that_is_markdown_already_is_not_written_twice():
    assert markup("{} and {}", text("<a>"), "<b>") == "&#60;a&#62; and &#60;b&#62;"
    assert joined(", ", [text("a|b"), "c|d"]) == "a&#124;b, c&#124;d"
    assert cell(["a|b", "c"]) == "a&#124;b<br>c"
    assert cell(["a\\", "b"]) == "a&#92;<br>b"
    assert cell([]) == "none"
    assert table_row(["a\nb", BLANK, 3]) == "| a b | | 3 |"


def test_a_code_span_holds_a_git_object_id_and_no_other_text():
    assert hash_code("0123abc") == "`0123abc`"
    assert hash_code("` <b>") == "&#96; &#60;b&#62;"
    assert hash_code("") == ""


def test_a_link_destination_holds_nothing_that_ends_it_and_only_http_is_linked():
    assert link("a]b", "https://example.org/k/%3Cb%3E?x=1&lt;=2 3>\\\n") == (
        "[a&#93;b](<https://example.org/k/%3Cb%3E?x=1&amp;lt;=2%203%3E%5C%0A>)"
    )
    assert link("x", "javascript:alert(1)") == "x"
    assert link("urn:a<b", "urn:a<b") == "urn:a&#60;b"
    assert page_link("A::B", "packages/A.B.md") == "[A::B](<packages/A.B.md>)"
    assert page_link("x", "a b>.md") == "[x](<a%20b%3E.md>)"


def test_a_fence_is_longer_than_every_run_of_backticks_in_its_content(commonmark):
    content = "a\n```\n<b>\n`````\n~~~\n</b>"
    lines = fenced("plantuml", content)
    assert lines[0] == "``````plantuml" and lines[-1] == "``````"
    assert fenced("plantuml", "@startuml")[0] == "```plantuml"
    token, *after = commonmark.parse(page([*lines, BLANK, markup("after")]))
    assert token.type == "fence" and token.content == f"{content}\n"
    assert [token.type for token in after] == ["paragraph_open", "inline", "paragraph_close"]


def test_a_page_refuses_a_line_no_writer_function_made():
    assert page([markup("# Title"), BLANK, text("<b>")]) == "# Title\n\n&#60;b&#62;"
    for line in ("# Title <b>", f"{text('a')} b", text("a") + "b", text("a").replace("a", "<")):
        with pytest.raises(TypeError, match="not Markup"):
            page([line])


def tree(module):
    return ast.parse(Path(module.__file__).read_text(encoding="utf-8"))


def calls(module, name):
    """Return the calls of the function ``name`` in ``module``'s source."""
    return [
        node
        for node in ast.walk(tree(module))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name
    ]


def imported(module):
    """Return the names ``module``'s source imports from another module."""
    return {
        alias.name
        for node in ast.walk(tree(module))
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }


def literal(node, module):
    """Whether ``node`` is a string literal, or the name of a constant of ``module`` that
    is a string no function made."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    return (
        isinstance(node, ast.Name)
        and node.id.isupper()
        and type(getattr(module, node.id, None)) is str
    )


@pytest.mark.parametrize("module", WRITERS, ids=lambda module: module.__name__)
def test_a_writer_makes_markdown_only_by_the_functions_that_escape_a_value(module):
    assert not calls(module, "Markup")
    assert not calls(module, "type")
    assert not any(
        alias.asname
        for node in ast.walk(tree(module))
        if isinstance(node, ast.ImportFrom) and node.module == "weft.markdown"
        for alias in node.names
    )
    assert "trusted" not in imported(module)
    assert "markdown" not in imported(module)
    assert not any(
        isinstance(node, ast.Attribute) and node.attr in ("trusted", "Markup")
        for node in ast.walk(tree(module))
    )
    assert not any(
        "markdown" in alias.name
        for node in ast.walk(tree(module))
        if isinstance(node, ast.Import)
        for alias in node.names
    )
    assert calls(module, "markup")
    for name in ("markup", "joined", "fenced"):
        for call in calls(module, name):
            assert literal(call.args[0], module), ast.unparse(call)


@pytest.mark.parametrize("module", WRITERS, ids=lambda module: module.__name__)
def test_every_function_that_returns_a_page_returns_what_page_assembled(module):
    renderers = [
        node
        for node in tree(module).body
        if isinstance(node, ast.FunctionDef)
        and (node.name.startswith("render_") or node.name.endswith("_page"))
    ]
    assert {node.name for node in renderers} == {
        report: {"render_report", "render_comparison"},
        documentation: {"index_page", "package_page", "unpackaged_page", "views_page"},
    }[module]
    for function in renderers:
        returned = [node for node in ast.walk(function) if isinstance(node, ast.Return)]
        assert returned
        for node in returned:
            assert isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "page"


def test_the_pages_of_a_ref_are_what_those_functions_return():
    (pages,) = [
        node
        for node in tree(documentation).body
        if isinstance(node, ast.FunctionDef) and node.name == "pages"
    ]
    made = {"index_page", "package_page", "unpackaged_page", "views_page", "render_report"}
    stored = []
    for node in ast.walk(pages):
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Subscript):
            stored.append(node.value)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
            stored += node.value.values
    assert len(stored) == 5
    for value in stored:
        assert isinstance(value, ast.Call) and ast.unparse(value.func) in made, ast.unparse(value)


def test_the_configuration_reference_is_written_from_the_schema_and_no_file():
    assert not calls(reference, "Markup")
    assert {"SCHEMA", "CONFIGURATION_FILE", "trusted", "page"} <= imported(reference)
    assert not {"parse_configuration", "read_configuration", "Configuration"} & imported(reference)
    assert markdown.trusted("`a|b`") == "`a|b`"
