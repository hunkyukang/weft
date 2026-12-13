# Graph contract

Status: draft. Every section describes the `weft` package (`weft.configuration`, `weft.toolkit`, `weft.normative`, `weft.ontology`, `weft.profile`, `weft.projection`, `weft.adapters`, `weft.refs`, `weft.versions`, `weft.settings`, `weft.sources`, `weft.holons`, `weft.intent`, `weft.runner`). The section on holon access declarations states how the package writes a sealed portal and a suspended template; no holon the package builds carries a sealed portal yet.

This document states what Weft emits from a model: the IRIs it mints, the triples it derives, and the range of each property. Every change to it is a data migration for every user (AGENTS.md rule 3).

## Configuration

A project's configuration is a TOML file named `weft.toml`. `weft.configuration.read_configuration` takes the file's path and `weft.toolkit.full_json` takes the project's root directory, so the file can be in a directory below the root, as `models/fprime-comccsds/weft.toml` is. Its `[project]` table's `base` key names the project's base. A `[library-package."<qualified name>"]` table's `base` key names the base of one library package, and the file shipped with a library package holds that table. A `[key-kind.<kind>]` table's `base` key names the base that trace keys of that kind resolve under (decision 0013); a kind matches `[A-Za-z][A-Za-z0-9_-]*`. `weft.configuration.read_configuration` reads a project's file together with the files of the library packages it uses. The profile's file is `weft.profile.CONFIGURATION`, which names the base of `WeftProfile`.

```toml
[project]
base = "https://example.org/pump-system/"

[library-package.PumpLibrary]
base = "https://example.org/pump-library/"

[key-kind.issue]
base = "https://gitlab.example.org/pump/-/issues/"
```

A project's file can also name the project's repository and record the git refs the model holon describes (decision 0010, R6.4). The `[project]` table's `repository` key names the repository by an absolute IRI. A `[branch.<name>]` table records the branch `refs/heads/<name>`, and a `[tag.<name>]` table records the tag `refs/tags/<name>`. Every recorded tag is a baseline, and its `commit` key holds the full lowercase hash of the commit the tag must resolve to. A `current` key set to `true` marks a ref current, and exactly one recorded ref is marked current. A branch table holds no `commit` key. A ref's name is one that `git branch` or `git tag` creates: `git check-ref-format` accepts `refs/heads/<name>` or `refs/tags/<name>`, the name does not begin with `-`, and the name is not `HEAD`. A name with revision syntax, such as `main~1`, `main^`, or `main@{1}`, is therefore refused.

```toml
[project]
base = "https://example.org/pump-system/"
repository = "https://gitlab.example.org/pump"

[branch.main]
current = true

[tag.baseline-1]
commit = "0123456789abcdef0123456789abcdef01234567"
```

A project's file can also select the files that hold the project's policy shapes and name the source holons the model draws on (decision 0010, References to versions and References to other sources). The `[project]` table's `shapes` key is a list of patterns that select Turtle files. A `[source.<name>]` table names the source holon `<name>`. Its `adapter` key is `dictionary`, `test-inventory`, or `test-results`, and its `path` key is the path of the file the adapter reads. A dictionary or a test inventory has a `ref` key, which names the recorded ref whose normative graph the adapter resolves the file's keys against, by its name (`fprime-base`) or its full name (`refs/tags/fprime-base`). Its `at` key, when present, holds the full lowercase hash of the commit the file is read at; without it, the file is read at the commit the ref resolves to. A test report has no `ref` key and needs `at` and `tested-commit`, the full lowercase hash of the commit the report's run tested. A path and a pattern are `/`-separated and relative to the top level of the git repository, not to the file or to the project root, and a pattern is matched segment by segment as the source patterns are (Holons). Source tables belong in the file that holds the `[project]` table.

```toml
[project]
base = "https://example.org/pump-system/"
shapes = ["policy/*.ttl"]

[source.tests-baseline-1]
adapter = "test-inventory"
path = "data/tests.csv"
ref = "baseline-1"

[source.results-ci-42]
adapter = "test-results"
path = "data/results.xml"
at = "0123456789abcdef0123456789abcdef01234567"
tested-commit = "89abcdef0123456789abcdef0123456789abcdef"
```

A project's file can also name the intents the model offers (decision 0010, Intents; R6.6, R7.7). An `[intent.<name>]` table names an intent Weft ships, and its optional `closed` key lists the source holons whose input to that intent is closed, by the names of `[source.<name>]` tables of the same file. The input that reads the selected ref's version holon cannot be closed, so a `closed` entry that names a recorded ref, by its name or its full name, is refused. Intent tables belong in the file that holds the `[project]` table, and the intents are read from the working tree's configuration only.

```toml
[intent.verification-task]
closed = ["dictionary-fa2fe56"]
```

A project's file can also state which files hold the model and whether the model uses the profile (decision 0021). The `[model]` table's `sources` key is a list of patterns that select the model's source files, each relative to the project's root directory and refused as a `shapes` pattern is. Its `profile` key is a boolean, `false` when absent, and `true` derives the model with `WeftProfile` and reads the base in `weft.profile.CONFIGURATION`. Both keys are optional. The table belongs in the file that holds the `[project]` table. A command-line option overrides a key (`weft.settings.Selection`), and `weft.versions.derive_refs` derives each recorded ref with the table of the `weft.toml` at the ref's commit, or with the working tree's table when that commit holds no `weft.toml` or its file holds no `[model]` table.

```toml
[model]
sources = ["*.sysml", "parts/*.sysml"]
profile = true
```

A base is an absolute IRI that ends in `/` or `#`. A one-letter scheme is refused as a Windows drive letter, and an `http` or `https` base needs a host. Weft has no default base (decision 0009, AGENTS.md rule 4). A derivation that needs a base the configuration does not set fails, and its error names the setting (`project.base`, `library-package."PumpLibrary".base`, or `key-kind."issue".base`). A file is refused when it holds a table or key outside this format, sets the project's base a second time, or gives one library package or one key kind two different bases. A file is also refused when its repository is not an absolute IRI, a tag has no `commit` or one that is not a full lowercase hash of 40 or 64 hexadecimal digits, a `current` value is not a boolean, a ref's name is not one git creates, refs are recorded or source holons or intents named in a file without a `[project]` table, or refs are recorded and not exactly one is marked current; the error names the setting (`tag."baseline-1".commit`, `branch."main~1"`). A file is refused, and the error names the setting (`source."results".at`), when a source table holds a key outside this format or names another adapter; when a path is empty, begins with `/`, holds a backslash, or has an empty, `.`, or `..` segment; when a shape pattern holds `**`; when a dictionary or test inventory names no ref, a ref whose name git does not create, or a `tested-commit`; when a test report names a ref or lacks `at` or `tested-commit`; or when an `at` or `tested-commit` is not a full lowercase hash. A file is refused, and the error names the setting (`intent."verification-task".closed`), when an intent table holds a key other than `closed`, or when `closed` is not a list of names or names a recorded ref or a name no source table of the file names. `weft.holons.build_holons` refuses an intent Weft does not ship and a `closed` entry that names a source holon whose adapter the intent does not read. Spike 1's `spike/namespace.toml` held several projects in one file and carried the minting patterns as keys; neither is part of this format, and the patterns are fixed by the next section.

## IRI minting

| Element | IRI |
|---|---|
| A `RequirementUsage`, `RequirementDefinition`, `ConcernUsage`, or `ConcernDefinition` with a declared short name | `{base}requirement/{short name}` |
| Any other element of the project's sources | `{base}element/{elementId}` |
| An element of the OMG standard library | `urn:uuid:{elementId}` |
| A class exported from a library package | `{package base}class/{declared name}` |
| An object property exported from a library package | `{package base}property/{owner's declared name}/{feature name}` |
| The target of a trace key `kind:identifier` | `{key-kind base}{identifier}` |
| A `proj:SatisfyClaim` of the projection | `{project base}satisfy/{requirement IRI}/{satisfying element IRI}` |
| The project the model holon describes | `{project base}project` |
| The model holon | `{project base}holon/model` |
| The version holon of the branch or tag `{name}` | `{project base}holon/branch/{name}` or `{project base}holon/tag/{name}` |
| The source holon `{name}` | `{project base}holon/source/{name}` |
| The policy boundary graph every version holon registers | `{project base}holon/boundary/policy` |
| The boundary graph that holds the project's policy shapes for one version holon | `{version holon IRI}/boundary/policy` |
| The report graph of a version holon, its second projection graph (decision 0016) | `{version holon IRI}/projection/report` |
| Any other layer graph of a holon Weft builds | `{holon IRI}/interior`, `{holon IRI}/boundary`, `{holon IRI}/projection`, or `{holon IRI}/context` |
| The model holon's portal to a version or source holon | `{model holon IRI}/portal/branch/{name}`, `{model holon IRI}/portal/tag/{name}`, or `{model holon IRI}/portal/source/{name}` |
| The capability of the intent `{name}` | `{model holon IRI}/capability/{name}` |
| The model holon's template of the intent `{intent}` that reads a version or source holon | `{model holon IRI}/template/{intent}/branch/{name}`, `{model holon IRI}/template/{intent}/tag/{name}`, or `{model holon IRI}/template/{intent}/source/{name}` |
| The agent named `{name}` that runs an intent | `{project base}agent/{name}` |
| The shape graph of the intent `{name}` Weft ships | `https://example.org/weft/intent/{name}`, and its shapes `https://example.org/weft/intent/{name}#{shape}` |

A name in an IRI has every character outside `[A-Za-z0-9_-]` percent-escaped as UTF-8 bytes (`weft.normative.escape_name`), so the branch `feature/x` has the version holon `{project base}holon/branch/feature%2Fx`. A claim's IRI escapes the IRI of each of its two ends as a name, so the `/` between the two ends is the only unescaped `/` after `satisfy/`.

A requirement is the only element kind minted from a name, because it is the only kind the thread links to by short name (OQ2, decision 0008). A concern is a requirement here, as decision 0008 states. A viewpoint, which SysML also specializes from requirements, and a `satisfy` usage of the normative graph are minted from `elementId`. The projection identifies a `satisfy` claim by its two ends instead (decision 0008), and mints it under the project's base whichever package owns the usage. Two elements that would receive one IRI, such as two requirements with one short name, fail the derivation, and the error names both.

`elementId` is the scheme 2 identifier the toolkit's Python bindings assign (`Session.to_full_json` on a session opened with the default `graph_format="legacy"`; decision 0002 pins the toolkit commit, and decision 0011 applies the patch series in `toolkit/patches/` to it).

