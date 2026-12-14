import copy
import unittest

from generators.run import load_protocol
from generators.v2.compatibility import check_compatibility
from generators.v2.descriptor import decode_protocol, encode_protocol
from generators.v2.descriptor_client import BlobTransport, fetch_hpd
from generators.v2.model import build_protocol_model


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.schema = load_protocol("protocol/protocol_v2.yaml")
        self.released = build_protocol_model(self.schema)

    def test_append_telemetry_preserves_released_codes_and_hpd(self):
        self.schema["telemetry"].append({"name": "Temperature"})
        extended = build_protocol_model(self.schema)
        check_compatibility(self.released, extended)
        self.assertEqual(extended.telemetry_requests[-1].code, 27)
        for compressed in (False, True):
            blob = encode_protocol(self.schema, compress=compressed)
            self.assertEqual(blob[:4], b"HPD\x03")
            received = fetch_hpd(BlobTransport(blob, max_chunk_payload=32))
            check_compatibility(extended, build_protocol_model(decode_protocol(received)))
        with self.assertRaisesRegex(ValueError, "require HPD v3"):
            encode_protocol(self.schema, container_version=2)

    def test_reassignment_and_nested_field_order(self):
        for section in ("commands", "types"):
            schema = copy.deepcopy(self.schema)
            if section == "commands":
                first, second = schema[section][:2]
                first["code"], second["code"] = second["code"], first["code"]
            else:
                schema[section][0]["fields"].reverse()
            with self.assertRaises(ValueError):
                check_compatibility(self.released, build_protocol_model(schema))
