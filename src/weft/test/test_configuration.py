"""Reading a project's Weft configuration (decision 0009)."""

import gc
import re
import shutil
import subprocess
import weakref

import pytest

from weft.adapters import DICTIONARY_CLASSES
from weft.configuration import (
    MINTED_KINDS,
    Configuration,
    ConfigurationError,
    ConfiguredIntent,
    ConfiguredSource,
    ModelSettings,
    RecordedRef,
    is_ref_name,
    parse_configuration,
    read_configuration,
)
from weft.test._checkout import needs_checkout
from weft.test._model import FPRIME, MODEL


def write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def test_the_pump_models_configuration_names_every_base():
    configuration = read_configuration(MODEL / "weft.toml")
    assert configuration.project_base() == "https://example.org/pump-system/"
    assert set(configuration.library_bases) == {"PumpLibrary"}


@needs_checkout
def test_the_fprime_models_configuration_names_every_base():
    configuration = read_configuration(FPRIME / "weft.toml")
    assert configuration.project_base() == "https://example.org/weft/fprime-comccsds/"
    assert configuration.library_bases == {
        "FprimeDictionary": "https://example.org/weft/fprime-dictionary/",
        "Fw": "https://example.org/weft/fprime-fw/",
        "Svc": "https://example.org/weft/fprime-svc/",
        "Svc::Ccsds": "https://example.org/weft/fprime-svc-ccsds/",
    }
    assert configuration.repository_iri() == "https://github.com/zwelz3/weft"
    assert configuration.refs == (
        RecordedRef("branch", "main", current=True),
        RecordedRef("tag", "fprime-base", "d0263f6b3384bee50c075cdbe9bf1fb0f1c78f1f"),
        RecordedRef("tag", "fprime-capture", "ddb32e50a9eb3e6d3bdd36fbb1250ba5d5bd2e5c"),
        RecordedRef("tag", "fprime-measurement", "687a4990e519ae3f5cb504b4e0738add02ddaf4a"),
        RecordedRef("tag", "fprime-withheld", "ddb32e50a9eb3e6d3bdd36fbb1250ba5d5bd2e5c"),
    )
    paired = {source.name: source.ref for source in configuration.sources}
    assert paired == {
        "dictionary-fa2fe56": "fprime-capture",
        "dictionary-fprime-measurement": "fprime-measurement",
        "dictionary-fbdc473": "fprime-base",
        "test-inventory-433db6e": "main",
        "test-inventory-fprime-measurement": "fprime-measurement",
        "test-inventory-fbdc473": "fprime-base",
        "test-inventory-fbdc473-fprime-capture": "fprime-capture",
        "test-results-fa2fe56": None,
    }
    assert configuration.intents == (ConfiguredIntent("verification-task"),)


def test_a_library_packages_file_combines_with_the_projects(tmp_path):
    project = write(tmp_path / "weft.toml", '[project]\nbase = "https://example.org/p/"\n')
    library = write(
        tmp_path / "library.toml", '[library-package."A::B"]\nbase = "https://example.org/b#"\n'
    )
    configuration = read_configuration(project, library)
    assert configuration == Configuration(
        "https://example.org/p/", {"A::B": "https://example.org/b#"}
    )


def test_with_no_file_no_base_is_configured():
    with pytest.raises(ConfigurationError, match=r"^project\.base is not set"):
        read_configuration().project_base()
    with pytest.raises(ConfigurationError, match=r'^library-package\."A"\.base is not set'):
        read_configuration().library_base("A")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('[project]\nbase = "pump-system/"\n', "must be an absolute IRI"),
        ('[project]\nbase = "C:/models/"\n', "must be an absolute IRI"),
        ('[project]\nbase = "https:/"\n', "must be an absolute IRI"),
        ('[project]\nbase = "https://example.org/<x>/"\n', "must be an absolute IRI"),
        ('[project]\nbase = "https://example.org/a b/"\n', "must be an absolute IRI"),
        ('[project]\nbase = "https://example.org/p"\n', "ending in '/' or '#'"),
        ("[project]\n", r"project\.base is not set"),
        (
            '[project]\nbase = "https://example.org/p/"\n'
            'requirement_mint_pattern = "{base}requirement/{short_name}"\n',
            r"unknown keys \['requirement_mint_pattern'\]",
        ),
        ('[pump-system]\nbase = "https://example.org/p/"\n', r"unknown tables \['pump-system'\]"),
        ("[project\n", "Expected"),
    ],
)
def test_a_malformed_file_is_refused(tmp_path, text, message):
    with pytest.raises(ConfigurationError, match=message):
        read_configuration(write(tmp_path / "weft.toml", text))


