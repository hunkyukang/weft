# Troubleshooting

Each section gives a message or a symptom a first model meets, a file that produces it in the project of this guide, and the change that removes it. Each file is saved as `valves.sysml` in the finished project.

Each section starts from the finished project of the pages before this one, with every file committed and no other change. A tag marks that commit:

```console
$ git tag finished
```

Some sections add a commit, and each leaves files behind. Before each section, these commands return the branch and the working tree to the tag, and remove every untracked file, the generated `site/` among them:

```console
$ git reset --hard finished
$ git clean -fd
```

## A stereotype or a metadata name does not resolve

```{literalinclude} example/troubleshooting/missing-import.sysml
:language: sysml
:caption: valves.sysml
```

```console
$ git add valves.sysml
$ weft check
valves.sysml:3:4: warning: unresolved reference `Component`
valves.sysml:3:25: warning: unresolved reference `material`
$ echo $?
1
```

The package lacks an import. Each package imports the packages whose names it uses:

| Import | Names it makes visible |
|---|---|
| `private import WeftProfile::*;` | `Component`, `Interface`, `Process`, `TraceLinks`, `trace`, `material`, `information` |
| `private import VerificationCases::*;` | `VerificationMethod`, `VerificationMethodKind` |
| `private import ModelingMetadata::*;` | `refinement`, for `#refinement dependency` |
| `private import RequirementDerivation::*;` | `derivation`, `original`, `derive`, for a derivation connection |

`weft validate` stops on the same findings and exits with status 2:

```console
$ weft validate
weft: unresolved references: valves.sysml:3:4: unresolved reference `Component` (and 1 more)
$ echo $?
2
```

`weft report main` still renders the report of the last commit, because it reads the commit and not the working tree. Once the file is committed, it stops on the findings too:

```console
$ git commit -m "Add the valves"
$ weft report main
weft: unresolved references: valves.sysml:3:4: unresolved reference `Component` (and 1 more)
$ echo $?
1
```

## A name in a nested package does not resolve

```{literalinclude} example/troubleshooting/nested-package.sysml
:language: sysml
:caption: valves.sysml
```

```console
$ git add valves.sysml
$ weft check
valves.sysml:10:15: warning: unresolved reference `Valve`
$ echo $?
1
```

`import Valves::*;` imports the members of `Valves` and not the members of the packages inside it. `private import Valves::**;` imports the members of `Valves` and of every package nested in it.

## `project.repository is not set`

```{literalinclude} example/troubleshooting/no-repository.toml
:language: toml
:caption: weft.toml
```

```console
$ weft report main
weft: project.repository is not set
$ echo $?
1
```

`weft report`, `weft docs`, and `weft intent run` build the model holon, which names the project's repository. `weft init` writes the key from `--repository`. A `weft.toml` written by hand needs `repository` in its `[project]` table. `weft check` and `weft validate` run without it.

## A `closed` list names no source table

```{literalinclude} example/troubleshooting/unknown-closed.toml
:language: toml
:caption: weft.toml (append)
```

```console
$ weft check
weft: <path>: intent."verification-task".closed names 'unit-tests', which no source table of this file names; the source tables of this file are ['results-1', 'tests-main']
$ echo $?
2
```

An intent's `closed` key lists names of `[source.<name>]` tables of the same file. A list that names no such table makes `weft.toml` invalid, so every command that takes its settings from the file stops, `weft check` and `weft validate` included. `weft check` given both `--sources` and `--profile` or `--no-profile` takes no setting from the file, so it still checks the sources, and it writes the message as the reason it checked short-name collisions within each library package only. The message ends with the names the list can hold.

## `A Component metadata usage gives no bearer value.`

```{literalinclude} example/troubleshooting/bare-component.sysml
:language: sysml
:caption: valves.sysml
```

```console
$ git add valves.sysml
$ weft check
$ weft validate
working tree: failed (health compromised, conforms false)
Violation (1)
  Component metadata of CMP-3: A Component metadata usage gives no bearer value.
    shape: https://example.org/weft/shapes#ComponentBearerShape
...
$ echo $?
1
```

`weft check` passes, because the notation is well formed. The profile requires a `bearer` on every `@Component` (decision [0005](../decisions/0005-component-stereotype.md)): `@Component { bearer = material; }`, `@Component { bearer = information; }`, or `@Component { bearer = (material, information); }`.

## `No verification case verifies the requirement.`

