"""Build a resolved protocol model from YAML for v2 generators."""

from __future__ import annotations

from dataclasses import dataclass, field

from generators.v2 import hpd_wire

from generators.v2.types import ResolvedField, TypeRegistry

_RESERVED_DESCRIPTOR_CODES = frozenset({hpd_wire.INFO_CODE, hpd_wire.CHUNK_CODE})


@dataclass
class ResolvedCommand:
    name: str
    code: int
    description: str
    params: list[ResolvedField] = field(default_factory=list)
    response: list[ResolvedField] = field(default_factory=list)
    is_telemetry_get: bool = False
    telemetry_name: str | None = None

    @property
    def response_type_name(self) -> str | None:
        if self.is_telemetry_get and self.telemetry_name:
            return self.telemetry_name
        return None

    @property
    def params_wire_size(self) -> int:
        return sum(fld.type.size() for fld in self.params)

    @property
    def response_wire_size(self) -> int:
        return sum(fld.type.size() for fld in self.response)

    @property
    def flat_name(self) -> str:
        """C/Python identifier when telemetry request shares name with telemetry."""
        if self.is_telemetry_get:
            return f"Get{self.name}"
        return self.name

    @property
    def uses_ok_response(self) -> bool:
        return not self.is_telemetry_get and not self.response


@dataclass
class ResolvedTelemetry:
    name: str
    description: str
    fields: list[ResolvedField] = field(default_factory=list)

    @property
    def wire_size(self) -> int:
        return sum(fld.type.size() for fld in self.fields)

    @property
    def get_command_name(self) -> str:
        return self.name


@dataclass
class ProtocolModel:
    module_name: str
    module_version: str
    protocol_version: str
    registry: TypeRegistry
    commands: list[ResolvedCommand] = field(default_factory=list)
    telemetry: list[ResolvedTelemetry] = field(default_factory=list)

    @property
    def telemetry_requests(self) -> list[ResolvedCommand]:
        return [cmd for cmd in self.commands if cmd.is_telemetry_get]

    @property
    def regular_commands(self) -> list[ResolvedCommand]:
        return [cmd for cmd in self.commands if not cmd.is_telemetry_get]

    @property
    def max_params_size(self) -> int:
        sizes = [cmd.params_wire_size for cmd in self.commands]
        return max(sizes) if sizes else 0

    @property
    def max_response_size(self) -> int:
        sizes = [1]  # Error payload
        for cmd in self.regular_commands:
            sizes.append(0 if cmd.uses_ok_response else cmd.response_wire_size)
        for telem in self.telemetry:
            sizes.append(telem.wire_size)
        return max(sizes)

    @property
    def max_request_frame_size(self) -> int:
        """code + params"""
        return max(1 + self.max_params_size, hpd_wire.CHUNK_REQUEST_SIZE)

    @property
    def max_reply_frame_size(self) -> int:
        """code + status + payload (includes HPD meta-command replies)."""
        # Application replies: [code][status][payload]
        app_reply = 2 + self.max_response_size
        # HPD Info: [code][status][size u32][crc u32][format u8] = 11
        # HPD Chunk needs room for header + at least a few payload bytes.
        # Keep the overall reply size at least large enough for Info;
        # chunk payload is then (max_reply - 7).
        return max(app_reply, hpd_wire.INFO_REPLY_SIZE)

    @property
    def input_buffer_size(self) -> int:
        return max(256, self.max_request_frame_size * 4)


def _resolve_fields(registry: TypeRegistry, fields: list[dict] | None, context: str) -> list[ResolvedField]:
    if not fields:
        return []
    return [registry.resolve_field(field_def, context) for field_def in fields]


