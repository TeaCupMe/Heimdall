"""Tests for HPD (Heimdall Protocol Descriptor) binary format."""

import unittest

import yaml

from generators.v2.descriptor import (
    HpdError,
    decode_protocol,
    descriptor_crc32,
    encode_protocol,
    encode_protocol_model,
    render_descriptor_header,
)
from generators.v2.model import build_protocol_model


def _models_equivalent(left, right) -> None:
    assert left.module_name == right.module_name
    assert left.module_version == right.module_version
    assert left.protocol_version == right.protocol_version
    assert len(left.commands) == len(right.commands)
    assert len(left.telemetry) == len(right.telemetry)
    assert len(left.registry.named_types()) == len(right.registry.named_types())

    left_cmds = {cmd.code: cmd for cmd in left.commands}
    right_cmds = {cmd.code: cmd for cmd in right.commands}
    for code, cmd in left_cmds.items():
        other = right_cmds[code]
        assert cmd.name == other.name
        assert cmd.is_telemetry_get == other.is_telemetry_get
        assert cmd.params_wire_size == other.params_wire_size
        assert cmd.response_wire_size == other.response_wire_size


class HpdRoundtripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with open("protocol/protocol_v2.yaml", encoding="utf-8") as file:
            cls.protocol = yaml.safe_load(file)
        cls.model = build_protocol_model(cls.protocol)

    def test_encode_decode_protocol_v2_with_descriptions(self):
        blob = encode_protocol(
            self.protocol,
            include_descriptions=True,
            container_version=2,
            compress=False,
        )
        decoded = decode_protocol(blob)
        decoded_model = build_protocol_model(decoded)
        _models_equivalent(self.model, decoded_model)
        self.assertEqual(decoded["module"]["name"], "test_stnd")
        self.assertGreater(len(decoded["commands"]), 0)
        self.assertEqual(blob[:4], b"HPD\x02")

    def test_encode_decode_v2_zlib(self):
        blob = encode_protocol(
            self.protocol,
            include_descriptions=True,
            container_version=2,
            compress=True,
        )
        self.assertEqual(blob[:4], b"HPD\x02")
        decoded = decode_protocol(blob)
        decoded_model = build_protocol_model(decoded)
        _models_equivalent(self.model, decoded_model)

    def test_v2_zlib_is_smaller_than_v2_uncompressed(self):
        uncompressed = encode_protocol(
            self.protocol,
            include_descriptions=True,
            container_version=2,
            compress=False,
        )
        compressed = encode_protocol(
            self.protocol,
            include_descriptions=True,
            container_version=2,
            compress=True,
        )
        self.assertLess(len(compressed), len(uncompressed))

    def test_encode_decode_v1_backward_compatible(self):
        blob = encode_protocol(
            self.protocol,
            include_descriptions=False,
            container_version=1,
            compress=False,
        )
        self.assertEqual(blob[:4], b"HPD\x01")
        decoded = decode_protocol(blob)
        build_protocol_model(decoded)

    def test_encode_decode_without_descriptions(self):
        blob = encode_protocol(
            self.protocol,
            include_descriptions=False,
            container_version=2,
            compress=False,
        )
        decoded = decode_protocol(blob)
        decoded_model = build_protocol_model(decoded)
        _models_equivalent(self.model, decoded_model)
        self.assertNotIn("description", decoded["commands"][0])

        with_desc = encode_protocol(
            self.protocol,
            include_descriptions=True,
            container_version=2,
            compress=False,
        )
        self.assertLess(len(blob), len(with_desc))

    def test_encode_protocol_model(self):
        blob = encode_protocol_model(self.model)
        decoded = decode_protocol(blob)
        decoded_model = build_protocol_model(decoded)
        _models_equivalent(self.model, decoded_model)

    def test_small_protocol_includes_metadata_in_frame_limits(self):
        model = build_protocol_model({"module": {"name": "small"}, "protocol_version": "2.0"})
        self.assertEqual(model.max_request_frame_size, 6)
        self.assertEqual(model.max_reply_frame_size, 11)

    def test_crc_detects_corruption(self):
        blob = bytearray(encode_protocol(self.protocol))
        blob[20] ^= 0xFF
        with self.assertRaises(HpdError):
            decode_protocol(bytes(blob))

    def test_render_descriptor_header(self):
        blob = encode_protocol(self.protocol, include_descriptions=False)
        header = render_descriptor_header(blob, module_name="test_stnd")
        self.assertIn("namespace hm::test_stnd::descriptor", header)
        self.assertIn("kProtocolDescriptor[]", header)
        self.assertIn("process_info", header)

    def test_fetch_hpd_via_blob_transport(self):
        from generators.v2.descriptor_client import BlobTransport, fetch_and_decode_protocol

        blob = encode_protocol_model(self.model, include_descriptions=True, compress=True)
        max_chunk = self.model.max_reply_frame_size - 2 - 5
        transport = BlobTransport(blob, max_chunk_payload=max_chunk)
        decoded = fetch_and_decode_protocol(transport, chunk_size=32)
        decoded_model = build_protocol_model(decoded)
        _models_equivalent(self.model, decoded_model)

    def test_enum_roundtrip(self):
        protocol = {
            "protocol_version": "2.0",
            "module": {"name": "enum_mod", "version": "1.0"},
            "types": [
                {
                    "name": "Scale",
                    "kind": "enum",
                    "base": "uint8_t",
                    "values": [
                        {"name": "G2", "value": 0},
                        {"name": "G4", "value": 1},
                    ],
                }
            ],
            "telemetry": [],
            "commands": [
                {
                    "name": "SetScale",
                    "code": 1,
                    "params": [{"name": "scale", "type": "Scale"}],
                }
            ],
        }
        model = build_protocol_model(protocol)
        blob = encode_protocol(protocol, include_descriptions=True, compress=False)
        decoded = decode_protocol(blob)
        self.assertEqual(decoded["types"][0]["kind"], "enum")
        self.assertEqual(decoded["types"][0]["values"][1]["name"], "G4")
        decoded_model = build_protocol_model(decoded)
        _models_equivalent(model, decoded_model)
        scale = decoded_model.registry.resolve("Scale")
        from generators.v2.types import EnumType

        self.assertIsInstance(scale, EnumType)
        self.assertEqual(scale.values[0].value, 0)


if __name__ == "__main__":
    unittest.main()
