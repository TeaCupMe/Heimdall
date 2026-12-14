"""Fetch HPD blob from a device using meta-commands 0xFE / 0xFF."""

from __future__ import annotations

from collections.abc import Callable

from generators.v2 import hpd_wire
from generators.v2.descriptor import (
    HPD_CHUNK_CODE,
    HPD_INFO_CODE,
    HpdError,
    decode_protocol,
    descriptor_crc32,
)

REPLY_STATUS_SUCCESS = 0
INFO_PAYLOAD_SIZE = hpd_wire.INFO_PAYLOAD.size
CHUNK_HEADER_SIZE = hpd_wire.CHUNK_FIELDS.size

TransportFn = Callable[[bytes], bytes]


class HpdFetchError(RuntimeError):
    """Failed to fetch or validate HPD from device."""


def _parse_info_response(response: bytes) -> tuple[int, int, int]:
    if len(response) < 2 + INFO_PAYLOAD_SIZE:
        raise HpdFetchError("HPD info response too short")
    if response[0] != HPD_INFO_CODE:
        raise HpdFetchError(f"Unexpected info response code 0x{response[0]:02X}")
    if response[1] != REPLY_STATUS_SUCCESS:
        raise HpdFetchError(f"HPD info request failed with status {response[1]}")
    total_size, crc32, format_version = hpd_wire.INFO_PAYLOAD.unpack_from(response, 2)
    if format_version not in (1, 2, 3):
        raise HpdFetchError(f"Unsupported HPD format version {format_version}")
    return total_size, crc32, format_version


def _parse_chunk_response(response: bytes) -> tuple[int, bytes]:
    if len(response) < 2 + CHUNK_HEADER_SIZE:
        raise HpdFetchError("HPD chunk response too short")
    if response[0] != HPD_CHUNK_CODE:
        raise HpdFetchError(f"Unexpected chunk response code 0x{response[0]:02X}")
    if response[1] != REPLY_STATUS_SUCCESS:
        raise HpdFetchError(f"HPD chunk request failed with status {response[1]}")
    offset, length = hpd_wire.CHUNK_FIELDS.unpack_from(response, 2)
    start = 2 + CHUNK_HEADER_SIZE
    data = response[start : start + length]
    if len(data) != length:
        raise HpdFetchError("HPD chunk payload truncated")
    return offset, data


def fetch_hpd(transport: TransportFn, *, chunk_size: int = 64) -> bytes:
    """Download the embedded HPD blob via meta-commands.

    ``transport`` sends a request frame and returns the full response frame.
    """
    if chunk_size < 1 or chunk_size > 255:
        raise ValueError("chunk_size must be in [1, 255]")

    info_response = transport(bytes([HPD_INFO_CODE]))
    total_size, expected_crc, _ = _parse_info_response(info_response)

    blob = bytearray(total_size)
    offset = 0
    while offset < total_size:
        request = bytes([HPD_CHUNK_CODE]) + hpd_wire.CHUNK_FIELDS.pack(offset, chunk_size)
        chunk_response = transport(request)
        chunk_offset, chunk_data = _parse_chunk_response(chunk_response)
        if chunk_offset != offset:
            raise HpdFetchError(
                f"HPD chunk offset mismatch: expected {offset}, got {chunk_offset}"
            )
        if not chunk_data:
            raise HpdFetchError("HPD chunk returned zero bytes before end of blob")
        end = offset + len(chunk_data)
        if end > total_size:
            raise HpdFetchError("HPD chunk exceeds declared total size")
        blob[offset:end] = chunk_data
        offset = end

    payload = bytes(blob)
    if len(payload) < 4:
        raise HpdFetchError("HPD download too short")
    if descriptor_crc32(payload[:-4]) != expected_crc:
        raise HpdFetchError("HPD CRC mismatch after download")
    return payload


def fetch_and_decode_protocol(
    transport: TransportFn,
    *,
    chunk_size: int = 64,
) -> dict:
    """Download HPD from device and decode into a protocol dict."""
    return decode_protocol(fetch_hpd(transport, chunk_size=chunk_size))


class BlobTransport:
    """In-process transport for tests: mirrors firmware descriptor handlers."""

    def __init__(self, blob: bytes, *, max_chunk_payload: int) -> None:
        self._blob = blob
        self._max_chunk_payload = max_chunk_payload

    def __call__(self, request: bytes) -> bytes:
        if not request:
            raise HpdFetchError("Empty request")
        code = request[0]
        if code == HPD_INFO_CODE:
            if len(request) != 1:
                raise HpdFetchError("Invalid info request size")
            crc = descriptor_crc32(self._blob[:-4])
            body = hpd_wire.INFO_PAYLOAD.pack(len(self._blob), crc, self._blob[3])
            return bytes([HPD_INFO_CODE, REPLY_STATUS_SUCCESS]) + body
        if code == HPD_CHUNK_CODE:
            if len(request) != hpd_wire.CHUNK_REQUEST_SIZE:
                raise HpdFetchError("Invalid chunk request size")
            offset, max_len = hpd_wire.CHUNK_FIELDS.unpack_from(request, 1)
            if offset > len(self._blob):
                raise HpdFetchError("Chunk offset out of range")
            remaining = len(self._blob) - offset
            chunk = min(remaining, max_len, self._max_chunk_payload)
            data = self._blob[offset : offset + chunk]
            header = hpd_wire.CHUNK_FIELDS.pack(offset, len(data))
            return bytes([HPD_CHUNK_CODE, REPLY_STATUS_SUCCESS]) + header + data
        raise HpdFetchError(f"Unsupported request code 0x{code:02X}")
