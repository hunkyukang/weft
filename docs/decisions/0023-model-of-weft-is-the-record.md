# 0023. The model of Weft is the record of its requirements and architecture

- Status: proposed (the deprecation is the maintainer's decision of 2026-12-13, for [zwelz3/weft#157](https://github.com/zwelz3/weft/issues/157); every choice under Decisions for the maintainer is at its default)
- Date: 2026-12-13
- Amends: AGENTS.md, the opening paragraph and rule 19, by naming `models/weft/` where they named `docs/SPEC.md`; `CONTRIBUTING.md`, the section "Versioning"; the build item form `.github/ISSUE_TEMPLATE/build.yml`

## Context

Weft's requirements were written in [docs/SPEC.md](../SPEC.md) in specl's Markdown notation, and every SysML v2 model in the repository was a stand-in for another project. Weft had therefore not been used on a project its maintainer works on. [zwelz3/weft#157](https://github.com/zwelz3/weft/issues/157) added `models/weft/`, a SysML v2 model of Weft that Weft reads, and left `docs/SPEC.md` normative.

The maintainer then decided that the model is the record and that `docs/SPEC.md` is deprecated, as the specl specification of holonic is deprecated in favor of the model in [zwelz3/holonic](https://github.com/zwelz3/holonic). Two records of one requirement disagree unless a check compares them, and a project that asks others to keep requirements in SysML v2 keeps its own there.

A deprecation is truthful only if the model holds everything the specification holds. SysML v2 and `WeftProfile` have no construct for several kinds of specl content: an item's priority, implementation status, and constrained components, the specification's front matter, a design consideration, a persona, an agent, and a preferred or alternative label. [zwelz3/weft#163](https://github.com/zwelz3/weft/issues/163) asks whether the profile takes these concepts.

## Decision

1. **The model is the record.** The SysML v2 model in `models/weft/` is the record of Weft's requirements and architecture. A requirement is added or changed in the model.

2. **`docs/SPEC.md` is deprecated and stays in agreement.** The file states its deprecation before its first section. Its front matter, its items, and its annotations are unchanged by this record. While the file remains, a change to the model's requirements is repeated in it, and `src/weft/test/test_weft_model.py` fails when the two differ in any front-matter value, paragraph, heading, item, or annotation value, in either direction. The `spec-validate`, `spec-score`, and `spec-publish` tasks and the Specification job of CI keep running on it.

3. **The model holds the whole specification.** The table "What the model carries of `docs/SPEC.md`" in [models/weft/README.md](../../models/weft/README.md) names the construct for each kind of content. The content it does not carry is the two `<!--specl: prose-->` parser directives, the deprecation notice, and the order of an item's annotations of different keys.

4. **The concepts the profile lacks are defined in the model.** The package `SpecificationConcepts` in `models/weft/specification.sysml` defines them, with the names the model of holonic uses. They are local to the model until #163 is decided, and this record changes neither `WeftProfile`, nor its shapes, nor the graph contract.

   | Content of the specification | Construct |
   |---|---|
   | Front matter and `created` | `metadata def SpecificationRecord` (`specId`, `title`, `specBase`, `version`, `status`, `authors`, `created`), on the package `<'weft-001'> WeftSpecification` |
   | Intent, Purpose | `doc Intent`, `doc Purpose` on that package |
   | A heading under `# Requirements` | A package named by the heading, with the heading's identifier as its declared short name |
   | A requirement | `requirement <'R1.1'>` with the text as `doc` |
   | `priority:`, `implementation:`, `constrains:` | `metadata def SpecItem` with `priority : PriorityKind`, `implementation : ImplementationKind`, and `constrains : String[0..*]` |
   | `acceptance:` | `comment acceptance1`, `acceptance2`, and so on; an attribute `acceptance1 : String` when the text holds `*/` or `/*` ([zwelz3/weft#159](https://github.com/zwelz3/weft/issues/159)) |
   | `verifiedBy:` | A `validatedBy` key `test:<pytest node id>` in `TraceLinks` (decision 0013), on the requirement and on the verification case of each component the requirement names (decision 0018) |
   | A design consideration | `item <'DN1'> : DesignConsideration` with the text as `doc` |
   | A user story | `use case <'US1'>` with the text as `doc`, `actor role` typed by the persona, `comment benefit`, and `comment acceptance1` |
   | A persona, an agent | `part def <'P1'> :> Persona`, `part def <'AG1'> :> Agent`, each with `metadata def Labels` (`prefLabel`, `altLabel`) |

5. **A claim follows the implementation status.** A requirement whose status is `implemented` or `verified` has one `satisfy` claim for each component its `constrains` names. A requirement whose status is `not-started` or `in-progress` has one allocation for each, because a `satisfy` claim asserts that the element satisfies the requirement.

6. **Every module is in the architecture.** Each Python file under `src/weft/` outside `src/weft/test/`, and each file of `scripts/`, has a part definition whose declared short name is the file's path, or is excluded in the test with a reason.

7. **A component that is not built needs no verification case.** A component that owns no module, named in the test as not built, is exempt from the verification case that decision 0018 gives each component a requirement with a test names. The maintainer decided this on 2026-12-14.

## Decisions for the maintainer

Each row states a choice this record leaves open and the default the pull request takes.

| Choice | Default taken |
|---|---|
| Whether `docs/SPEC.md` is removed, generated from the model, or kept and written twice | Kept and written twice, with the tests comparing the two. Removal needs a replacement or a retirement for the `spec-translate`, `spec-validate`, `spec-score`, and `spec-publish` tasks of `pixi.toml`, the Specification job of `.github/workflows/ci.yml`, the `SPEC` page of `docs/index.md`, the graph published at `https://zwelz3.github.io/weft/spec.ttl`, the tests of `src/weft/test/test_spec.py`, and the R-identifiers that decision records, plans, and issues cite |
| Whether a requirement of the model and the specl item of the same identifier are stated to be one item | No statement. The model mints `https://example.org/weft/weft/requirement/R7%2E1` under the draft base, and specl mints `https://zwelz3.github.io/weft/spec.ttl#R7.1` |
| Which of specl's checks Weft takes over | None. specl's shapes, its maturity and progress scores, and its history run on `docs/SPEC.md` while it remains. The profile's shapes and `weft report` check the model for a requirement without a verification case, a traced test, an issue, or a satisfying element, and compute no score |
| Whether `SpecificationConcepts` moves into `WeftProfile` (#163) | It stays in the model |
| Whether `version` of `SpecificationRecord` follows the package version | It equals the front matter's `version:`, which a test holds equal to `__version__`, and changes only in a release commit (rule 16) |
| Whether the term "SPEC item" in AGENTS.md rule 21 and in the decision and defect issue forms is replaced | Kept. The term names an item by its identifier, and the model declares the same identifiers |
| Whether the project's base leaves the draft namespace ([zwelz3/weft#15](https://github.com/zwelz3/weft/issues/15)) | It stays `https://example.org/weft/weft/` (R3.2) |

## Consequences

- A change to a requirement is written twice while `docs/SPEC.md` remains, and a change of implementation status also changes the requirement's claims in `models/weft/satisfaction.sysml`. The table "How a requirement is added or changed" in `models/weft/README.md` lists each edit.
- The normative graph carries every construct of the model. `weft report` and the profile's shapes read the requirements, their `satisfy` claims, their verification cases, and their trace links. They read no priority, implementation status, allocation, acceptance criterion, design consideration, user story, persona, or agent.
- `weft report` lists each requirement that is not built under "Requirements with no satisfying element", because it counts no allocation.
- The model's tests add to the duration of the test suite ([zwelz3/weft#164](https://github.com/zwelz3/weft/issues/164)).
- A pull request that changes requirement text in `models/weft/` merges only on the maintainer's request (rule 19).

## Alternatives considered

- **Keep `docs/SPEC.md` normative and the model a restatement.** This was the default of #157. The maintainer overturned it.
- **Remove `docs/SPEC.md` in this change.** The tasks, the CI job, the published graph, and the documentation page listed above read the file, and each needs a decision of its own.
- **Generate `docs/SPEC.md` from the model.** A generator needs a writer for specl's notation and a rule for the annotation order, which the model does not carry. The tests give the same agreement without one.
- **Keep the script that wrote the model's files and generate them from `docs/SPEC.md` while the file remains.** The file would then stay the place a requirement is written, which is the standing this record ends. Scripts wrote text of `requirements.sysml`, `specification.sysml`, `satisfaction.sysml`, and `verification.sysml` from `docs/SPEC.md` and are not kept.
- **Add the specification concepts to `WeftProfile`.** That changes the profile and the graph contract (rule 3) and is the question of #163.
