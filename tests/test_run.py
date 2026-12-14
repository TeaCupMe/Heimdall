"""Tests for programmatic API and CLI."""

import os
import subprocess
import sys
import tempfile
import unittest

import yaml

from generators.run import generate_protocol, load_protocol, package_version, validate_protocol


class RunApiTests(unittest.TestCase):
    def test_package_version(self):
        self.assertEqual(package_version(), "0.3.0")

    def test_validate_protocol_v2(self):
        with open("protocol/protocol_v2.yaml", encoding="utf-8") as file:
            protocol = yaml.safe_load(file)
        validate_protocol(protocol)

    def test_generate_cpp_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = generate_protocol(
                "protocol/protocol_v2.yaml",
                "cpp",
                tmp,
                handlers="stub",
            )
            self.assertEqual(result["lang"], "cpp")
            self.assertTrue(os.path.isdir(os.path.join(tmp, "include")))
            self.assertTrue(os.path.isdir(os.path.join(tmp, "src")))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "include", "protocol.h")))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "src", "handlers.cpp")))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "heimdall_targets.cmake")))

    def test_generate_cpp_handlers_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            generate_protocol(
                "examples/minimal-firmware/protocol/protocol.yaml",
                "cpp",
                tmp,
                handlers="none",
            )
            self.assertTrue(os.path.isfile(os.path.join(tmp, "include", "handlers.h")))
            self.assertFalse(os.path.exists(os.path.join(tmp, "src", "handlers.cpp")))

    def test_generate_cpp_handlers_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            generate_protocol(
                "examples/device-wrapper/protocol/protocol.yaml",
                "cpp",
                tmp,
                handlers="object",
            )
            self.assertFalse(os.path.exists(os.path.join(tmp, "include", "handlers.h")))
            self.assertFalse(os.path.exists(os.path.join(tmp, "src", "handlers.cpp")))
            server_h = os.path.join(tmp, "include", "server.h")
            self.assertTrue(os.path.isfile(server_h))
            with open(server_h, encoding="utf-8") as file:
                text = file.read()
            self.assertIn("bind()", text)
            self.assertIn("virtual", text)
            self.assertIn("process(", text)
            with self.assertRaises(ValueError):
                generate_protocol(
                    "examples/device-wrapper/protocol/protocol.yaml",
                    "c",
                    tmp,
                    handlers="object",
                )

    def test_generate_python_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = generate_protocol("protocol/protocol_v2.yaml", "python", tmp)
            self.assertEqual(result["module_name"], "test_stnd")
            self.assertTrue(os.path.isfile(os.path.join(tmp, "python", "test_stnd", "protocol.py")))


class CliTests(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "generate.py", *args],
            capture_output=True,
            text=True,
        )

    def test_cli_version(self):
        result = self._run("--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Heimdall", result.stdout)

    def test_cli_verbose_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                "generate",
                "--yaml",
                "protocol/protocol_v2.yaml",
                "--lang",
                "cpp",
                "--output",
                tmp,
                "--handlers",
                "stub",
                "--verbose",
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_cli_validate(self):
        result = self._run("validate", "--yaml", "protocol/protocol_v2.yaml")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_descriptor_demo_script(self):
        result = subprocess.run(
            [sys.executable, "examples/descriptor-demo/run_demo.py"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("fetch roundtrip OK", result.stdout)
        self.assertTrue(
            os.path.isfile("examples/descriptor-demo/build/generated/include/protocol_descriptor.bin")
        )

    def test_device_wrapper_demo_script(self):
        result = subprocess.run(
            [sys.executable, "examples/device-wrapper/run_demo.py"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("All demos OK", result.stdout)

    def test_cli_generate_cpp(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                "generate",
                "--yaml",
                "protocol/protocol_v2.yaml",
                "--lang",
                "cpp",
                "--output",
                tmp,
                "--handlers",
                "stub",
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "include", "protocol.h")))

    def test_legacy_cli_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                "--yaml",
                "protocol/protocol_v2.yaml",
                "--cpp",
                "--c-output",
                tmp,
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "include", "protocol.h")))


if __name__ == "__main__":
    unittest.main()
