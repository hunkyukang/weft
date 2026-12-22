"""The toolkit build script: its git steps, its build path with git, cargo, rustc, and maturin
replaced at ``subprocess.run``, the notices it places in the wheel, and its installer."""

import base64
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

from weft.test._checkout import ROOT, find_checkout, needs_checkout

if find_checkout() is None:
    pytest.skip("not running from a source checkout", allow_module_level=True)

pytestmark = needs_checkout


TEST_NOTICES = (
    "Copyright (c) 2026 The Leftpad Developers",
    "Copyright (c) 2018, the respective contributors.",
    "All rights reserved.",
)


@pytest.fixture
def build_toolkit():
    spec = importlib.util.spec_from_file_location(
        "build_toolkit", ROOT / "scripts/build_toolkit.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    namespace = vars(module)
    namespace["NOTICES"] |= set().union(*map(namespace["notice_forms"], TEST_NOTICES))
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
    _, _, step = workflow.partition("      - name: Build the patched bindings\n")
    commands, _, _ = step.partition("        run: |\n")[2].partition("\n\n")
    assert [line.strip() for line in commands.splitlines()] == [
        'python -m pip install "maturin>=1.5,<2" ${MANYLINUX:+"ziglang==0.15.2"}',
        "python scripts/build_toolkit.py --out wheelhouse"
        ' ${BINDINGS_LOCAL_VERSION:+--local-version "${BINDINGS_LOCAL_VERSION}"}'
        ' ${MANYLINUX:+--manylinux "${MANYLINUX}"}',
        "cd build/toolkit/sysml-toolkit",
        "channel=$(sed -n 's/^channel = \"\\(.*\\)\"/\\1/p' rust-toolchain.toml)",
        'rustc --version | grep -F "rustc ${channel} "',
    ]
    assert workflow.count("maturin") == 1
    assert workflow.count("--out wheelhouse") == 1
    assert "pip wheel" not in workflow
    pixi = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))
    task = pixi["feature"]["tasks-toolkit"]["tasks"]["toolkit"]
    assert task["cmd"] == "python scripts/build_toolkit.py --install"


def test_the_linux_bindings_wheel_is_built_and_released_for_glibc_2_28_or_older():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    (version,) = re.findall(r'^  BINDINGS_MANYLINUX: "(.*)"$', workflow, re.MULTILINE)
    major, minor = map(int, version.split("_"))
    assert (major, minor) <= (2, 28)
    _, _, step = workflow.partition("      - name: Build the patched bindings\n")
    assert (
        "          MANYLINUX: ${{ runner.os == 'Linux' && env.BINDINGS_MANYLINUX || '' }}\n"
        in step.partition("        run: |\n")[0]
    )
    assert '"${wheel}manylinux_${BINDINGS_MANYLINUX}_x86_64\\\\.whl\\$"' in workflow
    assert "manylinux_[0-9]" not in workflow
    installation = (ROOT / "docs" / "installation.md").read_text(encoding="utf-8")
    assert set(re.findall(r"-cp39-abi3-(manylinux\S*?)\.whl`", installation)) == {
        f"manylinux_{version}_x86_64"
    }


def workflow_jobs():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    jobs = workflow.partition("\njobs:\n")[2]
    blocks = dict(re.findall(r"^  ([\w-]+):\n((?:(?: {4}.*)?\n)*)", jobs, re.MULTILINE))
    anchors = {
        anchor: text
        for text in blocks.values()
        for anchor in re.findall(r": &([\w-]+)$", text, re.MULTILINE)
    }
    return {
        name: text
        + "".join(anchors[alias] for alias in re.findall(r": \*([\w-]+)$", text, re.MULTILINE))
        for name, text in blocks.items()
    }


def needed(jobs, name):
    found = re.search(r"^ {4}needs: (\[.*\]|\S+)$", jobs[name], re.MULTILINE)
    direct = set(re.findall(r"[\w-]+", found[1])) if found else set()
    return direct.union(*(needed(jobs, job) for job in direct))


def test_only_the_release_assets_wait_on_a_macos_runner():
    jobs = workflow_jobs()
    macos = {name for name, text in jobs.items() if re.search(r"\bmacos-", text)}
    builders = {
        name
        for name, text in jobs.items()
        if "--out wheelhouse" in text or "python -m build" in text
    }
    assert macos and macos <= builders
    for name in ("test", "docs", "pip-install"):
        assert not needed(jobs, name) & macos, name
    assert builders <= needed(jobs, "release-assets")


def test_only_the_release_waits_on_the_release_tag_job_which_checks_on_a_tag_alone():
    jobs = workflow_jobs()
    job = jobs["release-tag"]
    assert not re.search(r"^ {4}(if|needs):", job, re.MULTILINE)
    steps = re.split(r"^ {6}- ", job.partition("    steps:\n")[2], flags=re.MULTILINE)[1:]
    assert all("        if: github.ref_type == 'tag'\n" in step for step in steps)
    checkout, check = steps
    assert "          fetch-depth: 0\n" in checkout
    assert (
        'run: python3 scripts/check_release_tag.py "${GITHUB_REF_NAME}" "${GITHUB_SHA}"\n' in check
    )
    waiting = {name for name in jobs if "release-tag" in needed(jobs, name)}
    assert waiting == {"release-assets", "release"}


def test_a_failure_of_any_job_of_a_tags_run_skips_the_release():
    jobs = workflow_jobs()
    assert needed(jobs, "release") == jobs.keys() - {"release", "deploy-docs"}
    assert not re.search(r"^ {4}if:", jobs["release-assets"], re.MULTILINE)
    assert not re.search(r"always\(\)|failure\(\)|cancelled\(\)", jobs["release"])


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