def test_non_utf8_configuration_names_the_unreadable_file(tmp_path):
    project = write(tmp_path / "weft.toml", "")
    library = tmp_path / "library.toml"
    library.write_bytes(b"# \xff")

    with pytest.raises(ConfigurationError) as caught:
        read_configuration(project, library)

    assert caught.value.problems == (f"{library}: not valid UTF-8",)


def test_a_byte_order_mark_before_a_configuration_is_not_read(tmp_path):
    text = '[project]\nbase = "https://example.org/p/"\n'
    marked = tmp_path / "marked.toml"
    marked.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))

    assert read_configuration(marked) == read_configuration(write(tmp_path / "weft.toml", text))


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "latin-1"])
def test_a_configuration_in_another_encoding_is_refused_by_its_path(tmp_path, encoding):
    path = tmp_path / "weft.toml"
    path.write_bytes('[project]\nbase = "https://example.org/caf\u00e9/"\n'.encode(encoding))
    hint = "; it begins with a UTF-16 byte order mark, so save it as UTF-8"

    with pytest.raises(ConfigurationError) as caught:
        read_configuration(path)

    assert caught.value.problems == (
        f"{path}: not valid UTF-8{hint if encoding == 'utf-16' else ''}",
    )


def test_two_project_bases_are_refused(tmp_path):
    first = write(tmp_path / "a.toml", '[project]\nbase = "https://example.org/a/"\n')
    second = write(tmp_path / "b.toml", '[project]\nbase = "https://example.org/b/"\n')
    with pytest.raises(ConfigurationError, match="set in another file"):
        read_configuration(first, second)


def test_two_bases_for_one_library_package_are_refused(tmp_path):
    first = write(tmp_path / "a.toml", '[library-package.L]\nbase = "https://example.org/a/"\n')
    second = write(tmp_path / "b.toml", '[library-package.L]\nbase = "https://example.org/b/"\n')
    with pytest.raises(ConfigurationError, match="differs from its value in another file"):
        read_configuration(first, second)


def test_a_key_kind_names_the_base_its_keys_resolve_under(tmp_path):
    path = write(tmp_path / "weft.toml", '[key-kind.issue]\nbase = "https://example.org/i/"\n')
    assert read_configuration(path).key_base("issue") == "https://example.org/i/"


def test_an_unconfigured_key_kind_names_the_setting():
    with pytest.raises(ConfigurationError, match=r'^key-kind\."jira"\.base is not set'):
        read_configuration().key_base("jira")


@pytest.mark.parametrize("kind", ['"1st"', '"a:b"', '"a b"'])
def test_a_key_kind_outside_the_name_pattern_is_refused(tmp_path, kind):
    path = write(tmp_path / "weft.toml", f'[key-kind.{kind}]\nbase = "https://example.org/i/"\n')
    with pytest.raises(ConfigurationError, match="do not match"):
        read_configuration(path)


def test_a_key_kind_states_that_its_keys_hold_pytest_node_ids(tmp_path):
    path = write(
        tmp_path / "weft.toml",
        '[key-kind.test]\nbase = "https://example.org/t/"\nidentifier = "pytest-node-id"\n'
        '[key-kind.issue]\nbase = "https://example.org/i/"\n',
    )
    configuration = read_configuration(path)
    assert configuration.key_identifiers == {"test": "pytest-node-id"}
    assert configuration.key_base("test") == "https://example.org/t/"


@pytest.mark.parametrize(
    ("table", "message"),
    [
        ('identifier = "junit"', r'key-kind\."test"\.identifier must be one of'),
        ("identifier = 1", r'key-kind\."test"\.identifier must be one of'),
        ('form = "pytest-node-id"', r"unknown keys \['form'\]"),
    ],
)
def test_an_identifier_form_weft_does_not_define_is_refused(tmp_path, table, message):
    path = write(
        tmp_path / "weft.toml", f'[key-kind.test]\nbase = "https://example.org/t/"\n{table}\n'
    )
    with pytest.raises(ConfigurationError, match=message):
        read_configuration(path)


