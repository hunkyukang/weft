"""The pytest plugin that writes a test inventory (docs/SPEC.md R5.2), and the identity
of a test across the model, the inventory, and a JUnit XML report (decision 0022)."""

import os
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ElementTree
from importlib.util import find_spec
from pathlib import Path

import pytest
from rdflib import RDF, Graph, URIRef

import weft
from weft import profile, pytest_plugin
from weft.adapters import read_test_inventory, read_test_results
from weft.configuration import Configuration, read_configuration
from weft.junit import junit_identifier
from weft.normative import derive, resolve_key, resolve_trace_key
from weft.test._checkout import ROOT, needs_checkout
from weft.test._model import CORPUS
from weft.vocabulary import TEST

PLUGIN = "weft.pytest_plugin"
CONFIGURATION = Configuration(
    "https://example.org/p/",
    {},
    {"test": "https://example.org/p/test/", "commit": "https://example.org/p/commit/"},
)
COMMIT = "0123456789abcdef0123456789abcdef01234567"
RUN = "https://example.org/p/holon/source/results"
VALIDATED_BY = URIRef("http://open-services.net/ns/rm#validatedBy")
MODEL = """
package Traced {
    private import WeftProfile::*;
    requirement <'T-1'> traced {
        @TraceLinks {
            validatedBy = (
                "test:pump/test_mass.py::test_marked",
                "test:pump/test_mass.py::TestMass::test_fails",
                "test:pump/test_mass.py::TestMass::test_dry[kg]",
                "test:pump.test_mass.TestMass.test_dry[lb]",
                "test:test_top.py::test_at_the_top"
            );
        }
    }
}
"""
SUITE = """import pytest

pytestmark = pytest.mark.requirement("R-MODULE")


@pytest.mark.requirement("R7.1", "R7.2")
@pytest.mark.requirement("R7.1")
def test_marked():
    pass


def test_unmarked_function():
    pass


@pytest.mark.requirement("R-CLASS")
class TestMass:
    @pytest.mark.parametrize("unit", ["kg", "lb"])
    def test_dry(self, unit):
        pass

    def test_fails(self):
        raise AssertionError("ran")
"""
SUITE_INVENTORY = """test,file,requirements
pump.test_mass.TestMass.test_dry[kg],pump/test_mass.py,R-CLASS;R-MODULE
pump.test_mass.TestMass.test_dry[lb],pump/test_mass.py,R-CLASS;R-MODULE
pump.test_mass.TestMass.test_fails,pump/test_mass.py,R-CLASS;R-MODULE
pump.test_mass.test_marked,pump/test_mass.py,R-MODULE;R7.1;R7.2
pump.test_mass.test_unmarked_function,pump/test_mass.py,R-MODULE
test_top.test_at_the_top,test_top.py,
"""


