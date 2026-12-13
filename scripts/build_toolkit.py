"""Build the sysml-toolkit Python bindings Weft runs against.

Clones sysml-toolkit at the commit in ``toolkit/pins.toml``, checks that its
standard-library submodule resolves to the pinned commit, applies the patch
series in ``toolkit/patches/`` in name order (decision 0011), and builds an
abi3 wheel with maturin into ``build/toolkit/wheelhouse``.

Usage::

    python scripts/build_toolkit.py [--install] [--out DIR]
    python scripts/build_toolkit.py --library DIR

``--install`` installs the wheel into the running interpreter's environment,
with ``python -m pip`` when that environment has pip and with ``uv pip`` when
it does not and ``uv`` is on the path. Requires git, a Rust toolchain at the
version the toolkit's workspace manifest names, and maturin.

``--library`` builds nothing: it checks out only the ``sysml.library``
directory of SysML-v2-Release at the pinned library commit into ``DIR`` and
prints the library's path. Requires git.
"""

from __future__ import annotations

import argparse
import importlib.util
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPOSITORY = "https://github.com/Open-MBEE/sysml-toolkit"
LIBRARY_SUBMODULE = "spec-refs/SysML-v2-Release"
LIBRARY_REPOSITORY = "https://github.com/Systems-Modeling/SysML-v2-Release"
LIBRARY_DIRECTORY = "sysml.library"


def run(*args: str | Path, cwd: Path | None = None) -> str:
    """Run a command and return its standard output.

    Raises:
        SystemExit: The command exited with a non-zero status. The message names
            the command and carries its standard error.
    """
    command = [str(a) for a in args]
    result = subprocess.run(command, cwd=cwd, check=False, capture_output=True, text=True)
    if result.returncode:
        sys.exit(
            f"{shlex.join(command)} exited with status {result.returncode}:\n"
            f"{result.stderr.strip()}"
        )
    return result.stdout.strip()


def checkout(source: Path, commit: str, library: str) -> None:
    """Fetch the pinned toolkit commit and its pinned standard library into ``source``."""
    if not (source / ".git").is_dir():
        source.mkdir(parents=True, exist_ok=True)
        run("git", "init", "-q", cwd=source)
        run("git", "remote", "add", "origin", REPOSITORY, cwd=source)
    run("git", "fetch", "-q", "--depth", "1", "origin", commit, cwd=source)
    run("git", "checkout", "-q", "--force", "FETCH_HEAD", cwd=source)
    run("git", "clean", "-q", "-fdx", "-e", "target", cwd=source)
    run("git", "submodule", "update", "-q", "--init", "--depth", "1", LIBRARY_SUBMODULE, cwd=source)
    actual = run("git", "-C", LIBRARY_SUBMODULE, "rev-parse", "HEAD", cwd=source)
    if actual != library:
        sys.exit(f"{LIBRARY_SUBMODULE} is at {actual}; toolkit/pins.toml pins {library}")


def fetch_library(destination: Path, library: str) -> Path:
    """Check out the pinned standard library into ``destination`` and return its directory."""
    if not (destination / ".git").is_dir():
        destination.mkdir(parents=True, exist_ok=True)
        run("git", "init", "-q", cwd=destination)
        run("git", "remote", "add", "origin", LIBRARY_REPOSITORY, cwd=destination)
        run("git", "sparse-checkout", "set", LIBRARY_DIRECTORY, cwd=destination)
    run(
        "git",
        "fetch",
        "-q",
        "--depth",
        "1",
        "--filter=blob:none",
        "origin",
        library,
        cwd=destination,
    )
    run("git", "checkout", "-q", "--force", "FETCH_HEAD", cwd=destination)
    return destination / LIBRARY_DIRECTORY


def apply_patches(source: Path) -> list[Path]:
    """Apply every patch in ``toolkit/patches`` in name order and return them."""
    patches = sorted((ROOT / "toolkit" / "patches").glob("*.patch"))
    for patch in patches:
        run("git", "apply", "--index", patch, cwd=source)
    return patches


def installer() -> list[str]:
    """Return the command prefix that installs a wheel into the running interpreter's environment.

    Raises:
        SystemExit: The environment has no pip and ``uv`` is not on the path.
    """
    if importlib.util.find_spec("pip") is not None:
        return [sys.executable, "-m", "pip", "install", "--force-reinstall"]
    uv = shutil.which("uv")
    if uv is not None:
        return [uv, "pip", "install", "--python", sys.executable, "--reinstall"]
    sys.exit(
        f"--install needs pip or uv: {sys.executable} has no pip module, and uv is not on the "
        "path. Install pip into the environment (python -m ensurepip) or install uv."
    )


def main(argv: list[str] | None = None) -> int:
    """Build, and optionally install, the patched bindings."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "toolkit" / "wheelhouse")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--library", type=Path, metavar="DIR")
    args = parser.parse_args(argv)

    pins = tomllib.loads((ROOT / "toolkit" / "pins.toml").read_text(encoding="utf-8"))
    if args.library:
        print(fetch_library(args.library, pins["library"]))
        return 0
    install = installer() if args.install else None
    source = ROOT / "build" / "toolkit" / "sysml-toolkit"
    checkout(source, pins["toolkit"], pins["library"])
    patches = apply_patches(source)
    print(f"sysml-toolkit {pins['toolkit'][:12]} with {len(patches)} patch(es)")

    manifest = source / "crates" / "sysmlv2-py" / "Cargo.toml"
    subprocess.run(
        ["maturin", "build", "--release", "--manifest-path", str(manifest), "--out", str(args.out)],
        check=True,
    )
    if install is not None:
        wheels = sorted(args.out.glob("sysmlv2-*.whl"), key=lambda p: p.stat().st_mtime)
        subprocess.run([*install, str(wheels[-1])], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
