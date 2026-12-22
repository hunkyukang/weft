# Defining an intent

An intent states the facts one task needs about one element, and a run collects them from a recorded ref and checks that none is missing. A project defines intents of its own as extensions of Weft for its own validation. They are not a part of Weft: `weft check`, `weft validate`, `weft report`, and `weft docs` do not run them, and the project tests them itself. [Holons and intents](../holons-and-intents.md) explains the concepts and the parts of a definition.

This page defines the intent `test-evidence`, which collects a requirement's text, the tests that validate it, and their outcomes.

## Writing the definition

The definition has a directory named after the intent, and its queries are in the directory `queries` beside it. `intent.toml` connects the parts:

```{literalinclude} example/6-intent/intents/test-evidence/intent.toml
:language: toml
:caption: intents/test-evidence/intent.toml
```

`contract` states the version of the [graph contract](../graph-contract.md) the shape and the queries are written against. `version` names the query that reads the model at the selected ref. `[sources]` names one query for each adapter whose files the intent reads. A string names a file of the project's `queries` directory, and `{ shipped = "test-inventory.rq" }` names a query Weft ships.

The shape states each fact as a path from the requirement:

```{literalinclude} example/6-intent/intents/test-evidence/shape.ttl
:language: turtle
:caption: intents/test-evidence/shape.ttl
```

The shape graph's IRI is the project's base followed by `intent/test-evidence`, and each shape's IRI continues it with `/` and a name. `TestNameShape` requires a test that the inventory holds. `OutcomeShape` is a Warning, so a requirement whose tests have no result yet still passes. `TextShape` requires nothing and adds the text to what a run returns.

One query reads the requirements of the model, and one reads the results of the test reports:

```{literalinclude} example/6-intent/intents/queries/validated-requirement.rq
:language: sparql
:caption: intents/queries/validated-requirement.rq
```

```{literalinclude} example/6-intent/intents/queries/results.rq
:language: sparql
:caption: intents/queries/results.rq
```

A query copies the triples of its whole input that the shape names, and the shape's paths select those of the focus element. A query file holds no comment.

A query may keep a part of its input, with a `FILTER` or a triple pattern that names a value, such as the results whose outcome is `passed`. Each test report is an input of its own, so a query does not compare two reports. A shape that requires a passed result of a test is therefore satisfied by an earlier report after a later report holds a failure of that test. `weft report` shows the latest result of each test, and an intent that asks whether a test passes does not replace it.

Every property in the path of a property shape at Violation severity must be in the `CONSTRUCT` part of one of the intent's queries, and Weft refuses the intent when one is not. A shape that states no `sh:severity` is at Violation severity. Here `TestNameShape` requires `oslc_rm:validatedBy`, which `validated-requirement.rq` constructs, and `tst:name`, which the shipped `test-inventory.rq` constructs. [The rules a definition must meet](../holons-and-intents.md#the-rules-a-definition-must-meet) lists the other rules.

## Offering the intent

`weft.toml` gains the key `intents`, which names the directory as a path from the top level of the repository, and a table that offers the intent. The rest of the file is as the earlier pages left it:

```{literalinclude} example/6-intent/weft.toml
:language: toml
:caption: weft.toml
```

Weft reads the definition and the two settings from the working tree, and git must track each file of the definition:

```console
$ git add weft.toml intents
```

## Running the intent

`weft intent run` takes the intent, a recorded ref, and the focus element by its short name, its qualified name, or its IRI:

```console
$ weft intent run test-evidence main --focus REQ-1
{
  "intent": "test-evidence",
  "origin": "project",
  "ref": "refs/heads/main",
  "commit": "<results-commit>",
...
  "passed": true,
  "health": "intact",
  "findings": [],
...
  "denial": null
}
$ git commit -m "Add the test evidence intent"
```

The command writes one JSON object with the fields of the `run_intent` tool of `weft mcp`, with the option `--json` and without it. `content` holds the facts as Turtle: the requirement's text, the name of its test, and the outcome `passed`. `provenance` records what the run read: the commits of the ref and of each source, the agent, which is `weft/` followed by the package's version, and whether a file of the definition differs from the commit `HEAD` names. In this run the definition is staged and not committed, so it differs. The model is read at the commit `main` names, so the run does not see an edit of the model that is not committed.

The command takes the project options `weft report` takes. It derives every recorded ref, so a ref that holds no model or whose model does not derive stops every run ([zwelz3/weft#232](https://github.com/zwelz3/weft/issues/232)). `weft report` and `weft docs` skip a ref that holds no model.

## Testing the intent

A run on an element that holds every required fact shows that the shape can be satisfied. A run on an element that lacks one shows that the message names the gap. A requirement that no test validates is added in a commit of its own, which is removed at the end of this section:

```{literalinclude} example/6-intent/setpoint.sysml
:language: sysml
:caption: setpoint.sysml
```

```console
$ git add setpoint.sysml
$ git commit -m "Add a requirement with no test"
$ weft intent run test-evidence main --focus REQ-2
{
...
  "passed": false,
  "health": "compromised",
  "findings": [
...
      "severity": "Violation",
      "shape": "https://example.org/thermostat/intent/test-evidence/TestNameShape",
      "focus_node": "https://example.org/thermostat/requirement/REQ-2",
      "path": "<http://open-services.net/ns/rm#validatedBy>/<https://example.org/weft/test-vocab#name>",
      "message": "No inventoried test validates the requirement."
...
  "content": null,
...
$ echo $?
1
$ git reset --hard HEAD~1
```

The path of a finding states which fact is absent, and its message is the `sh:message` of the shape. The findings also hold the Warning of `OutcomeShape`, and `content` is `null`, so an incomplete collection is not mistaken for a complete one.

| Exit status | Meaning |
|---|---|
| 0 | The run passed. A Warning does not fail a run |
| 1, with a JSON object on standard output | A finding is a Violation, or the run was denied because the intent's `closed` key in `weft.toml` closes an input |
| 1, with nothing on standard output | The run did not start, and standard error holds the reason |
| 2 | The command line lacks an argument or holds one the command does not take |

A definition that breaks a rule stops the run before it starts, and so does a focus that names no element of the ref:

```console
$ weft intent run test-evidence main --focus REQ-2
weft: 'REQ-2' is not the declared short name or qualified name of an element of refs/heads/main, nor the IRI of one
$ echo $?
1
```

`weft.runner.run_in_checkout` makes the same run from Python and raises the error the command writes. A project's test suite can call it:

```{literalinclude} example/6-intent/tests/test_intents.py
:language: python
:caption: tests/test_intents.py
```

```console
$ pytest -q tests/test_intents.py
...
$ git add tests/test_intents.py
$ git commit -m "Test the test evidence intent"
```

A CI job that runs the test or the command needs the sysml-toolkit bindings, the standard library, and the commit of every ref `weft.toml` records.

## Changing the intent and Weft

Weft reads the intent when the installed graph contract has the major and minor version `contract` states and a patch version that is not earlier. A release of Weft that increments the contract's minor version therefore refuses the intent until the project has read the contract's [list of changes](../graph-contract.md#versioning-of-the-contract), changed what they require, and stated the new version. A project that defines intents pins the Weft release it installs.

A problem with a project's own intents never stops a run of an intent Weft ships, nor `weft check` or `weft validate`. A malformed definition fails its own runs and the `list_intents` tool, and no other intent's run. An `[intent.<name>]` table that names neither an intent Weft ships nor a directory of the project's is refused by the runs of the project's intents, by `list_intents`, and by `weft report` and `weft docs`, and it does not refuse a run of an intent Weft ships while the `intents` key is set. Without the key, every run refuses such a table.
