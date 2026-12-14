# 0022. A test result is a node of its own, and a test key can hold a pytest node ID

- Status: proposed 2026-12-13, with every numbered choice under Decisions for the maintainer at its default (for [zwelz3/weft#115](https://github.com/zwelz3/weft/issues/115))
- Date: 2026-12-13
- Precedent: the maintainer's decision of 2026-12-07 (direction review, W5) to decide a result node before R7.2 is built and to align decision 0013's test key with what the adapter mints
- Amends: [0013](0013-trace-metadata.md), by the rule that resolves a key whose kind states an identifier form (Amendment of decision 0013)

## Context

`weft.adapters.read_test_results` reads a JUnit XML report of one run. Through graph contract 0.13.2 it put the outcome on the test (`tst:outcome`) and linked the test to the commit the run tested (`tst:ranAt`). The union of two reports' graphs therefore gave a test two outcomes and two commits with nothing that pairs them, and "latest" had nothing to compare. R7.2's verification status intent holds the latest result of each test of a verification case, and R5.3 records each test's latest outcome and the commit it ran at.

A test has three names in a project that uses pytest. A person writes the node ID that pytest prints, `pump/test_mass.py::test_dry_mass`, and decision 0013's example is one. pytest's JUnit XML report names the same test by two attributes, `classname="pump.test_mass"` and `name="test_dry_mass"`, and `read_test_results` mints the test from `{classname}.{name}`. The pytest plugin of [zwelz3/weft#166](https://github.com/zwelz3/weft/pull/166) writes the test inventory in the same form, so the inventory and a report mint one IRI. The model's key resolved to another: `{base}pump%2Ftest_mass%2Epy%3A%3Atest_dry_mass` against `{base}pump%2Etest_mass%2Etest_dry_mass`. A report could not say that a test a requirement names exists, or what its latest result is.

Two models written against Weft hold test keys today. The model of Weft on the branch `claude/busy-gauss-gt7wiq-weft-model` (commit `690fe48`) holds 223 distinct `test:` keys, and the model of holonic on holonic's branch `claude/busy-gauss-gt7wiq-model` (commit `0957c2c`) holds 193. Every one of the 416 is a pytest node ID, because each project's specification already names its tests that way (`src/weft/test/test_pins.py::test_toolkit_and_library_pins_agree`). The profile corpus in `models/profile-corpus/` holds three, also node IDs. The F Prime stand-in names GoogleTest tests as GoogleTest's report does (`OffNominal.BufferAsyncIngressDrop`), so its keys, its inventory, and its report already share one identifier.

### The rule of pytest's JUnit XML report

The rule was read from pytest 9.2.0, the version in the development environment (`_pytest.junitxml.mangle_test_address`, `_pytest.junitxml._NodeReporter.record_testreport`, `_pytest.nodeid.NodeId.parse`).

1. The node ID is split at its first `::`. The text before it is the path, relative to pytest's root directory and separated by `/`.
2. The text after it is split at its first `[`. The part before the `[` is split at each `::` into names (classes, then the function). The part from the `[` on is the test's parameters and is not split.
3. In the path, each `/` is replaced by `.`, and then a final `.py` is removed.
4. The parameters are appended to the last name, in brackets.
5. `classname` is the path and every name but the last, joined by `.`, after the value of `--junit-prefix` when one is given. `name` is the last name, in which each character XML cannot hold is written as `#x` and its code point in hexadecimal.

`pump/test_mass.py::TestDry::test_mass[kg]` is therefore reported as `classname="pump.test_mass.TestDry" name="test_mass[kg]"`, and `read_test_results` mints the test from `pump.test_mass.TestDry.test_mass[kg]`.

Four properties of the rule bear on the decision.

- `junit_family` does not change the identifier. `xunit1` and `xunit2` both write `classname` and `name`.
- The path is the one in the node ID. pytest 9.2.0 gives a test file outside its root directory, named on the command line, a node ID with an empty path: run from `proj/nested` with `--rootdir .`, the arguments `../test_top.py` and an absolute path to `outside/test_out.py` are collected as `::test_plain` and `::test_out`. The report then holds `classname=""`, and the identifier is the name alone (`test_plain`), as `read_test_results` reads a test case without a class name. Two such files that define one function name have one node ID and one identifier. A directory outside the root directory given as the argument (`../../outside`) is collected relative to the argument, as `test_out.py::test_out`. A test file outside a package has the same form as one inside a package, because the rule reads the path and not the module name.
- The rule is total: it gives every node ID one identifier.
- The rule is not injective. A path separator, a `::`, and a `.` in a directory name all become `.`, so `a/b/test_x.py::test_one` and `a.b/test_x.py::test_one` have one identifier, as do `test_x.py::A::test_one` and `test_x/A.py::test_one`. The report cannot tell such tests apart either, so the collision is a property of the JUnit identifier and not of a mapping onto it.

A test that calls pytest's `record_xml_attribute` fixture with `classname` or `name` replaces the attribute in the report. The rule does not see that call.

### Measurement of the rule on two test suites

The rule was measured on the collected node IDs of Weft's suite at commit `794dd92` and of holonic's suite at commit `0957c2c`, the head of holonic's model branch, each collected with `-p no:cacheprovider -o addopts=""`.

| Suite | Collected node IDs | Parametrized | Distinct identifiers | Two node IDs with one identifier | Disagreements with `mangle_test_address` |
|---|---|---|---|---|---|
| Weft | 973 | 519 | 973 | 0 | 0 |
| holonic | 1,840 | 1,039 | 1,840 | 0 | 0 |

The rule is injective on both suites. Three of holonic's test modules gave no node ID, because the measuring environment lacks `nbformat` (`scripts/test_notebooks.py`) and `aiohttp` (`src/holonic/test/test_exceptions.py`, and `src/holonic/test/test_fuseki_integration.py`, which skips itself without it).

The same collection shows how many keys of each model name a collected test under the rule.

| Model | Distinct `test:` keys | Name a collected test | Name a parametrized function without its parameters | Name a class | Name a test of a module that was not collected |
|---|---|---|---|---|---|
| Weft | 223 | 192 | 31 | 0 | 0 |
| holonic | 193 | 88 | 17 | 81 | 7 |

A key that names a parametrized function (`...::test_a_malformed_report_or_commit_fails`) or a class (`...::TestCollectAuditTrail`) names a node that pytest collects tests under, and no single test. Neither identifier form gives such a key the IRI of a test, because the inventory and the report hold one row per test.

### What a JUnit XML report states about a run

JUnit XML records no commit, so `[source.<name>]` tables give a test report its `tested-commit` (decision 0010). A report can state a start time in a `timestamp` attribute. pytest writes one on its `testsuite` element, with a UTC offset (`2026-12-13T19:42:23.681156+00:00`). GoogleTest writes one on `testsuites`, on each `testsuite`, and on each `testcase`, in local time with no offset. The report written by hand for the F Prime stand-in, `data/fprime-comccsds/trace/test-results.xml`, has none. Its `tested-commit` is a commit of F Prime's repository, which is not in a clone of this one.

## Decision

### The result node

`read_test_results` mints one `tst:Result` for each test case of a report, and takes a fourth argument, the IRI that identifies the run. `weft.sources.read_source` passes the IRI of the report's source holon, `{project base}holon/source/{name}`, because one report is one run and one `[source.<name>]` table names one report.

| Term | Kind | Domain | Range | Emitted from |
|---|---|---|---|---|
| `tst:Result` | Class | | | Each test case of a report: `{run IRI}/result/{identifier}`, the test's identifier escaped as a name is |
| `tst:resultOf` | Object property | `tst:Result` | `tst:Test` | From the result to its test |
| `tst:outcome` | Datatype property | `tst:Result` | `xsd:string`, one of `"passed"`, `"failed"`, `"error"`, `"skipped"` | The test case's outcome, by the rule the adapter already applies |
| `tst:ranAt` | Object property | `tst:Result` | `tst:Commit` | From the result to the commit the run tested |
| `tst:startedAt` | Datatype property | `tst:Result` | `xsd:dateTime` | The `timestamp` of the test case, or without one that of the nearest element around it that has one, in UTC; absent when that value is not an ISO 8601 date and time with a UTC offset |

The test keeps its `tst:Test` type and its `tst:name` in the report's graph, and no longer carries `tst:outcome` or `tst:ranAt`. Each range was decided before the property is emitted (AGENTS.md rule 5): `tst:resultOf` and `tst:ranAt` are object properties and are never emitted with a literal.

A result is minted under its source holon's IRI and not under the `test` key kind's base. The project's base is a namespace the project controls (AGENTS.md rule 4). A key-kind base can name a namespace the project does not control, as `commit` does in `models/fprime-comccsds/weft.toml` (`https://github.com/nasa/fprime/commit/`). A test and a commit exist outside Weft and are named there. A result is a node Weft makes, so it is minted where the project mints.

Two reports of one test at two commits are two source holons. Each holds one result, the two results have different IRIs, and both link to one test IRI, so the union of the two graphs holds both and pairs each outcome with its commit. #115's acceptance criterion says that "the source holon holds two result nodes". This record reads it as the source holons of the two reports, because a source table names one file.

### Which result is the latest

A result is later than another result of the same test when its `tst:startedAt` is later. A result is a latest result of its test unless another result of the test is later. A result without a start time is neither later nor earlier than another result, so it is always a latest result. The latest results of a test are therefore the results with its greatest start time and the results without a start time, and every result of the test when none has a start time.

The rule is stated over the graph, so a report and an intent's query apply it without git. It can name more than one latest result: two runs that started in the same instant, or runs whose reports state no time, or a run with a start time and a run without one. A consumer then holds each of them with its commit, and none is chosen by an order that the data does not state.

### The identifier of a test in a trace key

A key in the model stays what a person writes. A `[key-kind.<kind>]` table can state the form of its identifiers:

```toml
[key-kind.test]
base = "https://example.org/pump-system/test/"
identifier = "pytest-node-id"
```

`pytest-node-id` is the one value. With it, the derivation reads an identifier of that kind as a pytest node ID when it holds `::` before its first `[`, or holds `::` and no `[`. It maps it by the rule above without a prefix (`weft.junit.junit_identifier`), and resolves the key to `{base}{identifier}` with the mapped identifier escaped. Every other identifier is resolved as written, so a key can also hold the report's identifier, which is the only form that carries a `--junit-prefix`. The report's identifier can hold `::` in its parameters (`pump.test_mass.test_dry[a::b]`) and is not mapped. A node ID whose path holds `[` (`pump[1]/test_mass.py::test_dry`) is not mapped either, and the gap analysis lists its key. A kind that states no form resolves every key as written, as decision 0013 states, so the F Prime model and every existing configuration are read as before.

The mapping applies to the keys of the model's trace metadata only (`weft.normative.resolve_trace_key`). An adapter mints a record from the identifier its file holds (`weft.normative.resolve_key`), because an inventory row and a report's test case already hold the report's identifier, and that identifier can hold a `/` inside a parameter.

The pytest plugin and the derivation call one function, so the inventory, the report, and the model's key give one IRI. The plugin refuses a run in which two collected tests have one identifier, and names both node IDs. `read_test_results` already refused a report that holds one identifier twice. One difference predates this record and stays: `read_test_results` strips the whitespace around a test case's `classname` and `name`, and the plugin does not, so an item of a custom collector whose name starts with a space has one IRI in the inventory and another in the report.

A key that names a class or a parametrized function without its parameters resolves to an IRI that no inventory row has. The gap analysis lists it (below).

### The report

For a ref paired with a test inventory, the Tests column gives each test that a `validatedBy` key names `inventoried` or `not inventoried`, and the gap analysis lists each `oslc_rm:validatedBy` target the inventory does not hold under the kind `uninventoried-test`, as it lists `unsynchronized-issue` for a ref paired with an issue snapshot. For a model that names a test report, the Tests column gives each linked test its latest results as `{outcome} at {commit}`, or `no result`. A report reads the interior of every test report's source holon of the model for every ref, because a test report pairs with no ref.

### The profile corpus

`models/profile-corpus/weft.toml` states `identifier = "pytest-node-id"` for `test` and names two test reports, `results/682ff15.xml` and `results/794dd92.xml`, which pytest wrote from the corpus tests at those two commits. The model's three keys, the inventory's rows, and the reports' tests are the same IRIs, and each test has two results (AGENTS.md rule 8).

## Amendment of decision 0013

Decision 0013 resolves a key to `{base}{identifier}` with the identifier escaped. This record adds one step before the escaping. When the key's kind states `identifier = "pytest-node-id"` and the identifier holds `::` before any `[`, the identifier is replaced by the one pytest's JUnit XML report gives that node ID. Decision 0013's example of an escaped test identifier, `pump/test_mass.py::test_dry_mass` to `pump%2Ftest_mass%2Epy%3A%3Atest_dry_mass`, holds for a kind that states no form. For a kind that states the form, the same key resolves to `pump%2Etest_mass%2Etest_dry_mass`. Decision 0013's header and its Consequences name this record. Its `[key-kind.<kind>]` table gains the optional `identifier` key, and a file is refused when the value is not `pytest-node-id` or when two files give one kind different forms.

## Decisions for the maintainer

Each item is the default this record takes.

1. The identifier of a test in a key. Default: the key holds what a person writes, and `identifier = "pytest-node-id"` on the key kind maps a node ID to the report's identifier. Under the default, the corpus model changes no key and adds one line to `weft.toml`, and the models of Weft and of holonic each add that line and change no key. Alternative: #115's wording, in which decision 0013 states the identifier form per framework (JUnit `classname.name` for GoogleTest and pytest) and its example changes to `pump.test_mass.test_dry_mass`. Under it Weft maps nothing and the configuration gains no key. The corpus model rewrites 3 keys, the model of Weft 223, and the model of holonic 193, a person converts a node ID by hand for every new key, and each project's specification and its model then name one test in two forms.
2. Which identifiers are mapped. Default: an identifier that holds `::` before its first `[`, or holds `::` and no `[`. Alternatives: every identifier of the kind, under which a key that holds the report's identifier with a `/` in a parameter (`pump.test_mass.test_dry[a/b]`) would be changed to another test's identifier; or every identifier that holds `::` anywhere, which maps a node ID whose path holds `[` and changes a report's identifier whose parameters hold `::`.
3. A key that names a class or a parametrized function without its parameters. Default: it resolves by the same rule to an IRI that no inventory row has, and the gap analysis lists it. Under the default, 31 of the 223 keys of the model of Weft and 98 of the 193 keys of the model of holonic are listed until each names a test. Alternatives: the plugin writes an inventory row for each class and each parametrized function, which mints tests no report holds a result of; or the report treats such a key as naming every test under it, which makes one key reach several IRIs and is not expressible as the single triple decision 0013 emits per key.
4. Two node IDs with one identifier. Default: the plugin refuses the run and names both, and `read_test_results` refuses the report. Alternative: the plugin writes one row for both, as the plugin of #166 did, which hides that two tests share one IRI.
5. `--junit-prefix`. Default: the mapping adds no prefix, and a project that passes the option writes its keys as the report's identifiers. Alternative: a `junit-prefix` key beside `identifier`, which the derivation would put before the mapped identifier.
6. The result's IRI. Default: `{source holon IRI}/result/{escaped test identifier}`. Alternatives: `{test IRI}/result/{commit}`, which mints under a base the project may not control and gives two runs at one commit, such as two jobs of a CI matrix, one node with two outcomes; or a `result` key kind with a base of its own, which every project with a test report would have to configure.
7. The outcome's range. Default: `xsd:string`, one of the four values, unchanged from 0.13.2, so a consumer migrates only the subject of the triple. Alternative: four individuals of the test vocabulary, which a query compares without string matching and which changes the property to an object property.
8. How the latest result is decided. Default: a result is a latest result unless another result of the test has a later `tst:startedAt`. Alternatives: the order of the tested commits on a ref, which needs git when a report or an intent runs and needs every tested commit in the clone, and the F Prime report's tested commit is not; or the order of the `[source.<name>]` tables, which is name order and not the order of the runs.
9. What identifies a run. Default: one report is one run, identified by its source holon. Alternative: a run node of its own that several reports of one CI run share, which no input states today.
10. A start time without a UTC offset. Default: none is emitted, so two GoogleTest reports of one test are both latest. Alternative: a `[source.<name>]` key that states the report's time zone or the run's start time.
11. The test reports a ref's report reads. Default: every test report of the model, with each result's commit rendered beside its outcome. Alternative: only the reports whose tested commit is the ref's commit or one of its ancestors, which needs the commit graph and excludes a report on another repository's commit.
12. The elements whose test keys the gap analysis checks. Default: the requirements of the matrix, by `oslc_rm:validatedBy`, as `unsynchronized-issue` checks `oslc_rm:trackedBy`. Alternative: also the `oslc_qm:usesTestScript` keys of verification cases (decision 0018).
13. The profile corpus. Default: two test reports that pytest wrote from the corpus tests at two commits of this repository. Alternative: one report, which exercises the result node and not two results of one test.
14. A result without a start time beside a result with one. Default: both are latest results, because no stated order places one before the other, and the report prints both. A result without a start time stays a latest result for as long as a `[source.<name>]` table names its report, so a model that keeps naming GoogleTest reports prints every such result of a test. The cell does not mark which result has no start time. Alternative: only the results with the greatest start time are latest, under which the report prints a passed result with a start time and not a failed result of a later run whose report states no time.
15. A test file outside pytest's root directory. Default: its identifier is the name alone, as the report's empty class name gives it, so the inventory, the report, and a key `test:::test_plain` give one IRI. Alternative: the plugin and the mapping refuse a node ID with an empty path, which leaves the report's row with no inventory row.

## Consequences

The graph contract's increment is not additive (decision 0020): `<test> tst:outcome` and `<test> tst:ranAt <commit>` are no longer emitted, and the domains of `tst:outcome` and `tst:ranAt` change from `tst:Test` to `tst:Result`. A consumer that read a test's outcome reads it through `tst:resultOf`:

```sparql
SELECT ?test ?outcome ?commit WHERE {
  ?result tst:resultOf ?test ;
      tst:outcome ?outcome ;
      tst:ranAt ?commit .
}
```

The F Prime model's normative graphs, projections, report graphs, dictionaries, and test inventories do not change, and none of its keys changes. Its test report's graph changes by the moved triples only. The corpus's `oslc_rm:validatedBy` and `oslc_qm:usesTestScript` triples change their objects, from the IRIs of node IDs to the IRIs of the report's identifiers, because its configuration states the form.

The model of Weft and the model of holonic each add `identifier = "pytest-node-id"` to `[key-kind.test]`. No key changes for the keys to meet an inventory the plugin writes. The keys counted under choice 3 are listed by the gap analysis until each names a test.

R7.2's verification status intent can read, for each test a verification case uses (`oslc_qm:usesTestScript`) or a requirement names (`oslc_rm:validatedBy`), the test's results by `tst:resultOf`, each with `tst:outcome`, `tst:ranAt`, and `tst:startedAt`, and can select the latest by the rule above in a CONSTRUCT query that excludes a result when another result of the same test started later. Its shape can require `tst:outcome` and `tst:ranAt` at Violation severity, because the adapter emits both for every result (AGENTS.md rule 7). It cannot require `tst:startedAt` on the F Prime fixture, whose report states no time.

A project whose tests call `record_xml_attribute` for `classname` or `name`, or that passes `--junit-prefix`, has reports whose identifiers the mapping does not produce. Its keys hold the report's identifiers.

The rule was read from pytest 9.2.0. `pyproject.toml` allows pytest 8 and later, and the rule was not read from another release. `test_a_test_is_identified_as_pytests_junit_xml_identifies_it` compares `weft.junit.junit_identifier` with `mangle_test_address` of the installed pytest, so a release that changes the rule fails that test.

## Alternatives considered

- Mapping the report's identifier back to a node ID in the adapters, so the node ID is the test's identity. Rejected because the report's identifier does not determine the node ID: a `.` can stand for a path separator, a `::`, or itself.
- Matching a key to an inventory row by the inventory's `file` column and the function name. Rejected because the match would be made in the report and not in the IRI, so the model's triple and the adapters' records would still be two nodes, and every query that joins them would repeat the match.
- The outcome and the commit kept on the test, with one named graph per report as the pairing. Rejected because a union of graphs, which a report and an intent read, loses the pairing, and R7.2 reads more than one report.
- A blank node for the result. Rejected because a result is referenced across graphs: an intent's working holon copies it, and a comparison of two refs names it.
