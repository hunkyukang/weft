# Weft

Systems engineering has a practice, refined over decades, for deciding what a system must do and how its parts fit together before the system is built: requirements, interfaces, functional and physical architecture, verification, and the decisions and trade studies that connect them. Model-based systems engineering (MBSE) moves that practice from documents into models with explicit syntax and semantics that describe the system at a level of detail from which it can be reviewed, communicated, and built. In practice, the information an engineering effort produces is spread across documents, spreadsheets, tickets, and code, so it is recorded without being data that a tool can validate or trace.

Software development has structured processes of its own, and much software interfaces with systems it does not contain, such as the automobile it runs in or a payment endpoint it calls. The interfaces and requirements at that boundary are systems engineering information, defined on the other side of it and often available to the software team only as documents, so they are not data the project can check its code against. An agent that writes or changes the software needs them as context. When they reach the agent only through a prompt or a conversation, they are not reviewed or kept as a record, the code is not checked against them, and a later session starts without them.

Weft is a thought experiment and a working space for combining these domains: systems engineering practice, the models of MBSE, and the data-driven and agent-assisted ways software is built. It explores how to capture systems engineering information as reviewed model data and connect that data to the work that realizes it, and the design is iterated on in this repository. The principles come from systems engineering practice, which is older and broader than any one modeling tool or development workflow, and the design aims at one model that a team practicing MBSE, a software team building against an external system, and an agent that needs the design as context can each work from.

In the current design, the model holds requirements, interfaces, components, and actions, written as SysML v2 textual notation in git and linked to the decision records behind them. Weft derives RDF graphs from the model, links its elements to the tickets, commits, tests, decision records, and records in other systems that make up the rest of an engineering digital thread, and validates both the model and those links.

The project is in design. The design is made with adopters in view, and their role and the timing of adoption are not decided. The repository holds design documents, thread queries, and the `weft` package. The package derives the normative graph from sysml-toolkit's JSON. It exports a library package's classes and properties as OWL. It ships the profile package with its SHACL shapes. It derives the projection, the normative graph restated in the thread's draft vocabulary. It reads the F Prime dictionary, a test inventory, JUnit XML test results, and a snapshot of GitHub issues into graphs. A pytest plugin writes the test inventory of a pytest suite, and `weft sync issues` writes the issue snapshot. From a git checkout it derives each ref the configuration records, and builds a version holon for each ref, a source holon for each extraction, and the model holon that reaches them, with holonic. It renders the traceability matrix and the gap analysis of a ref, and compares two refs (`weft report`). It offers an agent the capture tools of an MCP service on a project's working tree, and `validate`, which runs the policy shapes over the working tree or a recorded ref (`weft mcp`). It runs an intent, a definition of the facts one task needs, over a recorded ref (`weft intent run` and `run_intent`, below): the one it ships, or one a project defines as an extension of Weft for its own validation. [docs/holons-and-intents.md](docs/holons-and-intents.md) explains holons, intents, and project intents to a reader new to all three. The derived shapes for instance data, further intents such as verification status, and the service's `lint` tool are planned.

## Workflows

The workflow likely to be exercised first is agent-assisted authoring. People describe an architecture, a component, an interface, or a requirement in natural language to an LLM agent, and the agent produces or edits SysML v2. The natural-language prompt is not stored; the reviewed model is the specification, and the reasons behind a modeling choice are kept in decision records linked to the elements they concern.

A team practicing MBSE that writes SysML v2 directly, and a software team that brings an external system's interfaces and requirements into the model, are intended to work from the same model and the same derived graphs.

From the model, Weft derives the following graphs:

| Graph | Content | Purpose |
|---|---|---|
| Normative graph | KerML-level elements and relationships, complete | Fidelity and round trip to textual notation |
| Projection | A small set of thread-level terms (component, interface, requirement, decision) | Linking and querying across systems |
| Exported ontology | OWL classes derived from SysML library packages, with BFO/CCO alignment through a profile | Reuse of domain definitions across models |
| Derived shapes | SHACL shapes generated from definitions and multiplicities | Validation of instance data held in other systems against the model |

