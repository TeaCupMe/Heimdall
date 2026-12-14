"""Type model and registry for protocol v2 code generation."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Iterable


TYPE_ALIASES = {
    "uint8": "uint8_t",
    "uint16": "uint16_t",
    "uint32": "uint32_t",
    "uint64": "uint64_t",
    "int8": "int8_t",
    "int16": "int16_t",
    "int32": "int32_t",
    "float32": "float",
    "float": "float",
    "bool": "bool",
}

PRIMITIVE_DEFS = {
    "uint8_t": {"size": 1, "c": "uint8_t", "py": "int", "pack": "B", "pack_fn": "pack_uint8", "unpack_fn": "unpack_uint8"},
    "uint16_t": {"size": 2, "c": "uint16_t", "py": "int", "pack": "H", "pack_fn": "pack_uint16", "unpack_fn": "unpack_uint16"},
    "uint32_t": {"size": 4, "c": "uint32_t", "py": "int", "pack": "I", "pack_fn": "pack_uint32", "unpack_fn": "unpack_uint32"},
    "uint64_t": {"size": 8, "c": "uint64_t", "py": "int", "pack": "Q", "pack_fn": "pack_uint64", "unpack_fn": "unpack_uint64"},
    "int8_t": {"size": 1, "c": "int8_t", "py": "int", "pack": "b", "pack_fn": "pack_int8", "unpack_fn": "unpack_int8"},
    "int16_t": {"size": 2, "c": "int16_t", "py": "int", "pack": "h", "pack_fn": "pack_int16", "unpack_fn": "unpack_int16"},
    "int32_t": {"size": 4, "c": "int32_t", "py": "int", "pack": "i", "pack_fn": "pack_int32", "unpack_fn": "unpack_int32"},
    "bool": {"size": 1, "c": "bool", "py": "bool", "pack": "?", "pack_fn": "pack_bool", "unpack_fn": "unpack_bool"},
    "float": {"size": 4, "c": "float", "py": "float", "pack": "f", "pack_fn": "pack_float", "unpack_fn": "unpack_float"},
}

INLINE_ARRAY_RE = re.compile(r"^(?P<base>[A-Za-z_][A-Za-z0-9_]*)\[(?P<length>\d+)\]$")

# Underlying wire types allowed for kind: enum
ENUM_BASES = frozenset({"uint8_t", "uint16_t", "uint32_t"})


def normalize_type_name(type_name: str) -> str:
    type_name = type_name.strip()
    return TYPE_ALIASES.get(type_name, type_name)


def parse_inline_array(type_name: str) -> tuple[str, int] | None:
    match = INLINE_ARRAY_RE.match(type_name.strip())
    if not match:
        return None
    return normalize_type_name(match.group("base")), int(match.group("length"))


@dataclass
class ResolvedField:
    name: str
    type: "Type"
    description: str = ""


class Type(ABC):
    @abstractmethod
    def size(self) -> int:
        """Fixed wire size in bytes."""

    @property
    @abstractmethod
    def type_name(self) -> str | None:
        ...

    @abstractmethod
    def is_named(self) -> bool:
        ...

    @abstractmethod
    def c_type_name(self) -> str:
        ...

    @abstractmethod
    def c_member_decl(self, field_name: str) -> str:
        ...

    @abstractmethod
    def c_serialize(self, access: str, buf_ptr: str) -> list[str]:
        ...

    @abstractmethod
    def c_deserialize(self, buf_ptr: str, access: str) -> list[str]:
        ...

    def cpp_member_decl(self, field_name: str) -> str:
        return self.c_member_decl(field_name)

    def cpp_qualified_member_decl(self, field_name: str) -> str:
        return self.cpp_member_decl(field_name)

    def cpp_serialize(self, access: str, buf_ptr: str, qualified: bool = False) -> list[str]:
        return self.c_serialize(access, buf_ptr)

    def cpp_deserialize(self, buf_ptr: str, access: str, qualified: bool = False) -> list[str]:
        return self.c_deserialize(buf_ptr, access)

    @abstractmethod
    def py_annotation(self) -> str:
        ...

    @abstractmethod
    def py_serialize(self, access: str) -> str:
        ...

    @abstractmethod
    def py_deserialize(self, data_expr: str, offset_expr: str, var_name: str) -> list[str]:
        ...

    def needs_type_definition(self) -> bool:
        return self.is_named()


@dataclass
class PrimitiveType(Type):
    canonical_name: str = field(repr=False)

    @property
    def type_name(self) -> str | None:
        return None

    def size(self) -> int:
        return PRIMITIVE_DEFS[self.canonical_name]["size"]

    def is_named(self) -> bool:
        return False

    def c_type_name(self) -> str:
        return PRIMITIVE_DEFS[self.canonical_name]["c"]

    def c_member_decl(self, field_name: str) -> str:
        return f"{self.c_type_name()} {field_name};"

    def c_serialize(self, access: str, buf_ptr: str) -> list[str]:
        fn = PRIMITIVE_DEFS[self.canonical_name]["pack_fn"]
        return [
            f"{fn}({access}, {buf_ptr});",
            f"{buf_ptr} += {self.size()};",
        ]

    def c_deserialize(self, buf_ptr: str, access: str) -> list[str]:
        fn = PRIMITIVE_DEFS[self.canonical_name]["unpack_fn"]
        return [
            f"{access} = {fn}({buf_ptr});",
            f"{buf_ptr} += {self.size()};",
        ]

    def py_annotation(self) -> str:
        return PRIMITIVE_DEFS[self.canonical_name]["py"]

    def py_serialize(self, access: str) -> str:
        pack = PRIMITIVE_DEFS[self.canonical_name]["pack"]
        return f"struct.pack('<{pack}', {access})"

    def py_deserialize(self, data_expr: str, offset_expr: str, var_name: str) -> list[str]:
        pack = PRIMITIVE_DEFS[self.canonical_name]["pack"]
        size = self.size()
        return [
            f"{var_name} = struct.unpack('<{pack}', {data_expr}[{offset_expr}:{offset_expr} + {size}])[0]",
            f"{offset_expr} += {size}",
        ]


@dataclass(frozen=True)
class EnumValue:
    name: str
    value: int


@dataclass
class EnumType(Type):
    """Named enum over an unsigned primitive (wire size = base size)."""

    name: str
    base: PrimitiveType
    values: list[EnumValue] = field(default_factory=list)

    @property
    def type_name(self) -> str:
        return self.name

    def size(self) -> int:
        return self.base.size()

    def is_named(self) -> bool:
        return True

    def c_type_name(self) -> str:
        return self.name

    def c_member_decl(self, field_name: str) -> str:
        return f"{self.name} {field_name};"

    def cpp_member_decl(self, field_name: str) -> str:
        return f"{self.name} {field_name};"

    def cpp_qualified_member_decl(self, field_name: str) -> str:
        return f"types::{self.name} {field_name};"

    def pack_fn(self) -> str:
        return PRIMITIVE_DEFS[self.base.canonical_name]["pack_fn"]

    def unpack_fn(self) -> str:
        return PRIMITIVE_DEFS[self.base.canonical_name]["unpack_fn"]

    def underlying_c_type(self) -> str:
        return self.base.c_type_name()

    def c_typedef_block(self) -> str:
        lines = ["typedef enum {"]
        for entry in self.values:
            lines.append(f"    {self.name}_{entry.name} = {entry.value},")
        lines.append(f"}} {self.name};")
        return "\n".join(lines)

    def cpp_enum_block(self) -> str:
        lines = [f"enum class {self.name} : {self.underlying_c_type()} {{"]
        for entry in self.values:
            lines.append(f"    {entry.name} = {entry.value},")
        lines.append("};")
        return "\n".join(lines)

    def c_serialize(self, access: str, buf_ptr: str) -> list[str]:
        return [
            f"{buf_ptr} += serialize_{self.name}(&{access}, {buf_ptr});",
        ]

    def c_deserialize(self, buf_ptr: str, access: str) -> list[str]:
        return [
            f"deserialize_{self.name}({buf_ptr}, &{access});",
            f"{buf_ptr} += {self.size()};",
        ]

    def cpp_serialize(self, access: str, buf_ptr: str, qualified: bool = False) -> list[str]:
        underlying = self.underlying_c_type()
        return [
            f"{self.pack_fn()}(static_cast<{underlying}>({access}), {buf_ptr});",
            f"{buf_ptr} += {self.size()};",
        ]

    def cpp_deserialize(self, buf_ptr: str, access: str, qualified: bool = False) -> list[str]:
        type_name = f"types::{self.name}" if qualified else self.name
        return [
            f"{access} = static_cast<{type_name}>({self.unpack_fn()}({buf_ptr}));",
            f"{buf_ptr} += {self.size()};",
        ]

    def py_annotation(self) -> str:
        return self.name

    def py_serialize(self, access: str) -> str:
        pack = PRIMITIVE_DEFS[self.base.canonical_name]["pack"]
        return f"struct.pack('<{pack}', int({access}))"

    def py_deserialize(self, data_expr: str, offset_expr: str, var_name: str) -> list[str]:
        pack = PRIMITIVE_DEFS[self.base.canonical_name]["pack"]
        size = self.size()
        return [
            f"{var_name} = {self.name}(struct.unpack('<{pack}', {data_expr}[{offset_expr}:{offset_expr} + {size}])[0])",
            f"{offset_expr} += {size}",
        ]

    def value_by_name(self, name: str) -> int:
        for entry in self.values:
            if entry.name == name:
                return entry.value
        raise KeyError(name)

    def name_by_value(self, value: int) -> str | None:
        for entry in self.values:
            if entry.value == value:
                return entry.name
        return None


@dataclass
class StructType(Type):
    name: str
    fields: list[ResolvedField] = field(default_factory=list)

    @property
    def type_name(self) -> str:
        return self.name

    def size(self) -> int:
        return sum(fld.type.size() for fld in self.fields)

    def is_named(self) -> bool:
        return True

    def c_type_name(self) -> str:
        return self.name

    def c_member_decl(self, field_name: str) -> str:
        return f"{self.c_type_name()} {field_name};"

    def cpp_member_decl(self, field_name: str) -> str:
        return f"{self.c_type_name()} {field_name};"

    def cpp_qualified_member_decl(self, field_name: str) -> str:
        return f"types::{self.name} {field_name};"

    def c_typedef_block(self) -> str:
        lines = [f"typedef struct {{"]
        for fld in self.fields:
            lines.append(f"    {fld.type.c_member_decl(fld.name)}")
        lines.append(f"}} {self.name};")
        return "\n".join(lines)

    def cpp_struct_block(self) -> str:
        lines = [f"struct {self.name} {{"]
        for fld in self.fields:
            lines.append(f"    {fld.type.cpp_member_decl(fld.name)}")
        if self.fields:
            lines.append("")
            lines.append(f"    static constexpr size_t kWireSize = {self.size()};")
        lines.append("    uint8_t serialize(uint8_t* buf) const;")
        lines.append("    void deserialize(const uint8_t* buf);")
        if self.fields:
            lines.append("} __attribute__((packed));")
        else:
            lines.append("};")
        return "\n".join(lines)

    def c_serialize(self, access: str, buf_ptr: str) -> list[str]:
        return [
            f"{buf_ptr} += serialize_{self.name}(&{access}, {buf_ptr});",
        ]

    def c_deserialize(self, buf_ptr: str, access: str) -> list[str]:
        return [
            f"deserialize_{self.name}({buf_ptr}, &{access});",
            f"{buf_ptr} += {self.size()};",
        ]

    def cpp_serialize(self, access: str, buf_ptr: str, qualified: bool = False) -> list[str]:
        return [
            f"{buf_ptr} += {access}.serialize({buf_ptr});",
        ]

    def cpp_deserialize(self, buf_ptr: str, access: str, qualified: bool = False) -> list[str]:
        return [
            f"{access}.deserialize({buf_ptr});",
            f"{buf_ptr} += {self.size()};",
        ]

    def py_annotation(self) -> str:
        return self.name

    def py_serialize(self, access: str) -> str:
        return f"{access}.to_bytes()"

    def py_deserialize(self, data_expr: str, offset_expr: str, var_name: str) -> list[str]:
        return [
            f"{var_name} = {self.name}.from_bytes({data_expr}, {offset_expr})",
            f"{offset_expr} += {self.name}.WIRE_SIZE",
        ]


@dataclass
class ArrayType(Type):
    name: str
    base: Type
    length: int

    @property
    def type_name(self) -> str:
        return self.name

    def size(self) -> int:
        return self.base.size() * self.length

    def is_named(self) -> bool:
        return True

    def c_type_name(self) -> str:
        return self.name

    def c_member_decl(self, field_name: str) -> str:
        if isinstance(self.base, PrimitiveType):
            return f"{self.base.c_type_name()} {field_name}[{self.length}];"
        raise TypeError(f"Array '{self.name}' supports only primitive base types")

    def cpp_member_decl(self, field_name: str) -> str:
        return f"{self.name} {field_name};"

    def cpp_qualified_member_decl(self, field_name: str) -> str:
        return f"types::{self.name} {field_name};"

    def c_typedef_block(self) -> str:
        if not isinstance(self.base, PrimitiveType):
            raise TypeError(f"Array '{self.name}' supports only primitive base types")
        return f"typedef {self.base.c_type_name()} {self.name}[{self.length}];"

    def cpp_struct_block(self) -> str:
        base = self._require_primitive_base()
        return "\n".join([
            f"struct {self.name} {{",
            f"    {base.c_type_name()} data[{self.length}];",
            "",
            f"    static constexpr size_t LENGTH = {self.length};",
            f"    static constexpr size_t kWireSize = {self.size()};",
            "    uint8_t serialize(uint8_t* buf) const;",
            "    void deserialize(const uint8_t* buf);",
            "} __attribute__((packed));",
        ])

    def _require_primitive_base(self) -> PrimitiveType:
        if not isinstance(self.base, PrimitiveType):
            raise TypeError(f"Array '{self.name}' supports only primitive base types")
        return self.base

    def pack_fn(self) -> str:
        return PRIMITIVE_DEFS[self._require_primitive_base().canonical_name]["pack_fn"]

    def unpack_fn(self) -> str:
        return PRIMITIVE_DEFS[self._require_primitive_base().canonical_name]["unpack_fn"]

    def py_struct_format(self) -> str:
        pack = PRIMITIVE_DEFS[self._require_primitive_base().canonical_name]["pack"]
        return f"<{pack * self.length}"

    def cpp_array_serialize_body(self, data_access: str = "data") -> list[str]:
        elem_size = self.base.size()
        return [
            f"for (size_t i = 0; i < LENGTH; ++i) {{",
            f"    {self.pack_fn()}({data_access}[i], ptr);",
            f"    ptr += {elem_size};",
            "}",
        ]

    def cpp_array_deserialize_body(self, data_access: str = "data") -> list[str]:
        elem_size = self.base.size()
        return [
            f"for (size_t i = 0; i < LENGTH; ++i) {{",
            f"    {data_access}[i] = {self.unpack_fn()}(ptr);",
            f"    ptr += {elem_size};",
            "}",
        ]

    def c_array_serialize_body(self, access: str) -> list[str]:
        elem_size = self.base.size()
        return [
            f"for (size_t i = 0; i < {self.length}; ++i) {{",
            f"    {self.pack_fn()}({access}[i], ptr);",
            f"    ptr += {elem_size};",
            "}",
        ]

    def c_array_deserialize_body(self, access: str) -> list[str]:
        elem_size = self.base.size()
        return [
            f"for (size_t i = 0; i < {self.length}; ++i) {{",
            f"    {access}[i] = {self.unpack_fn()}(ptr);",
            f"    ptr += {elem_size};",
            "}",
        ]

    def c_serialize(self, access: str, buf_ptr: str) -> list[str]:
        return [
            f"memcpy({buf_ptr}, {access}, {self.size()});",
            f"{buf_ptr} += {self.size()};",
        ]

    def c_deserialize(self, buf_ptr: str, access: str) -> list[str]:
        return [
            f"memcpy({access}, {buf_ptr}, {self.size()});",
            f"{buf_ptr} += {self.size()};",
        ]

    def cpp_serialize(self, access: str, buf_ptr: str, qualified: bool = False) -> list[str]:
        return [
            f"{buf_ptr} += {access}.serialize({buf_ptr});",
        ]

    def cpp_deserialize(self, buf_ptr: str, access: str, qualified: bool = False) -> list[str]:
        return [
            f"{access}.deserialize({buf_ptr});",
            f"{buf_ptr} += {self.size()};",
        ]

    def py_annotation(self) -> str:
        base = self._require_primitive_base()
        if base.canonical_name == "uint8_t":
            return self.name
        return f"list[{base.py_annotation()}]"

    def py_serialize(self, access: str) -> str:
        return f"{self.name}.pack({access})"

    def py_deserialize(self, data_expr: str, offset_expr: str, var_name: str) -> list[str]:
        return [
            f"{var_name} = {self.name}.unpack({data_expr}, {offset_expr})",
            f"{offset_expr} += {self.size()}",
        ]


class TypeRegistry:
    def __init__(self, type_defs: Iterable[dict] | None = None):
        self._types: dict[str, Type] = {}
        self._primitives = {name: PrimitiveType(name) for name in PRIMITIVE_DEFS}
        if type_defs:
            self._build(list(type_defs))
            self._validate()

    def resolve(self, type_name: str, context: str = "") -> Type:
        normalized = normalize_type_name(type_name)
        inline = parse_inline_array(normalized)
        if inline:
            base_name, length = inline
            base = self.resolve(base_name, context)
            if not isinstance(base, PrimitiveType):
                raise ValueError(f"{context}: inline array base must be primitive, got '{base_name}'")
            return ArrayType(name=f"__inline_{base_name}_{length}", base=base, length=length)

        if normalized in self._primitives:
            return self._primitives[normalized]
        if normalized in self._types:
            return self._types[normalized]
        raise ValueError(f"{context}: unknown type '{type_name}'")

    def resolve_field(self, field_def: dict, context: str) -> ResolvedField:
        if "name" not in field_def or "type" not in field_def:
            raise ValueError(f"{context}: field must contain 'name' and 'type'")
        return ResolvedField(
            name=field_def["name"],
            type=self.resolve(field_def["type"], f"{context}.{field_def['name']}"),
            description=field_def.get("description", ""),
        )

    def named_types(self) -> list[Type]:
        return list(self._types.values())

    def structs_in_order(self) -> list[StructType]:
        structs = [t for t in self._types.values() if isinstance(t, StructType)]
        ordered: list[StructType] = []
        seen: set[str] = set()

        def visit(struct: StructType):
            if struct.name in seen:
                return
            for fld in struct.fields:
                if isinstance(fld.type, StructType):
                    visit(fld.type)
            seen.add(struct.name)
            ordered.append(struct)

        for struct in structs:
            visit(struct)
        return ordered

    def _build(self, type_defs: list[dict]) -> None:
        pending = list(type_defs)
        progress = True
        while pending and progress:
            progress = False
            next_pending = []
            for type_def in pending:
                name = type_def.get("name")
                if not name:
                    raise ValueError("Type definition must contain 'name'")
                if name in self._types:
                    raise ValueError(f"Duplicate type name '{name}'")

                kind = type_def.get("kind")
                try:
                    if kind == "struct":
                        fields = [
                            ResolvedField(
                                name=f["name"],
                                type=self.resolve(f["type"], f"type '{name}'.{f['name']}"),
                                description=f.get("description", ""),
                            )
                            for f in type_def.get("fields", [])
                        ]
                        self._types[name] = StructType(name=name, fields=fields)
                        progress = True
                    elif kind == "array":
                        base_name = normalize_type_name(type_def["base"])
                        length = int(type_def["len"])
                        if length <= 0:
                            raise ValueError(f"Array '{name}' length must be > 0")
                        base = self._resolve_known(base_name)
                        if not isinstance(base, PrimitiveType):
                            raise ValueError(f"Array '{name}' base must be primitive")
                        self._types[name] = ArrayType(name=name, base=base, length=length)
                        progress = True
                    elif kind == "enum":
                        self._types[name] = self._build_enum(name, type_def)
                        progress = True
                    else:
                        raise ValueError(f"Unsupported type kind '{kind}' for '{name}'")
                except ValueError as exc:
                    if "unknown type" in str(exc):
                        next_pending.append(type_def)
                    else:
                        raise
            pending = next_pending

        if pending:
            unresolved = ", ".join(t["name"] for t in pending)
            raise ValueError(f"Failed to resolve types due to unknown references: {unresolved}")

    def _build_enum(self, name: str, type_def: dict) -> EnumType:
        if "base" not in type_def:
            raise ValueError(f"Enum '{name}' must specify 'base'")
        base_name = normalize_type_name(type_def["base"])
        if base_name not in ENUM_BASES:
            raise ValueError(
                f"Enum '{name}' base must be one of {sorted(ENUM_BASES)}, got '{type_def['base']}'"
            )
        base = self._primitives[base_name]
        raw_values = type_def.get("values") or []
        if not raw_values:
            raise ValueError(f"Enum '{name}' must contain at least one value")

        bits = base.size() * 8
        max_value = (1 << bits) - 1
        seen_names: set[str] = set()
        seen_values: set[int] = set()
        values: list[EnumValue] = []
        for entry in raw_values:
            if "name" not in entry or "value" not in entry:
                raise ValueError(f"Enum '{name}' values must contain 'name' and 'value'")
            entry_name = str(entry["name"])
            entry_value = int(entry["value"])
            if entry_name in seen_names:
                raise ValueError(f"Enum '{name}' duplicate value name '{entry_name}'")
            if entry_value in seen_values:
                raise ValueError(f"Enum '{name}' duplicate numeric value {entry_value}")
            if not 0 <= entry_value <= max_value:
                raise ValueError(
                    f"Enum '{name}.{entry_name}' value {entry_value} out of range for {base_name}"
                )
            seen_names.add(entry_name)
            seen_values.add(entry_value)
            values.append(EnumValue(name=entry_name, value=entry_value))
        return EnumType(name=name, base=base, values=values)

    def _resolve_known(self, type_name: str) -> Type:
        normalized = normalize_type_name(type_name)
        if normalized in self._primitives:
            return self._primitives[normalized]
        if normalized in self._types:  # TODO: merge primitives and named types
            return self._types[normalized]
        raise ValueError(f"unknown type '{type_name}'")

    def _validate(self) -> None:
        for typ in self._types.values():
            if isinstance(typ, StructType):
                for fld in typ.fields:
                    if isinstance(fld.type, StructType) and fld.type.name not in self._types:
                        raise ValueError(f"Struct '{typ.name}' references undefined struct '{fld.type.name}'")
                    if isinstance(fld.type, EnumType) and fld.type.name not in self._types:
                        raise ValueError(f"Struct '{typ.name}' references undefined enum '{fld.type.name}'")
