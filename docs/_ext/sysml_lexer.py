"""A Pygments lexer for SysML v2 textual notation, for the documentation's ``sysml`` code blocks."""

import re

from pygments.lexer import RegexLexer, bygroups, words
from pygments.token import (
    Comment,
    Keyword,
    Name,
    Number,
    Operator,
    Punctuation,
    String,
    Text,
    Whitespace,
)

# The keywords of SysML.xtext and KerMLExpressions.xtext in sysml-toolkit's spec-refs.
KEYWORDS = """
about abstract accept action actor after alias all allocate allocation analysis assert
assign assume at attribute bind binding by calc case comment concern connect connection
constant constraint crosses decide def default defined dependency derived do doc else
end entry enum event exhibit exit expose filter first flow for fork frame from if
import in include individual inout interface item join language library locale loop
merge message metadata new nonunique objective occurrence of ordered out package
parallel part perform port private protected public redefines ref references render
rendering rep require requirement return satisfy send snapshot specializes stakeholder
standard state subject subsets succession terminate then timeslice to transition until
use variant variation verification verify via view viewpoint when while
""".split()
OPERATOR_WORDS = "and as hastype implies istype meta not or xor".split()
CONSTANTS = "false null true".split()
NAME = r"[^\W\d]\w*"
QUOTED = r"'(?:\\.|[^'\\\n])*'"


class SysMLLexer(RegexLexer):
    """Lex SysML v2 textual notation; no character of the text Pygments passes in is dropped."""

    name = "SysML"
    aliases = ["sysml"]
    filenames = ["*.sysml"]
    flags = re.MULTILINE | re.DOTALL

    tokens = {
        "root": [
            (r"\s+", Whitespace),
            (r"(\bdoc\b)(\s*)(/\*.*?(?:\*/|\Z))", bygroups(Keyword, Whitespace, String.Doc)),
            (r"//\*.*?(?:\*/|\Z)", Comment.Multiline),
            (r"//[^\n]*", Comment.Single),
            (r"/\*.*?(?:\*/|\Z)", Comment.Multiline),
            (r'"(?:\\.|[^"\\\n])*"', String.Double),
            (rf"(<)({QUOTED}|{NAME})(>)", bygroups(Punctuation, Name.Label, Punctuation)),
            (QUOTED, Name),
            (
                rf"([@#])(\s*)({NAME}(?:::{NAME})*)",
                bygroups(Name.Decorator, Whitespace, Name.Decorator),
            ),
            (r"\d+\.\d+(?:[eE][+-]?\d+)?|\d+(?:[eE][+-]?\d+)?", Number),
            (words(CONSTANTS, prefix=r"\b", suffix=r"\b"), Keyword.Constant),
            (words(OPERATOR_WORDS, prefix=r"\b", suffix=r"\b"), Operator.Word),
            (words(KEYWORDS, prefix=r"\b", suffix=r"\b"), Keyword),
            (NAME, Name),
            (r":>>|::>|:>|::|:=|===|!==|==|!=|<=|>=|->|\.\.|\*\*|[=:<>+\-*/%^~|&?!@#.$]", Operator),
            (r"[{}()\[\];,]", Punctuation),
            (r".", Text),
        ],
    }
