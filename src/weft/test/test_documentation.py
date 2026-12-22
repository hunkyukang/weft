"""The model documentation ``weft docs`` writes (docs/SPEC.md R8.4), on the profile
corpus, the F Prime stand-in, and a project of one source."""

import re

import pytest
from rdflib import Graph, Literal, URIRef
from rdflib.plugins.stores.memory import Memory

from weft import profile
from weft.cli import main
from weft.configuration import CONFIGURATION_FILE, RecordedRef, parse_configuration
from weft.documentation import (
    EMPTY_DIAGRAM,
    MANIFEST,
    RELATIONS,
    documentation_queries,
    file_names,
    key_label,
    pages,
    read_model,
    target_text,
    write_pages,
)
from weft.holons import Version, WorkingTreeConfiguration
from weft.projection import prepared
from weft.refs import sources_at
from weft.report import (
    Report,
    analyze,
    render_report,
    report,
)
from weft.standard_library import VARIABLE
from weft.test._fprime import FPRIME_PATTERNS, git
from weft.test._model import CORPUS, model_sources
from weft.test.test_cli import INIT, commit, errors, project  # noqa: F401
from weft.test.test_markdown import myst_doctree

EXPECTED_COLUMNS = re.compile(r"^# Expected columns: (.+)$", re.MULTILINE)
MAIN = RecordedRef("branch", "main", current=True)
COMMIT = "c" * 40
ISSUE_21 = "[issue:21](<https://github.com/zwelz3/weft/issues/21>)"


def rows(page):
    """Return the table rows of a package page, by the element's relative name."""
    return {
        line.split(" | ")[0].removeprefix("| "): line
        for line in page.splitlines()
        if line.startswith("| ") and not line.startswith("| Element | ")
    }


@pytest.fixture(scope="module")
def corpus_views(library):
    from weft.toolkit import plantuml_views, source_name

    sources = [
        (source_name(CORPUS, path), path.read_text(encoding="utf-8"))
        for path in model_sources(CORPUS)
    ]
    return plantuml_views(sources, library, [profile.source()])


@pytest.fixture(scope="module")
def corpus_union(corpus_graph, corpus_projection):
    return corpus_graph + corpus_projection.graph + corpus_projection.report


@pytest.fixture(scope="module")
def corpus_pages(corpus_graph, corpus_projection, corpus_configuration, corpus_views):
    version = Version(MAIN, COMMIT, corpus_graph, corpus_projection, corpus_configuration, COMMIT)
    analysis = analyze(corpus_projection.graph + corpus_projection.report)
    reported = Report(MAIN.full_name, COMMIT, (), *analysis)
    return reported, version, pages(reported, version, corpus_views)


def test_the_corpus_has_an_index_the_report_the_views_and_a_page_per_package(corpus_pages):
    reported, _, found = corpus_pages
    assert list(found) == [
        "index.md",
        "packages/Plant.md",
        "packages/PlantRequirements.md",
        "packages/WeftProfile.md",
        "traceability.md",
        "views.md",
    ]
    assert f"Commit `{COMMIT}`. Source holons: none." in render_report(reported)
    assert found["traceability.md"] == render_report(reported, derivation=False)
    assert found["traceability.md"] == render_report(reported).replace(f"Commit `{COMMIT}`. ", "")
    assert not any(COMMIT in page for page in found.values())
    index = found["index.md"].splitlines()
    assert index[0] == "# Model documentation of refs/heads/main"
    assert index[2].startswith(
        "Repository: [https://github.com/zwelz3/weft](<https://github.com/zwelz3/weft>). "
        "Rows of the "
    )
    assert index[2].endswith(f" Entries of the gap analysis: {len(reported.gaps)}.")
    assert "- [Traceability matrix and gap analysis](<traceability.md>)" in index
    assert "- [Views](<views.md>)" in index
    assert any(line.startswith("| [Plant](<packages/Plant.md>) | ") for line in index)
    assert "| Satisfy claims verify reports as violated | 1 |" in index
    assert "| Requirements with no satisfying element | 3 |" in index
    assert "| Components no requirement concerns | 4 |" in index
    assert "| Requirements not built, by constrained usage | 3 |" in index
    assert "| Built requirements with no traced test | 1 |" in index
    assert not any("unpackaged" in line for line in index)


