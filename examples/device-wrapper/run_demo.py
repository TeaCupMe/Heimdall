#!/usr/bin/env python3
"""Generate handlers=object protocol and optionally compile/run the demo."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from generators.run import generate_protocol


def main() -> int:
    example = Path(__file__).resolve().parent
    yaml_path = example / "protocol" / "protocol.yaml"
    output_dir = example / "build" / "generated"

    print("== Generate C++ with handlers=object ==")
    generate_protocol(yaml_path, "cpp", output_dir, handlers="object")
    include = output_dir / "include"
    src = output_dir / "src"

    assert (include / "server.h").is_file()
    assert not (include / "handlers.h").exists()
    server_h = (include / "server.h").read_text(encoding="utf-8")
    assert "virtual" in server_h and "bind()" in server_h
    assert "ProcessFn" in server_h
    print(f"  wrote {include / 'server.h'} (Protocol ABC)")

    gxx = shutil.which("g++")
    if not gxx and Path(r"C:\msys64\mingw64\bin\g++.exe").is_file():
        gxx = r"C:\msys64\mingw64\bin\g++.exe"
    if not gxx:
        print("g++ not found — generation OK, skip compile")
        return 0

    # MinGW needs its bin/ on PATH for as/ld when g++ is invoked by absolute path.
    env = os.environ.copy()
    gxx_dir = str(Path(gxx).resolve().parent)
    env["PATH"] = gxx_dir + os.pathsep + env.get("PATH", "")

    print(f"== Compile with {gxx} ==")
    obj_dir = example / "build" / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    sources = [
        src / "types.cpp",
        src / "results.cpp",
        src / "telemetry.cpp",
        src / "commands.cpp",
        src / "protocol_descriptor.cpp",
        src / "server.cpp",
        example / "src" / "main.cpp",
    ]
    objs = []
    for path in sources:
        obj = obj_dir / (path.name + ".o")
        result = subprocess.run(
            [gxx, "-std=c++17", "-Wall", "-c", str(path), "-o", str(obj), f"-I{include}"],
            capture_output=True,
            text=True,
            env=env,
        )
        if result.returncode != 0:
            print(result.stderr or result.stdout)
            return 1
        objs.append(obj)

    exe = example / "build" / "device_wrapper_demo"
    if os.name == "nt":
        exe = exe.with_suffix(".exe")
    result = subprocess.run(
        [gxx, "-o", str(exe), *[str(o) for o in objs]],
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode != 0:
        print(result.stderr or result.stdout)
        return 1

    print("== Run ==")
    result = subprocess.run([str(exe)], capture_output=True, text=True, env=env)
    print(result.stdout)
    if result.returncode != 0:
        print(result.stderr)
        return result.returncode
    if "All demos OK" not in result.stdout:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
