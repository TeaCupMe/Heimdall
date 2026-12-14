"""Heimdall Protocol Descriptor (HPD) binary format — encode/decode protocol YAML."""

from __future__ import annotations

import struct
import zlib

from generators.v2 import hpd_wire
from generators.v2.model import ProtocolModel, build_protocol_model
from generators.v2.types import ArrayType, EnumType, StructType, normalize_type_name

HPD_MAGIC_V1 = b"HPD\x01"
HPD_MAGIC_V2 = b"HPD\x02"
HPD_MAGIC_V3 = b"HPD\x03"
HPD_MAGICS = {HPD_MAGIC_V1, HPD_MAGIC_V2, HPD_MAGIC_V3}
HPD_MAGIC = HPD_MAGIC_V1  # backward-compatible alias

HPD_CONTAINER_VERSION = 2
HPD_FORMAT_VERSION = HPD_CONTAINER_VERSION  # reported by firmware info command

HPD_INFO_CODE = hpd_wire.INFO_CODE
HPD_CHUNK_CODE = hpd_wire.CHUNK_CODE
RESERVED_DESCRIPTOR_CODES = frozenset({HPD_INFO_CODE, HPD_CHUNK_CODE})

HPD_FLAG_DESCRIPTIONS = 1 << 0
HPD_FLAG_ZLIB = 1 << 1

TYPE_KIND_STRUCT = 1
TYPE_KIND_ARRAY = 2
TYPE_KIND_ENUM = 3

TYPE_REF_PRIMITIVE = 0x8000
NO_STRING = 0xFFFF

PRIMITIVE_IDS: dict[str, int] = {
    "uint8_t": 0,
    "uint16_t": 1,
    "uint32_t": 2,
    "uint64_t": 3,
    "int8_t": 4,
    "int16_t": 5,
    "int32_t": 6,
    "bool": 7,
    "float": 8,
}
ID_TO_PRIMITIVE = {value: name for name, value in PRIMITIVE_IDS.items()}


class HpdError(ValueError):
    """Invalid or unsupported HPD blob."""


class _Writer:
    def __init__(self) -> None:
        self._buf = bytearray()

    def bytes(self) -> bytes:
        return bytes(self._buf)

    def write(self, data: bytes) -> None:
        self._buf.extend(data)

    def u8(self, value: int) -> None:
        self.write(struct.pack("<B", value))

    def u16(self, value: int) -> None:
        self.write(struct.pack("<H", value))

    def u32(self, value: int) -> None:
        self.write(struct.pack("<I", value))


class _Reader:
    def __init__(self, data: bytes) -> None:
        self._data = memoryview(data)
        self._pos = 0

    @property
    def remaining(self) -> int:
        return len(self._data) - self._pos

    def read(self, size: int) -> bytes:
        if self._pos + size > len(self._data):
            raise HpdError("Unexpected end of HPD blob")
        chunk = self._data[self._pos : self._pos + size]
        self._pos += size
        return bytes(chunk)

    def u8(self) -> int:
        return self.read(1)[0]

    def u16(self) -> int:
        return struct.unpack("<H", self.read(2))[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.read(4))[0]


def descriptor_crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def _intern(strings: list[str], value: str) -> int:
    if value not in strings:
        strings.append(value)
    return strings.index(value)


def _type_ref(type_name: str, type_names: list[str]) -> int:
    normalized = normalize_type_name(type_name)
    if normalized in PRIMITIVE_IDS:
        return TYPE_REF_PRIMITIVE | PRIMITIVE_IDS[normalized]
    if normalized not in type_names:
        raise HpdError(f"Unknown type reference '{type_name}'")
    return type_names.index(normalized)


def _type_name(type_ref: int, type_names: list[str]) -> str:
    if type_ref & TYPE_REF_PRIMITIVE:
        primitive_id = type_ref & 0xFF
        if primitive_id not in ID_TO_PRIMITIVE:
            raise HpdError(f"Unknown primitive id {primitive_id}")
        return ID_TO_PRIMITIVE[primitive_id]
    if type_ref >= len(type_names):
        raise HpdError(f"Type index {type_ref} out of range")
    return type_names[type_ref]