def test_a_configuration_read_from_the_working_tree_is_stated_without_an_object_id(
    corpus_pages, corpus_views
):
    reported, version, _ = corpus_pages
    blob, head = "b" * 40, "d" * 40
    file = WorkingTreeConfiguration(blob, head, False)
    whole = reported._replace(working_tree=file)
    assert blob in render_report(whole) and head in render_report(whole)
    found = pages(whole, version, corpus_views)
    assert (
        "The configuration was read from the working tree's `weft.toml`. Rows of"
        in (found["index.md"])
    )
    table_only = pages(whole._replace(configuration_commit=COMMIT), version, corpus_views)
    assert (
        "The `[model]` settings were read from the working tree's `weft.toml`. Rows of"
        in (table_only["index.md"])
    )
    text = "".join(found.values()) + "".join(table_only.values())
    assert blob not in text and head not in text and COMMIT not in text
    assert "working tree" not in pages(reported, version, corpus_views)["index.md"]


def test_a_package_page_lists_each_named_element_with_its_kind_and_metadata(corpus_pages):
    plant = rows(corpus_pages[2]["packages/Plant.md"])
    assert list(plant) == sorted(plant)
    assert plant["Pump"].startswith("| Pump | PartDefinition | CMP-001 | Component | ")
    assert plant["Skid::chassis"].startswith("| Skid::chassis | PartUsage | CMP-008 | Component | ")
    assert plant["FluidPort"].startswith("| FluidPort | PortDefinition | IF-001 | Interface |")
    assert plant["TransferFluid"].startswith(
        "| TransferFluid | ActionDefinition | PRC-001 | Process | "
    )
    assert plant["Pump::mass"].startswith("| Pump::mass | AttributeUsage | none | none | ")
    assert not any("~" in name for name in plant)
    profile_page = corpus_pages[2]["packages/WeftProfile.md"]
    assert (
        "Draft. The stereotypes, trace metadata, and implementation metadata of docs/profile.md."
        in profile_page
    )
    assert (
        "A constituent of the system under design (decision 0005)."
        in (rows(profile_page)["Component"])
    )


def test_an_interface_is_listed_with_its_ends(corpus_pages):
    plant = rows(corpus_pages[2]["packages/Plant.md"])
    assert "end inlet: Plant::FluidPort<br>end outlet: Plant::FluidPort" in plant["FluidLink"]
    assert (
        "end inlet: Plant::FluidPort, connected to Plant::Pump::outlet<br>"
        "end outlet: Plant::FluidPort, connected to Plant::Tank::inlet"
    ) in plant["Skid::supply"]


def test_a_requirement_is_listed_with_its_text_and_its_links(corpus_pages):
    requirements = rows(corpus_pages[2]["packages/PlantRequirements.md"])
    mass = requirements["pumpMass"]
    assert mass.startswith(
        "| pumpMass | RequirementUsage | SYS-001 | Implementation<br>TraceLinks | "
        "The pump shall have a mass of no more than 40 kg. | method: test<br>"
    )
    for link in (
        "satisfied by: PlantRequirements::pump1, PlantRequirements::pump2",
        "verified by: VER-002",
        f"issue: {ISSUE_21}",
        "commit: [commit:fee09d3824ce3b779af326e49a16b442bea487ba](<https://github.com/",
        "test: [test:pump.test_mass.test_dry_mass](<https://example.org/weft/"
        "profile-corpus/test/pump%2Etest_mass%2Etest_dry_mass>), "
        "[test:pump.test_mass.test_wet_mass](",
        "decision: [decision:0008](<https://example.org/weft/decision/0008>)",
    ):
        assert link in mass
    assert "| satisfies: SYS-001 |" in requirements["pump1"]
    case = requirements["TransferTest"]
    assert "verifies: SYS-003, SYS-004" in case
    assert "test script: [test:skid.test_transfer.test_transfer_rate](" in case


def test_the_corpus_uses_every_relation_and_both_kinds_of_end(corpus_pages):
    text = "".join(page for path, page in corpus_pages[2].items() if path.startswith("packages/"))
    for relation in RELATIONS:
        assert re.search(rf"(\| |<br>){relation}: ", text), relation
    assert re.search(r"end \w+: [\w:]+(<br>| \|)", text)
    assert re.search(r"end \w+: [\w:]+, connected to ", text)


