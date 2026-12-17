# Changelog

Entries are written at release time, from what shipped (AGENTS.md rule 10).

## [Unreleased]

## [0.0.3] - 2026-12-17

0.0.3 is the first release of Weft. It is a pre-alpha release, and `docs/SPEC.md` (status `draft`) states which requirements it implements. The graph contract in `docs/graph-contract.md` is at version 0.14.0 and is a draft. The projection vocabulary's namespace, `https://example.org/weft/projection-vocab#`, is a draft namespace, so graphs derived with this release are migrated when the namespace is settled (OQ15).

### Commands

Each command runs in a git repository that holds a project's SysML v2 textual notation. Without `--configuration`, a command reads the `weft.toml` in the working directory or the nearest directory above it in the git working tree.

- `weft init` writes a project's first `weft.toml` from the base and the repository IRI it is given, with a `[model]` table and the current branch as the recorded ref marked current. It invents no base and does not write over an existing file.
- `weft library install` checks out `sysml.library` of SysML-v2-Release at the pinned commit into a per-user directory, over the network. `weft library path` prints the directory a command would use: the one `--library` or `WEFT_SYSML_LIBRARY` names, then the installed one.
- `weft check [PATH ...]` checks the working tree's sources with sysml-toolkit and the standard library and writes one line per finding as `path:line:column: severity: message`, or the tool's JSON with `--json`. It exits with 0 when the check has no finding, 1 when it has one, and 2 when the command cannot run.
- `weft validate [REF]` runs the profile's SHACL shapes and the project's policy shapes over the working tree, or over a recorded ref at its commit, and writes the results by severity. A Warning does not fail the validation. The exit statuses are those of `weft check`.
- `weft report REF` renders the requirements traceability matrix and the gap analysis of a recorded ref as Markdown, or as JSON with `--json`. `--compare REF` compares the ref with a second one.
- `weft docs REF --output DIR` writes the documentation of a recorded ref as Markdown pages: an index, the traceability matrix and the gap analysis, one page per package, and the PlantUML text of the model's views. Two runs on one model write the same files.
- `weft mcp` serves a project's checkout to an MCP client over standard input and output. Its tools are `check`, `describe_element`, `list_members`, `render_view`, `validate`, `list_intents`, `run_intent`, and `apply_transformation`. It needs the extra `mdd-weft[mcp]`. Every other command runs without that extra.
- `weft sync issues` writes a snapshot of a GitHub repository's issues and pull requests into the checkout, from GitHub's REST API, for the `issues` adapter.

`weft library install` and `weft sync issues` are the commands that make network requests. Every other command, and every tool of `weft mcp`, runs without network access once the standard library is installed.

### What the package derives

- The normative graph of a project, in RDF, from sysml-toolkit's JSON, with each element's IRI minted under the base the project's `weft.toml` names (R2.1 to R2.4, R2.6).
- The projection of the normative graph into the thread's terms: requirements, components, satisfy claims with the verdict of each, and verification cases (R3.1, R3.3).
- The `WeftProfile` library package with the Component, Interface, and Process stereotypes and the trace metadata, and the SHACL shapes for the profile's rules (R4.1, R4.2, R4.4 to R4.6).
- Source holons from four adapters: an F Prime dictionary, a test inventory, JUnit XML test results, and an issue snapshot (R5.1 to R5.4). The package registers a pytest plugin whose option `--weft-inventory=PATH` writes the test inventory of a collected suite.
- One version holon per recorded ref and one model holon per project, in holonic, with membrane validation of each version holon against the policy shapes (R6.1 to R6.6).
- The intent runner and the verification task intent (R7.1, R7.3 to R7.8).

### Requirements this release does not implement

These items of `docs/SPEC.md` are `not-started`:

- R1.5, a test that every run resolves shapes, vocabularies, and libraries with no network request. The commands above make none except the two named, and no test asserts it for every run.
- R4.3, the alignment axioms in `ontology/weft-profile-alignment.ttl`.
- R7.2, the verification status intent.
- R8.3, the architecture maturity measures.
- R11.1 to R11.4, the toolkit identity patch series. The toolkit's identifier of an element therefore changes when the element or an element that owns it is renamed, and an IRI minted from the identifier changes with it. A requirement or concern with a declared short name is minted from that name.
- R12.1 and R12.2, the OWL export and the derived SHACL shapes for instance data.