def test_two_identifier_forms_for_one_key_kind_are_refused(tmp_path):
    table = '[key-kind.test]\nbase = "https://example.org/t/"\n'
    first = write(tmp_path / "a.toml", table + 'identifier = "pytest-node-id"\n')
    second = write(tmp_path / "b.toml", table)
    with pytest.raises(ConfigurationError, match=r'key-kind\."test"\.identifier differs'):
        read_configuration(first, second)


def test_a_library_package_table_takes_no_identifier_form(tmp_path):
    path = write(
        tmp_path / "weft.toml",
        '[library-package.L]\nbase = "https://example.org/l/"\nidentifier = "pytest-node-id"\n',
    )
    with pytest.raises(ConfigurationError, match=r"unknown keys \['identifier'\]"):
        read_configuration(path)


def test_two_bases_for_one_key_kind_are_refused(tmp_path):
    first = write(tmp_path / "a.toml", '[key-kind.issue]\nbase = "https://example.org/a/"\n')
    second = write(tmp_path / "b.toml", '[key-kind.issue]\nbase = "https://example.org/b/"\n')
    with pytest.raises(ConfigurationError, match=r'key-kind\."issue"\.base differs'):
        read_configuration(first, second)


HASH = "0123456789abcdef0123456789abcdef01234567"
PROJECT = '[project]\nbase = "https://example.org/p/"\n'


def test_a_project_records_its_repository_branches_and_baseline_tags(tmp_path):
    path = write(
        tmp_path / "weft.toml",
        '[project]\nbase = "https://example.org/p/"\nrepository = "https://example.org/p.git"\n'
        f'[branch.main]\ncurrent = true\n[branch."feature/x"]\n[tag.v1]\ncommit = "{HASH}"\n',
    )
    configuration = read_configuration(path)
    assert configuration.repository_iri() == "https://example.org/p.git"
    assert configuration.refs == (
        RecordedRef("branch", "feature/x"),
        RecordedRef("branch", "main", current=True),
        RecordedRef("tag", "v1", HASH),
    )
    assert configuration.current_ref().full_name == "refs/heads/main"
    assert [ref.full_name for ref in configuration.refs][2] == "refs/tags/v1"


def test_an_unset_repository_and_no_recorded_ref_name_what_is_missing():
    with pytest.raises(ConfigurationError, match=r"^project\.repository is not set"):
        read_configuration().repository_iri()
    with pytest.raises(ConfigurationError, match="no recorded ref is marked current"):
        read_configuration().current_ref()
    unmarked = Configuration("https://example.org/p/", refs=(RecordedRef("branch", "main"),))
    with pytest.raises(ConfigurationError, match="no recorded ref is marked current"):
        unmarked.current_ref()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (f"{PROJECT}[tag.v1]\ncurrent = true\n", r'tag\."v1"\.commit must be the full'),
        (f'{PROJECT}[tag.v1]\ncommit = "0123abc"\ncurrent = true\n', r'tag\."v1"\.commit'),
        (f'{PROJECT}[tag.v1]\ncommit = "{HASH.upper()}"\ncurrent = true\n', r"tag\."),
        (
            f'{PROJECT}[branch.main]\ncommit = "{HASH}"\ncurrent = true\n',
            r"branch\.\"main\" has unknown keys \['commit'\]",
        ),
        (
            f'{PROJECT}[branch.main]\ncurrent = "yes"\n',
            r'branch\."main"\.current must be a boolean',
        ),
        (f"{PROJECT}[branch.main]\n[branch.next]\n", "marked by: none"),
        (
            f"{PROJECT}[branch.main]\ncurrent = true\n"
            f'[tag.v1]\ncommit = "{HASH}"\ncurrent = true\n',
            r'marked by: branch\."main"\.current, tag\."v1"\.current',
        ),
        (f"branch = 1\n{PROJECT}", "branch must be a table"),
        (f"{PROJECT}[branch]\nmain = 1\n", r'branch\."main" must be a table'),
        (
            '[project]\nbase = "https://example.org/p/"\nrepository = "p.git"\n',
            r"project\.repository must be an absolute IRI",
        ),
        ("[branch.main]\ncurrent = true\n", "belong in the file that holds the project table"),
        *(
            (f'{PROJECT}[branch."{name}"]\ncurrent = true\n', rf'branch\."{escaped}" does not name')
            for name, escaped in (
                ("main~1", "main~1"),
                ("main^", r"main\^"),
                ("main@{1}", r"main@\{1\}"),
                ("HEAD", "HEAD"),
                ("-main", "-main"),
                ("a..b", r"a\.\.b"),
                ("main.lock", r"main\.lock"),
                ("feature/", "feature/"),
            )
        ),
        (
            f'{PROJECT}[tag."v1:x"]\ncommit = "{HASH}"\ncurrent = true\n',
            r'tag\."v1:x" does not name a tag',
        ),
    ],
)
def test_a_malformed_ref_or_repository_is_refused(tmp_path, text, message):
    with pytest.raises(ConfigurationError, match=message):
        read_configuration(write(tmp_path / "weft.toml", text))