def build_protocol_model(protocol: dict, command_code_start: int = 0) -> ProtocolModel:
    if "module" not in protocol:
        raise ValueError("Protocol description must contain 'module'")
    if "protocol_version" not in protocol:
        raise ValueError("Protocol description must contain 'protocol_version'")

    module = protocol["module"]
    registry = TypeRegistry(protocol.get("types"))

    telemetry: list[ResolvedTelemetry] = []
    for entry in protocol.get("telemetry", []):
        if "name" not in entry:
            raise ValueError("Telemetry must contain 'name'")
        name = entry["name"]
        telemetry.append(
            ResolvedTelemetry(
                name=name,
                description=entry.get("description", ""),
                fields=_resolve_fields(registry, entry.get("fields"), f"telemetry.{name}"),
            )
        )

    commands: list[ResolvedCommand] = []
    next_auto_code = command_code_start
    used_request_names: set[str] = set()
    used_command_names: set[str] = set()

    entries = [*protocol.get("telemetry", []), *protocol.get("commands", [])]
    pinned = {int(entry["code"]) for entry in entries if "code" in entry}

    def allocate_code(entry: dict) -> int:
        nonlocal next_auto_code
        if "code" in entry:
            code = int(entry["code"])
        else:
            while next_auto_code in pinned:
                next_auto_code += 1
            code = next_auto_code
        next_auto_code = max(next_auto_code, code + 1)
        return code

    for telem, entry in zip(telemetry, protocol.get("telemetry", [])):
        if telem.name in used_request_names:
            raise ValueError(f"Duplicate telemetry name '{telem.name}'")
        description = telem.description or f"Запрос телеметрии {telem.name}"
        if telem.description and not telem.description.lower().startswith("запрос"):
            description = f"Запрос телеметрии: {telem.description}"
        commands.append(
            ResolvedCommand(
                name=telem.name,
                code=allocate_code(entry),
                description=description,
                params=[],
                response=list(telem.fields),
                is_telemetry_get=True,
                telemetry_name=telem.name,
            )
        )
        used_request_names.add(telem.name)

    for entry in protocol.get("commands", []):
        if "name" not in entry:
            raise ValueError("Command must contain 'name'")
        name = entry["name"]
        if name in used_command_names:
            raise ValueError(f"Duplicate command name '{name}'")
        commands.append(
            ResolvedCommand(
                name=name,
                code=allocate_code(entry),
                description=entry.get("description", ""),
                params=_resolve_fields(registry, entry.get("params"), f"command.{name}.params"),
                response=_resolve_fields(registry, entry.get("response"), f"command.{name}.response"),
            )
        )
        used_command_names.add(name)

    model = ProtocolModel(
        module_name=module["name"],
        module_version=str(module.get("version", "")),
        protocol_version=str(protocol["protocol_version"]),
        registry=registry,
        commands=commands,
        telemetry=telemetry,
    )
    _validate_protocol_model(model)
    return model


def _validate_protocol_model(model: ProtocolModel) -> None:
    codes: dict[int, str] = {}
    flat_names: dict[str, str] = {}
    telemetry_names = {telem.name for telem in model.telemetry}

    for cmd in model.commands:
        if cmd.code < 0 or cmd.code > 255:
            raise ValueError(f"Command '{cmd.name}' code {cmd.code} is out of range [0, 255]")

        if cmd.code in _RESERVED_DESCRIPTOR_CODES:
            raise ValueError(
                f"Command '{cmd.name}' uses reserved descriptor code {cmd.code} "
                f"(0x{cmd.code:02X} is reserved for HPD meta-commands)"
            )

        if cmd.code in codes:
            raise ValueError(
                f"Duplicate command code {cmd.code}: '{cmd.name}' and '{codes[cmd.code]}'"
            )
        codes[cmd.code] = cmd.name

        flat = cmd.flat_name
        if flat in flat_names:
            raise ValueError(
                f"Duplicate identifier '{flat}': '{cmd.name}' and '{flat_names[flat]}'"
            )
        flat_names[flat] = cmd.name

        if not cmd.is_telemetry_get and cmd.name in telemetry_names:
            raise ValueError(
                f"Command '{cmd.name}' conflicts with telemetry name '{cmd.name}'"
            )

    if model.max_request_frame_size > 255:
        raise ValueError(
            f"Max request frame size {model.max_request_frame_size} exceeds uint8_t limit (255)"
        )
    if model.max_reply_frame_size > 255:
        raise ValueError(
            f"Max reply frame size {model.max_reply_frame_size} exceeds uint8_t limit (255)"
        )
