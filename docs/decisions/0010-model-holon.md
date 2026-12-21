# 0010. The model holon describes a model and the paths to the data its processes need

- Status: accepted
- Date: 2026-11-27, revised and accepted 2026-11-30, revised and accepted 2026-12-03 for holonic `4550710`, revised and accepted 2026-12-05 for holonic `e2ca387` and again for holonic `48e4778`, revised and accepted 2026-12-06 for holonic `d82da73`, amended 2026-12-06 with what [zwelz3/weft#101](https://github.com/zwelz3/weft/pull/101) builds, revised and accepted 2026-12-07 for holonic `4bb7e46`, amended 2026-12-08 by decision 0016 and with the maintainer's direction of 2026-12-07 (W2 and W3) as [zwelz3/weft#112](https://github.com/zwelz3/weft/issues/112) and [zwelz3/weft#113](https://github.com/zwelz3/weft/issues/113) state it, amended 2026-12-08 with the first part of what [zwelz3/weft#40](https://github.com/zwelz3/weft/issues/40) builds, revised 2026-12-11 for the holonic 0.9.0 release, amended 2026-12-21 for [zwelz3/weft#218](https://github.com/zwelz3/weft/issues/218) on the maintainer's ruling
- Amended by: [0016](0016-report-projection-graph.md), which adds the report graph to each version holon's projection layer
- Amends: [0017](0017-mcp-service.md), whose `list_intents` and `run_intent` outputs state whether an intent is shipped or the project's (Amendment of decision 0017)

## Context

Decision 0003 makes each model version a holon, and OQ3 makes each ref (a branch head or a baseline) such a version holon and the current version a recorded ref. No holon stands for the model across its versions, so a consumer that needs "the model" (a report, an agent, a link from an issue tracker) addresses a version holon, and the holon it must address changes whenever the current ref changes.

A process carried out on a model (a verification status review, an interface change assessment, a baseline review) needs model data and data held elsewhere: test results from CI, ticket state from an issue tracker, a margin from a workbook. Trace links (decision 0001, the profile brief) state that an element relates to an external artifact. They do not state how the artifact's data is obtained, how it is reshaped into terms the process uses, or which of it the process needs. A consumer that dereferences every link collects by reachability, which gathers more than a process needs and gives no test of when enough has been gathered. Hydra, VoID, and TREE describe how to fetch linked data, and ODRL's purpose constraints govern access by stated purpose; none of them states what a process requires.

holonic, at `067f5ea`, the commit decision 0003 pinned when this record was accepted, supplied most of the parts for describing collection and none for tying it to a purpose:

- A portal is stored in its source holon's boundary graph and in the registry. `cga:TransformPortal` carries a CONSTRUCT query, `cga:IconPortal` declares a relationship for navigation without carrying data, and `cga:SealedPortal` declares a relationship whose traversal is blocked. `cga:isTraversable` records whether a portal is open.
- `cga:Capability` is a service a holon offers, with `cga:requiresInput` and `cga:producesOutput` whose range is left open for a SHACL shape or a class.
- No term links a portal to the capability it serves.
- `find_path` is a breadth-first search over every registered portal, and `traverse` reads neither the portal's type beyond `cga:SealedPortal` nor `cga:isTraversable`.

A probe on holonic `067f5ea`, [spike/holons/model_holon_probe.py](../../spike/holons/model_holon_probe.py) with its output in [spike/holons/model-holon-probe.md](../../spike/holons/model-holon-probe.md), found thirteen behaviors this record depends on:

1. A boundary graph registered on several holons, by passing its IRI to `add_boundary`, validates each of them.
2. A traversal adds to the target's interior; after traversals from two versions, the target held both versions' values and failed a `sh:maxCount 1` shape.
3. `rollback_traversal` re-runs the portal's CONSTRUCT against the source's current state and removes the result, including triples another traversal also supplied.
4. `derivation_chain` still lists a source after its traversal is rolled back.
5. `traverse` records a provenance activity only when it is given `agent_iri`.
6. With `agent_iri`, `traverse` skips injection when the projection's hash equals the `cga:lastProjectionHash` stored in the target's context graph, and clearing the interior leaves that hash in place.
7. A portal without `cga:sourceLayer` reads the source's projection graphs when the source has any, and a portal with `cga:sourceLayer cga:InteriorRole` reads its interior graphs.
8. `remove_holon` deletes the contents of every layer graph registered on the holon, including a boundary graph another holon shares.
9. After the source changed in place, a rollback of its earlier traversal left the superseded value and removed the triple the two states share.
10. `add_portal` writes the portal to `{source}/boundary` unless a graph IRI is given, whether or not that graph is a registered boundary of the source holon.
11. `traverse` on a `cga:IconPortal` raises `ValueError`, while the ontology states that its traversal returns an empty projection.
12. `find_path` returns paths through a `cga:SealedPortal` and through a portal with `cga:isTraversable false`.
13. `traverse` injects through a portal with `cga:isTraversable false`.

At `4550710`, the commit decision 0003 pinned from 2026-12-03 to 2026-12-05, holonic carries the four enhancements this record requires. The probe, run again there with three behaviors added, records that behaviors 8 and 11 to 13 no longer hold, that the others still do, and that:

14. `traverse_template` binds the target of a `cga:PortalTemplate` per call, records the template as the plan of the traversal activity (`prov:qualifiedAssociation` with `prov:hadPlan`), and writes nothing to the source holon's boundary graph.
15. Removing the holon a template was traversed into leaves the template, and `find_portal_templates` finds it by the capability it serves (`cga:servesCapability`).
16. Removing a template's source holon removes the template.

At that commit, `find_path` and `traverse` honor a blocking declaration only on the exact type `cga:SealedPortal` and on an `xsd:boolean` false, and `traverse_template` reads neither declaration on a template.

At `e2ca387`, the commit decision 0003 pinned on 2026-12-05 before `48e4778`, holonic carries [zwelz3/holonic#79](https://github.com/zwelz3/holonic/pull/79), which makes `find_path` and `traverse` honor a subclass of `cga:SealedPortal`, and [zwelz3/holonic#80](https://github.com/zwelz3/holonic/pull/80), which makes `traverse_template` honor both declarations and records the holon that offers a template. The probe, run again there with three behaviors added, records that behaviors 1 to 16 are as at `4550710`, and that:

17. `traverse_template` raises `SealedPortalError`, naming the template, for a template marked `cga:isTraversable false` as an `xsd:boolean`, and injects nothing; `find_portal_templates` still finds the template by the capability it serves, and `cga-shapes.ttl` reports no Violation on the registry. A template marked with the string `"false"` is traversed, and `cga:IsTraversableShape` reports it as a Violation. A template typed `cga:SealedPortal` is a Violation of `cga:PortalTemplateShape`. A template typed a subclass of `cga:SealedPortal` is refused by `traverse_template` and draws no Violation, because `cga:PortalTemplateShape` names the four portal classes of holonic's ontology and no subclass of them. The registry, which holds no `rdfs:subClassOf` triple, draws no result at all. The probe validates only the registry; validating the registry together with the graph that holds the subclass axiom, outside the probe, gives one result, a Warning from `cga:SealedPortalShape` on the template's `cga:constructQuery`.
18. `find_path` and `traverse` treat a portal typed a subclass of `cga:SealedPortal` as sealed when one named graph states the whole `rdfs:subClassOf` chain from the portal's type to `cga:SealedPortal`, directly or through an intermediate class. When the two steps of a chain are stated in two graphs, `find_path` returns a path through the portal and `traverse` injects through it.
19. Removing the holon that offers a template removes the template, from every graph that holds it, and keeps the template's source holon. `add_portal_template` records the offering holon in the registry with `cga:offersTemplate`, and `remove_holon` removes every template named by an IRI that the removed holon offers.

At `48e4778`, the merge of [zwelz3/holonic#82](https://github.com/zwelz3/holonic/pull/82) and the commit decision 0003 pinned from 2026-12-05 to 2026-12-06, the probe prints the output recorded at `e2ca387` for behaviors 1 to 19.

At `d82da73`, the merge of [zwelz3/holonic#100](https://github.com/zwelz3/holonic/pull/100) and the commit decision 0003 pinned from 2026-12-06 to 2026-12-07, holonic carries [zwelz3/holonic#97](https://github.com/zwelz3/holonic/pull/97). `add_portal`, `add_portal_template`, and `bulk_load` refuse a `cga:isTraversable` value that is not a well-formed `xsd:boolean`, and traversal is blocked by any value other than the boolean `true` in the form the store holds. rdflib rewrites an ill-typed `xsd:boolean` it parses from Turtle, so `"TRUE"^^xsd:boolean` loaded with `parse_into` is read as `true` (holonic D-0.9.0-13). holonic also carries [zwelz3/holonic#91](https://github.com/zwelz3/holonic/pull/91), with which `cga:PortalTemplateShape` reports a template typed a subclass of `cga:SealedPortal` as a Violation when the validated graph states the `rdfs:subClassOf` chain. The probe's script now writes the string `"false"` on a template with an update when `add_portal_template` refuses it, and behavior 17 gains two lines: a portal marked with the string `"false"` through `add_portal`, and the registry validated together with the graph that holds the subclass axiom. The probe records that behaviors 1 to 19 are as at `48e4778`, except the template marked with the string `"false"` and the two added lines. `add_portal_template` raises `ValueError` for that template. Written by an update, it is refused by `traverse_template` with `SealedPortalError` naming it, injects nothing, and is still reported by `cga:IsTraversableShape` as a Violation. `add_portal` raises `ValueError` for the portal. The registry and the axiom graph together draw a Violation of `cga:PortalTemplateShape` for the template typed a subclass of `cga:SealedPortal`.

At `4bb7e46`, the merge of [zwelz3/holonic#104](https://github.com/zwelz3/holonic/pull/104) and the commit decision 0003 pinned from 2026-12-07 to 2026-12-11, the probe prints the output recorded at `d82da73`. holonic carries `register_layer` from #104, which registers a graph the store already holds as a layer of a holon and writes nothing to the graph.

In the holonic 0.9.0 release, which Weft requires from 2026-12-11, the probe prints the output recorded at `d82da73` except in behaviors 17 and 18. holonic honors a subclass of `cga:SealedPortal` only when the registry or holonic's ontology graph `urn:holonic:ontology:cga` states the whole `rdfs:subClassOf` chain from the portal's or template's type. The probe states the chain in a graph of its own, so `traverse_template` injects through the template typed a subclass of `cga:SealedPortal` (behavior 17), and `find_path` returns a path through the portal typed a subclass of it and `traverse` injects through it, whether the graph states the chain directly or through an intermediate class (behavior 18). The same axioms written into the registry or into `urn:holonic:ontology:cga` seal the portal and the template.

## Decision

### The model and its holon

One model is one Weft project configuration, the configuration decision 0009 places the project's IRI base in. Each model has one model holon, typed `cga:IndexHolon` and `cga:PersistentHolon` and minted under the project's base. Each version holon is `cga:memberOf` its model holon.

| Holon layer | Content of the model holon |
|---|---|
| Interior | The model's description: its project and repository, its recorded refs with the commit each resolved to at the last derivation, which ref is current, each source holon with its adapter, file, commit, and paired ref, and one `cga:Capability` per intent the model offers |
| Boundary | Shapes for that description, the portals whose source is the model holon, written to the registered boundary graph by IRI (behavior 10), and the portal templates of the intents the model offers |
| Projection | A summary for consumers: the model's name, the current ref, and the intents it offers |
| Context | Membership of the version holons and the provenance of each derivation |

Every triple in the model holon derives from the project configuration, the intent definitions, and the version holons, all of which are in git. Nothing is authored in the store (AGENTS.md rule 1).

### References to versions

The recorded refs are git branches and tags named in the project's Weft configuration, and the configuration marks one of them current. Weft resolves each ref to a commit from the checkout at derivation and keeps no ref state outside git and that configuration. Baselines are tags, so they are created, reviewed, and protected with the tools a team already uses for git. The configuration records the commit of each baseline tag, and derivation fails when the tag resolves to another commit, because a moved tag would otherwise change a baseline's content without a reviewed change.

A version holon is minted per recorded ref, from the ref's name, as OQ3 states. Its context records the commit the ref resolved to at derivation, and every run of an intent copies that commit into its provenance, so a result names the state it read and not only the ref.

A ref is derived and validated as it stood at its commit. Weft reads the project's `weft.toml` from the ref's commit, at the path the working tree's file has, and derives the ref with that configuration's bases and key kinds. The configuration's `shapes` patterns select the project's policy shapes, which Weft reads at the same commit; the version holon registers them as a boundary graph of its own, besides the graph of the shapes the Weft package ships that every version holon registers. When the commit holds no `weft.toml` at that path, Weft derives the ref with the working tree's configuration and the policy shapes it selects among the files git tracks, read from the working tree. The list of recorded refs, the current ref, the repository, and the project's base under which the holons are minted are always the working tree's, because they index the refs: a tag's configuration cannot record the commit the tag resolves to. The version holon's context records the commit the configuration came from, or that it came from the working tree, and the versions of the Weft package and of its profile, so a reader can tell which configuration and which policy judged the ref. The shapes and library packages the package ships come from the installed Weft, and deriving an older ref with an older Weft is out of scope.

The model holon has one `cga:IconPortal` to the version holon of each recorded ref, labeled with the ref's name, and one model holon covers every recorded ref. Changing which ref is current rewrites one statement in the model holon's interior. Moving a ref re-derives that ref's version holon in place, under the same IRI, so the portal to it does not change. No model data is copied into the model holon.

### References to other sources

Each source an adapter covers is a holon of its own (decision 0003), and the project configuration names the source holons the model draws on. A source holon holds one extraction: one file, read by one adapter at one commit of the project's repository, with its keys resolved against one recorded ref. The F Prime data has three dictionaries and two test inventories extracted at different F Prime commits, and each extraction paired with a ref is one source holon. A source holon per source, holding every extraction, would put several states of one source in one interior, which holonic validates as one dataset (OQ3).

A `[source.<name>]` table of the configuration names each source holon with its adapter, the file's path from the top level of the repository, the commit the file is read at, and the recorded ref the adapter resolves the file's keys against. Without a commit, the file is read at the commit the ref resolves to. A test report resolves no key against a ref, so its table names no ref and names both the commit the file is read at and the commit the report's run tested. The source holon's IRI is minted from the table's name as `{project base}holon/source/{name}`, under the working tree's base, as a version holon's is, so the names the caller gave before this amendment keep their IRIs. The model holon's interior records each source holon's adapter, path, commit, and paired ref.

The pairing of a ref with its source holons is part of the configuration the ref is derived with (References to versions). A ref's source holons are the tables whose ref names it in that configuration, so a change to the pairing in a commit applies to the refs at or after that commit, and a baseline keeps the pairing its commit states. A table in that configuration that names another ref is not read for this ref. The test reports, which pair with no ref, are the tables without a ref in the working tree's configuration. One name denotes one source holon in the model, and configurations that give one name to different extractions fail the build.

The model holon has one `cga:IconPortal` to each source holon. The configuration that maps a trace-link key kind to a base IRI (the profile brief) also names, for each key kind, the source holon holding the data that kind of key identifies, so a trace link on an element leads to the source holon its target is read from.

### Intents

An intent is a SHACL shape graph stating what a consumer must hold to carry out one process. Its definition is kept in git, in the project or in a library Weft ships, and consists of the shape graph and one CONSTRUCT query per input. The inputs are the version holon of the ref the consumer selects and the source holons the intent names. The model holon states each intent as a `cga:Capability` whose `cga:producesOutput` is the shape graph and whose `cga:requiresInput` values are the source holons.

The model holon's boundary offers each input as a `cga:PortalTemplate` that carries the intent's query for that input and serves the intent's capability through `cga:servesCapability`. A template's source is fixed when it is declared, so an intent has one template per source holon it names and one per recorded ref, whose source is that ref's version holon. The templates derive from the project configuration and the intent definitions, and removing a ref's version holon removes the templates whose source it is (behavior 16). Removing the model holon removes every template it offers (behavior 19).

A run of an intent proceeds in four steps.

1. The consumer selects an intent and a ref.
2. Weft creates a working holon typed `cga:EphemeralHolon` and `cga:AggregateHolon`, and registers a copy of the intent's shape graph as its boundary.
3. Weft traverses into the working holon the intent's template for the selected ref and its template for each source holon that the configurations pair with the selected ref or with no ref, with `traverse_template` and an agent IRI minted under the project's base, so each traversal has a provenance record that names its template as the plan (behaviors 5 and 14).
4. Weft validates the working holon's membrane, and conformance means the collection is complete for that intent.

The working holon is created for one run and removed after it. A run registers no portal and writes to no source holon's boundary, so concurrent runs against one store do not see each other's state, and removing the working holon leaves the templates (behaviors 14 and 15). The working holon receives one traversal per input and is never refreshed, so the additive traversal and the rollback behaviors (2, 3, 6, 9) do not arise. The shape graph is copied rather than registered by IRI because no other holon registers the intent's shape graph, and `remove_holon` deletes a layer graph that only the removed holon registers (behavior 8).

#### Project intents

A project can define intents of its own, and each is an extension of Weft for the project's own validation, not a part of Weft. Weft reads, checks, offers, lists, and runs a project intent. Weft does not ship, version, or test a project intent's content. The maintainer accepted this amendment on 2026-12-21 on that condition ([zwelz3/weft#218](https://github.com/zwelz3/weft/issues/218)).

A project intent has the definition format of an intent Weft ships: a directory named after the intent that holds `intent.toml` and `shape.ttl`, and a directory `queries` beside it that holds the project's queries. The `intents` key of the `[project]` table names the directory that holds the project's intent directories, as a path relative to the top level of the repository. The key is read from the working tree's configuration only, as the `[intent.<name>]` tables are. The tables name the intents the model offers, shipped and project intents alike. The `closed` key closes a project intent's input as it closes a shipped intent's (Guidance, not enforcement). A name that a shipped intent and a project intent share is refused when the intents are read, and no setting overrides the refusal, because the capability and the templates of an intent are minted from its name alone. A project intent's directory is not named `queries`.

Weft reads a project intent from the working tree, from the files git tracks, on each call that reads the intents. A run on any recorded ref uses that one definition, as a run of a shipped intent uses the installed package's definition on every ref. The model holon offers one capability per intent, whose `cga:producesOutput` is one shape graph, and the intent's templates for every ref carry the same query, so a definition read at each ref's commit would give one shape graph IRI several contents. A run of a project intent on an earlier ref, a baseline included, therefore applies the definition the working tree holds. The run's provenance record names the commit `HEAD` resolves to and whether a file of the definition differs from that commit, as a version holon's context names the working tree's `weft.toml` (References to versions). `list_intents` and `run_intent` read the definition from the same files, so a listing and a run in one state of the working tree agree.

A project intent's shape graph is `{project base}intent/{name}`, and its shapes are minted under `{project base}intent/{name}/`, with `{name}` escaped as every name in an IRI is. The project writes these IRIs in its `shape.ttl`, and Weft refuses a shape graph or a shape outside them. A project intent therefore mints nothing under Weft's namespace or another project's (AGENTS.md rule 4). Its shapes are minted under `/` and not under the `#` that a shipped intent's shapes use, because a project's base can end in `#` and an IRI holds at most one `#`.

A project intent's `intent.toml` names each query in one of two forms. A string names a file of the project's `queries` directory. A table `{ shipped = "<file>" }` names a file of the queries Weft ships, so a project intent reuses a shipped query without copying it (R7.4). The two forms differ in their TOML type, so a file of the project's with the name of a shipped query never stands in for the shipped query, and a shipped query never stands in for the project's file. A change to a shipped query increments the graph contract's minor version (decision [0020](0020-contract-version-states-compatibility.md)), so a project intent that names one learns of the change from the contract's version.

A project intent names its source-holon inputs by adapter, as a shipped intent does. It reads the source holons that the adapters Weft ships write, under the pairing rules of References to other sources, and a project defines no adapter of its own.

Weft checks a project intent when it reads it, with every check it applies to an intent it ships: the keys of `intent.toml`, the rules for query files, and the walk from the focus shape (Built and deferred). It also refuses a project intent in which a property shape at Violation severity names, as a predicate of its path or as an `sh:hasValue` IRI, a term that no CONSTRUCT template of the intent's queries states. The test suite applies that check to the shipped intents (Consequences). A project's own test suite does not hold it, so the reader applies it to a project intent. The check is a necessary condition only, as Built and deferred states and [zwelz3/weft#139](https://github.com/zwelz3/weft/issues/139) addresses. A project intent that passes these checks and does not collect what its process needs has a defect in the project's definition, and the defect is the project's.

A project intent stays outside the core of Weft:

- No core command depends on a project intent. `check` and `validate` build no model holon and read no intent. `report` and `docs` build the model holon without the project's intents, because their output reads no capability and no template. A malformed project intent therefore fails only `list_intents`, `run_intent`, and the testing call below.
- No intent Weft ships depends on a project intent. A run of a shipped intent reads no project intent, and a project intent can neither replace a shipped intent nor change the shipped intent's shape or queries.
- `list_intents` and `run_intent` state, for each intent, whether Weft ships it or the project defines it (Amendment of decision 0017).
- The package holds no project intent. A change to a project intent's shape or queries changes no term of the graph contract and does not increment the contract's version.
- Weft's test suite runs the project intent of `models/profile-corpus/`, which exercises the reader, the checks, and the runner on a project intent (AGENTS.md rule 8). It runs no project intent of another repository.

A project tests its intents in its own CI with a testing call. A public Python function and a command each run one intent on a recorded ref and a focus element of a project, such as a fixture project the repository keeps, without the MCP service. Each returns what `run_intent` returns: the findings, the content, the denial, and the provenance. The command ends with status 1 when the run is denied or its report has a Violation, as `weft validate` ends when its report has one. The testing call reads recorded refs only, as `run_intent` does (R9.3), so a fixture's model is read at the commit its recorded ref resolves to.

The namespaces a project intent's shapes and queries name are those of Weft's vocabulary, which are drafts under `https://example.org/weft/` until [zwelz3/weft#15](https://github.com/zwelz3/weft/issues/15) chooses their domain (R3.2). The maintainer's ruling of 2026-12-21 does not decide that domain. Deciding it changes every IRI a project intent names under those namespaces and increments the graph contract's minor version (decision 0020). A project that defines intents pins the Weft release it installs, whose graph contract states its version, and reads the contract's "Changes from" entries before it installs a release that increments the contract's minor version.

A project intent's `intent.toml` states, in the required key `contract`, the version of the graph contract its shapes and queries were written against, as three non-negative integers joined by `.`, such as `contract = "0.15.1"`. Weft reads the definition only when the stated version and the version of the installed Weft's graph contract have the same major and minor version and the stated patch version is not later than the installed one. Decision 0020 makes a patch increment additive: every triple the earlier version emitted is still emitted, so a query or a shape written against it keeps its results. A project intent's shapes cannot be closed shapes, because the walk from the focus shape admits no `sh:closed`, so the exception decision 0020 makes for closed shapes does not reach them. A minor increment is not additive under decision 0020, so a project intent written against an earlier minor version is refused until the project has read the "Changes from" entries, changed what they require, and stated the new version. A stated version later than the installed one is refused as well, because a project intent written against a later patch version can name a term that the installed Weft does not emit. Each refusal is made when the definition is read, and its message names the file, the stated version, and the installed contract's version. A refusal for an earlier minor version is how a project learns that a change that is not additive, the choice of the vocabulary's domain in [zwelz3/weft#15](https://github.com/zwelz3/weft/issues/15) among them, reached it. From 1.0 the major version takes the role the minor version has here (decision 0020), and the rule then compares the major version alone with the same treatment of a later version. An intent Weft ships holds no `contract` key, and the reader refuses one there: a shipped intent is released with the contract it was written for, and a change to its shape or a query is itself an increment of that contract (decision 0020). The maintainer chose the stated version on 2026-12-21.

### Guidance, not enforcement

At tier 0, portals and intents direct a consumer and do not control it; nothing prevents a reader of the checkout from opening a source directly. `cga:SealedPortal` and `cga:isTraversable` are declarations. holonic's `find_path` skips a portal that either declaration closes and `traverse` refuses it (behaviors 12 and 13, and behavior 18 for a subclass whose chain the registry or holonic's ontology graph states), and `traverse_template` refuses a template marked `cga:isTraversable false` (behavior 17).

Weft writes each declaration in a form that holonic honors in the declaring graph Weft writes it to, the model holon's boundary. Weft seals a portal with the exact type `cga:SealedPortal`, because holonic honors a subclass of `cga:SealedPortal` only when the registry or holonic's ontology graph states the whole `rdfs:subClassOf` chain from the portal's type (behavior 18). Weft writes `cga:isTraversable` as an `xsd:boolean`, because holonic's `add_portal` and `add_portal_template` refuse a value that is not a well-formed `xsd:boolean`, and `cga:IsTraversableShape` reports a value of another datatype, such as the string `"false"`, as a Violation (behavior 17). The boolean `false` closes a portal or a template, and the boolean `true` leaves it open.

The project configuration can close a source-holon input of an intent, and no other input. The version holon of the selected ref holds the model at that ref, and an intent that cannot read it is an intent the model does not offer. An input that the configuration marks closed is suspended, not withheld. The model holon's boundary still offers the input's template, marked `cga:isTraversable false`, and the template keeps serving the intent's capability. Weft does not type a template `cga:SealedPortal` or a subclass of it: `cga:PortalTemplateShape` reports the first as a Violation, and reports the second as one only when the validated graph states the `rdfs:subClassOf` chain (behavior 17), so `cga:isTraversable false` is the only suspension Weft writes. A run of the intent reaches the template, `traverse_template` raises `SealedPortalError` naming it, and Weft's intent runner turns the error into a denial report that names the template and the input it serves. A withheld template would leave the run to fail validation with a missing property and no statement that the configuration closed the input.

Enforcement by a service that mediates access is a tier 1 question, and [docs/plans/intent-enforcement-spike.md](../plans/intent-enforcement-spike.md) states the research spike that precedes any decision on it.

### Amendment of decision 0017

Decision 0017 fixes the outputs of `list_intents` and `run_intent` (its choices 27 to 32). This record changes what `list_intents` reads and adds one field to each output:

- `list_intents` reads each `[intent.<name>]` table as the intent Weft ships under that name or the project intent of that name. Each entry of its `intents` gains `"origin": "shipped" | "project"`. Its errors gain a project intent that is malformed, absent, or not tracked by git, and a name that a shipped intent and a project intent share.
- The output of `run_intent` gains `"origin": "shipped" | "project"`, the origin of the intent the run ran. Its errors gain the errors of `list_intents` for the intent the call names.
- `run_intent` of a shipped intent reads no project intent.

## Consequences

Consumers address the model holon, whose IRI does not change when the current ref does. A query about one ref, or a comparison of two, addresses version holons through the scoped query helper ([zwelz3/holonic#52](https://github.com/zwelz3/holonic/issues/52)), and two members of one model holon are two versions of one model, which gives that issue's open question a structural test.

Validating the model holon validates the model's description and its paths, not the model; validating a ref validates its version holon. Validation traverses nothing, so it needs no network access (AGENTS.md rule 9).

Every property an intent shape requires at Violation severity is produced by one of the intent's queries from the inputs it names, and the test suite asserts this per intent, by the same reasoning as AGENTS.md rule 7. Every intent Weft ships is run against a model in this repository (rule 8), and [docs/plans/intent-examples.md](../plans/intent-examples.md) states the first set of example intents for model-based systems engineering.

An intent whose inputs are in the checkout (the version holons, the git history, CI results committed or produced by the CI run, a workbook in the repository) runs at tier 0. An intent that reads a server, such as an issue tracker, is a tier 1 addition.

The model holon holds no copy of a version, so the replace-mode traversal, the boundary replacement, the empty window during a refresh, and the second copy of the current ref that the first revision of this record required do not arise.

The project configuration needs a setting that marks a source-holon input of an intent closed, and the intent runner needs a denial report distinct from a validation report; R7.7 and R7.8 of [docs/SPEC.md](../SPEC.md) state both.

holonic required four enhancements, each a holonic issue, and the holonic release Weft requires carries all four:

- a term that links a portal, or a capability's input, to the capability it serves ([zwelz3/holonic#57](https://github.com/zwelz3/holonic/issues/57));
- `find_path` and `traverse` that respect `cga:SealedPortal` and `cga:isTraversable`, and an `cga:IconPortal` traversal that returns an empty projection as the ontology states ([#58](https://github.com/zwelz3/holonic/issues/58));
- a `remove_holon` that keeps the contents of a graph another holon also registers, which pruning old version holons also needs ([#59](https://github.com/zwelz3/holonic/issues/59));
- a capability input stated as a portal template whose target is bound per run, so a run registers no portals on the source holons' boundaries ([#60](https://github.com/zwelz3/holonic/issues/60)).

The IRIs of the model holon, the version holons, the portals the model holon owns, the portal templates, the capabilities, and the intent shape graphs join the graph contract ([docs/graph-contract.md](../graph-contract.md)), so a change to how they are minted is a data migration (AGENTS.md rule 3); the graph contract states the patterns, and the Weft terms among them wait on [zwelz3/weft#15](https://github.com/zwelz3/weft/issues/15). Working holons exist for one run, so their IRIs stay outside the graph contract and thread links do not point at them. Provenance activities and their associations carry IRIs that holonic mints under `urn:prov:traversal:` and `urn:prov:association:`, namespaces Weft does not control, so they stay outside the graph contract too (rule 4).

Project intents add to the graph contract, when they are built, the pattern of a project intent's shape graph and shapes, the `intents` key of the `[project]` table, and the terms with which a run's provenance names the commit `HEAD` resolves to and whether the definition differs from it. Each is additive (decision 0020): a configuration without the key is read as before, and no IRI or triple of a project without project intents changes. The build therefore increments the contract's patch version. A project intent's shapes and queries stay outside the contract, as Project intents states. The contract's version is stated today only in [docs/graph-contract.md](../graph-contract.md), and the reader's check of a project intent's `contract` key needs the installed package to hold that version as a value, which a test compares with the contract's text.

A Weft that predates the `intents` key refuses a `weft.toml` that holds it, as a Weft that predates the `[model]` table refuses one that holds that table (decision [0021](0021-project-settings.md)). A project that defines intents therefore needs a Weft that implements this amendment for every command, `check` included.

The reader checks that every term a project intent requires at Violation severity is constructed by one of its queries. Whether a project intent collects what its process needs is the project's test, made with the testing call, as R7.5 makes that test of each intent Weft ships.

The statements that name the current ref, label a portal with its ref, and record a ref's resolved commit need terms in Weft's own vocabulary, whose domain waits on [zwelz3/weft#15](https://github.com/zwelz3/weft/issues/15).

On a persistent store (the Fuseki backend), re-deriving a version holon in place replaces its interior graphs by graph replacement, not by traversal. Data a portal had carried into the version holon from a source is removed by the replacement and is traversed again, after the stored projection hash is deleted (behavior 6). A reader sees a partial version holon during the replacement unless the replacement is one SPARQL update. At tier 0 the rdflib store is built for each run, so neither condition arises.

A version holon's IRI identifies a ref, and its content is the state of the commit recorded in its context. Renaming a branch changes the IRI of its version holon, which is a data migration for anything that links to it (AGENTS.md rule 3), so a link that must survive a rename points at the model holon or at a baseline tag. Removing a ref from the configuration removes its version holon and the templates whose source it is (behavior 16), and the boundary graphs it shares with the other version holons stay (behavior 8).

Decision 0003 and OQ3 refer to the model holon this record defines. Portals that carry a source's records into a version holon for validation against derived shapes (decision 0003, OQ6, spike step 7) are unchanged by this record.

## Built and deferred

[zwelz3/weft#101](https://github.com/zwelz3/weft/pull/101) builds the version holons, the source holons, and the model holon's interior and portals (R6.1 to R6.4 and R6.6 of [docs/SPEC.md](../SPEC.md)). [docs/graph-contract.md](../graph-contract.md) (Holons) states the IRIs and triples it emits. The following parts of this record are built as stated here:

- Every version holon registers one boundary graph, `{project base}holon/boundary/policy`, which holds the project's policy shapes. Removing a ref's version holon therefore keeps the boundary graph the other version holons register (behavior 8).
- `build_holons` writes each layer graph Weft derives with the backend's `put_graph` and registers it on its holon with holonic's `register_layer`, so the graph holds exactly the triples Weft derives. The graph `{holon}/boundary` is registered on its holon before it holds any triple, and `weft.holons.add_portal` and `weft.holons.add_template` write the portals and templates into it through holonic's `add_portal` and `add_portal_template`.
- A tag resolves as `refs/tags/<name>`. A branch resolves as `refs/heads/<name>`, or as `refs/remotes/origin/<name>` when the checkout has no local branch of that name.
- The project the model holon's description names is minted as `{project base}project`. A ref's resolved commit is recorded as a string holding the full hash; an IRI for the commit would be a separate property ([zwelz3/weft#102](https://github.com/zwelz3/weft/issues/102)).
- Each version holon registers two projection graphs: the projection at `{holon}/projection` and the report graph at `{holon}/projection/report` (decision [0016](0016-report-projection-graph.md)).
- A source holon is not `cga:memberOf` the model holon. The model holon's interior records the version holon a source holon's keys were resolved against with `mdl:resolvedAgainst`.

[zwelz3/weft#112](https://github.com/zwelz3/weft/issues/112) and [zwelz3/weft#113](https://github.com/zwelz3/weft/issues/113) build the configuration of each ref and the source holons the configuration names, which replace three answers the maintainer gave on 2026-12-06 in [zwelz3/weft#101](https://github.com/zwelz3/weft/pull/101): one configuration from the working tree for every ref, source holons as arguments of the caller, and one source holon per extraction named by the caller. The following parts are built as stated here:

- `weft.versions.derive_versions` takes the working tree's configuration and the path of the project's `weft.toml` from the top level of the repository, reads the file at each ref's commit with `git ls-tree` and `git cat-file`, and records in each `weft.holons.Version` the configuration and project policy shapes the ref was derived with and the commit they came from. The `shapes` key of the `[project]` table holds the patterns that select the project's policy shapes, and a version holon whose configuration selects any registers them as `{version holon}/boundary/policy`.
- `weft.sources.read_sources` reads each configured source's file from git and runs its adapter with the paired ref's normative graph and the key-kind bases of the paired ref's configuration. A test report takes the working tree's. `weft.holons.build_holons` refuses sources other than those the configurations name.
- `models/fprime-comccsds/weft.toml` names the six source holons the F Prime tests named before, with the same pairing. The commit of each of `fprime-base` and `fprime-capture` holds a `weft.toml` that names the two source holons paired with that tag and records no ref, so each tag is derived with its own commit's configuration, and its context records that commit.

The first part of [zwelz3/weft#40](https://github.com/zwelz3/weft/issues/40) builds the intent definitions, the templates, the closing setting, and the runner (R7.1 and R7.4 to R7.8), and an interim reading of R7.3's existing tests as the tests tagged with the requirement. The second part builds R7.2 and the reading the maintainer chose for R7.3 on 2026-12-08, in which the existing tests are those of the component that satisfies the requirement. [docs/graph-contract.md](../graph-contract.md) (Configuration, Holons, Intents) states the IRIs and triples it emits. The following parts are built as stated here:

- An intent Weft ships is a directory of `src/weft/intents/` holding `intent.toml` and `shape.ttl`, and its queries are files of `src/weft/intents/queries/` that intents share. An intent names its source-holon inputs by adapter, and the source holons it names are every source holon the configurations name that one of those adapters writes.
- The working tree's configuration names the intents the model offers in `[intent.<name>]` tables, and an intent's `closed` key closes the inputs from the source holons it lists.
- A version holon's template reads its projection graphs and a source holon's template reads its interior.
- `weft.runner.run_intent` traverses the template of the selected ref and the templates of the source holons paired with that ref or with no ref (step 3). A source holon paired with another ref holds that ref's keys, and is not read.
- Only a `SealedPortalError` for `cga:isTraversable false` becomes a denial. A template sealed by its type is not a configuration's closing of an input, and the run raises the error.
- A run's content is the triples of the working holon that the paths of the intent's focus shape reach from the focus element, returned when the report has no Violation. Each property shape of a focus shape states its path from the focus element, and a finding names that path, read from the intent's shape. An intent's shape graph holds exactly the triples a walk from the focus shape reads: the graph's description, the focus node shape, the focus shape's property shapes, each of which constrains its path with `sh:minCount`, `sh:hasValue`, both, or neither, and their paths, with a fixed set of predicates, value forms, and counts for each kind of node ([docs/graph-contract.md](../graph-contract.md), Intents). A target, a nested shape, a logical constraint, or a SPARQL-based constraint reports results that name no path of the focus shape. The reader derives the allowed triples from the walk rather than refusing known constructs, because SHACL lets a shape graph declare new constraint components. The R7.4 test requires each predicate of a Violation-severity property shape's path to be the predicate of a CONSTRUCT template triple of the intent's queries. It requires each `sh:hasValue` IRI of such a shape to be a constant at the far end of a template triple whose predicate is the path's last step, in some query of the intent, so a value the queries bind only through a variable fails the test. That is a necessary condition only: it does not tie the triple's subject to the node the path reaches, and it does not require the path's steps to come from the same query, so a shape that passes it can still be unsatisfiable. The pump fixture's conforming run is the evidence that the shipped shapes are satisfiable, and [zwelz3/weft#139](https://github.com/zwelz3/weft/issues/139) makes the check sound.
- A run's provenance record is the working holon's context graph, read before `remove_holon` deletes it, with the commits the model holon's interior records for the holons the run read.

The following parts are not built:

- The verification status intent (R7.2), which waits on a test result node of its own ([zwelz3/weft#115](https://github.com/zwelz3/weft/issues/115)).
- A key kind names no source holon (References to other sources).
- The model's source patterns, which select its `.sysml` files, stay arguments of `derive_versions`, as [zwelz3/weft#101](https://github.com/zwelz3/weft/pull/101) left them for the command-line work of R10.
- The model holon's boundary holds no shapes for its description.
- The model holon has no projection layer and no context layer. Version membership is holonic's `cga:memberOf` in the registry, each version holon's context holds its ref and commit, and no derivation provenance is written.
- Project intents (Project intents; R7.9 to R7.13 of [docs/SPEC.md](../SPEC.md)) are not built. Until they are, the `[intent.<name>]` tables name only intents Weft ships. How an intent is authored other than as SHACL written directly stays open (OQ17), and so does the domain of the vocabulary a project intent's shapes and queries name ([zwelz3/weft#15](https://github.com/zwelz3/weft/issues/15)).

## Open points

- How intent definitions are authored, how a query is matched to the shape it serves, and how a consumer without an intent definition discovers what to collect (OQ17).

## Alternatives considered

| Option | Holon consumers address | Carries paths to other sources | Work on a change of the current ref | holonic changes | Stale or partial reads | Copies of model data |
|---|---|---|---|---|---|---|
| Model holon describing the model and its paths (this decision) | The model holon | Yes | Rewrite one statement | Four, none needed for tier 0 | None | None |
| Model holon holding the current ref (first revision) | The model holon | No | Clear the interior and the projection hash, then traverse | Replace-mode traversal with a hash reset, boundary replacement | After a ref change until its refresh, and during the refresh | One |
| Model holon with an empty interior | The current ref's version holon | No | Update the recorded ref and re-register portals | None | None | None |
| Current-ref pointer, no model holon | The current ref's version holon | No | Update the configuration and re-register portals | None | None | None |
| Model holon holding every version | The model holon | No | Traverse the new ref | None | After a ref change until its traversal | Every version |

A model holon holding the current ref, typed `cga:AggregateHolon`. This was the first revision of this record. Its interior gave consumers one fixed holon to query and to target with portals, at the cost of a refresh on every ref change, two holonic enhancements, a window in which the interior is empty, and a second copy of the current ref. Rejected because the consumers it served query a ref, which a version holon reached through the model holon answers, and because it carried no paths to the data outside the model that a process needs.

A model holon with an empty interior, used only for membership. Rejected because it leaves each consumer to find the current version holon and every other source itself. This decision keeps its membership and adds the description and the paths.

A current-ref pointer in configuration with no model holon. Rejected for the same reason, and because it records no membership in the graph.

A model holon holding every version. Rejected because it is the merged validation OQ3 rules out; in the probe the target failed its membrane as soon as it held two versions (behavior 2).

A version holon minted per resolved commit. Its content never changes, so a link to it always denotes one state, and it needs no re-derivation in place. Rejected because every move of a ref mints a new holon, repoints a portal, and declares the ref's templates again, and the state a run read is already named by the commit recorded in its provenance.

An intent as a named process, a `cga:BusinessProcess` with a `cga:gateCondition`. Rejected because a gate condition is free text that holonic does not evaluate, so it gives no test of when a collection is complete, while a shape gives that test through membrane validation.

Collection by following every trace link from the model. Rejected because it gathers what is reachable rather than what a process needs, and nothing in it states when the collection is complete.

A per-run portal for the version-holon input, with templates for the source holons only. It needs no template per recorded ref. Rejected because the run writes a portal into the version holon's boundary, so concurrent runs on one ref see each other's portals and a run that fails before its cleanup leaves a portal behind.

A template whose source is also bound per call, so that one template per intent input serves every ref. Rejected because it needs a holonic change that makes `cga:sourceHolon` optional on a template, against the design of [zwelz3/holonic#60](https://github.com/zwelz3/holonic/issues/60), and the number of recorded refs is set by the project configuration, which keeps one template per ref small.

A holon per intent whose boundary registers the intent's shape graph, so that a working holon registers the same graph by IRI and `remove_holon` keeps it. It would make an intent addressable as a holon and let a validation report name the intent's own shape graph. Not chosen while OQ17 leaves open how intents are discovered, because each such holon's IRI joins the graph contract. The copy costs one graph per run, which is removed with the working holon.

Withholding the template of a closed input, so that the model holon offers no template for it. This was the rule while holonic was pinned at `4550710`, where `traverse_template` read neither declaration. Rejected because a run of the intent then fails validation with a missing property and does not state that the configuration closed the input.

Suspending a template by typing it `cga:SealedPortal`. `traverse_template` refuses it, as it refuses `cga:isTraversable false`. Rejected because `cga:PortalTemplateShape` reports a template typed as a portal class as a Violation.

Sealing a portal with a Weft class declared a subclass of `cga:SealedPortal`. Not chosen because holonic honors the subclass only when the registry or holonic's ontology graph states the whole `rdfs:subClassOf` chain (behavior 18), so a portal would be sealed only if Weft wrote its vocabulary into the registry or into holonic's ontology graph, which holonic loads from its own package.

Pairing sources with refs in the working tree's configuration only, each file read at a commit the table names. One table would pair every ref, and editing it would need no knowledge of which configuration a ref is derived with. Rejected because a change to the working tree's table would change the pairing of every ref, baselines included, which the maintainer's direction of 2026-12-07 (W2 with W3) rules out.

Minting a source holon under the version holon it pairs with, `{version holon}/source/{name}`, so that a configuration shared by several refs could pair one table with each of them without naming the ref. Not chosen because it changes the IRIs of the source holons [zwelz3/weft#101](https://github.com/zwelz3/weft/pull/101) built, a data migration (AGENTS.md rule 3), and the direction of 2026-12-07 names the source holons from the configuration.

Deriving a ref whose commit has no `weft.toml` with the configuration of the nearest ancestor that has one. Not chosen because the direction of 2026-12-07 falls back to the working tree, and an ancestor's configuration can name bases the ref's sources never used.

Registering the intent's shape graph on the model holon instead of copying it. Rejected because every intent's shape would then join the model holon's validation, and a shape that targets a class the model holon's description uses, or names a node with `sh:targetNode`, would report on the model holon.

Project intents published as an installable package that Weft reads. It keeps one reader path, the one for packaged intents. Rejected because the definition is then not read from the project's git, which departs from AGENTS.md rule 1 for the project's own data.

No project intents until OQ17 settles how intents are authored. Rejected because SHACL written directly is available now, the intents an adopter needs use its own library's vocabulary and cannot ship in Weft, and the adopter is blocked until a project can define them.

Reading a project intent at each recorded ref's commit, as the ref's policy shapes are read. Rejected because the model holon offers one capability per intent with one shape graph, whose IRI would then denote different contents on different refs, and because `list_intents` reads no ref.

Reading a project intent at the commit the current ref resolves to. It reads only committed files. Not chosen because a change to an intent is then run only after it reaches the current ref, `list_intents` would read the definition from another place than the `[intent.<name>]` tables it lists, and the testing call could not run a definition a pull request changes.

A project intent that replaces the shipped intent of the same name. Rejected because a project could then change what a shipped intent's name means while the listing and the capability still name it, and a shipped intent would depend on a project's files.

Naming a shipped query with a prefix in a string, such as `weft:requirement.rq`. Rejected because a file name on Linux and macOS can begin with such a prefix, so the string would be ambiguous with a file of the project's.

Core commands that build the model holon with the project's intents. Not chosen because a defect in a project intent would then stop `report` and `docs`, whose output reads no capability and no template.

A project intent without a stated contract version, which a project would pin only through the Weft release it installs. Rejected because a project intent written against an earlier minor version would then be read and run after a change that is not additive, and the change would show only as Violations or as content that lacks the renamed terms, with nothing naming the contract version as the cause.

A project intent's shapes minted under `{project base}intent/{name}#`, as a shipped intent's are under its graph's `#`. Rejected because a project base ending in `#` would give an IRI with two `#`.
