# Model of Weft

A SysML v2 model of Weft, written for [zwelz3/weft#157](https://github.com/zwelz3/weft/issues/157). Every other model in this repository is a stand-in. This one models the project that reads it.

The model is the record of Weft's requirements and architecture (decision [0023](../../docs/decisions/0023-model-of-weft-is-the-record.md)). It holds the whole of [docs/SPEC.md](../../docs/SPEC.md), which is deprecated, and the architecture of `src/weft/` and `scripts/`. A requirement is added or changed in the model. While `docs/SPEC.md` remains, the same change is made in it, and `src/weft/test/test_weft_model.py` fails when the two differ.

## Files

| File | Content |
|---|---|
| `requirements.sysml` | `WeftRequirements`: one requirement usage for each item under `# Requirements`, in one package for each section, with its annotations, its verification method, and its trace links |
| `specification.sysml` | `SpecificationConcepts`: the concepts of a specl specification that SysML v2 and the Weft profile do not define. `WeftSpecification`: the front matter, Intent, Purpose, design considerations, user stories, personas, and agents |
| `architecture.sysml` | `WeftArchitecture`: a part definition for each component a `constrains:` annotation names and for each module, the port and interface definitions of the boundaries between them, the items that cross those boundaries, and the action definition `DeriveThread`. `Weft`: one part usage of each component and the interfaces that connect them |
| `satisfaction.sysml` | `WeftSatisfaction`: one `satisfy` claim or one allocation for each requirement and each component its `constrains:` annotation names |
| `verification.sysml` | `WeftVerification`: one verification case for each component that a requirement with a test names. The subject of a case is the component, its objective verifies every requirement that names both the component and a test, and its `TraceLinks` metadata names the tests of those requirements (decision [0018](../../docs/decisions/0018-verification-case-subject-and-tests.md)) |
| `weft.toml` | The project's base, the repository, the `[model]` table that selects the `.sysml` files of `models/weft/` with the profile, the key kinds for issues, commits, tests, and decision records, and the recorded branch `main`. The test key kind states `identifier = "pytest-node-id"` (decision [0022](../../docs/decisions/0022-test-results-and-test-identifiers.md)) |

The project's base and the key kinds for tests and decision records are in Weft's draft namespace (R3.2). The issue and commit kinds resolve to this repository's issues and commits on GitHub.

No file of the model is generated. Scripts outside the repository wrote text of `requirements.sysml`, `specification.sysml`, `satisfaction.sysml`, and `verification.sysml` from `docs/SPEC.md`. The tests hold the same rules and check every value the scripts wrote. The scripts are not kept.

## What the model carries of `docs/SPEC.md`

"Report" in the last column is the traceability matrix and gap analysis of `weft report`, and "validation" is the profile's shapes. The normative graph carries every construct.

| Content of `docs/SPEC.md` | Count | Construct in the model | Read by |
|---|---|---|---|
| Front matter: `spec_id`, `title`, `spec_base`, `version`, `status`, `authors` | 6 keys | `@SpecificationRecord` on `WeftSpecification`; `spec_id` is also the package's declared short name | Normative graph only |
| `created` in the `<!--specl -->` block | 1 value | `created` of `@SpecificationRecord` | Normative graph only |
| The `<!--specl: prose-->` directives | 2 | Not carried. They instruct specl's parser and state nothing about Weft | |
| The deprecation notice before `# Intent` | 1 line | Not carried. It states the standing of the file and nothing about Weft. A test asserts its text | |
| Intent, Purpose | 2 paragraphs | `doc Intent`, `doc Purpose` on `WeftSpecification` | Normative graph only |
| Headings under `# Requirements` | 12 | A package for each heading, named by the heading, with the heading's identifier (`R1`) as its declared short name | Normative graph only |
| Requirement identifier and text | 61 | `requirement <'R1.1'>` with the text as `doc` | Report (row, Text), validation |
| `priority:` | 61 | `priority` of `@SpecItem`, a `PriorityKind` | Normative graph only |
| `implementation:` | 61 | `implementation` of `@SpecItem`, an `ImplementationKind`; it also selects `satisfy` or `allocate` | Normative graph; the report through the claim |
| `constrains:` | 61 annotations, 81 names | `constrains` of `@SpecItem`, the names as written; one `satisfy` claim or allocation for each name | Report (Satisfied by, Components) for `satisfy` |
| `acceptance:` on a requirement | 109 | `comment acceptance1`, `acceptance2`, ... in the requirement; a `String` attribute of the same name when the text holds `*/` or `/*` | Normative graph only |
| `verifiedBy:` | 400 | `validatedBy` of `@TraceLinks`, one key `test:<pytest node id>` for each | Report (Tests) |
| Design considerations: identifier and text | 9 | `item <'DN1'> : DesignConsideration` with the text as `doc` | Normative graph only |
| User stories: identifier, text, `role:`, `benefit:`, `acceptance:` | 3 | `use case <'US1'>` with the text as `doc`, `actor role` typed by the persona, `comment benefit`, `comment acceptance1` | Normative graph only |
| Personas: identifier, text, `prefLabel:`, `altLabel:` | 3 | `part def <'P1'> :> Persona` with the text as `doc` and `@Labels` | Normative graph only |
| Agents: identifier, text, `prefLabel:` | 1 | `part def <'AG1'> :> Agent` with the text as `doc` and `@Labels` | Normative graph only |
| The order of an item's annotations of different keys | | Not carried. The order states nothing. The order of an item's acceptance criteria is carried by their numbers | |
| Markdown code spans in text | | Carried as written, as characters of the text | |

`docs/SPEC.md` holds no other content. The test's reader of `docs/SPEC.md` raises an error on a front-matter key, a section, an annotation key, an identifier of another form, or a line that this table has no row for.

Item text, a paragraph, and an annotation's value are restated character for character on one line. sysml-toolkit exports a comment body with white space at its ends, and the tests compare the body with that white space removed.

A SysML comment body cannot hold `*/`, and sysml-toolkit removes `/*` from one ([zwelz3/weft#159](https://github.com/zwelz3/weft/issues/159)). The acceptance criterion of R2.5 holds `rdf:rest*/rdf:first`. It is therefore the value of the attribute `acceptance1 : String` in the requirement, and a test asserts that the exported string equals the criterion.

`SpecificationConcepts` is defined in this model and not in `WeftProfile`. Its names are those of the model of holonic in [zwelz3/holonic](https://github.com/zwelz3/holonic), so that both can move into the profile unchanged if [zwelz3/weft#163](https://github.com/zwelz3/weft/issues/163) decides so. `ImplementationKind` has the four values specl accepts.

## How the requirements follow `docs/SPEC.md`

A requirement usage has the item's identifier as its declared short name and no other name.

| Content | Rule |
|---|---|
| `@VerificationMethod` | `test` for every requirement. R1.2, R5.4, and R9.4 also state `inspect`, because each has a clause no test can decide: that CI and local builds both use the script, that validation and reports do not call the issue adapter, and that the service does not commit, push, or open pull requests |
| `validatedBy` | One key `test:<pytest node id>` for each `verifiedBy:` annotation. The node identifier is the path of the test module from the repository root, `::`, and the test function, such as `test:src/weft/test/test_pins.py::test_toolkit_and_library_pins_agree`. Because the test key kind states `identifier = "pytest-node-id"`, the key resolves to the IRI of the identifier pytest's JUnit XML report gives the test (decision 0022) |
| `trackedBy` | One key `issue:<number>` for each issue that a row of the Build issues table of [zwelz3/weft#32](https://github.com/zwelz3/weft/issues/32) lists for the item, as the table read on 2026-12-13. The row of #94, #97, and #102 gives no key: its "R3.x" names no item, and it does not say which of the three issues concerns R6.6. R1.6, R8.4, and R10.2 to R10.8 have no row and no key. No test checks these keys, because the table is not in the repository |
| `decidedBy` | One key `decision:<number>` for each decision record the item's text cites |

## How the claims follow `implementation:`

A `satisfy` claim asserts that the element satisfies the requirement. A `constrains:` annotation only names the components a requirement concerns. A requirement whose `implementation:` is `implemented` or `verified` therefore has one `satisfy` claim for each component its `constrains:` names. A requirement whose `implementation:` is `not-started` or `in-progress` is allocated to each of those components (`allocate ... to ...`).

Weft's report counts no allocation. It lists each requirement that is `not-started` or `in-progress` under "Requirements with no satisfying element", and each component that satisfies no requirement under "Components no requirement concerns": `weft.identityPatches` and `weft.derivedShapes`, which are not built, and `weft.issueAdapter`, whose requirements R3.2 and R5.4 are `in-progress`.

A requirement with no `verifiedBy:` annotation is verified by no case. `validate` reports each such requirement at Warning severity, and the gap analysis lists each as a requirement with no verification case and as a requirement with the method test and no traced test.

## How a requirement is added or changed

The change is made in the model first and repeated in `docs/SPEC.md` while that file remains. The tests fail until the two agree.

| Change | In the model | In `docs/SPEC.md` |
|---|---|---|
| A new requirement | A `requirement` usage in its section's package of `requirements.sysml`, with `doc`, `@SpecItem`, `@VerificationMethod`, and `@TraceLinks`, and one allocation for each component in `satisfaction.sysml` | The item and its annotations |
| Requirement text or an acceptance criterion | The `doc` body or the `acceptanceN` comment | The item's text or its `acceptance:` annotation |
| Implementation status | `implementation` of `@SpecItem`. A change to or from `implemented` or `verified` also turns each of the requirement's allocations into a `satisfy` claim, or back | `implementation:` |
| A test | A `validatedBy` key in the requirement's `@TraceLinks`, and the same key in the `@TraceLinks` of the verification case of each component the requirement's `constrains` names. A requirement's first test also adds `verify` of the requirement to the objective of each of those cases, and a case for a component that has none | `verifiedBy:` |
| The build issue | A `trackedBy` key in the requirement's `@TraceLinks` | Nothing |

## How the architecture follows the code

The component names are those of the `constrains:` annotations. A component definition's declared short name is `Weft.` and its name, and its usage's short name is `weft.` and its name, as the F Prime model names its components. Every component's `bearer` is `information` (decision [0005](../../docs/decisions/0005-component-stereotype.md)).

Every Python file under `src/weft/` outside `src/weft/test/`, and every file of `scripts/`, has a part definition whose declared short name is the file's path from the repository root. A component definition owns a part usage of each module it consists of. The module definitions carry no Component stereotype: the report does not follow composition, so it would list each as a component no requirement concerns. `src/weft/__init__.py` has no definition, because it holds the package's docstring and version and no code.

| Component | Modules and files |
|---|---|
| `Repository` | The repository's documents, decision records, and pins, and `scripts/build_docs_pages.py`, which writes the generated pages of the documentation (R1.6) |
| `ToolkitBuild` | `scripts/build_toolkit.py` |
| `HandoffHook` | `.claude/hooks/handoff.py` |
| `IdentityPatches` | None; `toolkit/patches/` holds no identity change |
| `Profile` | `src/weft/profile.py`, `src/weft/library/WeftProfile.sysml`, `src/weft/shapes/weft-profile.ttl` |
| `Derivation` | `src/weft/toolkit.py`, `src/weft/metamodel.py`, `src/weft/normative.py` |
| `Projection` | `src/weft/projection.py`, `src/weft/construct/` |
| `DictionaryAdapter`, `TestInventoryAdapter`, `TestResultAdapter`, `IssueAdapter` | One function each of `src/weft/adapters.py`, which each references. `TestInventoryAdapter` also consists of `src/weft/pytest_plugin.py`, which writes the inventory, and `IssueAdapter` of `src/weft/issues.py`, which writes the issue snapshot |
| `Holons` | `src/weft/refs.py`, `src/weft/versions.py`, `src/weft/sources.py`, `src/weft/holons.py`. `versions.py` is here because it gives what a version holon holds; it calls the modules of `Derivation` and `Projection` |
| `Validation` | No module of its own. `weft.service.validate` calls holonic's membrane validation on a version holon with the profile's shapes and the project's policy shapes. `weft.runner.run_intent` validates its working holon against the intent's shape graph and applies no policy shape |
| `IntentRunner` | `src/weft/intent.py`, `src/weft/runner.py`, `src/weft/intents/` |
| `Reports` | `src/weft/report.py`, `src/weft/documentation.py`, `src/weft/queries/` |
| `McpService` | `src/weft/service.py` |
| `Cli` | `src/weft/cli.py`, `src/weft/settings.py`, `src/weft/standard_library.py`, `src/weft/reference.py` |
| `OntologyExport` | `src/weft/ontology.py` |
| `DerivedShapes` | None |
| No component | `src/weft/configuration.py`, `src/weft/vocabulary.py`, `src/weft/markdown.py`, and `src/weft/junit.py`, which several components read, and `scripts/measurement.py` and `scripts/schema_table.py`. Each is a part usage of the package `Weft` |

`SysmlToolkit` and `Holonic` are part definitions without the Component stereotype, because they are dependencies and not constituents of Weft.

The enumeration `Command` lists the subcommands of `weft.cli.COMMANDS`, and `McpTool` lists the tools `weft.service.server` registers. A test compares each with the code. `lint` is absent from `McpTool` because the service does not register it (R9.1).

## What the tests check

`src/weft/test/test_weft_model.py` reads `docs/SPEC.md` line by line and the model as sysml-toolkit exports it. It fails in these cases.

- The model fails sysml-toolkit's check, or the profile's shapes report a Violation or a Warning other than the one for a requirement no case verifies.
- A front-matter value, a paragraph, a section heading, an item's identifier or text, or an annotation's value differs between `docs/SPEC.md` and the model, in either direction.
- `docs/SPEC.md` holds a line the model has no place for, an item under another section's heading, or an identifier twice.
- A package of `WeftRequirements` or `WeftSpecification`, or an item in one, owns an element that `docs/SPEC.md` does not give: a requirement, a use case, an item, a part definition, documentation, a comment, or metadata, named or not.
- A requirement or a use case that is not an item of `docs/SPEC.md` is anywhere in the model outside a verification case.
- A part definition whose direct superclassifier is `Persona` or `Agent`, or an item usage typed by `DesignConsideration`, is anywhere in the model and is not an item of `docs/SPEC.md`.
- A comment, documentation, or metadata outside `WeftRequirements` and `WeftSpecification` annotates an element in them.
- A requirement's `@TraceLinks` binds a feature other than `validatedBy`, `trackedBy`, and `decidedBy`.
- `PriorityKind` or `ImplementationKind` holds other values than the notation's.
- `models/weft/` holds a `.sysml` or `.kerml` file outside the ones the tests and the commands below read.
- A requirement does not have exactly one `satisfy` claim or one allocation, as its `implementation:` selects, for each component its `constrains:` names, or a `satisfy` claim or an allocation is outside `WeftSatisfaction`.
- A component that a requirement with a test names, other than `IdentityPatches` and `DerivedShapes`, which are not built and need no case, has no verification case or two, a case's subject is not that component, its objective verifies other requirements than the component's requirements with a test, or it names other tests than theirs.
- A component's `bearer` is not `information`.
- A module has no part definition and is not excluded with a reason, a part usage typed by a module definition is owned by another component than the table above names, or `src/weft/__init__.py` holds anything other than its docstring, imports, and names bound to values `ast.literal_eval` accepts.
- Two elements declare one short name ([zwelz3/weft#160](https://github.com/zwelz3/weft/issues/160)).
- The report's matrix has no row that starts with a requirement's identifier and text, or a test of the requirement is not a link from its key in that row.
- The gap analysis lists anything other than the requirements that are not built, those with no test, those with no issue, and the components that satisfy nothing.

The tests do not check the following, which are checked by review.

- The `trackedBy` keys. The test of the gap analysis takes the requirements with no issue from the analysis it asserts on.
- The verification methods.
- The order of the requirements in a section's package, and the order of the items in a section of `docs/SPEC.md`.
- A requirement inside a verification case that has no short name, such as an unnamed requirement with documentation in a case's objective.
- A second `verify` of one requirement in a case's objective. sysml-toolkit gives both one element identifier, so the export holds one.
- A part usage typed by `Persona` or `Agent`, a definition that specializes `DesignConsideration`, and a part definition that specializes a persona or an agent of `docs/SPEC.md`.
- An alias, and a second part usage of a module definition in the component or package that owns the first.
- Whether the ports, interfaces, connections, flows, and documentation of `architecture.sysml` match the code.
- The files of code outside `src/weft/` and `scripts/`: `.claude/hooks/handoff.py`, which the documentation of `HandoffHook` names, and `docs/conf.py`.
- That `IdentityPatches` and `DerivedShapes` are not built.

`constrains` of `@SpecItem` restates as strings the components that the `satisfy` claims and allocations reference. The test holds the two equal.

## Reading the model with Weft

The commands run from the repository root, with `WEFT_SYSML_LIBRARY` naming the standard library directory. The `[model]` table of `models/weft/weft.toml` selects the sources and the profile, and the root is that file's directory.

```sh
weft check --configuration models/weft/weft.toml
weft validate --configuration models/weft/weft.toml
weft report main --configuration models/weft/weft.toml
weft mcp --configuration models/weft/weft.toml
```

The model is the `.sysml` files directly in `models/weft/`. `check` reports no finding. `validate` reports no Violation, and one Warning for each requirement that no verification case verifies. The report's matrix has 61 rows.

`weft report` reads a recorded ref from its commit, so `weft report main` reads the model as `main` holds it. `check` and `validate` without a ref read the files of the working tree that git tracks.

## Reviewing this model

[Reviewing a change to a model](../../docs/guide/reviewing-a-change.md) gives the steps of a review with Weft. Applied to the pull request that adds this model, they run from the repository root of a checkout of its branch, `claude/busy-gauss-gt7wiq-weft-model`, with `WEFT_SYSML_LIBRARY` set.

```sh
weft check --configuration models/weft/weft.toml
weft validate --configuration models/weft/weft.toml
```

`check` writes nothing and exits with status 0. `validate` writes `passed (health weakened, conforms false)` and 10 Warnings, each from `RequirementVerificationCaseShape`, for R1.5, R4.3, R7.2, R8.3, R11.1 to R11.4, R12.1, and R12.2. It reports no Violation.

`main` does not hold `models/weft/` until the pull request merges. `weft report` and `weft docs` derive every recorded ref, so with `[branch.main]` recorded they stop with `no file at <commit> under .../models/weft matches ['*.sysml']`. The failure arrives after about a minute and a half. The reviewer replaces the table `[branch.main]` of `models/weft/weft.toml` in the working tree, without committing it, by:

```toml
[branch."claude/busy-gauss-gt7wiq-weft-model"]
current = true
```

```sh
weft report claude/busy-gauss-gt7wiq-weft-model --configuration models/weft/weft.toml
weft docs claude/busy-gauss-gt7wiq-weft-model --configuration models/weft/weft.toml --output review
git checkout -- models/weft/weft.toml
```

The report's matrix has 61 rows. Its gap analysis lists 16 requirements with no satisfying element, 10 with no verification case, 10 with the method test and no traced test, 25 with no issue, and 3 components no requirement concerns. The report reads no source holon. `weft docs` writes 27 pages into `review/`, which stays untracked until the reviewer removes it. `weft validate` takes about half a minute on this model, `weft report` about a minute and a half, and `weft docs` about two minutes.

The pull request has no base to compare the model with, because `main` holds no model. `weft report --compare main` applies from the first change to the model after the merge. A review of this pull request also covers the list under "What the tests check" of what the tests leave to review.