UNSTABLE_REF_NAME = "HEAD"
"""git refuses it as a branch; git 2.43 creates it as a tag, and git 2.56 refuses it."""

REF_NAMES = (
    "main",
    "feature/x",
    "@",
    "x/@",
    "a@b",
    "HEAD",
    "-x",
    "",
    "main~1",
    "main^",
    "main@{1}",
    "@{",
    "a..b",
    ".x",
    "a/.b",
    "x.",
    "a/.",
    "x.lock",
    "a.lock/b",
    "x/",
    "/x",
    "a//b",
    "a b",
    "a\tb",
    "a\x7fb",
    "a:b",
    "a?b",
    "a*b",
    "a[b",
    "a\\b",
    "\u00e9",
)


GIT_SETTINGS = (
    "-c",
    "user.name=Weft tests",
    "-c",
    "user.email=tests@example.org",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "tag.gpgsign=false",
)


def git(directory, *arguments):
    return subprocess.run(
        ["git", "-C", str(directory), *GIT_SETTINGS, *arguments], capture_output=True, check=False
    ).returncode


@pytest.mark.parametrize("table", ["branch", "tag"])
def test_a_ref_name_is_accepted_exactly_when_git_creates_it(tmp_path, table):
    if shutil.which("git") is None:
        pytest.skip("git is not on the path")
    git(tmp_path, "init", "-q")
    git(tmp_path, "symbolic-ref", "HEAD", "refs/heads/weft-tests")
    assert git(tmp_path, "commit", "-q", "--allow-empty", "-m", "Empty") == 0
    for name in REF_NAMES:
        created = git(tmp_path, table, "--", name) == 0
        if created:
            git(tmp_path, table, "-d", "--", name)
        assert is_ref_name(name) == (created and name != UNSTABLE_REF_NAME), name


SOURCES = f"""{PROJECT}shapes = ["policy/*.ttl", "shapes/project.ttl"]

[source.tests-v1]
adapter = "test-inventory"
path = "data/tests.csv"
ref = "v1"

[source.dictionary-main]
adapter = "dictionary"
path = "data/dictionary.csv"
ref = "refs/heads/main"
at = "{HASH}"

[source.results]
adapter = "test-results"
path = "data/results.xml"
at = "{HASH}"
tested-commit = "{"b" * 40}"

[source.issues-main]
adapter = "issues"
path = "data/issues.csv"
ref = "main"

[source.tickets-main]
adapter = "issues"
path = "data/tickets.csv"
ref = "main"
kind = "ticket"

[key-kind.ticket]
base = "https://example.org/p/ticket/"
"""


def test_a_project_names_its_source_holons_and_its_policy_shapes(tmp_path):
    configuration = read_configuration(write(tmp_path / "weft.toml", SOURCES))
    assert configuration.shapes == ("policy/*.ttl", "shapes/project.ttl")
    assert configuration.sources == (
        ConfiguredSource(
            "dictionary-main", "dictionary", "data/dictionary.csv", "refs/heads/main", HASH
        ),
        ConfiguredSource("issues-main", "issues", "data/issues.csv", "main", kind="issue"),
        ConfiguredSource("results", "test-results", "data/results.xml", None, HASH, "b" * 40),
        ConfiguredSource("tests-v1", "test-inventory", "data/tests.csv", "v1"),
        ConfiguredSource("tickets-main", "issues", "data/tickets.csv", "main", kind="ticket"),
    )
    main = RecordedRef("branch", "main", current=True)
    assert configuration.sources[0].names(main)
    assert not configuration.sources[3].names(main)
    assert configuration.sources[4].names(main)
    assert read_configuration(write(tmp_path / "plain.toml", PROJECT)).sources == ()


