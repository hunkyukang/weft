# Committing and reporting

`weft check` and `weft validate` read the working tree. `weft report` and `weft docs` read commits: each renders a recorded ref at the commit the ref resolves to.

## Committing the model

Before the first commit the branch `main` names no commit, and the report fails:

```console
$ weft report main
weft: no commit in <path> is named refs/heads/main or refs/remotes/origin/main
$ echo $?
1
$ git add weft.toml thermostat.sysml requirements.sysml
$ git commit -m "Add the thermostat model"
```

An edit that is not committed does not reach a report. `git commit` needs the identity git is configured with (`user.name` and `user.email`). `git add` followed by an edit commits the file as it was when it was added, so the files are added again after the last edit, as above.

## The traceability matrix

```console
$ weft report main
# Traceability of refs/heads/main
...
| REQ-1 | holdTemperature | The thermostat shall hold the room within 1 K of the setpoint. | test | none | none | CMP-2 | VER-1 | [issue:1](<https://example.org/thermostat/issues/1>) (trackedBy) | none | [test:tests.test_control.test_hold](<https://example.org/thermostat/tests/tests%2Etest_control%2Etest_hold>) (validatedBy) |

The verdict of every satisfy claim is `undecided`.
...
```

The report is Markdown. `weft report main --json` writes the same content as JSON. The JSON gives an issue's state under `state`, and the reason under `state_reason` when the snapshot gives one. The matrix has one row for each requirement, and these columns:

| Column | Content |
|---|---|
| Requirement | The requirement's short name, or its qualified name when it has none |
| Name | The declared name; the column is left out when no requirement has one |
| Text | The `doc` text |
| Method | The verification methods the model states |
| Status | The `status` of the requirement's `Implementation` metadata; the column is left out when no requirement has one |
| Constrains | Each usage the `constrains` of the requirement's `Implementation` metadata names; the column is left out when no requirement constrains one |
| Parent | The requirement that owns it |
| Derived | The requirements derived from it |
| Satisfied by (verdict) | Each element a `satisfy` claim names, with the claim's verdict. When every verdict is `undecided`, the column is headed `Satisfied by`, and one sentence below the matrix states the verdict |
| Verification cases | Each verification case whose objective verifies it |
| Issues | Each `trackedBy` target, with its state when the ref is paired with an issue snapshot |
| Commits | Each `implementedBy` target |
| Tests | Each `validatedBy` target, and each test a test inventory tags with the requirement, with its inventory state and its latest result when the project has those sources |

A trace key whose target no source holon names is written as the key, linked to the IRI it resolves to. A cell that holds `none` is a link the model does not state. The Components table that follows the matrix lists each part usage stereotyped as a component, and each element a `satisfy` claim names, with the requirements it satisfies. A usage that a requirement's `Implementation` metadata constrains is also listed, and a `Constrained by` column lists the requirements that constrain each component; the column is left out when no requirement constrains one. A `Dictionary rows` column lists the entries of a dictionary source that each component defines, and is left out when no component defines one.

## The gap analysis

The gap analysis counts what the thread lacks, and lists the entries of each kind:

```console
$ weft report main
...
| Requirements with no satisfying element | 0 | none |
| Requirements with no verification case | 0 | none |
| Requirements with the method test and no traced test | 0 | none |
| Requirements with no issue | 0 | none |
| Components no requirement concerns | 1 | CMP-1 |
...
```

| Gap | Closed by |
|---|---|
| Requirements with no satisfying element | A `satisfy` claim on the requirement, or on a requirement that owns it; a status of `'not-started'` or `'in-progress'` moves the requirement to `Requirements not built, by constrained usage` |
| Requirements with no verification case | A verification case whose objective holds `verify` of the requirement |
| Requirements with the method test and no traced test | A `validatedBy` key on the requirement |
| Requirements with no issue | A `trackedBy` key on the requirement |
| Components no requirement concerns | A `satisfy` claim that names the component, or a requirement whose `Implementation` metadata constrains it |
| Derivations with no original end | An `#original` end on the derivation connection |
| Satisfy claims verify reports as violated | A change to the model or to the requirement's constraint, so that the constraint holds |
| Test keys that resolve to no inventoried test | A test the paired test inventory holds, for each `validatedBy` key; listed only for a ref paired with a test inventory |
| Issue keys that resolve to no synchronized issue | An issue the paired issue snapshot holds, for each `trackedBy` key; listed only for a ref paired with an issue snapshot |
| Requirements with another gap whose every issue is closed | Work on the gap, or an open issue; listed only for a ref paired with an issue snapshot |
| Requirements not built, by constrained usage | A status of `implemented` or `verified`; listed only for a ref whose model states a status or a constrained usage |
| Built requirements with no traced test | A test in the requirement's Tests column; listed only for a ref whose model states a status or a constrained usage |

The sensor `CMP-1` is listed because no requirement of this model is satisfied by it. The gap analysis reports the gap and does not fail a command.

## Comparing two refs

`weft report main --compare REF` adds what differs between two recorded refs, such as a tag that records a baseline and the current branch. Both are recorded in `weft.toml`: a tag in a `[tag.<name>]` table whose `commit` is the full hash of the commit the tag names, and a branch in a `[branch.<name>]` table, which can be empty. This section records one of each and removes them at its end:

```console
$ git tag baseline
$ git rev-list -n 1 baseline
<baseline-commit>
$ git branch next
```

```{literalinclude} example/compare/refs.toml
:language: toml
:caption: weft.toml (append)
```

