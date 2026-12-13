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

The thread queries above select a requirement by `proj:Requirement`, which the projection mints only for a usage with a declared short name. A report has a row for every thread requirement, so its queries select `proj:ThreadRequirement` and do not copy the thread queries. The report graph's terms carry the verification method, the owner, the framed concerns, the verification cases, the derivations, the trace links, and the labels, so no report query names a standard library identifier. An element is labeled by its `proj:shortName`, then its `proj:qualifiedName`, then its `proj:declaredName`, and a test or a dictionary entry by its name in its source holon. An issue and a commit are labeled by their IRIs.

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
| Issues | Each `oslc_rm:trackedBy` target, with its state when an issue snapshot is paired with the ref (below) | `requirement-links.rq`, `issue-states.rq` |
| Commits | Each `oslc_rm:implementedBy` target | `requirement-links.rq` |
| Tests | Each `oslc_rm:validatedBy` target (basis `validatedBy`), and each test that a paired test inventory tags with the requirement by `tst:taggedWith` (basis `tag`), with its state when a test inventory is paired with the ref or the model names a test report (below) | `requirement-links.rq`, `inventoried-tests.rq`, `test-results.rq` |

A requirement covers each requirement and concern it owns and each concern it frames (`proj:frames`), at any depth, and a satisfy claim on a requirement counts for the requirements it covers. The matrix renders such a claim as `element (verdict, through requirement)`. The standard library's `RequirementCheck::subrequirements` subsets `constraints`, and `concerns` subsets `subrequirements` (`Requirements.sysml`), so a satisfy claim asserts these requirements. A requirement that another references by `require` is a required constraint of it by the same definitions, yet the report does not count a claim on the referencing requirement for it. Covering such a requirement, with a gap kind of its own at warning level, is decided (gap decision 2 in zwelz3/weft#32) and is open as zwelz3/weft#108. A tagged test is reported in the Tests column and not as verification (maintainer, 2026-12-04).

An issue snapshot paired with the ref gives each linked issue its state (R5.4). The Issues column renders `issue (trackedBy, open)`, or `issue (trackedBy, closed: completed)` when the snapshot gives the issue's `iss:stateReason`, and `issue (trackedBy, not synchronized)` for an issue the snapshot does not hold. A pull request is an issue of the snapshot, so a key that names one has its state. A ref paired with no issue snapshot renders `issue (trackedBy)`. A ref pairs with one issue snapshot, so a report shows one state of an issue ([docs/graph-contract.md](../docs/graph-contract.md), Holons). The report's first lines state the paired snapshot's source holon and its `mdl:synchronizedAt`, which `weft.report.synchronizations` reads from the source holon's context. A report never synchronizes: it reads the snapshot the source table names from git, as it reads every source ([docs/graph-contract.md](../docs/graph-contract.md), Issue snapshots).

A test inventory paired with the ref gives each test that a `validatedBy` key names its place in the inventory, and a test report gives each linked test its latest results (R5.2, R5.3, decision 0022). The Tests column renders `test (validatedBy, inventoried, passed at commit)`, with `not inventoried` for a test the inventory does not hold and `no result` for a test no report holds a result of. A test listed by its tag is a row of the inventory, so it is rendered `test (tag, passed at commit)`. A ref paired with no test inventory renders no inventory state, and a model that names no test report renders no result. A test report pairs with no ref, so `weft.report.result_graph` reads the interior of every source holon whose `mdl:adapter` is `test-results`, for every ref, and each result is rendered with the commit its run tested (`tst:ranAt`), labeled by its IRI. A result is a latest result of its test unless another result of the test has a later `tst:startedAt`. The latest results of a test are therefore the results with its greatest start time and the results with no start time ([docs/graph-contract.md](../docs/graph-contract.md), Test results). Two latest results are rendered one after the other, separated by `, `.

### Components

`weft.report.analyze` returns one section per part usage stereotyped as a component and per satisfying element of a satisfy claim (`components.rq`, `satisfy-claims.rq`), ordered by label. `components.rq` selects a component by `proj:StereotypedPart`, which has no condition that the part has a declared short name, so a component with no short name has a section labeled by its qualified name, as a requirement with no short name has a row.

| Column | Values | Query |
|---|---|---|
| Satisfies | The requirements its satisfy claims name | `satisfy-claims.rq` |
| Dictionary rows | Each entry of a paired dictionary that it defines by `dict:definedBy` | `dictionary-entries.rq` |

A dictionary entry is attached to the component that defines it and not to the requirements the component satisfies, since the dictionary does not say which requirement an entry serves.

### Gap analysis

`weft.report.analyze` computes the gaps about requirements from the rows and the gap about components from the component sections, so a gap and the row or section it is about agree. It lists seven of the eight kinds R8.2 names for every ref (`weft.report.GAP_KINDS`), the eighth and one more for a ref paired with an issue snapshot (`weft.report.ISSUE_GAP_KINDS`), and one for a ref paired with a test inventory (`weft.report.TEST_GAP_KINDS`).

| Kind | Entries |
|---|---|
| `unsatisfied` | Rows with no satisfying element, direct or through a requirement that covers them |
| `unverified` | Rows with no verification case |
| `untested` | Rows whose methods include `test` and that have no test |
| `untracked` | Rows with no issue |
| `unconcerned-component` | Stereotyped components whose section satisfies no requirement |
| `derived-without-original` | Rows that are the `proj:derivedRequirement` of a `proj:Derivation` with no `proj:originalRequirement`: a derivation with no `#original` end, or whose `#original` end references no requirement (`derivations-without-original.rq`) |
| `violated-claim` | Satisfy claims whose `proj:verdict` is `violated`, with the requirement and the satisfying element |
| `unsynchronized-issue` | With an issue snapshot: each `oslc_rm:trackedBy` target the snapshot does not hold, with the element whose trace metadata names it |
| `closed-issues` | With an issue snapshot: rows that have an issue, whose every issue the snapshot holds as closed, and that have an entry of one of the seven kinds above |
| `uninventoried-test` | With a test inventory: each `oslc_rm:validatedBy` target of a row that the inventory does not hold, with the requirement whose trace metadata names it |

