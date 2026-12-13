"""The toolkit build script reports why a failing git step failed."""

import importlib.util
import subprocess
import sys
import tomllib

import pytest

from weft.test._checkout import ROOT, needs_checkout

pytestmark = needs_checkout


@pytest.fixture
def build_toolkit():
    spec = importlib.util.spec_from_file_location(
        "build_toolkit", ROOT / "scripts/build_toolkit.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_run_returns_standard_output(build_toolkit):
    assert build_toolkit.run(sys.executable, "-c", "print('built')") == "built"


def test_a_failing_command_exits_with_its_standard_error(build_toolkit):
    failing = "import sys; sys.stderr.write('error: no such commit'); sys.exit(3)"
    with pytest.raises(SystemExit) as exit_info:
        build_toolkit.run(sys.executable, "-c", failing)
    message = str(exit_info.value.code)
    assert "exited with status 3" in message
    assert "error: no such commit" in message


def test_a_stale_patch_is_named_with_gits_message(build_toolkit, tmp_path, monkeypatch):
    source = tmp_path / "sysml-toolkit"
    source.mkdir()
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    patches = tmp_path / "toolkit" / "patches"
    patches.mkdir(parents=True)
    (patches / "0001-stale.patch").write_text(
        "--- a/absent.txt\n+++ b/absent.txt\n@@ -1 +1 @@\n-before\n+after\n", encoding="utf-8"
    )
    monkeypatch.setattr(build_toolkit, "ROOT", tmp_path)
    with pytest.raises(SystemExit) as exit_info:
        build_toolkit.apply_patches(source)
    message = str(exit_info.value.code)
    assert "0001-stale.patch" in message
    assert "absent.txt" in message


def test_ci_and_the_pixi_task_build_the_bindings_with_the_script():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "python scripts/build_toolkit.py --out wheelhouse" in workflow
    assert "maturin build" not in workflow
    pixi = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))
    task = pixi["feature"]["tasks-toolkit"]["tasks"]["toolkit"]
    assert task["cmd"] == "python scripts/build_toolkit.py --install"


def test_library_checks_out_only_the_pinned_standard_library(build_toolkit, tmp_path, monkeypatch):
    commands = []

    def record(*args, cwd=None):
        commands.append(args)
        return ""

    monkeypatch.setattr(build_toolkit, "run", record)
    monkeypatch.setattr(build_toolkit.subprocess, "run", None)
    assert build_toolkit.main(["--library", str(tmp_path / "library")]) == 0
    pins = tomllib.loads((ROOT / "toolkit" / "pins.toml").read_text(encoding="utf-8"))
    assert ("git", "sparse-checkout", "set", "sysml.library") in commands
    assert any(
        command[:2] == ("git", "fetch") and pins["library"] in command for command in commands
    )


@pytest.fixture
def built_wheel(build_toolkit, tmp_path, monkeypatch):
    """Replace the checkout, the patches, and maturin, and return the wheel a build leaves
    and the commands ``main`` runs after it."""
    wheel = tmp_path / "wheelhouse" / "sysmlv2-0.0.0-cp39-abi3-any.whl"
    commands = []

    def record(command, check):
        assert check
        if command[0] == "maturin":
            wheel.parent.mkdir()
            wheel.touch()
        else:
            commands.append(command)

    monkeypatch.setattr(build_toolkit, "checkout", lambda *args: None)
    monkeypatch.setattr(build_toolkit, "apply_patches", lambda source: [])
    monkeypatch.setattr(build_toolkit.subprocess, "run", record)
    return wheel, commands


def environment(build_toolkit, monkeypatch, pip, uv):
    monkeypatch.setattr(
        build_toolkit.importlib.util, "find_spec", lambda name: object() if pip else None
    )
    monkeypatch.setattr(build_toolkit.shutil, "which", lambda name: uv)


def test_install_uses_pip_where_the_environment_has_it(build_toolkit, built_wheel, monkeypatch):
    wheel, commands = built_wheel
    environment(build_toolkit, monkeypatch, pip=True, uv="/bin/uv")
    assert build_toolkit.main(["--install", "--out", str(wheel.parent)]) == 0
    assert commands == [[sys.executable, "-m", "pip", "install", "--force-reinstall", str(wheel)]]


def test_install_uses_uv_in_an_environment_without_pip(build_toolkit, built_wheel, monkeypatch):
    wheel, commands = built_wheel
    environment(build_toolkit, monkeypatch, pip=False, uv="/bin/uv")
    assert build_toolkit.main(["--install", "--out", str(wheel.parent)]) == 0
    assert commands == [
        ["/bin/uv", "pip", "install", "--python", sys.executable, "--reinstall", str(wheel)]
    ]


def test_install_without_pip_or_uv_names_both_before_building(
    build_toolkit, built_wheel, monkeypatch
):
    wheel, commands = built_wheel
    environment(build_toolkit, monkeypatch, pip=False, uv=None)
    with pytest.raises(SystemExit) as exit_info:
        build_toolkit.main(["--install", "--out", str(wheel.parent)])
    message = str(exit_info.value.code)
    assert "pip" in message and "uv" in message
    assert not wheel.exists()
    assert commands == []


def test_a_build_without_install_installs_nothing(build_toolkit, built_wheel, monkeypatch):
    wheel, commands = built_wheel
    environment(build_toolkit, monkeypatch, pip=False, uv=None)
    assert build_toolkit.main(["--out", str(wheel.parent)]) == 0
    assert wheel.exists()
    assert commands == []
