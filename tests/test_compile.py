"""Compile generated C/C++ protocol sources to catch linker and syntax errors."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest

import yaml

from generators.v2 import getGenerator


def _find_compiler(names: tuple[str, ...]) -> str | None:
    for name in names:
        path = shutil.which(name)
        if path:
            return path
    return None


def _compiler_works(compiler: str, lang: str) -> bool:
    """Return True if compiler can compile a minimal program."""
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
        with open("protocol/protocol_v2.yaml", "r", encoding="utf-8") as file:
            protocol = yaml.safe_load(file)

        getGenerator("c").generate(
            protocol,
            source_path="generated/v2/c/test_stnd",
            header_path="generated/v2/c/test_stnd",
        )
        getGenerator("cpp").generate(
            protocol,
            source_path="generated/v2/cpp/test_stnd",
            header_path="generated/v2/cpp/test_stnd",
        )

        cls.gcc = _find_compiler(("gcc", "cc"))
        cls.gxx = _find_compiler(("g++", "c++"))

    def test_compile_c_sources(self):
        if not self.gcc:
            self.skipTest("gcc not found")
        if not _compiler_works(self.gcc, "c"):
            self.skipTest(f"gcc found at {self.gcc} but cannot compile a probe program")

        c_dir = "generated/v2/c"
        sources = [os.path.join(c_dir, "types.c"), os.path.join(c_dir, "test_stnd.c")]
        for path in sources:
            self.assertTrue(os.path.isfile(path), path)

        with tempfile.TemporaryDirectory() as build_dir:
            objects = []
            for src in sources:
                obj = os.path.join(build_dir, os.path.basename(src) + ".o")
                result = subprocess.run(
                    [self.gcc, "-std=c99", "-Wall", "-Wextra", "-c", src, "-o", obj, f"-I{c_dir}"],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    msg=f"Failed to compile {src}:\n{result.stderr}\n{result.stdout}",
                )
                objects.append(obj)

            result = subprocess.run([self.gcc, "-o", os.path.join(build_dir, "test_stnd"), *objects], capture_output=True, text=True)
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

        cpp_dir = "generated/v2/cpp"
        sources = [
            "types.cpp",
            "results.cpp",
            "telemetry.cpp",
            "commands.cpp",
            "handlers.cpp",
            "server.cpp",
        ]
        for name in sources:
            self.assertTrue(os.path.isfile(os.path.join(cpp_dir, name)), name)

        with tempfile.TemporaryDirectory() as build_dir:
            objects = []
            for name in sources:
                src = os.path.join(cpp_dir, name)
                obj = os.path.join(build_dir, name + ".o")
                result = subprocess.run(
                    [self.gxx, "-std=c++17", "-Wall", "-Wextra", "-c", src, "-o", obj, f"-I{cpp_dir}"],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    msg=f"Failed to compile {src}:\n{result.stderr}\n{result.stdout}",
                )
                objects.append(obj)

            result = subprocess.run([self.gxx, "-o", os.path.join(build_dir, "protocol"), *objects], capture_output=True, text=True)
            self.assertEqual(
                result.returncode,
                0,
                msg=f"Failed to link C++ objects:\n{result.stderr}\n{result.stdout}",
            )


if __name__ == "__main__":
    unittest.main()