Links to external artifacts use the OSLC link vocabulary (`oslc_rm:implementedBy`, `oslc_rm:validatedBy`, `oslc_rm:trackedBy`) and are validated with SHACL.

## Git for everyone, Flexo MMS for those who adopt it

Git is the record. Every core feature works on a git checkout without a server, and a team that runs [Flexo MMS](https://github.com/Open-MBEE/flexo-mms-layer1-service) gains shared, versioned, multi-project querying from a one-way mirror of its git history. [docs/decisions/0015-flexo-mirror-extension.md](docs/decisions/0015-flexo-mirror-extension.md) places the mirror in an optional extension in a separate repository, outside Weft's package, and that extension does not exist yet. [docs/decisions/0001-git-is-the-record.md](docs/decisions/0001-git-is-the-record.md) states the tiers and the reasons for them.

## Requirements

The package does not ship the SysML v2 standard library. `weft library install` fetches it with git into a per-user directory, and a person runs it once for each pinned library commit (every run makes a request), and `weft sync issues` reads GitHub's REST API. These two are the commands that make network requests. Every other command runs without network access once the library is installed: `weft report`, `weft docs`, `weft check`, `weft validate`, `weft intent run`, `weft init`, `weft library path`, and every tool of `weft mcp`. A command that needs the library, when no directory is given and none is installed, exits with an error that names `--library`, `WEFT_SYSML_LIBRARY`, and `weft library install`, and does not fetch it. When `--library` or `WEFT_SYSML_LIBRARY` names a path that is not a directory, the error names that path.

Each command that reads the library, except `weft mcp`, lets sysml-toolkit keep a prepared copy of it in a per-user cache directory, `~/.cache/sysmlv2` on Linux unless `XDG_CACHE_HOME` is set. The environment variable `SYSMLV2_CACHE_DIR` names another directory. `weft mcp` keeps the copy only when that variable is set ([MCP service](#mcp-service)).

## Starting a project

A project states its settings once, in `weft.toml`, and `weft` run inside the project needs no option (decision [0021](docs/decisions/0021-project-settings.md)). In a git repository that holds the model's SysML files:

```sh
weft library install
weft init --base https://example.org/pump/ --repository https://example.org/pump.git --profile
git add weft.toml "*.sysml" && git commit -m "Configure Weft"
weft report main
```

`weft library install` checks out the SysML v2 standard library at the pinned commit into a per-user directory. A command reads the library from `--library`, then from the environment variable `WEFT_SYSML_LIBRARY`, then from that directory. `weft library path`, which takes no option, prints the directory a command run without `--library` reads, and fails when there is none. A command refuses a directory when `ScalarValues.kerml` or `SysML.sysml`, two files of the library, is not in it or at most eight levels below it. `--deep-library-search`, or `WEFT_SYSML_LIBRARY_DEEP_SEARCH=1` in the environment, searches at every depth, and the command writes one line on standard error before it searches below the eighth level, because the search of a large directory can take minutes.

`weft init` writes `weft.toml` with the base and the repository it is given, a `[model]` table, and the current branch as the recorded ref marked current. It invents no base and does not write over an existing file. The `[model]` table's `sources` key lists the patterns that select the model's sources, relative to the project's root and `*.sysml` unless `--sources` is given, and its `profile` key states whether the model imports `WeftProfile`.

`weft report REF` renders the traceability matrix and the gap analysis of a recorded ref. Weft reads the files git tracks, so the configuration and the sources are committed first. Without `--configuration`, a command uses the `weft.toml` in the working directory or the nearest directory above it in the git working tree, and takes that file's directory as the project's root. `--configuration`, `--root`, `--sources`, `--library`, and `--profile` or `--no-profile` override what is found, and a recorded ref is derived with the `[model]` table of its own commit unless an option is given. A command reports every problem of the configuration in one run. `weft report` and `weft docs` derive every recorded ref. A recorded ref at whose commit the source patterns select no file holds no model, and the command skips it and writes one line on standard error, `weft: REF holds no model and was skipped: REASON`, where REF is the ref's full name and REASON names the commit, the root, and the patterns. When the ref the command is given, or the ref `--compare` names, holds no model, the command fails with the line `weft: REF holds no model: REASON`.

The [getting-started guide](docs/guide/index.md) builds a first model with the profile step by step, and every command and model fragment in it is run by `src/weft/test/test_guide.py`. `docs/weft-toml.md`, a page the documentation build generates from `weft.configuration.SCHEMA`, lists every table and key of `weft.toml`.

## Checking and validating

`weft check` and `weft validate` run the `check` and `validate` tools of the MCP service from the command line, without the MCP Python SDK. They take the project options `weft report` takes.

```sh
weft check
weft validate
weft validate main
```

`weft check [PATH ...]` checks the sources of the working tree with sysml-toolkit and the standard library, and writes one line per finding, `path:line:column: severity: message`. A path limits the findings written to that source, and every source is still checked. A path is read from the top level of the checkout, whatever the working directory is. The command reads each tracked file as it is in the working tree, not as it is staged, so a pre-commit hook that passes the staged files checks their working tree contents. When every finding is in a source outside the paths given, the command exits with 1, writes no finding, and names those sources on standard error. When every source parses, `weft check` also reports a requirement, requirement definition, concern, or concern definition whose declared short name an earlier one declares, when the configuration mints both under one base, because Weft mints both as one `requirement/{short name}` IRI. A requirement is minted under the base of its nearest library package, or the project's base when no library package owns it, so two library packages configured with one base, or a library package configured with the project's base, collide with each other or with the project's requirements. A library package with no configured base groups only its own requirements. When `--sources` and `--profile` or `--no-profile` give the model settings and the configuration is invalid or cannot be read, each library package groups only its own requirements, and the command writes one line on standard error, `weft: requirement short-name collisions were checked within each library package only, because the configuration could not be read: REASON`, where REASON gives the problems of the configuration. With `--json` the command writes the line too, and the key `notes` of the JSON output holds it as the output of the MCP `check` tool does: without `weft: `, and with the reason neither folded to one line nor escaped. `notes` is an empty list otherwise. Without those options the command reads the model settings from the configuration and cannot run (exit status 2). The finding is an `error` at the later declaration, of stage `context` and rule `weft-requirement-short-name`, and names both requirements; a derivation stops on the same finding. `weft validate [REF]` runs the profile's shapes and the project's policy shapes over the working tree, or over a recorded ref at its commit. It writes whether the validation passed, then the results by severity, each with its focus element by declared short name or qualified name, its message, and its shape when the shape has an IRI. An element without a name is named by what it is and the element it annotates, or the one that owns it when it annotates none, such as `Component metadata of CMP-1` or `RequirementUsage of Pumps`, and by its IRI when that element has no name either. When the element that owns it has a name and is not one it annotates, the owner follows in parentheses, as in `Component metadata of CMP-1, Pumps::valve (in BOX)`. A `value:` line is left out when the value is the focus element itself. `--json` gives the IRI and the value of every result. The line of a result names the element and gives the first line of the message, and `--json` gives the whole message. On standard output, `weft check` and `weft validate` write each source path, element name, message, shape, result path, value, and Info text that a project's files give as one line: a text of several lines is written as its first line, followed by its second when the first ends with a colon, and ` (and N more)` counts the lines left out. A line ends at a line feed, a carriage return, or a carriage return and a line feed, and at no other character. Each other control character but tab, each of the bidirectional controls U+061C, U+200E, U+200F, U+202A to U+202E, and U+2066 to U+2069, the line and paragraph separators U+2028 and U+2029, and each lone surrogate, is then escaped as on standard error (below), so no text from a project's files moves the cursor, changes the terminal's state, or reorders what a line shows. The zero-width joiner and non-joiner are written as they are. The Info results follow as holonic words them. When a typed node is the target of no shape, a last line, `Untargeted nodes (SEVERITY): N typed nodes are the target of no shape`, counts those nodes at the severity the shapes declare for them. Validation does not run SHACL rules. When the shapes hold an `sh:rule` value, the second line counts the distinct values and names the shapes that declare them by IRI: `SHACL rules not run: 1 sh:rule value, declared by SHAPE` for one value, and `SHACL rules not run: N sh:rule values, declared by SHAPE, ...` for more. A rule on a blank-node property shape is attributed to the named shape that holds the property shape. A blank shape that no named shape holds is left out of the names, and its rules are still counted, so the line can end after the count and name no shape. A Warning does not fail the validation. With `--json`, each command writes the output its tool returns, in the schema decision [0017](docs/decisions/0017-mcp-service.md) states. `weft validate --json` adds the key `rules_not_run`, `{"count": N, "shapes": [IRI, ...]}`, which the `validate` tool's output does not hold. `weft check --json` and `weft validate --json` add the key `warnings`, the warning lines the command wrote or would have written on standard error, in order, and an empty list when there are none or the command runs with `--traceback`. A line is in the key as the command words it, also where standard error is closed, a write fails, or the stream escapes a character it cannot encode. The key is the command's addition, and the tools' outputs do not hold it. A source git does not track is not read, and is named on standard error.

| Exit status | `weft check` | `weft validate` |
|---|---|---|
| 0 | The check has no finding | No result and no untargeted node is at Violation |
| 1 | The check has a finding, in a source the paths select or in another | A result or the untargeted nodes are at Violation |
| 2 | The command cannot run, without `--traceback`: its arguments, the configuration, the standard library, or a source is refused, the toolkit's bindings are not installed, or any other error stops it | The same, or the ref is not recorded |

`weft report`, `weft docs`, `weft init`, `weft library`, `weft sync issues`, and `weft mcp` exit with 0 on success and 1 on failure, and with 2 on arguments the command line does not accept. `weft intent run` does the same, and also exits with 1 when its run does not pass ([Intents](#intents)). A command that cannot run writes one line per problem on standard error and no traceback. While a command other than `weft mcp` runs, whether it passes or cannot run, each log record at WARNING or above of a dependency such as rdflib, pyshacl, or holonic is written to standard error as one line, `weft: LEVEL from LOGGER: MESSAGE`. LEVEL is `warning`, `error`, or `critical`, LOGGER is the name of the logger that logged the record, and MESSAGE is the record's message with its lines joined by spaces. Every other control character but tab, in the warning line and in each of Weft's own lines on standard error, is written as `\xNN`, a backslash, `x`, and its code in two lowercase hexadecimal digits, so ESC reads `\x1b`. Each of the bidirectional controls U+061C, U+200E, U+200F, U+202A to U+202E, and U+2066 to U+2069 in those lines, the line and paragraph separators U+2028 and U+2029, and each lone surrogate, which no encoding can write, is written as `\uNNNN`, a backslash, `u`, and its code in four lowercase hexadecimal digits, so RIGHT-TO-LEFT OVERRIDE reads `\u202e`. The lines argparse writes for arguments the command line does not accept are not escaped. The line holds no traceback. A command writes an identical line once however many times the warning occurred, so the line does not tell how many constraints, for example, gave it. A record below WARNING is not written, and neither is a record of Weft's own loggers, because the command states what Weft reports in its own lines. Python warnings are left to Python: the default warning filters show none of the deprecation warnings rdflib issues during a validation, and a warning shown through `-W` or `PYTHONWARNINGS` is written in Python's own form, on two lines. Nothing a dependency logs reaches standard output, and a warning does not change the exit status. pyshacl, for example, skips a constraint it cannot load and logs a warning, so `weft validate` can pass and write `weft: warning from pyshacl-validate: ConstraintLoadWarning: QualifiedValueShapeConstraintComponent can only be present on a PropertyShape, not a NodeShape. ...`. holonic's record that it does not run SHACL rules is written as a warning line too, beside the rules line on standard output. `weft --traceback COMMAND` raises the exception that stops the command in place of that line, so Python writes its traceback and the command exits with 1, and log records are handled as the dependencies and Python's defaults configure them, with their tracebacks and on several lines. A command whose reader closes standard output before the output is written exits with its cannot-run status and writes nothing, where the operating system reports the closed pipe as a broken pipe, as Linux and macOS do. A command that cannot write its output for another reason, such as a full disk, a standard output closed before the command starts, or a closed pipe Windows reports as another error, exits with its cannot-run status and writes the error as one line on standard error.

## Tests and issues of a Python project

The package registers a pytest plugin that does nothing unless `--weft-inventory` is given. With the option, pytest writes the test inventory the `test-inventory` adapter reads, one row per collected test, and `--collect-only` writes it without running a test:

```sh
pytest --collect-only -q --weft-inventory=trace/tests.csv
```

A test names the requirements it validates, by declared short name, with the `requirement` marker, which the plugin registers:

```python
@pytest.mark.requirement("SYS-001", "SYS-002")
def test_dry_mass(): ...
```

A test's identifier in the inventory is the one pytest's `--junitxml` report gives it (`pump.test_mass.test_dry_mass` for `pump/test_mass.py::test_dry_mass`), so the inventory and the `test-results` adapter name one test by one IRI. A run that pytest-xdist distributes is refused, and so is a run in which two tests have one identifier. A `test:` key in the model holds the node ID as pytest prints it, and reaches that test when the key kind states the form of its identifiers ([docs/graph-contract.md](docs/graph-contract.md), Identity of tests and commits across the model and the adapters; decision 0022):

```toml
[key-kind.test]
base = "https://example.org/pump-system/test/"
identifier = "pytest-node-id"
```

A `[source.<name>]` table with the adapter `test-results` names a JUnit XML report and the commit its run tested. `weft report` then shows, beside each test a requirement links to, whether the paired inventory holds it and its latest result with that commit, and lists the test keys that resolve to no inventoried test.

`weft sync issues` reads the state of every issue and pull request of one repository on github.com from GitHub's REST API. The repository is the one whose issues the `issue` key-kind base names (`https://github.com/{owner}/{name}/issues/`), so an issue's state is recorded only under the IRI the model's `issue:` keys resolve to. The command writes a snapshot to the path of each `[source.<name>]` table whose adapter is `issues` and whose key kind is `issue`, and the snapshot is committed with the model. It leaves a table that sets `at` alone, because `at` fixes the commit the table's file is read at. It makes network requests (see Requirements) and requests only URLs under `https://api.github.com/`, and it sends the token of `GITHUB_TOKEN` or `GH_TOKEN` when one is set:

```sh
weft sync issues
```

`weft report` then shows the state of each issue a requirement is tracked by, lists the issue keys that name no synchronized issue, and states the synchronization time. It reads the committed snapshot and makes no request (`queries/README.md`). A ref pairs with at most one issue snapshot whose key kind resolves to a given base, and a snapshot is read only under the base of its key kind, which is the base it was synchronized from.

A project whose issues are in another issue system writes the snapshot with its own synchronization step, in the same form, with keys such as `PROJ-123` in its `key` column. Its `[source.<name>]` table names the key kind of the model's keys for that system, and the report shows the state of each issue a key of that kind names:

```toml
[key-kind.ticket]
base = "https://tracker.example.org/browse/"

[source.tickets-main]
adapter = "issues"
path = "data/tickets.csv"
ref = "main"
kind = "ticket"
```

`docs/graph-contract.md` (Issue snapshots) states the snapshot's form.

## Model documentation

`weft docs REF --output DIR` writes the documentation of a recorded ref as Markdown pages a static site builder includes: an index, the traceability matrix and the gap analysis as `weft report REF` writes them, one page per package that lists each named element with its kind, short name, metadata, documentation, and links, and the PlantUML text of each of sysml-toolkit's tree, interconnection, state, action, sequence, and case views that the model has content for. It takes the project options `weft report` takes and reads the ref at its commit. The pages hold no date of the run and no hash of the commit they document, so a second run on an unchanged model changes no file, and pages committed with the model stay equal to it. A named element no package owns is listed on `unpackaged.md`. The file `.weft-docs` lists the pages a run wrote, and a later run removes a listed page it does not write and no other file. [docs/guide/publishing-model-documentation.md](docs/guide/publishing-model-documentation.md) states how another project publishes the pages on GitHub Pages or Read the Docs.

## Intents

An intent states the facts one task needs about one element, as a SHACL shape and one query per input. `weft intent run` runs an intent the configuration offers on a recorded ref and a focus element, given by its declared short name, its qualified name, or its IRI. This example needs the table `[intent.verification-task]` in `weft.toml` and a source of the adapter `dictionary`:

```sh
weft intent run verification-task main --focus SYS-001
```

`verification-task`, the intent Weft ships, needs a source of the adapter `dictionary` paired with the ref. In a project without one, every run fails with the Violation `The satisfying component defines no dictionary entry.` Such a project defines an intent of its own.

The command takes the project options `weft report` takes, and writes one JSON object with the fields of the MCP service's `run_intent`, without starting the service. It accepts `--json`, and writes that object with the option and without it. It exits with 0 when the run passes, and with 1 when a result is at Violation or the configuration closes an input the run reads. When the run cannot start, for example because the ref is not recorded, the command exits with 1, writes the error to standard error, and writes nothing to standard output. The agent of the run's provenance is `weft/` and the package's version. `weft.runner.run_in_checkout` makes the same run from Python.

A project defines intents of its own as extensions of Weft for its own validation, and they are not a part of Weft (decision [0010](docs/decisions/0010-model-holon.md), Project intents). The `intents` key of the `[project]` table names the directory that holds them, and an `[intent.<name>]` table offers one. `weft check`, `weft validate`, `weft report`, and `weft docs` read none of their definitions, a problem with one never stops a run of an intent Weft ships, and the project tests them with `weft intent run`. [docs/guide/project-intents.md](docs/guide/project-intents.md) defines, runs, and tests one, and [docs/holons-and-intents.md](docs/holons-and-intents.md) explains the concepts.

## MCP service

`weft mcp` serves the capture tools, `validate`, and the serve tools of decision [0017](docs/decisions/0017-mcp-service.md) to an agent over standard input and output. It needs the extra `mdd-weft[mcp]` ([docs/installation.md](docs/installation.md)). Started in a project, it takes no option. It takes the options `weft report` takes, without a ref, for a project that states no `[model]` table or whose `weft.toml` is below its root, as the F Prime stand-in's is:

```sh
weft mcp --root . --configuration models/fprime-comccsds/weft.toml \
  --sources "models/fprime-comccsds/*.sysml" --profile
```

A setting the command line does not give is read from the `[model]` table at each call.

The service offers `check`, `describe_element`, `list_members`, `apply_transformation`, `render_view`, `validate`, `list_intents`, and `run_intent`, with the input and output schemas decision 0017 states. While the derivation of the working tree fails, for example on a reference that does not resolve yet, `describe_element` still describes the element, gives `iri` and `trace_links` as `null`, and states the failure in `notes`. A specialization or typing target that does not resolve is left out of the description and named in `notes`. Each call reads the sources the index tracks from the working tree, except that `validate` given a recorded ref reads them at the ref's commit. `validate` runs the profile's shapes and the project's policy shapes over one version holon with holonic, and passes when no result and no untargeted node is at Violation. Only `apply_transformation` writes, and only to the sources it read, at their own paths: a source reached through a symbolic link refuses the call when it is read and when it is written. The service turns sysml-toolkit's library cache off unless `SYSMLV2_CACHE_DIR` is set, so by default it writes nothing outside the checkout. It does not commit, stage, or push, and makes no network request.

`list_intents` lists the intents the configuration offers, each with its origin (`shipped` or `project`) and the property shapes a run checks, and the recorded refs. `run_intent` runs one intent as `weft intent run` does. It derives every recorded ref from its commit, reads the configured source holons, and reads no source from the working tree. It returns the working holon's content as Turtle only when the run's validation has no result at Violation, and returns the run's provenance, which names the agent and the commit the ref resolved to. The agent is the client name and version the MCP client sends with each request, or, when a request carries none, the name and version the client sent when it connected. A client that sends neither, or sends the SDK's default name `mcp`, is refused.

Two departures from R9.1 of [docs/SPEC.md](docs/SPEC.md) are Provisional. Provisional ([zwelz3/weft#125](https://github.com/zwelz3/weft/issues/125)): a `check` finding's span ends where it starts, and `check` reports no unused private import, until the toolkit patch of #125 lands. Provisional ([zwelz3/weft#126](https://github.com/zwelz3/weft/issues/126)): `lint` is not offered until the toolkit patch of #126 lands.

## Related projects

| Project | Role for Weft |
|---|---|
| [sysml-toolkit](https://github.com/Open-MBEE/sysml-toolkit) | Rust parser, validator, and interchange library for SysML v2 and KerML, with Python bindings. Weft's dependency for parsing, well-formedness checking, and JSON interchange (decision 0002). |
| [OpenSysML](https://github.com/Open-MBEE/OpenSysML) | Go implementation that also executes actions and state machines. Not a dependency; behavioral execution is out of scope for now (see the open questions). |
| [flexo-mms-sysmlv2](https://github.com/Open-MBEE/flexo-mms-sysmlv2) | SysML v2 API service on Flexo MMS. The target of the optional mirror. |
| [holonic](https://github.com/zwelz3/holonic) | Four-graph holon substrate (interior, boundary, projection, context) over a quad store. Organizes the derived graphs and the sources they link to (decision 0003). |
| [specl](https://github.com/zwelz3/specl) | Markdown specification language with an RDF graph contract. Weft carries over its working rules on graph contracts and identity. |

## Environment

Weft is a Python library (decision 0004). The deployed quad store is Apache Jena Fuseki, and tier 0 runs on an in-memory rdflib store. Sources such as Excel workbooks and Teamwork Cloud reach the thread through adapters, each with its own ontology; no central ontology unifies them, and Weft links to them through holonic alignment holons and portals.

## Agent sessions

`.claude/handoff.md` carries an orchestrating session's notes across compaction and `/clear` (AGENTS.md rule 17). The hooks in `.claude/settings.json` run `.claude/hooks/handoff.py`, which rewrites the file's repository state from git and returns the file to the new context. Claude Code reads that settings file from the session's project directory, so a session started in a parent of this checkout runs none of its hooks. For such a session, the parent directory's `.claude/settings.json` repeats both hooks with the script's absolute path, `PreCompact` running `handoff.py precompact` and `SessionStart` with the matcher `compact|clear` running `handoff.py sessionstart`. A user-level hook does not serve, because it also fires in sessions started in this checkout (injecting the handoff twice) and in unrelated projects.

In a harness that runs none of these hooks, the agent runs `python .claude/hooks/handoff.py sessionstart` at the start of a session and after each compaction, and reads its output as the handoff. A harness whose hooks follow Claude Code's JSON protocol but ignore plain output, such as JCode (`~/.jcode/hooks.json`), calls the script with `sessionstart --json` from its `SessionStart` hook, which places the handoff in `hookSpecificOutput.additionalContext`. JCode 0.13 has no compaction event, so after a compaction in JCode the agent runs the script itself.

## Documents

- [zwelz3/weft#32](https://github.com/zwelz3/weft/issues/32), the project status issue, records the current state and open work.
- [docs/decisions/](docs/decisions/) holds the decision records, summarized in its README.
- [docs/plans/](docs/plans/) holds the plans and briefs behind the build issues.
- [docs/OPEN-QUESTIONS.md](docs/OPEN-QUESTIONS.md) lists the design questions that are not yet decided, with the current leaning for each.
- [docs/VERSIONS.md](docs/VERSIONS.md) records the version of each dependency and the commit it is pinned at.
- [CONTRIBUTING.md](CONTRIBUTING.md) describes the development environment, checks, and pull requests; [STYLE_GUIDE.md](STYLE_GUIDE.md) the code and prose style.

The documentation, with an API reference generated from the package, the `weft.toml` reference, and the pages `weft docs` writes for each model in `models/`, builds with `pixi run -e dev build_html_docs` and is published from `main` to GitHub Pages.

## License

Weft is licensed under the Apache License 2.0; the text is in [LICENSE](LICENSE).
