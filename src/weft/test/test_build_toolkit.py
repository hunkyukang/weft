"""The toolkit build script: its git steps, its build path with git, cargo, rustc, and maturin
replaced at ``subprocess.run``, the notices it places in the wheel, and its installer."""

import base64
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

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
    _, _, step = workflow.partition("      - name: Build the patched bindings\n")
    commands, _, _ = step.partition("        run: |\n")[2].partition("\n\n")
    assert [line.strip() for line in commands.splitlines()] == [
        'python -m pip install "maturin>=1.5,<2"',
        "python scripts/build_toolkit.py --out wheelhouse"
        ' ${BINDINGS_LOCAL_VERSION:+--local-version "${BINDINGS_LOCAL_VERSION}"}',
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
MIT_TEXT = b"""Permission is hereby granted, free of charge, to any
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
"""
APACHE_TEXT = b"""                              Apache License
                        Version 2.0, January 2004
                     http://www.apache.org/licenses/

TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION

1. Definitions.
"""
LLVM_EXCEPTION_TEXT = b"""--- LLVM Exceptions to the Apache 2.0 License ----

As an exception, if, as a result of your compiling your source code, portions
of this Software are embedded into an Object form of such source code, you
may redistribute such embedded portions in such Object form without complying
with the conditions of Sections 4(a), 4(b) and 4(d) of the License.
"""
BSD_TEXT = b"""Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.

* Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.

* Neither the name of the copyright holder nor the names of its
  contributors may be used to endorse or promote products derived from
  this software without specific prior written permission.
"""
UNICODE_TEXT = b"""UNICODE LICENSE V3

COPYRIGHT AND PERMISSION NOTICE

Permission is hereby granted, free of charge, to any person obtaining a
copy of data files and any associated documentation (the "Data Files") or
software and any associated documentation (the "Software") to deal in the
Data Files or Software without restriction,
"""
UNLICENSE_TEXT = b"""This is free and unencumbered software released into the public domain.

Anyone is free to copy, modify, publish, use, compile, sell, or
distribute this software, either in source code form or as a compiled
binary, for any purpose, commercial or non-commercial, and by any
means.
"""
MIT_0_TEXT = (
    b"Permission is hereby granted, free of charge, to any person obtaining a copy of this "
    b'software and associated documentation files (the "Software"), to deal in the Software '
    b"without restriction, including without limitation the rights to use, copy, modify, "
    b"merge, publish, distribute, sublicense, and/or sell copies of the Software, and to "
    b"permit persons to whom the Software is furnished to do so.\n"
)
BSL_1_0_TEXT = b"""Boost Software License - Version 1.0 - August 17th, 2003

Permission is hereby granted, free of charge, to any person or
organization obtaining a copy of the software and accompanying
documentation covered by this license (the "Software") to use,
reproduce, display, distribute, execute, and transmit the
Software, and to prepare derivative works of the Software, and
to permit third-parties to whom the Software is furnished to do
so, all subject to the following:

The copyright notices in the Software and this entire statement,
including the above license grant, this restriction and the
following disclaimer, must be included in all copies of the
Software, in whole or in part, and all derivative works of the
Software,
"""
UNICODE_DFS_2016_TEXT = b"""UNICODE, INC. LICENSE AGREEMENT - DATA FILES AND SOFTWARE

COPYRIGHT AND PERMISSION NOTICE

Permission is hereby granted, free of charge, to any person obtaining
a copy of the Unicode data files and any associated documentation
(the "Data Files") or Unicode software and any associated documentation
(the "Software") to deal in the Data Files or Software
without restriction, including without limitation the rights to use,
copy, modify, merge, publish, distribute, and/or sell copies of
the Data Files or Software, and to permit persons to whom the Data Files
or Software are furnished to do so, provided that either
(a) this copyright and permission notice appear with all copies
of the Data Files or Software, or
(b) this copyright and permission notice appear in associated
Documentation.
"""
BSD_2_TEXT = b"""Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

   * Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
   * Redistributions in binary form must reproduce the above
copyright notice, this list of conditions and the following disclaimer
in the documentation and/or other materials provided with the
distribution.
"""
BSD_4_TEXT = b"""Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:
1. Redistributions of source code must retain the above copyright
   notice, this list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright
   notice, this list of conditions and the following disclaimer in the
   documentation and/or other materials provided with the distribution.
3. All advertising materials mentioning features or use of this software
   must display the following acknowledgement:
     This product includes software developed by the University of
     California, Berkeley and its contributors.
4. Neither the name of the University nor the names of its contributors
   may be used to endorse or promote products derived from this software
   without specific prior written permission.
"""
MENTION_TEXT = b"""Except as otherwise noted (below and/or in individual files), Rust is
licensed under the Apache License, Version 2.0 <LICENSE-APACHE> or
<http://www.apache.org/licenses/LICENSE-2.0> or the MIT license
<LICENSE-MIT> or <http://opensource.org/licenses/MIT>, at your option.
"""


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
    assert body == "Body.\n"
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


@pytest.mark.parametrize(
    ("declared", "files"),
    [
        ("MIT", {"LICENSE-APACHE": APACHE_TEXT}),
        ("MIT AND BSD-3-Clause", {"LICENSE": MIT_TEXT}),
        ("MIT OR Apache-2.0", {"LICENSE": b"All rights reserved."}),
        ("MIT OR Apache-2.0", {"COPYRIGHT": MENTION_TEXT}),
        ("MIT", {"LICENSE": BSL_1_0_TEXT}),
        ("BSD-3-Clause", {"LICENSE": BSD_4_TEXT}),
        ("Apache-2.0 WITH LLVM-exception", {"LICENSE": LLVM_EXCEPTION_TEXT}),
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
        ("MIT AND BSD-3-Clause", {"LICENSE": MIT_TEXT + b"\n-----\n" + BSD_TEXT}),
        ("Apache-2.0 AND MIT", {"LICENSE-APACHE": APACHE_TEXT, "LICENSE-MIT": MIT_TEXT}),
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


@pytest.mark.parametrize(
    ("text", "licenses"),
    [
        (APACHE_TEXT, {"Apache-2.0"}),
        (
            APACHE_TEXT + b"\n" + LLVM_EXCEPTION_TEXT,
            {"Apache-2.0", "Apache-2.0 WITH LLVM-exception"},
        ),
        (BSD_TEXT, {"BSD-3-Clause"}),
        (MIT_TEXT, {"MIT"}),
        (UNICODE_TEXT, {"Unicode-3.0"}),
        (UNLICENSE_TEXT, {"Unlicense"}),
        (MIT_TEXT.upper(), {"MIT"}),
        (b"\r\n    ".join(MIT_TEXT.split()), {"MIT"}),
    ],
)
def test_a_license_file_carries_each_permitted_license_whose_text_it_holds(
    build_toolkit, tmp_path, text, licenses
):
    (tmp_path / "LICENSE").write_bytes(text)
    assert build_toolkit.carried([tmp_path / "LICENSE"]) == licenses


@pytest.mark.parametrize(
    "text",
    [
        MENTION_TEXT,
        LLVM_EXCEPTION_TEXT,
        MIT_0_TEXT,
        BSL_1_0_TEXT,
        UNICODE_DFS_2016_TEXT,
        BSD_2_TEXT,
        BSD_4_TEXT,
    ],
)
def test_a_mention_or_the_text_of_a_neighboring_license_carries_no_permitted_license(
    build_toolkit, tmp_path, text
):
    (tmp_path / "LICENSE").write_bytes(text)
    assert build_toolkit.carried([tmp_path / "LICENSE"]) == frozenset()


def test_every_license_file_of_a_crate_is_read(build_toolkit, tmp_path):
    paths = [tmp_path / "LICENSE-APACHE", tmp_path / "LICENSE-MIT", tmp_path / "UNLICENSE"]
    for path, text in zip(paths, [APACHE_TEXT, MIT_TEXT, UNLICENSE_TEXT], strict=True):
        path.write_bytes(text)
    assert build_toolkit.carried(paths) == {"Apache-2.0", "MIT", "Unlicense"}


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
