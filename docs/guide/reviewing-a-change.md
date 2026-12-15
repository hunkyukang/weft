# Reviewing a change to a model

A change to a model reaches a reviewer as a branch, often the head of a pull request. A text diff of its SysML files shows which lines changed. Weft adds what the change does to the thread: which requirements are new, removed, or changed, which claims and links they gained or lost, and which gaps opened or closed. This page reviews a branch of the guide's project in ten steps, in the order a reviewer takes them.

The branch `sensor-range` adds a requirement on the sensor in a new file and tightens the tolerance of `REQ-1`. Its author writes the two files shown below into the project, where `requirements.sysml` replaces the existing file, and makes the branch from `main` with these commands:

```console
$ git switch -c sensor-range
```

```{literalinclude} example/6-review/sensor.sysml
:language: sysml
:caption: sensor.sysml
```

```{literalinclude} example/6-review/requirements.sysml
:language: sysml
:caption: requirements.sysml
```

```console
$ git add sensor.sysml requirements.sysml
$ git commit -m "Add the sensor's range and tighten the hold tolerance"
$ git switch main
```

## 1. The two refs under review

The reviewer checks out the head, because `weft check` reads only the working tree. In a clone of a shared repository the branch is fetched first (`git fetch origin sensor-range`). A recorded branch that has no local branch resolves to `refs/remotes/origin/<name>`.

```console
$ git switch sensor-range
$ git rev-parse main
<base-commit>
$ git rev-parse sensor-range
<head-commit>
```

The base is the commit the change is merged into, and the head is the commit under review. A finding names the head's hash, because a later push changes the commit under review.

`weft report`, `weft validate REF`, and `weft docs` accept only a recorded ref, and the branch under review is not one. The reviewer records it in the working tree's `weft.toml` and does not commit the table:

```{literalinclude} example/6-review/branch.toml
:language: toml
:caption: weft.toml (append)
```

The list of recorded refs is read from the working tree. Every other setting a ref is derived with is read from the `weft.toml` that the ref's commit holds. The source holons the ref pairs with are among those settings.

`weft report` and `weft docs` derive every recorded ref, the one they render and the others. A recorded ref whose commit holds no model, such as `main` before a first model merges, therefore stops them with `no file at <commit> ... matches`. Until that merge, the reviewer records the head in place of the base. The head's table is then the one marked `current`. The review compares nothing.

## 2. Well-formedness

```console
$ weft check
```

`weft check` runs sysml-toolkit's checks on the head's sources and writes nothing when the model has no finding. Each finding is `path:line:column: severity: message`. An `error` is a sentence the toolkit cannot parse. A `warning` such as `unresolved reference` is a name the model uses and does not import or declare, and it stops every later command. A change with any finding goes back to its author. [Troubleshooting](troubleshooting.md) gives the cause of each message a first model meets.

## 3. Profile and project shapes

```console
$ weft validate main
main at <base-commit>: passed (health intact, conforms true)
Untargeted nodes (Info): <count> typed nodes are the target of no shape
$ weft validate sensor-range
sensor-range at <head-commit>: passed (health weakened, conforms false)
Warning (1)
  REQ-2: No verification case verifies the requirement.
    shape: https://example.org/weft/shapes#RequirementVerificationCaseShape
Untargeted nodes (Info): <count> typed nodes are the target of no shape
```

`weft validate REF` validates the committed model of the ref, which is what merges. A Violation fails the validation and blocks the change. A Warning states what the thread lacks and passes. The results to read are those the head has and the base does not: here the change adds one Warning, for `REQ-2`.

A Warning is expected while the work it names is open. A requirement with no verification case is expected in a draft, before its test exists. A requirement with no verification method is expected only when the method is still undecided. The reviewer decides whether the change was meant to close the Warning, and whether the project accepts it at the head's maturity.

## 4. The traceability of the head

```console
$ weft report sensor-range
...
| REQ-2 | measureRange | The sensor shall measure from 5 °C to 35 °C. | test | none | none | CMP-1 | none | [issue:2](<https://example.org/thermostat/issues/2>) (trackedBy) | none | none |
...
| Requirements with no verification case | 1 | REQ-2 |
| Requirements with the method test and no traced test | 1 | REQ-2 |
...
| Components no requirement concerns | 0 | none |
...
```

The matrix has one row for each requirement, and the reviewer reads each row the change touches from left to right:

- Text: the requirement says what the change means it to say, as one testable statement.
- Satisfied by: each element is one that can carry the requirement, and `undecided` is the verdict of a claim that sysml-toolkit's `verify` does not decide. When every claim is undecided, the report states the verdict once below the matrix and not in the column.
- Verification cases and Tests: each case and each test is one that exercises this requirement.
- Issues and Commits: each key names the work item and the commits of this requirement.

