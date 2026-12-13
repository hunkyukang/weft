# Model of Weft

A SysML v2 model of Weft, written for [zwelz3/weft#157](https://github.com/zwelz3/weft/issues/157). Every other model in this repository is a stand-in. This one models the project that reads it.

[docs/SPEC.md](../../docs/SPEC.md) stays the normative statement of Weft's requirements. The model restates each requirement, and `src/weft/test/test_weft_model.py` fails when the two differ.

| File | Content |
|---|---|
| `requirements.sysml` | `WeftRequirements`: one requirement usage for each of the 52 items R1.1 to R12.2 of `docs/SPEC.md`, in one package for each section. The item's identifier is the declared short name, and its text is the documentation, copied unchanged. Each requirement states its verification method and carries `TraceLinks` metadata: `validatedBy` with one `test:` key for each `verifiedBy:` annotation, `trackedBy` with the issues that the Build issues table of [zwelz3/weft#32](https://github.com/zwelz3/weft/issues/32) lists for the item, and `decidedBy` with the decision records the text cites |
| `architecture.sysml` | `WeftArchitecture`: a part definition for each component that a `constrains:` annotation names, the port and interface definitions of the boundaries between them, the items that cross those boundaries, and the action definition `DeriveThread`. `Weft`: one part usage of each definition and the interfaces that connect them |
| `satisfaction.sysml` | `WeftSatisfaction`: one `satisfy` claim from each requirement to each component its `constrains:` annotation names |
| `verification.sysml` | `WeftVerification`: 14 verification cases. The subject of each is one component, its objective verifies the requirements of that component that name a test, and its `TraceLinks` metadata names those tests (decision [0018](../../docs/decisions/0018-verification-case-subject-and-tests.md)) |
| `weft.toml` | The project's base, the repository, the key kinds for issues, commits, tests, and decision records, and the recorded branch `main` |

The project's base and the key kinds for tests and decision records are in Weft's draft namespace (R3.2). The issue and commit kinds resolve to this repository's issues and commits on GitHub.

## Requirements, claims, and cases follow the specification

`requirements.sysml`, `satisfaction.sysml`, and `verification.sysml` restate `docs/SPEC.md` and are edited with it. A change to an item's text, to a `constrains:` annotation, or to a `verifiedBy:` annotation is made in both places in one commit. The tests compare, for every item, the identifier, the text with the white space at its ends removed, the components that satisfy it, the tests it names, and the decision records it cites. They also compare the tests each verification case names with the tests of the requirements it verifies.

A `test:` key is the test's pytest node identifier as `docs/SPEC.md` writes it: the path of the test module from the repository root, `::`, and the test function, such as `test:src/weft/test/test_pins.py::test_toolkit_and_library_pins_agree`.

A requirement with no `verifiedBy:` annotation is verified by no case. `validate` reports each such requirement at Warning severity, and the gap analysis lists each as a requirement with no verification case and as a requirement with the method test and no traced test.

## Architecture

The component names are those of the `constrains:` annotations. The documentation of each part definition names the modules or files it stands for. A definition's short name is `Weft.` and its name, and a usage's short name is `weft.` and its name, as the F Prime model names its components.

| Component | Code |
|---|---|
| `Repository` | The repository's documents, decision records, and pins |
| `ToolkitBuild` | `scripts/build_toolkit.py` |
| `HandoffHook` | `.claude/hooks/handoff.py` |
| `IdentityPatches` | None; `toolkit/patches/` holds no identity change |
| `Profile` | `weft.profile`, `src/weft/library/WeftProfile.sysml`, `src/weft/shapes/weft-profile.ttl` |
| `Derivation` | `weft.normative`, `weft.toolkit`, `weft.metamodel`, `weft.configuration`, `weft.versions`, `weft.refs` |
| `Projection` | `weft.projection`, `weft.vocabulary`, `src/weft/construct/` |
| `DictionaryAdapter`, `TestInventoryAdapter`, `TestResultAdapter` | One function each of `weft.adapters` |
| `IssueAdapter` | None |
| `Holons` | `weft.holons`, `weft.sources` |
| `Validation` | No module of its own; `weft.service.validate` and `weft.runner.run_intent` call holonic's membrane validation |
| `IntentRunner` | `weft.runner`, `weft.intent`, `src/weft/intents/` |
| `Reports` | `weft.report`, `src/weft/queries/` |
| `McpService` | `weft.service` |
| `Cli` | `weft.cli` |
| `OntologyExport` | `weft.ontology` |
| `DerivedShapes` | None |

Every component's `bearer` is `information` (decision [0005](../../docs/decisions/0005-component-stereotype.md)). `SysmlToolkit` and `Holonic` are part definitions without the Component stereotype, because they are dependencies and not constituents of Weft.

The enumeration `Command` lists the subcommands of `weft.cli.COMMANDS`, and `McpTool` lists the tools `weft.service.server` registers. A test compares each with the code. `lint` is absent from `McpTool` because the service does not register it (R9.1).

## Reading the model with Weft

The commands run from the repository root, with `WEFT_SYSML_LIBRARY` naming the standard library directory.

```sh
weft report main --configuration models/weft/weft.toml --sources 'models/weft/*.sysml' --profile
weft mcp --configuration models/weft/weft.toml --sources 'models/weft/*.sysml' --profile
```

`check` reports no finding. `validate` reports no Violation, and one Warning for each requirement that no verification case verifies. The report's matrix has 52 rows. Its gap analysis lists the requirements with no `verifiedBy:` annotation and the requirements for which the Build issues table lists no issue, and no other gap.

`weft report` reads a recorded ref from its commit, so `weft report main` reads the model as `main` holds it. `check` and `validate` without a ref read the files of the working tree that git tracks.