def test_the_views_page_holds_the_plantuml_text_of_each_view_with_content(
    corpus_pages, corpus_views
):
    views = corpus_pages[2]["views.md"]
    assert list(corpus_views) == ["tree", "interconnection", "state", "action", "sequence", "case"]
    for view, text in corpus_views.items():
        block = f"## {view.capitalize()} view"
        if text.strip() == EMPTY_DIAGRAM:
            assert block not in views
        else:
            assert f"```plantuml\n{text.rstrip()}\n```" in views
    empty = [view for view, text in corpus_views.items() if text.strip() == EMPTY_DIAGRAM]
    assert empty
    assert f"The model has no content for these views: {', '.join(empty)}." in views
    assert "![" not in views and "http" not in views.split("## ", 1)[0]


def test_the_pages_are_the_same_on_a_second_run(corpus_pages, corpus_views, tmp_path):
    reported, version, found = corpus_pages
    assert pages(reported, version, corpus_views) == found
    written = write_pages(found, tmp_path / "out")
    first = {path: path.read_bytes() for path in written}
    assert write_pages(pages(reported, version, corpus_views), tmp_path / "out") == written
    assert {path: path.read_bytes() for path in written} == first
    assert all(b"\r" not in data for data in first.values())


def test_the_pages_copy_each_triple_of_the_three_graphs_once(
    corpus_pages, corpus_views, monkeypatch
):
    reported, version, _ = corpus_pages
    added = []
    add = Memory.add

    def counting(store, triple, *arguments, **options):
        added.append(triple)
        return add(store, triple, *arguments, **options)

    monkeypatch.setattr(Memory, "add", counting)
    pages(reported, version, corpus_views)
    graphs = (version.normative, version.projection.graph, version.projection.report)
    assert len(added) <= sum(len(graph) for graph in graphs)


def test_writing_removes_only_the_pages_an_earlier_run_wrote(corpus_pages, tmp_path):
    out = tmp_path / "out"
    found = corpus_pages[2]
    write_pages({**found, "packages/Removed.md": "stale", "unpackaged.md": "stale"}, out)
    assert "packages/Removed.md\n" in (out / MANIFEST).read_text(encoding="utf-8")
    (out / "packages" / "notes.md").write_text("kept", encoding="utf-8")
    (out / "notes.md").write_text("kept", encoding="utf-8")
    write_pages(found, out)
    assert not (out / "packages" / "Removed.md").exists()
    assert not (out / "unpackaged.md").exists()
    assert (out / "packages" / "notes.md").read_text(encoding="utf-8") == "kept"
    assert (out / "notes.md").read_text(encoding="utf-8") == "kept"
    assert (out / MANIFEST).read_text(encoding="utf-8").splitlines() == sorted(found)