@pytest.mark.parametrize("value", ["models/intents", "", "/absolute", "../outside"])
def test_the_reader_keeps_an_intents_string_without_checking_it_as_a_path(value):
    text = f'{PROJECT}intents = "{value}"\n'
    assert parse_configuration(("weft.toml", text)).intents_directory == value
    assert parse_configuration(("weft.toml", PROJECT)).intents_directory is None


@pytest.mark.parametrize("value", ["1", "true", '["intents"]'])
def test_an_intents_value_that_is_not_a_string_is_refused(value):
    with pytest.raises(ConfigurationError, match=r"^weft\.toml: project\.intents must be a str"):
        parse_configuration(("weft.toml", f"{PROJECT}intents = {value}\n"))


def source(**keys):
    return PROJECT + "[source.s]\n" + "".join(f'{key} = "{value}"\n' for key, value in keys.items())


def test_the_key_kinds_a_dictionary_mints_under_are_its_kind_column_values():
    assert set(MINTED_KINDS["dictionary"]) == set(DICTIONARY_CLASSES)


def test_an_issue_snapshots_key_kind_is_refused_only_beside_a_source_that_mints_under_its_base():
    text = (
        source(adapter="issues", path="i.csv", ref="main", kind="test")
        + '[key-kind.test]\nbase = "https://example.org/p/test/"\n'
        + '[source.results]\nadapter = "test-results"\npath = "r.xml"\n'
        + f'at = "{HASH}"\ntested-commit = "{HASH}"\n'
    )
    with pytest.raises(ConfigurationError, match="under which the test-results source"):
        parse_configuration(("weft.toml", text))
    alone = source(adapter="issues", path="i.csv", ref="main", kind="test")
    configuration = parse_configuration(
        ("weft.toml", alone + '[key-kind.test]\nbase = "https://example.org/p/test/"\n')
    )
    assert [found.kind for found in configuration.sources] == ["test"]
    hashes = (
        source(adapter="issues", path="i.csv", ref="main", kind="change")
        + '[key-kind.change]\nbase = "https://example.org/p/commit/"\n'
        + '[key-kind.commit]\nbase = "https://example.org/p/commit/"\n'
        + '[source.results]\nadapter = "test-results"\npath = "r.xml"\n'
        + f'at = "{HASH}"\ntested-commit = "{HASH}"\n'
    )
    with pytest.raises(ConfigurationError, match="is the base of the key kind 'commit'"):
        parse_configuration(("weft.toml", hashes))


def test_an_issue_snapshots_key_kind_may_take_its_base_from_another_file():
    tickets = 'kind = "ticket"\n'
    project = source(adapter="issues", path="i.csv", ref="main") + tickets
    library = '[key-kind.ticket]\nbase = "https://example.org/p/ticket/"\n'
    configuration = parse_configuration(("weft.toml", project), ("library.toml", library))
    assert [source.kind for source in configuration.sources] == ["ticket"]
    unconfigured = parse_configuration(
        ("weft.toml", source(adapter="issues", path="i.csv", ref="main"))
    )
    assert [source.kind for source in unconfigured.sources] == ["issue"]


INTENTS = f"""{SOURCES}
[branch.main]
current = true

[intent.verification-task]
closed = ["tests-v1"]

[intent.review]
"""


def test_a_project_names_the_intents_it_offers_and_closes_a_source_holons_input(tmp_path):
    configuration = read_configuration(write(tmp_path / "weft.toml", INTENTS))
    assert configuration.intents == (
        ConfiguredIntent("review"),
        ConfiguredIntent("verification-task", ("tests-v1",)),
    )
    assert read_configuration(write(tmp_path / "plain.toml", SOURCES)).intents == ()


SOURCE_NAMES = ["dictionary-main", "issues-main", "results", "tests-v1", "tickets-main"]
"""The names of the source tables of ``INTENTS``."""