An element of the standard library keeps OMG's normative identifier as the toolkit resolves it, and Weft mints no IRI of its own for it (decision 0009). The derivation writes the identifier, a UUID, as a `urn:uuid:` URN (RFC 9562), so two projects that reference `ScalarValues::Real` reference the same IRI. A reference to an element absent from the project's JSON is a reference into the standard library, because `weft.toolkit.full_json` refuses sources in which the toolkit's check reports an unresolved reference.

`{base}` is the base of the nearest library package that owns the element, directly or through intermediate owners, and the project's base for an element no library package owns (decision 0014). Ownership is read from each element's `owner` and each relationship's `owningRelatedElement`. A library package is minted under its own base. A source belongs to a library package as a whole when the owned relationships of its root namespace, other than imports and the memberships of comments and documentation, are exactly one membership, whose owned member is a library package. The root namespace of such a source, and the elements it owns outside the package (the membership that holds the package, the imports, and the comments and documentation with their memberships), are minted under that package's base. A root namespace that also owns another member, such as a part definition, a second package, a package that is not a library package, or an alias, is minted under the project's base. The profile, which `weft.toolkit.full_json` receives as the packaged source `weft/library/WeftProfile.sysml` (`weft.profile.source()`), therefore has one IRI per element in every project, because its base and its element identifiers are the same in every project. The package's base also governs the classes and properties the export mints from it. The derivation of the normative graph still fails when a library package among its elements has no configured base (R2.6).

### Source names

`IDS.md` roots each document's identifiers in the source name the toolkit is given, and the toolkit does not normalize it. `weft.toolkit.full_json` passes each file's path relative to the project root, with `/` separators and the case the path is given in, and passes the file's text read as UTF-8 with a leading byte order mark removed and its line ends folded to LF (R2.4). The path is made absolute and normalized without following symbolic links, so a source is named by its link and not by the link's target. One project checked out at two locations therefore derives isomorphic graphs. Spike 1 passed repository-relative names (`spike/model/pump-system.sysml`), so the package's identifiers for the same model differ from the spike's.

An IRI minted from `elementId` is only as stable as the identifier. M1 in `spike/RESULTS.md` measured that the identifiers of positional elements, which include the model's `satisfy` usages, change when a member is added or removed above them in their package, and that some surviving identifiers then denote different elements. A `satisfy` usage of the normative graph is minted this way. A `proj:SatisfyClaim` is minted from the IRIs of its requirement and its satisfying element, so it keeps its IRI while those two keep theirs (below).

## Element mapping from toolkit JSON

The derivation reads the toolkit's full interchange JSON, as `weft.toolkit.full_json` returns it from the bindings built from the commit decision 0002 pins with the patch series in `toolkit/patches/` applied in name order (decision 0011) (`Session.to_full_json` with its default arguments, after `load_library` on the standard library directory). A patch that changes that JSON changes the triples this contract states, so the pull request that adds the patch records the change under Versioning of the contract (AGENTS.md rule 3). The standard library directory is a local path, and no step makes a network request (AGENTS.md rule 9).

Each element maps to one node typed `rdf:type <class IRI>`, where the class IRI is the `$id` of the element's metaclass in the `SysML.schema.json` the toolkit pins (`https://www.omg.org/spec/SysML/20250201/<Metaclass>`). The SysML schema's `$defs` include every KerML metaclass, so no element is typed in the KerML namespace. Only the most specific metaclass is asserted.

