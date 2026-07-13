"""Build a resolved protocol model from YAML for v2 generators."""

from __future__ import annotations

from dataclasses import dataclass, field

from generators.v2.types import ResolvedField, TypeRegistry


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
        """Named response type for telemetry getters (Telemetry{Name})."""
        if self.is_telemetry_get and self.telemetry_name:
            return f"Telemetry{self.telemetry_name}"
        return None

    @property
    def params_wire_size(self) -> int:
        return sum(fld.type.size() for fld in self.params)

    @property
    def response_wire_size(self) -> int:
        return sum(fld.type.size() for fld in self.response)


@dataclass
class ResolvedTelemetry:
    name: str
    description: str
    fields: list[ResolvedField] = field(default_factory=list)
    get_command_name: str = ""

    @property
    def wire_size(self) -> int:
        return sum(fld.type.size() for fld in self.fields)


@dataclass
class ProtocolModel:
    module_name: str
    module_version: str
    protocol_version: str
    registry: TypeRegistry
    commands: list[ResolvedCommand] = field(default_factory=list)
    telemetry: list[ResolvedTelemetry] = field(default_factory=list)


def _resolve_fields(registry: TypeRegistry, fields: list[dict] | None, context: str) -> list[ResolvedField]:
    if not fields:
        return []
    return [registry.resolve_field(field_def, context) for field_def in fields]


def _telemetry_get_command_name(telemetry_name: str) -> str:
    return f"Get{telemetry_name}"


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
                get_command_name=_telemetry_get_command_name(name),
            )
        )

    commands: list[ResolvedCommand] = []
    next_auto_code = command_code_start
    used_names: set[str] = set()

    for telem in telemetry:
        cmd_name = telem.get_command_name
        if cmd_name in used_names:
            raise ValueError(f"Duplicate command name '{cmd_name}' from telemetry '{telem.name}'")
        description = telem.description or f"Запрос телеметрии {telem.name}"
        if telem.description and not telem.description.lower().startswith("запрос"):
            description = f"Запрос телеметрии: {telem.description}"
        commands.append(
            ResolvedCommand(
                name=cmd_name,
                code=next_auto_code,
                description=description,
                params=[],
                response=list(telem.fields),
                is_telemetry_get=True,
                telemetry_name=telem.name,
            )
        )
        used_names.add(cmd_name)
        next_auto_code += 1

    for entry in protocol.get("commands", []):
        if "name" not in entry:
            raise ValueError("Command must contain 'name'")
        name = entry["name"]
        if name in used_names:
            raise ValueError(
                f"Command '{name}' conflicts with auto-generated telemetry get command. "
                f"Rename the command or the telemetry entry."
            )
        code = entry.get("code", next_auto_code)
        next_auto_code = max(next_auto_code, int(code) + 1)
        commands.append(
            ResolvedCommand(
                name=name,
                code=int(code),
                description=entry.get("description", ""),
                params=_resolve_fields(registry, entry.get("params"), f"command.{name}.params"),
                response=_resolve_fields(registry, entry.get("response"), f"command.{name}.response"),
            )
        )
        used_names.add(name)

    return ProtocolModel(
        module_name=module["name"],
        module_version=str(module.get("version", "")),
        protocol_version=str(protocol["protocol_version"]),
        registry=registry,
        commands=commands,
        telemetry=telemetry,
    )
