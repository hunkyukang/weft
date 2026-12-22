# A first model

The model on this page describes a thermostat: a sensor and a controller joined by one interface, one requirement, and the test that verifies it. Each step adds to the files of the step before, and `weft check` and `weft validate` run after each step.

## Components and an interface

```{literalinclude} example/1-architecture/thermostat.sysml
:language: sysml
:caption: thermostat.sysml
```

`private import WeftProfile::*;` makes the profile's stereotypes visible in the package. Every package that uses a stereotype or trace metadata needs this import.

`@Component` marks a part as a constituent of the system (decision [0005](../decisions/0005-component-stereotype.md)). Its `bearer` states what the part is: `material` for hardware, `information` for software or data, and `(material, information)` for a part that is both. A `@Component` with no `bearer` value is a Violation. The stereotype is placed on a part usage, or on a part definition, and then every usage typed by that definition is a component. A part definition that no part usage is typed by does not appear among the components of a report.

`@Interface` marks a port definition, an interface definition, a port usage, or an interface usage (decision [0006](../decisions/0006-interface-stereotype.md)).

The name in angle brackets, such as `<'CMP-1'>`, is the element's declared short name. An element that carries a stereotype needs one, and tests, issues, and reports name the element by it.

## Checking the model

Weft reads the files git tracks. A new file is added to the index before `weft check` reads it, and the message names the command that adds it:

```console
$ weft check
weft: no tracked file under <path> in the working tree at <path> matches ['*.sysml']; git does not track the files the patterns select: run `git add -- thermostat.sysml` in <path>
$ echo $?
2
$ git add weft.toml thermostat.sysml
$ weft check
```

`weft check` checks the sources of the working tree with sysml-toolkit and the standard library. It writes one line for each finding, `path:line:column: severity: message`, and writes nothing when the model has no finding. It exits with status 0 when the model has no finding, 1 when it has one, and 2 when the command cannot run.

## Validating the model

```console
$ weft validate
working tree: passed (health intact, conforms true)
Untargeted nodes (Info): <count> typed nodes are the target of no shape
```

`<count>` stands for a number that grows with the model. `weft validate` runs the profile's SHACL shapes, and the policy shapes `project.shapes` selects, over the working tree. `weft validate main` runs them over the recorded ref `main` at its commit. The first line names what was validated and whether it passed. The results follow, grouped by severity.

| Severity | Meaning | Fails the validation |
|---|---|---|
| Violation | The model breaks a rule of the profile or of the project's policy | Yes: `failed`, exit status 1 |
| Warning | The model is incomplete for the digital thread, for example a requirement that no verification case verifies | No |
| Info | Each result of a policy shape at Info severity. The last line, `Untargeted nodes (Info)`, counts the typed nodes of the graph that no shape targets | No |

`health` is `intact` with no result, `weakened` with a Warning, and `compromised` with a Violation. `conforms` is false when any result exists, a Warning included, so `passed` and not `conforms` states whether the validation passed. The exit status is 0 when it passed, 1 when it failed, and 2 when the command cannot run.

## A requirement

```{literalinclude} example/2-requirement/requirements.sysml
:language: sysml
:caption: requirements.sysml
```

The `doc` comment is the requirement's text. The short name `REQ-1` identifies the requirement: its IRI is `https://example.org/thermostat/requirement/REQ-1`, and a test or an issue refers to it by that name. The IRI of an element that is not a requirement or a concern, such as a component or a verification case, comes from sysml-toolkit's identifier of the element, and so does the IRI of a requirement with no short name. That identifier changes when the element's source file is renamed or moved to another directory.

```console
$ weft check
weft: requirements.sysml is not tracked by git and was not read
$ git add requirements.sysml
$ weft validate
working tree: passed (health weakened, conforms false)
Warning (2)
  REQ-1: No verification case verifies the requirement.
    shape: https://example.org/weft/shapes#RequirementVerificationCaseShape
  REQ-1: A requirement has no verification method.
    shape: https://example.org/weft/shapes#RequirementVerificationMethodShape
...
```

