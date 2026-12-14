"""Sphinx configuration for the Weft documentation."""

import importlib.metadata
from pathlib import Path

from pygments.lexers.special import TextLexer

project = "weft"
author = "zwelz3"
copyright = "2026, zwelz3"

try:
    release = importlib.metadata.version("mdd-weft")
except importlib.metadata.PackageNotFoundError:
    release = "0.0.0+unknown"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx.ext.intersphinx",
    "sphinx_autodoc_typehints",
    "myst_parser",
]

source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
exclude_patterns = ["_build", "_extra"]
myst_heading_anchors = 3

html_theme = "sphinx_rtd_theme"
html_extra_path = [path for path in ["_extra"] if (Path(__file__).parent / path).is_dir()]

autodoc_member_order = "bysource"
autodoc_typehints = "description"
autodoc_default_options = {"members": True, "undoc-members": True, "show-inheritance": True}
autodoc_mock_imports = ["sysmlv2"]

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "rdflib": ("https://rdflib.readthedocs.io/en/stable/", None),
}

napoleon_google_docstrings = True
napoleon_numpy_docstrings = False


def setup(app):
    """Register the ``sysml`` and ``plantuml`` code-fence languages, rendered as plain text."""
    app.add_lexer("sysml", TextLexer)
    app.add_lexer("plantuml", TextLexer)
