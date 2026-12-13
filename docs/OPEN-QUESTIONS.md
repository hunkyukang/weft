# Open questions

Design questions that are not yet decided. Each entry states the question, what is known, and the current leaning. A question leaves this file when a decision record in `docs/decisions/` settles it.

## OQ1. Reasoning

Reasoning is deferred. OWL reasoning over the exported class layer would detect contradictions that SHACL cannot, for example an element stereotyped as a process whose definition is aligned to a BFO material entity, where BFO declares the two disjoint. Deferring reasoning also defers most of the value of BFO/CCO alignment (OQ4), because without a reasoner or a query that uses the aligned categories the alignment serves as documentation.

Undecided when reasoning becomes a priority is where it runs. The deployed store is Fuseki, where a dataset can be configured with one of Jena's rule-based reasoners (RDFS or an OWL rule set); inferences then stay current, and coverage is limited to what the rule set implements. A DL reasoner run in CI covers more of OWL 2 and produces results only at build time.

## OQ2. Element identity

sysml-toolkit derives each user element's identifier from model structure and names, and documents identifier schemes 2 and 3 with a migration function between them. A rename therefore changes the renamed element's identifier. Decision records, trace links, and the Flexo mirror (decision 0001) all need identifiers that survive edits.

Current leaning, in two parts:

- Every element that the thread links to (requirements, interfaces, components, decisions) carries a declared short name, for example `requirement <'REQ-014'> brakeResponse`. A shape or lint rule enforces this. Weft mints the element's IRI from the short name under a namespace the project controls, and not from the derived identifier or the qualified name, because moving an element changes its qualified name.
- Element-level identity for the mirror is kept in a sidecar map in git (qualified path to UUID), updated by tooling when an element is renamed or moved.

Spike 1 ([spike/RESULTS.md](../spike/RESULTS.md)) measured both parts against toolkit 0.10.2, whose CLI emits only scheme 2. M1: a rename, an insertion among named members, a move within a package, and a reorder change only the edited element's subtree (the rename changed all 29 ids in its subtree and none of the other 478). Adding, removing, or extracting a member above the model's six `satisfy` usages in their package changes every id in those usages (120) and hands 4 or 5 surviving positional ids to different `satisfy` usages. The `satisfy` usages are positional because each takes the name of the requirement it references, and the requirement of that name already holds it in the same package. Moving a requirement to another package hands its id to the `satisfy` usage that references it. A sidecar map keyed by qualified path has no key for a `satisfy` usage, and a map keyed by id cannot detect a reassigned id. M2: two projects that pass the toolkit the same source names share their document root ids, and share every id when the content is identical too; with root-qualified or absolute source names no id is shared, and one project converted from two checkout locations with absolute paths shares no id. The source name Weft passes to the toolkit is therefore part of element identity. Scheme 3 remains unmeasured; spike 2 (next paragraph) found it reachable only through the Rust API.

Spike 2 ([spike/RESULTS.md](../spike/RESULTS.md), step 4) built the toolkit's Python bindings (`sysmlv2-py`) at the same pinned commit and found scheme 3 unreachable from textual notation there too. The bindings expose four `Session` constructors (`from_files`, `from_sources`, `from_interchange_json`, `from_compact_cbor`); the first three build with scheme 2, and `from_compact_cbor` keeps the graph format a payload already names, so it opens a scheme-3 payload but cannot produce one. Neither `Session::from_sources_with_graph_format` (in `sysmlv2-transform`) nor `Model::with_graph_format` (in `sysmlv2-model`), the two Rust-level entry points `IDS.md` documents for scheme 3, is wrapped. At 0.10.2, neither the CLI nor the Python bindings can build a scheme-3 model from text, so M1 and M2 for scheme 3 remain unmeasured until a release adds that wrapper (`spike/ids/test_probe_scheme3.py`, run against that release's checkout, detects one) or until measuring it is worth a Rust harness of its own.

Release 0.13.0 (pinned on 2026-12-02, decision 0002) adds `graph_format` to the bindings' `from_files` and `from_sources`, so scheme 3 is reachable from Python; `spike/ids/test_probe_scheme3.py` fails against its checkout, as written to. Its `IDS.md` documents that a document's root id derives from the source name and recommends project-relative source names, and keeps stable identity across renames as backlog unchanged. On 2026-12-02 the maintainer chose to write that identity change in Weft as a patch series for upstream (decision 0011); [docs/plans/toolkit-identity-patch.md](plans/toolkit-identity-patch.md) is its design, under which identity follows the source text through edits and the sidecar map is the toolkit's.