TOOLKIT_PIN = "a" * 40
LIBRARY_PIN = "b" * 40
PATCHES = {
    "0002-second.patch": ["crates/model/src/json.rs", "CHANGELOG.md"],
    "0010-tenth.patch": ["crates/py/src/lib.rs"],
    "0001-first.patch": ["crates/parser/tests/check.rs"],
}
DIST_INFO = "sysmlv2-0.13.0.dist-info"
CANONICAL = {path.stem: path.read_bytes() for path in (ROOT / "toolkit" / "licenses").glob("*.txt")}
MIT_TEXT = b"""MIT License

Copyright (c) 2026 The Leftpad Developers

Permission is hereby granted, free of charge, to any
person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the
Software without restriction, including without
limitation the rights to use, copy, modify, merge,
publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software
is furnished to do so, subject to the following
conditions:

The above copyright notice and this permission notice
shall be included in all copies or substantial portions
of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF
ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED
TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT
SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY
CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR
IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.
"""
APACHE_TEXT = CANONICAL["Apache-2.0"]
LLVM_EXCEPTION_TEXT = CANONICAL["LLVM-exception"]
BSD_TEXT = b"""BSD 3-Clause License

Copyright (c) 2018, the respective contributors.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
  contributors may be used to endorse or promote products derived from
  this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
"""
UNICODE_TEXT = CANONICAL["Unicode-3.0"]
UNLICENSE_TEXT = CANONICAL["Unlicense"]
PERMITTED_TEXTS = {
    "Apache-2.0": APACHE_TEXT,
    "BSD-3-Clause": BSD_TEXT,
    "MIT": MIT_TEXT,
    "Unicode-3.0": UNICODE_TEXT,
    "Unlicense": UNLICENSE_TEXT,
}
JSON_SENTENCE = b"The Software shall be used for Good, not Evil."
MIT_0_TEXT = MIT_TEXT.replace(
    b"to do so, subject to the following\nconditions:", b"to do so."
).replace(
    b"The above copyright notice and this permission notice\nshall be included in all copies "
    b"or substantial portions\nof the Software.\n\n",
    b"",
)
X11_TEXT = MIT_TEXT.replace(
    b"SHALL THE AUTHORS OR COPYRIGHT HOLDERS", b"SHALL THE X CONSORTIUM"
) + (
    b"\nExcept as contained in this notice, the name of the X Consortium shall not be\n"
    b"used in advertising or otherwise to promote the sale, use or other dealings in\n"
    b"this Software without prior written authorization from the X Consortium.\n"
)
BSD_2_TEXT = BSD_TEXT.replace(
    b"3. Neither the name of the copyright holder nor the names of its\n"
    b"  contributors may be used to endorse or promote products derived from\n"
    b"  this software without specific prior written permission.\n\n",
    b"",
)
BSD_4_TEXT = BSD_TEXT.replace(
    b"3. Neither the name",
    b"3. All advertising materials mentioning features or use of this software\n"
    b"  must display the following acknowledgement: This product includes\n"
    b"  software developed by the respective contributors.\n\n4. Neither the name",
)
BSD_BULLETED_TEXT = (
    BSD_TEXT.replace(b"1. Redistributions", b"* Redistributions")
    .replace(b"2. Redistributions", b"* Redistributions")
    .replace(b"3. Neither", b"* Neither")
)
BSD_3_CLEAR_TEXT = (
    BSD_TEXT.replace(b"BSD 3-Clause License", b"The Clear BSD License")
    .replace(
        b"are permitted provided that",
        b"are permitted (subject to the limitations in the disclaimer\nbelow) provided that",
    )
    .replace(
        b"THIS SOFTWARE IS PROVIDED",
        b"NO EXPRESS OR IMPLIED LICENSES TO ANY PARTY'S PATENT RIGHTS ARE GRANTED BY\n"
        b"THIS LICENSE. THIS SOFTWARE IS PROVIDED",
    )
)
BSL_1_0_TEXT = b"""Boost Software License - Version 1.0 - August 17th, 2003

Permission is hereby granted, free of charge, to any person or
organization obtaining a copy of the software and accompanying
documentation covered by this license (the "Software") to use,
reproduce, display, distribute, execute, and transmit the
Software, and to prepare derivative works of the Software, and
to permit third-parties to whom the Software is furnished to do
so, all subject to the following:
"""
UNICODE_DFS_2016_TEXT = b"""UNICODE, INC. LICENSE AGREEMENT - DATA FILES AND SOFTWARE

COPYRIGHT AND PERMISSION NOTICE

Permission is hereby granted, free of charge, to any person obtaining
a copy of the Unicode data files and any associated documentation
(the "Data Files") or Unicode software and any associated documentation
(the "Software") to deal in the Data Files or Software
without restriction,
"""
MENTION_TEXT = b"""Except as otherwise noted (below and/or in individual files), Rust is
licensed under the Apache License, Version 2.0 <LICENSE-APACHE> or
<http://www.apache.org/licenses/LICENSE-2.0> or the MIT license
<LICENSE-MIT> or <http://opensource.org/licenses/MIT>, at your option.
"""
UNICODE_MENTION_TEXT = b"This crate's data is licensed under the Unicode License V3.\n"


def rewrapped(text: bytes, per_line: int = 3, prefix: bytes = b"") -> bytes:
    """``text`` with every paragraph but a copyright line refilled to ``per_line`` words per
    line, each line prefixed with ``prefix``, and the first long word hyphenated across a
    line break."""
    paragraphs = []
    hyphenated = False
    for paragraph in text.split(b"\n\n"):
        lines = paragraph.splitlines()
        if lines and lines[0].lower().startswith(b"copyright"):
            paragraphs.append(lines)
            continue
        found = paragraph.split()
        for i, word in enumerate(found):
            if not hyphenated and word.isalpha() and len(word) >= 10:
                found[i] = word[: len(word) // 2] + b"-\n" + prefix + word[len(word) // 2 :]
                hyphenated = True
        paragraphs.append(
            [b" ".join(found[i : i + per_line]) for i in range(0, len(found), per_line)]
        )
    assert hyphenated
    return b"\n".join(
        b"\n".join(prefix + line for line in lines) + b"\n" + prefix.rstrip()
        for lines in paragraphs
    )


class Build:
    """A project root whose git, cargo, maturin, and installer commands are recorded and
    answered at ``subprocess.run`` instead of run."""

    def __init__(self, module, root):
        self.module = module
        self.root = root
        self.source = root / "build" / "toolkit" / "sysml-toolkit"
        self.out = root / "wheelhouse"
        self.commands = []
        self.library = LIBRARY_PIN
        self.crates = {("leftpad", "1.2.0"): ("MIT", {"LICENSE-MIT": MIT_TEXT})}
        self.sbom = True
        (root / "toolkit" / "patches").mkdir(parents=True)
        (root / "toolkit" / "pins.toml").write_text(
            f'toolkit = "{TOOLKIT_PIN}"\nlibrary = "{LIBRARY_PIN}"\n', encoding="utf-8"
        )
        for name, changed in PATCHES.items():
            (root / "toolkit" / "patches" / name).write_text(
                "".join(f"diff --git a/{path} b/{path}\n" for path in changed), encoding="utf-8"
            )

    def components(self):
        own = {
            "name": "sysmlv2-model",
            "version": "0.13.0",
            "licenses": [{"expression": "Apache-2.0"}],
        }
        return [own] + [
            {
                "name": name,
                "version": version,
                "licenses": [
                    {"expression": entry}
                    for entry in (declared if isinstance(declared, list) else [declared])
                ],
            }
            for (name, version), (declared, _) in self.crates.items()
        ]

    def packages(self):
        packages = [
            {
                "name": "sysmlv2-model",
                "version": "0.13.0",
                "source": None,
                "manifest_path": str(self.source / "crates" / "sysmlv2-model" / "Cargo.toml"),
            }
        ]
        for (name, version), (_, files) in self.crates.items():
            directory = self.root / "registry" / f"{name}-{version}"
            directory.mkdir(parents=True, exist_ok=True)
            for file, content in files.items():
                (directory / file).write_bytes(content)
            packages.append(
                {
                    "name": name,
                    "version": version,
                    "source": "registry+https://github.com/rust-lang/crates.io-index",
                    "manifest_path": str(directory / "Cargo.toml"),
                }
            )
        return packages

    def write_wheel(self, out):
        out.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out / "sysmlv2-0.13.0-cp39-abi3-linux_x86_64.whl", "w") as wheel:
            wheel.writestr("sysmlv2/__init__.py", "")
            wheel.writestr(f"{DIST_INFO}/METADATA", "Name: sysmlv2\nVersion: 0.13.0\n\nBody.\n")
            wheel.writestr(f"{DIST_INFO}/RECORD", "stale\n")
            if self.sbom:
                wheel.writestr(
                    f"{DIST_INFO}/sboms/sysmlv2-py.cyclonedx.json",
                    json.dumps({"components": self.components()}),
                )

    def run(self, command, cwd=None, **options):
        self.commands.append((command, cwd))
        output = ""
        if command[:2] == ["git", "checkout"]:
            self.source.mkdir(parents=True, exist_ok=True)
            (self.source / "LICENSE").write_bytes(b"Apache License\n")
        elif "rev-parse" in command:
            output = self.library + "\n"
        elif command[:2] == ["cargo", "metadata"]:
            output = json.dumps({"packages": self.packages()})
        elif command[:2] == ["rustc", "--print"]:
            output = str(self.root / "sysroot") + "\n"
        elif command[0] == "maturin":
            self.write_wheel(Path(command[command.index("--out") + 1]))
        return subprocess.CompletedProcess(command, 0, output, "")

    def main(self, *options):
        return self.module.main(["--out", str(self.out), *options])

    def position(self, *words):
        """The index of the one recorded command that starts with ``words``."""
        found = [
            i
            for i, (command, _) in enumerate(self.commands)
            if command[: len(words)] == list(words)
        ]
        assert len(found) == 1, (words, self.commands)
        return found[0]

    def wheel(self):
        (wheel,) = self.out.glob("*.whl")
        return wheel

    def licenses(self):
        with zipfile.ZipFile(self.wheel()) as wheel:
            return {
                name.partition("/licenses/")[2]: wheel.read(name)
                for name in wheel.namelist()
                if "/licenses/" in name
            }