Each result names its focus element by declared short name, then its message, then the shape that produced it. A result that concerns one property of the element has a `path:` line that holds the property, and one that concerns one value other than the element itself a `value:` line that holds the value. An element without a name is named by what it is and the element it annotates, or the one that owns it when it annotates none, and by its IRI when that element has no name either. When the owner has a name and is not an element it annotates, the owner follows in parentheses, as in `Component metadata of CMP-1 (in BOX)`. What it is reads `Component metadata of CMP-1` for a metadata usage of the profile's `Component`, `MetadataUsage of REQ-1` for one whose definition is in the standard library, such as `VerificationMethod`, and the metaclass for every other element, such as `RequirementUsage of ThermostatRequirements`. `weft validate --json` gives the IRI of every element. The two Warnings state what the requirement lacks for the thread, and the next two steps supply it.

## A verification method, a satisfy claim, and trace links

```{literalinclude} example/3-traced/requirements.sysml
:language: sysml
:caption: requirements.sysml
```

`@VerificationMethod` states how the requirement is verified: `inspect`, `analyze`, `demo`, or `test`. `VerificationMethod` and `VerificationMethodKind` are in the standard library package `VerificationCases`, which the package imports.

`satisfy holdTemperature by unit.controller;` claims that the controller satisfies the requirement. The report lists the claim with the verdict sysml-toolkit gives it. The verdict is `undecided` for a requirement that states no constraint the toolkit can evaluate.

`@TraceLinks` links the element to artifacts outside the model (decision [0013](../decisions/0013-trace-metadata.md)). Each value is a key of the form `kind:identifier`.

| Feature | Links the element to | Key in this model |
|---|---|---|
| `trackedBy` | An issue | `issue:1` |
| `implementedBy` | A commit | none |
| `validatedBy` | A test | `test:tests/test_control.py::test_hold` |
| `decidedBy` | A decision record | `decision:0001` |

A key resolves to an IRI under the base `weft.toml` gives its kind. A key whose kind has no base stops the derivation:

```console
$ weft validate
weft: key-kind."issue".base is not set; trace keys of kind 'issue' resolve to no IRI
$ echo $?
2
```

```{literalinclude} example/3-traced/key-kinds.toml
:language: toml
:caption: weft.toml (append)
```

A kind is any name that matches `[A-Za-z][A-Za-z0-9_-]*`, and the project chooses its kinds and their bases. With these bases, the key `issue:1` resolves to `https://example.org/thermostat/issues/1`. The `commit` kind is not used by a key of this model; a test result names the commit its run tested by it, on [Tests, results, and issues](tests-and-issues.md). `identifier = "pytest-node-id"` states that the keys of the `test` kind hold pytest node IDs, as pytest prints them: the key `test:tests/test_control.py::test_hold` resolves to the IRI of the identifier pytest's JUnit XML report gives the test, `tests.test_control.test_hold`, under the base (decision [0022](../decisions/0022-test-results-and-test-identifiers.md)). A report labels the link by that identifier.

```console
$ weft validate
working tree: passed (health weakened, conforms false)
Warning (1)
  REQ-1: No verification case verifies the requirement.
    shape: https://example.org/weft/shapes#RequirementVerificationCaseShape
...
```

A `validatedBy` link to a test does not make the test a verification case. The Warning stays until a verification case verifies the requirement.

## A verification case

```{literalinclude} example/4-verified/requirements.sysml
:language: sysml
:caption: requirements.sysml
```

The `verify` in the objective of `HoldTest` states that the case verifies `REQ-1`. The `@TraceLinks` metadata on the case names the test that carries the case out (decision [0018](../decisions/0018-verification-case-subject-and-tests.md)).

```console
$ weft check
$ weft validate
working tree: passed (health intact, conforms true)
Untargeted nodes (Info): <count> typed nodes are the target of no shape
```