Undecided: whether the sidecar map suffices once thread links to `satisfy` claims are keyed by requirement and satisfying element rather than by toolkit id, or whether the upstream identity issue ([docs/outreach/sysml-toolkit-rename-stable-identity.md](outreach/sysml-toolkit-rename-stable-identity.md)) becomes a blocker. The derivation passes the toolkit each file's path relative to the project root, with `/` separators, and reads each file with LF line ends ([docs/graph-contract.md](graph-contract.md), IRI minting; R2.4 of [docs/SPEC.md](SPEC.md)).


The 2026-11-26 decision brief (item C1) chose to identify requirements by declared short name (decision 0008), `satisfy` claims by their two ends, and other linked elements through a thin sidecar map; the challenge is tracked in [zwelz3/weft#12](https://github.com/zwelz3/weft/issues/12).

## OQ3. Versions and holons

Each ref (a branch head or a baseline) is a holon whose interior holds that version's normative graph. Element IRIs are stable across version holons, so the IRI identifies the element over its lifetime and the named graph identifies its state at one version. A query that does not scope by graph sees every version's statements at once; thread queries therefore go through a helper that requires a version.

A holon per commit was considered and rejected, because it materializes every commit, which Flexo avoids by materializing only referenced commits. Inferring the latest version from the newest provenance timestamp was rejected, because with more than one branch it selects whichever branch changed last. The current version is a recorded ref.

Decision 0010 settles how the model is addressed across versions. Version holons are minted per recorded ref and are members of one model holon per model, which records the current ref and reaches each version holon through an icon portal.

Two versions cannot share a holon. holonic validates the union of a holon's interior graphs against the union of its boundary graphs, and `traverse()` injects into the first registered interior, so a holon holding two versions would be validated as one merged model.

Open is how a holon's interior refers to a Flexo snapshot when the mirror is in use. A holonic backend that reads through Flexo's per-ref endpoints is the leading option, with holonic's own registry, boundary, and context graphs kept outside the graphs Flexo manages.

## OQ4. Ontology export and reuse

Ontologies are exported from SysML library packages so that a domain definition is reused across models rather than minted again by each one. A library package derives to one ontology with its own namespace and `owl:versionIRI`, and a model that imports the library in SysML derives an ontology that `owl:imports` it. Class IRIs come from the library namespace and the declared name, so two models importing the same library version produce the same class IRIs.

Definitions and specialization derive to OWL classes and `rdfs:subClassOf` without loss. Usages with contextual features, redefinition in context, and feature chains have no direct OWL equivalent, so reusable knowledge belongs in definitions inside library packages. Spike 1 (M4) exported 16 of 16 definitions as classes and 9 of 11 nested typed features as object properties. The two that did not export are scalar-valued (`Real`, `Boolean`), and the spike's exporter emits no `owl:DatatypeProperty`, so they are a gap in the exporter rather than evidence for the limitation above. The spike's library declares no specialization, and its export emits no `owl:Ontology`, `owl:versionIRI`, or `owl:imports`, so the `rdfs:subClassOf` derivation and the per-library ontology with imports are untested on that library. Spike 2's extended library exports 19 of 19 definitions and declares one specialization (`ControllerSensorLink :> DataLink`), for which the export emits one `rdfs:subClassOf` triple; the per-library ontology with imports remains untested.

BFO/CCO grounding is applied through a profile. A stereotype such as `«MaterialArtifact»` is aligned once to its BFO/CCO class in an alignment file kept outside the SysML, and an element that carries the stereotype inherits the alignment in the exported ontology. A test asserts that every alignment row of the stereotype decisions (a stereotype, a `bearer` value, or a row of decision 0006) has exactly one alignment axiom and that every alignment axiom names an existing row. The alignment targets the current CCO release; because CCO publishes new releases, the alignment file records the CCO version IRI it was written against, and a CCO upgrade is a reviewed change to that file.

## OQ5. Identity links and trace links

`owl:sameAs` states that two IRIs denote one individual. It applies to co-reference, such as one pump recorded in an asset database and in a configuration database. It does not apply to a ticket that tracks a requirement or a commit that implements one; those are trace links and use the OSLC link vocabulary.

Fuseki merges nothing on `owl:sameAs` unless a reasoner that implements the equality rules is configured for the dataset, so with the deployed store an identity assertion changes query results only where a query or portal follows it explicitly.

Current leaning is a holon subtype that holds only identity assertions, each with provenance naming the matcher or person that made it. Queries and portals can include or exclude that graph, and a wrong match is withdrawn by removing it from one graph. This requires a holonic enhancement; holonic's `AlignmentHolon` holds vocabulary mappings and is not extended to entity identity.

## OQ6. Derived shapes for instance data

SHACL shapes generated from definitions (`sh:datatype` and `sh:class` from typing, cardinality from multiplicity) would validate records in other systems against the model. A shape that targets a class reports conformance when no instance of that class is present, so records that arrive with the wrong type pass without a finding. holonic resolved this (holonic OQ11, distinct from Weft's OQ11 below) in [zwelz3/holonic#54](https://github.com/zwelz3/holonic/pull/54), together with [#30](https://github.com/zwelz3/holonic/issues/30), in which results with an unrecognized severity were dropped. Membrane validation now reports each typed node that no boundary shape targets: at Info by default, and as a violation for the nodes a `traverse(fail_on_breach=True)` injects. A holon's boundary can exempt a class with `cga:permitsType` or set the severity with `cga:untargetedTypeSeverity`.

Open is which of those settings Weft's source holons use. A portal that carries instance records into a version holon with `fail_on_breach` rejects records whose types the derived shapes do not target, which is the intended behavior for mistyped rows; auxiliary nodes the adapter emits (measurement or provenance nodes, for example) then need shapes or `cga:permitsType` declarations. Spike 1 step 6 (M6) found a result on the faulty property for each of 10 injected faults on a stand-in instance table. The same shapes flagged 10 of the 18 clean rows, because the derivation requires exactly one value for every port and interface feature and the table has no columns for them. No injected row had a wrong `rdf:type`, so the spike did not test the mistyped-record case above. The adopter's table from issue #1 repeats the step. Step 7 found a second gap: the derived shapes target the exported class IRIs, so as a boundary over the normative graph, which is typed with the toolkit's metaclass IRIs, they validate vacuously. On holonic `067f5ea` that membrane lists all 507 typed nodes of spike 1's graph as untargeted at Info with health intact, and reports health compromised when the boundary sets `cga:untargetedTypeSeverity sh:Violation`. A boundary for the normative graph needs shapes stated over the toolkit's class IRIs, a separate derivation. The fixes are on holonic `main` and are not in a release; holonic 0.8.0 on PyPI does not have them.

Spike 2 (step 2) hand-wrote three profile shapes over the toolkit's class IRIs (`spike/shapes/normative-shapes.ttl`), targeting `sysml:MetadataUsage`, `sysml:AttributeUsage`, and `sysml:InterfaceDefinition`, and showed that each has a focus node on the pump-system normative graph that satisfies its SPARQL precondition and that each fires on a deliberately malformed node. That makes those three shapes non-vacuous on the raw graph; it does not close the boundary gap. Loaded as the normative holon's boundary, the file leaves 612 of the extended graph's 630 typed subjects untargeted. Spike 2 (step 1) found the same detection as spike 1's step 7 re-run on the extended graph, on both the rdflib and Fuseki backends: `MembraneResult.untargeted` lists all 630 typed subjects, and with `cga:untargetedTypeSeverity sh:Violation` declared in the boundary the membrane reports `conforms = True` and health compromised. On the step 6 shapes regenerated from spike 2's extended model, M6 finds a result on the faulty property for 8 of the 10 injected faults; the two rows it misses carry two distinct `bearer` values, which decision 0005 allows, so they are no longer faults. Open, in addition to the settings question above, is whether a normative-graph boundary covers the toolkit's other metaclasses with shapes or exempts them with `cga:permitsType`. The shapes read the toolkit's FeatureValue expression trees through a property path rather than a flattened property, because that is the shape raw toolkit-AST data takes; a generator that derives such shapes from a definition's declared structure would need to walk the same expression tree, not only swap which class IRI it targets. A derivation covering the other stereotypes, beyond Component and Interface, remains open.

## OQ7. Flexo's RDF representation

flexo-mms-sysmlv2 (at `6fbd8c424a90307c3fb529c8c270c4839e48cccd`) maps API JSON to RDF key by key. Element IRIs are `urn:sysmlv2:element:<id>` on every deployment, multi-valued properties keep their order only in a serialized JSON string, and a JSON `null` is stored as `rdf:nil`. Each element's `rdf:type` is only its most specific metaclass. The metaclass hierarchy is seeded as the named graph `urn:sysmlv2:vocabulary:sysml-metaclasses` by the two `cluster.trig` seed files, of the compose deployment and of the tests, and no code in flexo-mms-sysmlv2 writes it. The query API matches an `@type` constraint with the `=` or `in` operator against every specialization of the named metaclass. Round trips through the API are unaffected. The issues limit direct SPARQL consumers. A report to the Flexo maintainers ([docs/outreach/flexo-sysmlv2-rdf.md](outreach/flexo-sysmlv2-rdf.md)) raises them and asks whether a SPARQL query against a branch reaches the hierarchy graph. The report is drafted but not filed, and the maintainer decided on 2026-12-06 to file it.

## OQ8. Behavioral execution

Out of scope at the start. OpenSysML is the only implementation that executes actions and state machines, and its state machines accept constructs outside the SysML v2 grammar (`initial`, `region`, `history`, `choice`, `junction`, `defer`), so a model that uses them is specific to OpenSysML. The first use case that would justify execution is verification, for example running an interface protocol modeled as a state machine against recorded traffic.

## OQ9. Round trip for edits made in Flexo

Tier 2 in decision 0001 depends on converting SysML v2 API JSON back to textual notation. sysml-toolkit reads JSON back to text. Spike 1 (M3) measured the loss on toolkit 0.10.2: every `//` comment is dropped and indentation, blank lines, and single-line bodies are reformatted. No construct, name, short name, or relationship is lost. Tier 2 therefore needs comment preservation, either upstream or by keeping comments in `doc` elements.

## OQ10. Projection vocabulary and adapter ontologies

The digital thread has no central ontology. Each adapter (Excel, Teamwork Cloud, and others) maps its source into its own ontology, and linking across them is unfinished. The projection's terms (component, interface, requirement, decision, and the trace links between them) are therefore Weft's own vocabulary rather than an alignment to an existing one. Open is whether adapter ontologies align to the projection through holonic alignment holons, which makes the projection the hub for cross-source queries, or whether each pair of sources is aligned directly. The first needs one alignment per adapter; the second needs one per pair of adapters that must be queried together. Spike 1 (M5) expressed each of the five thread queries against the projection, in three to six triple patterns by spike 2's count.

Spike 2 (step 3) wrote the normative-graph equivalent of all five queries and measured the saving directly. Against the full normative graph, three queries needed more triple patterns (3, 4, and 6 more, for the usage-to-definition and verification-membership walks the projection flattens), one needed the same number, and one needed one fewer, because the projection's verdict pattern has no graph counterpart. None needed a property-path operator on this model (630 typed elements). Run times were not measured with enough repetition to compare the two graphs. The saving the projection buys on this model is a small, fixed number of joins per query, not an asymptotic one; whether it stays fixed on a model with deeper nesting (more components per system, more metadata layers) is unmeasured.

## OQ11. Graphical editing and tier 2

Decision 0001 places edits made in tools that write to Flexo (tier 2) out of plan, and the initial adopter needs graphical editing ([docs/plans/adopter-capabilities.md](plans/adopter-capabilities.md), C2). The adopter's editor is Starforge Kotar, whose public support repository describes a browser workspace that commits to GitLab through git smart-HTTP and shows, in a draft architecture diagram, a source-control component writing to a textual model repository with Flexo optional.

Current leaning is that Kotar's graphical edits reach git as changes to textual notation, which makes graphical editing a tier 0 feature for this adopter and leaves tier 2 out of plan. The spike in [zwelz3/weft#13](https://github.com/zwelz3/weft/issues/13) ([docs/reviews/2026-12-04-kotar-round-trip.md](reviews/2026-12-04-kotar-round-trip.md)) measured the three points on Kotar STANDARD 1.2.8-1, with a workspace linked to a folder (an origin-private file system directory standing in for a folder on disk, copied into the checkout) and each edit committed by git. Four edits made in Kotar's diagram editor (add a part, rename a part definition, move a part definition to another package, add a `satisfy`) gave these results:

- Each edit rewrote only the edited element and, for the rename, the three references to it: 1, 8, 6, and 1 changed lines. Kotar does not regenerate the file, and formatting and comments elsewhere are byte-identical.
- Every state passes `sysmlv2 check --strict` at the pinned toolkit commit with no finding.
- Every declared short name, metadata usage (including `@TraceLinks`), and comment survives all four edits. Kotar's element ids are the ones the toolkit's CLI emits for the files named without a directory: a rename or a move replaces the ids of the edited element, of its owned elements, and of the `OwningMembership` through which its package owns it, and keeps all others, so the short name, not the id, carries identity through those edits (OQ2).

Open are the ENTERPRISE edition's commit to GitLab, which the spike did not test, and Kotar's option to commit model states automatically, which was left off.

Decision [0015](decisions/0015-flexo-mirror-extension.md) makes git the only integration point and keeps tier 2 out of plan. A tool that keeps its own store other than Flexo integrates within decision 0015 when it, or an exporter that converts its store to textual notation, commits text to git. Open for other adopters is whether a tool that commits no text to git, directly or through such an exporter, reopens decision 0015 or is unsupported.

## OQ12. Links from requirements to source passages

Deferred. The initial adopter supplies requirement text in the prompt to the agent, and under AGENTS.md rule 2 the prompt is not a record, so a requirement's provenance is the commit that added it and the review that approved it.

For an adopter whose requirements come from documents or from a requirements tool, a requirement needs a link to the passage it came from, and the profile brief's trace metadata has no feature for it. Three ranges are candidates, and each is a different graph contract:

- a document IRI with a fragment identifier, emitted under `dct:source`;
- a passage resource with its own IRI, linked by `prov:wasDerivedFrom`, carrying the document, its revision, and the location within it;
- a link to an element in a requirements-tool export (ReqIF), when the source is a requirements tool rather than a document.

The leaning, when the question is taken up, is the passage resource, because it records the document revision, so a later revision of the document can be compared with the requirements derived from the earlier one.

## OQ13. Issue state in reports

The profile brief stores issue keys in the model and resolves them to IRIs, which supports a traceability matrix that lists keys. Reports that use an issue's state (status, resolution, assignee) need data held in Jira or GitLab. Decision 0001 requires the core to work without a server, and AGENTS.md rule 9 forbids network access at validation time. The initial adopter records links only, so Weft reads issue systems and never writes to them; creating issues is a candidate agent tool for other adopters.

Current leaning is an adapter per issue system that runs as its own step, in CI or on demand, and writes issue state into a source holon with the time of synchronization in its context graph. Validation and report generation read only that holon, and a report states the synchronization time it reflects. Open is whether the synchronized state is committed to git or kept as a build artifact; committing it makes reports reproducible from a checkout, and keeping it as an artifact keeps issue data out of the model's history.

The package builds the leaning for GitHub ([zwelz3/weft#155](https://github.com/zwelz3/weft/issues/155)). `weft sync issues` reads the state of the issues and pull requests of `project.repository` from GitHub's REST API and writes a snapshot file with its synchronization time. The `issues` adapter reads the snapshot from git into a source holon whose context holds that time as `mdl:synchronizedAt`, and `weft report` shows each linked issue's state and states the time ([docs/graph-contract.md](graph-contract.md), Issue snapshots; `queries/README.md`). Jira and GitLab have no adapter. The open half is taken as committed: the adapter reads the snapshot at a commit, as it reads every other source. That choice is an agent default until the maintainer confirms it.

## OQ15. Versioning of the projection vocabulary

Spike 1's projection terms live under a namespace that contains the contract version (`thread/0.1.0/`), so every contract version renames every term, which is a data migration for every user (AGENTS.md rule 3). `proj:satisfiedBy` is declared with range `proj:Component`, while SysML lets any feature satisfy a requirement, and the spike's model already has satisfiers that are not components.

Current leaning, chosen in the 2026-11-26 decision brief: an unversioned namespace whose ontology carries `owl:versionIRI`, and `proj:Element` as the range of `proj:satisfiedBy`. The question stays open because it blocks the 1.0 release ([docs/plans/release-1.0.md](plans/release-1.0.md)), and the namespace's domain depends on decision 0009's open choice of a domain for Weft's own vocabulary.

The package's draft, version 0.13.2 of [docs/graph-contract.md](graph-contract.md), uses the unversioned namespace `https://example.org/weft/projection-vocab#`, whose ontology carries no `owl:versionIRI`, and declares no range for `proj:satisfiedBy`. The adapters' vocabularies, `https://example.org/weft/dictionary-vocab#`, `https://example.org/weft/test-vocab#`, and `https://example.org/weft/issue-vocab#`, and the model holon's vocabulary, `https://example.org/weft/model-vocab#`, are unversioned in the same way, and their ontologies carry no `owl:versionIRI` either.

## OQ16. Properties whose JSON key holds both references and literals

The toolkit's JSON uses one key for different relations in different metaclasses; `value` holds a reference to an expression in a `FeatureValue` and a literal in a `LiteralString` or `LiteralInteger`. Spike 1's contract emitted one IRI, `tk:value`, as both an object property and a datatype property. OWL 2 keeps the two property kinds disjoint, and the OWL API reports the overlap as illegal punning ([IllegalPunning.java](https://github.com/owlcs/owlapi/blob/version5/api/src/main/java/org/semanticweb/owlapi/profiles/violations/IllegalPunning.java)); a rule-based reasoner such as owlrl 7.6.2 accepts it silently, so only DL tooling catches the problem.

Practice in established vocabularies, surveyed for the 2026-11-26 decision brief (item C3):

- Vocabularies that stay within OWL DL split one concept into a named object property and a named datatype property: SOSA's `hasResult` and `hasSimpleResult`, Wikibase's `ps:` and `psv:` predicates, and OBI's `has value specification` (OBI_0001938) and `has specified value` (OBI_0002135).
- Vocabularies that keep a single untyped property give up OWL DL and enforce ranges elsewhere: QUDT's `qudt:value` is an `rdf:Property` constrained per class in SHACL, and OMG's SysML v2 API JSON-LD contexts map `value` to one term, `@id`-typed for `FeatureValue` and literal-typed for the literal metaclasses.
- schema.org declares `Text` a class and every mixed property an object property, which its own documentation calls an approximation.
- No surveyed vocabulary uses one IRI per (metaclass, property) pair.

Current leaning, chosen in the decision brief and supported by the survey: split each mixed key by range kind into one object property and one datatype property, named `valueRef` and `valueLiteral` for `value` and by the same pattern for any other mixed key. Marking both names, rather than keeping a bare `value` for the literal as OBI and PROV do, avoids silently narrowing the meaning of the draft's `tk:value` for anyone who authored against it. The question stays open because property IRIs are part of the contract that 1.0 fixes ([docs/plans/release-1.0.md](plans/release-1.0.md)) and because it is on the ontologist's review list.

## OQ17. Intents and directed collection

Decision 0010 states an intent as a SHACL shape graph of what a consumer must hold to carry out one process, defined in git with one CONSTRUCT query per input, and run by assembling an ephemeral working holon whose membrane validation decides whether the collection is complete. A process on a model needs data from sources other than the model, and the intent is what keeps a consumer from collecting everything a trace link reaches.

Open are four parts of that design:

- How an intent is authored. SHACL written directly is available now. Deriving the shape from a SysML library package (a process stated as an `action def` whose parameters are the information it needs) follows the path OQ6 takes for instance-data shapes, keeps the intent in the authoring language of the model, and depends on that derivation.
- How a query is matched to the shape it serves. A query authored with each intent is checkable against the shape (decision 0010 asserts satisfiability per intent); a query derived from the shape avoids writing both, and a shape does not state which source a property comes from.
- What a Warning-severity property in an intent shape means for completeness. Under membrane validation a run with only warnings conforms, so a Warning marks data the process can proceed without.
- How a consumer that has no intent discovers what exists to collect. The model holon's `cga:IconPortal`s advertise each version and source without transferring data, and holonic's `resolve` walks portals with a class predicate; whether that is enough for an agent to choose an intent, or to compose one, is untested.

The current leaning, chosen on 2026-11-30, is to author the first intents in SHACL with their queries alongside, on the examples in [docs/plans/intent-examples.md](plans/intent-examples.md), and revisit derivation from SysML once OQ6 settles. Enforcement of an intent at tier 1 is a separate question, taken up by [docs/plans/intent-enforcement-spike.md](plans/intent-enforcement-spike.md).

Decision [0019](decisions/0019-mbse-guide-extension.md), accepted on 2026-12-09, states each step of the MBSE guide's process as an `action def` whose `in` parameters are the work products the step reads and whose `ProcessStep` metadata names its criteria shapes and the shipped intents that serve it. Its hypothesis is that an intent could be generated from a step's definition: the shape from the step's `in` parameters and their reference definitions, and the queries from the paths its entry criteria select. The hypothesis is untested, and it depends on the same derivation from SysML to shapes that the first part above waits on.