def _collect_strings(protocol: dict, include_descriptions: bool) -> list[str]:
    strings: list[str] = []

    module = protocol["module"]
    _intern(strings, str(module["name"]))
    _intern(strings, str(module.get("version", "")))
    _intern(strings, str(protocol["protocol_version"]))

    for type_def in protocol.get("types") or []:
        _intern(strings, type_def["name"])
        kind = type_def.get("kind")
        if kind == "struct":
            for field in type_def.get("fields") or []:
                _intern(strings, field["name"])
                if include_descriptions and field.get("description"):
                    _intern(strings, field["description"])
        elif kind == "enum":
            for entry in type_def.get("values") or []:
                _intern(strings, entry["name"])

    for telem in protocol.get("telemetry") or []:
        _intern(strings, telem["name"])
        if include_descriptions and telem.get("description"):
            _intern(strings, telem["description"])
        for field in telem.get("fields") or []:
            _intern(strings, field["name"])
            if include_descriptions and field.get("description"):
                _intern(strings, field["description"])

    for cmd in protocol.get("commands") or []:
        _intern(strings, cmd["name"])
        if include_descriptions and cmd.get("description"):
            _intern(strings, cmd["description"])
        for section in ("params", "response"):
            for field in cmd.get(section) or []:
                _intern(strings, field["name"])
                if include_descriptions and field.get("description"):
                    _intern(strings, field["description"])

    return strings


def protocol_dict_from_model(model: ProtocolModel, *, include_descriptions: bool = True) -> dict:
    """Build a YAML-compatible protocol dict from a resolved model (regular commands only)."""
    types: list[dict] = []
    for typ in model.registry.named_types():
        if isinstance(typ, StructType):
            fields = []
            for fld in typ.fields:
                type_name = fld.type.type_name or fld.type.c_type_name()
                entry: dict = {"name": fld.name, "type": type_name}
                if include_descriptions and fld.description:
                    entry["description"] = fld.description
                fields.append(entry)
            types.append({"name": typ.name, "kind": "struct", "fields": fields})
        elif isinstance(typ, ArrayType):
            types.append(
                {
                    "name": typ.name,
                    "kind": "array",
                    "base": typ.base.canonical_name,
                    "len": typ.length,
                }
            )
        elif isinstance(typ, EnumType):
            types.append(
                {
                    "name": typ.name,
                    "kind": "enum",
                    "base": typ.base.canonical_name,
                    "values": [{"name": v.name, "value": v.value} for v in typ.values],
                }
            )

    telemetry: list[dict] = []
    for telem, request in zip(model.telemetry, model.telemetry_requests):
        entry: dict = {"name": telem.name, "code": request.code, "fields": []}
        if include_descriptions and telem.description:
            entry["description"] = telem.description
        for fld in telem.fields:
            type_name = fld.type.type_name or fld.type.c_type_name()
            field_entry: dict = {"name": fld.name, "type": type_name}
            if include_descriptions and fld.description:
                field_entry["description"] = fld.description
            entry["fields"].append(field_entry)
        telemetry.append(entry)

    commands: list[dict] = []
    for cmd in model.regular_commands:
        entry: dict = {"name": cmd.name, "code": cmd.code}
        if include_descriptions and cmd.description:
            entry["description"] = cmd.description
        if cmd.params:
            entry["params"] = []
            for fld in cmd.params:
                type_name = fld.type.type_name or fld.type.c_type_name()
                field_entry: dict = {"name": fld.name, "type": type_name}
                if include_descriptions and fld.description:
                    field_entry["description"] = fld.description
                entry["params"].append(field_entry)
        if cmd.response:
            entry["response"] = []
            for fld in cmd.response:
                type_name = fld.type.type_name or fld.type.c_type_name()
                field_entry = {"name": fld.name, "type": type_name}
                if include_descriptions and fld.description:
                    field_entry["description"] = fld.description
                entry["response"].append(field_entry)
        commands.append(entry)

    return {
        "protocol_version": model.protocol_version,
        "module": {
            "name": model.module_name,
            "version": model.module_version,
        },
        "types": types,
        "telemetry": telemetry,
        "commands": commands,
    }