@pytest.fixture
def build(build_toolkit, tmp_path, monkeypatch):
    stubbed = Build(build_toolkit, tmp_path)
    monkeypatch.setattr(build_toolkit, "ROOT", tmp_path)
    monkeypatch.setattr(build_toolkit.subprocess, "run", stubbed.run)
    return stubbed


def test_the_build_fetches_the_pinned_commit_and_checks_the_library_pin(build):
    assert build.main() == 0
    fetch, cwd = build.commands[build.position("git", "fetch")]
    assert fetch[-2:] == ["origin", TOOLKIT_PIN]
    assert cwd == build.source
    assert build.position("git", "fetch") < build.position("git", "checkout")
    assert build.position("git", "checkout") < build.position("maturin")


def test_an_existing_checkout_is_moved_to_the_fetched_commit(build):
    (build.source / ".git").mkdir(parents=True)
    assert build.main() == 0
    assert not any(command[:2] == ["git", "init"] for command, _ in build.commands)
    checked_out, cwd = build.commands[build.position("git", "checkout")]
    assert checked_out == ["git", "checkout", "-q", "--force", "FETCH_HEAD"]
    assert cwd == build.source
    assert build.position("git", "fetch") + 1 == build.position("git", "checkout")


def test_a_library_submodule_at_another_commit_stops_the_build(build):
    build.library = "c" * 40
    with pytest.raises(SystemExit) as exit_info:
        build.main()
    assert "c" * 40 in str(exit_info.value.code)
    assert LIBRARY_PIN in str(exit_info.value.code)
    assert not any(command[0] == "maturin" for command, _ in build.commands)


def test_the_build_applies_the_patches_in_name_order_before_maturin(build):
    assert build.main() == 0
    applied = [
        (Path(command[-1]).name, index)
        for index, (command, cwd) in enumerate(build.commands)
        if command[:3] == ["git", "apply", "--index"] and cwd == build.source
    ]
    assert [name for name, _ in applied] == sorted(PATCHES)
    assert build.position("git", "checkout") < applied[0][1]
    assert applied[-1][1] < build.position("maturin")


def test_maturin_builds_the_bindings_crate_in_the_toolkit_checkout(build):
    assert build.main() == 0
    command, cwd = build.commands[build.position("maturin")]
    manifest = build.source / "crates" / "sysmlv2-py" / "Cargo.toml"
    assert command[:5] == ["maturin", "build", "--release", "--manifest-path", str(manifest)]
    assert cwd == build.source


def test_manylinux_links_with_zig_and_tags_the_wheel_for_that_glibc(
    build, build_toolkit, monkeypatch
):
    monkeypatch.setattr(build_toolkit, "ON_LINUX", True)
    assert build.main("--manylinux", "2_28") == 0
    command, _ = build.commands[build.position("maturin")]
    assert command[7:] == ["--zig", "--compatibility", "manylinux_2_28"]


def test_without_manylinux_maturin_takes_the_build_machines_glibc(build):
    assert build.main() == 0
    command, _ = build.commands[build.position("maturin")]
    assert "--zig" not in command
    assert "--compatibility" not in command


def test_manylinux_is_refused_on_a_system_other_than_linux(build, build_toolkit, monkeypatch):
    monkeypatch.setattr(build_toolkit, "ON_LINUX", False)
    with pytest.raises(SystemExit):
        build.main("--manylinux", "2_28")
    assert build.commands == []


def test_a_manylinux_version_not_written_as_in_a_tag_is_refused(build):
    with pytest.raises(SystemExit):
        build.main("--manylinux", "2.28")
    assert build.commands == []


def test_the_notices_go_into_the_wheel_the_build_wrote_and_not_an_older_one(build):
    build.out.mkdir()
    older = build.out / "sysmlv2-0.12.0-cp39-abi3-linux_x86_64.whl"
    older.write_bytes(b"an earlier build")
    os.utime(older, (0, 0))
    assert build.main() == 0
    assert older.read_bytes() == b"an earlier build"
    with zipfile.ZipFile(build.out / "sysmlv2-0.13.0-cp39-abi3-linux_x86_64.whl") as wheel:
        assert f"{DIST_INFO}/licenses/LICENSE" in wheel.namelist()


def test_a_build_with_no_patch_says_so_in_the_wheel(build):
    for patch in (build.root / "toolkit" / "patches").iterdir():
        patch.unlink()
    assert build.main() == 0
    assert not any(command[:2] == ["git", "apply"] for command, _ in build.commands)
    notice = build.licenses()["MODIFICATIONS.txt"].decode("utf-8")
    assert f"at commit {TOOLKIT_PIN}" in notice
    assert "built that source without changing it." in notice
    assert "changed that source" not in notice
    assert "modified build" not in notice
    assert notice.endswith("\nNo patch was applied.\n")
    with zipfile.ZipFile(build.wheel()) as wheel:
        description = wheel.read(f"{DIST_INFO}/METADATA").decode("utf-8").partition("\n\n")[2]
    assert description == "Body.\n"


