# Changelog

Entries are written at release time, from what shipped (AGENTS.md rule 10).

## [Unreleased]

## [0.0.4] - 2026-12-21

0.0.4 is a pre-alpha release. `docs/SPEC.md` (status `draft`) states which requirements it implements. The graph contract in `docs/graph-contract.md` is at version 0.15.2, where 0.0.3 shipped 0.14.0, and is a draft. Two of the three increments between them are not additive, and the section on the graph contract below states which graphs derived with 0.0.3 change. The projection vocabulary's namespace, `https://example.org/weft/projection-vocab#`, is still a draft namespace (OQ15).

### Commands

- `weft check` reports a requirement, requirement definition, concern, or concern definition whose declared short name an earlier one declares under the same base, because the derivation mints both as `requirement/{short name}`. The finding is an `error` of stage `context` and rule `weft-requirement-short-name`, located at the later declaration, and its message names both declarations. The short-name check runs only when every source parses. A requirement is grouped under the base of its nearest library package, or under the project's base when no library package owns it, so two library packages configured with one base collide with each other. In 0.0.3 such a model passed `weft check`, and its derivation failed with an error that named no source location.
- When `--sources` and `--profile` or `--no-profile` give the model settings and `weft.toml` is invalid or cannot be read, `weft check` groups the requirements of each library package only, and writes one line on standard error, `weft: requirement short-name collisions were checked within each library package only, because the configuration could not be read: REASON`. `weft check --json` writes the line too and adds the key `notes`, which holds that note, or an empty list. Without those options the command reads the model settings from `weft.toml` and exits with 2 when it cannot.
- `weft check` reports a `satisfy … by` target that does not name a feature, such as a part definition that shares its short name with a part usage, as `A feature reference expression must name a feature [validateFeatureReferenceExpressionReferentIsFeature]` at the target. The finding comes from the toolkit (Bindings below). A model that passed `weft check` in 0.0.3 can fail it in 0.0.4 on either new finding.
- `weft validate`, `weft report`, and `weft docs` stop on a requirement short name declared twice under one base. They write one line on standard error, `weft: requirement short names declared twice: path:line:column: error: MESSAGE`, for the first collision, followed by ` (and N more)` when there are more. `weft check` writes one line per collision ([zwelz3/weft#235](https://github.com/zwelz3/weft/issues/235)).
- `weft check` and `weft validate` write each source path, element name, message, shape, result path, value, and Info text that a project's files give as one line on standard output. A line break, or another character that Python's `str.splitlines` treats as one (U+001C to U+001E, U+0085, U+2028, and U+2029 among them), ends the text written, and ` (and N more)` follows it. They write each other control character but tab as `\xNN`, and each bidirectional control (U+061C, U+200E, U+200F, U+202A to U+202E, U+2066 to U+2069) and each lone surrogate as `\uNNNN`. Every command's own lines on standard error also write the bidirectional controls and each lone surrogate as `\uNNNN`, and U+2028 and U+2029 on a line that is not cut as above. In 0.0.3 standard output held these characters unescaped ([zwelz3/weft#179](https://github.com/zwelz3/weft/issues/179)).
- `weft validate REF` derives the ref without computing its projection and its report graph, which its output does not read.
- `weft report` and `weft docs` skip a recorded ref at whose commit the source patterns select no file, and write `weft: REF holds no model and was skipped: REASON` on standard error. In 0.0.3 such a ref failed every report and every documentation build of the project ([zwelz3/weft#187](https://github.com/zwelz3/weft/issues/187)). The command fails with `weft: REF holds no model: REASON` when the ref it is given, or the ref `--compare` names, holds no model.
- `weft report` lists each requirement's implementation status in a Status column and the usages it constrains in a Constrains column, and each component's constraining requirements in a Constrained by column, when the model states them with `Implementation` metadata (Profile below). The gap analysis then adds two kinds, `not-built` (Requirements not built, by constrained usage) and `built-untested` (Built requirements with no traced test). A requirement whose status is `'not-started'` or `'in-progress'` is listed under `not-built`, once for each usage it constrains or once when it constrains none, and not under `unsatisfied`. A stereotyped component that a requirement constrains is not listed as a component no requirement concerns. The JSON rows gain the fields `status` and `constrains`, and the components the field `constrained_by`, each written only when it holds a value. The report of a model that uses no `Implementation` metadata is unchanged, in Markdown and in JSON. `weft docs` writes the same columns and gap kinds on its traceability page.
- `weft report REF --compare BASE` pairs the elements of the two refs first by IRI, and then pairs an element left unpaired with the unpaired element of the other ref that holds its short name, when exactly one unpaired element of each ref holds that short name. In 0.0.3 elements were paired by IRI only, so a renamed source file listed each component declared in it as new and removed, because the toolkit's identifier of an element changes with the name of its source file ([zwelz3/weft#201](https://github.com/zwelz3/weft/issues/201)). A requirement minted from its short name keeps its IRI, and an element whose short name changes while its IRI stays is paired by its IRI.
- The comparison states what it covers: requirements, components, and gaps, and not other architecture elements such as ports, interfaces, and connections. When exactly one of the two refs has an issue snapshot paired with it, the comparison leaves out the issue states and the gaps computed from them, and when exactly one has a test inventory, the inventory states, the tags, and the gaps computed from them, `closed-issues` included. The Markdown states each such omission in a sentence. The JSON of `--compare --json` holds, under `comparison`, the key `scope`, the sentence that states what the comparison covers, and the key `incomparable`, a list of `{"column": "issues" | "tests", "ref": REF, "gaps": [KIND, ...]}` that is empty when nothing is left out.
- `weft mcp`: the `check` tool reports the requirement short-name finding, and its output gains the field `notes`, a list of statements about how the check ran that do not change `passed`. `notes` holds the note above when the server is started with `--sources` and `--profile` or `--no-profile` and the configuration cannot be read, and is empty otherwise. The `validate` and `run_intent` tools refuse a model with a requirement short name declared twice under one base, and `describe_element` gives the collision message in its `notes`. The `validate` tool derives a recorded ref without its projection, as `weft validate REF` does.
- `weft sync issues` writes a snapshot only for each `[source.<name>]` table of the adapter `issues` whose key kind is `issue`, which it is when the table states no `kind`. The snapshot's header names the column `key` where 0.0.3 wrote `number`. Weft 0.0.3 refuses a snapshot whose header names `key` and not `number` (`the header has no column number`), so a snapshot written by 0.0.4 is not read by 0.0.3. A snapshot whose keys are all digits is read by 0.0.3 again when its header names `number` in place of `key`.
- The issue adapter reads a snapshot whose keys are not numbers. A snapshot names its keys in the column `key`, any text but the empty one, and a header that names `number` is read as 0.0.3 read it. A `[source.<name>]` table of the adapter `issues` accepts the key `kind`, the key kind its keys resolve under, so a snapshot of another issue system, written by a project's own synchronization step, gives the state of the issues a key such as `ticket:PROJ-123` names. A `kind` other than `issue` is refused when its key kind has no base, has the `identifier` `pytest-node-id`, or has the base of a key kind another source table's adapter mints its records under. A ref pairs with two issue snapshots only when their key kinds resolve to different bases.
- `weft init` and `weft library` are unchanged.
- Every subcommand runs with the cyclic garbage collector's thresholds set to `(100000, 50, 100)`, and the thresholds in force before are restored when it returns. Importing `weft` does not change them.
- The report queries `case-subjects.rq`, `verification-methods.rq`, and `verification-cases.rq` test a node's class with `FILTER EXISTS`, so rdflib no longer enumerates the product of two class populations. Each query returns the triples it returned in 0.0.3. `weft docs` builds the graph its pages read by adding each of the three graphs to one graph once, where 0.0.3 copied the normative graph twice.

### Profile

- `WeftProfile` defines the enumeration `ImplementationKind`, with the literals `'not-started'`, `'in-progress'`, `implemented`, and `verified`, and the metadata definition `Implementation`, with the features `status : ImplementationKind[0..1]` and `constrains : SysML::Usage[0..*]` (decision 0024, proposed; R4.7 and R4.8). `Implementation` applies to a requirement or concern usage, and the toolkit's check rejects it on another element. `constrains` takes package-level usages and feature chains that start at one, and states no `satisfy` claim.
- The report graph reads the metadata into `proj:implementationStatus`, whose value is one of `proj:notStarted`, `proj:inProgress`, `proj:implemented`, and `proj:verified`, and `proj:constrains`, whose value is the usage a reference names or the feature a chain ends at.
- The shape `wsh:ImplementationValueShape`, at Violation severity, requires each `status` value to reference an `ImplementationKind` literal, at most one status across the `Implementation` usages of one requirement, and each `constrains` value to reference a usage of the derived graph. It requires neither feature. The shape `wsh:ImplementationDefinitionValueShape`, at Warning severity, reports a specialization of `Implementation` that binds a value, which the report does not read.
- The names `ImplementationKind` and `Implementation` reach every package that imports `WeftProfile::*`. A model that declares its own member of either name and imports both its own package and `WeftProfile::*` by wildcard fails the toolkit's check with `ambiguous reference` at each unqualified use, until it removes its declaration or qualifies each use.

### Bindings

- sysml-toolkit stays at 0.13.0, commit `c8d256bdf6638d3f867e61850df332da43a0f9e9`. The patch series in `toolkit/patches/` holds eight patches in place of four, and the release's bindings wheels carry the local version label `weft.8` (`BINDINGS_LOCAL_VERSION` in `.github/workflows/ci.yml`), so their version is `0.13.0+weft.8`. Patches `0001` to `0004` change only in the numbering of their subjects.
- Weft 0.0.4 does not check the version of the installed bindings. With the 0.0.3 bindings (`0.13.0+weft.4`) it runs without the `satisfy … by` finding and drops `/*` from comment bodies, so an installation that upgrades Weft also installs the `0.13.0+weft.8` wheel. `pip show sysmlv2` prints the local version label, and `sysmlv2.__version__` does not ([zwelz3/weft#236](https://github.com/zwelz3/weft/issues/236)).
- Patches `0005` and `0006` make the toolkit's check apply `validateFeatureReferenceExpressionReferentIsFeature` to the target of `satisfy … by`, so a target that does not name a feature is an error located at the target ([zwelz3/weft#160](https://github.com/zwelz3/weft/issues/160)).
- Patches `0007` and `0008` keep each `/*` that a comment or documentation body holds. The toolkit at the pinned commit deleted up to eight of them from a body, so `doc /* Reads src/*.py */` exported `Reads src.py` ([zwelz3/weft#159](https://github.com/zwelz3/weft/issues/159)). The characters `*/` still end a comment, and the notation has no escape for them.
- The SysML v2 standard library stays at commit `de1070ae8e79c21532b8004fc663d47b35d0e9fa` of SysML-v2-Release.
- The Linux x86_64 bindings wheel is linked with zig against glibc 2.28 and tagged `manylinux_2_28`, so it installs where glibc is 2.28 or later. The 0.0.3 wheel was tagged `manylinux_2_39` and needed glibc 2.39 or later ([zwelz3/weft#219](https://github.com/zwelz3/weft/issues/219)). `scripts/build_toolkit.py` gains the option `--manylinux`, which builds a wheel for a given glibc version on Linux.

### Graph contract

The contract is at version 0.15.2. It carries three increments since 0.14.0, the version 0.0.3 implements. A project that keeps graphs derived with 0.0.3 derives them again with 0.0.4 where the increments below change them.

- 0.15.0 is not additive (decision 0024, proposed). The profile's elements of `ImplementationKind` and `Implementation` are new in every normative graph derived with the profile, each minted under the profile's base by the existing rule. The profile's package node gains ten triples under existing terms, its `tk:ownedRelationship` list gains two cells, so the former last cell's `rdf:rest` is no longer `rdf:nil`, and the literal of the package's doc text changes. The projection vocabulary gains `proj:implementationStatus`, `proj:ImplementationStatus` with its four individuals, and `proj:constrains`, and the report graph of a model that uses the `Implementation` metadata states them. A graph derived with 0.0.3 from a model that uses the profile differs from one derived with 0.0.4 in those triples, and no IRI of a model's own elements changes. The report graph and the projection of a model that uses no `Implementation` metadata do not change.
- 0.15.1 is not additive, and the maintainer ruled it a patch increment. A `tk:body` literal keeps each `/*` of the body it is derived from (patch `0008`). A graph derived with 0.0.3 changes only where a comment or documentation body holds `/*`. No body of this repository's models, of the profile, or of the standard library at the pinned commit holds one.
- 0.15.2 is additive. The issue vocabulary adds `iss:key`, a datatype property of range `xsd:string`, emitted on every issue, and `iss:number` is emitted only on an issue whose key is ASCII digits, with the value 0.0.3 gave it. The configuration format adds the `kind` key of an issue snapshot's table, and Weft 0.0.3 refuses a `weft.toml` whose source table states `kind`. A model holon holds no `mdl:recordedRef`, portal, or version holon for a ref that `weft report` and `weft docs` skip, and no `mdl:currentRef` when that ref is the current one. A graph derived with 0.0.3 needs no migration for this increment: each triple 0.0.3 emitted from a snapshot it read is still emitted, and a derivation adds one `iss:key` triple per issue.

The contract also defines `mdl:resolvedAgainst` as the version holon a source holon is paired with, without a version increment, because no emitted triple changes.

Each version holon's context records `mdl:weftVersion` and `mdl:profileVersion` as `0.0.4`, as it records the version of every release.

The contract's entries for 0.15.0 and 0.15.2 list the changes to the Python API. Two are not compatible: `weft.adapters.ISSUE_COLUMNS` names `key` in place of `number`, and `weft.holons.refuse_two_issue_snapshots` takes triples of a source, a ref, and a configuration.

### Specification and decisions without code

These items were added or amended in `docs/SPEC.md` and the decision records, and 0.0.4 does not implement them:

- R7.9 to R7.13, project intents: intents a project defines in its own repository, the refusals of their definitions, their isolation from `check`, `validate`, `report`, and `docs`, the command `weft intent run`, and the contract version an intent states. Decision 0010 is amended for them, and OQ17 records that a project may define intents.
- R8.5, the comparison of architecture elements between two refs, for which decision 0016 and DN7 are amended to let the comparison read each ref's normative graph.

Decision 0017 is amended to state the requirement short-name finding, the field `notes`, the keys `scope` and `incomparable`, and that `run_intent` skips no recorded ref ([zwelz3/weft#232](https://github.com/zwelz3/weft/issues/232)). Decision 0013 and R5.4 are amended for issue snapshots of other key kinds, and decision 0010, R6.1, and R6.6 for the skipped ref. The code implements these.

### Requirements this release does not implement

These items of `docs/SPEC.md` are `not-started`:

- R1.5, a test that every run resolves shapes, vocabularies, and libraries with no network request. The commands make none except the two named under Installing, and no test asserts it for every run.
- R4.3, the alignment axioms in `ontology/weft-profile-alignment.ttl`.
- R7.2, the verification status intent.
- R7.9 to R7.13, project intents.
- R8.3, the architecture maturity measures.
- R8.5, the comparison of architecture elements.
- R11.1 to R11.4, the toolkit identity patch series. The toolkit's identifier of an element therefore changes when the element or an element that owns it is renamed, and an IRI minted from the identifier changes with it. A requirement or concern with a declared short name is minted from that name.
- R12.1 and R12.2, the OWL export and the derived SHACL shapes for instance data.

These items are `in-progress`:

- R2.5, the representation of ordered properties other than `ownedRelationship`.
- R3.2, one definition of the namespace of every vocabulary term.
- R9.1, the service's capture tools. `lint` is not offered ([zwelz3/weft#126](https://github.com/zwelz3/weft/issues/126)).
- R10.1, the command line's tool surface. `lint`, `describe_element`, `list_members`, `apply_transformation`, and `render_view` have no command and are reached through `weft mcp`.

R9.3, `list_intents` and `run_intent`, is `implemented` and not yet `verified`. R5.4, the issue adapter, and R8.2, the gap analysis, which 0.0.3 listed as `in-progress`, are `verified`.

### Known defects

- A ref under review must be recorded in `weft.toml` before it can be reported ([zwelz3/weft#186](https://github.com/zwelz3/weft/issues/186)).
- `weft report --compare` does not compare ports, interfaces, connections, or documentation ([zwelz3/weft#188](https://github.com/zwelz3/weft/issues/188), R8.5).
- `run_intent` derives every recorded ref and skips none, so one recorded ref that holds no model, or whose derivation fails, refuses every run, whichever ref the run names ([zwelz3/weft#232](https://github.com/zwelz3/weft/issues/232)).
- `weft check` and the MCP `check` tool fail on a `weft.toml` that is not UTF-8, where they fall back to grouping by library package for a configuration that is invalid or missing ([zwelz3/weft#231](https://github.com/zwelz3/weft/issues/231)).
- The `verification-task` intent requires a dictionary entry of the satisfying component, so `run_intent` fails it for a project that has no dictionary source ([zwelz3/weft#237](https://github.com/zwelz3/weft/issues/237)).
- No test installs the Linux bindings wheel on a system with glibc 2.28. The floor rests on the wheel's symbol versions, of which the highest is `GLIBC_2.28`, and on `auditwheel` ([zwelz3/weft#236](https://github.com/zwelz3/weft/issues/236)).
- SysML permits a definition and a usage to share a short name. A name in `satisfy … by` that both hold resolves to the one declared first. When that is the definition, `weft check` reports the claim, and the claim cannot name the usage by that name ([zwelz3/weft#160](https://github.com/zwelz3/weft/issues/160), [zwelz3/weft#198](https://github.com/zwelz3/weft/issues/198)).

### Pinned dependencies

- sysml-toolkit 0.13.0 at commit `c8d256bdf6638d3f867e61850df332da43a0f9e9`, built with the eight patches of `toolkit/patches/` applied (decisions 0002 and 0011). The release's bindings wheels have the version `0.13.0+weft.8`.
- The SysML v2 standard library, `sysml.library` of SysML-v2-Release at commit `de1070ae8e79c21532b8004fc663d47b35d0e9fa`.
- holonic 0.9.0 (`holonic==0.9`), from PyPI.

### Installing

The release's assets are Weft's wheel and source distribution and one bindings wheel per platform:

- `mdd_weft-0.0.4-py3-none-any.whl`
- `mdd_weft-0.0.4.tar.gz`
- `sysmlv2-0.13.0+weft.8-cp39-abi3-manylinux_2_28_x86_64.whl`
- `sysmlv2-0.13.0+weft.8-cp39-abi3-win_amd64.whl`
- `sysmlv2-0.13.0+weft.8-cp39-abi3-macosx_11_0_arm64.whl`

`docs/installation.md` gives the commands. Installing the two wheels takes no compiler. Weft runs on Python 3.11, 3.12, and 3.13.

The Linux wheel installs where glibc is 2.28 or later, such as Debian 10, Ubuntu 20.04, Ubuntu 22.04, Debian 12, and Ubuntu 24.04, and in a WSL distribution of any of them. Linux on ARM, macOS on Intel, and a Linux system with an older glibc build the bindings from a checkout.

Neither `mdd-weft` nor `sysmlv2` is on PyPI, and the names `weft` and `sysmlv2` there belong to unrelated projects. An installation from the release's wheels still reads three things from the network, and an environment that mirrors packages mirrors each:

- Weft's dependencies from PyPI, with their own dependencies: `holonic==0.9`, `pyshacl>=0.25`, and `rdflib>=7.4,<8`, unchanged from 0.0.3. On Python 3.11 to 3.13 on Linux these resolve to nine distributions, each with a wheel that needs no compiler: `holonic`, `html5rdf`, `owlrl`, `packaging`, `prettytable`, `pyparsing`, `pyshacl`, `rdflib`, and `wcwidth`. The extra `mcp` adds `mcp>=2.3,<3` and its dependencies, 28 more distributions on those Python versions, of which `cffi`, `cryptography`, `pydantic_core`, and `rpds-py` are compiled and have wheels for manylinux x86_64 (`cryptography` for glibc 2.28 or later). An index that proxies PyPI is given the exact versions `mdd-weft==0.0.4` and `sysmlv2==0.13.0+weft.8`, because neither name is registered on PyPI.
- The standard library, which `weft library install` fetches with git from `https://github.com/Systems-Modeling/SysML-v2-Release`. A copy of `sysml.library` at the pinned commit, named by `--library` or `WEFT_SYSML_LIBRARY`, replaces the command.
- GitHub's REST API, for `weft sync issues` only. A snapshot of another issue system is written by the project's own step, and Weft reads it from git.

The repository commits no `pixi.lock`. In a checkout, `pixi run -e dev toolkit` resolves the environment and is the intended command, and `pixi run --frozen` fails because it requires a lock file. A build of the bindings from a checkout clones `https://github.com/Open-MBEE/sysml-toolkit` and fetches the toolkit's crates.

## [0.0.3] - 2026-12-17

0.0.3 is the first release of Weft. It is a pre-alpha release, and `docs/SPEC.md` (status `draft`) states which requirements it implements. The graph contract in `docs/graph-contract.md` is at version 0.14.0 and is a draft. The projection vocabulary's namespace, `https://example.org/weft/projection-vocab#`, is a draft namespace, so graphs derived with this release are migrated when the namespace is settled (OQ15).

### Commands

Each command runs in a git repository that holds a project's SysML v2 textual notation. Without `--configuration`, a command reads the `weft.toml` in the working directory or the nearest directory above it in the git working tree.

- `weft init` writes a project's first `weft.toml` from the base and the repository IRI it is given, with a `[model]` table and the current branch as the recorded ref marked current. It invents no base and does not write over an existing file.
- `weft library install` checks out `sysml.library` of SysML-v2-Release at the pinned commit into a per-user directory, over the network. `weft library path` prints the directory a command would use: the one `--library` or `WEFT_SYSML_LIBRARY` names, then the installed one.
- `weft check [PATH ...]` checks the working tree's sources with sysml-toolkit and the standard library and writes one line per finding as `path:line:column: severity: message`, or the tool's JSON with `--json`. It exits with 0 when the check has no finding, 1 when it has one, and 2 when the command cannot run.
- `weft validate [REF]` runs the profile's SHACL shapes and the project's policy shapes over the working tree, or over a recorded ref at its commit, and writes the results by severity. A Warning does not fail the validation. The exit statuses are those of `weft check`.
- `weft report REF` renders the requirements traceability matrix and the gap analysis of a recorded ref as Markdown, or as JSON with `--json`. `--compare REF` compares the ref with a second one.
- `weft docs REF --output DIR` writes the documentation of a recorded ref as Markdown pages: an index, the traceability matrix and the gap analysis, one page per package, and the PlantUML text of the model's views. Two runs on one model write the same files.
- `weft mcp` serves a project's checkout to an MCP client over standard input and output. Its tools are `check`, `describe_element`, `list_members`, `render_view`, `validate`, `list_intents`, `run_intent`, and `apply_transformation`. It needs the extra `mdd-weft[mcp]`. Every other command runs without that extra.
- `weft sync issues` writes a snapshot of a GitHub repository's issues and pull requests into the checkout, from GitHub's REST API, for the `issues` adapter.

`weft library install` and `weft sync issues` are the commands that make network requests. Every other command, and every tool of `weft mcp`, runs without network access once the standard library is installed.

### What the package derives

- The normative graph of a project, in RDF, from sysml-toolkit's JSON, with each element's IRI minted under the base the project's `weft.toml` names (R2.1 to R2.4, R2.6).
- The projection of the normative graph into the thread's terms: requirements, components, satisfy claims with the verdict of each, and verification cases (R3.1, R3.3).
- The `WeftProfile` library package with the Component, Interface, and Process stereotypes and the trace metadata, and the SHACL shapes for the profile's rules (R4.1, R4.2, R4.4 to R4.6).
- Source holons from four adapters: an F Prime dictionary, a test inventory, JUnit XML test results, and an issue snapshot (R5.1 to R5.4). The package registers a pytest plugin whose option `--weft-inventory=PATH` writes the test inventory of a collected suite.
- One version holon per recorded ref and one model holon per project, in holonic, with membrane validation of each version holon against the policy shapes (R6.1 to R6.6).
- The intent runner and the verification task intent (R7.1, R7.3 to R7.8).

### Requirements this release does not implement

These items of `docs/SPEC.md` are `not-started`:

- R1.5, a test that every run resolves shapes, vocabularies, and libraries with no network request. The commands above make none except the two named, and no test asserts it for every run.
- R4.3, the alignment axioms in `ontology/weft-profile-alignment.ttl`.
- R7.2, the verification status intent.
- R8.3, the architecture maturity measures.
- R11.1 to R11.4, the toolkit identity patch series. The toolkit's identifier of an element therefore changes when the element or an element that owns it is renamed, and an IRI minted from the identifier changes with it. A requirement or concern with a declared short name is minted from that name.
- R12.1 and R12.2, the OWL export and the derived SHACL shapes for instance data.

These items are `in-progress`:

- R2.5, the representation of ordered properties other than `ownedRelationship`.
- R3.2, one definition of the namespace of every vocabulary term.
- R5.4, the issue adapter.
- R8.2, the gap analysis.
- R9.1, the service's capture tools. `lint` is not offered ([zwelz3/weft#126](https://github.com/zwelz3/weft/issues/126)).
- R10.1, the command line's tool surface. `lint`, `describe_element`, `list_members`, `apply_transformation`, and `render_view` have no command and are reached through `weft mcp`.

R9.3, `list_intents` and `run_intent`, is `implemented` and not yet `verified`.

### Known defects

- `weft report` and `weft docs` fail when another recorded ref holds no model ([zwelz3/weft#187](https://github.com/zwelz3/weft/issues/187)).
- A ref under review must be recorded in `weft.toml` before it can be reported ([zwelz3/weft#186](https://github.com/zwelz3/weft/issues/186)).
- `weft report --compare` shows a false Tests change and leaves out the architecture ([zwelz3/weft#188](https://github.com/zwelz3/weft/issues/188)).
- `weft check` and `weft validate` write control and bidirectional format characters from project files to the terminal ([zwelz3/weft#179](https://github.com/zwelz3/weft/issues/179)).

### Pinned dependencies

- sysml-toolkit 0.13.0 at commit `c8d256bdf6638d3f867e61850df332da43a0f9e9`, built with the four patches of `toolkit/patches/` applied (decisions 0002 and 0011). The release's bindings wheels carry the local version label `weft.4`, so their version is `0.13.0+weft.4`.
- The SysML v2 standard library, `sysml.library` of SysML-v2-Release at commit `de1070ae8e79c21532b8004fc663d47b35d0e9fa`.
- holonic 0.9.0 (`holonic==0.9`), from PyPI.

### Installing

The release's assets are Weft's wheel and source distribution and one bindings wheel per platform:

- `mdd_weft-0.0.3-py3-none-any.whl`
- `mdd_weft-0.0.3.tar.gz`
- `sysmlv2-0.13.0+weft.4-cp39-abi3-manylinux_2_39_x86_64.whl`
- `sysmlv2-0.13.0+weft.4-cp39-abi3-win_amd64.whl`
- `sysmlv2-0.13.0+weft.4-cp39-abi3-macosx_11_0_arm64.whl`

`docs/installation.md` gives the commands. Installing the two wheels takes no compiler. Weft runs on Python 3.11, 3.12, and 3.13.

The Linux wheel is tagged `manylinux_2_39`, so it installs only where glibc is 2.39 or later, such as Ubuntu 24.04. A system with an older glibc builds the bindings from a checkout, which takes a few minutes with a cold Rust build cache.

Neither `mdd-weft` nor `sysmlv2` is on PyPI, and the names `weft` and `sysmlv2` there belong to unrelated projects. An installation from the release's wheels still reads three things from the network, and an environment that mirrors packages mirrors each:

- Weft's dependencies from PyPI, with their own dependencies: `holonic==0.9`, `pyshacl>=0.25`, and `rdflib>=7.4,<8`. On Python 3.13 on Linux these resolve to nine distributions: `holonic`, `html5rdf`, `owlrl`, `packaging`, `prettytable`, `pyparsing`, `pyshacl`, `rdflib`, and `wcwidth`. The extra `mcp` adds `mcp>=2.3,<3` and its dependencies.
- The standard library, which `weft library install` fetches with git from `https://github.com/Systems-Modeling/SysML-v2-Release`. A copy of `sysml.library` at the pinned commit, named by `--library` or `WEFT_SYSML_LIBRARY`, replaces the command.
- GitHub's REST API, for `weft sync issues` only.

The repository commits no `pixi.lock`. In a checkout, `pixi run -e dev toolkit` resolves the environment and is the intended command, and `pixi run --frozen` fails because it requires a lock file.