A requirement with a `validatedBy` link to a test still draws this Warning, as [A first model](first-model.md) shows. A test is evidence, and a verification case is the model element that states what verifies the requirement. The Warning goes when the objective of a verification case holds `verify` of the requirement. A Warning does not fail `weft validate`.

## A new source is not read

```{literalinclude} example/troubleshooting/bare-component.sysml
:language: sysml
:caption: valves.sysml
```

```console
$ weft check
weft: valves.sysml is not tracked by git and was not read
```

Weft reads the files git tracks. `git add valves.sysml` makes the file a source, and the file does not need to be committed for `weft check` and `weft validate` to read it.

## A report does not show an edit

```{literalinclude} example/2-requirement/requirements.sysml
:language: sysml
:caption: requirements.sysml
```

```console
$ weft validate
working tree: passed (health weakened, conforms false)
...
$ weft report main
...
| Requirements with no verification case | 0 | none |
...
```

The edit removes the verification case, and `weft validate` on the working tree reports the Warning. `weft report main` still counts no requirement without a verification case, because it reads the commit `main` names and not the working tree ([zwelz3/weft#161](https://github.com/zwelz3/weft/issues/161)). `weft report` and `weft docs` show an edit after it is committed on a recorded ref.

## `A feature reference expression must name a feature` at a `satisfy` claim

```{literalinclude} example/troubleshooting/shared-short-name.sysml
:language: sysml
:caption: valves.sysml
```

```console
$ git add valves.sysml
$ weft check
valves.sysml:14:20: error: A feature reference expression must name a feature [validateFeatureReferenceExpressionReferentIsFeature]
$ echo $?
1
```

The part definition and the part usage share the short name `valve`, which is also the usage's name. SysML permits the shared name, because neither element's metaclass conforms to the other's. The name `valve` in `satisfy closes by valve;` resolves to the element declared first, the part definition. The target of `satisfy … by` names a feature, and a part definition is not one, so `weft check` reports the name ([zwelz3/weft#160](https://github.com/zwelz3/weft/issues/160)). Resolving the name to the part usage, the element the claim expects, is [zwelz3/weft#198](https://github.com/zwelz3/weft/issues/198). A short name is given to one element only, and a definition and its usage get different short names.

## A requirement short name is declared twice

```{literalinclude} example/troubleshooting/repeated-short-name.sysml
:language: sysml
:caption: valves.sysml
```

```console
$ git add valves.sysml
$ weft check
valves.sysml:2:24: error: the requirement short name 'REQ-1' of Valves::closeValve is declared by ThermostatRequirements::holdTemperature at requirements.sysml:6:24 too, and both would be minted as requirement/REQ-1
$ echo $?
1
```

The IRI of a requirement is minted from its short name, so two requirements with one short name under one base would share an IRI. A requirement definition, a concern, and a concern definition are minted the same way, so a requirement also collides with its own definition when both have one short name. `weft validate` stops on the same finding. `weft report main` and `weft docs main` read the commit and not the working tree, so they stop on it once the file is committed. `weft check` of Weft 0.0.3 did not report it, so a model that passed that version can fail a later one. Each requirement and each definition is given a short name of its own.

## `expected a name` after a `doc` comment

```{literalinclude} example/troubleshooting/comment-end.sysml
:language: sysml
:caption: valves.sysml
```

```console
$ git add valves.sysml
$ weft check
valves.sysml:3:74: error: expected a name, found `*`
$ echo $?
1
```

The characters `*/` end a `doc` comment, so the text `data/*/index.json` ends the comment early. The grammar excludes `*/` from a comment's text and defines no escape for it, so no `doc` or `comment` body holds `*/`. The finding is at a later token and does not name the cause. A body is written without `*/`, for example as `data/<name>/index.json`. The characters `/*` do not open a comment inside one, and a body keeps them ([zwelz3/weft#159](https://github.com/zwelz3/weft/issues/159)).

## ``expected `;` or `{` `` at a name

```{literalinclude} example/troubleshooting/keyword-name.sysml
:language: sysml
:caption: valves.sysml
```

```console
$ git add valves.sysml
$ weft check
valves.sysml:3:13: error: expected `;` or `{`, found `entry`
$ echo $?
1
```

`entry` is a keyword of SysML v2, and a keyword is not a name. The keywords a first model is most likely to use as names are `metadata`, `decide`, `allocation`, `verification`, `entry`, and `exit`. A quoted name is accepted: `attribute 'entry' : ScalarValues::Boolean;`.