def closing(*names):
    return INTENTS.replace('["tests-v1"]', "[" + ", ".join(f'"{name}"' for name in names) + "]")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            closing("main"),
            r'^.*weft\.toml: intent\."verification-task"\.closed names the recorded ref '
            r"'main'; the input that reads the selected ref's version holon cannot be closed; "
            rf"the source tables of this file are {re.escape(str(SOURCE_NAMES))}$",
        ),
        (closing("refs/heads/main"), r'intent\."verification-task"\.closed names the recorded'),
        (
            closing("other"),
            r"names 'other', which no source table of this file names; "
            rf"the source tables of this file are {re.escape(str(SOURCE_NAMES))}$",
        ),
        (
            PROJECT + '[intent.verification-task]\nclosed = ["other"]\n',
            r"names 'other', which no source table of this file names; "
            r"this file has no source table$",
        ),
        (
            PROJECT + '[branch.main]\n\n[intent.verification-task]\nclosed = ["main"]\n',
            r"cannot be closed; this file has no source table$",
        ),
        (INTENTS.replace('closed = ["tests-v1"]', 'closed = "tests-v1"'), r"must be a list"),
        (INTENTS.replace("closed =", "open ="), r"has unknown keys \['open'\]"),
        (INTENTS + "[intent]\nx = 1\n", r'intent\."x" must be a table'),
        (INTENTS.replace("[intent.review]", '[intent.""]'), "has an empty name"),
        ("intent = 1\n" + PROJECT, "intent must be a table"),
    ],
)
def test_a_malformed_intent_or_a_closed_version_input_is_refused(tmp_path, text, message):
    with pytest.raises(ConfigurationError, match=message):
        read_configuration(write(tmp_path / "weft.toml", text))


def test_intents_belong_in_the_file_that_holds_the_project(tmp_path):
    project = write(tmp_path / "weft.toml", PROJECT)
    packages = write(tmp_path / "packages.toml", "[intent.verification-task]\n")
    with pytest.raises(ConfigurationError, match="belong in the file that holds the project"):
        read_configuration(project, packages)


def test_a_document_read_from_git_is_named_in_its_errors():
    document = ("0123:models/weft.toml", '[project]\nbase = "relative/"\n')
    with pytest.raises(ConfigurationError, match=r"^0123:models/weft\.toml: project\.base"):
        parse_configuration(document)
    assert parse_configuration(("x", SOURCES)).project_base() == "https://example.org/p/"