def test_a_manifest_line_that_is_not_a_page_below_the_directory_removes_nothing(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("kept", encoding="utf-8")
    (out / "data.txt").write_text("kept", encoding="utf-8")
    (out / MANIFEST).write_text(
        f"../outside.md\n{outside.as_posix()}\ndata.txt\nold.md\n", encoding="utf-8"
    )
    (out / "old.md").write_text("stale", encoding="utf-8")
    write_pages({"index.md": "# Index\n"}, out)
    assert outside.exists() and (out / "data.txt").exists()
    assert not (out / "old.md").exists()


def test_a_listed_path_that_a_link_takes_outside_or_that_is_a_directory_is_left(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (tmp_path / "outside").mkdir()
    victim = tmp_path / "outside" / "victim.md"
    victim.write_text("kept", encoding="utf-8")
    try:
        (out / "link").symlink_to(tmp_path / "outside", target_is_directory=True)
    except OSError:
        pytest.skip("this platform does not let the test make a symbolic link")
    (out / "folder.md").mkdir()
    (out / MANIFEST).write_text("link/victim.md\nfolder.md\n", encoding="utf-8")
    write_pages({"index.md": "# Index\n"}, out)
    assert victim.read_text(encoding="utf-8") == "kept"
    assert (out / "folder.md").is_dir()


def test_a_manifest_that_is_not_utf_8_is_named(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / MANIFEST).write_bytes(b"\xff\xfe")
    with pytest.raises(OSError, match="is not UTF-8 text") as refused:
        write_pages({"index.md": "# Index\n"}, out)
    assert str(out / MANIFEST) in str(refused.value)
    assert not (out / "index.md").exists()


def test_a_trace_key_is_labeled_by_the_kind_with_the_longest_base():
    configuration = parse_configuration(
        (
            "weft.toml",
            '[project]\nbase = "https://example.org/p/"\n'
            '[key-kind.a]\nbase = "https://example.org/k/"\n'
            '[key-kind.zz]\nbase = "https://example.org/k/deep/"\n'
            '[key-kind.b]\nbase = "https://example.org/"\n',
        )
    )
    assert key_label("https://example.org/k/deep/7%2F8", configuration) == "zz:7/8"
    assert key_label("https://example.org/k/7", configuration) == "a:7"
    assert key_label("https://example.org/k/", configuration) == "b:k/"
    assert key_label("https://example.com/k/7", configuration) is None
    labels = {"urn:x:element": "CMP<1>\n`x`"}
    assert (
        target_text(URIRef("urn:x:element"), labels, configuration) == "CMP&#60;1&#62; &#96;x&#96;"
    )
    assert target_text(Literal("a<b\rc"), labels, configuration) == "a&#60;b c"
    assert (
        target_text(URIRef("https://example.org/k/%60a%0A%3Cb%3E%60"), labels, configuration)
        == "[a:&#96;a &#60;b&#62;&#96;](<https://example.org/k/%60a%0A%3Cb%3E%60>)"
    )
    assert (
        target_text(URIRef("https://example.org/k/a%5B1%5D"), labels, configuration)
        == "[a:a&#91;1&#93;](<https://example.org/k/a%5B1%5D>)"
    )
    assert (
        target_text(URIRef("https://example.com/x"), labels, configuration)
        == "[https://example.com/x](<https://example.com/x>)"
    )
    assert target_text(URIRef("urn:a>b<c"), labels, configuration) == "urn:a&#62;b&#60;c"
    assert target_text(URIRef("javascript:alert(1)"), labels, configuration) == (
        "javascript:alert(1)"
    )


def test_page_file_names_are_distinct_without_case():
    names = file_names(
        {"urn:a": "Svc::Ccsds", "urn:b": "Svc.Ccsds", "urn:c": "svc::ccsds", "urn:d": "'a b'"}
    )
    assert names == {
        "urn:d": "_a_b_.md",
        "urn:b": "Svc.Ccsds.md",
        "urn:a": "Svc.Ccsds-2.md",
        "urn:c": "svc.ccsds-3.md",
    }


def test_every_documentation_query_selects_the_columns_its_header_states(corpus_union):
    queries = documentation_queries()
    assert len(queries) == 7
    for path in queries:
        text = path.read_text(encoding="utf-8")
        stated = EXPECTED_COLUMNS.search(text)
        assert stated, path.name
        result = corpus_union.query(text)
        assert [f"?{variable}" for variable in result.vars or []] == stated[1].split(), path.name
        assert len(result) > 0, path.name


def test_the_fprime_model_has_a_page_per_package_and_its_components_links(
    fprime_holons, fprime_clone, library
):
    from weft.toolkit import plantuml_views

    configuration, versions, dataset, _ = fprime_holons
    (version,) = [version for version in versions if version.ref.name == "main"]
    reported = report(dataset, configuration.project_base(), version.ref)
    views = plantuml_views(
        sources_at(fprime_clone, version.commit, FPRIME_PATTERNS), library, [profile.source()]
    )
    found = pages(reported, version, views)
    assert [path for path in found if path.startswith("packages/")] == [
        "packages/ComCcsds.Topologies.md",
        "packages/ComCcsds.md",
        "packages/ComQueueRequirements.md",
        "packages/ComQueueVerification.md",
        "packages/FprimeDictionary.md",
        "packages/Fw.md",
        "packages/Svc.Ccsds.md",
        "packages/Svc.md",
        "packages/WeftProfile.md",
    ]
    assert found["traceability.md"] == render_report(reported, derivation=False)
    assert found["traceability.md"] == render_report(reported).replace(
        f"Commit `{version.commit}`. ", ""
    )
    assert version.commit not in "".join(found.values())
    assert "[Svc::Ccsds](<packages/Svc.Ccsds.md>)" in found["index.md"]
    queue = rows(found["packages/ComCcsds.md"])["comQueue"]
    assert queue.startswith("| comQueue | PartUsage | ComCcsds.comQueue | ")
    assert "SVC-COMQUEUE-013" in queue.split(" | ")[-1]
    requirement = rows(found["packages/ComQueueRequirements.md"])
    (row,) = [line for line in requirement.values() if "| SVC-COMQUEUE-013 |" in line]
    assert "satisfied by: ComCcsds.comQueue" in row
    assert "## Tree view" in found["views.md"] and "## Interconnection view" in found["views.md"]


def test_weft_docs_writes_the_pages_of_a_ref_and_a_second_run_changes_nothing(
    project,  # noqa: F811
    library,
    monkeypatch,
    capsys,
):
    monkeypatch.setenv(VARIABLE, str(library))
    assert main([*INIT, "--profile"]) == 0
    commit(project)
    capsys.readouterr()
    assert main(["docs", "main", "--output", "site"]) == 0
    assert capsys.readouterr().out == "wrote 5 pages of refs/heads/main to site\n"
    site = project / "site"
    first = {path.relative_to(site).as_posix(): path.read_bytes() for path in site.rglob("*.md")}
    assert sorted(first) == [
        "index.md",
        "packages/Pump.md",
        "packages/WeftProfile.md",
        "traceability.md",
        "views.md",
    ]
    head = git(project, "rev-parse", "HEAD")
    assert (
        b"Repository: [https://example.org/cli-test.git](<https://example.org/cli-test.git>). "
        in first["index.md"]
    )
    assert not any(head.encode() in page for page in first.values())
    assert main(["report", "main"]) == 0
    assert first["traceability.md"].decode("utf-8") == capsys.readouterr().out.replace(
        f"Commit `{head}`. ", ""
    )
    assert b"| pump | PartUsage | CMP-1 | Component | none | none |" in first["packages/Pump.md"]
    commit(project, "Add the pages")
    assert git(project, "rev-parse", "HEAD") != head
    assert main(["docs", "refs/heads/main", "--output", str(site)]) == 0
    assert first == {
        path.relative_to(site).as_posix(): path.read_bytes() for path in site.rglob("*.md")
    }


HOSTILE_MODEL = (
    "package P {\n"
    "\tprivate import WeftProfile::*;\n"
    "\tdoc /* ~~~{raw} html */\n"
    "\tpart def <'B\n<script>alert(9)</script>\n``` <img src=x onerror=alert(10)> ```'> D {\n"
    "\t\tdoc /* `<script>alert(40)</script>` and ends with \\ */\n"
    "\t}\n"
    "\trequirement <'R-1'> 'r`\n<script>alert(4)</script>`' {\n"
    "\t\tdoc /* Shall not \\<script>alert(1)</script> run **now**. */\n"
    '\t\t@TraceLinks { validatedBy = "test:`a\\n<script>alert(7)</script>`"; }\n'
    "\t}\n"
    "}\n"
)


def assert_no_markup_but_the_writers(text, tables):
    """Assert that Markdown parsers read ``text`` as headings, paragraphs, lists, links,
    code spans of the writer, and ``tables`` tables with one row per line, and no HTML."""
    assert "<script" not in text and "<img" not in text
    markdown_it = pytest.importorskip("markdown_it")
    tokens = markdown_it.MarkdownIt("commonmark").enable("table").parse(text)
    kinds = [token.type for token in tokens]
    assert not {"html_block", "fence", "code_block", "blockquote_open", "hr"} & set(kinds)
    assert kinds.count("table_open") == tables
    assert kinds.count("tr_open") == sum(line.startswith("|") for line in text.splitlines()) - (
        tables
    )
    for token in tokens:
        for child in token.children or ():
            assert child.type != "html_inline" or child.content == "<br>"
            assert child.type not in ("image", "em_open", "strong_open", "softbreak")
    nodes, doctree = myst_doctree(text)
    assert all(node.astext() == "<br>" for node in doctree.findall(nodes.raw))
    assert not list(doctree.findall(nodes.literal_block))
    assert len(list(doctree.findall(nodes.table))) == tables


def test_no_text_of_a_model_is_markup_on_a_page_or_in_a_report(
    project,  # noqa: F811
    library,
    monkeypatch,
    capsys,
):
    monkeypatch.setenv(VARIABLE, str(library))
    (project / "pump.sysml").write_text(HOSTILE_MODEL, encoding="utf-8")
    assert main([*INIT, "--profile"]) == 0
    with (project / CONFIGURATION_FILE).open("a", encoding="utf-8") as file:
        file.write('\n[key-kind.test]\nbase = "https://example.org/weft/cli-test/test/"\n')
    commit(project)
    capsys.readouterr()
    assert main(["report", "main"]) == 0
    reported = capsys.readouterr().out
    assert main(["docs", "main", "--output", "site"]) == 0
    site = project / "site"
    package = (site / "packages" / "P.md").read_text(encoding="utf-8")
    assert package.splitlines()[2] == "&#126;&#126;&#126;&#123;raw&#125; html"
    found = rows(package)
    quoted = "&#39;r&#96;&#92;n&#60;script&#62;alert(4)&#60;/script&#62;&#96;'"
    assert list(found) == [quoted, "D"]
    short = (
        "B &#60;script&#62;alert(9)&#60;/script&#62; "
        "&#96;&#96;&#96; &#60;img src=x onerror=alert(10)&#62; &#96;&#96;&#96;"
    )
    assert found["D"] == (
        f"| D | PartDefinition | {short} | none | "
        "&#96;&#60;script&#62;alert(40)&#60;/script&#62;&#96; and ends with &#92; | none |"
    )
    requirement = found[quoted]
    assert (
        "Shall not &#92;&#60;script&#62;alert(1)&#60;/script&#62; run &#42;&#42;now&#42;&#42;."
        in requirement
    )
    assert (
        "test: [test:&#96;a &#60;script&#62;alert(7)&#60;/script&#62;&#96;]"
        "(<https://example.org/weft/cli-test/test/%60a%0A%3Cscript%3Ealert%287%29%3C%2Fscript%3E%60>)"
        in requirement
    )
    assert_no_markup_but_the_writers(package, 1)
    assert_no_markup_but_the_writers((site / "index.md").read_text(encoding="utf-8"), 2)
    assert_no_markup_but_the_writers((site / "traceability.md").read_text(encoding="utf-8"), 3)
    assert_no_markup_but_the_writers(reported, 3)
    matrix = [line for line in reported.splitlines() if line.startswith("| R-1 | ")]
    assert matrix and all(
        "| r&#96; &#60;script&#62;alert(4)&#60;/script&#62;&#96; | Shall not " in line
        for line in matrix
    )


def test_a_ref_name_is_text_in_the_title_of_each_page(corpus_pages, corpus_views):
    reported, version, _ = corpus_pages
    named = reported._replace(ref="refs/heads/<script>alert(22)</script>\n# `x`")
    found = pages(named, version, corpus_views)
    written = "refs/heads/&#60;script&#62;alert(22)&#60;/script&#62; &#35; &#96;x&#96;"
    assert found["index.md"].splitlines()[0] == f"# Model documentation of {written}"
    assert found["traceability.md"].splitlines()[0] == f"# Traceability of {written}"
    assert found["views.md"].splitlines()[0] == f"# Views of {written}"
    assert render_report(named).splitlines()[0] == f"# Traceability of {written}"


def test_the_plantuml_text_cannot_close_its_code_block(corpus_pages):
    reported, version, _ = corpus_pages
    hostile = "@startuml\n```\n<script>alert(1)</script>\n````\n@enduml\n"
    views = pages(reported, version, {"tree": hostile})["views.md"]
    assert f"`````plantuml\n{hostile}`````\n" in views
    markdown_it = pytest.importorskip("markdown_it")
    tokens = markdown_it.MarkdownIt("commonmark").parse(views)
    (block,) = [token for token in tokens if token.type == "fence"]
    assert block.content == hostile
    assert not any(token.type.startswith("html") for token in tokens)
    assert not any(
        child.type == "html_inline" for token in tokens for child in token.children or ()
    )


def test_no_page_is_written_through_a_symbolic_link(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "victim.md").write_text("kept", encoding="utf-8")
    found = {"index.md": "# Index\n", "packages/P.md": "# P\n"}
    for link, target in (
        ("index.md", outside / "victim.md"),
        ("packages", outside),
        (MANIFEST, outside / "victim.md"),
    ):
        out = tmp_path / f"out-{link.strip('.')}"
        out.mkdir()
        (out / "old.md").write_text("stale", encoding="utf-8")
        (out / "listed").write_text("old.md\n", encoding="utf-8")
        if link != MANIFEST:
            (out / "listed").rename(out / MANIFEST)
        try:
            (out / link).symlink_to(target, target_is_directory=target.is_dir())
        except OSError:
            pytest.skip("this platform does not let the test make a symbolic link")
        with pytest.raises(OSError, match="is a symbolic link") as refused:
            write_pages(found, out)
        assert str(out / link) in str(refused.value)
        assert (outside / "victim.md").read_text(encoding="utf-8") == "kept"
        assert sorted(path.name for path in outside.iterdir()) == ["victim.md"]
        assert (out / "old.md").exists()
        assert not (out / "index.md").exists() or (out / "index.md").is_symlink()


def test_weft_docs_reads_the_commit_and_not_the_working_tree(
    project,  # noqa: F811
    library,
    monkeypatch,
    capsys,
):
    monkeypatch.setenv(VARIABLE, str(library))
    assert main([*INIT, "--profile"]) == 0
    commit(project)
    (project / "pump.sysml").write_text("package Edited {\n}\n", encoding="utf-8")
    assert main(["docs", "main", "--output", "site"]) == 0
    assert (project / "site" / "packages" / "Pump.md").is_file()
    assert not (project / "site" / "packages" / "Edited.md").exists()


def test_weft_docs_states_every_problem_that_stops_it_at_once(project, capsys):  # noqa: F811
    (project / CONFIGURATION_FILE).write_text(
        '[project]\nbase = "https://example.org/weft/cli-test/"\n\n[branch.main]\ncurrent = true\n',
        encoding="utf-8",
    )
    assert main(["docs", "trunk", "--output", "site"]) == 1
    found = errors(capsys)
    assert len(found) == 4
    assert "weft library install" in found[0]
    assert found[1].endswith("model.sources is not set, and no --sources is given")
    assert found[2] == "weft: project.repository is not set"
    assert found[3].startswith("weft: 'trunk' is not a recorded ref")
    assert not (project / "site").exists()


def test_the_model_is_read_by_the_documentation_queries_and_no_other(corpus_union, monkeypatch):
    run = []
    query = Graph.query

    def recording(graph, text, *arguments, **options):
        run.append(text)
        return query(graph, text, *arguments, **options)

    monkeypatch.setattr(Graph, "query", recording)
    read_model(corpus_union)
    files = [prepared(path) for path in documentation_queries()]
    assert all(any(text is file for file in files) for text in run)
    assert all(any(text is file for text in run) for file in files)


def test_named_elements_outside_a_package_have_a_page_and_html_in_text_is_escaped(
    project,  # noqa: F811
    library,
    monkeypatch,
    capsys,
):
    monkeypatch.setenv(VARIABLE, str(library))
    (project / "pump.sysml").write_text(
        "part def Buffer { doc /* Holds Array<U32> frames. */ }\n"
        "requirement <'R-1'> r1 { doc /* The buffer shall hold <script>x</script>. */ }\n",
        encoding="utf-8",
    )
    assert main(INIT) == 0
    commit(project)
    capsys.readouterr()
    assert main(["docs", "main", "--output", "site"]) == 0
    assert capsys.readouterr().out == "wrote 4 pages of refs/heads/main to site\n"
    site = project / "site"
    index = (site / "index.md").read_text(encoding="utf-8")
    assert "- [Elements outside a package](<unpackaged.md>): 2" in index
    assert "The model holds no package." in index
    unpackaged = rows((site / "unpackaged.md").read_text(encoding="utf-8"))
    assert unpackaged["Buffer"] == (
        "| Buffer | PartDefinition | none | none | Holds Array&#60;U32&#62; frames. | none |"
    )
    assert "The buffer shall hold &#60;script&#62;x&#60;/script&#62;." in unpackaged["r1"]
    text = "".join(
        path.read_text(encoding="utf-8") for path in site.rglob("*.md") if path.name != "views.md"
    )
    assert "<script" not in text and "<U32" not in text
    assert not (site / "packages").exists()
