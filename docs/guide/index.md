# Getting started

This guide is read on the built documentation site, where each model file is shown in full and the links to generated pages resolve. On GitHub the pages show `literalinclude` directives in place of the files in `docs/guide/example/`.

This guide installs Weft, starts a project in a new git repository, writes a first model with the profile, checks and validates it, reports its traceability, links it to a pytest suite and its results, defines an intent of the project's own, publishes its documentation, and connects an agent to it. Every command and every model file the guide shows is run by `src/weft/test/test_guide.py`, which compares the output the guide quotes with the output of the command.

| Page | Content |
|---|---|
| This page | Installing Weft and the standard library, and starting a project with `weft init` |
| [A first model](first-model.md) | Components, an interface, a requirement, its verification method, a `satisfy` claim, trace links, and a verification case, with `weft check` and `weft validate` after each step |
| [Committing and reporting](reporting.md) | `weft report`, the traceability matrix, the gap analysis, and `weft docs` |
| [Tests, results, and issues](tests-and-issues.md) | The test inventory the pytest plugin writes, a JUnit XML results source, and `weft sync issues` |
| [Defining an intent](project-intents.md) | An intent of the project's own: its shape and queries, `weft intent run`, and a test of the intent |
| [Connecting an agent](agent.md) | The configuration an MCP client needs to start `weft mcp` |
| [Publishing model documentation](publishing-model-documentation.md) | The pages `weft docs` writes, on GitHub Pages or Read the Docs |
| [Troubleshooting](troubleshooting.md) | The messages a first model meets, and what each one asks for |

The [`weft.toml` reference](../weft-toml.md) lists every table and key of the configuration file.

## Installing Weft

Weft runs on Python 3.11 or later, in a git repository, with git on the path. CI tests it with Python 3.11, 3.12, and 3.13. [Installation](../installation.md) gives the commands of each way to install it.

Weft is the distribution `mdd-weft`, which provides the Python package `weft` and the command `weft`. It reads SysML v2 with the sysml-toolkit bindings, the Python package `sysmlv2`. Neither is installed from PyPI: Weft is not uploaded there, and the names `weft` and `sysmlv2` on PyPI belong to unrelated projects (decision [0002](../decisions/0002-sysml-toolkit-for-parsing-and-checking.md)).

A release's assets hold a bindings wheel for Linux on x86-64, Windows on x86-64, and macOS on Apple silicon and the wheel of `mdd-weft`. The bindings wheel is installed first and the wheel of `mdd-weft` with the extra `mcp` second, with no compiler ([Installing from a release](../installation.md#installing-from-a-release)). A platform without a bindings wheel installs from a checkout of [zwelz3/weft](https://github.com/zwelz3/weft): `scripts/build_toolkit.py --install` builds the bindings from the pinned commit and installs them, which needs git, Rust, and maturin, and `mdd-weft` is then installed from the checkout with the extra `mcp` ([Installing from a checkout](../installation.md#installing-from-a-checkout)).

`weft mcp` needs the MCP Python SDK, which the extra `mdd-weft[mcp]` installs. Every other command runs without it.

`weft library install` and `weft sync issues` are the commands that make network requests. Every other command of this guide runs without network access once the standard library is installed.

## Starting a project

A project is a directory of a git repository that holds a `weft.toml` and the model's SysML files.

```console
$ git init -b main thermostat
$ cd thermostat
$ weft library install
<path>
$ weft init --base https://example.org/thermostat/ --repository https://example.org/thermostat.git --profile
...
weft reads the files git tracks: add weft.toml and the sources *.sysml with git add, and commit them before weft report main
```

`weft library install` checks out the SysML v2 standard library, at the commit the package pins, into a per-user directory. It uses the network, and it is run once for each pinned commit. A command finds the library in `--library`, then in the environment variable `WEFT_SYSML_LIBRARY`, then in that directory. It refuses a directory that does not hold the library.

`weft init` writes `weft.toml` in the working directory.

- `--base` is the IRI the project's elements are minted under. It is an absolute IRI that ends in `/` or `#`, in a namespace the project controls. Weft has no default base.
- `--repository` is the IRI of the project's repository. `weft report`, `weft docs`, and `weft intent run` need it.
- `--profile` states that the model imports the `WeftProfile` library package, which the Weft package ships.
- `--sources` gives the patterns that select the model's files, relative to the directory of `weft.toml`. Without it the pattern is `*.sysml`, which selects the SysML files of that directory and none below it.

```{literalinclude} example/0-init/weft.toml
:language: toml
:caption: weft.toml (as weft init writes it)
```

`[branch.main]` records the branch `HEAD` names. A recorded ref is a branch or a tag whose committed model `weft report`, `weft docs`, and `weft validate REF` read. A command run in the project's directory, or in a directory below it, finds `weft.toml` without an option.