INVENTORY = {"adapter": "test-inventory", "path": "data/tests.csv", "ref": "main"}
RESULTS = {"adapter": "test-results", "path": "r.xml", "at": HASH, "tested-commit": HASH}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (source(**INVENTORY, flavor="x"), r'source\."s" has unknown keys \[\'flavor\'\]'),
        (
            source(**INVENTORY, kind="issue"),
            r'^.*weft\.toml: source\."s"\.kind is set for a test-inventory; only an issues '
            r"source names the key kind of its keys$",
        ),
        (source(**RESULTS, kind="test"), r'source\."s"\.kind is set for a test-results'),
        (
            source(adapter="issues", path="i.csv", ref="main", kind="2nd"),
            r'source\."s"\.kind must name a key kind, which matches .*, not \'2nd\'',
        ),
        (
            PROJECT + '[source.s]\nadapter = "issues"\npath = "i.csv"\nref = "main"\nkind = 1\n',
            r'source\."s"\.kind must name a key kind, which matches .*, not 1$',
        ),
        (
            source(adapter="issues", path="i.csv", ref="main", kind="test")
            + '[key-kind.test]\nbase = "https://example.org/p/test/"\n'
            + 'identifier = "pytest-node-id"\n',
            r'^.*weft\.toml: source\."s"\.kind names the key kind \'test\', whose identifier is '
            r"pytest-node-id; an issue snapshot's keys resolve as written, and the model's keys "
            r"of that kind do not$",
        ),
        (
            source(adapter="issues", path="i.csv", ref="main", kind="check")
            + '[key-kind.check]\nbase = "https://example.org/p/test/"\n'
            + '[key-kind.test]\nbase = "https://example.org/p/test/"\n'
            + '[source.tests]\nadapter = "test-inventory"\npath = "t.csv"\nref = "main"\n',
            r'^.*weft\.toml: source\."s"\.kind names the key kind \'check\', whose base '
            r"https://example\.org/p/test/ is the base of the key kind 'test', under which the "
            r"test-inventory source 'tests' mints its records$",
        ),
        (
            source(adapter="issues", path="i.csv", ref="main", kind="ticket"),
            r'^.*weft\.toml: source\."s"\.kind names the key kind \'ticket\', and '
            r'key-kind\."ticket"\.base is not set$',
        ),
        (source(**{**INVENTORY, "adapter": "jira"}), r'source\."s"\.adapter must be one of'),
        (
            source(adapter="issues", path="data/issues.csv"),
            r'source\."s"\.ref must name the recorded ref a issues source is paired with',
        ),
        (
            source(adapter="issues", path="i.csv", ref="main", **{"tested-commit": HASH}),
            r'source\."s"\.tested-commit is set for a issues',
        ),
        (source(**{**INVENTORY, "path": "/data/tests.csv"}), r'source\."s"\.path must be'),
        (source(**{**INVENTORY, "path": "data/../tests.csv"}), r'source\."s"\.path must be'),
        (source(**{**INVENTORY, "path": "data\\\\tests.csv"}), r'source\."s"\.path must be'),
        (source(**{**INVENTORY, "path": "data//tests.csv"}), r'source\."s"\.path must be'),
        (
            source(adapter="dictionary", path="d.csv"),
            r'source\."s"\.ref must name the recorded ref',
        ),
        (source(**{**INVENTORY, "ref": "main~1"}), r'source\."s"\.ref must name'),
        (source(**{**INVENTORY, "ref": "refs/heads/"}), r'source\."s"\.ref must name'),
        (source(**INVENTORY, at="0123abc"), r'source\."s"\.at must be the full lowercase hash'),
        (source(**INVENTORY, **{"tested-commit": HASH}), r'source\."s"\.tested-commit is set'),
        (source(**RESULTS, ref="main"), r'source\."s"\.ref is set for a test-results'),
        (
            source(**{k: v for k, v in RESULTS.items() if k != "at"}),
            r'source\."s"\.at is not set',
        ),
        (
            source(**{k: v for k, v in RESULTS.items() if k != "tested-commit"}),
            r'source\."s"\.tested-commit must be the full',
        ),
        ("source = 1\n" + PROJECT, "source must be a table"),
        (PROJECT + "[source]\ns = 1\n", r'source\."s" must be a table'),
        (PROJECT + '[source.""]\nadapter = "test-results"\n', "has an empty name"),
        (source(**RESULTS)[len(PROJECT) :], "belong in the file that holds the project"),
        (PROJECT + 'shapes = "policy/*.ttl"\n', r"project\.shapes must be a list"),
        (
            PROJECT + 'shapes = ["policy/**/*.ttl"]\n',
            r"project\.shapes must be a /-separated pattern",
        ),
        (PROJECT + 'shapes = ["../policy.ttl"]\n', r"project\.shapes must be"),
    ],
)
def test_a_malformed_source_or_shape_pattern_is_refused(tmp_path, text, message):
    with pytest.raises(ConfigurationError, match=message):
        read_configuration(write(tmp_path / "weft.toml", text))


MODEL_TABLE = PROJECT + '[model]\nsources = ["*.sysml", "parts/*.sysml"]\nprofile = true\n'


def test_the_model_table_states_the_sources_and_the_profile(tmp_path):
    configuration = read_configuration(write(tmp_path / "weft.toml", MODEL_TABLE))
    assert configuration.model == ModelSettings(("*.sysml", "parts/*.sysml"), True)


def test_a_configuration_without_a_model_table_states_no_model_settings(tmp_path):
    assert read_configuration(write(tmp_path / "weft.toml", PROJECT)).model is None
    stated = read_configuration(write(tmp_path / "weft.toml", PROJECT + "[model]\n")).model
    assert stated == ModelSettings((), False)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("model = 1\n" + PROJECT, "model must be a table"),
        (PROJECT + "[model]\nroot = 'x'\n", r"model has unknown keys \['root'\]"),
        (PROJECT + "[model]\nsources = '*.sysml'\n", "model.sources must be a list of patterns"),
        (
            PROJECT + "[model]\nsources = ['**/*.sysml']\n",
            r"model\.sources must be a /-separated pattern relative to the project's root "
            r"directory and without \*\*",
        ),
        (PROJECT + "[model]\nsources = ['../a.sysml']\n", r"model\.sources must be"),
        (PROJECT + "[model]\nprofile = 'yes'\n", r"model\.profile must be a boolean"),
    ],
)
def test_a_malformed_model_table_is_refused(tmp_path, text, message):
    with pytest.raises(ConfigurationError, match=message):
        read_configuration(write(tmp_path / "weft.toml", text))


