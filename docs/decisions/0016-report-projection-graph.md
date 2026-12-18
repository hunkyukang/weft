# 0016. The report terms extend the projection in a report graph of their own

- Status: accepted (the direction 2026-12-07, the terms and the graph IRI 2026-12-08, for [zwelz3/weft#114](https://github.com/zwelz3/weft/issues/114)); the trace dependency terms added 2026-12-08 at the maintainer's request, for [zwelz3/weft#94](https://github.com/zwelz3/weft/issues/94); amended 2026-12-18 by the maintainer's ruling on [zwelz3/weft#202](https://github.com/zwelz3/weft/issues/202): the comparison of architecture elements (R8.5) reads each ref's normative graph
- Date: 2026-12-08
- Amends: [0010](0010-model-holon.md)
- Implements: W4 of the direction review of 2026-12-07 ([zwelz3/weft#32](https://github.com/zwelz3/weft/issues/32))
- Amended by: [0018](0018-verification-case-subject-and-tests.md), proposed, which on its acceptance adds `proj:caseSubject` and the restated `oslc_qm:usesTestScript` triples, terms an intent reads rather than the matrix or the gap analysis

## Context

DN7 of [docs/SPEC.md](../SPEC.md) states that each report is a set of SPARQL queries over the projection and the adapter holons. The traceability matrix and the gap analysis of [zwelz3/weft#104](https://github.com/zwelz3/weft/pull/104) (R8.1, R8.2) read the normative graph instead, because the projection of graph contract 0.7.0 carries none of the facts they need: the thread requirements without a short name, the stereotyped parts without a short name, each requirement's verification method, the owner of a nested requirement or concern, framed concerns, the verification cases of requirements without a short name and the usages of those cases, derivation connections with their ends, the trace links, and the names and documentation text the reports print. #104's queries name the standard library's `VerificationMethod` metadata, its `VerificationMethodKind` literals, and the `RequirementDerivation` metadata by `urn:uuid` identifiers, so a report depends on OMG's identifiers as well as on the toolkit vocabulary.

The maintainer decided on 2026-12-07 that reports read the projection, that the projection is extended with the terms the reports need in a contract increment, and that those terms are stored in a projection named graph of their own.

Weft mints every holon it builds under the project's base, and each layer graph of a holon as `{holon IRI}/{layer}` ([docs/graph-contract.md](../graph-contract.md), IRI minting). holonic's `add_projection` names a holon's default projection graph `{holon IRI}/projection`, and holonic's own tests register a further projection as `{holon IRI}/projection/{name}`. holonic `4bb7e46` registers a graph Weft stores with `register_layer`, and a holon may register any number of graphs in one role.

## Decision

### The report graph

Each version holon has a second projection graph, the report graph, at `{version holon IRI}/projection/report`. `weft.holons.build_holons` stores it with the backend's `put_graph` and registers it with `register_layer(holon, graph, "projection")`, beside the projection graph `{version holon IRI}/projection`. The IRI extends the projection layer's IRI by one segment, as holonic names a further projection. It cannot equal a holon IRI, because every holon IRI Weft mints has an escaped name with no `/` after its kind. It stays under the project's base (AGENTS.md rule 4).

A reader tells the two graphs apart by IRI: both are `cga:hasProjection` of the version holon, and the one whose IRI ends in `/projection/report` is the report graph. The two graphs also share no term except `proj:shortName`, and a test asserts it. A report reads the union of the two projection graphs and the interiors of the source holons paired with the ref, and no normative-graph term. The comparison of architecture elements (R8.5 of [docs/SPEC.md](../SPEC.md)) is the exception. The maintainer ruled on 2026-12-18 ([zwelz3/weft#202](https://github.com/zwelz3/weft/issues/202)) that it reads each ref's normative graph by SELECT queries, as `weft docs` reads its package pages (R8.4), and that it emits no triple. It matches elements by qualified name until element identifiers are stable across refs (R11.1 to R11.3, [zwelz3/weft#45](https://github.com/zwelz3/weft/issues/45)), which the maintainer asked to be prioritized.

The source holons' report data stays where it is. Dictionary entries (`dict:definedBy`), test tags (`tst:taggedWith`), and test and entry names are read from the source holons' interiors, which DN7 names as the reports' second input. The report graph is derived from the normative graph alone.

### The terms

The terms are in the projection vocabulary, `src/weft/vocabularies/projection.ttl`, under the draft `proj:` namespace (R3.2). Each graph pattern is a CONSTRUCT query in `src/weft/construct/report/`, one file per term group (R3.1). No query mints an IRI: each node is the normative graph's IRI for the element, a projection vocabulary individual, or a trace link's target.

| Term | Kind | Domain | Range | Query |
|---|---|---|---|---|
| `proj:ThreadRequirement` | Class | | | `thread-requirements.rq` |
| `proj:text` | Datatype property | `proj:ThreadRequirement` | `xsd:string` | `thread-requirements.rq` |
| `proj:StereotypedPart` | Class | | | `stereotyped-parts.rq` |
| `proj:shortName`, `proj:qualifiedName`, `proj:declaredName` | Datatype property | None declared | `xsd:string` | `labels.rq` |
| `proj:verificationMethod` | Object property | None declared | `proj:VerificationMethod` | `verification-methods.rq` |
| `proj:VerificationMethod` | Class, `owl:oneOf` the individuals `proj:inspect`, `proj:analyze`, `proj:demo`, `proj:test` | | | None; the vocabulary declares the individuals |
| `proj:subrequirementOf` | Object property | None declared | None declared | `subrequirements.rq` |
| `proj:frames` | Object property | None declared | None declared | `framed-concerns.rq` |
| `proj:verifies` | Object property | None declared | None declared | `verification-cases.rq` |
| `proj:caseDefinition` | Object property | None declared | None declared | `verification-cases.rq` |
| `proj:Derivation` | Class | | | `derivations.rq` |
| `proj:originalRequirement`, `proj:derivedRequirement` | Object property | `proj:Derivation` | None declared | `derivations.rq` |
| `oslc_rm:trackedBy`, `oslc_rm:implementedBy`, `oslc_rm:validatedBy`, and the profile's `decidedBy` | Object property | | | `trace-links.rq` |
| `proj:TraceDependency` | Class | | | `trace-dependencies.rq` |
| `proj:traceClient`, `proj:traceSupplier` | Object property | `proj:TraceDependency` | None declared | `trace-dependencies.rq` |

- A thread requirement is a requirement or concern usage as the profile's `wsh:RequirementVerificationMethodShape` selects them: not a verification objective, not the requirement a `verify` creates, and not a requirement without a declared short name owned by a requirement, a concern, or a definition of either. Each carries the text of each of its documentation comments as `proj:text`.
- A stereotyped part is a part usage the pattern of `construct/components.rq` selects, without that query's condition that the part has a declared short name.
- `labels.rq` gives each requirement, concern, and verification case usage or definition, each part usage, each satisfying element of a `satisfy` usage, and each client and supplier of a trace dependency its declared short name, qualified name, and declared name, when it has them.
- `proj:verificationMethod` links a requirement or concern usage to each method that `VerificationCases::VerificationMethod` metadata states for it, on the usage, on its definition, on a verification case whose objective verifies it, on that objective, or on a usage of the case, as `wsh:RequirementVerificationMethodShape` accepts it. A `kind` given as a sequence gives each of its literals. The query maps each `VerificationMethodKind` literal, named by its `urn:uuid` identifier, to the vocabulary individual of the same name, so a report names no library identifier. The method is a reference in SysML, so the property is an object property (AGENTS.md rule 5).
- `proj:subrequirementOf` links a requirement or concern usage to the requirement usage, concern usage, or definition of either that owns it (`tk:owningNamespace`).
- `proj:frames` links the owning namespace of a `FramedConcernMembership` to its `referencedConcern`.
- `proj:verifies` links a verification case usage or definition to each requirement a `verify` in its objective verifies, whether or not the requirement has a declared short name. `proj:caseDefinition` links a verification case usage to each verification case definition that is its `tk:definition`. The toolkit gives a usage that subsets or redefines another case usage the definitions of that usage, and gives no definition a `tk:definition`.
- A derivation is a connection that `RequirementDerivation::DerivationMetadata` annotates. `proj:originalRequirement` and `proj:derivedRequirement` link it to the requirement each end that `OriginalRequirementMetadata` or `DerivedRequirementMetadata` annotates references. A derivation with no original end, or whose original end references no requirement, has no `proj:originalRequirement`, so the gap analysis reports its derived requirement as derived without an original.
- The trace links are restated under the properties the normative graph emits them as ([docs/graph-contract.md](../graph-contract.md), Trace links), so the trace kind is the property. The report graph adds no Weft term for them, because decision [0013](0013-trace-metadata.md) chose OSLC RM's properties and [zwelz3/weft#97](https://github.com/zwelz3/weft/issues/97) keeps alignment out of the instance data.
- A trace dependency is a dependency that a metadata usage annotates whose metadata definition is `WeftProfile::Trace`, recognized by its qualified name, or a specialization of it through `Subclassification` elements, as the profile's `wsh:LinkedRequirementShortNameShape` reads the kind (decision 0013, [zwelz3/weft#94](https://github.com/zwelz3/weft/issues/94)). `proj:traceClient` links it to each of its clients and `proj:traceSupplier` to each of its suppliers, so `#trace dependency a to b;` gives `a` as the client and `b` as the supplier. A dependency with no metadata, a dependency that only another kind such as `ModelingMetadata::Refinement` annotates, and a dependency annotated by a metadata definition that is named `Trace` outside `WeftProfile` and specializes no `WeftProfile::Trace` are not trace dependencies. The ends declare no range, because SysML lets any element be a client or a supplier. Neither property is emitted with a literal (AGENTS.md rule 5).

The existing terms keep their definitions, and the projection graph `{holon IRI}/projection` holds the same triples as under contract 0.7.0. `proj:Requirement` still types only requirements and concerns with a declared short name, and `proj:Component` only stereotyped parts with one. `proj:verifiedBy` still links only short-named requirements. `proj:shortName` declares no domain, and the report graph gives it to more elements than the projection graph does.

## Consequences

The reports of #104 can be computed from the two projection graphs and the source holons only. For each of #104's queries at `3d9d847`, a query over these terms returned the same rows, when this record was written, on the stand-in pump model, the profile corpus, the F Prime model, and #104's `report-cases` and `gaps` fixtures, except that `proj:verificationMethod` has no subject that is not a requirement or concern usage. The report keeps only requirement rows, so the difference does not reach it.

A portal without `cga:sourceLayer` reads every projection graph of its source holon (decision 0010, behavior 7), so a traversal from a version holon carries the report graph as well as the projection graph.

The graph contract's increment is additive: one graph IRI pattern per version holon, the terms above, and their triples. The profile corpus model gains a framed concern so that the corpus uses `proj:frames` (AGENTS.md rule 8). Its `#trace dependency cabling to transferRate;` exercises the trace dependency terms.

A report tells a trace link from a refinement or a plain dependency by `proj:TraceDependency` and needs no library identifier or normative-graph term to do so.

## Alternatives considered

- Widening `proj:Requirement` to the thread requirements, `proj:Component` to every stereotyped part, and `proj:verifiedBy` to every requirement would avoid three new terms. Each changes an existing term's extension and the projection graph's triples, which is a migration for every consumer of contract 0.7.0 (AGENTS.md rule 3).
- A vocabulary of its own for the report terms would separate them by namespace. One namespace keeps a single draft definition until [zwelz3/weft#15](https://github.com/zwelz3/weft/issues/15) chooses the domain, and the graph IRI already separates the two graphs.
- The verification method as a string literal, or as the library's `urn:uuid` literal, would need no vocabulary individual. A string emits a reference as a literal (AGENTS.md rule 5), and the library identifier puts OMG's identifiers back into every report.
- The report graph at `{holon IRI}/report` would read as a fifth layer, which holonic does not have.
- One property from each client of a trace dependency to each of its suppliers would need no class. It drops the dependency as a node, so a report could not tell one dependency with two clients from two dependencies, and the trace links would take a form other than the derivations'.
- The type `proj:TraceDependency` with no end properties would leave a report to read the ends from the normative graph's `tk:client` and `tk:supplier`, which this decision keeps reports from reading.
- Terms for architecture facts in the report graph, an additive contract increment, would have kept the comparison of architecture elements (R8.5) off the normative graph, and the maintainer left them to [zwelz3/weft#206](https://github.com/zwelz3/weft/issues/206) for consumers other than the comparison.