def test_the_built_wheel_carries_the_license_and_names_the_commit_and_each_patch(build):
    assert build.main() == 0
    licenses = build.licenses()
    assert licenses["LICENSE"] == b"Apache License\n"
    notice = licenses["MODIFICATIONS.txt"].decode("utf-8")
    assert f"at commit {TOOLKIT_PIN}" in notice
    positions = [notice.index(name) for name in sorted(PATCHES)]
    assert positions == sorted(positions)
    for name, changed in PATCHES.items():
        digest = hashlib.sha256((build.root / "toolkit" / "patches" / name).read_bytes())
        assert f"{name} (SHA-256 {digest.hexdigest()})" in notice
        for path in changed:
            assert f"    {path}\n" in notice


def test_the_built_wheel_carries_each_crates_license_files(build):
    build.crates["sha1", "1.2.0"] = (
        "BSD-3-Clause",
        {"LICENSE": BSD_TEXT, "README.md": b"readme"},
    )
    assert build.main() == 0
    licenses = build.licenses()
    assert licenses["third-party/leftpad-1.2.0/LICENSE-MIT"] == MIT_TEXT
    assert licenses["third-party/sha1-1.2.0/LICENSE"] == BSD_TEXT
    assert not any("README" in name or "sysmlv2-model" in name for name in licenses)
    index = licenses["THIRD-PARTY.txt"].decode("utf-8")
    assert index.startswith("The crates listed below are those the wheel's SBOM names.")
    assert "this wheel is compiled from some of them," in index
    assert "crates compiled only for other targets" in index
    assert "leftpad 1.2.0: MIT\n" in index
    assert "sha1 1.2.0: BSD-3-Clause\n" in index
    assert "sysmlv2-model 0.13.0: Apache-2.0 (sysml-toolkit, see LICENSE)\n" in index


def test_the_built_wheel_carries_the_standard_librarys_notices_where_the_toolchain_has_them(
    build,
):
    assert build.main() == 0
    assert not any("rust-standard-library" in name for name in build.licenses())
    assert "carries no COPYRIGHT-library.html" in build.licenses()["THIRD-PARTY.txt"].decode()
    _, cwd = build.commands[build.position("rustc", "--print", "sysroot")]
    assert cwd == build.source
    build.wheel().unlink()
    notices = build.root / "sysroot" / "share" / "doc" / "rust" / "COPYRIGHT-library.html"
    notices.parent.mkdir(parents=True)
    notices.write_bytes(b"<html>notices</html>")
    assert build.main() == 0
    path = "rust-standard-library/COPYRIGHT-library.html"
    assert build.licenses()[path] == b"<html>notices</html>"
    assert f"are in {path}." in build.licenses()["THIRD-PARTY.txt"].decode()


def test_the_rewritten_wheel_records_and_declares_every_file(build):
    assert build.main() == 0
    with zipfile.ZipFile(build.wheel()) as wheel:
        contents = {name: wheel.read(name) for name in wheel.namelist()}
    record = contents.pop(f"{DIST_INFO}/RECORD").decode("utf-8").splitlines()
    assert record.pop() == f"{DIST_INFO}/RECORD,,"
    assert record == [
        f"{name},sha256="
        f"{base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b'=').decode()},"
        f"{len(content)}"
        for name, content in contents.items()
    ]
    head, _, body = contents[f"{DIST_INFO}/METADATA"].decode("utf-8").partition("\n\n")
    assert body == build.module.MODIFIED_DESCRIPTION + "Body.\n"
    declared = [line.removeprefix("License-File: ") for line in head.splitlines()[2:]]
    assert declared == sorted(build.licenses())


def test_a_crate_whose_license_is_not_permitted_stops_the_build(build):
    build.crates["copyleft", "1.2.0"] = ("GPL-3.0-only", {"COPYING": b"GPL text"})
    with pytest.raises(SystemExit) as exit_info:
        build.main()
    assert "copyleft 1.2.0" in str(exit_info.value.code)
    assert "GPL-3.0-only" in str(exit_info.value.code)


def test_a_crate_without_a_license_file_stops_the_build(build):
    build.crates["bare", "1.2.0"] = ("MIT", {"README.md": b"readme"})
    with pytest.raises(SystemExit) as exit_info:
        build.main()
    assert "bare 1.2.0 has no license file" in str(exit_info.value.code)


def test_an_sbom_entry_that_is_not_an_expression_on_its_own_stops_the_build(build):
    build.crates["joined", "1.2.0"] = (
        ["MIT) OR (GPL-3.0-only", "Apache-2.0"],
        {"LICENSE-MIT": MIT_TEXT, "LICENSE-APACHE": APACHE_TEXT},
    )
    with pytest.raises(SystemExit) as exit_info:
        build.main()
    assert "joined 1.2.0 declares the license" in str(exit_info.value.code)
    assert "not permitted" in str(exit_info.value.code)


@pytest.mark.parametrize(
    ("declared", "files"),
    [
        ("MIT", {"LICENSE-APACHE": APACHE_TEXT}),
        ("MIT AND BSD-3-Clause", {"LICENSE": MIT_TEXT}),
        ("MIT OR Apache-2.0", {"LICENSE": b"All rights reserved."}),
        ("MIT OR Apache-2.0", {"COPYRIGHT": MENTION_TEXT}),
        ("MIT", {"LICENSE": BSL_1_0_TEXT}),
        ("MIT", {"LICENSE": MIT_TEXT + b"\n" + JSON_SENTENCE + b"\n"}),
        ("MIT", {"LICENSE": X11_TEXT}),
        ("BSD-3-Clause", {"LICENSE": BSD_4_TEXT}),
        ("BSD-3-Clause", {"LICENSE": BSD_3_CLEAR_TEXT}),
        ("Apache-2.0 WITH LLVM-exception", {"LICENSE": LLVM_EXCEPTION_TEXT}),
        (
            "Apache-2.0 WITH LLVM-exception",
            {"LICENSE": APACHE_TEXT, "LICENSE-LLVM-EXCEPTION": LLVM_EXCEPTION_TEXT},
        ),
        (["MIT OR Apache-2.0", "Unicode-3.0"], {"LICENSE-MIT": MIT_TEXT}),
    ],
)
def test_a_crate_whose_license_files_do_not_satisfy_its_declaration_stops_the_build(
    build, declared, files
):
    build.crates["mismatch", "1.2.0"] = (declared, files)
    with pytest.raises(SystemExit) as exit_info:
        build.main()
    assert "mismatch 1.2.0 declares the license" in str(exit_info.value.code)
    assert "no permitted license that satisfies it" in str(exit_info.value.code)


@pytest.mark.parametrize(
    ("declared", "files"),
    [
        ("MIT OR Apache-2.0", {"LICENSE-APACHE": APACHE_TEXT}),
        ("MIT AND BSD-3-Clause", {"LICENSE": MIT_TEXT + b"\n-----\n\n" + BSD_TEXT}),
        ("Apache-2.0 AND MIT", {"LICENSE-APACHE": APACHE_TEXT, "LICENSE-MIT": MIT_TEXT}),
        ("Apache-2.0 WITH LLVM-exception", {"LICENSE": APACHE_TEXT + b"\n" + LLVM_EXCEPTION_TEXT}),
        (
            ["MIT OR Apache-2.0", "Unicode-3.0"],
            {"LICENSE-MIT": MIT_TEXT, "LICENSE-UNICODE": UNICODE_TEXT},
        ),
    ],
)
def test_a_crate_whose_license_files_satisfy_its_declaration_is_carried(build, declared, files):
    build.crates["matching", "1.2.0"] = (declared, files)
    assert build.main() == 0
    assert set(files) == {
        name.rpartition("/")[2] for name in build.licenses() if "matching-1.2.0" in name
    }


