"""HPD metadata command codes and fixed wire layouts (little endian)."""

from struct import Struct

INFO_CODE = 0xFE
CHUNK_CODE = 0xFF
INFO_PAYLOAD = Struct("<IIB")  # descriptor length, CRC, container version
CHUNK_FIELDS = Struct("<IB")  # offset, requested or returned length
CHUNK_REQUEST_SIZE = 1 + CHUNK_FIELDS.size
INFO_REPLY_SIZE = 2 + INFO_PAYLOAD.size