def _encode_inner_body(protocol: dict, *, include_descriptions: bool, container_version: int) -> bytes:
    """Encode the HPD body (flags through commands), without container magic or CRC."""
    strings = _collect_strings(protocol, include_descriptions)
    type_names = [type_def["name"] for type_def in protocol.get("types") or []]

    flags = HPD_FLAG_DESCRIPTIONS if include_descriptions else 0
    writer = _Writer()
    writer.u16(flags)
    writer.u16(_intern(strings, str(protocol["module"]["name"])))
    writer.u16(_intern(strings, str(protocol["module"].get("version", ""))))
    writer.u16(_intern(strings, str(protocol["protocol_version"])))

    writer.u16(len(strings))
    for value in strings:
        encoded = value.encode("utf-8")
        writer.u16(len(encoded))
        writer.write(encoded)

    types = protocol.get("types") or []
    writer.u16(len(types))
    for type_def in types:
        writer.u16(_intern(strings, type_def["name"]))
        kind = type_def.get("kind")
        if kind == "struct":
            writer.u8(TYPE_KIND_STRUCT)
            writer.u8(0)
            fields = type_def.get("fields") or []
            writer.u16(len(fields))
            for field in fields:
                writer.u16(_intern(strings, field["name"]))
                writer.u16(_type_ref(field["type"], type_names))
                if include_descriptions:
                    desc = field.get("description", "")
                    writer.u16(_intern(strings, desc) if desc else NO_STRING)
        elif kind == "array":
            base = normalize_type_name(type_def["base"])
            if base not in PRIMITIVE_IDS:
                raise HpdError(f"Array base must be primitive, got '{type_def['base']}'")
            writer.u8(TYPE_KIND_ARRAY)
            writer.u8(PRIMITIVE_IDS[base])
            writer.u16(int(type_def["len"]))
        elif kind == "enum":
            base = normalize_type_name(type_def["base"])
            if base not in PRIMITIVE_IDS:
                raise HpdError(f"Enum base must be primitive, got '{type_def['base']}'")
            values = type_def.get("values") or []
            writer.u8(TYPE_KIND_ENUM)
            writer.u8(PRIMITIVE_IDS[base])
            writer.u16(len(values))
            for entry in values:
                writer.u16(_intern(strings, entry["name"]))
                writer.u32(int(entry["value"]))
        else:
            raise HpdError(f"Unsupported type kind '{kind}'")

    telemetry = protocol.get("telemetry") or []
    writer.u16(len(telemetry))
    for telem in telemetry:
        writer.u16(_intern(strings, telem["name"]))
        if container_version == 3:
            writer.u8(telem["code"])
        if include_descriptions:
            desc = telem.get("description", "")
            writer.u16(_intern(strings, desc) if desc else NO_STRING)
        fields = telem.get("fields") or []
        writer.u16(len(fields))
        for field in fields:
            writer.u16(_intern(strings, field["name"]))
            writer.u16(_type_ref(field["type"], type_names))
            if include_descriptions:
                desc = field.get("description", "")
                writer.u16(_intern(strings, desc) if desc else NO_STRING)

    commands = protocol.get("commands") or []
    writer.u16(len(commands))
    for cmd in commands:
        writer.u16(_intern(strings, cmd["name"]))
        if include_descriptions:
            desc = cmd.get("description", "")
            writer.u16(_intern(strings, desc) if desc else NO_STRING)
        if "code" not in cmd:
            raise HpdError(f"Command '{cmd['name']}' must have explicit 'code' in HPD encoding")
        writer.u8(int(cmd["code"]))
        writer.u8(0)

        params = cmd.get("params") or []
        writer.u16(len(params))
        for field in params:
            writer.u16(_intern(strings, field["name"]))
            writer.u16(_type_ref(field["type"], type_names))
            if include_descriptions:
                desc = field.get("description", "")
                writer.u16(_intern(strings, desc) if desc else NO_STRING)

        response = cmd.get("response") or []
        writer.u16(len(response))
        for field in response:
            writer.u16(_intern(strings, field["name"]))
            writer.u16(_type_ref(field["type"], type_names))
            if include_descriptions:
                desc = field.get("description", "")
                writer.u16(_intern(strings, desc) if desc else NO_STRING)

    return writer.bytes()


