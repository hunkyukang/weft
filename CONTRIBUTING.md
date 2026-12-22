# Contributing

Weft is in design and moving to construction. Work is planned in issues, and the current state is in the project status issue, [zwelz3/weft#32](https://github.com/zwelz3/weft/issues/32). [AGENTS.md](AGENTS.md) holds the rules every change follows, whether a person or an agent makes it.

## Reporting an issue

Open an issue on [zwelz3/weft](https://github.com/zwelz3/weft/issues) with the Python version and environment, how Weft and the toolkit bindings were installed, and a minimal model or command that shows the problem with its output.

## Development environment

1. Install [pixi](https://pixi.sh).
2. Run `pixi run -e dev first`.

`first` creates the `dev` environment with an editable install of Weft, builds the sysml-toolkit bindings (`pixi run -e dev toolkit`), and runs the lint checks, the tests, the translation and validation of `docs/SPEC.md` (`spec-validate`), and the documentation build. Report any error it produces as an issue.

The bindings are built from source because their package name, `sysmlv2`, belongs to an unrelated project on PyPI (decision 0002). `scripts/build_toolkit.py` clones sysml-toolkit at the commit in `toolkit/pins.toml`, applies the patch series in `toolkit/patches/` (decision 0011), builds the wheel with maturin, and places the toolkit's license, a notice of the modifications, and the third-party notices in the wheel; the `dev` environment supplies git, Rust, and maturin. The script refuses a crate whose declared license is not in its `PERMITTED_LICENSES` (AGENTS.md rule 13). It also refuses a crate whose license files do not satisfy its declaration, and a crate with a license file that the comparison does not accept. The script collects from each crate the files at the top of its package whose names start with `licence`, `license`, `copying`, `notice`, `unlicense`, or `copyright` (`LICENSE_FILE`), and checks and ships only those; a file elsewhere in the crate is not checked. A file is accepted when it consists of one or more license texts of `toolkit/licenses/` and recorded notice lines, or when `toolkit/licenses.toml` records its SHA-256. The comparison reads a file as words, where a word is a run of letters and digits, so the list label `1.` or `(a)` is the word `1` or `a`. Where a license text has a list label at the start of a line, a file may hold that label, a bullet, or no label. The comparison ignores case, whitespace, punctuation, and a hyphen inside a word or at a line break, and reads `licence` as `license` and `https` as `http`. Each text may start with a title its record lists, Apache-2.0 may omit its heading and its appendix, and a BSD-3-Clause holder field matches its own wording or a recorded value. A line is dropped as a notice only when its words, read the same way, equal those of a `[[notice]]` in `toolkit/licenses.toml`, with `©` and `(c)` read alike. A file with a character other than a letter, a digit, whitespace, or the punctuation `ALLOWED_PUNCTUATION` lists holds no license, and so does a file with no words left once its notices are dropped. A file also holds no license when one of its lines holds no letter or digit and is neither blank nor one run of one repeated character, such as `-----`, or when two adjacent whitespace-separated tokens of the file hold no letter or digit. When every non-blank line of a file starts with the same token without a letter or digit, as with a comment prefix, that token is left out of each line first. `toolkit/licenses.toml` records where each text was copied from.

The tests that derive a model run the bindings against the standard library in that checkout, `build/toolkit/sysml-toolkit/spec-refs/SysML-v2-Release/sysml.library`, or in the directory the `WEFT_SYSML_LIBRARY` environment variable names. They skip when the variable is unset and the checkout's library does not exist, and they fail when the variable names a directory that does not exist. `python scripts/build_toolkit.py --library DIR` checks out only the library at the pinned commit, into `DIR/sysml.library`, which is what CI's test jobs do. The `weft` command itself reads the library from `--library`, then from `WEFT_SYSML_LIBRARY`, then from the per-user directory that `weft library install` fills from the same pin (decision 0021); the tests do not read that directory. `src/weft/data/pins.toml` is the copy of `toolkit/pins.toml` the package ships, and a change to one pin file is made in both.

Without pixi, a virtual environment works too: build the bindings with `python scripts/build_toolkit.py --install` (git, rustup or a Rust toolchain at the version the toolkit's `rust-toolchain.toml` names, and maturin on the path), then run `pip install -e ".[dev]"` and `pytest`. `--install` uses `uv pip` in an environment that has no pip (`docs/installation.md`, which also gives the installation from a release). CI does not run `--install`. Its `toolkit-wheel` job builds the bindings wheel with `python scripts/build_toolkit.py --out wheelhouse`, and on Linux adds `--manylinux` with the version `BINDINGS_MANYLINUX` sets, so that the wheel installs on glibc 2.28 or later. Its `pip-install` job installs the wheel the `build` job built, with the `dev` extra and after the bindings wheel, into a clean virtual environment. The job runs `pytest --pyargs weft` from a directory outside the checkout, which tests the installed package, and then runs `pytest` in the checkout, which tests `src/weft`.

### Recording a license file the build refuses

When a pin moves, a crate's license file can change, and the build then stops with a message that names the crate, the path of the file, its SHA-256, each line that looks like a copyright notice and is not recorded (`unrecorded notice: '...'`), each refused character, and the file's full text. Read the text before recording anything. Then add one of these entries to `toolkit/licenses.toml`:

- A copyright line that states only a copyright notice and its holders: a `[[notice]]` with the line as `text` and an entry `<crate> <version> <file>` in `read-in`, or that entry added to the `read-in` of the existing notice with the same text.
- A BSD-3-Clause file whose holder field names a holder, which the refusal reports as `unrecorded holder field:`: the holder's words in that field's `values`.
- A file that holds anything else, such as a dual-license statement or a license for files the crate does not compile: a `[[reviewed]]` with the `sha256` the message printed, `carries` (the licenses the file grants, or `[]`), `read-in` (`<file> of the crate <crate> <version> from crates.io`), and `review` (what the file holds and why it obliges a redistributor of the wheel to nothing more). A file that adds a restriction is not recorded; the crate is not permitted.

For example, a new release of `getrandom` whose `LICENSE-MIT` reads `Copyright (c) 2018-2027 The rust-random Project Developers` stops the build with `unrecorded notice: 'Copyright (c) 2018-2027 The rust-random Project Developers'`. The line states a copyright notice and its holder, so it is recorded as:

```toml
[[notice]]
text = "Copyright (c) 2018-2027 The rust-random Project Developers"
read-in = ["getrandom 0.4.4 LICENSE-MIT"]
```

The old line's `read-in` entry is removed when no crate of the build carries it any longer.

## Checks

| Command | What it does |
|---|---|
| `pixi run -e dev lint-fix` | Formats `pyproject.toml`, sorts and formats the Python sources, and applies ruff's fixes |
| `pixi run -e dev lint-check` | Checks the same without changing files, and runs mypy |
| `pixi run -e dev test` | Runs the test suite, with coverage and reports under `build/reports/` |
| `pixi run -e dev spec-validate` | Translates `docs/SPEC.md` with specl, failing on any parser warning, and validates the graph against specl's shapes |
| `pixi run -e dev spec-score` | Reports the specification's maturity and implementation progress |
| `pixi run -e dev build_html_docs` | Stages the specification graph (`spec-publish`), generates the API reference (`autogen`), the `weft.toml` reference, and the model pages (`generated-pages`), and builds the documentation into `build/docs/` |
| `pixi run -e dev toolkit` | Rebuilds and reinstalls the toolkit bindings after a pin or a patch changes |

The tools are [pyproject-fmt](https://pyproject-fmt.readthedocs.io/), [ssort](https://github.com/bwhmather/ssort), [ruff](https://docs.astral.sh/ruff/), and [mypy](https://mypy-lang.org/). Each is pinned to one release in `pixi.toml` and in the `lint` extra of `pyproject.toml`, and a test compares the two, so that a new release of a tool does not change what `lint-check` reports; a pull request that moves a pin fixes what the new release reports. Tests live in `src/weft/test/` and run as part of the installed package (`pytest --pyargs weft`); a test that reads repository files marks itself with `needs_checkout` from `weft.test._checkout`, so it skips against an installed wheel.

## Documentation

The documentation is built with Sphinx and MyST from `docs/`: every decision record, plan, review, and outreach draft is a page, and the API reference is generated from the package's docstrings into `docs/auto/`, which is not committed. Docstrings follow the Google convention and state a public interface's contract (AGENTS.md rule 14). `scripts/build_docs_pages.py` generates two more sets of pages that are not committed: `docs/weft-toml.md`, the reference of `weft.toml`, from `weft.configuration.SCHEMA`, and `docs/models/`, the pages `weft docs` writes for each directory of `models/` that holds a `weft.toml`, at the checkout's `HEAD`. The model pages need the sysml-toolkit bindings, a standard library, and the commits the models' tags record; without one of them the Models page states what is absent and the rest of the documentation builds. The build makes no network request for them. CI builds the documentation on every pull request and publishes it to GitHub Pages from `main`. The CI job installs the bindings and the standard library and sets `WEFT_DOCS_REQUIRE_MODELS`, with which the script fails when a model's pages are not generated.

## Pull requests

A pull request targets `main`, or the branch of the pull request it depends on. It links the issue it addresses, describes what it changes and why, and passes CI. AGENTS.md rule 19 states how it is merged.

A change to holonic goes to [zwelz3/holonic](https://github.com/zwelz3/holonic) as a pull request of its own, and a change to sysml-toolkit goes into `toolkit/patches/` as a `git format-patch` file against the pinned commit (AGENTS.md rule 20).

## Versioning

The version is written in two places: `__version__` in `src/weft/__init__.py` and `version:` in the front matter of `docs/SPEC.md`. Flit reads `__version__` into the package metadata, and `docs/conf.py` reads it back from there. A test fails when the two places differ. Both change only in a release commit, together with the release's entry in `CHANGELOG.md`, and a test fails when `__version__` differs from the newest released heading in the changelog, the first `## [x.y.z]` heading in the file, or when that heading has no entry under it (AGENTS.md rules 10 and 16). Until the changelog has a released heading, the test requires the version `VERSION_BEFORE_THE_FIRST_RELEASE` in `src/weft/test/test_package.py` names.

A release is the tag `v` followed by `__version__`, pushed on the release commit. [RELEASING.md](RELEASING.md) is the checklist a maintainer follows for a release. CI's `release-tag` job runs `scripts/check_release_tag.py` at the start of a tag's run. It fails when the tag differs from the version, when the newest released heading of `CHANGELOG.md` is another version, or when the commit is not the one that puts that heading on `main` (for a release pull request, its merge commit). On every other run the job does nothing and succeeds. Only `release-assets` needs it, so the other jobs of a wrong tag's run do not wait on it. On every run, CI's `release-assets` job gathers the bindings wheels for Linux, Windows, and macOS and Weft's wheel and sdist after every other check passes, checks the set and the notices in each bindings wheel, and keeps the set as the workflow artifact `release-assets`. On the tag, `release-assets` also fails when the tag differs from the version or the tagged commit is not on `main`, and the `release` job then attaches the assets to the tag's GitHub release, which it creates as a draft when the tag has none. A tag's run builds the bindings wheels and restores none from the cache. When a job that `release-assets` needs fails in a tag's run, `release-assets` and `release` are skipped and no release is created or changed. When `release-tag` reports a wrong tag, the remedy is to move the tag, as RELEASING.md describes. For a failure whose cause is outside the commit, the remedy is to re-run the failed jobs of that run, which then runs the two skipped jobs. The variables `RELEASE_BINDINGS` and `BINDINGS_LOCAL_VERSION` at the top of `.github/workflows/ci.yml` state whether a release carries the bindings wheels and which local version label their version takes. Neither package is uploaded to PyPI: the name `sysmlv2` there belongs to an unrelated project (decision 0002), and Weft's distribution, `mdd-weft`, is not uploaded.
