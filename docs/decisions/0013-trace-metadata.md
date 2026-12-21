# 0013. A trace kind for dependencies, and trace keys resolved through key kinds

- Status: accepted (2026-12-04)
- Date: 2026-12-04, amended 2026-12-21 for [zwelz3/weft#224](https://github.com/zwelz3/weft/issues/224) on the maintainer's ruling
- Amended by: [0018](0018-verification-case-subject-and-tests.md), proposed, which on its acceptance emits a `validatedBy` key on a verification case as `oslc_qm:usesTestScript`; [0022](0022-test-results-and-test-identifiers.md), proposed, which on its acceptance lets a key kind state that its identifiers are pytest node IDs, each resolved as the identifier pytest's JUnit XML report gives the test

## Context

SysML v2 has no trace keyword. A trace link is a plain `dependency`, which states only that two elements are related. Whether the adopter treats trace and refine as distinct was the open question in [zwelz3/weft#17](https://github.com/zwelz3/weft/issues/17). The maintainer decided on 2026-12-04 that the profile defines a trace kind, so a query can tell a trace link from other dependencies.

The profile brief ([docs/plans/profile-brief.md](../plans/profile-brief.md)) defines one metadata definition for links to things outside the model, with one feature per OSLC link property. Each feature holds an external key (an issue key, a commit hash, a test identifier), and the derivation resolves each key to an IRI through a per-project configuration that maps a key kind to a base IRI. The maintainer decided on 2026-12-04 that the configuration is a table in `weft.toml`, and that decision records are referenced by IRI. Whether the model text holds the full IRI or a key that resolves to one was left open.

The standard library's `ModelingMetadata::Rationale` carries a reason as text and an optional `explanation` that references a model element. A decision record is a file in the repository, not a model element, so `explanation` cannot reference one.

Three facts about sysml-toolkit at the commit decision 0002 pins bear on the textual forms. A metadata definition that restricts `annotatedElement` to metaclasses is enforced (`validateMetadataFeatureAnnotatedElement`), so the toolkit rejects a stereotype applied to the wrong element kind (AGENTS.md rule 6). A metadata body feature whose name is not a feature of its metadata definition is rejected (`validateMetadataFeatureBody`). The toolkit builds a parenthesized list of three or more items as one `,` expression with a parameter membership per item, where KerML specifies a right-nested chain of two-operand `,` expressions, and the derived `argument` of that expression holds only the first two items.

## Decision

The profile library package, `WeftProfile`, defines the trace kind and the trace metadata.

```sysml
metadata def <trace> Trace {
    :>> annotatedElement : SysML::Dependency;
}

metadata def TraceLinks {
    attribute trackedBy : String[0..*];
    attribute implementedBy : String[0..*];
    attribute validatedBy : String[0..*];
    attribute decidedBy : String[0..*];
}
```

`Trace` follows the form of the standard library's `Refinement`, so a trace link is written `#trace dependency a to b;`. The derivation emits no triple for it beyond the normative graph's; the projection reads the kind ([zwelz3/weft#94](https://github.com/zwelz3/weft/issues/94)).

`TraceLinks` is applied to the element a link concerns, and a metadata definition that specializes it is read as `TraceLinks`. Each value is a key of the form `kind:identifier`, split at the first colon. The derivation resolves a key to the IRI `{base}{identifier}`, where `{base}` is the base the project's `weft.toml` configures for the kind and the identifier is escaped as a name is (`weft.normative.escape_name`). It emits one triple from each annotated element to that IRI, under the property of the feature.

A metadata usage takes each trace feature's value from the usage when the usage gives it one. Otherwise the value is the one given by the most specific definition that gives one, among the specializations of `TraceLinks` that the usage's metadata definition is or specializes. A definition that specializes another through `Subclassification`, directly or transitively, replaces the other's value. When two definitions neither of which specializes the other give one feature different keys and no more specific definition gives it a value, the derivation fails with an error that names the usage, the feature, and both definitions. When the two give the same keys, the derivation emits them. When the two specialize each other through a cycle, which the toolkit's check reports as circular, neither value replaces the other, and the derivation fails in the same way when they differ. The maintainer accepted this rule on 2026-12-05.

| Feature | Property | Holds |
|---|---|---|
| `trackedBy` | `oslc_rm:trackedBy` | Keys of issues or change requests |
| `implementedBy` | `oslc_rm:implementedBy` | Keys of the changes that implement the element, such as commits |
| `validatedBy` | `oslc_rm:validatedBy` | Keys of tests |
| `decidedBy` | `https://example.org/weft/profile-vocab#decidedBy` (draft) | Keys of decision records |

`oslc_rm:` is `http://open-services.net/ns/rm#`. OSLC defines no property for a decision record, so `decidedBy` is a draft term of Weft's own vocabulary, under the namespace `weft.vocabulary` defines (R3.2). Every value is emitted as an object property and never as a literal (AGENTS.md rule 5).

A project configures each key kind it uses.

```toml
[key-kind.issue]
base = "https://gitlab.example.org/pump/-/issues/"

[key-kind.decision]
base = "https://example.org/pump-system/decision/"
```

A kind matches `[A-Za-z][A-Za-z0-9_-]*`. A key whose kind has no configured base fails the derivation, and the error names the setting (`key-kind."issue".base`). A key without a kind or an identifier fails the derivation, as does a `TraceLinks` value that is not a string or a list of strings.

The derivation reads the operands of a list from its parameter memberships rather than from `argument`, and reads an operand that is itself a list the same way, so a list of any length resolves completely in the toolkit's flat form and in KerML's nested form.

The profile ships inside the `weft` package (`src/weft/library/WeftProfile.sysml`), because a wheel carries only the package directory and AGENTS.md rule 9 requires the profile to resolve from the installed package. Its base is configured in the file shipped beside it (`src/weft/library/weft.toml`), as decision 0009 requires of a library package. A project that imports the profile passes `weft.profile.source()` to `weft.toolkit.full_json`, which gives the profile the fixed source name `weft/library/WeftProfile.sysml`, so its element identifiers do not depend on where a project or the package is installed.

## Consequences

A requirement that a `#trace` dependency or `TraceLinks` metadata links to is a requirement the thread links to, so `wsh:LinkedRequirementShortNameShape` requires it to have a declared short name, as decision 0008 requires of a requirement that a satisfy claim, a verification objective, a derivation connection, or a refinement dependency links to. A plain `dependency` and an `allocate` do not bring a requirement under that shape.

A query for trace links matches dependencies annotated with `Trace`, and a plain dependency keeps its meaning of "related". If the adopter later answers that trace and refine are not distinct, the kind is removed, which is a change to the profile and to any model that uses it.

A usage of a definition that specializes two unrelated definitions giving one feature different keys derives only when a more specific owner gives the feature a value: a definition that specializes both and gives the feature a value (`attribute trackedBy :>> A::trackedBy, B::trackedBy default = "issue:3";`), or a usage value. The toolkit reports `:>> trackedBy` in such a usage as an ambiguous reference, so the usage redefines one of the inherited features by its qualified name (`@C { :>> A::trackedBy = "issue:5"; }`).

The model text names no base. Moving an issue tracker changes one setting, not every key, and keys of every kind (issues, commits, tests, decision records) share one form.

An issue snapshot is read under the key kind its `[source.<name>]` table names with `kind`, `issue` by default, so the issues of two trackers are read under two kinds, and a key that is not a number, such as `ticket:PROJ-123`, names an issue whose state the snapshot gives (R5.4).

An identifier that contains characters outside `[A-Za-z0-9_-]` is percent-escaped, so a test identifier such as `pump/test_mass.py::test_dry_mass` becomes `pump%2Ftest_mass%2Epy%3A%3Atest_dry_mass`. The IRI identifies the test; it is not expected to dereference. Decision 0022 amends this for a key kind whose table states `identifier = "pytest-node-id"`: the same key then resolves to `pump%2Etest_mass%2Etest_dry_mass`, the identifier pytest's JUnit XML report gives the test, which is the IRI the test inventory and the test result adapters mint.

The normative graph still holds each key as the `tk:value` of a `LiteralString` element, because it mirrors the toolkit's JSON. The link from the annotated element to the key's IRI is the only triple the trace metadata adds, and no trace property is emitted with a literal.

The profile's elements are minted under the profile's base from identifiers rooted in the fixed source name, so each has one IRI in every project that imports it (decision [0014](0014-library-package-element-bases.md)).

## Alternatives considered

Full IRIs in the model text. Rejected because every key would repeat its tracker's base, and a change of host would change every key.

One base per feature, with the kind implied by the property. Rejected because a project whose issues are in two trackers could not express both.

`ModelingMetadata::Rationale` with `explanation` for decision records. Rejected because `explanation` references a model element and a decision record is a file.

A decision record referenced by its repository path. Rejected by the maintainer's choice of an IRI; a path also changes when the record's file is renamed.

The value of the definition the fewest specialization steps from the usage's metadata definition, counted breadth-first, with a failure only when two definitions at the same number of steps give different keys. Rejected because the number of steps follows the specializations a definition declares, not which definition is more specific. A definition that specializes a binding definition directly and a more specific binding definition through a longer chain took the value the more specific definition replaces. Of two unrelated definitions at different numbers of steps, the nearer one's value was taken without an error. `wsh:ComponentBearerShape` reads `bearer` by specialization, which a SPARQL property path expresses and a count of steps does not, so the count also made the shape and the derivation read different values.

The profile at the repository root, at `library/WeftProfile.sysml` as the profile brief first listed it. Rejected because the wheel would not carry it, so an installed Weft could not resolve the profile without a checkout.
