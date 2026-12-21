"""The one definition of the namespace of Weft's own vocabulary and of the version of the
graph contract that states its terms.

The namespace is a draft until zwelz3/weft#15 chooses its domain, and every
term minted under it is a draft term (AGENTS.md rule 3).
"""

from rdflib import Namespace

CONTRACT_VERSION = "0.15.3"
"""The version of the graph contract the package implements, which the line ``Version:`` of
``docs/graph-contract.md`` states."""

NAMESPACE = "https://example.org/weft/"
"""The draft namespace of Weft's own vocabulary."""

TOOLKIT_PROPERTY = Namespace(f"{NAMESPACE}toolkit-vocab#")
"""The draft namespace of the normative graph's properties, one term per toolkit JSON key."""

PROFILE_BASE = f"{NAMESPACE}profile/"
"""The draft base of the profile library package, ``WeftProfile``."""

PROFILE_PROPERTY = Namespace(f"{NAMESPACE}profile-vocab#")
"""The draft namespace of the trace properties the profile defines and OSLC does not."""

PROJECTION = Namespace(f"{NAMESPACE}projection-vocab#")
"""The draft namespace of the projection's classes and properties, prefix ``proj:``."""

SHAPES = Namespace(f"{NAMESPACE}shapes#")
"""The draft namespace of the SHACL shapes Weft ships."""

INTENT = f"{NAMESPACE}intent/"
"""The draft base of the shape graphs of the intents Weft ships, ``{INTENT}{intent name}``."""

OSLC_RM = Namespace("http://open-services.net/ns/rm#")
"""OSLC Requirements Management, whose link properties the trace metadata emits."""

OSLC_QM = Namespace("http://open-services.net/ns/qm#")
"""OSLC Quality Management, whose ``usesTestScript`` a verification case's test keys emit."""

DICTIONARY = Namespace(f"{NAMESPACE}dictionary-vocab#")
"""The draft namespace of the dictionary adapter's source holon, prefix ``dict:``."""

TEST = Namespace(f"{NAMESPACE}test-vocab#")
"""The draft namespace of the test inventory and test result source holons, prefix ``tst:``."""

ISSUE = Namespace(f"{NAMESPACE}issue-vocab#")
"""The draft namespace of the issue source holon, prefix ``iss:``."""

MODEL = Namespace(f"{NAMESPACE}model-vocab#")
"""The draft namespace of the model holon's description, prefix ``mdl:``."""
