"""Running the toolkit over a project's sources (docs/SPEC.md R2.4)."""

import json
import os
import shutil
from pathlib import Path

import pytest
from rdflib.compare import isomorphic

from weft import profile
from weft.normative import derive
from weft.test._model import MODEL, model_sources

toolkit = pytest.importorskip("weft.toolkit")


def copy_model(destination):
    shutil.copytree(MODEL, destination)
    return destination


def test_one_project_at_two_checkout_locations_derives_isomorphic_graphs(
    library, configuration, tmp_path
):
    first = copy_model(tmp_path / "checkout" / "model")
    second = copy_model(tmp_path / "elsewhere" / "deeper" / "copy")
    graphs = [
        derive(
            toolkit.full_json(root, model_sources(root), library, [profile.source()]),
            configuration,
        )
        for root in (first, second)
    ]
    assert len(graphs[0]) > 0
    assert isomorphic(*graphs)


REPRESENTATION = """package Represented {
    part def Pump {
        rep l language "txt" /* first line
         second line */
    }
}
"""


def test_line_ends_and_a_byte_order_mark_do_not_change_the_derived_graph(
    library, configuration, tmp_path
):
    roots = [copy_model(tmp_path / name) for name in ("lf", "crlf", "bom")]
    for root in roots:
        (root / "represented.sysml").write_text(REPRESENTATION, encoding="utf-8", newline="\n")
    for path in model_sources(roots[1]):
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    for path in model_sources(roots[2]):
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    elements = [
        toolkit.full_json(root, model_sources(root), library, [profile.source()]) for root in roots
    ]
    bodies = [item["body"] for item in elements[1] if item["@type"] == "TextualRepresentation"]
    assert bodies and not any("\r" in body for body in bodies)
    graphs = [derive(items, configuration) for items in elements]
    assert isomorphic(graphs[0], graphs[1])
    assert isomorphic(graphs[0], graphs[2])


CLAIMS = """package Claims {
    part def Box { attribute width; }
    requirement def Narrow {
        subject box : Box;
        require constraint { box.width <= 10 }
    }
    requirement <'C-1'> narrow : Narrow;
    requirement <'C-2'> unstated;
    part small : Box { attribute :>> width = 4; }
    part wide : Box { attribute :>> width = 12; }
    satisfy narrow by small;
    satisfy narrow by wide;
    satisfy unstated by small;
}
"""


def test_export_gives_each_satisfy_claim_the_verdict_verify_gives_it(library, tmp_path):
    source = tmp_path / "claims.sysml"
    source.write_text(CLAIMS, encoding="utf-8")
    exported = toolkit.export(tmp_path, [source], library)
    unverified = toolkit.sysmlv2.Session.from_sources([("claims.sysml", CLAIMS)])
    unverified.load_library(str(library))
    assert exported.elements == json.loads(unverified.to_full_json())
    index = {element["@id"]: element for element in exported.elements}
    claims = [
        (
            index[index[verdict.usage]["satisfyingFeature"]["@id"]]["declaredName"],
            index[index[verdict.usage]["satisfiedRequirement"]["@id"]]["declaredShortName"],
            verdict.verdict,
        )
        for verdict in exported.verdicts
    ]
    assert claims == [
        ("small", "C-1", "satisfied"),
        ("wide", "C-1", "violated"),
        ("small", "C-2", "undecided"),
    ]
    assert {index[verdict.usage]["@type"] for verdict in exported.verdicts} == {
        "SatisfyRequirementUsage"
    }


def test_a_source_is_named_by_its_path_relative_to_the_project_root(tmp_path):
    assert toolkit.source_name(tmp_path, tmp_path / "sub" / "model.sysml") == "sub/model.sysml"


def test_a_source_is_named_by_its_link_not_its_target(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (tmp_path / "shared").mkdir()
    target = tmp_path / "shared" / "library.sysml"
    target.write_text("package L;", encoding="utf-8")
    link = root / "library.sysml"
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip("this platform does not let the test create a symbolic link")
    assert toolkit.source_name(root, link) == "library.sysml"


def test_a_source_outside_the_project_root_is_refused(tmp_path):
    with pytest.raises(ValueError):
        toolkit.source_name(tmp_path / "project", tmp_path / "other" / "model.sysml")


def test_an_unresolved_reference_fails(library, tmp_path):
    source = Path(tmp_path / "model.sysml")
    source.write_text("package P { part a : Missing; }", encoding="utf-8")
    with pytest.raises(
        toolkit.ToolkitError, match=r"model\.sysml:1:\d+: unresolved reference `Missing`"
    ):
        toolkit.full_json(tmp_path, [source], library)


SHARED_SHORT_NAME = (
    "package P {\n"
    "\trequirement def <'R-1'> Limit;\n"
    "\trequirement <'R-1'> limit : Limit;\n"
    "\tlibrary package L { requirement <'R-1'> elsewhere; }\n"
    "}\n"
)


def test_a_requirement_short_name_two_requirements_share_fails_with_both_located(library, tmp_path):
    source = Path(tmp_path / "model.sysml")
    source.write_text(SHARED_SHORT_NAME, encoding="utf-8")
    with pytest.raises(toolkit.ToolkitError) as raised:
        toolkit.full_json(tmp_path, [source], library)
    assert str(raised.value) == (
        "requirement short names declared twice:\n"
        "model.sysml:3:22: error: the requirement short name 'R-1' of P::limit is declared "
        "by P::Limit at model.sysml:2:26 too, and both would be minted as requirement/R-1"
    )


def test_a_source_that_does_not_parse_fails(library, tmp_path):
    source = tmp_path / "model.sysml"
    source.write_text("package P { part first; }", encoding="utf-8")
    with pytest.raises(toolkit.ToolkitError, match=r"model\.sysml does not parse"):
        toolkit.full_json(tmp_path, [source], library)


def test_a_project_source_with_a_packaged_sources_name_is_refused(tmp_path):
    path = tmp_path / "weft" / "library" / "WeftProfile.sysml"
    path.parent.mkdir(parents=True)
    path.write_text("package P;", encoding="utf-8")
    with pytest.raises(ValueError, match="names of packaged sources"):
        toolkit.full_json(tmp_path, [path], tmp_path, [profile.source()])
