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
| REQ-1 | holdTemperature | The thermostat shall hold the room within 1 K of the setpoint. | test | none | none | CMP-2 (undecided) | VER-1 | https://example.org/thermostat/issues/1 (trackedBy) | none | https://example.org/thermostat/tests/tests%2Ftest_control%2Epy%3A%3Atest_hold (validatedBy) |
...
```

The report is Markdown. `weft report main --json` writes the same content as JSON. The matrix has one row for each requirement, and these columns:

| Column | Content |
|---|---|
| Requirement | The requirement's short name, or its qualified name when it has none |
| Name | The declared name |
| Text | The `doc` text |
| Method | The verification methods the model states |
| Parent | The requirement that owns it |
| Derived | The requirements derived from it |
| Satisfied by (verdict) | Each element a `satisfy` claim names, with the claim's verdict |
| Verification cases | Each verification case whose objective verifies it |
| Issues | Each `trackedBy` target |
| Commits | Each `implementedBy` target |
| Tests | Each `validatedBy` target |

A cell that holds `none` is a link the model does not state. The Components table that follows the matrix lists each part usage stereotyped as a component, and each element a `satisfy` claim names, with the requirements it satisfies. Its `Dictionary rows` column lists the entries of a dictionary source that the component defines, and holds `none` in a project with no `[source.<name>]` table.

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
| Requirements with no satisfying element | A `satisfy` claim on the requirement, or on a requirement that owns it |
| Requirements with no verification case | A verification case whose objective holds `verify` of the requirement |
| Requirements with the method test and no traced test | A `validatedBy` key on the requirement |
| Requirements with no issue | A `trackedBy` key on the requirement |
| Components no requirement concerns | A `satisfy` claim that names the component |
| Derivations with no original end | An `#original` end on the derivation connection |
| Satisfy claims verify reports as violated | A change to the model or to the requirement's constraint, so that the constraint holds |

The sensor `CMP-1` is listed because no requirement of this model is satisfied by it. The gap analysis reports the gap and does not fail a command.

`weft report main --compare REF` adds what differs between two recorded refs, such as a tag that records a baseline and the current branch.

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

The pages hold no date and no commit hash, so a second run on an unchanged model writes the same files. A name, a short name, a trace key, and the text of a `doc` body are written as text on one line, here and by `weft report`: Markdown and HTML in them are shown as their characters and are not rendered. `site/` is not tracked by git here. [Publishing model documentation](publishing-model-documentation.md) describes how a site includes the pages, committed or generated when the site is built.
