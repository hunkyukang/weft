# 0011. Changes to sysml-toolkit are carried in Weft as a patch series for upstream

- Status: accepted
- Date: 2026-12-02, accepted 2026-12-02, revised 2026-12-05, revised 2026-12-06: a contribution that adds a feature is one patch carrying its own tests, revised 2026-12-17: a release redistributes the patched bindings

## Context

Weft needs element identifiers that survive renames and moves (OQ2). Spike 1's M1 measured the toolkit at 0.10.2: a rename changes every id in the renamed subtree, and an insertion above positional elements changes and reassigns their ids. `IDS.md` lists stable identity across renames as backlog, "deferred pending an identity-lifecycle design", and the backlog entry is unchanged at release 0.13.0 (commit `c8d256bdf6638d3f867e61850df332da43a0f9e9`, 2026-11-19). The drafted report to the toolkit's maintainers ([docs/outreach/sysml-toolkit-rename-stable-identity.md](../outreach/sysml-toolkit-rename-stable-identity.md)) asked whether a contribution would be welcome and was never filed.

On 2026-12-02 the maintainer chose to make the change in Weft first and submit it upstream later. The change touches the toolkit's Rust crates and its Python bindings, so it cannot be made in Weft's own code. Weft already builds the bindings from source in CI at a pinned commit (decision 0002), because the `sysmlv2` name on PyPI belongs to an unrelated project.

The toolkit's source tree without history is about 30 MB, and its standard library is a submodule of its own.

## Decision

Weft carries its changes to sysml-toolkit as a patch series in `toolkit/patches/`, produced with `git format-patch` against the commit decision 0002 pins and applied in order with `git apply` by `scripts/build_toolkit.py` before it builds the bindings, in CI and in a contributor's environment alike. The CI cache key for the built wheel includes the patches, so a changed patch rebuilds the wheel.

Each patch is written as an upstream contribution: it follows the toolkit's conventions (its `rust-toolchain.toml`, `rustfmt.toml`, and clippy gate), adds tests in the toolkit's own suite, and updates the toolkit's documentation (`IDS.md`, the bindings' README, `CHANGELOG.md` under Unreleased) where its behavior changes. The series holds only changes intended for upstream. Weft-specific behavior stays in Weft's code.

A contribution that fixes a defect starts with a test-only patch, whose tests are in the toolkit's own suite and fail against the pinned commit, followed by the patch that fixes the defect and makes them pass. A test-only patch may stay in the series before its fix exists, as the record of a defect, so the toolkit's suite run on the patched source has known failures until the fix lands. Weft's CI builds the bindings from the patched source and does not run the toolkit's suite, so those failures do not fail Weft's CI. Upstream, a test-only patch whose tests fail would fail the toolkit's CI, so it is submitted together with its fix and not alone.

A contribution that adds a feature is one patch that carries its own tests in the toolkit's own suite (maintainer, 2026-12-06). Patch `0004`, which adds `Session.satisfaction_claims()` to the Python bindings, tests it in the bindings' smoke test.

A patch is removed when a toolkit release that carries it is pinned. A patch that upstream declines, or accepts in a different form, is replaced by the accepted form or by Weft-side code; it is not kept indefinitely as a divergence.

The design of the identity changes in the series is [docs/plans/toolkit-identity-patch.md](../plans/toolkit-identity-patch.md).

## Consequences

The toolkit Weft runs is the pinned commit plus the series, so decision 0002's pin no longer describes it completely. The pin, the series in git, and the CI build together describe it, and AGENTS.md rule 12 holds because the base is pinned by commit and the series is versioned in this repository.

A pin change is also a rebase of the series. A patch that no longer applies fails the CI build at the apply step rather than at a test.

The bindings Weft builds are a modified version of an Apache-2.0 work. On 2026-12-14 the maintainer decided that a release of Weft redistributes them: the release's assets hold one wheel of the patched bindings for each platform CI builds, so that an installation takes no compiler. The wheels are not uploaded to PyPI (decision 0002). A redistributed wheel's version is the toolkit's version with the local version label `weft.N`, where N is the number of patches in the series, so the bindings of sysml-toolkit 0.13.0 with four patches are `0.13.0+weft.4`, and the version distinguishes them from a build of the unmodified toolkit. Apache-2.0 section 4(b) requires modified files to carry a notice that they were changed. `scripts/build_toolkit.py` meets it with one notice in place of a mark in each file: each wheel carries, in the `licenses` directory of its `dist-info`, `MODIFICATIONS.txt`, which names the pinned commit and each patch with the files it changes, beside the toolkit's license, the license files of the crates the extension is compiled from, and the Rust standard library's copyright notices. The build refuses a crate whose license `toolkit/licenses.toml` does not permit, which is the check AGENTS.md rule 13 requires for the wheel. The variables `RELEASE_BINDINGS` and `BINDINGS_LOCAL_VERSION` in `.github/workflows/ci.yml` carry the two choices.

A patch that changes the JSON the toolkit emits, by changing identifiers or by emitting elements the pinned commit drops, changes the triples Weft derives, so it is a graph-contract change under AGENTS.md rule 3, whether or not upstream accepts it. CI builds the series into Weft when the pull request that adds the patch merges, so that pull request records the change in [docs/graph-contract.md](../graph-contract.md) and increments the contract's version. The record does not wait for a release of Weft or of the toolkit.

## Alternatives considered

A copy of the toolkit's source in this repository (a vendored tree or a git subtree) makes edits ordinary commits. It was rejected because it adds about 30 MB to every clone of Weft, and because an upstream contribution would have to be separated from Weft's history before it could be submitted, which the patch series already is.

A fork on GitHub, outside this repository, keeps the toolkit's history and supports pull requests directly. It was not chosen because the maintainer asked for the fork inside Weft, and because a second repository adds a pin and a review location to keep in agreement with this one. If the series grows beyond what review of patch files supports, a fork repository is the fallback, and this record is revised.