These items are `in-progress`:

- R2.5, the representation of ordered properties other than `ownedRelationship`.
- R3.2, one definition of the namespace of every vocabulary term.
- R5.4, the issue adapter.
- R8.2, the gap analysis.
- R9.1, the service's capture tools. `lint` is not offered ([zwelz3/weft#126](https://github.com/zwelz3/weft/issues/126)).
- R10.1, the command line's tool surface. `lint`, `describe_element`, `list_members`, `apply_transformation`, and `render_view` have no command and are reached through `weft mcp`.

R9.3, `list_intents` and `run_intent`, is `implemented` and not yet `verified`.

### Known defects

- `weft report` and `weft docs` fail when another recorded ref holds no model ([zwelz3/weft#187](https://github.com/zwelz3/weft/issues/187)).
- A ref under review must be recorded in `weft.toml` before it can be reported ([zwelz3/weft#186](https://github.com/zwelz3/weft/issues/186)).
- `weft report --compare` shows a false Tests change and leaves out the architecture ([zwelz3/weft#188](https://github.com/zwelz3/weft/issues/188)).
- `weft check` and `weft validate` write control and bidirectional format characters from project files to the terminal ([zwelz3/weft#179](https://github.com/zwelz3/weft/issues/179)).

### Pinned dependencies

- sysml-toolkit 0.13.0 at commit `c8d256bdf6638d3f867e61850df332da43a0f9e9`, built with the four patches of `toolkit/patches/` applied (decisions 0002 and 0011). The release's bindings wheels carry the local version label `weft.4`, so their version is `0.13.0+weft.4`.
- The SysML v2 standard library, `sysml.library` of SysML-v2-Release at commit `de1070ae8e79c21532b8004fc663d47b35d0e9fa`.
- holonic 0.9.0 (`holonic==0.9`), from PyPI.

### Installing

The release's assets are Weft's wheel and source distribution and one bindings wheel per platform:

- `mdd_weft-0.0.3-py3-none-any.whl`
- `mdd_weft-0.0.3.tar.gz`
- `sysmlv2-0.13.0+weft.4-cp39-abi3-manylinux_2_39_x86_64.whl`
- `sysmlv2-0.13.0+weft.4-cp39-abi3-win_amd64.whl`
- `sysmlv2-0.13.0+weft.4-cp39-abi3-macosx_11_0_arm64.whl`

`docs/installation.md` gives the commands. Installing the two wheels takes no compiler. Weft runs on Python 3.11, 3.12, and 3.13.

The Linux wheel is tagged `manylinux_2_39`, so it installs only where glibc is 2.39 or later, such as Ubuntu 24.04. A system with an older glibc builds the bindings from a checkout, which takes a few minutes with a cold Rust build cache.

Neither `mdd-weft` nor `sysmlv2` is on PyPI, and the names `weft` and `sysmlv2` there belong to unrelated projects. An installation from the release's wheels still reads three things from the network, and an environment that mirrors packages mirrors each:

- Weft's dependencies from PyPI, with their own dependencies: `holonic==0.9`, `pyshacl>=0.25`, and `rdflib>=7.4,<8`. On Python 3.13 on Linux these resolve to nine distributions: `holonic`, `html5rdf`, `owlrl`, `packaging`, `prettytable`, `pyparsing`, `pyshacl`, `rdflib`, and `wcwidth`. The extra `mcp` adds `mcp>=2.3,<3` and its dependencies.
- The standard library, which `weft library install` fetches with git from `https://github.com/Systems-Modeling/SysML-v2-Release`. A copy of `sysml.library` at the pinned commit, named by `--library` or `WEFT_SYSML_LIBRARY`, replaces the command.
- GitHub's REST API, for `weft sync issues` only.

The repository commits no `pixi.lock`. In a checkout, `pixi run -e dev toolkit` resolves the environment and is the intended command, and `pixi run --frozen` fails because it requires a lock file.
