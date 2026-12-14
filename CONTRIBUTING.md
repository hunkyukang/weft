# Contributing

Weft is in design and moving to construction. Work is planned in issues, and the current state is in the project status issue, [zwelz3/weft#32](https://github.com/zwelz3/weft/issues/32). [AGENTS.md](AGENTS.md) holds the rules every change follows, whether a person or an agent makes it.

## Reporting an issue

Open an issue on [zwelz3/weft](https://github.com/zwelz3/weft/issues) with the Python version and environment, how Weft and the toolkit bindings were installed, and a minimal model or command that shows the problem with its output.

## Development environment

1. Install [pixi](https://pixi.sh).
2. Run `pixi run -e dev first`.

`first` creates the `dev` environment with an editable install of Weft, builds the sysml-toolkit bindings (`pixi run -e dev toolkit`), and runs the lint checks, the tests, the translation and validation of `docs/SPEC.md` (`spec-validate`), and the documentation build. Report any error it produces as an issue.

The bindings are built from source because their package name, `sysmlv2`, belongs to an unrelated project on PyPI (decision 0002). `scripts/build_toolkit.py` clones sysml-toolkit at the commit in `toolkit/pins.toml`, applies the patch series in `toolkit/patches/` (decision 0011), builds the wheel with maturin, and places the toolkit's license, a notice of the modifications, and the third-party notices in the wheel; the `dev` environment supplies git, Rust, and maturin. The script refuses a crate whose declared license is not in its `PERMITTED_LICENSES` (AGENTS.md rule 13). It also refuses a crate whose license files do not satisfy its declaration. A license file holds a permitted license when, apart from a title and the variations the SPDX matching guidelines allow in case, whitespace, punctuation, comment prefixes, and hyphenation, the file consists of that license's text in `toolkit/licenses/`. A copyright or rights line passes only when `toolkit/licenses.toml` records it verbatim, and a holder field of BSD-3-Clause only when the file records the value. A file with a character other than a letter, a digit, whitespace, or listed punctuation holds no license. Every collected license file either holds only permitted texts or is recorded in `toolkit/licenses.toml` by its SHA-256 as read, with what it holds; any other file stops the build, and the error prints the crate, the file, the unrecorded line or refused character, and the file's SHA-256 and text. `toolkit/licenses.toml` records where each text was copied from.

The tests that derive a model run the bindings against the standard library in that checkout, `build/toolkit/sysml-toolkit/spec-refs/SysML-v2-Release/sysml.library`, or in the directory the `WEFT_SYSML_LIBRARY` environment variable names. They skip when the variable is unset and the checkout's library does not exist, and they fail when the variable names a directory that does not exist. `python scripts/build_toolkit.py --library DIR` checks out only the library at the pinned commit, into `DIR/sysml.library`, which is what CI's test jobs do.

Without pixi, a virtual environment works too: build the bindings with `python scripts/build_toolkit.py --install` (git, rustup or a Rust toolchain at the version the toolkit's `rust-toolchain.toml` names, and maturin on the path), then run `pip install -e ".[dev]"` and `pytest`. `--install` uses `uv pip` in an environment that has no pip (`docs/installation.md`, which also gives the installation from a release). CI does not run `--install`. Its `toolkit-wheel` job builds the bindings wheel with `python scripts/build_toolkit.py --out wheelhouse`. Its `pip-install` job installs the wheel the `build` job built, with the `dev` extra and after the bindings wheel, into a clean virtual environment. The job runs `pytest --pyargs weft` from a directory outside the checkout, which tests the installed package, and then runs `pytest` in the checkout, which tests `src/weft`.

## Checks

| Command | What it does |
|---|---|
| `pixi run -e dev lint-fix` | Formats `pyproject.toml`, sorts and formats the Python sources, and applies ruff's fixes |
| `pixi run -e dev lint-check` | Checks the same without changing files, and runs mypy |
| `pixi run -e dev test` | Runs the test suite, with coverage and reports under `build/reports/` |
| `pixi run -e dev spec-validate` | Translates `docs/SPEC.md` with specl, failing on any parser warning, and validates the graph against specl's shapes |
| `pixi run -e dev spec-score` | Reports the specification's maturity and implementation progress |
| `pixi run -e dev build_html_docs` | Stages the specification graph (`spec-publish`), generates the API reference, and builds the documentation into `build/docs/` |
| `pixi run -e dev toolkit` | Rebuilds and reinstalls the toolkit bindings after a pin or a patch changes |

The tools are [pyproject-fmt](https://pyproject-fmt.readthedocs.io/), [ssort](https://github.com/bwhmather/ssort), [ruff](https://docs.astral.sh/ruff/), and [mypy](https://mypy-lang.org/). Tests live in `src/weft/test/` and run as part of the installed package (`pytest --pyargs weft`); a test that reads repository files marks itself with `needs_checkout` from `weft.test._checkout`, so it skips against an installed wheel.

## Documentation

The documentation is built with Sphinx and MyST from `docs/`: every decision record, plan, review, and outreach draft is a page, and the API reference is generated from the package's docstrings into `docs/auto/`, which is not committed. Docstrings follow the Google convention and state a public interface's contract (AGENTS.md rule 14). CI builds the documentation on every pull request and publishes it to GitHub Pages from `main`.

## Pull requests

A pull request targets `main`, or the branch of the pull request it depends on. It links the issue it addresses, describes what it changes and why, and passes CI. AGENTS.md rule 19 states how it is merged.

A change to holonic goes to [zwelz3/holonic](https://github.com/zwelz3/holonic) as a pull request of its own, and a change to sysml-toolkit goes into `toolkit/patches/` as a `git format-patch` file against the pinned commit (AGENTS.md rule 20).

## Versioning

The version is written in two places: `__version__` in `src/weft/__init__.py` and `version:` in the front matter of `docs/SPEC.md`. Flit reads `__version__` into the package metadata, and `docs/conf.py` reads it back from there. A test fails when the two places differ. Both change only in a release commit, together with the release's entry in `CHANGELOG.md`, and a test fails when `__version__` differs from the newest released heading in the changelog, the first `## [x.y.z]` heading in the file, or when that heading has no entry under it (AGENTS.md rules 10 and 16). Until the changelog has a released heading, the test requires the version `VERSION_BEFORE_THE_FIRST_RELEASE` in `src/weft/test/test_package.py` names.

A release is the tag `v` followed by `__version__`, pushed on the release commit. On every run, CI's `release-assets` job gathers the bindings wheels for Linux, Windows, and macOS and Weft's wheel and sdist after every other check passes, checks the set and the notices in each bindings wheel, and keeps the set as the workflow artifact `release-assets`. On the tag, that job fails when the tag differs from the version or the tagged commit is not on `main`, and the `release` job then attaches the assets to the tag's GitHub release, which it creates as a draft when the tag has none. A tag's run builds the bindings wheels and restores none from the cache. When any job of a tag's run fails, `release-assets` and `release` are skipped and no release is created or changed. The remedy is to re-run the failed jobs of that run, which then runs the two skipped jobs. The variables `RELEASE_BINDINGS` and `BINDINGS_LOCAL_VERSION` at the top of `.github/workflows/ci.yml` state whether a release carries the bindings wheels and which local version label their version takes. Neither package is uploaded to PyPI: the name `sysmlv2` there belongs to an unrelated project (decision 0002), and Weft's distribution, `mdd-weft`, is not uploaded.