`<baseline-commit>` stands for the hash `git rev-list` prints, which is the commit's hash for an annotated tag too. The recorded refs are read from the working tree's `weft.toml`, so the tables take effect before they are committed. `weft report`, `weft docs`, and `weft intent run` derive every recorded ref, so each of them stops when a tag names another commit than its table does.

```console
$ weft report next --compare baseline
...
# Comparison of refs/tags/baseline with refs/heads/next
...
The comparison covers requirements, components, and gaps. It does not cover other architecture elements, such as ports, interfaces, and connections.
...
$ git checkout -- weft.toml
$ git tag -d baseline
$ git branch -D next
```

The comparison lists what `next` adds to `baseline`, what it removes, and what it changes. The two refs name one commit here, so it lists nothing. An element of one ref is paired with the element of the other ref that has its IRI. An element left unpaired is then paired with the unpaired element that holds its short name, when exactly one unpaired element of each ref holds it. A component with a short name that no other unpaired element shares is therefore not listed as new and removed when its source file is renamed, although its IRI changes. A component or a requirement without a short name is listed as both after such a rename, and so are its gaps. A requirement whose short name changes to one that `baseline` does not hold is listed as both, because its IRI is minted from the short name.

When exactly one of the two refs is paired with an issue snapshot, the comparison leaves out the issue states and the gaps computed from them. When exactly one is paired with a test inventory, it leaves out the inventory's states and tags and the gaps computed from them. A sentence of the report names what is left out ([Tests, results, and issues](tests-and-issues.md) describes both sources).

With `--json`, the object under `comparison` holds two keys that state these limits:

| Key | Content |
|---|---|
| `scope` | The sentence that states what the comparison covers |
| `incomparable` | A list with one object for each kind of evidence left out: `column` (`issues` or `tests`), `ref` (the full name of the ref with no such source), and `gaps` (the gap kinds not compared). The list is empty when nothing is left out |

## Model documentation

`weft docs` writes the documentation of a recorded ref as Markdown pages:

```console
$ weft docs main --output site/model
wrote 6 pages of refs/heads/main to site/model
```

| Page | Content |
|---|---|
| `index.md` | The ref, the repository, the packages, and the count of each gap |
| `traceability.md` | The traceability matrix and the gap analysis, as `weft report` renders them, without the commit's hash |
| `packages/<name>.md` | One page for each package: each element it declares by name, with its metaclass, short name, metadata, documentation, and links |
| `views.md` | The PlantUML text of the tree, interconnection, state, action, sequence, and case views of sysml-toolkit, with one section for each view the model has content for |
| `unpackaged.md` | The named elements no package owns, when the model has any |

The pages hold no date of the run and no hash of the commit they document, so a second run on an unchanged model writes the same files. A name, a short name, a trace key, and the text of a `doc` body are written as text on one line, here and by `weft report`: Markdown and HTML in them are shown as their characters and are not rendered. The Markdown holds each such character as a numeric character reference, such as `&#42;` for `*`, which a terminal shows as it is. `site/` is not tracked by git here. [Publishing model documentation](publishing-model-documentation.md) describes how a site includes the pages, committed or generated when the site is built.

## Implementation status and constrained components

The `Implementation` metadata of the profile states how far a requirement is built and which usages it constrains (decision [0024](../decisions/0024-implementation-status-and-constrains.md)). This section adds two requirements in a commit of their own and removes the commit at its end:

```{literalinclude} example/status/status.sysml
:language: sysml
:caption: status.sysml
```

`status` takes one of `'not-started'`, `'in-progress'`, `implemented`, and `verified`. `constrains` takes package-level usages and feature chains that start at one, such as `unit.controller`. Neither is a `satisfy` claim.

```console
$ git add status.sysml
$ git commit -m "Add two requirements with their implementation status"
$ weft report main
...
| Requirement | Name | Text | Method | Status | Constrains | Parent | Derived | Satisfied by | Verification cases | Issues | Commits | Tests |
...
| REQ-2 | showSetpoint | The thermostat shall show the setpoint. | none | not-started | CMP-2 | none | none | none | none | none | none | none |
| REQ-3 | reportFault | The thermostat shall report a fault of the sensor. | none | implemented | CMP-1 | none | none | none | none | none | none | none |
...
| Component | Satisfies | Constrained by |
|---|---|---|
| CMP-1 | none | REQ-3 |
| CMP-2 | REQ-1 | REQ-2 |
...
| Requirements with no satisfying element | 1 | REQ-3 |
...
| Components no requirement concerns | 0 | none |
...
| Requirements not built, by constrained usage | 1 | REQ-2 constrains CMP-2 |
| Built requirements with no traced test | 1 | REQ-3 |
...
$ git reset --hard HEAD~1
```

The `Status` and `Constrains` columns, the `Constrained by` column of the Components table, and the last two gaps appear only in the report of a ref whose model states a status or a constrained usage. A requirement whose status is `'not-started'` or `'in-progress'` is listed under `Requirements not built, by constrained usage`, once for each usage it constrains, and is not listed under `Requirements with no satisfying element`. A requirement whose status is `implemented` or `verified` and that has no satisfy claim stays under `Requirements with no satisfying element`, and with no traced test it is listed under `Built requirements with no traced test`. A component that a requirement constrains is not listed under `Components no requirement concerns`. A requirement with no status is analyzed as before. The Count of `Requirements not built, by constrained usage` is the number of its entries, so a requirement that constrains two usages counts twice.