OMG publishes the schema under terms that do not allow reposting it, and the toolkit fetches it rather than carrying it (the toolkit's `spec-refs/README.md`). The package therefore carries a table generated from it (decision 0012), `src/weft/data/sysml-metaclasses.json`, which holds each metaclass's `$id` and the range of each of its reference-valued properties. `scripts/schema_table.py` generates the table from the schema in the toolkit checkout `scripts/build_toolkit.py` makes, after `python3 tools/fetch-spec-refs` in that checkout places the schema, and refuses a schema whose SHA-256 differs from the toolkit's `tools/fetch-spec-refs.pins`. The table records the toolkit commit and the schema's SHA-256. `src/weft/test/test_pins.py` compares the commit with `toolkit/pins.toml`, and `src/weft/test/test_metamodel.py` regenerates the table and compares it wherever the schema is present. At commit `c8d256b` the table holds 175 metaclasses and 10,032 reference-valued (metaclass, property) pairs.

The keys `@id`, `@type`, `elementId`, and `aliasIds` produce no triple. A property whose value is `null` or an empty array asserts nothing. An element whose metaclass is not in the table fails the derivation.

## Relationship mapping and property ranges

Each JSON key is emitted as the property `https://example.org/weft/toolkit-vocab#<key>`, prefix `tk:`. The namespace is a draft defined once, in `weft.vocabulary`, until zwelz3/weft#15 chooses the domain of Weft's own vocabulary (R3.2).

A value that is a `{"@id": ...}` reference, or an array of them, is an object property value, emitted as one triple per reference. Before emitting it, the derivation looks up the element's metaclass and the key in the table (AGENTS.md rule 5). A pair with no range fails the derivation, and the error names the metaclass and the property (R2.2). The derivation writes no gap file, and it has no fallback that looks a range up by property name alone.

A string, number, or boolean is emitted as a literal, typed as rdflib types the Python value (`xsd:string` as a plain literal, `xsd:integer`, `xsd:double`, `xsd:boolean`). A literal under a key the table declares a reference fails the derivation, as does an array that mixes references and literals. The lookup is per metaclass, so `tk:value` remains an object property in a `FeatureValue` and a datatype property in a `LiteralString` (OQ16).

The stand-in model (`src/weft/test/data/pump-system/`, copied from `spike/model/` as spike 2 left it, with one false comment removed, and importing `WeftProfile` in place of spike 2's stand-in profile) has 766 elements in the toolkit's JSON, the profile's among them, and derives to 17,978 triples with no failure. With spike 2's stand-in profile it had 663 elements and derived to 15,649 triples. Spike 2's graph of that model has 630 elements and 14,928 triples, from toolkit 0.10.2. The 0.13.0 export adds 33 elements, among them seven `Multiplicity` elements and their memberships, and emits the `ownedMetadata` and `nestedMetadata` properties, which the 0.10.2 export did not.

## Trace links

The derivation adds one triple per trace key and annotated element to the normative graph (R4.2, decision 0013). For each `MetadataUsage` whose `metadataDefinition` is `WeftProfile::TraceLinks` (by qualified name) or a metadata definition that specializes it through `Subclassification` elements, the trace features are the usage's owned features and the features given a value in the specializations of `TraceLinks` that the usage's definition is or specializes. A usage's feature that has a value replaces a definition's feature of the same name. Otherwise a feature's value is taken from the most specific definition that gives it one: a definition that gives the feature a value replaces the value of every definition it specializes, directly or through intermediate definitions, whatever the number of specialization steps between each of them and the usage's definition. Two definitions neither of which specializes the other that give one feature the same set of keys, in any order or with repetitions, give it those keys. Each trace feature's value is read as a string or a parenthesized list of strings, and each string is a key `kind:identifier`; `()` and `null` hold no key. The derivation emits, for each element the usage's `annotatedElement` names, the triple `<element> <property> <{key-kind base}{identifier}>`, with the identifier escaped as a name is. The property is the feature's, except that a `validatedBy` key on a `VerificationCaseUsage` or a `VerificationCaseDefinition` is emitted as `oslc_qm:usesTestScript` (decision 0018).

| Feature | Property | Range |
|---|---|---|
| `trackedBy` | `http://open-services.net/ns/rm#trackedBy` | IRI |
| `implementedBy` | `http://open-services.net/ns/rm#implementedBy` | IRI |
| `validatedBy` | `http://open-services.net/ns/rm#validatedBy`, or `http://open-services.net/ns/qm#usesTestScript` from a verification case usage or definition | IRI |
| `decidedBy` | `https://example.org/weft/profile-vocab#decidedBy` (draft, defined once in `weft.vocabulary`) | IRI |

Each property is an object property, and no trace property is emitted with a literal (AGENTS.md rule 5). `weft.profile.LINK_PROPERTIES` lists the five properties. The key itself stays in the graph as the `tk:value` of its `LiteralString` element, as every literal in the toolkit's JSON does. The operands of a list are read from the list's `ParameterMembership` elements, and an operand that is itself a list is read the same way. The toolkit builds a list of three or more items as one flat `,` expression whose derived `argument` holds only the first two items, so the normative graph's `tk:argument` triples for such a list name two of its items. A feature the profile does not define that the usage owns or a definition gives a value, a value that is not a string or a list of strings, a key without a kind or an identifier, and two definitions that give one feature different keys, when neither the usage nor a definition that specializes either of them gives the feature a value and the two either do not specialize each other or specialize each other through a cycle, fail the derivation, with an error that names the usage, the feature, and both definitions.

## Ordered-property representation

Multi-valued properties whose order the metamodel defines keep that order in the graph in a form a SPARQL query can read (OQ7).

- `ownedRelationship` is an `rdf:List` (`rdf:first` and `rdf:rest` on blank nodes chained from the owner) in the JSON's order, which is the metamodel's (R2.5). `IDS.md`'s positional segments count this array's order, so the toolkit's identifier derivation depends on it. `src/weft/test/test_normative.py` reads the list back with `rdf:rest*/rdf:first` and orders the rows by each node's position.
- Every other multi-valued property (`feature`, `member`, `nestedPart`, and the rest) is a plain set of triples. The KerML metamodel marks ordered features with `isOrdered`, and the toolkit's JSON Schema does not carry that facet. Deciding each property's representation from the metamodel, which R2.5 states as a SHOULD, remains open (OQ7).

An index property (`sysml:index` on a reified link) and holonic's ordering mechanism were considered for `ownedRelationship` in spike 1 and not used. The property-path cost of `rdf:List` against an index property is unmeasured.

## Library package export

`weft.ontology.export_library_package` exports one library package, named by its qualified name, as OWL under the package's configured base (R2.6, OQ4). It ports spike 1's step 5 export (`spike/export/owl_export.py`) and keeps its selection rules.

- A definition with a declared name that the package owns, directly or through nested namespaces, is an `owl:Class`. A nested library package's definitions are exported from that package, under its base, and not from the package that encloses it.
- A `Subclassification` between two exported classes is `rdfs:subClassOf`.
- A part, port, interface, reference, or attribute usage that an exported class owns through a `FeatureMembership`, and whose first type is an exported class, is an `owl:ObjectProperty` with the owner as `rdfs:domain` and the type as `rdfs:range`.

A feature typed by a scalar such as `Real` exports no property, which is the gap M4 in `spike/RESULTS.md` records. Two exported classes with one declared name fail the export. A definition outside the package exports nothing, so the profile's classes are not minted under the base of a package that imports the profile.

## Projection vocabulary

`weft.projection.project` derives the projection of one project from its normative graph (R3.1). The projection restates the normative graph in the thread's terms. Each requirement, component, and verification case in it is the normative graph's IRI for the same element, and each `proj:SatisfyClaim` is minted from its two ends (IRI minting). The terms are in the draft namespace `https://example.org/weft/projection-vocab#`, prefix `proj:`, defined once in `weft.vocabulary` (R3.2). The namespace carries no version, and how the vocabulary is versioned before 1.0 is open (OQ15). `src/weft/vocabularies/projection.ttl` declares each term with its kind, domain, and range, labeled `vs:term_status "draft"`. Spike 1's namespace, `https://weft.ghostsystems.ai/thread/0.1.0/`, is not part of the contract.

Every term except `proj:verdict`, `proj:VerificationMethod`, and its individuals derives from the normative graph by a SPARQL CONSTRUCT query, one file per term group, run with rdflib and with `?base` bound to the project's base: the projection graph's queries are in `src/weft/construct/` and the report graph's in `src/weft/construct/report/` (Report graph).

| Term | Kind | Range | Derived from | Query |
|---|---|---|---|---|
| `proj:Requirement` | Class | | A `sysml:RequirementUsage` or a `sysml:ConcernUsage` with a `tk:declaredShortName` (decision 0008) | `requirements.rq` |
| `proj:Component` | Class | | A `sysml:PartUsage` with a `tk:declaredShortName` that a `sysml:MetadataUsage` annotates (`tk:annotatedElement`), directly or through one of its `tk:type` values, where the metadata usage's `tk:metadataDefinition` has the `tk:qualifiedName` `WeftProfile::Component`, or specializes it through `(^tk:subclassifier/tk:superclassifier)*` as the profile's shapes read it (decision 0005) | `components.rq` |
| `proj:shortName` | Datatype property | `xsd:string` | `tk:declaredShortName` of a requirement, a component, or a verification case | `requirements.rq`, `components.rq`, `verified-by.rq` |
| `proj:SatisfyClaim` | Class | | The pair of a `tk:satisfiedRequirement` and a `tk:satisfyingFeature` of a `sysml:SatisfyRequirementUsage` whose `tk:isNegated` is not `true` | `satisfy.rq` |
| `proj:requirement` | Object property | `proj:Requirement` | The claim's `tk:satisfiedRequirement` | `satisfy.rq` |
| `proj:satisfiedBy` | Object property | None declared | The claim's `tk:satisfyingFeature` | `satisfy.rq` |
| `proj:verdict` | Datatype property | `xsd:string`, one of `"satisfied"`, `"violated"`, `"undecided"` | The claim's verdict from sysml-toolkit's `verify` (below) | None |
| `proj:verifiedBy` | Object property | `proj:VerificationCase` | From the `tk:verifiedRequirement` of a `sysml:RequirementVerificationMembership`, when it is a `sysml:RequirementUsage` or a `sysml:ConcernUsage` with a `tk:declaredShortName`, to the `tk:owner` of the membership's `tk:owningType` (the objective), when that owner is a `sysml:VerificationCaseUsage` or a `sysml:VerificationCaseDefinition` | `verified-by.rq` |
| `proj:VerificationCase` | Class | | The verification case of a `proj:verifiedBy` link | `verified-by.rq` |

`proj:satisfiedBy` declares no range, because SysML lets any feature satisfy a requirement; the F Prime model has a claim satisfied by an attribute usage. OQ15 leans toward `proj:Element` as its range. `proj:requirement` declares `proj:Requirement` as its range, and the projection asserts the type only for a requirement or concern usage with a declared short name. A claim on any other requirement, such as one with no declared short name, links to a node that is a `proj:Requirement` only by RDFS entailment from the range, with no `proj:shortName`. At Violation severity, the profile's shapes require a declared short name of a requirement usage that a `satisfy` claim targets (decision 0008). A `verify` in the objective of a verification case definition can declare a requirement usage in place, which has no declared short name, so the definition is linked only to the short-named requirements its objective verifies.

The verdict is not a graph pattern. `weft.toolkit.export` returns, with the toolkit's JSON, the verdict `verify` gives each `satisfy` usage, read from the bindings' `Session.satisfaction_claims()`. The patch `toolkit/patches/0004-feat-py-satisfaction-claims-with-their-verify-verdicts.patch` adds that call; the pinned bindings have no verification call. Each verdict names its usage by `@id`. `weft.projection.claims_by_usage` runs the WHERE clause of `satisfy.rq` once and maps each usage it matches to the claim it constructs, and the projection attaches the verdict as `proj:verdict` to the claim of the verdict's usage. Two `satisfy` usages with the same two ends are one claim (maintainer, 2026-12-06). `verify` decides a claim from its two ends, so the claim carries the one verdict its usages share. A verdict whose usage constructs no claim, such as the verdict of a negated usage, is attached to none, and neither is any verdict of a claim whose usages were given different verdicts. `Projection.unattached` returns those verdicts. Spike 1 matched a line of the CLI's text report to a claim by the names of the requirement and the satisfying element; the package does not parse the CLI's text.

The stand-in pump model projects to 53 triples, the F Prime model to 158, and the profile corpus to 36. `src/weft/test/test_projection.py` runs the five queries in [queries/](../queries/) against each projection, compares each query's columns with the ones its header states, and compares the rows on the pump model and the corpus and the row counts on the F Prime model. On the pump model, the queries return 6 satisfying-element rows, every verdict `undecided` because the model's requirements carry documentation text rather than a bound constraint, 2 verified-by rows, 0 unsatisfied requirements, 4 unverified requirements, and 3 orphan components (`CMP-3RD`, `CMP-EMBD`, and `CMP-SENS`). Spike 1's rows for the same queries are in `spike/projection/results.md`.

### Report graph

The report graph restates the facts the traceability matrix and the gap analysis read (R8.1, R8.2, DN7), so that a report reads the projection and the source holons and no normative-graph term (decision 0016). `weft.projection.project` returns it as `Projection.report`, derived by the CONSTRUCT queries in `src/weft/construct/report/`, one file per term group, from the normative graph alone. The graph shares no term with the projection graph except `proj:shortName`. No query mints an IRI: each node is the normative graph's IRI for the element, an individual of the projection vocabulary, or a trace link's target.

| Term | Kind | Range | Derived from | Query |
|---|---|---|---|---|
| `proj:ThreadRequirement` | Class | | A `sysml:RequirementUsage` or `sysml:ConcernUsage` that no `sysml:ObjectiveMembership` or `sysml:RequirementVerificationMembership` has as its `tk:ownedMemberElement`, and that has a `tk:declaredShortName` or a `tk:owningNamespace` that is not a requirement or concern usage or definition, the target of `wsh:RequirementVerificationMethodShape` | `thread-requirements.rq` |
| `proj:text` | Datatype property | `xsd:string` | Each `tk:text` of a thread requirement | `thread-requirements.rq` |
| `proj:StereotypedPart` | Class | | A `sysml:PartUsage` that the pattern of `components.rq` selects, with or without a `tk:declaredShortName` | `stereotyped-parts.rq` |
| `proj:shortName`, `proj:qualifiedName`, `proj:declaredName` | Datatype property | `xsd:string` | The `tk:declaredShortName`, `tk:qualifiedName`, and `tk:declaredName` of each requirement, concern, and verification case usage or definition, each part usage, each `tk:satisfyingFeature` of a `sysml:SatisfyRequirementUsage`, and each `tk:client` and `tk:supplier` of a trace dependency | `labels.rq` |
| `proj:verificationMethod` | Object property | `proj:VerificationMethod` | From a requirement or concern usage to the individual named as each `VerificationCases::VerificationMethodKind` literal (by its `urn:uuid`) that the `kind` feature of `VerificationCases::VerificationMethod` metadata (`urn:uuid:0066c1c7-55af-52b8-8197-37c386a91db1`) references, directly or in a sequence, where the metadata's `tk:annotatedElement` is the usage, its `tk:definition`, a verification case whose objective verifies it, that objective, or a usage of the case | `verification-methods.rq` |
| `proj:VerificationMethod` | Class | | `owl:oneOf` `proj:inspect`, `proj:analyze`, `proj:demo`, `proj:test`, which the vocabulary declares | None |
| `proj:subrequirementOf` | Object property | None declared | The `tk:owningNamespace` of a requirement or concern usage, when it is a requirement or concern usage or definition | `subrequirements.rq` |
| `proj:frames` | Object property | None declared | From the `tk:membershipOwningNamespace` of a `sysml:FramedConcernMembership` to its `tk:referencedConcern` | `framed-concerns.rq` |
| `proj:verifies` | Object property | None declared | From the case of a `proj:verifiedBy` link to its requirement, without the condition that the requirement has a `tk:declaredShortName` | `verification-cases.rq` |
| `proj:caseDefinition` | Object property | None declared | From a `sysml:VerificationCaseUsage` to each `sysml:VerificationCaseDefinition` that is its `tk:definition` | `verification-cases.rq` |
| `proj:caseSubject` | Object property | None declared | From a `sysml:VerificationCaseUsage` or `sysml:VerificationCaseDefinition` to the `tk:referent` of the `sysml:FeatureReferenceExpression` that is the `tk:value` of a `sysml:FeatureValue` whose `tk:featureWithValue` is the case's `tk:subjectParameter`, when the case is that parameter's `tk:owningType` (decision 0018) | `case-subjects.rq` |
| `proj:Derivation` | Class | | A `tk:annotatedElement` of a metadata usage whose `tk:metadataDefinition` is `RequirementDerivation::DerivationMetadata` (`urn:uuid:29dd1e66-15fb-5ae5-b208-ef5bddc8a416`) | `derivations.rq` |
| `proj:originalRequirement` | Object property | None declared | The `tk:ownedReferenceSubsetting/tk:referencedFeature` of each `tk:connectorEnd` of the derivation that `OriginalRequirementMetadata` (`urn:uuid:5ef82706-d17f-5400-8a7b-69b0ce919d1a`) annotates | `derivations.rq` |
| `proj:derivedRequirement` | Object property | None declared | The same, for an end that `DerivedRequirementMetadata` (`urn:uuid:a115191d-b821-5a34-b5c0-af125754d725`) annotates | `derivations.rq` |
| `oslc_rm:trackedBy`, `oslc_rm:implementedBy`, `oslc_rm:validatedBy`, the profile's `decidedBy`, and `oslc_qm:usesTestScript` | Object property | IRI | Each trace link triple of the normative graph (Trace links), unchanged | `trace-links.rq` |
| `proj:TraceDependency` | Class | | A `tk:annotatedElement` of a metadata usage whose `tk:metadataDefinition` has the `tk:qualifiedName` `WeftProfile::Trace` or specializes it through `(^tk:superclassifier/tk:subclassifier)*` (decision 0013) | `trace-dependencies.rq` |
| `proj:traceClient` | Object property | None declared | Each `tk:client` of the trace dependency | `trace-dependencies.rq` |
| `proj:traceSupplier` | Object property | None declared | Each `tk:supplier` of the trace dependency | `trace-dependencies.rq` |

`proj:subrequirementOf` also links the usages that a `verify` or a `frame` creates, named or not. A `verify` creates a requirement usage owned by the case's objective, and a `frame` in a requirement or a concern, usage or definition, creates a concern usage owned by that element, so each is the subject of a `proj:subrequirementOf` triple whose object is its owner. A `frame` in a viewpoint gives no such triple, because the derivation types a viewpoint only as `ViewpointDefinition` or `ViewpointUsage`, which the term's query does not match.

`proj:originalRequirement` and `proj:derivedRequirement` have the domain `proj:Derivation`, `proj:traceClient` and `proj:traceSupplier` the domain `proj:TraceDependency`, and `proj:text` the domain `proj:ThreadRequirement`; the other report properties declare no domain, because a requirement, a concern, an owner, and a verification case can each be a usage or a definition. A thread requirement need not have a declared short name, so it need not be a `proj:Requirement`, and a stereotyped part with no declared short name is not a `proj:Component`. `proj:verifies` entails no `proj:Requirement`, which `proj:verifiedBy`'s domain does. A dependency that only `ModelingMetadata::Refinement` or no metadata annotates is not a trace dependency, and neither is one that a metadata definition named `Trace` outside `WeftProfile` annotates. `subject queue : ComQueue = ComCcsds::comQueue;` gives its case a `proj:caseSubject` to `ComCcsds::comQueue`, and so do an initial value (`:= ComCcsds::comQueue`) and a default (`default ComCcsds::comQueue`). A subject given only a type, a subject that subsets or references a feature, and a case usage that takes its subject from its definition give none. The case must own its subject parameter, so a parameter it inherits gives none. The toolkit exports a usage with no subject of its own as its own `tk:subjectParameter` ([zwelz3/weft#135](https://github.com/zwelz3/weft/issues/135)), which the usage does not own. Such a usage therefore gives none, so `verification v : VDef = other;` does not make `other` the subject of `v`. A component's existing tests are the `oslc_qm:usesTestScript` values of the cases whose `proj:caseSubject` it is, and no report term relates them to a requirement.

The report graphs of the stand-in pump model, the F Prime model, and the profile corpus hold 82, 257, and 102 triples.

## Differences from Flexo's RDF

flexo-mms-sysmlv2 (at the commit OQ7 cites) also maps SysML v2 API JSON to RDF. The two mappings differ in these respects, which matter to a consumer that reads both (OQ7, `docs/outreach/flexo-sysmlv2-rdf.md`):

- Class IRIs. This contract types each element with `https://www.omg.org/spec/SysML/20250201/<Metaclass>`, the `$id` in the toolkit's JSON Schema; the SysML schema's `$defs` include every KerML metaclass, so no element is typed in the KerML namespace. Flexo types elements with `https://www.omg.org/spec/SysML#<key>`, the API JSON `@type` value.
- Property IRIs. This contract emits properties in Weft's draft namespace, `https://example.org/weft/toolkit-vocab#<key>`. Flexo emits them as `https://www.omg.org/spec/SysML#<key>`.
- Element IRIs. This contract mints a project's elements under the project's own base and writes a standard-library element's identifier as `urn:uuid:<id>`. Flexo mints `urn:sysmlv2:element:<id>` for every element on every deployment.
- Order. This contract keeps `ownedRelationship` order as an `rdf:List` and emits other multi-valued properties unordered. Flexo emits multi-valued properties unordered and keeps order only in a serialized JSON string.
- Types. Both emit only the element's most specific metaclass as `rdf:type`. This contract emits no metaclass hierarchy, so its graph does not answer `?x a sysml:Feature` for a `PartUsage`. Flexo's element triples do not answer it either. Flexo seeds a metaclass hierarchy as a named graph in its compose deployment, and its query API matches an `@type` constraint with the `=` or `in` operator against every specialization of the named metaclass.

## Adapters

`weft.adapters` turns one file of a source outside the model into the graph of a source holon (R5.1 to R5.3, decision 0003). An adapter reads a file from a path, or its contents read from git as a `weft.adapters.Document`, whose name the errors give in place of the path (`{commit}:{path}`). The graph is the interior of the source holon `weft.holons.build_holons` registers for it (Holons); the module itself builds no holon. Each source has its own vocabulary (OQ10), in a draft namespace defined once in `weft.vocabulary` and declared, with every term labeled `vs:term_status "draft"`, in a file of `src/weft/vocabularies/` (R3.2):

| Source | Namespace | Prefix | File |
|---|---|---|---|
| An F Prime dictionary | `https://example.org/weft/dictionary-vocab#` | `dict:` | `dictionary.ttl` |
| A test inventory and a test report | `https://example.org/weft/test-vocab#` | `tst:` | `test.ttl` |

The test vocabulary's prefix is `tst:` and not `test:`, because `test:` is the key kind of a test identifier.

Each record an adapter reads is minted as the target of the trace key that names it, `{key-kind base}{identifier}`, with the identifier escaped as a name is (IRI minting, decision 0013). A kind with no configured base fails the adapter, and the error names the setting (`key-kind."test".base`). The adapters read only the key-kind bases of the configuration and never the project's base or a library package's base. A key-kind base can lie under the project's base: `models/fprime-comccsds/weft.toml` puts the `command`, `event`, `telemetry`, and `test` bases under the F Prime project's base, so the dictionary entries and tests of that project are minted under it.

| Function | Reads | Records and their keys |
|---|---|---|
| `read_dictionary` | A CSV table of an F Prime dictionary with the columns `kind`, `name`, and `id`, such as `data/fprime-comccsds/instance/comccsds-dictionary.csv` | Each row, as `command:{name}`, `event:{name}`, or `telemetry:{name}` by its `kind` |
| `read_test_inventory` | A CSV table with the columns `test` and `requirements`, whose requirement identifiers are separated by `;`, such as `data/fprime-comccsds/trace/tests.csv` | Each row, as `test:{test}` |
| `read_test_results` | A JUnit XML report of one run, and the full hash of the commit the run tested | Each `testcase`, as `test:{classname}.{name}`, or `test:{name}` when it has no `classname`; the commit, as `commit:{hash}` |

| Term | Kind | Range | Emitted from |
|---|---|---|---|
| `dict:Command`, `dict:Event`, `dict:TelemetryChannel` | Class | | A dictionary row whose `kind` is `command`, `event`, or `telemetry` |
| `dict:name` | Datatype property | `xsd:string` | A dictionary row's `name` |
| `dict:identifier` | Datatype property | `xsd:integer` | A dictionary row's `id` |
| `dict:definedBy` | Object property | None declared | From a dictionary entry to the `sysml:PartUsage` whose `tk:declaredShortName` is the entry's name before its last `.`, the component instance |
| `tst:Test` | Class | | A row of the test inventory, or a test case of the report |
| `tst:Commit` | Class | | The commit the report's run tested |
| `tst:name` | Datatype property | `xsd:string` | A test's identifier |
| `tst:taggedWith` | Object property | None declared | From a test to the requirement whose `tk:declaredShortName` is an identifier the inventory tags the test with, where a requirement is an element of a metaclass the derivation mints from a short name (IRI minting) |
| `tst:outcome` | Datatype property | `xsd:string`, one of `"passed"`, `"failed"`, `"error"`, `"skipped"` | `"error"` when the test case has an `error` child, otherwise `"failed"` when it has a `failure` child, otherwise `"skipped"` when it has a `skipped` child, a `status` of `notrun`, or a `result` of `suppressed` or `skipped`, and otherwise `"passed"`. A `status` of `notrun` gives `"skipped"` whatever the `result`, and a `result` of `suppressed` or `skipped` whatever the `status`. GoogleTest writes `status="notrun" result="suppressed"` for a disabled test, which did not run, and `status="run" result="skipped"` for a test that ran and skipped itself with `GTEST_SKIP` |
| `tst:ranAt` | Object property | `tst:Commit` | From each test of the report to the commit |

### Identity of tests and commits across the model and the adapters

A trace key in the model and an adapter's record share an IRI only when the key's identifier is the identifier the adapter mints from. A test that a `validatedBy` key names is the record of a test report when the key's identifier is the report's `{classname}.{name}`, which is the form GoogleTest writes and `trace/tests.csv` uses (`OffNominal.BufferAsyncIngressDrop`). pytest's `--junitxml` writes the `classname` from the module path, so `pump/test_mass.py::test_dry_mass` is reported as `classname="pump.test_mass" name="test_dry_mass"` and minted from `pump.test_mass.test_dry_mass`. A key in pytest's node-ID form, the form decision 0013's example and the profile corpus use, therefore names a different IRI from the test's record in a pytest report. The adapter maps no node ID to a report identifier. A `commit:` key and the report's commit share an IRI only when the key holds the full hash, because the adapter accepts only a full hash and the derivation resolves an abbreviated key to an IRI of its own.

### Resolution and failures

The dictionary and test inventory adapters take the model's normative graph and link a record only to an element of it, by the IRI the derivation minted for that element. The match is exact on the declared short name and covers every element of the graph of the stated metaclass, including the elements of the project's library packages; a standard-library element has no subject in the graph and is never matched. A key that names no element of the kind the table states, or several, produces no link. The adapter returns it in `SourceGraph.unresolved`, with the record and the elements the key names, and the record keeps its other triples (maintainer, 2026-12-06).

A CSV table is read as UTF-8 with an optional byte order mark, and each header and value is stripped of surrounding whitespace; a report's `name` and `classname` are stripped too, so ` S.t ` in an inventory and `S.t` in a report give one IRI. A table that is not UTF-8 and a table with no data row fail the adapter, and the error names the file; a table with no data row fails as a report with no test case does. A table without one of the columns an adapter reads, and a header that names one of those columns more than once after stripping (`id, id`), fail the adapter, and the error names the file and the column. A row of another kind, a dictionary name with no component instance, an `id` that is not a string of ASCII digits, an inventory row with an empty `test`, and a record a file holds twice fail the adapter, and the error names the file and the line.

JUnit XML records no commit, so `read_test_results` takes the commit as an argument and refuses a hash that is not 40 or 64 lowercase hexadecimal digits. A report whose root is not an unqualified `testsuites` or `testsuite`, a report with no test case, a test case without a name, a test identifier that occurs twice, and a report that is not well-formed XML fail the adapter. GoogleTest records a failure in `SetUpTestSuite`, `TearDownTestSuite`, or a global environment as a test case with an empty name, so a report that holds one fails the adapter and none of its tests receives an outcome. The outcome and the commit are properties of the test, with no node for the result. "Latest" and the pairing of an outcome with its commit therefore hold within the graph of one report: each graph holds one report, the latest when it is read from the latest run, and the union of two reports' graphs gives a test two outcomes and two commits with nothing that pairs them.

The stand-in dictionary derives to 140 triples: 35 entries (3 commands, 21 events, and 11 telemetry channels), each linked to one of the F Prime model's part usages. Its test inventory derives to 67 triples, 31 tests of which 5 are tagged with SVC-COMQUEUE-013. The report `data/fprime-comccsds/trace/test-results.xml`, written by hand for those 5 tests, derives to 21 triples. Every component instance and requirement tag in the stand-in data resolves to one element.

## Holons

`weft.versions.derive_versions` resolves every ref the configuration records to a commit in the project's git checkout, and fails before any derivation when a ref does not resolve or a tag resolves to a commit other than the one its `commit` key records (R6.4). A tag resolves as `refs/tags/<name>`. A branch resolves as `refs/heads/<name>`, or as `refs/remotes/origin/<name>` when the checkout has no local branch of that name, as in a CI checkout of a pull request. It then reads the project's sources at each commit with `git ls-tree` and `git cat-file`, selected by patterns relative to the project root (`weft.refs.sources_at`), and derives the normative graph and the projection of each with the configuration at its commit (below). A source read from git is named, decoded, and given LF line ends as `weft.toolkit.export` names and reads a file, so a ref derives the same IRIs as a checkout of its commit. Each `/`-separated segment of a pattern is matched against one segment of a path, so `*` never matches a `/`; a pattern that contains `**` is refused, and so is a selected file whose path or contents is not UTF-8. A selected file committed as a symbolic link (tree mode `120000`) is refused as well. Its blob holds the path the link points to, not the contents a checkout reads, and Weft does not resolve links.

Each ref is derived with the project's `weft.toml` as it is at the ref's commit, read from git at the path, from the top level of the repository, that `derive_versions` is given (`models/fprime-comccsds/weft.toml`), together with the configuration files of the library packages the installed Weft ships. That configuration gives the bases the ref's elements, its projection, and the keys of its sources are minted under, and its `shapes` patterns select the ref's project policy shapes, read at the same commit. The path names a regular file that git tracks, and it is matched against the paths the index holds byte for byte, because git reads a commit's files only at those paths. A path the index holds only in another letter case or Unicode normalization is refused, and the error names the index's spelling. An untracked file, a path outside the working tree, a tracked file that is a symbolic link or is missing from the working tree, and a path that names a directory inside the working tree through a symbolic link are refused as well; a symbolic link outside the working tree, such as one the repository's own location passes through, is followed. When the commit holds no file at that path, the ref is derived with the working tree's configuration, and its project policy shapes are the files that configuration selects among the files git tracks, read from the working tree. An untracked file is not selected, and a selected file that is missing from the working tree, is a symbolic link, or lies under one is refused. The recorded refs, the current ref, the repository, and the project's base under which the holons are minted are the working tree's configuration's, whichever configuration a ref is derived with. A ref whose commit configures another project base therefore has its elements minted under that base and its version holon minted under the working tree's.

`weft.sources.read_sources` reads the source holons the configurations name. A ref's source holons are the dictionaries and test inventories whose `ref` names it in the configuration the ref is derived with. The source holons that pair with no ref, the test reports, are those of the working tree's configuration. A source table that names another ref is not read for this one, so a change to a ref's pairing in a commit applies to the refs at or after that commit. Each file is read from git at its `at` commit, or at its ref's commit, and the adapter reads it with the key-kind bases of the configuration its ref is derived with, or of the working tree's for a test report. Two configurations that name one source holon for different refs or with different settings fail the build, and so does a working tree's source table that names a ref it does not record or a short name that a recorded branch and a recorded tag share.

`weft.holons.build_holons` builds the holons of one project in a new dataset on holonic's in-memory backend (decisions 0003 and 0010):

| Holon | Types | Interior | Projection | Boundary | Context |
|---|---|---|---|---|---|
| Model holon, labeled `Model of {project base}` | `cga:IndexHolon`, `cga:PersistentHolon` | The model's description (below) | None | `{model holon IRI}/boundary`, which holds the icon portals to the version and source holons and the intents' portal templates | None |
| Version holon, one per recorded ref, `cga:memberOf` the model holon and labeled with the ref's full name | `cga:DataHolon` | The ref's normative graph | Two graphs: the ref's projection, `{holon IRI}/projection`, and its report graph, `{holon IRI}/projection/report` (decision 0016) | `{project base}holon/boundary/policy`, one graph that every version holon registers, holding the policy shapes the package ships, the profile's `src/weft/shapes/weft-profile.ttl` by default; and, when the ref's configuration selects project policy shapes, `{version holon IRI}/boundary/policy`, which holds them | The ref's full name and commit, where its configuration came from, and the versions of Weft and of the profile |
| Source holon, one per source the configurations name, labeled with the source's name | `cga:DataHolon` | The adapter's graph | None | None | None |

Each holon is also typed `cga:Holon`, and each layer graph is registered on its holon in holonic's registry. The model holon has one `cga:IconPortal` to each version holon, labeled with the ref's full name, and one to each source holon, labeled with the source's name. A portal or template that `weft.holons.add_portal` or `weft.holons.add_template` declares from a holon is written to `{holon IRI}/boundary`, which is registered as a further boundary of that holon, so the shared policy graph holds only the policy shapes. A source holon is not `cga:memberOf` the model holon. Removing one version holon with holonic's `remove_holon` keeps the policy graph the others register (decision 0010, behavior 8). Membrane validation of a version holon (`HolonicDataset.validate_membrane`) applies the policy shapes, SPARQL-based targets included, to the normative graph, and each result names its focus node (R6.3).

`build_holons` takes the sources `weft.sources.read_sources` returns and refuses a set of sources other than the one the configurations name, each resolved against the ref its table names. Each source holon is one extraction of a source, named by its table (`dictionary-fbdc473`). The model holon's interior records each source holon's adapter, path, and the commit its file was read at, and records its pairing with `mdl:resolvedAgainst`, from the source holon to the version holon of the ref its keys were resolved against. A test report has no pairing. An extraction resolved against two refs is two source holons with two names. `models/fprime-comccsds/weft.toml` pairs `dictionary-fbdc473` and `test-inventory-fbdc473` with the tag `fprime-base` (`d0263f6`), `dictionary-fa2fe56` and `test-inventory-fbdc473-fprime-capture` with the tag `fprime-capture` (`ddb32e5`), the pairing of the demonstration in `docs/outreach/openmbee-2027-proposal.md`, and `test-inventory-433db6e` with `main`, and `dictionary-fprime-measurement` and `test-inventory-fprime-measurement` with the tag `fprime-measurement` (`687a499`), the ref of arm A of the measurement in `docs/measurements/requirement-test-links/`. It pairs no source with the tag `fprime-withheld`, which names the commit of `fprime-capture`. The commits of `fprime-base`, `fprime-capture`, and `fprime-measurement` each hold a `weft.toml` that names the two source holons paired with that tag and records no ref, so each of the three tags is derived with its own commit's configuration and pairs with the sources that configuration names. `fprime-withheld` is derived with the configuration of `ddb32e5`, the commit of `fprime-capture`, whose sources pair with `fprime-capture`, so no source pairs with `fprime-withheld`.

A version holon's context records where the configuration its ref was derived with came from: `mdl:configurationCommit` with the commit's full hash, or `mdl:configuredFromWorkingTree true` when the commit held no `weft.toml`. Exactly one of the two is present. A context that records `mdl:configuredFromWorkingTree true` also records which configuration file was read, with three terms that hold no path. `mdl:workingTreeHead` is the full hash of the commit `HEAD` names, and is absent when `HEAD` names no commit, as on a branch with no commit yet. `mdl:configurationBlob` is the object id `git add` would give the working tree's `weft.toml` in an index read from `HEAD`'s tree. Weft stages the file into a temporary index outside the repository with `git update-index --info-only`, which writes no object, with the repository's hooks disabled, so the repository's index and object store are not written, and a `skip-worktree` or `assume-unchanged` bit on the repository's index entry does not hide an edit. `mdl:configurationDiffersFromHead` is `false` when `HEAD`'s tree holds an entry at the configuration path with that object id and the mode `git add` would give the file, and `true` otherwise. When the flag is `false`, `git cat-file` reads the configuration back from the repository by `mdl:configurationBlob`. Both values follow from what `git add` would store in that checkout, so a checkout's attributes and git configuration change them where they change what `git add` stores. Settings that do so include line end conversion (`core.autocrlf`, the `eol` and `text` attributes), a clean filter or `working-tree-encoding` configured for the file, `core.fileMode` when the file's executable bit is set, and `core.symlinks` when `HEAD` holds a symbolic link at the configuration path, where `core.symlinks false` keeps the link's mode for the file. Under `core.autocrlf` and the `text=auto` attribute, git leaves a file unconverted when `HEAD`'s copy has CRLF line ends, so two checkouts that differ only in those settings record different object ids only for a `weft.toml` with CRLF line ends where `HEAD`'s copy has none; such a file gets the object id of its LF form in a checkout that converts line ends and the object id of its CRLF form in one that does not. The `text`, `eol=lf` and `eol=crlf` attributes convert the file whatever `HEAD`'s copy holds, so a checkout that sets one of them can record a different object id and flag than one that does not, for an unmodified file too. With `core.safecrlf true`, the recorded object id can be one that `git add` refuses to store. Two checkouts at different paths with the same `HEAD`, the same `weft.toml`, and the same attributes and git configuration therefore record the same context. The three terms identify only the configuration file; the policy shapes the working tree's configuration selects are read from the working tree, and the context records no object id for them. The context also records `mdl:weftVersion`, the version of the Weft package that derived the ref and built the holon, and `mdl:profileVersion`, the version of `WeftProfile` and its shapes as that package ships them. The profile is released with the package, so the two values are equal until the profile carries a version of its own.

holonic also writes nodes of its own into the registry, such as `urn:holarchy:registry` and its inventory nodes with their `cga:refreshedAt` timestamps. Their IRIs and triples are holonic's and outside this contract.

The model's description and a version holon's context use the draft namespace `https://example.org/weft/model-vocab#`, prefix `mdl:`, defined once in `weft.vocabulary` and declared in `src/weft/vocabularies/model.ttl` with every term labeled `vs:term_status "draft"` (R3.2). The terms of holonic's ontology keep its namespace, `urn:holonic:ontology:`, prefix `cga:`.

| Term | Kind | Range | Subject and object |
|---|---|---|---|
| `mdl:project` | Object property | None declared | From the model holon to the project, `{project base}project` |
| `mdl:repository` | Object property | None declared | From the model holon to the configured repository |
| `mdl:recordedRef` | Object property | `cga:Holon` | From the model holon to the version holon of each recorded ref |
| `mdl:currentRef` | Object property | `cga:Holon` | From the model holon to the version holon of the ref marked current |
| `mdl:resolvedAgainst` | Object property | `cga:Holon` | From a source holon to the version holon its keys were resolved against, in the model holon's interior |
| `mdl:refName` | Datatype property | `xsd:string` | A version holon's ref, by its full name (`refs/heads/main`), in the model holon's interior and the version holon's context |
| `mdl:commit` | Datatype property | `xsd:string` | The full hash of the commit the version holon's ref resolved to, in the same two graphs |
| `mdl:configurationCommit` | Datatype property | `xsd:string` | The full hash of the commit whose `weft.toml` the version holon's ref was derived with, in the version holon's context |
| `mdl:configuredFromWorkingTree` | Datatype property | `xsd:boolean` | `true` when the version holon's ref was derived with the working tree's configuration, in the version holon's context |
| `mdl:configurationBlob` | Datatype property | `xsd:string` | The object id `git add` would give the working tree's `weft.toml` in an index read from `HEAD`'s tree, in the context of a version holon whose ref was derived with the working tree's configuration |
| `mdl:workingTreeHead` | Datatype property | `xsd:string` | The full hash of the commit `HEAD` names in the working tree whose `weft.toml` the version holon's ref was derived with, in the same context; absent when `HEAD` names no commit |
| `mdl:configurationDiffersFromHead` | Datatype property | `xsd:boolean` | `false` when `HEAD`'s tree holds the working tree's `weft.toml` with the object id and mode `git add` would give it, and `true` otherwise, in the same context |
| `mdl:weftVersion` | Datatype property | `xsd:string` | The version of the Weft package that derived the version holon's ref, in the version holon's context |
| `mdl:profileVersion` | Datatype property | `xsd:string` | The version of `WeftProfile` and its shapes that package ships, in the version holon's context |
| `mdl:adapter` | Datatype property | `xsd:string` | A source holon's adapter, `dictionary`, `test-inventory`, or `test-results`, in the model holon's interior |
| `mdl:sourcePath` | Datatype property | `xsd:string` | The path, from the top level of the repository, of the file a source holon was read from, in the model holon's interior |
| `mdl:sourceCommit` | Datatype property | `xsd:string` | The full hash of the commit a source holon's file was read at, in the model holon's interior |
| `cga:providesCapability` | Object property | `cga:Capability` | From the model holon to the capability of each intent the model offers |

Each capability is typed `cga:Capability`, labeled with the intent's name, and has the intent's shape graph as `cga:producesOutput` and each source holon the intent names as `cga:requiresInput`. An intent names every source holon written by an adapter it reads (Intents). A run reads only the source holons paired with the selected ref or with no ref, so `cga:requiresInput` lists the inputs of the runs on every recorded ref, more than one run reads.

For each intent the model offers, the model holon's boundary holds one `cga:PortalTemplate` per recorded ref, whose `cga:sourceHolon` is that ref's version holon, and one per source holon the intent names (R7.6). Each template is declared in `{model holon IRI}/boundary`, is labeled `{intent} from {ref's full name}` or `{intent} from {source name}`, carries the text of the intent's query file for that input as `cga:constructQuery`, and serves the intent's capability through `cga:servesCapability`. A version holon's template reads its projection graphs (`cga:sourceLayer cga:ProjectionRole`), and a source holon's template reads its interior (`cga:sourceLayer cga:InteriorRole`). holonic writes these triples with `HolonicDataset.add_portal_template`.

## Holon access declarations

`weft.holons.add_portal` and `weft.holons.add_template` write the access declarations decision 0010 fixes (R6.5, R7.7). `build_holons` writes no sealed portal. It writes the template of each input the configuration closes with `cga:isTraversable false`, and every other template without `cga:isTraversable`.

- A sealed portal is typed `cga:SealedPortal`, the exact class, and not a subclass of it.
- `cga:isTraversable` is an `xsd:boolean`.
- The template of an input that the project configuration marks closed stays in the model holon's boundary with its `cga:servesCapability`, and carries `cga:isTraversable false`.
- A template is typed `cga:PortalTemplate` and no portal class or subclass of one, so `cga:isTraversable false` is the only declaration that suspends one.

## Intents

An intent Weft ships is a directory of `src/weft/intents/` that holds `intent.toml` and `shape.ttl` (`weft.intent`; decision 0010, Intents). `intent.toml` names the intent's label, the node shape of `shape.ttl` a run targets at its focus element, the query that reads the selected ref's version holon, and the query that reads a source holon of each adapter the intent reads. Every query is a CONSTRUCT query in `src/weft/intents/queries/`, and intents that read one input share its file (R7.4). A query file holds no `#`, in a comment, a string, or an IRI, except in the IRI of a line that holds only a `PREFIX` or `BASE` declaration, because its text is emitted as a template's `cga:constructQuery`. A query reads its whole input and is not bound to the focus element. Each property shape of the focus shape states a path from the focus element: an IRI, an `sh:inversePath` of one, or a list of two or more of those.

`weft.intent.read_intent` reads the shape graph by a walk from the focus shape (`weft.intent.read_shapes`) and refuses the intent unless the graph holds exactly the triples the walk reads. The walk reaches the graph's IRI, the focus shape, each property shape the focus shape names, each property shape's path, and each list cell and inverse path of a path. Each node the walk reaches holds only these triples, where the descriptions are any `rdfs:label`, `rdfs:comment`, and `vs:term_status` literals:

| Node | Triples |
| --- | --- |
| The shape graph, `https://example.org/weft/intent/{name}` | One `rdf:type owl:Ontology`, and the descriptions |
| The focus shape | One `rdf:type sh:NodeShape`, one or more `sh:property` values, each an IRI under `https://example.org/weft/intent/{name}#` other than the focus shape, and the descriptions |
| A property shape | One `rdf:type sh:PropertyShape`; one `sh:path`, an IRI or a blank node; at most one `sh:minCount`, a non-negative `xsd:integer`; any `sh:hasValue` IRIs; at most one `sh:severity`, which is `sh:Violation`, `sh:Warning`, or `sh:Info`; any `sh:message`, `sh:name`, and `sh:description` literals; and the descriptions |
| A list cell of a path | One `rdf:first`, an IRI or an inverse path, and one `rdf:rest`, the next cell or `rdf:nil` |
| An inverse path, a blank node | One `sh:inversePath`, an IRI |

A path that is a blank node with `rdf:first` is a list, and a list has two or more cells. The walk reaches each node once, so a list has no cycle and no blank node is shared. The error names the refused triple, or the node and the predicate it lacks. No shape of the graph therefore has a target, states a SPARQL constraint, or names another shape, and every result of a run names the path of a property shape of the focus shape (R7.4). `weft.holons.build_holons` and `weft.runner.run_intent` take a `weft.intent.IntentDefinition` and do not check it again, so the walk and the rule for query files bind the definitions `read_intent` returns.

Weft ships the verification task intent, `verification-task` (R7.3). Its shape requires, at Violation severity, that the focus element is a `proj:Requirement` with a `proj:shortName` and a `proj:verificationMethod`, that a `proj:SatisfyClaim` names it, that the claim has a `proj:satisfiedBy` element, and that a dictionary entry is `dict:definedBy` that element. The requirement's existing tests are those of the component that satisfies it (decision 0018, Reading a component's tests): each `oslc_qm:usesTestScript` value of a verification case whose `proj:caseSubject` is a `proj:satisfiedBy` element of a claim that names the requirement, with the `tst:name` the paired test inventory's record of that test holds. The tests and their names are content the shape reaches and no constraint requires, so a run on a requirement whose satisfying component is the subject of no verification case conforms and holds no test. `requirement.rq` reads each case's `proj:caseSubject` and `oslc_qm:usesTestScript` from the version holon's report graph, and `test-inventory.rq` reads each test's type and name from the paired test inventory's interior. A test the case uses and the inventory does not record is held without a name. The intent does not read `tst:taggedWith`. On `fprime-capture` the run on SVC-COMQUEUE-013 holds the 26 tests that `ComQueueVerification::comQueueUnitTests` uses, each with its name, and the run on SVC-COMCCSDS-003, whose satisfying component `fprimeRouter` is the subject of no case, holds none.

`weft.runner.run_intent` runs an intent on a recorded ref and a focus element (R7.1). It adds a working holon typed `cga:EphemeralHolon` and `cga:AggregateHolon` under `{project base}holon/working/`, registers as its boundary a copy of the intent's shape graph in which the focus shape has the focus element as `sh:targetNode`, and traverses into it, with `traverse_template` and the agent `{project base}agent/{name}`, the intent's template from the ref's version holon and its templates from the source holons paired with that ref or with no ref. It then validates the working holon's membrane, records the validation, and removes the holon. A template `traverse_template` refuses with `SealedPortalError` because it has `cga:isTraversable false` ends the run with a denial that names the template and the source holon it reads, and no other template is traversed (R7.8). A template sealed by its type is not a closed input, and the run raises the error. The working holon is removed whether the run completes or raises. The run returns content only when the report has no Violation, and the content is the triples of the working holon the focus shape's paths reach from the focus element.

The run's provenance record is the working holon's context graph, as holonic writes it, without `cga:lastProjectionHash`, with the `mdl:refName`, `mdl:commit`, and `mdl:sourceCommit` the model holon's interior records for each holon the run read. holonic types each traversal and the validation `prov:Activity` and associates each with the agent. The working holon's IRI, the graphs under it, and the IRIs holonic mints for its activities and associations (`urn:prov:traversal:`, `urn:prov:validation:`, `urn:prov:association:`) are outside this contract. A run adds no portal or template, and the store holds no graph of the working holon after it.

## Versioning of the contract

The contract carries its own version, and a change to emitted triples increments it regardless of the package version (AGENTS.md rule 3). After 0.12.0, a change that is not additive increments the minor version, and an additive change increments the patch version; decision 0020 defines additive. Each "Changes from" entry states which kind the increment is. Earlier versions incremented the minor version for every change. Version: **0.13.2**. Version 0.2.0 was the first version the package implements. The contract covers the configuration format, the IRI minting rules, the toolkit-JSON-to-RDF mapping, the trace links, the ordered-property representation, the library package export, the projection vocabulary, the adapters, the holons, and the intents. Shape derivation (`spike/shapes/`) is not yet covered.

Changes from 0.13.1 (additive):

- The configuration format gains the `[model]` table, with the keys `sources` and `profile` (Configuration; decision 0021).
- The increment is additive (decision 0020): a file without the table is read as before, and no IRI and no emitted triple changes. `weft.versions.derive_version` and `weft.versions.derive_versions` take the source patterns and the packaged library packages from their caller as before, and the new `weft.versions.derive_ref` and `weft.versions.derive_refs` settle them from the table. For a configuration without the table and the same patterns and profile use on the command line, `derive_refs` gives the versions `derive_versions` gave.
- A Weft that implements 0.13.1 or earlier refuses a file that holds the table (`unknown tables ['model']`).
- `weft.configuration.parse_configuration` reports every problem of a file in one `ConfigurationError`, one per line of its message. A file with one problem gives the message it gave before.

Changes from 0.13.0 (additive):

- A version holon's context that records `mdl:configuredFromWorkingTree true` adds `mdl:configurationBlob` and `mdl:configurationDiffersFromHead`, and `mdl:workingTreeHead` when `HEAD` names a commit (Holons). A context that records `mdl:configurationCommit` does not change.
- The increment is additive (decision 0020): no IRI and no existing triple changes, no existing term's range changes, and every new triple uses one of the three new terms. For every input `weft.versions.derive_versions` accepts, each triple 0.13.0 emitted is still emitted. Each ref `models/fprime-comccsds/weft.toml` records is derived with its own commit's configuration, so the F Prime holons emit the same triples. The terms are used by the test repositories of `src/weft/test/test_holons.py`, whose commits hold no `weft.toml`.
- The Python API `weft.holons.Version` adds the field `working_tree`, a `weft.holons.WorkingTreeConfiguration`, which `weft.versions.derive_version` sets when it falls back. `build_holons` refuses a version that gives both or neither of `configured_at` and `working_tree`, so a caller that builds a `Version` with `configured_at=None` and no `working_tree` gets a `ValueError`.

Changes from 0.12.0 (not additive):

- The verification task intent reads the existing tests of a requirement through the component that satisfies it, in place of the tests the paired test inventory tags with the requirement (Intents). In its shape graph, `https://example.org/weft/intent/verification-task`, the path of `task:TestNameShape` is `( [ sh:inversePath proj:requirement ] proj:satisfiedBy [ sh:inversePath proj:caseSubject ] oslc_qm:usesTestScript tst:name )` in place of `( [ sh:inversePath tst:taggedWith ] tst:name )`, `task:TestShape` is removed, and the graph's `rdfs:comment` states the reading. A run's content holds each test's `oslc_qm:usesTestScript` triple through `task:TestNameShape`'s path, whose every step the content includes, so `task:TestShape` added no triple to it. No shape IRI is added, and no constraint changes. A run's content no longer holds the tests the inventory tags with the requirement or their `tst:taggedWith` triples.
- The text of `requirement.rq` and `test-inventory.rq` changes, so the `cga:constructQuery` of each template of the verification task that reads a version holon or a test inventory source holon changes. `requirement.rq` adds `proj:caseSubject` and `oslc_qm:usesTestScript` triples to what it constructs, and `test-inventory.rq` no longer constructs `tst:taggedWith`. In the F Prime model holon's boundary, six of the intent's eight templates change: the three that read a version holon and the three that read a test inventory.
- On `fprime-capture`, the working holon of the run on SVC-COMQUEUE-013 holds 385 triples in place of 358, and the run's content holds 97 triples in place of 44, with the 26 tests of `ComQueueVerification::comQueueUnitTests` and their names.
- No IRI is minted or changed, and no triple of a version holon, a source holon, the model holon's description, or its portals changes. No existing term's range changes.
- The increment is not additive (decision 0020): a shipped shape of an intent changes its path, another is removed, and the text of two shipped queries changes, and the working holon of a run over a test inventory no longer holds any of the inventory's `tst:taggedWith` triples, whichever requirement the run focuses on, nor does its content.

Changes from 0.11.0:

- The configuration format adds the `[intent.<name>]` tables and their `closed` key (Configuration). A file without them is read as before.
- The model holon's boundary adds one `cga:PortalTemplate` per intent the model offers and per recorded ref, and one per intent and per source holon the intent names, minted under `{model holon IRI}/template/` (IRI minting, Holons). A template of a closed input carries `cga:isTraversable false`.
- A capability's `cga:producesOutput` is the IRI of a shape graph Weft ships, under the draft base `https://example.org/weft/intent/`, and its `cga:requiresInput` values are the source holons written by an adapter the intent reads. `models/fprime-comccsds/weft.toml` offers the verification task intent, so the F Prime model holon's interior adds its capability.
- The package mints agent IRIs under `{project base}agent/` for the provenance of an intent run (Intents).
- No IRI or triple of a version holon, a source holon, the model holon's portals, or the model holon's description of its refs and sources changes, and no existing term's range changes. The increment is additive for the triples the package's commands emit, none of which emitted a capability before.
- The Python API `weft.holons.Intent` is removed. `build_holons` takes intent definitions (`weft.intent.IntentDefinition`, by name) in place of `Intent` values and does not check them again (Intents). A caller that passed its own `Intent` values gets capabilities whose `cga:producesOutput` is Weft's shape graph in place of the caller's IRI, and whose `cga:requiresInput` values are every source holon of the intent's adapters in place of the names the caller gave.

Changes from 0.10.0 (decision 0018, proposed):

- A `validatedBy` key of `TraceLinks` metadata on a `VerificationCaseUsage` or a `VerificationCaseDefinition` is emitted as `oslc_qm:usesTestScript` (`http://open-services.net/ns/qm#usesTestScript`) in place of `oslc_rm:validatedBy` (Trace links). On every other element the key is emitted as before. No model in this repository held such a key before this version. For a user model that holds one, the increment is not additive: each such key loses its `oslc_rm:validatedBy` triple and gains an `oslc_qm:usesTestScript` triple, a data migration (AGENTS.md rule 3).
- The report graph adds the object property `proj:caseSubject` and restates each `oslc_qm:usesTestScript` triple (Report graph). The stand-in pump model's report graph gains one `proj:caseSubject` triple and holds 82 triples in place of 81.
- The F Prime model adds `models/fprime-comccsds/comqueue-verification.sysml`, the verification case `ComQueueVerification::comQueueUnitTests` with `ComCcsds::comQueue` as its subject and one test key for each test of the inventory the ref pairs: 31 on `main` and 26 at the tags (decision 0018, choice 5). On `main`, its normative graph has 3,312 elements in place of 3,068 and 78,371 triples in place of 72,541, and its report graph holds 257 triples in place of 222. At `fprime-capture`, it has 3,282 elements, 77,646 triples, and a report graph of 252 triples, and at `fprime-base` 3,181 elements, 75,222 triples, and a report graph of 246 triples, in place of 2,967, 70,117, and 216. No element of the other files changes its IRI or its triples, and the projection graphs keep their 158 and 152 triples. The recorded tags `fprime-base` and `fprime-capture` move to commits that hold the case.
- The profile corpus's `VER-003` gains a `validatedBy` key, and its report graph holds 102 triples in place of 101.
- No IRI changes, and no existing term's range changes. The emission rule of `oslc_rm:validatedBy` changes, as the first item states.

Changes from 0.9.0:

- A `proj:Component` is recognized by `WeftProfile::Component` or a definition that specializes it. The projection no longer recognizes `StandInProfile::Component`, spike 1's stand-in, so a part usage that only the stand-in's Component metadata annotates is not a `proj:Component` and carries no `proj:shortName` from `components.rq`. The report graph types such a part usage no `proj:StereotypedPart` (`stereotyped-parts.rq`).
- The F Prime model imports `WeftProfile` in place of the stand-in profile ([zwelz3/weft#111](https://github.com/zwelz3/weft/issues/111)), and `models/fprime-comccsds/weft.toml` no longer configures the library package `StandInProfile`. Its metadata usages of `Component` and `Interface` take `WeftProfile`'s definitions as their `tk:metadataDefinition`, and the stand-in's elements under `https://example.org/weft/stand-in-profile/` give way to the profile's elements under `https://example.org/weft/profile/`, minted from the source name `weft/library/WeftProfile.sysml`. The toolkit's identifiers for the subsetting and reference subsetting inside each `bearer = information` value depend on the definition referenced, so 26 relationships the model owns take new IRIs under its own bases: 13 `ReferenceSubsetting` and 13 `Subsetting`, 4 under `https://example.org/weft/fprime-comccsds/`, 12 under `https://example.org/weft/fprime-svc/`, and 10 under `https://example.org/weft/fprime-svc-ccsds/`. The F Prime model's projection keeps its 13 components and its 158 triples, unchanged.
- The stand-in pump model (`src/weft/test/data/pump-system/`) imports `WeftProfile` in place of its copy of spike 2's stand-in profile, which is removed, and its `weft.toml` no longer configures the library package `StandInProfile`. Its metadata usages of `Component`, `Interface`, and `Process` and its `bearer` values take `WeftProfile`'s definitions, and the stand-in's elements under `https://example.org/stand-in-profile/` give way to the profile's elements under `https://example.org/weft/profile/`. The model has 766 elements in place of 663 and derives to 17,978 triples in place of 15,649. For the same reason, 14 relationships under `https://example.org/pump-library/` take new IRIs: 7 `ReferenceSubsetting` and 7 `Subsetting`. Its projection keeps its seven components and its 53 triples, unchanged.
- The recorded tags `fprime-base` and `fprime-capture` move to commits that hold the migrated model, so their version holons hold the profile's elements. Each tag's commit holds a `weft.toml` that names the two source holons paired with that tag, so each tag's context records `mdl:configurationCommit` with the tag's commit in place of `mdl:configuredFromWorkingTree`. The six source holons keep their names and their pairing.

Changes from 0.8.0:

- Each ref is derived with the configuration at its commit, or with the working tree's when the commit holds none (decision 0010, References to versions). A ref whose commit configures another project base, library package base, or key-kind base mints its elements, its projection, its report graph, and its sources' records under those bases. A ref's normative graph, projection, and report graph do not change when its commit's configuration equals the working tree's.
- A version holon whose configuration selects project policy shapes registers a second boundary graph, `{version holon IRI}/boundary/policy`, which holds them.
- A version holon's context adds `mdl:configurationCommit` or `mdl:configuredFromWorkingTree`, and `mdl:weftVersion` and `mdl:profileVersion`.
- Source holons are named by `[source.<name>]` tables instead of by the caller (decision 0010, References to other sources). The model holon's interior adds `mdl:adapter`, `mdl:sourcePath`, and `mdl:sourceCommit` for each source holon. The source holon IRI pattern, `{project base}holon/source/{name}`, does not change, and `models/fprime-comccsds/weft.toml` keeps the six names the F Prime tests gave.
- The configuration format adds the `shapes` key of the `[project]` table and the `[source.<name>]` tables. A file without them is read as before.
- A project whose commits configure other project, library package, or key-kind bases than its working tree gets those bases at those refs. Version 0.8.0 derived every ref with the working tree's bases, so the IRIs of such a ref's elements, its projection, its report graph, and its sources' records change. For a ref whose commit holds no `weft.toml`, or one with the working tree's bases and key kinds, no IRI or triple of the normative graph, the projection, the report graph, or an adapter's graph changes.
- The F Prime source holons' graphs, read from git, equal the graphs the adapters read from the files of the working tree.

Changes from 0.7.0:

- Each version holon registers a second projection graph, the report graph, at `{version holon IRI}/projection/report` (IRI minting, Holons; decision 0016).
- The report graph emits the new classes `proj:ThreadRequirement`, `proj:StereotypedPart`, `proj:Derivation`, and `proj:TraceDependency`; the new object properties `proj:verificationMethod`, `proj:subrequirementOf`, `proj:frames`, `proj:verifies`, `proj:caseDefinition`, `proj:originalRequirement`, `proj:derivedRequirement`, `proj:traceClient`, and `proj:traceSupplier`; the new datatype properties `proj:qualifiedName`, `proj:declaredName`, and `proj:text`; and `proj:shortName` and the four trace link properties, whose definitions do not change (Report graph).
- The projection vocabulary declares the class `proj:VerificationMethod` and its individuals `proj:inspect`, `proj:analyze`, `proj:demo`, and `proj:test`.
- No IRI or triple of the normative graph, the projection graph `{version holon IRI}/projection`, or an adapter's graph changes, and no existing term's range changes. The increment is additive.

Changes from 0.6.0:

- The package builds holons (R6.1 to R6.3, R6.6). It mints the project node, the model holon, one version holon per recorded ref, one source holon per source graph, their layer graphs, one policy boundary graph shared by the version holons, the model holon's portals, and one capability per intent, all under the project's base (IRI minting).
- The model holon's interior and each version holon's context are emitted in the draft namespace `https://example.org/weft/model-vocab#`, with holonic's `cga:providesCapability`, `cga:Capability`, `cga:producesOutput`, and `cga:requiresInput`.
- The configuration format adds the `repository` key of the `[project]` table and the `[branch.<name>]` and `[tag.<name>]` tables, whose keys are `current` and, for a tag, `commit`, and whose names are refs git creates. A file without them is read as before.
- The access declarations are written by `weft.holons.add_portal` and `weft.holons.add_template`; their rules do not change.
- No IRI or triple of the normative graph, the projection, or an adapter's graph changes.

Changes from 0.5.0:

- The dictionary adapter emits the graph of its source holon in the draft namespace `https://example.org/weft/dictionary-vocab#`, and the test inventory and test result adapters emit theirs in `https://example.org/weft/test-vocab#` (R5.1 to R5.3).
- An adapter mints each record it reads as the target of the trace key that names it, so the IRI minting rule for the target of a trace key also governs the dictionary entries, tests, and commits of the adapters' graphs.
- `models/fprime-comccsds/weft.toml` configures the key kinds `command`, `event`, `telemetry`, `test`, and `commit`. The configuration format does not change.
- The profile corpus's `implementedBy` key holds the full hash `commit:fee09d3824ce3b779af326e49a16b442bea487ba` in place of `commit:fee09d3`, so the corpus's `oslc_rm:implementedBy` target changes to the IRI of the full hash.

Changes from 0.4.0:

- The package derives the projection (R3.1). Its terms move from spike 1's namespace `https://weft.ghostsystems.ai/thread/0.1.0/` to the draft namespace `https://example.org/weft/projection-vocab#`.
- A verification case of a `proj:verifiedBy` link is typed `proj:VerificationCase` and carries its declared short name as `proj:shortName` (R3.3). Spike 1 declared the class and typed no node with it.
- A `proj:SatisfyClaim` is minted as `{project base}satisfy/{requirement IRI}/{satisfying element IRI}` from its two ends (decision 0008, maintainer 2026-12-06), and two `satisfy` usages with the same ends are one claim. Spike 1 used the IRI of the `satisfy` usage, which the toolkit's positional identifier changes when a member is inserted above it.
- A concern usage with a declared short name is a `proj:Requirement` (decision 0008, maintainer 2026-12-06). Spike 1 typed only requirement usages.
- The subject of `proj:verifiedBy` is a requirement or concern usage with a declared short name. Spike 1 linked any verified element with a declared short name.
- `proj:verifiedBy` links a requirement to a verification case definition whose objective verifies it, as well as to a verification case usage. Spike 1 linked only usages.
- A `proj:Component` is recognized by the qualified name of the Component metadata definition, `WeftProfile::Component` or `StandInProfile::Component`, or by a definition that specializes one (maintainer, 2026-12-06). Spike 1 matched any metadata definition whose declared name is `Component`.
- A `proj:Component` is a short-named part usage that the Component metadata annotates directly, as well as one whose type it annotates. Spike 1 read only the type.
- A negated `satisfy` usage is not a `proj:SatisfyClaim`. Spike 1 projected every `satisfy` usage.
- `proj:satisfiedBy` declares no range, where spike 1's table gave `proj:Component`.
- `proj:verdict` comes from the bindings' `Session.satisfaction_claims()` and is attached through the claim that the usage's `@id` constructs. The patch that adds the call changes no JSON the toolkit emits, so the normative graph is unchanged.

Changes from 0.3.0:

- The configuration format adds the `[key-kind.<kind>]` table.
- The derivation emits a trace link triple for each key of `WeftProfile::TraceLinks` metadata, under the OSLC requirements management properties and the draft `https://example.org/weft/profile-vocab#decidedBy`.
- A trace feature that a metadata usage gives no value takes its keys from the most specific definition that gives it one, where a definition replaces the value of every definition it specializes. Two definitions that give one feature different keys fail the derivation when neither specializes the other or the two specialize each other through a cycle.
- An element owned by a library package is minted under the package's base instead of the project's (decision 0014). The elements of the stand-in model's `PumpLibrary` and `StandInProfile` and of the F Prime model's `FprimeDictionary`, `Fw`, `Svc`, and `Svc::Ccsds` move to their packages' bases. So do the root namespaces of the profile's source, `pump-library.sysml`, the stand-in `profile.sysml`, and `fprime-dictionary.sysml`, with the memberships that hold their packages.
- A project that imports the profile contains the profile's elements, minted under the profile's base from the fixed source name `weft/library/WeftProfile.sysml`.

Changes from 0.2.0:

- An annotating element written in the body of a dependency is derived, in a `.sysml` file and in a `.kerml` file. At 0.2.0 the toolkit parsed the body and dropped it, so metadata, a comment, documentation, or a textual representation written there was absent from the graph without a finding ([zwelz3/weft#72](https://github.com/zwelz3/weft/issues/72)). The patch `toolkit/patches/0002-fix-syntax-keep-dependency-body-annotations.patch` keeps the body: each annotating element is owned by the dependency through an `OwningMembership` and annotates it, and `dependency a to b { @M; }` derives the same triples, IRIs included, as `#M dependency a to b;`. #72's reproduction derives 22 elements and 420 triples, where it derived 14 elements and 275 triples at 0.2.0.
- An annotating element in a dependency's body derives a `tk:owningNamespace` triple, and its `OwningMembership` a `tk:membershipOwningNamespace` triple, whose object is the `sysml:Dependency`, although a `Dependency` is not a `Namespace`. Prefix metadata on a dependency (`#M dependency a to b;`) derived the same two triples at 0.2.0 and still does: the shape is inherited from the toolkit's prefix-metadata lowering, which the patch applies to the body.
- In a `.kerml` file, `@M;` in a dependency's body derives a `sysml:MetadataUsage`, the metaclass the toolkit gives `#M` prefix metadata in KerML, and `metadata m : M;` derives a `sysml:MetadataFeature`. The first is a toolkit defect in the prefix form that the patch does not fix. Both are owned through an `OwningMembership` and annotate the dependency.
- No IRI minted at 0.2.0 changes, and a model that writes no annotating element in a dependency body derives the same graph. None of this repository's models writes a dependency body.
- A reference inside a dependency's body is resolved, so a body that names an element that does not exist (`dependency a to b { @Missing; }`) makes `weft.toolkit.full_json` refuse the sources, where 0.2.0 derived the model without the body.

Changes from 0.1.0, spike 1's draft:

- Properties moved from `https://weft.ghostsystems.ai/spike1/toolkit-vocab#` to the draft namespace `https://example.org/weft/toolkit-vocab#`.
- A project's elements are minted under the base its `weft.toml` names, in place of a base from `spike/namespace.toml`.
- A standard-library element's IRI changed from `https://weft.ghostsystems.ai/spike1/library-element/{id}` to `urn:uuid:{id}`.
- Source names are project-relative, so every element IRI minted from `elementId` changed.
- Short-name escaping now escapes `.` and `~`, which spike 1 left unescaped.
- A range is looked up only per metaclass, and a missing range fails the derivation instead of being written to a gap file.
- The library package export exports one package under that package's base. An exported property's IRI is `property/{owner}/{name}`, in place of spike 1's `property/{owner}_{name}`, and class names are escaped.
