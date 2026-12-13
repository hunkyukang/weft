# Getting started

This guide is read on the built documentation site, where each model file is shown in full and the links to generated pages resolve. On GitHub the pages show `literalinclude` directives in place of the files in `docs/guide/example/`.

This guide starts a Weft project in a new git repository, writes a first model with the profile, checks and validates it, reports its traceability, and connects an agent to it. Every command and every model file the guide shows is run by `src/weft/test/test_guide.py`, which compares the output the guide quotes with the output of the command.

| Page | Content |
|---|---|
| This page | What Weft needs, and starting a project with `weft init` |
| [A first model](first-model.md) | Components, an interface, a requirement, its verification method, a `satisfy` claim, trace links, and a verification case, with `weft check` and `weft validate` after each step |
| [Committing and reporting](reporting.md) | `weft report`, the traceability matrix, the gap analysis, and `weft docs` |
| [Connecting an agent](agent.md) | The configuration an MCP client needs to start `weft mcp` |
| [Troubleshooting](troubleshooting.md) | The messages a first model meets, and what each one asks for |
| [Publishing model documentation](publishing-model-documentation.md) | The pages `weft docs` writes, on GitHub Pages or Read the Docs |

The [`weft.toml` reference](../weft-toml.md) lists every table and key of the configuration file.

## What Weft needs

Weft runs on Python 3.11 or later, in a git repository.

Weft reads SysML v2 with the sysml-toolkit bindings, the Python package `sysmlv2`. The bindings are not installed from PyPI, where the name `sysmlv2` belongs to an unrelated project (decision [0002](../decisions/0002-sysml-toolkit-for-parsing-and-checking.md)). `scripts/build_toolkit.py` in a checkout of [zwelz3/weft](https://github.com/zwelz3/weft) builds them from the pinned commit, as [CONTRIBUTING.md](../project/contributing.md) describes.

`weft mcp` needs the MCP Python SDK, which the extra `weft[mcp]` installs. Every other command runs without it.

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

`weft library install` checks out the SysML v2 standard library, at the commit the package pins, into a per-user directory. It is the only command that uses the network, and it is run once for each pinned commit. A command finds the library in `--library`, then in the environment variable `WEFT_SYSML_LIBRARY`, then in that directory.

`weft init` writes `weft.toml` in the working directory.

- `--base` is the IRI the project's elements are minted under. It is an absolute IRI that ends in `/` or `#`, in a namespace the project controls. Weft has no default base.
- `--repository` is the IRI of the project's repository. `weft report` and `weft docs` need it.
- `--profile` states that the model imports the `WeftProfile` library package, which the Weft package ships.
- `--sources` gives the patterns that select the model's files, relative to the directory of `weft.toml`. Without it the pattern is `*.sysml`, which selects the SysML files of that directory and none below it.

```{literalinclude} example/0-init/weft.toml
:language: toml
:caption: weft.toml (as weft init writes it)
```

`[branch.main]` records the branch `HEAD` names. A recorded ref is a branch or a tag whose committed model `weft report`, `weft docs`, and `weft validate REF` read. A command run in the project's directory, or in a directory below it, finds `weft.toml` without an option.
