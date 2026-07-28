"""Compile generated C/C++ protocol sources to catch linker and syntax errors."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest

from generators.run import generate_protocol


def _find_compiler(names: tuple[str, ...]) -> str | None:
    for name in names:
        path = shutil.which(name)
        if path:
            return path
    return None


def _compiler_works(compiler: str, lang: str) -> bool:
    if lang == "c":
        source = "int main(void){return 0;}\n"
        flags = ["-std=c99"]
    else:
        source = "int main(){return 0;}\n"
        flags = ["-std=c++17"]

    with tempfile.TemporaryDirectory() as build_dir:
        src = os.path.join(build_dir, f"probe.{'c' if lang == 'c' else 'cpp'}")
        out = os.path.join(build_dir, "probe")
        with open(src, "w", encoding="utf-8") as file:
            file.write(source)
        result = subprocess.run(
            [compiler, *flags, src, "-o", out],
            capture_output=True,
            text=True,
        )
        return result.returncode == 0


class CompileGeneratedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cpp_dir = "generated/v2/cpp"
        cls.c_dir = "generated/v2/c"
        generate_protocol(
            "protocol/protocol_v2.yaml",
            "c",
            cls.c_dir,
        )
        generate_protocol(
            "protocol/protocol_v2.yaml",
            "cpp",
            cls.cpp_dir,
            handlers="stub",
        )
        cls.gcc = _find_compiler(("gcc", "cc"))
        cls.gxx = _find_compiler(("g++", "c++"))

    def test_compile_c_sources(self):
        if not self.gcc:
            self.skipTest("gcc not found")
        if not _compiler_works(self.gcc, "c"):
            self.skipTest(f"gcc found at {self.gcc} but cannot compile a probe program")

        include_dir = os.path.join(self.c_dir, "include")
        source_dir = os.path.join(self.c_dir, "src")
        sources = [
            os.path.join(source_dir, "types.c"),
            os.path.join(source_dir, "test_stnd.c"),
        ]
        for path in sources:
            self.assertTrue(os.path.isfile(path), path)

        with tempfile.TemporaryDirectory() as build_dir:
            objects = []
            for src in sources:
                obj = os.path.join(build_dir, os.path.basename(src) + ".o")
                result = subprocess.run(
                    [self.gcc, "-std=c99", "-Wall", "-Wextra", "-c", src, "-o", obj, f"-I{include_dir}"],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    msg=f"Failed to compile {src}:\n{result.stderr}\n{result.stdout}",
                )
                objects.append(obj)

            result = subprocess.run(
                [self.gcc, "-o", os.path.join(build_dir, "test_stnd"), *objects],
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                result.returncode,
                0,
                msg=f"Failed to link C objects:\n{result.stderr}\n{result.stdout}",
            )

    def test_compile_cpp_sources(self):
        if not self.gxx:
            self.skipTest("g++ not found")
        if not _compiler_works(self.gxx, "cpp"):
            self.skipTest(f"g++ found at {self.gxx} but cannot compile a probe program")

        include_dir = os.path.join(self.cpp_dir, "include")
        source_dir = os.path.join(self.cpp_dir, "src")
        sources = [
            "types.cpp",
            "results.cpp",
            "telemetry.cpp",
            "commands.cpp",
            "protocol_descriptor.cpp",
            "handlers.cpp",
            "server.cpp",
        ]
        for name in sources:
            self.assertTrue(os.path.isfile(os.path.join(source_dir, name)), name)

        with tempfile.TemporaryDirectory() as build_dir:
            objects = []
            for name in sources:
                src = os.path.join(source_dir, name)
                obj = os.path.join(build_dir, name + ".o")
                result = subprocess.run(
                    [self.gxx, "-std=c++17", "-Wall", "-Wextra", "-c", src, "-o", obj, f"-I{include_dir}"],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    msg=f"Failed to compile {src}:\n{result.stderr}\n{result.stdout}",
                )
                objects.append(obj)

            result = subprocess.run(
                [self.gxx, "-o", os.path.join(build_dir, "protocol"), *objects],
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                result.returncode,
                0,
                msg=f"Failed to link C++ objects:\n{result.stderr}\n{result.stdout}",
            )


if __name__ == "__main__":
    unittest.main()
