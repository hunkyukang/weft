# Profile corpus model

A model of a pump skid that uses every stereotype and every trace property of the profile ([docs/profile.md](../../docs/profile.md)), written for [zwelz3/weft#21](https://github.com/zwelz3/weft/issues/21). `src/weft/test/test_profile.py` derives it and asserts that it uses each stereotype, each trace property, each kind of `bearer` value (decision 0005), an Interface element of each row of decision 0006, and the requirements decision 0008 lists, and that it conforms to the profile's shapes with no result (AGENTS.md rules 7 and 8). `src/weft/test/test_projection.py` projects it with the stand-in pump model and the F Prime model and asserts that the three projections and their report graphs together use every projection term and every verdict.

| File | Content |
|---|---|
| `plant.sysml` | `Plant`: the Component, Interface, and Process stereotypes on the skid's parts, ports, interfaces, and action, among them a part usage (CMP-008) that the Component metadata annotates directly and whose type it does not |
| `requirements.sysml` | `PlantRequirements`: requirements linked by `satisfy`, `verify`, a derivation connection, a refinement, a `trace` dependency, and `TraceLinks` metadata, two `satisfy` claims on SYS-001, one that sysml-toolkit's `verify` decides satisfied and one it decides violated, a concern usage (SYS-007) that a verification case verifies, a requirement (SYS-005) that frames it, and a verification case definition (VER-003) whose `TraceLinks` metadata names a test, which the derivation emits as `oslc_qm:usesTestScript` (decision 0018) |
| `weft.toml` | The project's base and repository, the `[model]` table that selects the two sources and states the profile (decision 0021), the key kinds the trace metadata uses, and the recorded branch `main`, whose pages `weft docs` writes for the documentation site |

The project's base and the key kinds for tests and decision records are in Weft's draft namespace (R3.2). The issue and commit kinds resolve to this repository's issues and commits on GitHub.

The toolkit checks the model with the profile:

```python
import sysmlv2
from weft import profile

sources = [profile.source()] + [(path.name, path.read_text()) for path in model_paths]
assert sysmlv2.check(sources, lib=library_path) == []
```