def _wrap_container(
    inner: bytes,
    *,
    container_version: int,
    compress: bool,
) -> bytes:
    if container_version not in (1, 2, 3):
        raise ValueError(f"Unsupported HPD container version {container_version}")
    if container_version == 1 and compress:
        raise ValueError("HPD v1 does not support compression")

    magic = b"HPD" + bytes([container_version])
    writer = _Writer()
    writer.write(magic)

    if compress:
        inner_flags = struct.unpack("<H", inner[:2])[0]
        compressed = zlib.compress(inner, level=9)
        writer.u16(inner_flags | HPD_FLAG_ZLIB)
        writer.u32(len(inner))
        writer.write(compressed)
    else:
        writer.write(inner)

    payload = writer.bytes()
    writer.u32(descriptor_crc32(payload))
    return writer.bytes()


def _unwrap_container(payload: bytes) -> bytes:
    """Return inner body bytes from an HPD payload (magic through body, without CRC)."""
    if len(payload) < 6:
        raise HpdError("HPD payload too short")

    reader = _Reader(payload)
    magic = reader.read(4)
    if magic not in HPD_MAGICS:
        raise HpdError(f"Invalid HPD magic: {magic!r}")

    flags = reader.u16()
    if flags & HPD_FLAG_ZLIB:
        if magic == HPD_MAGIC_V1:
            raise HpdError("HPD v1 does not support compression")
        uncompressed_size = reader.u32()
        compressed = reader.read(reader.remaining)
        try:
            inner = zlib.decompress(compressed)
        except zlib.error as exc:
            raise HpdError(f"HPD zlib decompression failed: {exc}") from exc
        if len(inner) != uncompressed_size:
            raise HpdError(
                f"HPD uncompressed size mismatch: expected {uncompressed_size}, got {len(inner)}"
            )
        return inner

    if magic == HPD_MAGIC_V1:
        return payload[4:]
    return payload[4:]  # v2 uncompressed: flags + body after magic


def _encode_protocol_dict(
    protocol: dict,
    *,
    include_descriptions: bool,
    container_version: int | None = None,
    compress: bool = False,
) -> bytes:
    """Encode a normalized protocol dict (commands must include explicit codes)."""
    sparse_codes = any(t["code"] != i for i, t in enumerate(protocol["telemetry"]))
    if container_version is None:
        container_version = 3 if sparse_codes else 2
    if sparse_codes and container_version < 3:
        raise HpdError("Non-positional telemetry codes require HPD v3")
    inner = _encode_inner_body(
        protocol, include_descriptions=include_descriptions, container_version=container_version
    )
    return _wrap_container(inner, container_version=container_version, compress=compress)


def encode_protocol(
    protocol: dict,
    *,
    include_descriptions: bool = True,
    container_version: int | None = None,
    compress: bool = False,
) -> bytes:
    """Encode a protocol dict into an HPD blob."""
    model = build_protocol_model(protocol)
    normalized = protocol_dict_from_model(model, include_descriptions=include_descriptions)
    return _encode_protocol_dict(
        normalized,
        include_descriptions=include_descriptions,
        container_version=container_version,
        compress=compress,
    )


def encode_protocol_model(
    model: ProtocolModel,
    *,
    include_descriptions: bool = True,
    container_version: int | None = None,
    compress: bool = True,
) -> bytes:
    """Encode a resolved protocol model."""
    protocol = protocol_dict_from_model(model, include_descriptions=include_descriptions)
    return _encode_protocol_dict(
        protocol,
        include_descriptions=include_descriptions,
        container_version=container_version,
        compress=compress,
    )


