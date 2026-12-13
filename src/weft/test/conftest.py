"""Fixtures for tests that run sysml-toolkit's bindings over the repository's models.

The tests that use them skip without the bindings or the standard library.
"""

import os
import time
from pathlib import Path

import pytest

from weft import profile
from weft.configuration import CONFIGURATION_FILE, read_configuration
from weft.holons import build_holons
from weft.normative import derive, element_iris
from weft.projection import project
from weft.sources import read_sources
from weft.test._checkout import ROOT
from weft.test._fprime import FPRIME_CONFIGURATION, FPRIME_PATTERNS, clone
from weft.test._model import (
    BUILT_LIBRARY,
    CORPUS,
    FPRIME,
    LIBRARY_VARIABLE,
    MODEL,
    model_sources,
)


@pytest.fixture(scope="session")
def library():
    pytest.importorskip("sysmlv2")
    configured = os.environ.get(LIBRARY_VARIABLE)
    if configured:
        if not Path(configured).is_dir():
            pytest.fail(f"{LIBRARY_VARIABLE}={configured} is not a directory")
        return Path(configured)
    if not BUILT_LIBRARY.is_dir():
        pytest.skip(f"no standard library: set {LIBRARY_VARIABLE} or run scripts/build_toolkit.py")
    return BUILT_LIBRARY


@pytest.fixture(scope="session")
def configuration():
    return read_configuration(MODEL / CONFIGURATION_FILE, profile.CONFIGURATION)


@pytest.fixture(scope="session")
def model_export(library):
    from weft.toolkit import export

    return export(MODEL, model_sources(MODEL), library, [profile.source()])


@pytest.fixture(scope="session")
def model_elements(model_export):
    return model_export.elements


@pytest.fixture(scope="session")
def model_graph(model_elements, configuration):
    return derive(model_elements, configuration)


@pytest.fixture(scope="session")
def fprime_configuration():
    if not FPRIME.is_dir():
        pytest.skip(f"no F Prime model under {ROOT}")
    return read_configuration(FPRIME / CONFIGURATION_FILE, profile.CONFIGURATION)


@pytest.fixture(scope="session")
def fprime_export(library, fprime_configuration):
    from weft.toolkit import export

    return export(ROOT, model_sources(FPRIME), library, [profile.source()])


@pytest.fixture(scope="session")
def fprime_elements(fprime_export):
    return fprime_export.elements


@pytest.fixture(scope="session")
def fprime_graph(fprime_elements, fprime_configuration):
    return derive(fprime_elements, fprime_configuration)


DERIVED_MODELS = {
    "pump-system": ("model_elements", "model_graph", "configuration"),
    "fprime-comccsds": ("fprime_elements", "fprime_graph", "fprime_configuration"),
}


@pytest.fixture(params=sorted(DERIVED_MODELS))
def derived_model(request):
    """Return the elements, graph, and configuration of each model the derivation runs on."""
    return tuple(request.getfixturevalue(name) for name in DERIVED_MODELS[request.param])


@pytest.fixture(scope="session")
def corpus_configuration():
    if not CORPUS.is_dir():
        pytest.skip(f"no corpus model under {ROOT}")
    return read_configuration(CORPUS / CONFIGURATION_FILE, profile.CONFIGURATION)


@pytest.fixture(scope="session")
def corpus_export(library, corpus_configuration):
    from weft.toolkit import export

    return export(CORPUS, model_sources(CORPUS), library, [profile.source()])


@pytest.fixture(scope="session")
def corpus_elements(corpus_export):
    return corpus_export.elements


@pytest.fixture(scope="session")
def corpus_graph(corpus_elements, corpus_configuration):
    return derive(corpus_elements, corpus_configuration)


def projection_of(exported, graph, configuration):
    return project(
        graph,
        exported.verdicts,
        element_iris(exported.elements, configuration),
        configuration.project_base(),
    )


@pytest.fixture(scope="session")
def model_projection(model_export, model_graph, configuration):
    return projection_of(model_export, model_graph, configuration)


@pytest.fixture(scope="session")
def fprime_projection(fprime_export, fprime_graph, fprime_configuration):
    return projection_of(fprime_export, fprime_graph, fprime_configuration)


@pytest.fixture(scope="session")
def corpus_projection(corpus_export, corpus_graph, corpus_configuration):
    return projection_of(corpus_export, corpus_graph, corpus_configuration)


PROJECTED_MODELS = {
    "pump-system": ("model_elements", "model_projection", "configuration"),
    "fprime-comccsds": ("fprime_elements", "fprime_projection", "fprime_configuration"),
    "profile-corpus": ("corpus_elements", "corpus_projection", "corpus_configuration"),
}


@pytest.fixture(params=sorted(PROJECTED_MODELS))
def projected_model(request):
    """Return the elements, projection, and configuration of each model the projection runs on."""
    return tuple(request.getfixturevalue(name) for name in PROJECTED_MODELS[request.param])


@pytest.fixture(scope="session")
def fprime_clone(tmp_path_factory):
    """A clone of this checkout with the F Prime model's base and capture commits tagged,
    ``main`` at the checkout's commit, and the checkout's F Prime configuration as the only
    file of its working tree and its index."""
    return clone(tmp_path_factory.mktemp("fprime"))


@pytest.fixture(scope="session")
def fprime_inputs(library, fprime_clone):
    """The F Prime model's configuration, its derived versions, and its source holons."""
    from weft.versions import derive_versions

    configuration = read_configuration(FPRIME / CONFIGURATION_FILE, profile.CONFIGURATION)
    versions = derive_versions(
        fprime_clone,
        configuration,
        FPRIME_CONFIGURATION,
        FPRIME_PATTERNS,
        library,
        [profile.source()],
        [profile.CONFIGURATION],
    )
    return configuration, versions, read_sources(fprime_clone, configuration, versions)


@pytest.fixture(scope="session")
def fprime_holons(fprime_inputs):
    configuration, versions, sources = fprime_inputs
    start = time.process_time()
    dataset = build_holons(configuration, versions, sources)
    built = time.process_time() - start
    return configuration, versions, dataset, built