| Gap | Question for the reviewer |
|---|---|
| Requirements with no satisfying element | Is the requirement allocated to a design yet, or is it waiting on one? |
| Requirements with no verification case | Is the verification planned in a later change, or missing from this one? |
| Requirements with the method test and no traced test | Does the test exist under another name, or is it still to be written? |
| Requirements with no issue | Is the work tracked somewhere the model does not name? |
| Components no requirement concerns | Is the component needed, or is a requirement on it missing? |
| Derivations with no original end | Which requirement is the derived one derived from? |
| Satisfy claims verify reports as violated | Is the design wrong, or the requirement's constraint? |
| Issue keys that resolve to no synchronized issue | Does the key name an issue that was renamed or removed? Listed only for a ref paired with an issue snapshot. |
| Test keys that resolve to no inventoried test | Does the key name a test that was renamed or removed? Listed only for a ref paired with a test inventory. |
| Requirements with another gap whose every issue is closed | Was the issue closed with its work undone? |

## 5. What the change does to the thread

```console
$ weft report sensor-range --compare main
...
# Comparison of refs/heads/main with refs/heads/sensor-range

From commit `<base-commit>` to commit `<head-commit>`.
...
| new | REQ-2 | |
| changed | REQ-1 | Text: +The thermostat shall hold the room within 0.5 K of the setpoint., -The thermostat shall hold the room within 1 K of the setpoint.<br>Tests: +test:tests.test_control.test_hold (validatedBy, passed at [<short-hash>](<https://example.org/thermostat/commits/<tested-commit>>)), -tests.test_control.test_hold (tag, passed at [<short-hash>](<https://example.org/thermostat/commits/<tested-commit>>)), -tests.test_control.test_hold (validatedBy, inventoried, passed at [<short-hash>](<https://example.org/thermostat/commits/<tested-commit>>)) |
...
| changed | CMP-1 | Satisfies: +REQ-2 |
...
| new | Requirements with no verification case | REQ-2 |
| new | Requirements with the method test and no traced test | REQ-2 |
| closed | Components no requirement concerns | CMP-1 |
```

`--compare REF` appends the comparison to the report of the head. Requirements and components are `new`, `removed`, or `changed`, and a changed one lists each column whose values differ, with `+` for a value the head adds and `-` for one it drops. Gaps are `new` or `closed`. A changed Text is the line to read most closely, because it changes what every claim and test of the requirement answers to. `weft report sensor-range --compare main --json` holds the same comparison under `comparison`, with the rows of both refs.

The Tests change of `REQ-1` comes from evidence and not from the model. The head's committed `weft.toml` pairs the test inventory with `main` only, so the head's report reads no inventory. The comparison then lists the inventoried tests as dropped and the bare key as added. A Tests change in a comparison is checked against the text diff before it counts as a finding. The behavior is a known defect (zwelz3/weft#188).

The comparison covers requirements, components, and gaps. A change to ports, interfaces, or connections, or to the documentation of an element that is not a requirement, shows only in the text diff, `git diff main sensor-range`, which the reviewer reads as well (zwelz3/weft#188).

## 6. Pages of the head

```console
$ weft docs sensor-range --output review/head
wrote 7 pages of refs/heads/sensor-range to review/head
```

`review/head/index.md` lists the packages and the count of each gap, and each page of `review/head/packages/` lists the elements of one package with their metadata, documentation, and links. `views.md` holds the PlantUML text of the head's views. A reviewer reads the package pages the change touches, here `SensorRequirements.md` and `ThermostatRequirements.md`. The same command with `main` and another directory gives the base's pages for a side-by-side reading.

## 7. Test results and issues

A test of a requirement is shown with its latest result, such as `passed at <short-hash>`, from the JUnit XML reports the project names ([Tests, results, and issues](tests-and-issues.md)). A result names the commit its run tested, which is often older than the head. A result at an older commit does not show that the test passes at the head. `no result` states that no report holds a result for a test the model or the inventory names: the test has not run in a reported run, or it was renamed. `none` in the Tests column states that the model traces no test to the requirement.

A project that keeps an issue snapshot reads the state of each issue in the Issues column. A report reads the snapshot that the ref's commit holds. A snapshot that `weft sync issues` writes in the reviewer's working tree therefore changes no report of the head until it is committed on that ref. The snapshot pairs with a ref as the inventory does, so the head reads it only when its committed `weft.toml` pairs it with the head.

## 8. Questions to the model through an agent

`weft mcp` serves the head's working tree to an agent ([Connecting an agent](agent.md)). An agent can describe an element and its trace links, list the members of a package, render a view, and validate a recorded ref, which answers a question such as "which components does `REQ-2` reach" without reading the files. The reviewer checks an agent's answer against the report before recording it as a finding.

## 9. What Weft does not check

Every step above checks that the thread is complete and consistent. None of them checks that it is right. The reviewer reads these by eye:

- The text of each new or changed requirement states the need, in one testable sentence, and agrees with its parent.
- Each `satisfy` claim is true of the design: the element can meet the requirement.
- Each verification case and each traced test exercises the requirement it names, and its pass criterion is the requirement's.
- Each verification method is the one the requirement can be verified by.
- Each trace key names the right issue, commit, test, or decision record.
- The modeling choices: the package a requirement is placed in, what is a component and what its bearer is, and what is a definition and what a usage.

## 10. The outcome

The review's findings go on the pull request, each naming the element by its short name and the head's commit. The reason for a modeling choice the review settles goes into a decision record linked to the elements it concerns, and not into the model's `doc` text or the pull request alone. A prompt or a review thread is not kept as specification.

The reviewer then removes the uncommitted table and returns to the base:

```console
$ git checkout -- weft.toml
$ git switch main
```
