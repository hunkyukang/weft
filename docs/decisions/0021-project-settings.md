# 0021. A project states its sources in `weft.toml`, and `weft` finds the configuration and the standard library

- Status: proposed 2026-12-13, with every numbered choice under Decisions for the maintainer at its default (for [zwelz3/weft#153](https://github.com/zwelz3/weft/issues/153))
- Date: 2026-12-13, amended 2026-12-22 on the maintainer's decision on [zwelz3/weft#235](https://github.com/zwelz3/weft/issues/235#issuecomment-7936476790), item 5, which adds the precondition that the standard library directory holds the library, the limit of eight levels on the search for it, and the option and the variable that lift the limit
- Precedent: [0010](0010-model-holon.md), which derives each recorded ref with the `weft.toml` at the ref's commit; [0013](0013-trace-metadata.md), which ships the profile in the package
- Amends: [0017](0017-mcp-service.md), whose start-up options become optional where the configuration states their values (Amendment of decision 0017)

## Context

On 2026-12-13 Weft was tried as a first-time user would use it, on a new project with one 20-line SysML file. The trial found five obstacles between an installed package and a first report.

- Every `weft report` and `weft mcp` call needs `--configuration` and `--sources`, a model that imports the profile needs `--profile`, and each call needs `--library` or the environment variable `WEFT_SYSML_LIBRARY`. `weft.cli.add_project_options` declares the first two as required. The values do not change between calls, and no file of the project records them.
- The standard library exists only in the toolkit checkout that `scripts/build_toolkit.py` makes, at `build/toolkit/sysml-toolkit/spec-refs/SysML-v2-Release/sysml.library`. The script's `--library DIR` mode checks out only the library, and the script is a file of this repository that the wheel does not hold. An installed Weft has no command that obtains the library.
- No command writes a first `weft.toml`. The format is stated in [docs/graph-contract.md](../graph-contract.md) and in the docstring of `weft.configuration`.
- `weft.configuration.parse_configuration` raises on the first problem it finds, and `weft report` checks its other preconditions as it reaches them. In the trial, `project.repository is not set` appeared only after the model's imports were fixed, because `weft.holons.build_holons` reads the repository after the toolkit has exported every ref.
- The command line has `report` and `mcp` only ([zwelz3/weft#44](https://github.com/zwelz3/weft/issues/44)). This record does not add commands for the capture tools.

Three facts bound the design.

- Decision 0010 derives each recorded ref with the `weft.toml` at the ref's commit, at the path the working tree's file has, and with the working tree's file when the commit holds none. A setting in `weft.toml` is therefore versioned with the model, and a setting on the command line is not.
- `weft.configuration.read_configuration` refuses a table it does not know (decision 0019, Context). A `weft.toml` with a new table is refused by a Weft that predates the table.
- The standard library is the directory `sysml.library` of [Systems-Modeling/SysML-v2-Release](https://github.com/Systems-Modeling/SysML-v2-Release), whose `LICENSE` file is the Eclipse Public License 2.0. Decision [0002](0002-sysml-toolkit-for-parsing-and-checking.md) pins the commit, `toolkit/pins.toml` holds it, and the directory is 1.7 MB at that commit. Weft is licensed under Apache-2.0 (AGENTS.md rule 13).

## Decision

A project states its model's sources and its use of the profile in `weft.toml`. `weft` run inside the project finds that file, the project's root, and the standard library without an option. Every option of the command line stays and overrides what the file states.

### The `[model]` table

`weft.toml` gains one table, `[model]`, with two keys.

```toml
[model]
sources = ["*.sysml", "parts/*.sysml"]
profile = true
```

- `sources` is a list of patterns that select the model's source files. A pattern is `/`-separated and relative to the project's root directory, as the `--sources` option takes it (decision 0017, choice 22). As for a `shapes` pattern, `weft.configuration.checked_path` refuses a pattern with `**`, an empty segment, `.`, `..`, a leading `/`, or a backslash. The key is optional, and an empty list states nothing.
- `profile` is a boolean, `false` when absent. `true` derives the model with the profile the Weft package ships, as `--profile` does (decision 0013).

The table belongs in the file that holds the `[project]` table, as the `[branch]`, `[tag]`, `[source]`, and `[intent]` tables do. `weft.configuration.Configuration.model` holds the table as a `ModelSettings`, and is `None` when the file has no table. The table has no key for the root directory or for the standard library (choices 3 and 5).

The table is an additive change to the configuration format the graph contract covers (decision [0020](0020-contract-version-states-compatibility.md)): a file without the table is read as before. A Weft that predates the table refuses a file that holds it. Decision 0019's choice 17 kept the guide's settings out of `weft.toml` for that reason, because a project that adopts an optional extension must stay readable by a Weft without it. The `[model]` table states what every core command needs, so no Weft that can use the project lacks it.

### Precedence

A command settles each setting separately: the command-line option when it is given, and the `[model]` key otherwise (`weft.settings.Selection.over`). `--sources`, given once or more, replaces the whole `sources` list. `--profile` and `--no-profile` replace `profile`. A command that is given no `--sources` and reads a configuration with no `sources` fails and names the setting `model.sources` and the option.

For a recorded ref, the `[model]` table is the one of the configuration at the ref's commit, as decision 0010 reads every other setting of a ref (choice 2). When the commit holds no `weft.toml`, or its `weft.toml` holds no `[model]` table, the working tree's table applies. A command-line option applies to every ref. `weft.versions.derive_ref` settles a ref's settings and calls `weft.versions.derive_version` with them, and `weft.versions.derive_refs` does so for every recorded ref.

A commit made before this record holds no `[model]` table, so a tag recorded before a project adopts the table is derived with the sources the working tree's table selects. The version holon's context of such a ref records both origins with terms the graph contract already has. `mdl:configurationCommit` names the commit whose `weft.toml` gave every other setting. `mdl:configuredFromWorkingTree true`, `mdl:configurationBlob`, `mdl:configurationDiffersFromHead`, and `mdl:workingTreeHead` identify the working tree's `weft.toml` that gave the `[model]` settings, as they identify it for a ref whose commit holds no `weft.toml` (decision 0010). Before this record a context held exactly one of `mdl:configurationCommit` and `mdl:configuredFromWorkingTree`, and a context that holds both is new with the `[model]` table. A ref whose sources and profile use are both given on the command line reads no table, and its context records the commit alone. `weft report` names the working tree's file in the line under the report's title, and in the comparison's, for a ref whose context records it.

### Configuration discovery

When `--configuration` is not given, `weft` uses the file `weft.toml` in the working directory, or in the nearest directory above it that holds one. The search stops at the top level of the git working tree that holds the working directory, and outside a git working tree only the working directory is searched (`weft.settings.discover`). When no file is found, the command fails with a message that names `weft init` and `--configuration`.

When `--root` is not given, the project's root directory is the directory of the configuration file, whether the file was found or named with `--configuration` (choice 4). Source names, and with them the element identifiers (R2.4), depend on the root. A project whose `weft.toml` is below its root, as `models/fprime-comccsds/weft.toml` is, therefore still gives `--root`. Before this record `--root` was the working directory when absent, so a call that gives `--configuration` for a file in another directory and no `--root` now reads another root. `scripts/measurement.py` and the command in [queries/README.md](../../queries/README.md) made such a call, and each now gives `--root .`. The two ways to repair such a call differ. Adding `--root` with the earlier root keeps every source name and every element IRI. Shortening the `--sources` patterns to fit the new root renames every source and mints a different IRI for every element.

### The standard library

A command resolves the standard library directory in this order (`weft.standard_library.resolve`):

1. the directory `--library` names;
2. the directory the environment variable `WEFT_SYSML_LIBRARY` names;
3. the directory `sysml.library` in a per-user data directory keyed by the pinned commit, `{data directory}/weft/sysml-v2-release/{commit}/sysml.library`, when it exists.

The data directory is `%LOCALAPPDATA%` on Windows when it is an absolute path (`AppData/Local` under the home directory when it is not), `Library/Application Support` under the home directory on macOS, and elsewhere `$XDG_DATA_HOME` when it is an absolute path and `.local/share` under the home directory when it is not. Weft computes it from the environment and adds no dependency for it. A directory that `--library` or the variable names and that does not exist fails the command, and the next source is not tried. A directory of any of the three fails the command too when `ScalarValues.kerml` or `SysML.sysml`, two files of the library, is found neither in it nor at most eight levels below it. The message names the directory and states that it does not hold the SysML v2 standard library, and the next source is not tried. The option `--deep-library-search`, which every command that takes `--library` accepts, or the environment variable `WEFT_SYSML_LIBRARY_DEEP_SEARCH` with the value `1`, lifts the limit. With it, the command searches the eight levels first, and before it searches below them it writes one line on standard error, which states that the search of the directory is not limited in depth and can take minutes in a large directory. When none of the three gives a directory, the message names all three and the per-user directory.

`weft library install` fills the per-user directory. It makes a sparse git checkout of `sysml.library` from SysML-v2-Release at the pinned commit, as `scripts/build_toolkit.py --library` does, and prints the library's directory. `weft library path` prints the directory the resolution gives. The package ships the pin as `src/weft/data/pins.toml`, a copy of `toolkit/pins.toml`, and the pin-agreement test of AGENTS.md rule 12 compares the two files. Because the directory is keyed by the commit, a Weft with a new pin does not read the library an older pin installed.

`weft library install` and `weft sync issues` (R5.4) are the commands that make network requests. Validation, checks, reports, the service, and derivation make none. `weft library install` is a setup step a person runs, and no check, derivation, validation, or intent run calls it (AGENTS.md rule 9; R1.5). The wheel does not hold the library (choice 1).

### `weft init`

`weft init --base IRI --repository URL [--sources PATTERN ...] [--profile]` writes `weft.toml` in the working directory, with three tables: `[project]` with `base` and `repository`, `[model]` with `sources` and `profile`, and `[branch.<name>]` with `current = true` for the branch `HEAD` names.

- `--base` and `--repository` are required. Weft invents no base (AGENTS.md rule 4; decision [0009](0009-iri-bases.md)), and `weft report` needs the repository.
- `--sources` is `*.sysml` when absent, which selects the SysML files of the working directory and none below it (choice 6).
- The command refuses to write over an existing `weft.toml`, refuses a working directory outside a git working tree, and refuses a `HEAD` that names no branch.
- The text is checked with `weft.configuration.parse_configuration` before it is written, so a base that is not an absolute IRI ending in `/` or `#`, a repository that is not an absolute IRI, a pattern `checked_path` refuses, and a branch name git cannot create are refused with the messages a hand-written file gets.
- It writes no SysML file and edits none. Decision 0019's `scaffold` creates a model's first packages.

Weft reads only the files git tracks (decision 0017, choice 6), so `weft report` runs after `weft.toml` and the sources are committed. The command's output says so.

### Errors reported together

`parse_configuration` collects every problem of every document and raises one `ConfigurationError`. The error's `problems` attribute holds each problem, and its message holds one problem per line, so a file with one problem gives the message it gave before. Within one table the reader goes on past a problem wherever the next check does not depend on the failed one.

`weft report` checks, before the toolkit runs: that a standard library directory is found and holds the library, that a configuration file is found, that the configuration is valid, that a source pattern is given or configured, that `project.repository` is set, and that each ref it is given is recorded. It reports every failed check in one run, one line per problem. `weft mcp` checks the library and the configuration file's presence at start-up and reports both.

### Amendment of decision 0017

Decision 0017 starts the service "on one project, with the options `weft report` takes". The options stay as 0017 names them, and this record changes what their absence means:

- `--configuration` is optional. Without it the service serves the project whose `weft.toml` discovery finds from the working directory.
- `--root` is the configuration file's directory when absent, in place of the working directory.
- `--sources` is optional, and `--profile` gains `--no-profile`. A setting the command line does not give is read from the `[model]` table of the working tree's `weft.toml` at each call, as every call reads what it needs from disk (0017, choice 5). An edit to the table is therefore visible to the next call. A call that needs such a setting fails while the configuration is invalid, `check`, `describe_element`, `list_members`, `render_view`, and `apply_transformation` included. A service started with both `--sources` and `--profile` or `--no-profile` reads no setting from the file, and those five tools run on an invalid configuration as 0017 accepted them.
- `--library` resolves as The standard library states.
- `validate` on a recorded ref, and `run_intent`, settle each ref's sources and profile use as Precedence states.

The project stays fixed for the life of the process (0017, choice 17): the configuration file and the root are settled at start-up. 0017's tools and their schemas are unchanged.

## Decisions for the maintainer

Each choice states the default this record takes and its alternative. The maintainer has confirmed none yet.

1. **Whether the wheel ships the standard library.** Default: no. `weft library install` fetches it at the pinned commit, and the package holds only the pin. Alternative: the wheel holds `sysml.library` (1.7 MB) as package data, so no setup step and no network request exist. The library's license is EPL-2.0 and Weft's is Apache-2.0, so the alternative needs the compatibility check of AGENTS.md rule 13 and the license's notice and source-availability terms in the distribution.
2. **Which `[model]` table a recorded ref takes.** Default: the table of the `weft.toml` at the ref's own commit, as decision 0010 already derives each ref with its commit's configuration, and a command-line option, when given, applies to every ref. Alternative: the working tree's table for every ref, which is simpler to state and re-derives an old baseline with patterns written for a later layout of the repository.
3. **A commit whose configuration has no `[model]` table.** Default: the working tree's table applies to that ref as a whole, so a tag made before the project adopted the table still derives. The version holon's context then records `mdl:configuredFromWorkingTree true` and the working tree's file beside `mdl:configurationCommit` (Precedence), which uses existing terms and gives up the rule that a context holds exactly one of the two. Alternative C: a new term for the origin of the model settings, which keeps that rule and adds a term to the contract. Alternative A: such a ref fails unless `--sources` is given, which keeps every setting of a ref at its commit and breaks every earlier baseline on adoption. Alternative B: each key falls back separately, which lets a commit state `sources` and take `profile` from the working tree.
4. **The root when `--root` is absent.** Default: the configuration file's directory, so the `sources` patterns of a file mean the same from every working directory. A call that relied on the earlier default keeps its IRIs only when it gives `--root` with the earlier root (Configuration discovery). Alternative: the working directory, as before this record, under which a `weft.toml` found from a subdirectory would select other files.
5. **A `root` key in the `[model]` table.** Default: none. A project whose `weft.toml` is below its root gives `--root`. Alternative: a key that names the root relative to the file, so that `models/fprime-comccsds/weft.toml` could state `root = "../.."` and need no option. The root decides source names and element identifiers, so the alternative is a setting of the graph contract's IRI minting and is left for a record of its own.
6. **The sources `weft init` writes without `--sources`.** Default: `*.sysml`. Alternative: `--sources` is required, as `--base` is, which invents nothing and asks a first-time user for a pattern syntax before the first run.
7. **Where the search for `weft.toml` stops.** Default: the top level of the git working tree. Alternative: the file system's root, which finds a `weft.toml` of an enclosing directory that is not part of the checkout.
8. **The per-user directory.** Default: the platform's data directory, computed from the environment, keyed by the pinned commit. Alternative: the `platformdirs` package, which adds a dependency for one path. Alternative: a cache directory, which a cleanup tool can empty and which then needs the network again.
9. **What `weft init` records.** Default: the branch `HEAD` names, marked current. Alternative: no ref, after which `weft report` has no ref to render until the user edits the file.
10. **The exit status of a command that fails.** Default: unchanged, 1 for every failure. [zwelz3/weft#44](https://github.com/zwelz3/weft/issues/44) decides the statuses of `check` and `validate`.

## Consequences

- In a new git repository, `weft init --base IRI --repository URL`, a commit, and `weft report main` render a report with no other option, once the library is installed or named.
- `weft.toml` carries two settings that were only on command lines, so they are reviewed and versioned with the model, and a baseline tag keeps the patterns it was derived with.
- The configuration format of the graph contract gains the `[model]` table, an additive increment (decision 0020). No IRI changes, and no triple changes for a project whose `weft.toml` holds no `[model]` table. A version holon's context can hold `mdl:configurationCommit` and `mdl:configuredFromWorkingTree` together, so a query that reads `mdl:configurationCommit` as "every setting is at this commit" also checks that `mdl:configuredFromWorkingTree` is absent.
- A `weft.toml` with a `[model]` table is refused by a Weft released before the table.
- A call that names a configuration in another directory and gives no `--root` reads another root than before.
- `weft.configuration.ConfigurationError` carries several problems. A caller that matched the whole message of a file with one problem is unaffected, and a caller that assumed one problem per error sees one line per problem.
- The service reads `weft.toml` on every call that needs a setting the command line did not give, so `check` fails on an invalid configuration when the service was started without `--sources`.
- Weft has two commands that make network requests, `weft library install` and `weft sync issues`, and neither is on any validation path.
- The Python API gains `weft.settings`, `weft.standard_library`, `weft.versions.derive_ref`, and `weft.versions.derive_refs`. `weft.service.Project` takes `None` for `patterns` and `profile`. `weft.versions.derive_version` and `derive_versions` are unchanged.

## Follow-up work

- `weft check` and `weft validate` ([zwelz3/weft#44](https://github.com/zwelz3/weft/issues/44)) take the project options this record makes optional.
- The output of the `validate` tool gives `configured_at` for a recorded ref and has no field for a working tree file that gave the ref's `[model]` settings. Decision 0017 fixes the tool's schema, so the field is left for an amendment of that record.
- Decision [0019](0019-mbse-guide-extension.md) adds the start-up option `--guide` beside `--profile`, and the option is not built yet. The record that builds it decides whether the `[model]` table gains a matching `guide` key.
- `models/profile-corpus/weft.toml` states a `[model]` table, and a test checks the corpus with no option (AGENTS.md rule 8). `models/fprime-comccsds/weft.toml` is below its root, states no table, and waits on choice 5.

## Alternatives considered

- **A separate settings file beside `weft.toml`**, as decision 0019's choice 17 places the guide's settings. A Weft that predates the file would read the project's `weft.toml` and then ask for `--sources`. The settings are core, every command needs them, and two files would have to be found and versioned together.
- **Environment variables for the sources and the profile.** They are not versioned with the model, and a recorded ref could not take its own.
- **Convention without configuration**: every `*.sysml` file under the root, and the profile whenever a source imports `WeftProfile`. Weft's patterns have no recursive wildcard (decision 0017, Process and project), a repository holds SysML files that are not the model (templates, fixtures), and detecting the import needs a parse before the sources are known.
- **Downloading the library on first use.** A derivation would make a network request, against AGENTS.md rule 9.
- **Reading the library from the installed bindings.** The `sysmlv2` wheel that `scripts/build_toolkit.py` builds holds no library files.
