import os
import unittest

import yaml

from generators.v2.model import build_protocol_model
from generators.v2.types import (
    ArrayType,
    PrimitiveType,
    StructType,
    TypeRegistry,
    normalize_type_name,
    parse_inline_array,
)


class TypeRegistryTests(unittest.TestCase):
    def test_normalize_type_aliases(self):
        self.assertEqual(normalize_type_name("uint8"), "uint8_t")
        self.assertEqual(normalize_type_name("float32"), "float")

    def test_parse_inline_array(self):
        self.assertEqual(parse_inline_array("uint8_t[16]"), ("uint8_t", 16))
        self.assertIsNone(parse_inline_array("Version"))

    def test_struct_and_array_types(self):
        registry = TypeRegistry(
            [
                {
                    "name": "Version",
                    "kind": "struct",
                    "fields": [
                        {"name": "major", "type": "uint8_t"},
                        {"name": "minor", "type": "uint8_t"},
                        {"name": "patch", "type": "uint8_t"},
                    ],
                },
                {"name": "ByteArray16", "kind": "array", "base": "uint8_t", "len": 16},
            ]
        )

        version = registry.resolve("Version")
        self.assertIsInstance(version, StructType)
        self.assertEqual(version.size(), 3)

        array_type = registry.resolve("ByteArray16")
        self.assertIsInstance(array_type, ArrayType)
        self.assertEqual(array_type.size(), 16)

    def test_inline_array_resolution(self):
        registry = TypeRegistry([])
        inline = registry.resolve("uint8_t[8]")
        self.assertIsInstance(inline, ArrayType)
        self.assertEqual(inline.length, 8)
        self.assertIsInstance(inline.base, PrimitiveType)

    def test_unknown_type_raises(self):
        registry = TypeRegistry([])
        with self.assertRaises(ValueError):
            registry.resolve("MissingType", "test")


class ProtocolModelTests(unittest.TestCase):
    def test_build_protocol_model(self):
        with open("protocol/protocol_v2.yaml", "r", encoding="utf-8") as file:
            protocol = yaml.safe_load(file)

        model = build_protocol_model(protocol)
        self.assertEqual(model.module_name, "test_stnd")
        self.assertGreater(len(model.commands), 0)

        get_version = model.commands[0]
        self.assertEqual(get_version.name, "GetVersion")
        self.assertTrue(get_version.is_telemetry_get)
        self.assertEqual(get_version.code, 0)
        self.assertEqual(len(get_version.params), 0)
        self.assertEqual(get_version.response_type_name, "TelemetryVersion")

        get_status = model.commands[1]
        self.assertEqual(get_status.name, "GetStatus")
        self.assertTrue(get_status.is_telemetry_get)
        self.assertEqual(get_status.code, 1)

        reset = next(cmd for cmd in model.commands if cmd.name == "Reset")
        self.assertEqual(reset.code, 2)
        self.assertFalse(reset.is_telemetry_get)

        gpio_read = next(cmd for cmd in model.commands if cmd.name == "GpioRead")
        self.assertEqual(len(gpio_read.response), 1)
        self.assertIsInstance(gpio_read.response[0].type, PrimitiveType)

        eeprom_read = next(cmd for cmd in model.commands if cmd.name == "EepromRead")
        self.assertIsInstance(eeprom_read.response[0].type, ArrayType)
        self.assertEqual(eeprom_read.response[0].type.length, 64)


class GenerationTests(unittest.TestCase):
    def test_generate_python_c_and_cpp(self):
        with open("protocol/protocol_v2.yaml", "r", encoding="utf-8") as file:
            protocol = yaml.safe_load(file)

        from generators.v2 import getGenerator

        getGenerator("python").generate(protocol, output_path="generated/v2/python/test_stnd")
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

        self.assertTrue(os.path.exists("generated/v2/python/test_stnd/types.py"))
        self.assertTrue(os.path.exists("generated/v2/python/test_stnd/protocol.py"))
        self.assertTrue(os.path.exists("generated/v2/python/test_stnd/__init__.py"))
        self.assertTrue(os.path.exists("generated/v2/c/types.h"))
        self.assertTrue(os.path.exists("generated/v2/c/types.c"))
        self.assertTrue(os.path.exists("generated/v2/c/test_stnd.h"))
        self.assertTrue(os.path.exists("generated/v2/c/test_stnd.c"))
        self.assertTrue(os.path.exists("generated/v2/cpp/types.h"))
        self.assertTrue(os.path.exists("generated/v2/cpp/types.cpp"))
        self.assertTrue(os.path.exists("generated/v2/cpp/test_stnd.h"))
        self.assertTrue(os.path.exists("generated/v2/cpp/test_stnd.cpp"))

        with open("generated/v2/cpp/types.h", encoding="utf-8") as file:
            types_header = file.read()
        self.assertIn("uint8_t serialize(uint8_t* buf) const;", types_header)
        self.assertIn("void deserialize(const uint8_t* buf);", types_header)
        self.assertIn("struct Version {", types_header)
        self.assertIn("struct ByteArray64 {", types_header)


if __name__ == "__main__":
    unittest.main()
