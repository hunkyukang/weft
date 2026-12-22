# Profile corpus model

A model of a pump skid that uses every stereotype, every trace property, and every implementation status of the profile ([docs/profile.md](../../docs/profile.md)), written for [zwelz3/weft#21](https://github.com/zwelz3/weft/issues/21). `src/weft/test/test_profile.py` derives it and asserts that it uses each stereotype, each trace property, each kind of `bearer` value (decision 0005), an Interface element of each row of decision 0006, and the requirements decision 0008 lists, and that it conforms to the profile's shapes with no result (AGENTS.md rules 7 and 8). `src/weft/test/test_projection.py` projects it with the stand-in pump model and the F Prime model and asserts that the three projections and their report graphs together use every projection term and every verdict.

| File | Content |
|---|---|
| `plant.sysml` | `Plant`: the Component, Interface, and Process stereotypes on the skid's parts, ports, interfaces, and action, among them a part usage (CMP-008) that the Component metadata annotates directly and whose type it does not |
| `requirements.sysml` | `PlantRequirements`: requirements linked by `satisfy`, `verify`, a derivation connection, a refinement, a `trace` dependency, and `TraceLinks` metadata, among them SYS-002, whose `trackedBy` names the key `ticket:PROJ-7` of a second issue system, two `satisfy` claims on SYS-001, one that sysml-toolkit's `verify` decides satisfied and one it decides violated, a concern usage (SYS-007) that a verification case verifies, a requirement (SYS-005) that frames it, a verification case definition (VER-003) whose `TraceLinks` metadata names a test, which the derivation emits as `oslc_qm:usesTestScript` (decision 0018), and `Implementation` metadata on SYS-001 to SYS-004 that gives each status once and on SYS-003 constrains a usage (`pump1`) and a feature chain (`pump2.outlet`) (decision 0024), which `src/weft/test/test_implementation.py` asserts |
| `weft.toml` | The project's base, its repository, the branch `main`, the `[model]` table that selects the two SysML files and states the profile (decision 0021), the key kinds the trace metadata uses, among them `test` with the identifier form `pytest-node-id` (decision 0022) and `ticket` for the second issue system, the five source holons below, and the project's own intent `issue-status` with the directory that holds it (decision 0010, Project intents); `weft docs` writes the pages of the branch `main` for the documentation site |
| `issues.csv` | An issue snapshot as `weft sync issues` wrote it before the key column was named `key`, with the header `number`, cut by hand to five of this repository's issues and pull requests, among them issue 21, which SYS-001 names by `trackedBy` |
| `tickets.csv` | An issue snapshot of a fictitious issue system whose keys have the form `PROJ-7`, as a project's own synchronization step writes it, with an empty title in one row; the source table names the key kind `ticket` |
| `pump/test_mass.py`, `skid/test_transfer.py`, `pytest.ini` | Four pytest tests, three of them marked with the requirements they validate by `@pytest.mark.requirement` |
| `tests.csv` | The test inventory the pytest plugin writes for those tests |
| `intents/issue-status/`, `intents/queries/` | An intent the project defines, which holds a requirement, the title and state of each issue its `trackedBy` names, and the name of each inventoried test its `validatedBy` names; it reads the version holon through its own query `tracked-requirement.rq`, the issue snapshots through its own query `issues.rq`, and the test inventory through the shipped query `test-inventory.rq` |
| `results/682ff15.xml`, `results/794dd92.xml` | Two JUnit XML reports that pytest wrote with `--junitxml` in this directory, one from the tests at commit `682ff15` and one from those at `794dd92` |

The project's base and the key kinds for tests, decision records, and tickets are in Weft's draft namespace (R3.2); the ticket kind's base lies under the project's base. The issue and commit kinds resolve to this repository's issues and commits on GitHub.

`weft.toml` pairs the two issue snapshots (adapter `issues`, key kinds `issue` and `ticket`) and the test inventory (adapter `test-inventory`) with `main`, so the corpus exercises the issue adapter and the pytest plugin (AGENTS.md rule 8). `src/weft/test/test_issues.py` asserts that the corpus and the F Prime model together name a source of every adapter, that the snapshots hold the issues the model tracks and together use every term of the issue vocabulary, and that each tag of the inventory names a requirement of the model. `src/weft/test/test_pytest_plugin.py` asserts that `tests.csv` is the file this command writes, run in this directory:

```sh
pytest --collect-only -q --weft-inventory=tests.csv
```

The inventory and the two reports identify a test as pytest's JUnit XML does (`pump.test_mass.test_dry_mass`). The model's `validatedBy` keys hold pytest node IDs (`pump/test_mass.py::test_dry_mass`), and `[key-kind.test]` states `identifier = "pytest-node-id"`, so the derivation resolves each key to the IRI of the inventory's row and of the reports' test (decision 0022, [zwelz3/weft#115](https://github.com/zwelz3/weft/issues/115)). `weft.toml` names each report as a test report (adapter `test-results`) with the commit its run tested, so the corpus holds two results of each test, each a `tst:Result` node of its own. `src/weft/test/test_report.py` asserts that the three tests the model names are inventoried and that the report gives each the result of the later run. `weft sync issues` on this configuration replaces `issues.csv` with the state of every issue of the repository, with the header `key`, and does not write `tickets.csv`, whose key kind is not `issue`.

`src/weft/test/test_project_intents.py` builds a git repository from these files, records its `main`, and runs `issue-status` there, through the MCP service's `run_intent` and with `weft intent run issue-status main --focus SYS-001`, which also runs in this directory of a checkout. The run on SYS-001 passes and holds issue 21 from `issues.csv` and the names of its two tests, and the run on SYS-002 passes and holds the ticket PROJ-7 from `tickets.csv`. The run on SYS-003 has Violations, because the model names no issue that tracks it. The `contract` key of `intents/issue-status/intent.toml` states the graph contract's version the intent was written against, so an increment of the contract's minor version changes that file.

The toolkit checks the model with the profile:

```python
import sysmlv2
from weft import profile

sources = [profile.source()] + [(path.name, path.read_text()) for path in model_paths]
assert sysmlv2.check(sources, lib=library_path) == []
```