def test_the_model_table_belongs_in_the_file_that_holds_the_project(tmp_path):
    project = write(tmp_path / "weft.toml", PROJECT)
    packages = write(tmp_path / "packages.toml", "[model]\nprofile = true\n")
    with pytest.raises(
        ConfigurationError, match="the model table belongs in the file that holds the project"
    ):
        read_configuration(project, packages)


def test_every_problem_of_a_configuration_is_reported_in_one_error():
    text = (
        "[project]\n"
        'base = "relative/"\n'
        'repository = "not an iri"\n'
        'shapes = ["policy/**"]\n'
        "[model]\n"
        "profile = 1\n"
        "[branch.main]\n"
        'current = "yes"\n'
        "[tag.v1]\n"
        'commit = "abc"\n'
        "[source.tests]\n"
        'adapter = "spreadsheet"\n'
        'path = "/absolute"\n'
        "[intent.review]\n"
        'closed = ["absent"]\n'
        '[key-kind."a b"]\n'
        "[pump]\n"
    )
    with pytest.raises(ConfigurationError) as raised:
        parse_configuration(("weft.toml", text))
    problems = raised.value.problems
    assert str(raised.value) == "\n".join(problems)
    assert all(problem.startswith("weft.toml: ") for problem in problems)
    for fragment in (
        "unknown tables ['pump']",
        "project.base must be an absolute IRI",
        "project.repository must be an absolute IRI",
        "project.shapes must be a /-separated pattern",
        "model.profile must be a boolean",
        'branch."main".current must be a boolean',
        'tag."v1".commit must be the full lowercase hash',
        'source."tests".adapter must be one of',
        'source."tests".path must be a /-separated path',
        "intent.\"review\".closed names 'absent'",
        'key-kind."a b".base is not set',
        "key kinds ['a b'] do not match",
    ):
        assert len([problem for problem in problems if fragment in problem]) == 1, fragment
    assert len(problems) == 12


def test_the_problems_of_every_document_are_reported_in_one_error():
    with pytest.raises(ConfigurationError) as raised:
        parse_configuration(("a.toml", "[project]\n"), ("b.toml", "= broken"), ("c.toml", PROJECT))
    first, second, third = raised.value.problems
    assert first == "a.toml: project.base is not set"
    assert second.startswith("b.toml: ")
    assert third == "c.toml: project.base is set in another file"


def test_a_source_that_is_no_table_is_the_only_problem_of_an_intent_that_closes_one():
    text = "source = 5\n" + PROJECT + '[intent.review]\nclosed = ["tests"]\n'
    with pytest.raises(ConfigurationError) as raised:
        parse_configuration(("weft.toml", text))
    assert raised.value.problems == ("weft.toml: source must be a table",)


def test_a_key_kind_that_is_no_table_and_an_unknown_identifier_form_are_reported_together():
    text = (
        '[key-kind]\nissue = 3\n[key-kind.test]\nbase = "https://example.org/t/"\n'
        'identifier = "classname"\n'
    )
    with pytest.raises(ConfigurationError) as raised:
        parse_configuration(("weft.toml", text))
    assert raised.value.problems == (
        'weft.toml: key-kind."issue" must be a table',
        "weft.toml: key-kind.\"test\".identifier must be one of ['pytest-node-id'], "
        "not 'classname'",
    )


def test_a_refused_configuration_keeps_no_frame_of_its_caller():
    class Held:
        pass

    def refused():
        held = Held()
        with pytest.raises(ConfigurationError):
            parse_configuration(("weft.toml", "[project]\nbase = 3\n"))
        return weakref.ref(held)

    gc.collect()
    gc.disable()
    try:
        assert refused()() is None
    finally:
        gc.enable()


def test_one_problem_is_the_whole_message():
    with pytest.raises(ConfigurationError) as raised:
        parse_configuration(("weft.toml", "[project]\n"))
    assert str(raised.value) == "weft.toml: project.base is not set"
    assert raised.value.problems == ("weft.toml: project.base is not set",)
