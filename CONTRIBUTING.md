# Contributing

Weft is in design and moving to construction. Work is planned in issues, and the current state is in the project status issue, [zwelz3/weft#32](https://github.com/zwelz3/weft/issues/32). [AGENTS.md](AGENTS.md) holds the rules every change follows, whether a person or an agent makes it.

## Reporting an issue

Open an issue on [zwelz3/weft](https://github.com/zwelz3/weft/issues) with the Python version and environment, how Weft and the toolkit bindings were installed, and a minimal model or command that shows the problem with its output.

## Development environment

1. Install [pixi](https://pixi.sh).
2. Run `pixi run -e dev first`.

`first` creates the `dev` environment with an editable install of Weft, builds the sysml-toolkit bindings (`pixi run -e dev toolkit`), and runs the lint checks, the tests, the translation and validation of `docs/SPEC.md` (`spec-validate`), and the documentation build. Report any error it produces as an issue.

The bindings are built from source because their package name, `sysmlv2`, belongs to an unrelated project on PyPI (decision 0002). `scripts/build_toolkit.py` clones sysml-toolkit at the commit in `toolkit/pins.toml`, applies the patch series in `toolkit/patches/` (decision 0011), and builds the wheel with maturin; the `dev` environment supplies git, Rust, and maturin.

The tests that derive a model run the bindings against the standard library in that checkout, `build/toolkit/sysml-toolkit/spec-refs/SysML-v2-Release/sysml.library`, or in the directory the `WEFT_SYSML_LIBRARY` environment variable names. They skip when the variable is unset and the checkout's library does not exist, and they fail when the variable names a directory that does not exist. `python scripts/build_toolkit.py --library DIR` checks out only the library at the pinned commit, into `DIR/sysml.library`, which is what CI's test jobs do. The `weft` command itself reads the library from `--library`, then from `WEFT_SYSML_LIBRARY`, then from the per-user directory that `weft library install` fills from the same pin (decision 0021); the tests do not read that directory. `src/weft/data/pins.toml` is the copy of `toolkit/pins.toml` the package ships, and a change to one pin file is made in both.

Without pixi, a virtual environment works too: build the bindings with `python scripts/build_toolkit.py --install` (git, a Rust toolchain at the version the toolkit's workspace manifest names, and maturin on the path), then run `pip install -e ".[dev]"` and `pytest`. CI does not run `--install`. Its `toolkit-wheel` job builds the bindings wheel with `python scripts/build_toolkit.py --out wheelhouse`, and its `pip-install` job installs that wheel into a clean virtual environment, then runs `pip install ".[dev]"` without `-e` and `pytest`.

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

The tools are [pyproject-fmt](https://pyproject-fmt.readthedocs.io/), [ssort](https://github.com/bwhmather/ssort), [ruff](https://docs.astral.sh/ruff/), and [mypy](https://mypy-lang.org/). Tests live in `src/weft/test/` and run as part of the installed package (`pytest --pyargs weft`); a test that reads repository files marks itself with `needs_checkout` from `weft.test._checkout`, so it skips against an installed wheel.

## Documentation

The documentation is built with Sphinx and MyST from `docs/`: every decision record, plan, review, and outreach draft is a page, and the API reference is generated from the package's docstrings into `docs/auto/`, which is not committed. Docstrings follow the Google convention and state a public interface's contract (AGENTS.md rule 14). `scripts/build_docs_pages.py` generates two more sets of pages that are not committed: `docs/weft-toml.md`, the reference of `weft.toml`, from `weft.configuration.SCHEMA`, and `docs/models/`, the pages `weft docs` writes for each directory of `models/` that holds a `weft.toml`, at the checkout's `HEAD`. The model pages need the sysml-toolkit bindings, a standard library, and the commits the models' tags record; without one of them the Models page states what is absent and the rest of the documentation builds. The build makes no network request for them. CI builds the documentation on every pull request and publishes it to GitHub Pages from `main`. The CI job installs the bindings and the standard library and sets `WEFT_DOCS_REQUIRE_MODELS`, with which the script fails when a model's pages are not generated.

## Pull requests

A pull request targets `main`, or the branch of the pull request it depends on. It links the issue it addresses, describes what it changes and why, and passes CI. AGENTS.md rule 19 states how it is merged.

A change to holonic goes to [zwelz3/holonic](https://github.com/zwelz3/holonic) as a pull request of its own, and a change to sysml-toolkit goes into `toolkit/patches/` as a `git format-patch` file against the pinned commit (AGENTS.md rule 20).

## Versioning

The version is written in two places: `__version__` in `src/weft/__init__.py` and `version:` in the front matter of `docs/SPEC.md`. Flit reads `__version__` into the package metadata, and `docs/conf.py` reads it back from there. A test fails when the two places differ. Both change only in a release commit, together with the release's entry in `CHANGELOG.md`, and a test fails when `__version__` differs from the newest released heading in the changelog, the first `## [x.y.z]` heading in the file, or when that heading has no entry under it (AGENTS.md rules 10 and 16). Until the changelog has a released heading, the test requires the version `VERSION_BEFORE_THE_FIRST_RELEASE` in `src/weft/test/test_package.py` names.
