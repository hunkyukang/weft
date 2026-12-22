# Connecting an agent

`weft mcp` serves a project to an agent over the Model Context Protocol (MCP), on standard input and output (decision [0017](../decisions/0017-mcp-service.md)). It needs the extra `mdd-weft[mcp]`. An MCP client starts the server as a child process, so the client's configuration names the command and its arguments.

Most clients read a JSON object of this form, under a key such as `mcpServers`:

```json
{
  "mcpServers": {
    "weft": {
      "command": "weft",
      "args": ["mcp", "--configuration", "/path/to/thermostat/weft.toml"]
    }
  }
}
```

- `command` is the `weft` executable. A client that does not start in the environment Weft is installed in needs the executable's absolute path, such as `/path/to/venv/bin/weft`.
- `--configuration` names the project's `weft.toml` by an absolute path, so the server does not depend on the directory the client starts it in. The project's root is that file's directory. A client that starts the server in the project's directory needs only `["mcp"]`.
- The server finds the standard library as every command does. A client that passes environment variables to the server can set `WEFT_SYSML_LIBRARY`, and `--library` in `args` names the directory directly. The library is in that directory or at most eight levels below it, and [the installation page](../installation.md) states how to search deeper.
- `SYSMLV2_CACHE_DIR`, set in the same way to a directory, lets sysml-toolkit keep its prepared copy of the standard library there. Without it the server keeps no copy, writes nothing outside the checkout, and prepares the library again in each call that reads the model. Measured on one small model of three packages ([zwelz3/weft#237](https://github.com/zwelz3/weft/issues/237)), `validate` then takes about 8 seconds where `weft validate` takes about 2, `check` about 3 where `weft check` takes under 1, and `describe_element` about 7. In one measurement on this guide's project, setting the variable shortened a `validate` call from about 6 seconds to about 1.

The client's documentation states the file this object belongs in and the key it is nested under.

## What the agent can call

| Tool | What it does |
|---|---|
| `check` | Checks the working tree's sources, as `weft check` does |
| `describe_element` | Describes one element: its metaclass, names, site in the sources, specializations, IRI, and trace links |
| `list_members` | Lists the members of a package or a definition |
| `apply_transformation` | Renames an element, inserts or removes a member, or extracts a definition, and writes the edited sources |
| `render_view` | Renders a view of the model as PlantUML text |
| `validate` | Runs the shapes over the working tree or a recorded ref, as `weft validate` does |
| `list_intents` | Lists the intents `weft.toml` offers and the recorded refs |
| `run_intent` | Runs one intent on a recorded ref and a focus element, as `weft intent run` does |

[Holons and intents](../holons-and-intents.md) explains what an intent is, what a run of one returns, and how to read its definition.

`list_intents` and `run_intent` offer only the intents that `weft.toml` names, each in an `[intent.<name>]` table. The table can be empty, as `[intent.test-evidence]` is on [Defining an intent](project-intents.md). Without such a table, `list_intents` returns no intent and `run_intent` refuses every name.

Weft ships one intent, `verification-task`, which the table `[intent.verification-task]` offers. It needs a dictionary source, a `[source.<name>]` table whose adapter is `dictionary` and whose `ref` is the ref of the run, because it requires a dictionary entry that the component satisfying the requirement defines. In a project without one, as in this guide's, every run returns no content and the Violation `The satisfying component defines no dictionary entry.` Such a project [defines an intent of its own](project-intents.md) that requires only the facts it holds.

`run_intent`, and `validate` given a recorded ref, read the model at the ref's commit, so they do not see an edit that is not committed. The other calls that read the model read the sources the index tracks from the working tree, so the agent sees an edit there as soon as the file is saved. Only `apply_transformation` writes, and only to the sources it read. The server does not commit, stage, or push, and makes no network request.

The agent's working loop is the one this guide follows by hand: edit a source, call `check`, call `validate`, and repeat until `validate` passes. A person commits the result, and `weft report` reads the commit.
