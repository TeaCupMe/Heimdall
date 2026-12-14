import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(all(shutil.which(t) for t in ("cmake", "ninja", "g++")),
                     "requires CMake, Ninja and g++")
class IncrementalBuildTests(unittest.TestCase):
    def test_template_edit_mode_switch_and_missing_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("cmake", "generators"):
                shutil.copytree(folder, root / folder, ignore=shutil.ignore_patterns("__pycache__"))
            for file in ("generate.py", "VERSION"):
                shutil.copy(file, root)
            shutil.copy("examples/device-wrapper/protocol/protocol.yaml", root)
            (root / "CMakeLists.txt").write_text(
                'cmake_minimum_required(VERSION 3.16)\nproject(check LANGUAGES CXX)\n'
                'include(cmake/Heimdall.cmake)\n'
                'heimdall_generate(YAML protocol.yaml OUTPUT_DIR "${CMAKE_BINARY_DIR}/out" '
                'HANDLERS "${MODE}")\n'
                'if(MODE STREQUAL "stub")\n'
                '  add_executable(probe probe.cpp)\n'
                '  target_link_libraries(probe PRIVATE heimdall_protocol)\n'
                'endif()\n', encoding="utf-8")
            (root / "probe.cpp").write_text("""
#include "protocol.h"
namespace hm::fake_accel {
commands::SoftReset::Result handle(const commands::SoftReset::Params&) { return Ok{}; }
}
int main() {
    using namespace hm::fake_accel;
    uint8_t out[Protocol::kMaxReplyFrameSize]{};
    const uint8_t reset[] = {commands::SoftReset::CODE};
    if (Protocol::process(reset, sizeof(reset), out, sizeof(out)) != 2 || out[1] != 0)
        return 1;
    const uint8_t scale[] = {commands::SetScale::CODE, 1};
    return Protocol::process(scale, sizeof(scale), out, sizeof(out)) == 3 &&
           out[1] != 0 && out[2] == 0xff ? 0 : 2;
}
""", encoding="utf-8")
            env = os.environ.copy()
            compiler = Path(shutil.which("g++")).resolve()
            env["PATH"] = str(compiler.parent) + os.pathsep + env["PATH"]

            def cmake(*args):
                result = subprocess.run(["cmake", *args], cwd=root, env=env, text=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                self.assertEqual(result.returncode, 0, result.stdout)

            def configure(build, mode):
                cmake("-S", ".", "-B", build, "-G", "Ninja", f"-DMODE={mode}",
                      f"-DCMAKE_CXX_COMPILER={compiler}", f"-DPython3_EXECUTABLE={sys.executable}")

            configure("build", "stub")
            cmake("--build", "build")
            probe = root / "build" / ("probe.exe" if os.name == "nt" else "probe")
            subprocess.run([probe], env=env, check=True)
            out = root / "build/out"
            self.assertTrue((out / "src/handlers.cpp").is_file())
            template = root / "generators/v2/templates/cpp/pack.h.j2"
            with template.open("a", encoding="utf-8") as f:
                f.write("\n// changed template\n")
            cmake("--build", "build")
            header = out / "include/pack.h"
            self.assertIn("changed template", header.read_text(encoding="utf-8"))
            header.unlink()
            cmake("--build", "build")
            self.assertTrue(header.is_file())
            configure("build", "object")
            cmake("--build", "build")
            configure("clean", "object")
            cmake("--build", "clean")

            def snapshot(directory):
                return {p.relative_to(directory): p.read_bytes()
                        for subdir in ("include", "src")
                        for p in (directory / subdir).iterdir()}

            self.assertEqual(snapshot(out), snapshot(root / "clean/out"))
