# Installation

Weft runs on Python 3.11 or later with git on the path, whichever way it is installed, and needs three things: the distribution `mdd-weft`, which provides the Python package `weft` and the command `weft`, the sysml-toolkit bindings (the Python package `sysmlv2`), and a directory holding the SysML v2 standard library.

Neither distribution is installed from PyPI. Weft is not uploaded there. The names `weft` and `sysmlv2` on PyPI belong to unrelated projects, so `pip install weft` and `pip install sysmlv2` install something else (decision [0002](decisions/0002-sysml-toolkit-for-parsing-and-checking.md) records the second). Both come from a release's assets or from a checkout of [zwelz3/weft](https://github.com/zwelz3/weft).

Because Weft is not on PyPI, `pip install --upgrade mdd-weft`, and installing a project that declares the dependency `mdd-weft` by name, look the name up on PyPI and do not install Weft's release. A project that depends on Weft declares a direct reference to the release's wheel:

```
mdd-weft @ https://github.com/zwelz3/weft/releases/download/v<version>/mdd_weft-<version>-py3-none-any.whl
```

## Installing from a release

Installing from a release takes no compiler. On a pushed tag `v<version>`, the `release` job of `.github/workflows/ci.yml` attaches these assets to the tag's GitHub release:

| Asset | Where it installs |
|---|---|
| `sysmlv2-<toolkit version>+weft.8-cp39-abi3-manylinux_2_28_x86_64.whl` | Linux on x86-64 with glibc 2.28 or later, which includes a WSL distribution |
| `sysmlv2-<toolkit version>+weft.8-cp39-abi3-win_amd64.whl` | Windows on x86-64 |
| `sysmlv2-<toolkit version>+weft.8-cp39-abi3-macosx_<n>_arm64.whl` | macOS on Apple silicon |
| `mdd_weft-<version>-py3-none-any.whl` | Every platform |
| `mdd_weft-<version>.tar.gz` | The source distribution |

The `sysmlv2` wheels are the bindings built from the commit `toolkit/pins.toml` pins with the patch series in `toolkit/patches/` applied. Their version is the toolkit's version with the local version label that `BINDINGS_LOCAL_VERSION` sets, `weft.8` for the eight patches of the series, so the bindings of sysml-toolkit 0.13.0 are `0.13.0+weft.8`. They target the stable ABI (`abi3`), so one wheel per platform serves every supported Python version. The job creates the release as a draft when the tag has none, and the assets are public once the maintainer publishes the release.

The bindings are a modified build of sysml-toolkit, an Apache-2.0 work (decision [0011](decisions/0011-toolkit-patches.md)). Each `sysmlv2` wheel carries, in the `licenses` directory of its `dist-info`, the toolkit's license, `MODIFICATIONS.txt`, which names the pinned commit and each patch with the files it changes, `THIRD-PARTY.txt` with the license files of the crates the extension is compiled from, and the Rust standard library's copyright notices. Whether a release carries the `sysmlv2` wheels, and whether their version takes a local version label, are the two variables `RELEASE_BINDINGS` and `BINDINGS_LOCAL_VERSION` at the top of the workflow.

Download the bindings wheel for the platform and Weft's wheel into one directory, from the release's page or with the GitHub CLI:

```sh
gh release download v<version> --repo zwelz3/weft --pattern "sysmlv2-*manylinux*.whl" --pattern "mdd_weft-*.whl"
```