def run_pytest(directory, *arguments, plugins=(PLUGIN,)):
    """Run pytest in ``directory`` with only the named plugins and this checkout's package."""
    environment = {
        **os.environ,
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONPATH": str(Path(weft.__file__).parents[1]),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    environment.pop("PYTEST_ADDOPTS", None)
    command = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider"]
    for plugin in plugins:
        command += ["-p", plugin]
    return subprocess.run(
        [*command, *arguments],
        cwd=directory,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def suite(tmp_path):
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (tmp_path / "pump").mkdir()
    (tmp_path / "pump" / "test_mass.py").write_text(SUITE, encoding="utf-8")
    (tmp_path / "test_top.py").write_text("def test_at_the_top():\n    pass\n", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    ("nodeid", "prefix", "identifier"),
    [
        ("pump/test_mass.py::test_dry_mass", None, "pump.test_mass.test_dry_mass"),
        ("test_mass.py::TestMass::test_dry[a.py::b]", None, "test_mass.TestMass.test_dry[a.py::b]"),
        ("pump/test_mass.py::test_dry_mass", "ci", "ci.pump.test_mass.test_dry_mass"),
        ("pump[1]/test_mass.py::test_dry[a/b]", None, "pump[1].test_mass.test_dry[a/b]"),
        ("::test_dry", None, "test_dry"),
        ("::test_dry", "ci", "ci..test_dry"),
        ("test_mass.py::test_dry[\x07-\uffff]", None, "test_mass.test_dry[#x07-#xFFFF]"),
        ("pump/README.md", None, "pump.README.md"),
    ],
)
def test_a_test_is_identified_as_pytests_junit_xml_identifies_it(nodeid, prefix, identifier):
    from _pytest.junitxml import bin_xml_escape, mangle_test_address

    assert junit_identifier(nodeid, prefix) == identifier
    *classnames, name = mangle_test_address(nodeid)
    classname = ".".join([*([prefix] if prefix else []), *classnames])
    assert identifier == f"{classname}.{bin_xml_escape(name)}".removeprefix(".")


@pytest.mark.parametrize(
    ("identifier", "mapped"),
    [
        ("pump/test_mass.py::test_dry[a::b]", "pump.test_mass.test_dry[a::b]"),
        ("::test_dry", "test_dry"),
        ("pump.test_mass.test_dry[a::b]", "pump.test_mass.test_dry[a::b]"),
        ("pump.test_mass.test_dry[a/b.py]", "pump.test_mass.test_dry[a/b.py]"),
        ("pump/test_mass.py", "pump/test_mass.py"),
    ],
)
def test_a_test_key_is_mapped_only_when_it_holds_the_separator_before_its_parameters(
    identifier, mapped
):
    configuration = Configuration(
        CONFIGURATION.base, {}, CONFIGURATION.key_bases, key_identifiers={"test": "pytest-node-id"}
    )
    assert resolve_trace_key(f"test:{identifier}", configuration, "a model") == resolve_key(
        f"test:{mapped}", configuration, "a model"
    )
    assert resolve_trace_key(f"test:{identifier}", CONFIGURATION, "a model") == resolve_key(
        f"test:{identifier}", CONFIGURATION, "a model"
    )


def test_collect_only_writes_one_row_per_test_with_its_requirement_markers(suite):
    target = suite / "out" / "tests.csv"
    result = run_pytest(
        suite, "--collect-only", "-q", "--strict-markers", f"--weft-inventory={target}"
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert target.read_bytes().decode() == SUITE_INVENTORY
    assert "ran" not in result.stdout


def test_the_inventory_and_the_junit_report_of_a_run_mint_one_iri_per_test(suite):
    result = run_pytest(
        suite, "-q", "--junit-prefix=ci", "--junitxml=results.xml", "--weft-inventory=tests.csv"
    )
    assert result.returncode == 1, result.stdout + result.stderr
    cases = ElementTree.parse(suite / "results.xml").getroot().iter("testcase")
    reported = {f"{case.get('classname')}.{case.get('name')}" for case in cases}
    assert len(reported) == len(SUITE_INVENTORY.splitlines()) - 1
    inventory = read_test_inventory(suite / "tests.csv", Graph(), CONFIGURATION)
    results = read_test_results(suite / "results.xml", COMMIT, CONFIGURATION, RUN)
    tests = set(inventory.graph.subjects(RDF.type, TEST.Test))
    assert tests == set(results.subjects(RDF.type, TEST.Test))
    assert len(tests) == len(reported)
    assert all(key.startswith("ci.") for key in reported)


def test_a_test_the_model_names_the_inventory_and_the_junit_report_hold_is_one_iri(
    suite, library, tmp_path_factory
):
    from weft.toolkit import full_json

    result = run_pytest(suite, "-q", "--junitxml=results.xml", "--weft-inventory=tests.csv")
    assert result.returncode == 1, result.stdout + result.stderr
    profile_configuration = read_configuration(profile.CONFIGURATION)
    configuration = Configuration(
        CONFIGURATION.base,
        profile_configuration.library_bases,
        CONFIGURATION.key_bases,
        key_identifiers={"test": "pytest-node-id"},
    )
    directory = tmp_path_factory.mktemp("model")
    (directory / "model.sysml").write_text(MODEL, encoding="utf-8")
    elements = full_json(directory, [directory / "model.sysml"], library, [profile.source()])
    named = set(derive(elements, configuration).objects(None, VALIDATED_BY))
    inventory = read_test_inventory(suite / "tests.csv", Graph(), configuration)
    results = read_test_results(suite / "results.xml", COMMIT, configuration, RUN)
    inventoried = set(inventory.graph.subjects(RDF.type, TEST.Test))
    assert inventoried == set(results.subjects(RDF.type, TEST.Test))
    assert len(named) == 5
    assert named < inventoried
    assert {str(results.value(test, TEST.name)) for test in named} == {
        "pump.test_mass.test_marked",
        "pump.test_mass.TestMass.test_fails",
        "pump.test_mass.TestMass.test_dry[kg]",
        "pump.test_mass.TestMass.test_dry[lb]",
        "test_top.test_at_the_top",
    }
    for test in named:
        (outcome,) = (
            str(results.value(result, TEST.outcome))
            for result in results.subjects(TEST.resultOf, test)
        )
        failed = str(results.value(test, TEST.name)).endswith("test_fails")
        assert outcome == ("failed" if failed else "passed")
    without_the_form = Configuration(
        CONFIGURATION.base, profile_configuration.library_bases, CONFIGURATION.key_bases
    )
    unmapped = set(derive(elements, without_the_form).objects(None, VALIDATED_BY))
    assert len(unmapped & inventoried) == 1


def test_a_test_file_outside_the_root_directory_is_one_iri_in_the_three_places(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (tmp_path / "test_out.py").write_text("def test_out():\n    pass\n", encoding="utf-8")
    result = run_pytest(
        root,
        "-q",
        "--rootdir=.",
        "../test_out.py",
        "--junitxml=results.xml",
        "--weft-inventory=tests.csv",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    (case,) = ElementTree.parse(root / "results.xml").getroot().iter("testcase")
    assert (case.get("classname"), case.get("name")) == ("", "test_out")
    configuration = Configuration(
        CONFIGURATION.base, {}, CONFIGURATION.key_bases, key_identifiers={"test": "pytest-node-id"}
    )
    inventory = read_test_inventory(root / "tests.csv", Graph(), configuration)
    results = read_test_results(root / "results.xml", COMMIT, configuration, RUN)
    named = resolve_trace_key("test:::test_out", configuration, "a model")
    assert named == URIRef(f"{CONFIGURATION.key_bases['test']}test_out")
    assert set(inventory.graph.subjects(RDF.type, TEST.Test)) == {named}
    assert set(results.subjects(RDF.type, TEST.Test)) == {named}


def test_two_tests_with_one_junit_identifier_are_refused(tmp_path):
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    for directory in ("a.b", "a/b"):
        (tmp_path / directory).mkdir(parents=True)
        (tmp_path / directory / "test_x.py").write_text(
            "def test_one():\n    pass\n", encoding="utf-8"
        )
    result = run_pytest(
        tmp_path, "--collect-only", "-q", "--import-mode=importlib", "--weft-inventory=tests.csv"
    )
    assert result.returncode == pytest.ExitCode.USAGE_ERROR, result.stdout + result.stderr
    assert (
        "a/b/test_x.py::test_one and a.b/test_x.py::test_one have one identifier in pytest's "
        "JUnit XML, a.b.test_x.test_one"
    ) in result.stderr
    assert not (tmp_path / "tests.csv").exists()


def test_two_files_outside_the_root_directory_with_one_node_id_are_refused_by_path(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    for directory in ("first", "second"):
        (tmp_path / directory).mkdir()
        (tmp_path / directory / "test_p.py").write_text(
            "def test_one():\n    pass\n", encoding="utf-8"
        )
    result = run_pytest(
        root,
        "--collect-only",
        "-q",
        "--rootdir=.",
        "--import-mode=importlib",
        "../first/test_p.py",
        "../second/test_p.py",
        "--weft-inventory=tests.csv",
    )
    assert result.returncode == pytest.ExitCode.USAGE_ERROR, result.stdout + result.stderr
    first, second = (tmp_path / name / "test_p.py" for name in ("first", "second"))
    assert (
        f"::test_one of {first} and ::test_one of {second} have one identifier in pytest's "
        "JUnit XML, test_one"
    ) in result.stderr
    assert not (root / "tests.csv").exists()


def test_without_the_option_the_plugin_registers_the_marker_and_writes_nothing(suite):
    before = sorted(path.name for path in suite.iterdir())
    result = run_pytest(suite, "--collect-only", "-q", "--strict-markers")
    assert result.returncode == 0, result.stdout + result.stderr
    assert sorted(path.name for path in suite.iterdir()) == before
    listed = run_pytest(suite, "--markers").stdout
    assert (
        "@pytest.mark.requirement(identifier, ...): the requirements the test validates" in listed
    )
    unregistered = run_pytest(suite, "--collect-only", "-q", "--strict-markers", plugins=())
    assert "'requirement' not found in `markers` configuration option" in unregistered.stdout


def test_a_marker_argument_that_is_not_an_identifier_is_refused(suite):
    (suite / "test_top.py").write_text(
        "import pytest\n\n\n@pytest.mark.requirement('R1;R2')\ndef test_two():\n    pass\n",
        encoding="utf-8",
    )
    result = run_pytest(suite, "--collect-only", "-q", "--weft-inventory=tests.csv")
    assert result.returncode == pytest.ExitCode.USAGE_ERROR
    assert "test_top.py::test_two: the requirement marker names 'R1;R2'" in result.stderr
    assert not (suite / "tests.csv").exists()


def test_a_marker_keyword_argument_is_refused(suite):
    (suite / "test_top.py").write_text(
        "import pytest\n\n\n@pytest.mark.requirement(identifier='R1')\ndef test_one():\n    pass\n",
        encoding="utf-8",
    )
    result = run_pytest(suite, "--collect-only", "-q", "--weft-inventory=tests.csv")
    assert result.returncode == pytest.ExitCode.USAGE_ERROR
    assert (
        "test_top.py::test_one: the requirement marker takes identifiers as positional "
        "arguments, not the keyword ['identifier']"
    ) in result.stderr
    assert not (suite / "tests.csv").exists()


def test_a_collection_that_does_not_finish_leaves_the_inventory_as_it_was(suite):
    inventory = suite / "tests.csv"
    inventory.write_text("earlier", encoding="utf-8")
    arguments = ("--collect-only", "-q", "--weft-inventory=tests.csv")
    missing = run_pytest(suite, *arguments, ".", "no_such_directory")
    assert missing.returncode == pytest.ExitCode.USAGE_ERROR, missing.stdout + missing.stderr
    assert inventory.read_text(encoding="utf-8") == "earlier"
    (suite / "test_broken.py").write_text("import no_such_module\n", encoding="utf-8")
    for more in ((), ("--continue-on-collection-errors",)):
        broken = run_pytest(suite, *arguments, *more)
        assert "ERROR test_broken.py" in broken.stdout
        assert broken.returncode != 0
        assert inventory.read_text(encoding="utf-8") == "earlier"


def test_a_run_pytest_xdist_distributes_is_refused(suite):
    if find_spec("xdist") is None:
        pytest.skip("pytest-xdist is not installed")
    result = run_pytest(
        suite, "-n", "2", "--weft-inventory=tests.csv", plugins=(PLUGIN, "xdist.plugin")
    )
    assert result.returncode == pytest.ExitCode.USAGE_ERROR, result.stdout + result.stderr
    assert "--weft-inventory needs a run pytest-xdist does not distribute" in result.stderr
    assert not (suite / "tests.csv").exists()
    collected = run_pytest(
        suite,
        "-n",
        "2",
        "--collect-only",
        "-q",
        "--weft-inventory=tests.csv",
        plugins=(PLUGIN, "xdist.plugin"),
    )
    assert collected.returncode == 0, collected.stdout + collected.stderr
    assert (suite / "tests.csv").read_bytes().decode() == SUITE_INVENTORY


def test_the_plugin_imports_only_the_identifier_rule_of_weft_and_no_graph_library():
    script = (
        "import sys, weft.pytest_plugin\n"
        "loaded = sorted(name for name in sys.modules if name.split('.')[0] in "
        "('weft', 'rdflib', 'pyshacl', 'holonic', 'sysmlv2'))\n"
        "print(loaded)\n"
    )
    environment = {**os.environ, "PYTHONPATH": str(Path(weft.__file__).parents[1])}
    result = subprocess.run(
        [sys.executable, "-c", script], env=environment, capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == str(["weft", "weft.junit", "weft.pytest_plugin"])


@needs_checkout
def test_the_package_registers_the_plugin_and_wefts_own_suite_does_not_load_it():
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    (name,) = settings["project"]["entry-points"]["pytest11"]
    assert settings["project"]["entry-points"]["pytest11"][name] == pytest_plugin.__name__
    options = settings["tool"]["pytest"]["ini_options"]["addopts"]
    assert options[options.index("-p") + 1] == f"no:{name}"


@needs_checkout
def test_the_corpus_inventory_is_the_one_the_plugin_writes_for_the_corpus_tests(tmp_path):
    target = tmp_path / "tests.csv"
    result = run_pytest(CORPUS, "--collect-only", "-q", f"--weft-inventory={target}")
    assert result.returncode == 0, result.stdout + result.stderr
    assert target.read_bytes() == (CORPUS / "tests.csv").read_bytes().replace(b"\r\n", b"\n")
