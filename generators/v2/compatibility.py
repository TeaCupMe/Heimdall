"""Compare the requests and replies understood by an existing client."""

from generators.v2.model import ProtocolModel
from generators.v2.types import ArrayType, EnumType, PrimitiveType, StructType, Type


def _layout(typ: Type) -> tuple:
    if isinstance(typ, PrimitiveType):
        return ("primitive", typ.canonical_name)
    if isinstance(typ, ArrayType):
        return ("array", typ.length, _layout(typ.base))
    if isinstance(typ, EnumType):
        values = sorted((item.name, item.value) for item in typ.values)
        return ("enum", _layout(typ.base), values)
    if isinstance(typ, StructType):
        return ("struct", _fields(typ.fields))
    raise TypeError(f"Unknown protocol type: {typ!r}")


def _fields(fields) -> tuple:
    return tuple((field.name, _layout(field.type)) for field in fields)


def check_compatibility(previous: ProtocolModel, current: ProtocolModel) -> None:
    by_code = {cmd.code: cmd for cmd in current.commands}
    errors = []
    if previous.module_name != current.module_name:
        errors.append(f"Module changed from {previous.module_name} to {current.module_name}")
    for old in previous.commands:
        new = by_code.get(old.code)
        label = f"0x{old.code:02X} ({old.flat_name})"
        if new is None:
            errors.append(f"{label}: code removed")
        elif (new.name, new.is_telemetry_get) != (old.name, old.is_telemetry_get):
            errors.append(f"{label}: code reassigned to {new.flat_name}")
        else:
            for section in ("params", "response"):
                if _fields(getattr(old, section)) != _fields(getattr(new, section)):
                    errors.append(f"{label}: {section} layout changed")
    if errors:
        raise ValueError("\n".join(errors))
