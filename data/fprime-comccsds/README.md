# F Prime ComCcsds dataset

Public data for the spike's data request ([zwelz3/weft#1](https://github.com/zwelz3/weft/issues/1)), taken from NASA's F Prime flight software framework ([nasa/fprime](https://github.com/nasa/fprime)) at commit `433db6e24b6509130ff50ebf7d27920ab60b04e8`. The component is the `ComCcsds` communications subtopology, its parent system is F Prime's `Ref` test deployment, and the traced child is the `Svc::ComQueue` component.

## License

F Prime is distributed under the Apache License 2.0. Its license and notice files are copied unchanged in `source/LICENSE.txt` and `source/NOTICE.txt`, and every file under `source/` is an unmodified copy from the commit above. The notice restricts use of the names Caltech and the Jet Propulsion Laboratory to endorse derived products. The tables at the top level and under `instance/` and `trace/` are derived from those files and from the repository's commit history by `generate.py`, except `trace/issues.csv` and `trace/test-results.xml` (below). The tables under `at/` are derived by `generate.py` from F Prime at the commits listed in Extractions at other commits, under the same license; `LICENSE.txt` and `NOTICE.txt` are identical at those commits and at the commit above.

## Coverage of the data request

| Item in #1 | What covers it | Gaps |
|---|---|---|
| 1. The component | `source/Svc/Subtopologies/ComCcsds/` (design document, FPP model, configuration). Requirements SVC-COMCCSDS-001 to 007 and SVC-COMQUEUE-001 to 013 are in `requirements.csv`, with text and verification method. Interfaces are the ports declared in `ComCcsds.fpp` and `ComQueue.fpp`; the protocols are CCSDS Space Packet and TM/TC transfer frames. The parent system is `source/TestDeploymentsProject/Ref/Top/topology.fpp`, which instantiates the subtopology. The decomposition one level down is the design document's instance summary and its traceability matrix. | No requirement carries a numeric parameter, so `sysmlv2 verify` has nothing to decide. All ComCcsds requirements are verified by inspection. |
| 2. Instance data | `instance/comccsds-dictionary.csv`: the 35 ComCcsds rows (11 telemetry channels, 3 commands, 21 events) of the `Ref` deployment's dictionary, generated with `fpp-to-dict`. `source/TestDeploymentsProject/Ref/Top/instances.fpp` lists 21 component instances with base identifier, queue size, stack size, and priority, blank for passive components, which serves as a second table. | `format` is empty on every telemetry and command row (events carry format strings), and limits appear on two rows, which keeps the missing values the request asks for. No row has units. |
| 3. Trace data | `trace/satisfied-by.csv` (the ComCcsds design document's requirement-to-instance table), `trace/tests.csv` (31 unit tests; 5 carry `REQUIREMENT("SVC-COMQUEUE-013")` tags), `trace/commits.csv` (5 commits, with the requirement rows and tests each one added, computed from the diff), `trace/issues.csv` (6 issues), and `trace/test-results.xml` (a hand-written JUnit XML report for the 5 tests tagged SVC-COMQUEUE-013). | No issue names a requirement identifier. Issue-to-requirement links go through the closing commit, and two of them are inferred from content; `link_basis` says which. Only SVC-COMQUEUE-013 has tests tagged with its identifier. No test result comes from a CI run. |
| 4. Adapter ontology excerpt | `source/docs/reference/fpp-json-dict.md`, the specification of the dictionary format the instance table comes from, with field tables for commands, telemetry channels, events, parameters, and packets. | It is not RDF. `weft.adapters.read_dictionary` maps the instance table's command, event, and telemetry rows to the draft vocabulary `https://example.org/weft/dictionary-vocab#` (`docs/graph-contract.md`, Adapters); the format's other fields and its parameters and packets are not mapped. |
| 5. Existing model | The FPP files are a textual architecture model of the component. | No SysML or Capella model exists. |

## How the tables were produced

`generate.py` regenerates every table except `trace/issues.csv` from a checkout of nasa/fprime at the commit above, with `fpp-to-dict` from fprime-fpp 4.0.0a2 (the version F Prime pins in its `requirements.txt`) on the path:

```sh
git clone https://github.com/nasa/fprime && git -C fprime checkout 433db6e24b6509130ff50ebf7d27920ab60b04e8
pip install fprime-fpp==4.0.0a2
python generate.py fprime
```

The script reads only the checkout. The repository's history must be present, because `trace/commits.csv` is computed from five commits' diffs.

`trace/issues.csv` was written by hand from the six issue pages on github.com, read on 2026-11-26, because the issues are not part of the git repository. It records each issue's title, state, and closing pull request, and no author names.

`trace/test-results.xml` is a JUnit XML report written by hand for the test result adapter (R5.3 of [docs/SPEC.md](../../docs/SPEC.md)), because the dataset holds no test results. It records the five tests tagged SVC-COMQUEUE-013 as passed, with the elements and the `name`, `classname`, `file`, `status`, and `result` attributes GoogleTest's `--gtest_output=xml` writes. It omits GoogleTest's `time` and `line` attributes, which the adapter does not read, and its `timestamp` attributes, so the adapter gives the five results no start time. No CI run produced it. The commit the tests ran at is not part of the report, and `models/fprime-comccsds/weft.toml` gives it to the adapter as the `tested-commit` of the source holon `test-results-fa2fe56`, `fa2fe5654e386171111cc659cefaa13afd4e9e09`, the commit that added the five tests (`trace/commits.csv`).

## Extractions at other commits

The demonstration in `docs/outreach/openmbee-2027-proposal.md` (work item 3) pairs the stand-in model's base ref with a dictionary and a test inventory extracted at the parent of F Prime commit `fa2fe56` (pull request 6174), and its captured ref with the dictionary at `fa2fe56` and the test inventory at its parent. `models/fprime-comccsds/weft.toml` records the two refs as the tags `fprime-base` at `d0263f6` and `fprime-capture` at `ddb32e5`, which re-make on `WeftProfile` the commits `659059a` and `59fe8e9` the proposal names and both hold the verification case of ComQueue's existing tests. `generate.py` writes these tables under `at/`, in a directory named by the commit's first seven characters, with the relative paths of the tables above.

| Table | F Prime commit | fprime-fpp |
|---|---|---|
| `at/fbdc473/instance/comccsds-dictionary.csv` | `fbdc473b5bab8e3fa1d0607df00c7eb51749a4ed`, the parent of `fa2fe56` | 4.0.0a1 |
| `at/fbdc473/trace/tests.csv` | `fbdc473b5bab8e3fa1d0607df00c7eb51749a4ed` | not used |
| `at/fa2fe56/instance/comccsds-dictionary.csv` | `fa2fe5654e386171111cc659cefaa13afd4e9e09` | 4.0.0a1 |

F Prime pins fprime-fpp 4.0.0a1 in its `requirements.txt` at both commits, and `generate.py` stops when `fpp-to-dict` reports another version. The tables were produced the same way as the extraction at `433db6e`, from a checkout at each commit:

```sh
git -C fprime checkout fbdc473b5bab8e3fa1d0607df00c7eb51749a4ed
pip install fprime-fpp==4.0.0a1
python generate.py fprime
git -C fprime checkout fa2fe5654e386171111cc659cefaa13afd4e9e09
python generate.py fprime
```

At these commits `generate.py` writes only the tables in the table above, and copies no source file. The dictionary at the parent holds 31 ComCcsds rows, the 35 at `433db6e` without the four drop-count telemetry channels `comIngressDropped`, `buffIngressDropped`, `comManagedDropped`, and `buffManagedDropped`. The test inventory at the parent holds 26 tests, the 31 at `433db6e` without the five tagged SVC-COMQUEUE-013, and no test carries a `REQUIREMENT(...)` tag. The verification case in `models/fprime-comccsds/comqueue-verification.sysml` names these 26 tests as the existing tests of `ComCcsds::comQueue` at the tags `fprime-base` and `fprime-capture`, and the 31 of `trace/tests.csv` on `main` (decision 0018, choice 5). The dictionary at `fa2fe56` is identical to `instance/comccsds-dictionary.csv`. The test bodies, in `Svc/ComQueue/test/ut/ComQueueTester.cpp`, are copied at `433db6e` only, to `source/Svc/ComQueue/test/ut/ComQueueTester.cpp`.

## Stripped test source

The measurement of [zwelz3/weft#127](https://github.com/zwelz3/weft/issues/127) gives every arm the ComQueue test source without its `REQUIREMENT(...)` tags and its five `COMMENT(...)` lines (`docs/outreach/openmbee-2027-proposal.md`, section Measurement). `python scripts/measurement.py strip OUT` writes that stripped source from `source/Svc/ComQueue/test/ut/ComQueueTestMain.cpp` and `ComQueueTester.cpp` at the repository's `HEAD` by removing each line that holds one of those calls, and stops when a call is left that is not a line of its own or when a test declaration changes. `stripped/trace/tests.csv` is the test inventory derived from the stripped `ComQueueTestMain.cpp` with `generate.py`'s rules (`python scripts/measurement.py inventory`): the 31 tests of `trace/tests.csv`, with an empty `requirements` column. `src/weft/test/test_measurement.py` checks both.

## Sanitization

The sanitization covers the tables only. The tables hold no personal data. Commit authors, co-author trailers, and issue authors are left out; commits are identified by hash and subject only. The files under `source/` are unmodified copies and are not sanitized: `ComQueueTester.cpp`, for example, keeps the `\author` line of its header comment.