Then install the bindings wheel first, and Weft's wheel with the `mcp` extra, into a virtual environment:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install sysmlv2-*.whl
python -m pip install "mdd_weft-<version>-py3-none-any.whl[mcp]"
```

`uv venv` makes an environment without pip unless it is given `--seed`. In an environment without pip, `pip install` runs another interpreter's pip, when one is on the path, and does not install into the environment, and `python -m pip` fails with `No module named pip`. `uv pip install` takes the same arguments and installs into the active environment.

On Windows, activate the environment with `.venv\Scripts\activate` and give each wheel's full file name. The `mcp` extra installs the MCP Python SDK that `weft mcp` needs; `weft report` works without it.

To check the installation, run:

```sh
python -c "import sysmlv2, weft; from importlib.metadata import version; print(version('sysmlv2'), version('mdd-weft'))"
weft --help
```

The version of `sysmlv2` holds the local version label, which states the patch series the bindings carry. `sysmlv2.__version__` leaves the label out.

A platform without a wheel in the table (Linux on ARM, macOS on Intel, or Linux with a glibc older than 2.28) installs from a checkout.

## Installing from a checkout

A checkout builds the bindings from source with `scripts/build_toolkit.py`. The build needs git, Rust, and maturin. The script runs maturin in the toolkit checkout, so with rustup the build uses the toolchain the toolkit's `rust-toolchain.toml` names, and rustup installs it when it is absent. Without rustup, the build uses the `rustc` on the path.

### With pixi

[pixi](https://pixi.sh) supplies Python, git, Rust, and maturin. `pixi.toml` lists the platforms `linux-64` and `win-64`.

```sh
git clone https://github.com/zwelz3/weft
cd weft
pixi run -e dev toolkit
pixi run -e dev weft --help
```

`toolkit` builds the bindings and installs them into the `dev` environment, which holds an editable install of Weft. The repository commits no `pixi.lock`, so `pixi run` resolves the environment on its first run, and `pixi run --frozen` fails because it requires a lock file. [CONTRIBUTING.md](https://github.com/zwelz3/weft/blob/main/CONTRIBUTING.md) describes the checks a contributor runs in that environment.

### With a virtual environment

With git, rustup or a Rust toolchain, and maturin on the path, build and install the bindings into the active virtual environment, then install Weft:

```sh
python scripts/build_toolkit.py --install
pip install ".[mcp]"
```

`--install` installs the wheel with `python -m pip` when the environment has pip. In an environment without pip, such as one `uv venv` makes, it installs with `uv pip install --python <interpreter>` when `uv` is on the path, and `uv pip install ".[mcp]"` then installs Weft. When the environment has no pip and `uv` is not on the path, the script exits before it builds and names both.

`python scripts/build_toolkit.py --out DIR` builds the wheel into `DIR` without installing it.

Without further options, the wheel is tagged for the oldest manylinux policy that covers the glibc symbol versions the extension refers to on the machine that builds it. `--manylinux 2_28` links the extension with zig against glibc 2.28 and tags the wheel `manylinux_2_28`, so that it installs on Linux on x86-64 with glibc 2.28 or later. That option needs the Python package `ziglang` in the environment that runs maturin, and the script refuses it on a system other than Linux. CI builds the release's Linux wheel this way, with the version `BINDINGS_MANYLINUX` in `.github/workflows/ci.yml` sets.

## The standard library

Every command that reads the SysML v2 standard library finds it in the option `--library`, then in the environment variable `WEFT_SYSML_LIBRARY`, then in the per-user directory `weft library install` fills. The option and the variable each name the `sysml.library` directory of [SysML-v2-Release](https://github.com/Systems-Modeling/SysML-v2-Release) at the commit [VERSIONS.md](VERSIONS.md) records. In a checkout, `python scripts/build_toolkit.py --library DIR` checks out only that directory at the pinned commit and prints its path, `DIR/sysml.library`.

The directory can also be one above the library. Weft looks for two files of the library, `ScalarValues.kerml` and `SysML.sysml`, in the directory and at most eight levels below it, and refuses a directory in which one of them is not found. The option `--deep-library-search`, which every command that takes `--library` accepts, or the environment variable `WEFT_SYSML_LIBRARY_DEEP_SEARCH` with the value `1`, makes the search go below the eighth level. The variable also serves `weft library path` and a `weft mcp` that a client starts. Before the search goes below the eighth level, the command writes one line on standard error, which says that the search is not limited in depth and can take minutes in a large directory.

`weft library install` checks out the directory at the commit the package pins into the per-user directory, over the network. An installation from a release does not hold `scripts/build_toolkit.py`. These git commands make the same checkout in a directory of the reader's choice, whose `sysml-v2-release/sysml.library` is then the directory for `--library` or `WEFT_SYSML_LIBRARY` to name, with the SysML-v2-Release commit of the `sysml-toolkit` row of [VERSIONS.md](VERSIONS.md) in place of `<commit>`:

```sh
git init sysml-v2-release
cd sysml-v2-release
git remote add origin https://github.com/Systems-Modeling/SysML-v2-Release
git sparse-checkout set sysml.library
git fetch --depth 1 --filter=blob:none origin <commit>
git checkout FETCH_HEAD
```

Each command that reads the library, except `weft mcp`, lets sysml-toolkit keep a prepared copy of it in a per-user cache directory, which is `~/.cache/sysmlv2` on Linux unless `XDG_CACHE_HOME` is set, and which the environment variable `SYSMLV2_CACHE_DIR` moves ([Connecting an agent](guide/agent.md) describes the cache of `weft mcp`).

## Windows with WSL

A WSL distribution is a Linux system, and Windows is a separate one. Python in the distribution installs the `manylinux` wheel, and Python on Windows installs the `win_amd64` wheel. The bindings are a compiled extension, so a virtual environment made on one side does not serve the other, and each side that runs Weft has its own installation.

The `manylinux` wheel's file name states the oldest glibc it installs on, and `ldd --version` prints the distribution's glibc version. The wheel CI builds is tagged `manylinux_2_28`, so it installs on a distribution with glibc 2.28 or later, such as Debian 10 (glibc 2.28), Ubuntu 20.04 (glibc 2.31), Ubuntu 22.04 (glibc 2.35), Debian 12 (glibc 2.36), and Ubuntu 24.04 (glibc 2.39). A distribution whose own Python is older than 3.11 also needs a Python that Weft supports. A distribution with an older glibc builds the bindings from a checkout inside the distribution.

`--library` and `WEFT_SYSML_LIBRARY` take a path of the side Weft runs on. CI runs the test suite on Linux and on Windows with Python 3.11, 3.12, and 3.13.