def _read_string_pool(reader: _Reader) -> list[str]:
    count = reader.u16()
    strings: list[str] = []
    for _ in range(count):
        length = reader.u16()
        strings.append(reader.read(length).decode("utf-8"))
    return strings


def _read_field(reader: _Reader, strings: list[str], type_names: list[str], include_descriptions: bool) -> dict:
    name = strings[reader.u16()]
    type_name = _type_name(reader.u16(), type_names)
    field: dict = {"name": name, "type": type_name}
    if include_descriptions:
        desc_idx = reader.u16()
        if desc_idx != NO_STRING:
            field["description"] = strings[desc_idx]
    return field


def decode_protocol(data: bytes) -> dict:
    """Decode an HPD blob into a protocol dict compatible with build_protocol_model()."""
    if len(data) < 10:
        raise HpdError("HPD blob too short")

    expected_crc = struct.unpack("<I", data[-4:])[0]
    payload = data[:-4]
    if descriptor_crc32(payload) != expected_crc:
        raise HpdError("HPD CRC mismatch")

    inner = _unwrap_container(payload)
    reader = _Reader(inner)

    flags = reader.u16()
    include_descriptions = bool(flags & HPD_FLAG_DESCRIPTIONS)
    module_name = reader.u16()
    module_version = reader.u16()
    protocol_version = reader.u16()

    strings = _read_string_pool(reader)

    type_count = reader.u16()
    types: list[dict] = []
    type_names: list[str] = []
    for _ in range(type_count):
        name = strings[reader.u16()]
        type_names.append(name)
        kind = reader.u8()
        if kind == TYPE_KIND_STRUCT:
            reader.u8()  # padding
            field_count = reader.u16()
            fields = [
                _read_field(reader, strings, type_names, include_descriptions)
                for _ in range(field_count)
            ]
            types.append({"name": name, "kind": "struct", "fields": fields})
        elif kind == TYPE_KIND_ARRAY:
            base_id = reader.u8()
            length = reader.u16()
            if base_id not in ID_TO_PRIMITIVE:
                raise HpdError(f"Unknown primitive id {base_id}")
            types.append(
                {
                    "name": name,
                    "kind": "array",
                    "base": ID_TO_PRIMITIVE[base_id],
                    "len": length,
                }
            )
        elif kind == TYPE_KIND_ENUM:
            base_id = reader.u8()
            count = reader.u16()
            if base_id not in ID_TO_PRIMITIVE:
                raise HpdError(f"Unknown primitive id {base_id}")
            values = []
            for _ in range(count):
                value_name = strings[reader.u16()]
                value = reader.u32()
                values.append({"name": value_name, "value": value})
            types.append(
                {
                    "name": name,
                    "kind": "enum",
                    "base": ID_TO_PRIMITIVE[base_id],
                    "values": values,
                }
            )
        else:
            raise HpdError(f"Unsupported type kind {kind}")

    telemetry_count = reader.u16()
    telemetry: list[dict] = []
    for index in range(telemetry_count):
        name = strings[reader.u16()]
        code = reader.u8() if data[:4] == HPD_MAGIC_V3 else index
        entry: dict = {"name": name, "code": code, "fields": []}
        if include_descriptions:
            desc_idx = reader.u16()
            if desc_idx != NO_STRING:
                entry["description"] = strings[desc_idx]
        field_count = reader.u16()
        entry["fields"] = [
            _read_field(reader, strings, type_names, include_descriptions)
            for _ in range(field_count)
        ]
        telemetry.append(entry)

    command_count = reader.u16()
    commands: list[dict] = []
    for _ in range(command_count):
        name = strings[reader.u16()]
        entry: dict = {"name": name}
        if include_descriptions:
            desc_idx = reader.u16()
            if desc_idx != NO_STRING:
                entry["description"] = strings[desc_idx]
        entry["code"] = reader.u8()
        reader.u8()  # padding

        param_count = reader.u16()
        if param_count:
            entry["params"] = [
                _read_field(reader, strings, type_names, include_descriptions)
                for _ in range(param_count)
            ]

        response_count = reader.u16()
        if response_count:
            entry["response"] = [
                _read_field(reader, strings, type_names, include_descriptions)
                for _ in range(response_count)
            ]
        commands.append(entry)

    if reader.remaining != 0:
        raise HpdError(f"Trailing bytes in HPD blob: {reader.remaining}")

    return {
        "protocol_version": strings[protocol_version],
        "module": {
            "name": strings[module_name],
            "version": strings[module_version],
        },
        "types": types,
        "telemetry": telemetry,
        "commands": commands,
    }


