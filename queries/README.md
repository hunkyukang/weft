# Thread queries

The five SPARQL queries in this directory are the specification for spike 1, step 4 ([zwelz3/weft#2](https://github.com/zwelz3/weft/issues/2)), and for the projection. They are taken from the requirements traceability matrix and the gap analysis in [docs/plans/adopter-capabilities.md](../docs/plans/adopter-capabilities.md), so the spike measures the projection against the queries the adopter runs.

| File | Report | Question |
|---|---|---|
| [requirement-satisfied-by.rq](requirement-satisfied-by.rq) | Traceability matrix | Which elements satisfy each requirement, with the `verify` verdict for each claim |
| [requirement-verified-by.rq](requirement-verified-by.rq) | Traceability matrix | Which verification cases verify each requirement |
| [unsatisfied-requirements.rq](unsatisfied-requirements.rq) | Gap analysis | Which requirements have no satisfying element |
| [unverified-requirements.rq](unverified-requirements.rq) | Gap analysis | Which requirements have no verification case |
| [orphan-components.rq](orphan-components.rq) | Gap analysis | Which components no requirement concerns |

Each file states, in its header comment, the question it answers, the projection terms it uses, and its expected columns. The terms are the ones [docs/graph-contract.md](../docs/graph-contract.md) fixes under Projection vocabulary, in the draft namespace `https://example.org/weft/projection-vocab#` that `weft.vocabulary.PROJECTION` defines (R3.2).

`src/weft/test/test_projection.py` runs each query against the projection of the stand-in pump model, the F Prime ComCcsds model, and the profile corpus. It compares the columns with the ones the query's header states, the rows on the pump model and the corpus with the ones it records, and the row counts on the F Prime model with the ones it records. The same file fails when a query states a namespace for Weft's own terms that differs from `weft.vocabulary`.

## Reports

The `weft` package ships the queries its reports run in `src/weft/queries/`, so they resolve from the installed package (AGENTS.md rule 9). `weft.report.analyze` runs them with rdflib over the union of a ref's projection graphs, the projection and the report graph (decision 0016), and the interior of each source holon that the model holon pairs with the ref by `mdl:resolvedAgainst` (DN7). A report reads no normative graph and no term of the toolkit vocabulary. No query names a graph. A report reads graphs and emits no triple, so it is not part of the [graph contract](../docs/graph-contract.md).

The thread queries above select a requirement by `proj:Requirement`, which the projection mints only for a usage with a declared short name. A report has a row for every thread requirement, so its queries select `proj:ThreadRequirement` and do not copy the thread queries. The report graph's terms carry the verification method, the owner, the framed concerns, the verification cases, the derivations, the trace links, and the labels, so no report query names a standard library identifier. An element is labeled by its `proj:shortName`, then its `proj:qualifiedName`, then its `proj:declaredName`, and a test or a dictionary entry by its name in its source holon.

### Traceability matrix

The matrix has one row per thread requirement (`proj:ThreadRequirement`, `requirements.rq`), as `wsh:RequirementVerificationMethodShape` in `src/weft/shapes/weft-profile.ttl` selects them (maintainer, 2026-12-04): a requirement or concern usage that is not a verification objective, not the requirement a `verify` creates, and not a requirement with no declared short name owned by a requirement, a concern, or a definition of either. A row is labeled by the requirement's short name, then its qualified name, then its declared name, and the rows are ordered by label (R8.1).

| Column | Values | Query |
|---|---|---|
| Name | The requirement's declared name (`proj:declaredName`) | `requirements.rq` |
| Text | The requirement's documentation text (`proj:text`), with its whitespace collapsed | `requirements.rq` |
| Method | `inspect`, `analyze`, `demo`, or `test`, each `proj:verificationMethod` of the requirement: `VerificationMethod` metadata on the requirement, on its definition, on a verification case whose objective verifies it, on that objective, or on a usage of the case, as `wsh:RequirementVerificationMethodShape` accepts it | `verification-methods.rq` |
| Parent | The requirement or concern, or the definition of either, that owns it (`proj:subrequirementOf`) | `requirement-owners.rq` |
| Derived | The `proj:derivedRequirement` of each `proj:Derivation` whose `proj:originalRequirement` is the requirement | `derivations.rq` |
| Satisfied by (verdict) | Each satisfying element of a `proj:SatisfyClaim` on the requirement, with the claim's `proj:verdict`, and each satisfying element of a claim on a requirement that covers it, with the claim's verdict and that requirement | `satisfy-claims.rq`, `requirement-owners.rq`, `framed-concerns.rq` |
| Verification cases | Each verification case whose objective holds a `verify` of the requirement (`proj:verifies`), and each verification case usage typed by such a case (`proj:caseDefinition`) | `verifications.rq` |
| Issues | Each `oslc_rm:trackedBy` target | `requirement-links.rq` |
| Commits | Each `oslc_rm:implementedBy` target | `requirement-links.rq` |
| Tests | Each `oslc_rm:validatedBy` target (basis `validatedBy`), and each test that a paired test inventory tags with the requirement by `tst:taggedWith` (basis `tag`) | `requirement-links.rq` |

A requirement covers each requirement and concern it owns and each concern it frames (`proj:frames`), at any depth, and a satisfy claim on a requirement counts for the requirements it covers. The matrix renders such a claim as `element (verdict, through requirement)`. The standard library's `RequirementCheck::subrequirements` subsets `constraints`, and `concerns` subsets `subrequirements` (`Requirements.sysml`), so a satisfy claim asserts these requirements. A requirement that another references by `require` is a required constraint of it by the same definitions, yet the report does not count a claim on the referencing requirement for it. Covering such a requirement, with a gap kind of its own at warning level, is decided (gap decision 2 in zwelz3/weft#32) and is open as zwelz3/weft#108. A tagged test is reported in the Tests column and not as verification (maintainer, 2026-12-04).

### Components

`weft.report.analyze` returns one section per part usage stereotyped as a component and per satisfying element of a satisfy claim (`components.rq`, `satisfy-claims.rq`), ordered by label. `components.rq` selects a component by `proj:StereotypedPart`, which has no condition that the part has a declared short name, so a component with no short name has a section labeled by its qualified name, as a requirement with no short name has a row.

| Column | Values | Query |
|---|---|---|
| Satisfies | The requirements its satisfy claims name | `satisfy-claims.rq` |
| Dictionary rows | Each entry of a paired dictionary that it defines by `dict:definedBy` | `dictionary-entries.rq` |

A dictionary entry is attached to the component that defines it and not to the requirements the component satisfies, since the dictionary does not say which requirement an entry serves.

### Gap analysis

`weft.report.analyze` computes the gaps about requirements from the rows and the gap about components from the component sections, so a gap and the row or section it is about agree. It lists seven of the eight kinds R8.2 names.

| Kind | Entries |
|---|---|
| `unsatisfied` | Rows with no satisfying element, direct or through a requirement that covers them |
| `unverified` | Rows with no verification case |
| `untested` | Rows whose methods include `test` and that have no test |
| `untracked` | Rows with no issue |
| `unconcerned-component` | Stereotyped components whose section satisfies no requirement |
| `derived-without-original` | Rows that are the `proj:derivedRequirement` of a `proj:Derivation` with no `proj:originalRequirement`: a derivation with no `#original` end, or whose `#original` end references no requirement (`derivations-without-original.rq`) |
| `violated-claim` | Satisfy claims whose `proj:verdict` is `violated`, with the requirement and the satisfying element |

The `untested` kind is step 5 of the demonstration ([docs/outreach/openmbee-2027-proposal.md](../docs/outreach/openmbee-2027-proposal.md)): a requirement that states the method `test` and has no traced test. The eighth kind R8.2 names, issue keys in the model that resolve to no synchronized issue, is not computed, because no source holon holds synchronized issues until the issue adapter exists (R5.4). The rendered gap analysis says so. The model in `src/weft/test/data/gaps/` has exactly one gap of each computed kind, and the model in `src/weft/test/data/report-cases/` holds a method at each place the profile accepts one and a method given as a sequence, a usage of a verification case definition, nested and framed requirements of satisfied requirements, two concerns that frame each other, a requirement and a component with no short name, a named requirement in an unnamed part, labeled by its declared name, and a satisfying element that is not stereotyped.

### Comparison of two refs

`weft.report.compare` matches rows and components by IRI and gaps by their kind and the IRIs they name. It returns the requirements only the second ref has, the requirements only the first ref has, each requirement whose rendered columns differ with the values each column gains and loses, the same three lists for components, the gaps only the second ref has, and the gaps only the first ref has.

### The command

`weft report REF` derives every ref the configuration records from a git checkout, builds the holons with the source holons the configuration's `[source.<name>]` tables name ([docs/graph-contract.md](../docs/graph-contract.md), Configuration), and writes the matrix, the component sections, and the gap analysis of `REF` as Markdown, or as JSON with `--json`. `--compare BASE` adds the comparison of `BASE` with `REF`. `--configuration` names the project's `weft.toml` in the working tree, and `weft report --help` lists the other options. The command makes no network request (AGENTS.md rules 1 and 9). A failure, including a source file that cannot be read and a toolkit error of several lines, is written to standard error as one line, and the command exits with status 1. A message of several lines is shortened to its first line, with its second when the first ends with a colon, and the count of the lines left out.

Each ref is derived with the `weft.toml` at its commit, and a dictionary or a test inventory is read for the ref that configuration pairs it with (decision 0010). The working tree's file gives the recorded refs, the base the holons are minted under, the test reports, which pair with no ref, the whole configuration of a ref whose commit holds no `weft.toml` at that path, and the `[model]` settings of a ref whose commit's file holds no `[model]` table ([docs/graph-contract.md](../docs/graph-contract.md), Holons). The line under a report's title names the working tree's file by its object id for such a ref. An uncommitted edit to a ref's `shapes` patterns, its `[library-package]` bases, or the `[source]` tables paired with it therefore changes only the refs that fall back to the working tree's configuration; every other ref reads them at its commit. The `[project]` base and the `[key-kind]` bases are read at each ref's commit for its derivation and its paired sources, and from the working tree for the holons' IRIs and the test reports, so an uncommitted edit to them reaches every ref. Every `[source]` table in the working tree's file is checked against the recorded refs, so an uncommitted table that names an unrecorded ref fails the command for every ref. A report reads the source holons paired with its ref and no other, so a test report is not read by any ref's report.

The F Prime pair records its sources at each tag ([docs/outreach/openmbee-2027-proposal.md](../docs/outreach/openmbee-2027-proposal.md)): `fprime-base` holds the dictionary and the test inventory at `fa2fe56`'s parent, and `fprime-capture` the dictionary at `fa2fe56` and the test inventory at its parent. In a checkout where the tags `fprime-base` and `fprime-capture` point at the commits `models/fprime-comccsds/weft.toml` records, this command writes the report of the captured ref and its comparison with the base ref:

```console
weft report fprime-capture --compare fprime-base \
  --configuration models/fprime-comccsds/weft.toml --root . \
  --sources 'models/fprime-comccsds/*.sysml' --profile
```

SVC-COMQUEUE-013's row on the captured ref has the method `test`, the satisfying component `ComCcsds.comQueue`, and no test, and the `untested` kind lists it. The comparison lists SVC-COMQUEUE-013 as new, its `unverified`, `untested`, and `untracked` entries as new gaps, and `ComCcsds.comQueue` as a changed component that gains SVC-COMQUEUE-013 and the four drop-count channels. `main`'s `weft.toml` pairs the test inventory at `433db6e` with `main`, so the report of `main` lists the five tests tagged with SVC-COMQUEUE-013 in that row.

## Model documentation

`weft docs REF --output DIR` writes the documentation of a recorded ref as Markdown pages: `index.md`, `traceability.md` with the matrix and the gap analysis as `weft report REF` writes them and without the commit's hash or the object ids of the working tree's `weft.toml` (the index states that the configuration or the `[model]` settings were read from the working tree, when they were), `views.md` with the PlantUML text of each of sysml-toolkit's tree, interconnection, state, action, sequence, and case views that the model has content for (`weft.toolkit.VIEWS`), one page per package under `packages/`, and `unpackaged.md` for the named elements no package owns. `weft.documentation.read_model` reads the package pages with the queries in `src/weft/queries/documentation/`, over the union of the ref's normative graph, its projection, and its report graph. The queries of a report are not run again, and no query names a graph. The command reads graphs and emits no triple, so it is not part of the [graph contract](../docs/graph-contract.md).

| Query | Rows | Read from |
|---|---|---|
| `packages.rq` | Each `sysml:Package` and `sysml:LibraryPackage` with its qualified name | Normative graph |
| `elements.rq` | Each element that declares a name or a short name, with its metaclass, its owning namespace, and its qualified name | Normative graph |
| `owners.rq` | The owning namespace of each element, from which the page of an element is the nearest package among its owners | Normative graph |
| `documentation.rq` | The body of each documentation comment and the element it documents | Normative graph |
| `metadata.rq` | Each metadata usage's definition and the element it annotates, for the definitions the model or a library package declares | Normative graph |
| `links.rq` | The satisfy claims in both directions, the objectives of verification cases in both directions, the verification methods, and the trace links to issues, commits, tests, test scripts, and decision records | Projection and report graph |
| `interface-ends.rq` | The ends of each interface definition and usage, with each end's type and the feature a usage connects it to | Normative graph |

A package page lists an element by its name relative to the package, with its metaclass, its short name, the metadata definitions that annotate it, its documentation, and its links. A link to another element is written with the element's short name, or its qualified name when it declares none. A trace link is written with its key and the IRI the configuration's key kind gives it. `src/weft/test/test_documentation.py` compares each query's columns with its header, the pages of the profile corpus and the F Prime model with the rows it records, and asserts that the corpus has a row for every relation `links.rq` returns.
