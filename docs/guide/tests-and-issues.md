# Tests, results, and issues

The requirement `REQ-1` names the test `test:tests/test_control.py::test_hold`, and the test does not exist yet. This page writes the test, records the project's tests and the results of a run as source holons, and shows what `weft sync issues` asks of a project. A source holon is a file an adapter reads into a graph, and a `[source.<name>]` table of `weft.toml` names it (decision [0010](../decisions/0010-model-holon.md)).

## A test inventory

The package registers a pytest plugin. pytest is not a dependency of `mdd-weft`, so it is installed in the project's environment (`pip install pytest`) before the commands of this page run. A test names the requirements it validates, by declared short name, with the `requirement` marker, which the plugin registers:

```{literalinclude} example/5-tests/tests/test_control.py
:language: python
:caption: tests/test_control.py
```

```console
$ pytest --collect-only -q --weft-inventory=tests.csv
tests/test_control.py::test_hold
...
```

With `--weft-inventory`, pytest writes the test inventory, one row per collected test: the identifier pytest's JUnit XML report gives the test, its file, and the requirements its marker names. `--collect-only` writes the inventory without running a test. Without the option the plugin does nothing. A run that pytest-xdist distributes is refused, and so is a run in which two tests have one identifier.

The inventory is a source holon paired with the recorded ref `main`, so a report of `main` reads the inventory at the commit `main` names. Its `path` is relative to the top level of the repository:

```{literalinclude} example/5-tests/inventory-source.toml
:language: toml
:caption: weft.toml (append)
```

```console
$ git add weft.toml tests/test_control.py tests.csv
$ git commit -m "Add the test and its inventory"
$ weft report main
...
| REQ-1 | holdTemperature | The thermostat shall hold the room within 1 K of the setpoint. | test | none | none | CMP-2 | VER-1 | [issue:1](<https://example.org/thermostat/issues/1>) (trackedBy) | none | tests.test_control.test_hold (tag)<br>tests.test_control.test_hold (validatedBy, inventoried) |
...
| Test keys that resolve to no inventoried test | 0 | none |
...
```

The Tests column lists the test twice: as `tag`, because the inventory tags it with `REQ-1`, and as `validatedBy`, because the model's key resolves to it. `inventoried` states that the inventory holds the test the key names. The inventory names the test, so the report labels it by that name and does not link it. A `validatedBy` key that resolves to no test of the inventory is listed under `Test keys that resolve to no inventoried test`, a gap the analysis lists only for a ref paired with a test inventory.

A `[source.<name>]` table paired with a ref is read from the `weft.toml` at that ref's commit, so it takes effect once it is committed on the ref. Until then `weft report` leaves the source out and gives no message. A table added later for a tag that already exists is not read for that tag. When the ref's commit holds no `weft.toml`, the working tree's file is read in its place.

## Test results

A JUnit XML report is the result of one run of the tests at one commit:

```console
$ git rev-parse HEAD
<tested-commit>
$ pytest -q --junitxml=results/run.xml
...
$ git add results/run.xml
$ git commit -m "Add the test results"
$ git rev-parse HEAD
<results-commit>
```

`<tested-commit>` stands for the hash of the commit whose tests ran, and `<results-commit>` for the hash of the commit that holds the report. The results source names both, with the two hashes in their places:

```{literalinclude} example/5-tests/results-source.toml
:language: toml
:caption: weft.toml (append)
```

A test report pairs with no ref. `at` is the commit the file is read at, and `tested-commit` the commit the run tested, which the report names under the base of the `commit` key kind.

```console
$ git add weft.toml
$ git commit -m "Name the test results"
$ weft report main
...
| REQ-1 | holdTemperature | The thermostat shall hold the room within 1 K of the setpoint. | test | none | none | CMP-2 | VER-1 | [issue:1](<https://example.org/thermostat/issues/1>) (trackedBy) | none | tests.test_control.test_hold (tag, passed at [<short-hash>](<https://example.org/thermostat/commits/<tested-commit>>))<br>tests.test_control.test_hold (validatedBy, inventoried, passed at [<short-hash>](<https://example.org/thermostat/commits/<tested-commit>>)) |
...
```

Each test a requirement links to is shown with its latest result for each tested commit, as `outcome at commit`, or with `no result` when no test report holds one. The commit is a link to its IRI, labeled by the first seven characters of its hash. `<short-hash>` stands for that label. When two tested commits of one table share their first seven characters, every label of that table is lengthened by the same number of characters until all of them differ. `weft report main --json` lists the test reports it read under `results`.

## Issues

`weft sync issues` reads the state of every issue and pull request of one repository on github.com from GitHub's REST API. It writes a snapshot to the path of each `[source.<name>]` table whose adapter is `issues` and whose `kind` is `issue`, which it is when the table states none. It leaves a table that sets `at` alone, because `at` fixes the commit the table's file is read at. The repository is the one the `issue` key-kind base names, which has the form `https://github.com/{owner}/{name}/issues/`. The issues of this guide's project are not on GitHub, so the command refuses:

```{literalinclude} example/5-tests/issues-source.toml
:language: toml
:caption: weft.toml (append)
```

```console
$ weft sync issues
weft: weft sync issues reads only GitHub's REST API, for the repository whose issues key-kind."issue".base names, and that base is https://example.org/thermostat/issues/, not https://github.com/{owner}/{name}/issues/
$ echo $?
1
$ git checkout -- weft.toml
```

`git checkout -- weft.toml` removes the table again. Once committed, a table that pairs `main` with a snapshot the commit does not hold stops `weft report main` with a message that names the missing file.

In a project whose `issue` base names a repository on github.com, the command writes the snapshot and prints the number of issues it read, the repository, and the synchronization time. The snapshot's first lines state the synchronization time and the base it was read from, and the snapshot is committed with the model. The command requests only URLs under `https://api.github.com/`, and sends the token of `GITHUB_TOKEN` or `GH_TOKEN` when one is set. It is one of the two commands that make network requests. `weft report` then shows the state of each issue a requirement is tracked by, lists the issue keys that name no synchronized issue, and states the synchronization time. It reads the committed snapshot and makes no request.
