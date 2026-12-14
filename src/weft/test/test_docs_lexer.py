"""The Pygments lexer the documentation build uses for ``sysml`` code blocks (``docs/_ext``)."""

import importlib.util

import pytest

from weft.test._checkout import ROOT, needs_checkout

pytestmark = needs_checkout

token = pytest.importorskip("pygments.token")

SYSML_FILES = sorted(
    [*(ROOT / "models").rglob("*.sysml"), *(ROOT / "docs" / "guide" / "example").rglob("*.sysml")]
)


@pytest.fixture(scope="module")
def lexer():
    """A lexer that neither strips nor adds newlines, so its tokens join to the input."""
    spec = importlib.util.spec_from_file_location("sysml_lexer", ROOT / "docs/_ext/sysml_lexer.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SysMLLexer(stripnl=False, ensurenl=False)


def test_the_corpus_holds_sysml_files():
    assert {path.parent.name for path in SYSML_FILES} >= {"profile-corpus", "fprime-comccsds"}


@pytest.mark.parametrize("path", SYSML_FILES, ids=lambda path: str(path.relative_to(ROOT)))
def test_every_sysml_file_lexes_without_error_and_round_trips(lexer, path):
    text = path.read_text(encoding="utf-8")
    tokens = list(lexer.get_tokens(text))
    assert [value for kind, value in tokens if kind is token.Error] == []
    assert "".join(value for _, value in tokens) == text


@pytest.mark.parametrize(
    "text",
    ["/* unterminated", 'part p = "unterminated;', "doc /*", "<'open", "'open", "´ § \x00 \t\n"],
)
def test_malformed_input_lexes_without_error_and_round_trips(lexer, text):
    tokens = list(lexer.get_tokens(text))
    assert [value for kind, value in tokens if kind is token.Error] == []
    assert "".join(value for _, value in tokens) == text


def test_the_lexer_distinguishes_keywords_names_and_documentation(lexer):
    text = "requirement <'REQ-1'> holdTemperature { doc /* Holds. */ @TraceLinks; }"
    kinds = {value: kind for kind, value in lexer.get_tokens(text)}
    assert kinds["requirement"] is token.Keyword
    assert kinds["'REQ-1'"] is token.Name.Label
    assert kinds["holdTemperature"] is token.Name
    assert kinds["/* Holds. */"] is token.String.Doc
    assert kinds["TraceLinks"] is token.Name.Decorator
