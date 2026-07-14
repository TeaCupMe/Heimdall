"""Wire-format consistency tests."""

import struct
import unittest

from generators.run import generate_protocol


class WireFormatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        generate_protocol("protocol/protocol_v2.yaml", "cpp", "generated/v2/cpp", handlers="none")
        generate_protocol("protocol/protocol_v2.yaml", "c", "generated/v2/c")

    def test_python_struct_is_little_endian(self):
        self.assertEqual(struct.pack("<H", 0x0102), b"\x02\x01")
        self.assertEqual(struct.pack("<I", 0x01020304), b"\x04\x03\x02\x01")
        self.assertEqual(struct.pack("<Q", 0x0102030405060708), b"\x08\x07\x06\x05\x04\x03\x02\x01")

    def test_generated_pack_uses_explicit_little_endian(self):
        for path in ("generated/v2/cpp/include/pack.h", "generated/v2/c/include/pack.h"):
            with open(path, encoding="utf-8") as file:
                content = file.read()
            self.assertIn("hm_put_le16", content)
            self.assertIn("hm_get_le32", content)
            self.assertNotIn("memcpy(buf, &val, 2)", content)


if __name__ == "__main__":
    unittest.main()