def test_a_crate_with_two_license_entries_must_satisfy_each_of_them(build):
    build.crates["unicode", "1.2.0"] = (
        ["MIT OR Apache-2.0", "Unicode-3.0"],
        {"LICENSE-MIT": MIT_TEXT, "LICENSE-UNICODE": UNICODE_TEXT},
    )
    assert build.main() == 0
    index = build.licenses()["THIRD-PARTY.txt"].decode("utf-8")
    assert "unicode 1.2.0: (MIT OR Apache-2.0) AND (Unicode-3.0)\n" in index


def carried(build_toolkit, tmp_path, *texts):
    paths = []
    for number, text in enumerate(texts):
        paths.append(tmp_path / f"LICENSE-{number}")
        paths[-1].write_bytes(text)
    return build_toolkit.carried(paths)


def test_each_recorded_license_text_is_the_file_its_record_names(build_toolkit):
    record = tomllib.loads((ROOT / "toolkit" / "licenses.toml").read_text(encoding="utf-8"))
    files = {
        text["file"]: hashlib.sha256((ROOT / "toolkit" / text["file"]).read_bytes()).hexdigest()
        for text in record["text"].values()
    }
    assert files == {text["file"]: text["sha256"] for text in record["text"].values()}
    assert {f"licenses/{name}.txt" for name in CANONICAL} == set(files)
    assert all(text["source"] and text["status"] for text in record["text"].values())
    for reviewed in record["reviewed"]:
        assert set(reviewed["carries"]) <= build_toolkit.PERMITTED_LICENSES
        assert reviewed["read-in"] and reviewed["review"]


@pytest.mark.parametrize("name", sorted(CANONICAL))
def test_each_recorded_license_text_carries_its_license(build_toolkit, tmp_path, name):
    expected = set() if name == "LLVM-exception" else {name}
    assert carried(build_toolkit, tmp_path, CANONICAL[name]) == expected


@pytest.mark.parametrize("name", sorted(CANONICAL))
def test_a_license_text_reads_alike_with_either_line_ending(build_toolkit, tmp_path, name):
    lf = CANONICAL[name].replace(b"\r\n", b"\n")
    crlf = lf.replace(b"\n", b"\r\n")
    assert build_toolkit.words(lf.decode()) == build_toolkit.words(crlf.decode())
    assert carried(build_toolkit, tmp_path, crlf) == carried(build_toolkit, tmp_path, lf)


@pytest.mark.parametrize("name", sorted(PERMITTED_TEXTS))
@pytest.mark.parametrize("prefix", [b"", b"// ", b" * ", b"# ", b"    "])
def test_a_license_text_carries_its_license_with_comment_prefixes_and_rewrapped(
    build_toolkit, tmp_path, name, prefix
):
    text = rewrapped(PERMITTED_TEXTS[name], prefix=prefix)
    assert carried(build_toolkit, tmp_path, text) == {name}