The `untested` kind is step 5 of the demonstration ([docs/outreach/openmbee-2027-proposal.md](../docs/outreach/openmbee-2027-proposal.md)): a requirement that states the method `test` and has no traced test. The eighth kind R8.2 names, issue keys in the model that resolve to no synchronized issue, is `unsynchronized-issue`. It is computed only for a ref paired with an issue snapshot, and the rendered gap analysis of any other ref says that it is not listed, because no source holon holds synchronized issues (R5.4). A snapshot of a repository with no issue is a snapshot, so every issue key of a ref paired with it is listed. `closed-issues` is the gap [docs/plans/adopter-capabilities.md](../docs/plans/adopter-capabilities.md) (Issue systems) describes: a requirement whose issues are all closed and that is still unsatisfied, unverified, untested, derived with no original, or the requirement of a violated claim. An issue closed as `not_planned` counts as closed. R8.2 does not name this kind. `uninventoried-test` lists a `validatedBy` key that resolves to no test of the paired test inventory: a test that was renamed or removed, a key in a form the key kind does not state ([docs/graph-contract.md](../docs/graph-contract.md), Identity of tests and commits across the model and the adapters), or a key that names a class or a parametrized function and not one test. R8.2 does not name this kind either, and a `validatedBy` key on a verification case, which the derivation emits as `oslc_qm:usesTestScript`, is not checked. The model in `src/weft/test/data/gaps/` has exactly one gap of each of the seven kinds, one of each of the two issue kinds with the snapshot `src/weft/test/data/gaps/issues.csv`, and one `uninventoried-test` entry with the inventory `src/weft/test/test_report.py` pairs with it, and the model in `src/weft/test/data/report-cases/` holds a method at each place the profile accepts one and a method given as a sequence, a usage of a verification case definition, nested and framed requirements of satisfied requirements, two concerns that frame each other, a requirement and a component with no short name, a named requirement in an unnamed part, labeled by its declared name, and a satisfying element that is not stereotyped.

### Comparison of two refs

`weft.report.compare` matches rows and components by IRI and gaps by their kind and the IRIs they name. It returns the requirements only the second ref has, the requirements only the first ref has, each requirement whose rendered columns differ with the values each column gains and loses, the same three lists for components, the gaps only the second ref has, and the gaps only the first ref has.

### The command

`weft report REF` derives every ref the configuration records from a git checkout, builds the holons with the source holons the configuration's `[source.<name>]` tables name ([docs/graph-contract.md](../docs/graph-contract.md), Configuration), and writes the matrix, the component sections, and the gap analysis of `REF` as Markdown, or as JSON with `--json`. `--compare BASE` adds the comparison of `BASE` with `REF`. `--configuration` names the project's `weft.toml` in the working tree, and `weft report --help` lists the other options. The command makes no network request (AGENTS.md rules 1 and 9); `weft sync issues` is a separate command. A failure, including a source file that cannot be read and a toolkit error of several lines, is written to standard error as one line, and the command exits with status 1. A message of several lines is shortened to its first line, with its second when the first ends with a colon, and the count of the lines left out.

Each ref is derived with the `weft.toml` at its commit, and a dictionary, a test inventory, or an issue snapshot is read for the ref that configuration pairs it with (decision 0010). The working tree's file gives the recorded refs, the base the holons are minted under, the test reports, which pair with no ref, and the whole configuration of a ref whose commit holds no `weft.toml` at that path ([docs/graph-contract.md](../docs/graph-contract.md), Holons). An uncommitted edit to a ref's `shapes` patterns, its `[library-package]` bases, or the `[source]` tables paired with it therefore changes only the refs that fall back to the working tree's configuration; every other ref reads them at its commit. The `[project]` base and the `[key-kind]` bases are read at each ref's commit for its derivation and its paired sources, and from the working tree for the holons' IRIs and the test reports, so an uncommitted edit to them reaches every ref. Every `[source]` table in the working tree's file is checked against the recorded refs, so an uncommitted table that names an unrecorded ref fails the command for every ref. A report reads the source holons paired with its ref and no other, so a test report is not read by any ref's report.

The F Prime pair records its sources at each tag ([docs/outreach/openmbee-2027-proposal.md](../docs/outreach/openmbee-2027-proposal.md)): `fprime-base` holds the dictionary and the test inventory at `fa2fe56`'s parent, and `fprime-capture` the dictionary at `fa2fe56` and the test inventory at its parent. In a checkout where the tags `fprime-base` and `fprime-capture` point at the commits `models/fprime-comccsds/weft.toml` records, this command writes the report of the captured ref and its comparison with the base ref:

```console
weft report fprime-capture --compare fprime-base \
  --configuration models/fprime-comccsds/weft.toml \
  --sources 'models/fprime-comccsds/*.sysml' --profile
```

SVC-COMQUEUE-013's row on the captured ref has the method `test`, the satisfying component `ComCcsds.comQueue`, and no test, and the `untested` kind lists it. The comparison lists SVC-COMQUEUE-013 as new, its `unverified`, `untested`, and `untracked` entries as new gaps, and `ComCcsds.comQueue` as a changed component that gains SVC-COMQUEUE-013 and the four drop-count channels. `main`'s `weft.toml` pairs the test inventory at `433db6e` with `main`, so the report of `main` lists the five tests tagged with SVC-COMQUEUE-013 in that row.
