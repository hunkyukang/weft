# Toolkit patch series

`scripts/build_toolkit.py` applies every `*.patch` file in this directory, in name order, with `git apply --index` to sysml-toolkit at the commit `toolkit/pins.toml` pins (decision 0011). Each patch is `git format-patch` output written as an upstream contribution.

Decision 0011 states how a contribution is structured: a test-only patch whose tests fail against the pinned commit, then the patch that fixes the defect. A contribution that adds a feature is one patch that carries its own tests (decision 0011, revised 2026-12-06). A patch that changes the toolkit's JSON is recorded in [docs/graph-contract.md](../../docs/graph-contract.md) by the pull request that adds it (AGENTS.md rule 3).

| Patch | Defect | Weft issue | Kind |
|---|---|---|---|
| `0001-test-parser-dependency-body-annotations.patch` | A dependency's body is parsed and discarded, so an annotation written in it is lost | [zwelz3/weft#72](https://github.com/zwelz3/weft/issues/72) | Test only. `0002` makes its tests pass. |
| `0002-fix-syntax-keep-dependency-body-annotations.patch` | The same | [zwelz3/weft#72](https://github.com/zwelz3/weft/issues/72) | Fix |
| `0003-test-parser-list-expressions-nest-to-the-right.patch` | A list of three or more items is one `,` expression whose `argument` holds two items | [zwelz3/weft#62](https://github.com/zwelz3/weft/issues/62) | Test only. Its test fails until a fix patch for #62 lands. |
| `0004-feat-py-satisfaction-claims-with-their-verify-verdicts.patch` | The Python bindings have no verification call, so a host can read a `satisfy` claim's `verify` verdict only by parsing the CLI's text | [zwelz3/weft#37](https://github.com/zwelz3/weft/issues/37) | Feature, with its test in the bindings' smoke test. Adds `Session.satisfaction_claims()`. |
| `0005-test-check-satisfy-by-target-must-name-a-feature.patch` | A `satisfy … by` target that names a definition passes the check, where KerML `validateFeatureReferenceExpressionReferentIsFeature` requires a feature, so a claim can bind to a definition without a finding | [zwelz3/weft#160](https://github.com/zwelz3/weft/issues/160) | Test only. `0006` makes its test pass. |
| `0006-fix-check-satisfy-by-target-must-name-a-feature.patch` | The same | [zwelz3/weft#160](https://github.com/zwelz3/weft/issues/160) | Fix |
| `0007-test-json-comment-body-keeps-comment-openers.patch` | Body processing deletes each `/*` of a comment or documentation body, up to eight | [zwelz3/weft#159](https://github.com/zwelz3/weft/issues/159) | Test only. Its JSON and round-trip tests fail against the pinned commit and pass with `0008`. Its formatting test passes against the pinned commit. |
| `0008-fix-json-keep-comment-openers-in-a-comment-body.patch` | The same | [zwelz3/weft#159](https://github.com/zwelz3/weft/issues/159) | Fix |