@pytest.mark.parametrize("name", sorted(PERMITTED_TEXTS))
@pytest.mark.parametrize("place", ["start", "middle", "end"])
def test_a_license_text_with_an_added_sentence_carries_no_license(
    build_toolkit, tmp_path, name, place
):
    text = PERMITTED_TEXTS[name]
    middle = text.index(b"\n\n", len(text) // 2)
    added = {
        "start": JSON_SENTENCE + b"\n\n" + text,
        "middle": text[:middle] + b"\n\n" + JSON_SENTENCE + text[middle:],
        "end": text + b"\n" + JSON_SENTENCE + b"\n",
    }[place]
    assert carried(build_toolkit, tmp_path, added) == frozenset()
    assert carried(build_toolkit, tmp_path, rewrapped(added, prefix=b"// ")) == frozenset()


@pytest.mark.parametrize(
    ("text", "licenses"),
    [
        (
            APACHE_TEXT + b"\n" + LLVM_EXCEPTION_TEXT,
            {"Apache-2.0", "Apache-2.0 WITH LLVM-exception"},
        ),
        (LLVM_EXCEPTION_TEXT + b"\n" + APACHE_TEXT, {"Apache-2.0"}),
        (MIT_TEXT + b"\n" + APACHE_TEXT, {"Apache-2.0", "MIT"}),
        (MIT_TEXT + b"\n=====\n\n" + UNLICENSE_TEXT, {"MIT", "Unlicense"}),
        (MIT_TEXT.upper(), {"MIT"}),
        (MIT_TEXT.replace(b"\n", b"\r\n").replace(b" ", "\u00a0".encode()), {"MIT"}),
        (MIT_TEXT.replace(b'"Software"', "\u201cSoftware\u201d".encode()), {"MIT"}),
        (MIT_TEXT.replace(b"MIT License", b"The MIT License (MIT)"), {"MIT"}),
        (MIT_TEXT.replace(b"MIT License\n\n", b""), {"MIT"}),
        (b"# " + MIT_TEXT, {"MIT"}),
        (MIT_TEXT.replace(b"Copyright (c) 2026", b"COPYRIGHT  (C)  2026"), {"MIT"}),
        (CANONICAL["BSD-3-Clause"], {"BSD-3-Clause"}),
        (BSD_BULLETED_TEXT, {"BSD-3-Clause"}),
        (BSD_BULLETED_TEXT.replace(b"* ", b"- "), {"BSD-3-Clause"}),
        (BSD_BULLETED_TEXT.replace(b"* ", b""), {"BSD-3-Clause"}),
        (re.sub(rb"(?m)^(\s*)(\([a-d]\)|[1-9]\.) ", rb"\1", APACHE_TEXT), {"Apache-2.0"}),
        (re.sub(rb"(?m)^(\s*)(\([a-d]\)|[1-9]\.) ", rb"\1* ", APACHE_TEXT), {"Apache-2.0"}),
        (MIT_TEXT.replace(b"Copyright (c)", "Copyright \u00a9".encode()), {"MIT"}),
        (APACHE_TEXT[: APACHE_TEXT.index(b"APPENDIX")], {"Apache-2.0"}),
        (APACHE_TEXT[APACHE_TEXT.index(b"TERMS AND CONDITIONS") :], {"Apache-2.0"}),
        (APACHE_TEXT.replace(b"http://", b"https://"), {"Apache-2.0"}),
    ],
)
def test_a_license_file_carries_each_permitted_license_whose_text_it_holds(
    build_toolkit, tmp_path, text, licenses
):
    assert carried(build_toolkit, tmp_path, text) == licenses


@pytest.mark.parametrize(
    "text",
    [
        MENTION_TEXT,
        UNICODE_MENTION_TEXT,
        LLVM_EXCEPTION_TEXT,
        MIT_0_TEXT,
        X11_TEXT,
        BSL_1_0_TEXT,
        UNICODE_DFS_2016_TEXT,
        BSD_2_TEXT,
        BSD_4_TEXT,
        BSD_3_CLEAR_TEXT,
        BSD_TEXT.replace(b"1. Redistributions", b"2. Redistributions"),
        BSD_TEXT.replace(b"the copyright holder nor", b"Example Inc., which must not be used, nor"),
        BSD_TEXT.replace(b"the copyright holder nor", b"Example Inc. nor"),
        MIT_TEXT.replace(b"Copyright (c) 2026", b"Copyright (c) 2014-2026"),
        MIT_TEXT.replace(
            b"The Leftpad Developers", b"The Leftpad Developers, not for use by banks"
        ),
        MIT_TEXT.replace(b"MIT License", b"MIT License for Good"),
        MIT_TEXT + b"\nsrc/simd.rs is licensed under the MIT license.\n",
        MIT_TEXT.replace(
            b"\n\nThe above copyright notice", b"\n\nThe above copyright notice\n" + JSON_SENTENCE
        ),
        APACHE_TEXT[: APACHE_TEXT.index(b"9. Accepting Warranty")],
        b"",
    ],
)
def test_a_mention_or_the_text_of_a_neighboring_license_carries_no_permitted_license(
    build_toolkit, tmp_path, text
):
    assert carried(build_toolkit, tmp_path, text) == frozenset()


def test_every_license_file_of_a_crate_is_read(build_toolkit, tmp_path):
    assert carried(build_toolkit, tmp_path, APACHE_TEXT, MIT_TEXT, UNLICENSE_TEXT) == {
        "Apache-2.0",
        "MIT",
        "Unlicense",
    }


def test_each_license_file_is_compared_on_its_own(build_toolkit, tmp_path):
    assert carried(build_toolkit, tmp_path, APACHE_TEXT, LLVM_EXCEPTION_TEXT) == {"Apache-2.0"}
    split = MIT_TEXT.index(b"The above copyright notice")
    assert carried(build_toolkit, tmp_path, MIT_TEXT[:split], MIT_TEXT[split:]) == frozenset()


def test_a_reviewed_license_file_carries_the_licenses_its_record_names(
    build_toolkit, tmp_path, monkeypatch
):
    reviewed = MIT_TEXT + b"\nsrc/simd.rs is licensed under the MIT license.\n"
    digest = hashlib.sha256(reviewed).hexdigest()
    monkeypatch.setitem(build_toolkit.REVIEWED_FILES, digest, frozenset({"MIT"}))
    assert carried(build_toolkit, tmp_path, reviewed) == {"MIT"}
    assert carried(build_toolkit, tmp_path, reviewed + b"\n") == frozenset()


UNRECORDED_LINES = [
    "1. Copyright (c) 2026 The Leftpad Developers",
    "Copyright (c) 2026 The Leftpad Developers N. O. M. I. L. I. T. A. R. Y. U. S. E.",
    "Copyright 2024 Acme Corp. Proprietary and confidential.",
    "Copyright (c) 2024 Acme. For non-commercial purposes.",
    "Copyright (c) 2024 Acme. Commercial redistribution requires written approval from Acme.",
    "Copyright 2024 Acme. Evaluation copy; redistribution forbidden.",
    "Copyright 2024 Acme, all rights reserved, export to embargoed countries is forbidden.",
    "(c) 2024 Jane Doe. Redistribution to military organizations is forbidden.",
    "Copyright (c) 2026 The Leftpad Developers. The Software sh-all be u-sed for Good, n-ot Evil.",
    "Copyright (c) 2026 The Leftpad Developers. The Software sh\u200ball be u\u200bsed for Good.",
    "Copyright (c) 2026 The Leftpad Developers. The Software sh\u00adall be u\u00adsed for Good.",
    "Copyright (c) 2026 The Leftpad Developers. The Software \u0455hall be u\u0455ed for Good.",
    "Copyright (c) 2026 The Leftpad Developers\u200b",
]


@pytest.mark.parametrize("line", UNRECORDED_LINES)
def test_a_notice_line_that_is_not_recorded_refuses_the_file(build_toolkit, tmp_path, line):
    text = MIT_TEXT.replace(b"Copyright (c) 2026 The Leftpad Developers", line.encode())
    assert carried(build_toolkit, tmp_path, text) == frozenset()
    added = MIT_TEXT + b"\nAll rights reserved. " + line.encode() + b"\n"
    assert carried(build_toolkit, tmp_path, added) == frozenset()
    between = APACHE_TEXT + b"\n" + line.encode() + b"\n" + LLVM_EXCEPTION_TEXT
    assert carried(build_toolkit, tmp_path, between) == frozenset()


@pytest.mark.parametrize(
    ("original", "holder"),
    [
        (
            b'PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"',
            b'PROVIDED BY JANE DOE FOR NON-COMMERCIAL RESEARCH PURPOSES "AS IS"',
        ),
        (
            b'PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"',
            b'PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS FOR NONMILITARY PURPOSES "AS IS"',
        ),
        (
            b"the copyright holder nor",
            b"the copyright holder, who forbids military applications of this software, nor",
        ),
        (
            b"SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE",
            b"SHALL JANE DOE WHO FORBIDS EVIL APPLICATIONS BE",
        ),
    ],
)
def test_a_holder_field_that_is_not_recorded_refuses_the_file(
    build_toolkit, tmp_path, original, holder
):
    text = b" ".join(BSD_TEXT.split()).replace(b" ".join(original.split()), holder)
    assert text != b" ".join(BSD_TEXT.split())
    assert carried(build_toolkit, tmp_path, text) == frozenset()


def test_a_recorded_holder_value_takes_the_place_of_the_field(build_toolkit):
    record = build_toolkit.LICENSE_RECORD["text"]["BSD-3-Clause"]
    fields = [{**field, "values": ["Example Inc."]} for field in record["fields"]]
    pattern = build_toolkit.license_pattern(
        CANONICAL["BSD-3-Clause"].decode(), record["titles"], fields=fields
    )
    text = BSD_TEXT.decode().replace("the copyright holder nor", "Example Inc. nor")
    refused = text.replace("Example Inc.", "Example Inc. for peaceful use")
    assert pattern.fullmatch(" " + build_toolkit.words(text))
    assert not pattern.fullmatch(" " + build_toolkit.words(refused))


@pytest.mark.parametrize(
    "character", ["\u200b", "\u00ad", "\U0001f1e6", "\u2060", "\ufe0f", "\u0301", "\u202e"]
)
def test_a_character_outside_letters_digits_whitespace_and_punctuation_refuses_the_file(
    build_toolkit, tmp_path, character
):
    assert carried(build_toolkit, tmp_path, MIT_TEXT + character.encode()) == frozenset()


def test_a_restriction_in_regional_indicator_symbols_refuses_the_file(build_toolkit, tmp_path):
    symbols = "".join(
        chr(0x1F1E6 + ord(c) - 97) if c.isalpha() else c for c in "not for military use"
    )
    assert carried(build_toolkit, tmp_path, MIT_TEXT + b"\n" + symbols.encode()) == frozenset()


def test_a_byte_order_mark_at_the_start_is_read(build_toolkit, tmp_path):
    assert carried(build_toolkit, tmp_path, "\ufeff".encode() + MIT_TEXT) == {"MIT"}


def test_each_recorded_notice_was_read_somewhere_and_each_canonical_one_is_used(build_toolkit):
    record = build_toolkit.LICENSE_RECORD
    texts = {
        f"toolkit/{text['file']}": (ROOT / "toolkit" / text["file"]).read_text(encoding="utf-8")
        for text in record["text"].values()
    }
    for notice in record["notice"]:
        assert notice["read-in"], notice
        for place in notice["read-in"]:
            if place in texts:
                assert notice["text"] in texts[place].splitlines(), notice
    verbatim = [notice["text"] for notice in record["notice"]]
    assert len(verbatim) == len(set(verbatim))
    for notice in record["notice"]:
        assert not build_toolkit.disallowed(notice["text"]), notice


def test_a_recorded_notice_reads_alike_with_the_copyright_sign_or_c_in_parentheses(build_toolkit):
    assert build_toolkit.recorded_notice("Copyright \u00a9 2015 Andrew Gallant")
    assert build_toolkit.recorded_notice("Copyright (c) 1991-2024 Unicode, Inc.")
    assert not build_toolkit.recorded_notice("Copyright 2015 Andrew Gallant")


SPELLED = b"N. O. M. I. L. I. T. A. R. Y. U. S. E."
NOTICE_LINE = b"Copyright (c) 2026 The Leftpad Developers"
APACHE_OWN_STATEMENT = b"You may add Your own copyright statement"


@pytest.mark.parametrize(
    "text",
    [
        MIT_TEXT + b"\n" + SPELLED + b"\n",
        MIT_TEXT.replace(NOTICE_LINE, NOTICE_LINE + b" " + SPELLED),
        MIT_TEXT.replace(
            b"THE SOFTWARE IS PROVIDED",
            b"N) O) T) F) O) R) M) I) L) I) T) A) R) Y) U) S) E) THE SOFTWARE IS PROVIDED",
        ),
        MIT_TEXT + b"\n" + b"\n".join(SPELLED.split()) + b"\n",
        MIT_TEXT + b"\n(n) (o) (m) (i) (l) (i) (t) (a) (r) (y)\n",
        MIT_TEXT + b"\niv. xi. 12. 7)\n",
        BSD_TEXT.replace(b"written permission.", b"written permission. " + SPELLED),
        APACHE_TEXT.replace(APACHE_OWN_STATEMENT, SPELLED + b"\n\n     " + APACHE_OWN_STATEMENT),
    ],
)
def test_a_restriction_spelled_as_list_labels_refuses_the_file(build_toolkit, tmp_path, text):
    assert carried(build_toolkit, tmp_path, text) == frozenset()


BANNER = b"""
 #   #  ###      ####  ###  #   # #   # ##### ####   #### #####  ###  #       #   #  #### #####
 ##  # #   #    #     #   # ## ## ## ## #     #   # #       #   #   # #       #   # #     #
 # # # #   #    #     #   # # # # # # # ####  ####  #       #   ##### #       #   #  ###  ####
 #  ## #   #    #     #   # #   # #   # #     #  #  #       #   #   # #       #   #     # #
 #   #  ###      ####  ###  #   # #   # ##### #   #  #### #####  #   # #####   ###  ####  #####
"""
FIGLET = rb"""
 _   _  ___     ____ ___  __  __ __  __ _____ ____   ____ ___    _    _       _   _ ____  _____
| \ | |/ _ \   / ___/ _ \|  \/  |  \/  | ____|  _ \ / ___|_ _|  / \  | |     | | | / ___|| ____|
|  \| | | | | | |  | | | | |\/| | |\/| |  _| | |_) | |    | |  / _ \ | |     | | | \___ \|  _|
| |\  | |_| | | |__| |_| | |  | | |  | | |___|  _ <| |___ | | / ___ \| |___  | |_| |___) | |___
|_| \_|\___/   \____\___/|_|  |_|_|  |_|_____|_| \_\\____|___/_/   \_\_____|  \___/|____/|_____|
"""
MORSE = b"-. --- / -- .. .-.. .. - .- .-. -.-- / ..- ... ."
LEETSPEAK = b"|\\| ()   /\\/\\ | |_ | '][' /-\\ |? `/   |_| $ [-"


@pytest.mark.parametrize(
    "text",
    [
        MIT_TEXT.replace(b"THE SOFTWARE IS PROVIDED", BANNER + b"\nTHE SOFTWARE IS PROVIDED"),
        BSD_TEXT.replace(b"written permission.", b"written permission.\n" + BANNER),
        APACHE_TEXT.replace(APACHE_OWN_STATEMENT, BANNER + b"\n     " + APACHE_OWN_STATEMENT),
        MIT_TEXT + FIGLET,
        MIT_TEXT + b"\n" + MORSE + b"\n",
        MIT_TEXT + b"\n" + b"\n".join(MORSE.split()) + b"\n",
        MIT_TEXT + b"\n" + LEETSPEAK + b"\n",
        rewrapped(MIT_TEXT, prefix=b"# ") + b"\n# " + MORSE + b"\n",
    ],
)
def test_text_drawn_in_punctuation_refuses_the_file(build_toolkit, tmp_path, text):
    assert carried(build_toolkit, tmp_path, text) == frozenset()


@pytest.mark.parametrize(
    "separator", [b"-----", b"=====", b"  ****  ", "\u2014\u2014\u2014".encode()]
)
def test_a_separator_line_of_one_repeated_character_is_read(build_toolkit, tmp_path, separator):
    text = MIT_TEXT + b"\n" + separator + b"\n\n" + UNLICENSE_TEXT
    assert carried(build_toolkit, tmp_path, text) == {"MIT", "Unlicense"}


def test_a_refusal_names_the_text_without_letters_and_a_differing_holder_field(
    build_toolkit, tmp_path
):
    drawn = tmp_path / "LICENSE-MIT"
    drawn.write_bytes(MIT_TEXT + b"\n" + MORSE + b"\n")
    assert "text without letters or digits: '-. ---'" in build_toolkit.unaccepted(drawn)
    holder = tmp_path / "LICENSE"
    holder.write_bytes(BSD_TEXT.replace(b"the copyright holder nor", b"Jane Roe nor"))
    assert (
        "unrecorded holder field: BSD-3-Clause field 'the copyright holder' reads 'jane roe'"
        in build_toolkit.unaccepted(holder)
    )


@pytest.mark.parametrize("notice", [SPELLED + b"\n", NOTICE_LINE + b"\n", b"\n-----\n"])
def test_a_license_file_without_license_text_stops_the_build(build, notice):
    build.crates["spelled", "1.2.0"] = ("MIT", {"LICENSE-MIT": MIT_TEXT, "NOTICE": notice})
    with pytest.raises(SystemExit) as exit_info:
        build.main()
    message = str(exit_info.value.code)
    assert "spelled 1.2.0 has the license file" in message
    assert build.module.RECORDING_GUIDE in message


def test_a_crate_with_a_license_file_that_is_neither_permitted_nor_reviewed_stops_the_build(
    build,
):
    build.crates["json", "1.2.0"] = (
        "MIT",
        {"LICENSE-MIT": MIT_TEXT, "NOTICE": JSON_SENTENCE + b"\n"},
    )
    with pytest.raises(SystemExit) as exit_info:
        build.main()
    message = str(exit_info.value.code)
    assert "json 1.2.0 has the license file" in message
    assert str(build.root / "registry" / "json-1.2.0" / "NOTICE") in message
    assert hashlib.sha256(JSON_SENTENCE + b"\n").hexdigest() in message
    assert JSON_SENTENCE.decode() in message


def test_the_refusal_names_the_unrecorded_line_and_the_refused_character(build):
    line = UNRECORDED_LINES[0]
    build.crates["acme", "1.2.0"] = (
        "MIT",
        {"LICENSE": MIT_TEXT.replace(b"Copyright (c) 2026 The Leftpad Developers", line.encode())},
    )
    build.crates["hidden", "1.2.0"] = ("MIT", {"LICENSE": MIT_TEXT + "\u200b".encode()})
    build.crates["copyleft", "1.2.0"] = ("GPL-3.0-only", {"COPYING": b"GPL text"})
    with pytest.raises(SystemExit) as exit_info:
        build.main()
    message = str(exit_info.value.code)
    assert f"unrecorded notice: {line!r}" in message
    assert "refused character: U+200B ZERO WIDTH SPACE" in message
    assert "acme 1.2.0" in message and "hidden 1.2.0" in message
    assert "copyleft 1.2.0 declares the license 'GPL-3.0-only'" in message


def test_a_crate_whose_files_are_reviewed_or_permitted_texts_is_carried(build, monkeypatch, capsys):
    third_party = b"Portions are under another license that covers only the examples.\n"
    monkeypatch.setitem(
        build.module.REVIEWED_FILES, hashlib.sha256(third_party).hexdigest(), frozenset()
    )
    build.crates["portions", "1.2.0"] = (
        "MIT",
        {"LICENSE-MIT": MIT_TEXT, "LICENSE-THIRD-PARTY": third_party},
    )
    assert build.main() == 0
    assert (
        "license check: 3 SBOM components, 2 crates with license files, 3 license files, "
        "1 accepted by recorded SHA-256\n"
        "  reviewed: third-party/portions-1.2.0/LICENSE-THIRD-PARTY\n"
    ) in capsys.readouterr().out


def test_a_wheel_without_an_sbom_stops_the_build(build):
    build.sbom = False
    with pytest.raises(SystemExit) as exit_info:
        build.main()
    assert "SBOM" in str(exit_info.value.code)


def test_a_local_version_label_names_the_wheel_and_its_metadata(build):
    assert build.main("--local-version", "weft.4") == 0
    assert build.wheel().name == "sysmlv2-0.13.0+weft.4-cp39-abi3-linux_x86_64.whl"
    with zipfile.ZipFile(build.wheel()) as wheel:
        names = wheel.namelist()
        metadata = wheel.read("sysmlv2-0.13.0+weft.4.dist-info/METADATA").decode("utf-8")
    assert "Version: 0.13.0+weft.4\n" in metadata
    assert "sysmlv2/__init__.py" in names
    assert not any(name.startswith(DIST_INFO) for name in names)


def test_the_release_label_of_the_bindings_counts_the_patches_of_the_series():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    (label,) = re.findall(r'^  BINDINGS_LOCAL_VERSION: "(.*)"$', workflow, re.MULTILINE)
    patches = sorted((ROOT / "toolkit" / "patches").glob("*.patch"))
    assert label in ("", f"weft.{len(patches)}")
    installation = (ROOT / "docs" / "installation.md").read_text(encoding="utf-8")
    names = re.findall(r"`sysmlv2-<toolkit version>(\S*)-cp39-abi3-", installation)
    assert names and set(names) == {f"+{label}" if label else ""}


def test_a_label_that_is_not_a_local_version_label_is_refused(build):
    with pytest.raises(SystemExit):
        build.main("--local-version", "weft 4")
    assert build.commands == []


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("MIT", True),
        ("MIT OR Apache-2.0", True),
        ("Unlicense OR MIT", True),
        ("MIT OR Apache-2.0 OR LGPL-2.1-or-later", True),
        ("Apache-2.0 WITH LLVM-exception", True),
        ("(MIT OR Apache-2.0) AND Unicode-3.0", True),
        ("BSD-3-Clause", True),
        ("LGPL-2.1-or-later", False),
        ("MIT AND GPL-3.0-only", False),
        ("(MIT OR Apache-2.0) AND MPL-2.0", False),
        ("Apache-2.0 WITH Classpath-exception-2.0", False),
        ("MIT OR", False),
        ("(MIT)(GPL-3.0-only)", False),
        ("MIT (GPL-3.0-only)", False),
        ("", False),
    ],
)
def test_a_license_expression_is_permitted_only_through_permitted_licenses(
    build_toolkit, expression, expected
):
    assert build_toolkit.permitted(expression) is expected


