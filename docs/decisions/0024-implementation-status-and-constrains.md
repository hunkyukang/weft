# 0024. The profile states a requirement's implementation status and the usages it constrains

- Status: proposed 2026-12-15, with every numbered choice under Decisions for the maintainer at its default (for [zwelz3/weft#163](https://github.com/zwelz3/weft/issues/163))
- Date: 2026-12-15
- Precedent: the maintainer's choices of 2026-12-14 on #163, which move the implementation status of a requirement and "requirement constrains a component" into the profile, and defer or keep per project the other eight concepts the issue lists
- Extends: [0016](0016-report-projection-graph.md), by three terms of the report graph and two gap kinds of the report; the decision text of 0016 does not change

## Context

The model of Weft (zwelz3/weft#165) and the model of holonic (zwelz3/holonic#161) each declare a package `SpecificationConcepts` for what a specl specification states and the profile does not. Each declares an enumeration `ImplementationKind` and a metadata definition `SpecItem` whose `implementation` feature takes one of its literals and whose `constrains` feature holds the names of components as strings. The model of Weft at `7122c00` declares four literals, `'not-started'`, `'in-progress'`, `implemented`, and `verified`, the four values specl accepts, and its 52 requirements use all four. The model of holonic at `origin/main` declares two, `verified` and `'in-progress'`, and its 94 requirements use both (85 and 9).

Neither model can state in Weft's terms that a requirement concerns a component without claiming that the component satisfies it. Each therefore turns `constrains:` into a `satisfy` claim for a requirement whose status is `implemented` or `verified`, and into an `allocate` for any other. Weft's report counts no allocation, so it lists a requirement that is not built under "Requirements with no satisfying element", beside a requirement that is built and has no claim, and it lists a component that only unbuilt requirements concern under "Components no requirement concerns". The `constrains` strings reach the normative graph as literals, which AGENTS.md rule 5 forbids for a link.

Four facts about sysml-toolkit at the commit decision 0002 pins bear on the textual form.

- A metadata definition that restricts `annotatedElement` to a metaclass is enforced (`validateMetadataFeatureAnnotatedElement`). `SysML::RequirementUsage` admits a concern usage, which specializes it, and refuses a requirement definition.
- A metadata value is not checked against the feature's type. `status = "implemented"` and `constrains = "pump"` pass the check.
- A metadata value that references a feature a definition owns, such as `Skid::chassis`, is refused (`validateMetadataFeatureBody`, and `validateConnectorTypeFeaturing` for a single value). A package-level usage and a feature chain that starts at one, such as `pump2.outlet`, pass.
- The `targetFeature` of a feature chain such as `pump2.outlet` is the feature the chain ends at as its type declares it, `Plant::Pump::outlet`. In a chain of three or more steps, such as `distribution.dataset.scope`, the `targetFeature` is an anonymous feature that chains the steps after the first, and its `featureTarget` is the feature the chain ends at. A `satisfy ... by pump2.outlet` gives the same element as its `satisfyingFeature`.

## Decision

The profile library package `WeftProfile` defines an enumeration of implementation statuses and a metadata definition that a requirement carries.

```sysml
enum def ImplementationKind {
    enum 'not-started';
    enum 'in-progress';
    enum implemented;
    enum verified;
}

metadata def Implementation {
    :> annotatedElement : SysML::RequirementUsage;
    attribute status : ImplementationKind[0..1];
    ref constrains : SysML::Usage[0..*];
}
```

```sysml
requirement <'SYS-003'> transferRate {
    @Implementation {
        status = ImplementationKind::'in-progress';
        constrains = (pump1, pump2.outlet);
    }
}
```

`constrains` states that the requirement constrains each usage it references. It states no satisfy claim, and the derivation generates none from it. A `satisfy` claim stays a claim the model's author writes.

### Terms of the report graph

The report graph (decision 0016) gains the terms below, derived from the normative graph by `src/weft/construct/report/implementation.rq`. The query reads a metadata usage whose definition is `WeftProfile::Implementation` or specializes it, and reads each value from the usage's own `status` and `constrains` features, as a single value or a list.

| Term | Kind | Domain | Range | Derived from |
|---|---|---|---|---|
| `proj:implementationStatus` | Object property | None declared | `proj:ImplementationStatus` | Each `status` value that references a literal of `WeftProfile::ImplementationKind` |
| `proj:ImplementationStatus` | Class | | | `owl:oneOf` `proj:notStarted`, `proj:inProgress`, `proj:implemented`, `proj:verified`, one individual per literal |
| `proj:constrains` | Object property | None declared | None declared | Each `constrains` value: the referent of a feature reference, or the `featureTarget` of a feature chain's `targetFeature` |

`proj:` is `https://example.org/weft/projection-vocab#`. No domain is declared, because the requirement need not have a declared short name. `proj:constrains` declares no range, because SysML lets a requirement constrain a usage of any kind and the model of holonic constrains a port usage. `labels.rq` labels each usage `proj:constrains` names. Both properties are object properties, and neither is emitted with a literal (AGENTS.md rule 5).

### The report

The traceability matrix gains a Status column and a Constrains column, and the Components table a Constrained by column, which lists the requirements that constrain each component. The Markdown rendering leaves a column out when no row of the ref has a value in it, and the JSON output leaves a requirement's `status` and `constrains` and a component's `constrained_by` out when they hold no value. A usage that a requirement constrains has a row in the Components table, as a satisfying element has one.

A requirement is built when its statuses include `implemented` or `verified`, and not built when it has a status and none of its statuses is one of those two. The gap analysis then tells three cases apart:

| Kind | Entries |
|---|---|
| `not-built` ("Requirements not built, by constrained usage") | Each requirement that is not built, once for each usage it constrains (`SYS-003 constrains PlantRequirements::pump1`), or once alone when it constrains none; the count is the number of entries |
| `unsatisfied` | As before, except a requirement that is not built |
| `built-untested` | Each requirement that is built and has no test in its Tests column |

A stereotyped component that a requirement constrains is not listed under `unconcerned-component`. For a ref paired with an issue snapshot, an entry of either new kind counts as a gap for `closed-issues`, as an entry of the seven kinds of every ref does. The two new kinds are listed after the seven kinds of every ref, and only for a ref whose model states a status or a constrained usage of some requirement. A requirement with neither a status nor a constrained usage is reported as before, so the report of a model that does not use the metadata, and that declares no member named `ImplementationKind` or `Implementation` (The names of the terms), is the same, in Markdown and in JSON.

This narrows R8.2 of [docs/SPEC.md](../SPEC.md), whose gap analysis lists the requirements with no satisfying element. A requirement that is not built and has no satisfy claim is listed under `not-built` and not under `unsatisfied`. R8.2's text does not change; R4.8 states the narrowing (Decisions for the maintainer, item 13).

### The names of the terms

The profile's new names, `ImplementationKind` and `Implementation`, reach every package that imports `WeftProfile::*`. A model that declares its own member of either name, and imports both the package that declares it and `WeftProfile::*` by wildcard, no longer resolves: at sysml-toolkit's pinned commit, each unqualified use of the name fails the check with `ambiguous reference ... resolves to multiple memberships`, and `weft check` and `weft report` fail with it. The model resolves again once it removes its own declaration and uses the profile's, or qualifies each use with its own package's name. `src/weft/test/test_implementation.py` asserts both outcomes.

The model of Weft and the model of holonic each declare `ImplementationKind` in `SpecificationConcepts`, which their requirement packages import by wildcard beside `WeftProfile::*`. The merge order is therefore: zwelz3/weft#165, which adds the model of Weft, merges first; the pull request of this record then carries that model's adoption, which deletes its `ImplementationKind` and writes `@Implementation`; the model of holonic adopts in a pull request on zwelz3/holonic, made when holonic moves to a Weft release that holds this record.

### The shape

`wsh:ImplementationValueShape`, at Violation severity, targets each `Implementation` metadata usage. It reports a `status` value that is not a reference to an `ImplementationKind` literal, such as `implemented + 1`, more than one `status` value across the `Implementation` usages of one requirement, on each of those usages that gives a `status` value, a `constrains` value that is neither a feature reference nor a feature chain, a `constrains` value whose element is not a usage the derived graph holds, such as `Base::things`, and a `constrains` value that names an enumeration literal. `null` and `()` give no value. The shape requires neither feature, so a requirement with no `Implementation` metadata, and one whose metadata gives only one of the two features, conforms. Every value it accepts is written in textual notation (AGENTS.md rule 7).

`wsh:ImplementationDefinitionValueShape`, at Warning severity, targets each metadata definition that specializes `Implementation` and reports one that binds a `status` or `constrains` value, which the report graph does not read (item 10).

### The graph contract

The contract adds the three terms above and the four individuals, and the profile's two new definitions and their features join the profile's elements in the normative graph of every project that derives with the profile. The increment is not additive under decision 0020, for the reason Decisions for the maintainer, item 11, states, and the contract's version moves from 0.14.0 to 0.15.0. The two new names can also stop a model from resolving (The names of the terms).

## Decisions for the maintainer

Each item is the default this record takes.

1. The status values. Default: the four values the model of Weft and specl use, spelled as specl spells them: `'not-started'`, `'in-progress'`, `implemented`, `verified`. The model of holonic's `verified` and `'in-progress'` are two of them with the same spelling, so both models keep every value as written. Alternative: names without quotes (`notStarted`, `inProgress`), the form SysML's own enumerations take, under which every value of both models is respelled.
2. Which statuses count as built. Default: `implemented` and `verified`. Alternative: `in-progress` also counts as built, under which a requirement under construction with no claim is listed as unsatisfied.
3. One metadata definition for both terms. Default: `Implementation`, with `status` and `constrains`, applied to the requirement, as both models write the two annotations in one metadata usage. Alternative: a dependency kind of its own (`#constrains dependency transferRate to pump1;`), as `#trace` is, which is one element for each pair and keeps the status apart from the usages.
4. What `constrains` references. Default: any usage (`SysML::Usage`), and the report graph declares no range. Alternative: a usage that `Component` annotates, which the model of holonic's port usage `distribution.abstractStore.store` would not meet.
5. What carries the metadata. Default: a requirement usage or a concern usage. Alternative: requirement and concern definitions as well, which the report has no row for.
6. Where the terms are emitted. Default: in the report graph, derived by a CONSTRUCT query from the normative graph, which already carries each value as toolkit-vocabulary triples (decision 0016). Alternative: properties of the profile's vocabulary in the normative graph, emitted by `weft.normative` as the trace properties are.
7. `constrains` and `satisfy`. Default: `constrains` generates no claim, and a requirement that is not built keeps any claim its author writes. Alternative: a gap kind for a requirement that is not built and has a satisfy claim, which this record does not add.
8. The gap kinds. Default: `not-built` with one entry per constrained usage, `unsatisfied` without the requirements that are not built, `built-untested`, and `unconcerned-component` without the components a requirement constrains, the two new kinds listed only for a ref whose model uses the metadata. Alternative: a requirement that is not built also leaves `unverified` and `untested`, which changes two more kinds for every model that states a status.
9. The shape's severity. Default: Violation, because the report drops a malformed value without a finding. Alternative: Warning.
10. Values bound in a definition. Default: the query and `wsh:ImplementationValueShape` read the values the metadata usage gives, and not a value that a specialization of `Implementation` binds, and `wsh:ImplementationDefinitionValueShape` warns of a specialization that binds one. Alternative: the rule decision 0013 states for `TraceLinks` and `wsh:ComponentBearerShape` reads for `bearer`, under which the most specific definition that binds a value gives it.
11. The kind of contract increment. Default: not additive, 0.15.0. No IRI pattern, triple pattern, or existing term changes, and every new triple about a model's own elements uses a new term. The profile's package node, which every normative graph derived with the profile holds, gains ten triples under existing terms (`tk:member`, `tk:membership`, `tk:ownedElement`, `tk:ownedMember`, `tk:ownedMembership`), and its `ownedRelationship` list gains two cells, so the former last cell's `rdf:rest` no longer is `rdf:nil`. Decision 0020's definition of additive requires each new triple to use a new term or to have a new node as its subject, which those triples do not. Alternative: 0.14.1, reading a change to the profile's own elements as outside that definition.
12. The names of the terms. Default: `ImplementationKind` and `Implementation`, the names both known models give the concept, which a model that declares either name itself must remove or qualify (The names of the terms). Alternative: names that cannot collide with a model's own, which leaves two spellings of one concept.
13. R8.2. Default: R8.2's text stays, and R4.8 states that it narrows R8.2, so that a requirement that is not built and has no satisfying element is listed under `not-built` and not under `unsatisfied`. Alternative: amend R8.2's own text.
14. The count of `not-built`. Default: the heading "Requirements not built, by constrained usage" states that the count is of entries, one for each constrained usage. Alternative: count the requirements, which leaves the count different from the number of entries the row lists.
15. What the shape checks of a `constrains` value. Default: that its element is a usage the derived graph holds and not an enumeration literal, so a usage of the standard library, which the derived graph does not hold, is reported. Alternative: only the form of the value, which leaves `constrains = Base::things` and `constrains = ImplementationKind::implemented` unreported.

## Consequences

A project states the implementation status of each requirement and the usages it constrains in its model, and Weft's report tells a requirement that is not built from one that is built with no satisfying element and from one that is built with no traced test. The model of Weft and the model of holonic each delete `ImplementationKind` and the `implementation` and `constrains` features of `SpecItem` from `SpecificationConcepts`, write `@Implementation` in each requirement, and can drop their allocations, which stood for what `constrains` now states.

The profile corpus (`models/profile-corpus/requirements.sysml`) uses every status, a constrained usage, and a constrained feature chain, and `src/weft/test/test_implementation.py` asserts it (AGENTS.md rule 8).

A model that does not use the metadata derives the same projection and report graph, and its report is unchanged in Markdown and in JSON, unless it declares a member named `ImplementationKind` or `Implementation` and imports `WeftProfile::*`, in which case it does not resolve until it removes or qualifies that declaration. Its normative graph gains the profile's new elements.

A feature chain names the feature at its end as the chain's last type declares it, so `pump2.outlet` and `pump1.outlet` constrain one element, `Plant::Pump::outlet`, as two `satisfy` claims through them name one satisfying element.

A requirement linked only by `Implementation` metadata is not brought under `wsh:LinkedRequirementShortNameShape`, whose links decisions 0008 and 0013 list.

## Alternatives considered

The two terms as features of `TraceLinks`. Rejected because a `TraceLinks` feature holds keys that resolve to IRIs outside the model, and a status and a constrained usage are in the model.

`constrains` as strings resolved through a key kind, as the two models write it. Rejected because the components are elements of the model, and a reference lets the toolkit's check refuse a name that resolves to nothing.