def encode_protocol_yaml_dict(
    protocol: dict,
    *,
    include_descriptions: bool = True,
    container_version: int | None = None,
    compress: bool = False,
) -> bytes:
    """Encode raw YAML dict, auto-assigning command codes the same way as build_protocol_model()."""
    return encode_protocol(
        protocol,
        include_descriptions=include_descriptions,
        container_version=container_version,
        compress=compress,
    )


def describe_container(blob: bytes) -> dict[str, int | bool]:
    """Return container metadata for logging."""
    magic = blob[:4]
    info: dict[str, int | bool] = {
        "total_size": len(blob),
        "container_version": magic[3] if magic in HPD_MAGICS else 0,
        "compressed": False,
        "uncompressed_size": len(blob) - 4,
    }
    if magic in (HPD_MAGIC_V2, HPD_MAGIC_V3) and len(blob) >= 10:
        flags = struct.unpack_from("<H", blob, 4)[0]
        if flags & HPD_FLAG_ZLIB:
            info["compressed"] = True
            info["uncompressed_size"] = struct.unpack_from("<I", blob, 6)[0]
    elif magic == HPD_MAGIC_V1:
        info["uncompressed_size"] = len(blob) - 4
    return info


def render_descriptor_header(
    blob: bytes,
    *,
    module_name: str,
    symbol_name: str = "kProtocolDescriptor",
    length_symbol: str = "kProtocolDescriptorSize",
) -> str:
    """Render a C/C++ header with the descriptor stored in flash."""
    payload = blob[:-4]
    lines = [
        "/**",
        " * Heimdall Protocol Descriptor (HPD) embedded in flash.",
        " * Auto-generated — do not edit.",
        " */",
        "#pragma once",
        "",
        "#include <stddef.h>",
        "#include <stdint.h>",
        "",
        f"namespace hm::{module_name}::descriptor {{",
        "",
        f"static const uint8_t {symbol_name}[] = {{",
    ]
    row: list[str] = []
    for index, byte in enumerate(blob):
        row.append(f"0x{byte:02x}")
        if len(row) == 12 or index + 1 == len(blob):
            lines.append("    " + ", ".join(row) + ("," if index + 1 < len(blob) else ""))
            row = []
    lines.append("};")
    lines.append(f"static const size_t {length_symbol} = sizeof({symbol_name});")
    lines.append(f"static const uint32_t kProtocolDescriptorCrc32 = 0x{descriptor_crc32(payload):08x}u;")
    lines.append("")
    lines.append(f"static constexpr uint8_t kInfoCode = 0x{HPD_INFO_CODE:02X};")
    lines.append(f"static constexpr uint8_t kChunkCode = 0x{HPD_CHUNK_CODE:02X};")
    lines.append(f"static constexpr uint8_t kFormatVersion = {blob[3]};")
    lines.append("")
    lines.append("size_t process_info(uint8_t* out, size_t out_len);")
    lines.append("size_t process_chunk(uint32_t offset, uint8_t max_len, uint8_t* out, size_t out_len);")
    lines.append("")
    lines.append("} // namespace hm::" + module_name + "::descriptor")
    lines.append("")
    return "\n".join(lines)