def environment(build_toolkit, monkeypatch, pip, uv):
    monkeypatch.setattr(
        build_toolkit.importlib.util, "find_spec", lambda name: object() if pip else None
    )
    monkeypatch.setattr(build_toolkit.shutil, "which", lambda name: uv)


def test_install_uses_pip_where_the_environment_has_it(build_toolkit, build, monkeypatch):
    environment(build_toolkit, monkeypatch, pip=True, uv="/bin/uv")
    assert build.main("--install") == 0
    assert build.commands[-1][0] == [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--force-reinstall",
        str(build.wheel()),
    ]


def test_install_uses_uv_in_an_environment_without_pip(build_toolkit, build, monkeypatch):
    environment(build_toolkit, monkeypatch, pip=False, uv="/bin/uv")
    assert build.main("--install") == 0
    assert build.commands[-1][0] == [
        "/bin/uv",
        "pip",
        "install",
        "--python",
        sys.executable,
        "--reinstall",
        str(build.wheel()),
    ]


def test_install_without_pip_or_uv_names_both_before_building(build_toolkit, build, monkeypatch):
    environment(build_toolkit, monkeypatch, pip=False, uv=None)
    with pytest.raises(SystemExit) as exit_info:
        build.main("--install")
    message = str(exit_info.value.code)
    assert "pip" in message and "uv" in message
    assert build.commands == []


def test_a_build_without_install_runs_no_installer(build_toolkit, build, monkeypatch):
    environment(build_toolkit, monkeypatch, pip=False, uv=None)
    assert build.main() == 0
    assert build.commands[-1][0] == ["rustc", "--print", "sysroot"]


def test_the_refusal_names_a_section_of_the_contributing_guide(build_toolkit):
    document, section = build_toolkit.RECORDING_GUIDE.split(", section ")
    headings = (ROOT / document).read_text(encoding="utf-8").splitlines()
    assert f"### {section}" in headings
