# Profile

Status: draft. Every IRI on this page is in Weft's draft namespace until [zwelz3/weft#15](https://github.com/zwelz3/weft/issues/15) chooses its domain (R3.2).

The profile is the SysML v2 library package `WeftProfile`, shipped in the `weft` package as `src/weft/library/WeftProfile.sysml`. It defines the stereotypes that mark an element as a kind the digital thread tracks, the trace kind for dependencies, the trace metadata that links an element to issues, changes, tests, and decision records, and the implementation metadata that states how far a requirement is built and which usages it constrains. `src/weft/shapes/weft-profile.ttl` holds the SHACL shapes for its rules. The corpus model in `models/profile-corpus/` uses every stereotype, every trace property, and every implementation status.

## Using the profile

A model imports the profile with `private import WeftProfile::*;`. A check passes the profile with the model's sources, and a derivation passes `weft.profile.source()` to `weft.toolkit.full_json` and reads `weft.profile.CONFIGURATION` with the project's `weft.toml`.

```python
from weft import profile
from weft.configuration import read_configuration
from weft.normative import derive
from weft.toolkit import full_json

elements = full_json(root, sources, library, [profile.source()])
graph = derive(elements, read_configuration(root / "weft.toml", profile.CONFIGURATION))
```

The profile's base is `https://example.org/weft/profile/` (draft), which `weft.vocabulary.PROFILE_BASE` defines and `src/weft/library/weft.toml` configures. The export of the profile's classes under that base is [zwelz3/weft#46](https://github.com/zwelz3/weft/issues/46), and the alignment of each class to BFO and CCO is [zwelz3/weft#60](https://github.com/zwelz3/weft/issues/60). The alignments below are the ones the stereotype decisions state; no alignment file is shipped yet.

## Stereotypes

### Component

| Item | Content |
|---|---|
| Applies to | `part def`, `part`; the definition restricts `annotatedElement` to `PartDefinition` and `PartUsage`, so the toolkit rejects it elsewhere |
| Instances of the exported class | Constituents of the system under design, physical or software |
| Alignment | A component role, a subclass of [BFO role](http://purl.obolibrary.org/obo/BFO_0000023) under the profile's namespace; each `bearer` value adds the axioms of decision 0005's table. With `material`, the element's class is a subclass of [CCO material artifact](https://www.commoncoreontologies.org/ont00000995) whose instances are bearers of the role. With `information`, it is a subclass of [CCO information content entity](https://www.commoncoreontologies.org/ont00000958) whose concretizations inhere in a bearer of the role |
| Metadata | `bearer : BearerKind[1..*]`, with the values `material` and `information` declared by the profile and any attribute usage of type `BearerKind` a project declares; at least one value is required at Violation severity |
| Declared short name | Required at Violation severity |
| Decision | [0005](decisions/0005-component-stereotype.md) |

```sysml
part def <'CMP-003'> PumpController {
    @Component { bearer = (material, information); }
}
```

Decision 0005 also requires each `bearer` value to have exactly one alignment axiom. That shape needs the alignment file and is part of zwelz3/weft#60.

### Interface

| Item | Content |
|---|---|
| Applies to | `interface def`, `port def`, `interface`, `port`; the definition restricts `annotatedElement` to those four metaclasses |
| Instances of the exported class | Without `individual`, interface specifications. With `individual`, the one realized connection or port the element names |
| Alignment | Without `individual`, [CCO prescriptive information content entity](https://www.commoncoreontologies.org/ont00000965). With `individual`, a realized interface, a subclass of [BFO material entity](http://purl.obolibrary.org/obo/BFO_0000040) under the profile's namespace. A usage without `individual` exports a restriction on its owner's class |
| Metadata | None |
| Declared short name | Required at Violation severity |
| Decision | [0006](decisions/0006-interface-stereotype.md) |

```sysml
interface def <'IF-002'> FluidLink {
    @Interface;
    end <'IF-003'> inlet : FluidPort { @Interface; }
    end outlet : FluidPort;
}
individual interface def <'IF-004'> CableC7 :> FluidLink { @Interface; }
```

### Process

| Item | Content |
|---|---|
| Applies to | `action def`; the definition restricts `annotatedElement` to `ActionDefinition` |
| Instances of the exported class | Performances of the action |
| Alignment | [BFO process](http://purl.obolibrary.org/obo/BFO_0000015) |
| Metadata | None |
| Declared short name | Required at Violation severity |
| Decision | [0007](decisions/0007-action-definition-stereotype.md) |

```sysml
#Process action def <'PRC-001'> TransferFluid;
```

### Requirement

The Requirement stereotype has no metadata definition; the metaclass is the stereotype (decision 0008).

| Item | Content |
|---|---|
| Applies to | `requirement def`, `requirement`, `concern def`, `concern`; not `satisfy` claims, and not viewpoints |
| Instances of the exported class | Requirement statements; a usage with a declared short name is one statement, exported as a named individual |
| Alignment | The profile's Requirement class, a subclass of [CCO prescriptive information content entity](https://www.commoncoreontologies.org/ont00000965) |
| Metadata | None required. `TraceLinks` and `VerificationCases::VerificationMethod` apply |
| Declared short name | Required at Violation severity on a requirement usage that a `satisfy` claim, a `verify` in a verification objective, a `#derivation` connection, a `#refinement` or `#trace` dependency, or trace metadata links to |
| Decision | [0008](decisions/0008-requirement-stereotype.md) |

### Material artifact

The profile brief lists Material artifact as a candidate stereotype for parts that are not components of the system under design, such as test equipment. It is not defined until its row is decided (R4.1).

## Trace kind

`Trace`, short name `trace`, applies to a dependency and marks it as a trace link (decision [0013](decisions/0013-trace-metadata.md)). The definition restricts `annotatedElement` to `Dependency`.

```sysml
#trace dependency cabling to transferRate;
```

`@Trace;` written in a dependency's body (`dependency cabling to transferRate { @Trace; }`) applies `Trace` as the prefix form does, and derives the same triples (`toolkit/patches/0002-fix-syntax-keep-dependency-body-annotations.patch`, graph contract 0.4.0).

## Trace properties

`TraceLinks` is applied to the element a link concerns. Each feature holds keys of the form `kind:identifier`. The derivation resolves each key through the project's `[key-kind.<kind>]` table to the IRI `{base}{escaped identifier}` and emits one triple from each annotated element to it (decision [0013](decisions/0013-trace-metadata.md), `docs/graph-contract.md`).

| Feature | Emitted property | Holds |
|---|---|---|
| `trackedBy` | `oslc_rm:trackedBy` | Keys of issues or change requests |
| `implementedBy` | `oslc_rm:implementedBy` | Keys of changes that implement the element, such as commits |
| `validatedBy` | `oslc_rm:validatedBy`, or `oslc_qm:usesTestScript` from a verification case usage or definition (decision [0018](decisions/0018-verification-case-subject-and-tests.md)) | Keys of tests |
| `decidedBy` | `https://example.org/weft/profile-vocab#decidedBy` (draft) | Keys of decision records |

```sysml
requirement <'SYS-001'> pumpMass : MassLimit {
    @TraceLinks {
        trackedBy = "issue:21";
        implementedBy = "commit:fee09d3824ce3b779af326e49a16b442bea487ba";
        validatedBy = ("test:pump/test_mass.py::test_dry_mass", "test:pump/test_mass.py::test_wet_mass");
        decidedBy = "decision:0008";
    }
}
```

A test key holds what a person copies from the test runner. For pytest that is the node ID, and the project's `[key-kind.test]` table states `identifier = "pytest-node-id"`, so the derivation resolves `test:pump/test_mass.py::test_dry_mass` to the IRI of `pump.test_mass.test_dry_mass`, the identifier under which the test inventory and a JUnit XML report hold the test (decision [0022](decisions/0022-test-results-and-test-identifiers.md)). A key names one test: a parametrized test is named with its parameters (`...::test_dry[kg]`), and a key that names a class or a parametrized function alone resolves to no test of the inventory. A GoogleTest key holds the identifier of GoogleTest's report (`Nominal.Send`) and needs no setting.

A verification case carries the tests that conduct it in the same feature. `oslc_qm:usesTestScript` links the case to each test, and the report graph's `proj:caseSubject` links the case to the feature its subject's value references, whether the value is a binding (`=`), an initial value (`:=`), or a default, so a component's existing tests are the tests of the cases whose subject it is. A test a case uses traces to no requirement.

```sysml
verification comQueueUnitTests {
    subject queue : ComQueue = ComCcsds::comQueue;
    @TraceLinks { validatedBy = ("test:Nominal.Send", "test:Nominal.Flush"); }
}
```

A specialization of `TraceLinks` cannot add a trace feature of its own ([zwelz3/weft#64](https://github.com/zwelz3/weft/issues/64)). A feature the profile does not define fails the derivation when a specialization gives it a value or a metadata usage owns it. A specialization's declaration of such a feature without a value emits nothing.

## Implementation status

`Implementation` is applied to a requirement or concern usage, and the toolkit's check rejects it elsewhere (decision [0024](decisions/0024-implementation-status-and-constrains.md)). `status` takes one literal of `ImplementationKind`: `'not-started'`, `'in-progress'`, `implemented`, or `verified`. `constrains` takes the usages the requirement constrains: package-level usages, and feature chains that start at one. A reference to a feature that a definition owns, such as `Skid::chassis`, is refused by the toolkit's check. Neither feature is required, and neither states a `satisfy` claim.

The names `ImplementationKind` and `Implementation` reach every package that imports `WeftProfile::*`. A model that declares its own member of either name, and imports both the package that declares it and `WeftProfile::*` by wildcard, fails the toolkit's check with `ambiguous reference` at each unqualified use of the name. The model removes its own declaration and uses the profile's, or qualifies each use, as in `Concepts::ImplementationKind::verified`.

```sysml
requirement <'SYS-003'> transferRate {
    @Implementation {
        status = ImplementationKind::'in-progress';
        constrains = (pump1, pump2.outlet);
    }
}
```

The derivation emits no profile property for the metadata. The report graph's query `src/weft/construct/report/implementation.rq` reads it into `proj:implementationStatus`, whose value is one of `proj:notStarted`, `proj:inProgress`, `proj:implemented`, and `proj:verified`, and into `proj:constrains`, whose value is the usage a reference names or the feature a chain ends at as its last type declares it (`Plant::Pump::outlet` for `pump2.outlet`), as `docs/graph-contract.md` lists them. The query reads the values the metadata usage gives and not a value a specialization of `Implementation` binds, and `wsh:ImplementationDefinitionValueShape` warns of a specialization that binds one. `weft report` lists the status and the constrained usages of each requirement, and the gap analysis lists a requirement whose status is `'not-started'` or `'in-progress'` under `Requirements not built, by constrained usage` in place of `Requirements with no satisfying element`, and a requirement whose status is `implemented` or `verified` with no traced test under `Built requirements with no traced test` ([Committing and reporting](guide/reporting.md)).

## Shapes

The shapes in `src/weft/shapes/weft-profile.ttl` validate the normative graph. They select their focus nodes with SPARQL targets, so a validator runs them with SHACL Advanced Features enabled (pyshacl's `advanced=True`). The shapes match a metadata definition that specializes `Component`, `Interface`, `Process`, `Trace`, or `TraceLinks` as the definition it specializes, and the derivation reads a specialization of `TraceLinks` as `TraceLinks`, together with the keys the specialization binds.

A metadata usage takes each feature's value from the usage when the usage binds one, and otherwise from the most specific definition that binds one. A value a definition binds replaces the values of every definition it specializes, directly or through other definitions, whatever the number of specialization steps between each of them and the usage's metadata definition. A usage that redefines a feature without a value (`:>> trackedBy;`) keeps its definitions' value. When two definitions neither of which specializes the other bind different keys to one trace feature and no more specific owner binds it, the derivation fails with an error that names the usage, the feature, and both definitions. When they bind the same keys, the derivation emits those keys. Two definitions that specialize each other through a cycle, which the toolkit's check reports as circular, are compared in the same way.

`wsh:ComponentBearerShape` reads `bearer` by the same rule on a model whose specializations form no cycle: from the usage when the usage binds it, and otherwise from each definition that binds it unless another definition that binds it specializes that definition and is the usage's metadata definition or a definition it specializes. When two definitions neither of which specializes the other remain, the shape checks the value of each and does not compare them. On a cycle of specializations, which the toolkit's check reports as circular, the shape finds no `bearer` value when a definition that binds it lies on the cycle, where the rule above takes that definition's value.

| Shape | Focus nodes | Requires | Severity | Source |
|---|---|---|---|---|
| `wsh:ComponentBearerShape` | `Component` metadata usages | A `bearer` value, given on the usage or else bound in the most specific specialization of `Component` it instantiates that binds one, that references a value typed by `BearerKind` or lists such references; `()` and `null` give no value, and a string, a reference to a value of another type, or any other expression fails | Violation | Decision 0005 |
| `wsh:StereotypedElementShortNameShape` | Elements carrying `Component`, `Interface`, or `Process` | A declared short name | Violation | Decisions 0005 to 0007, OQ2 |
| `wsh:LinkedRequirementShortNameShape` | Requirement and concern usages that a `satisfy` claim, a verification objective, a `#derivation` connection, a `#refinement` or `#trace` dependency, or `TraceLinks` links to; an `allocate` or a plain `dependency` does not | A declared short name | Violation | Decisions 0008 and 0013 |
| `wsh:ImplementationValueShape` | `Implementation` metadata usages, including those of a specialization | Each `status` value a reference to an `ImplementationKind` literal, and at most one across the `Implementation` usages of one requirement; each `constrains` value a feature reference or a feature chain whose element is a usage the derived graph holds and not an enumeration literal; `()` and `null` give no value, and neither feature is required. A usage of the standard library is not in the derived graph, so a `constrains` value that names one fails | Violation | Decision 0024 |
| `wsh:ImplementationDefinitionValueShape` | Metadata definitions that specialize `Implementation` | No `status` or `constrains` value bound in the definition, because the report does not read one | Warning | Decision 0024 |
| `wsh:RequirementDocumentationShape` | Requirement and concern usages with a declared short name | Documentation text | Warning | Decision 0008 |
| `wsh:RequirementShortNameShape` | Thread requirements | A declared short name | Warning | Maintainer, 2026-12-04; decision 0008 |
| `wsh:RequirementVerificationMethodShape` | Thread requirements | `VerificationCases::VerificationMethod` metadata on the requirement, on its definition, or on a verification case whose objective verifies it, on that objective, or on a usage of the case | Warning | [zwelz3/weft#49](https://github.com/zwelz3/weft/issues/49), profile brief |
| `wsh:RequirementVerificationCaseShape` | Thread requirements | A `verify` naming the requirement in the objective of a verification case | Warning | [zwelz3/weft#49](https://github.com/zwelz3/weft/issues/49), profile brief |

The three shapes on thread requirements select the same focus nodes: thread requirements (requirement and concern usages, except verification objectives, the requirements a `verify` creates, and requirements owned by another requirement or concern that have no declared short name of their own). Decision 0008 treats such a nested anonymous requirement as part of its owner's statement, so its owner's short name, method, and verification cover it. A nested requirement with its own short name is identified on its own and is a thread requirement (maintainer, 2026-12-04). The identity of a nested requirement that a definition declares and its usages inherit is open ([zwelz3/weft#65](https://github.com/zwelz3/weft/issues/65)).

Every property a Violation shape requires is written in textual notation, and `src/weft/test/test_profile.py` checks that each Violation shape has a focus node in the corpus model's derivation and that the corpus conforms (AGENTS.md rule 7, R4.5).
