"""Build and run small consumers of each generated public interface."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from generators.run import generate_protocol


class CompileGeneratedTests(unittest.TestCase):
    schema = "protocol/protocol_v2.yaml"
    # EepromRead(address=0x1234, len=5)
    expected = bytes.fromhex("34 12 05")

    def check_native(self, lang, compiler_names, standard, consumer):
        compiler = next((shutil.which(c) for c in compiler_names if shutil.which(c)), None)
        if not compiler:
            self.skipTest(f"No {lang} compiler installed")
        env = os.environ.copy()
        env["PATH"] = str(Path(compiler).parent) + os.pathsep + env["PATH"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generate_protocol(self.schema, lang, root, handlers="stub")
            main = root / f"main.{lang}"
            main.write_text(consumer, encoding="utf-8")
            sources = sorted((root / "src").glob(f"*.{lang}"))
            exe = root / ("consumer.exe" if os.name == "nt" else "consumer")
            result = subprocess.run(
                [compiler, standard, "-I", root / "include", main, *sources, "-o", exe],
                env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([exe], env=env, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(bytes.fromhex(result.stdout.decode()), self.expected)

    def test_compile_c_sources(self):
        self.check_native("c", ("gcc", "cc"), "-std=c99", """
#include "test_stnd.h"
#include "protocol_descriptor.h"
#include <stdio.h>

int main(void) {
    EepromReadParams request = {0x1234, 5};
    uint8_t buf[3];
    if (test_stnd_protocol_descriptor_size < 4 || test_stnd_protocol_descriptor[0] != 'H')
        return 1;
    if (serialize_EepromReadParams(&request, buf) != sizeof(buf))
        return 2;
    printf("%02x%02x%02x", buf[0], buf[1], buf[2]);
    return 0;
}
""")

    def test_compile_cpp_sources(self):
        self.check_native("cpp", ("g++", "c++"), "-std=c++17", """
#include "protocol.h"
#include <cstdio>

int main() {
    using namespace hm::test_stnd;
    commands::EepromRead::Params request{0x1234, 5};
    uint8_t buf[3];
    if (request.serialize(buf) != sizeof(buf))
        return 1;
    std::printf("%02x%02x%02x", buf[0], buf[1], buf[2]);
    return 0;
}
""")

    def test_generated_python_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            generate_protocol(self.schema, "python", tmp)
            result = subprocess.run(
                [sys.executable, "-c",
                 "from test_stnd.protocol import EepromRead; "
                 "print(EepromRead(0x1234, 5).params_to_bytes().hex())"],
                cwd=Path(tmp) / "python", capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(bytes.fromhex(result.stdout), self.expected)
