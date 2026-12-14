import os
import unittest

import yaml

from generators.v2.model import build_protocol_model
from generators.v2.types import (
    ArrayType,
    EnumType,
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

    def test_float_array_type(self):
        registry = TypeRegistry(
            [{"name": "FloatArray24", "kind": "array", "base": "float", "len": 24}]
        )
        float_array = registry.resolve("FloatArray24")
        self.assertIsInstance(float_array, ArrayType)
        self.assertEqual(float_array.size(), 96)
        self.assertEqual(float_array.py_struct_format(), "<" + "f" * 24)
        self.assertEqual(float_array.py_serialize("values"), "FloatArray24.pack(values)")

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

    def test_enum_type(self):
        registry = TypeRegistry(
            [
                {
                    "name": "Scale",
                    "kind": "enum",
                    "base": "uint8_t",
                    "values": [
                        {"name": "G2", "value": 0},
                        {"name": "G4", "value": 1},
                        {"name": "G8", "value": 2},
                    ],
                },
                {
                    "name": "Config",
                    "kind": "struct",
                    "fields": [{"name": "scale", "type": "Scale"}],
                },
            ]
        )
        scale = registry.resolve("Scale")
        self.assertIsInstance(scale, EnumType)
        self.assertEqual(scale.size(), 1)
        self.assertEqual(scale.base.canonical_name, "uint8_t")
        self.assertEqual([v.name for v in scale.values], ["G2", "G4", "G8"])
        self.assertIn("enum class Scale : uint8_t", scale.cpp_enum_block())
        self.assertIn("Scale_G2 = 0", scale.c_typedef_block())

        config = registry.resolve("Config")
        self.assertIsInstance(config, StructType)
        self.assertIsInstance(config.fields[0].type, EnumType)
        self.assertEqual(config.size(), 1)

    def test_enum_rejects_bad_base_and_duplicates(self):
        with self.assertRaises(ValueError):
            TypeRegistry(
                [
                    {
                        "name": "Bad",
                        "kind": "enum",
                        "base": "float",
                        "values": [{"name": "A", "value": 0}],
                    }
                ]
            )
        with self.assertRaises(ValueError):
            TypeRegistry(
                [
                    {
                        "name": "Dup",
                        "kind": "enum",
                        "base": "uint8_t",
                        "values": [
                            {"name": "A", "value": 0},
                            {"name": "B", "value": 0},
                        ],
                    }
                ]
            )


class ProtocolModelTests(unittest.TestCase):
    def test_build_protocol_model(self):
        with open("protocol/protocol_v2.yaml", "r", encoding="utf-8") as file:
            protocol = yaml.safe_load(file)

        model = build_protocol_model(protocol)
        self.assertEqual(model.module_name, "test_stnd")
        self.assertGreater(len(model.commands), 0)

        get_version = model.commands[0]
        self.assertEqual(get_version.name, "Version")
        self.assertEqual(get_version.flat_name, "GetVersion")
        self.assertTrue(get_version.is_telemetry_get)
        self.assertEqual(get_version.code, 0)
        self.assertEqual(len(get_version.params), 0)
        self.assertEqual(get_version.response_type_name, "Version")

        get_status = model.commands[1]
        self.assertEqual(get_status.name, "Status")
        self.assertEqual(get_status.flat_name, "GetStatus")
        self.assertTrue(get_status.is_telemetry_get)
        self.assertEqual(get_status.code, 1)

        adc_values = model.commands[2]
        self.assertEqual(adc_values.name, "AdcValues")
        self.assertTrue(adc_values.is_telemetry_get)
        self.assertEqual(adc_values.code, 2)
        self.assertIsInstance(adc_values.response[0].type, ArrayType)
        self.assertEqual(adc_values.response[0].type.length, 24)
        self.assertEqual(adc_values.response[0].type.size(), 96)

        reset = next(cmd for cmd in model.regular_commands if cmd.name == "Reset")
        self.assertEqual(reset.code, 3)
        self.assertFalse(reset.is_telemetry_get)

        gpio_read = next(cmd for cmd in model.commands if cmd.name == "GpioRead")
        self.assertEqual(len(gpio_read.response), 1)
        self.assertIsInstance(gpio_read.response[0].type, PrimitiveType)

        eeprom_read = next(cmd for cmd in model.commands if cmd.name == "EepromRead")
        self.assertIsInstance(eeprom_read.response[0].type, ArrayType)
        self.assertEqual(eeprom_read.response[0].type.length, 64)

    def test_duplicate_command_code_raises(self):
        protocol = {
            "module": {"name": "m", "version": "1"},
            "protocol_version": "2.0",
            "commands": [
                {"name": "A", "code": 1},
                {"name": "B", "code": 1},
            ],
        }
        with self.assertRaises(ValueError):
            build_protocol_model(protocol)

    def test_command_name_conflicts_with_telemetry(self):
        protocol = {
            "module": {"name": "m", "version": "1"},
            "protocol_version": "2.0",
            "telemetry": [{"name": "Status", "fields": [{"name": "x", "type": "uint8_t"}]}],
            "commands": [{"name": "Status", "code": 5}],
        }
        with self.assertRaises(ValueError):
            build_protocol_model(protocol)

    def test_generate_python_c_and_cpp(self):
        with open("protocol/protocol_v2.yaml", "r", encoding="utf-8") as file:
            protocol = yaml.safe_load(file)

        from generators.run import generate_protocol

        generate_protocol("protocol/protocol_v2.yaml", "python", "generated/v2/python")
        generate_protocol("protocol/protocol_v2.yaml", "c", "generated/v2/c")
        generate_protocol("protocol/protocol_v2.yaml", "cpp", "generated/v2/cpp", handlers="stub")

        self.assertTrue(os.path.exists("generated/v2/python/python/test_stnd/types.py"))
        self.assertTrue(os.path.exists("generated/v2/python/python/test_stnd/protocol.py"))
        self.assertTrue(os.path.exists("generated/v2/c/include/types.h"))
        self.assertTrue(os.path.exists("generated/v2/c/include/pack.h"))
        self.assertTrue(os.path.exists("generated/v2/c/include/test_stnd.h"))

        with open("generated/v2/c/include/pack.h", encoding="utf-8") as file:
            c_pack_header = file.read()
        self.assertIn("pack_uint8", c_pack_header)

        with open("generated/v2/c/src/test_stnd.c", encoding="utf-8") as file:
            c_protocol_src = file.read()
        self.assertIn('#include "pack.h"', c_protocol_src)

        for name in (
            "heimdall_targets.cmake",
            "include/pack.h",
            "include/types.h",
            "src/types.cpp",
            "include/results.h",
            "src/results.cpp",
            "include/telemetry.h",
            "src/telemetry.cpp",
            "include/requests.h",
            "include/commands.h",
            "src/commands.cpp",
            "include/handlers.h",
            "src/handlers.cpp",
            "include/server.h",
            "src/server.cpp",
            "include/protocol.h",
        ):
            self.assertTrue(os.path.exists(f"generated/v2/cpp/{name}"), name)

        with open("generated/v2/cpp/include/pack.h", encoding="utf-8") as file:
            pack_header = file.read()
        self.assertIn("pack_uint8", pack_header)
        self.assertIn("unpack_bool", pack_header)

        with open("generated/v2/cpp/src/commands.cpp", encoding="utf-8") as file:
            commands_src = file.read()
        self.assertIn('#include "pack.h"', commands_src)
        self.assertIn("pack_uint8", commands_src)

        with open("generated/v2/python/python/test_stnd/types.py", encoding="utf-8") as file:
            python_types = file.read()
        self.assertIn("class FloatArray24:", python_types)
        self.assertIn("List[float]", python_types)

        with open("generated/v2/cpp/src/types.cpp", encoding="utf-8") as file:
            cpp_types = file.read()
        self.assertIn("pack_float(data[i], ptr)", cpp_types)

        with open("generated/v2/cpp/include/telemetry.h", encoding="utf-8") as file:
            telemetry_header = file.read()
        self.assertIn("namespace hm::test_stnd::telemetry", telemetry_header)
        self.assertIn("struct Version {", telemetry_header)

        with open("generated/v2/cpp/include/requests.h", encoding="utf-8") as file:
            requests_header = file.read()
        self.assertIn("namespace hm::test_stnd::requests", requests_header)
        self.assertIn("struct Version {", requests_header)
        self.assertIn("using Response = telemetry::Version;", requests_header)
        self.assertIn("std::variant", requests_header)

        with open("generated/v2/cpp/include/commands.h", encoding="utf-8") as file:
            commands_header = file.read()
        self.assertIn("namespace hm::test_stnd::commands", commands_header)
        self.assertIn("struct GpioRead {", commands_header)
        self.assertIn("using Response = ::hm::test_stnd::Ok;", commands_header)
        self.assertIn("using Result = std::variant<Response, ::hm::test_stnd::Error>;", commands_header)

        with open("generated/v2/cpp/include/server.h", encoding="utf-8") as file:
            server_header = file.read()
        self.assertIn("class Protocol", server_header)
        self.assertIn("static size_t process(", server_header)
        self.assertNotIn("feed(", server_header)
        self.assertNotIn("input_buffer_", server_header)

        with open("generated/v2/cpp/include/handlers.h", encoding="utf-8") as file:
            handlers_hdr = file.read()
        self.assertIn("__attribute__((weak))", handlers_hdr)

        with open("generated/v2/cpp/src/handlers.cpp", encoding="utf-8") as file:
            handlers_src = file.read()
        self.assertIn("HM_WEAK_IMPL", handlers_src)


if __name__ == "__main__":
    unittest.main()
