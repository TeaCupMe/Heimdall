"""Structured logging helpers for protocol generation."""

from __future__ import annotations

import logging
from pathlib import Path

from generators.v2.model import ProtocolModel
from generators.v2.types import ArrayType, StructType


def _type_kind(type_obj) -> str:
    if isinstance(type_obj, StructType):
        return "struct"
    if isinstance(type_obj, ArrayType):
        base = type_obj.base
        base_name = getattr(base, "canonical_name", type(base).__name__)
        return f"array[{base_name} x {type_obj.length}]"
    return type(type_obj).__name__


def log_yaml_loaded(logger: logging.Logger, yaml_path: str | Path, protocol: dict) -> None:
    module = protocol["module"]
    logger.info(
        "Loaded protocol YAML: %s (module=%s %s, protocol_version=%s)",
        yaml_path,
        module["name"],
        module.get("version", ""),
        protocol["protocol_version"],
    )
    logger.debug(
        "YAML sections: types=%d, telemetry=%d, commands=%d",
        len(protocol.get("types") or []),
        len(protocol.get("telemetry") or []),
        len(protocol.get("commands") or []),
    )


def log_protocol_model_summary(logger: logging.Logger, model: ProtocolModel) -> None:
    named_types = model.registry.named_types()
    logger.info(
        "Protocol model: %d type(s), %d command(s) (%d regular, %d telemetry request(s)), %d telemetry",
        len(named_types),
        len(model.commands),
        len(model.regular_commands),
        len(model.telemetry_requests),
        len(model.telemetry),
    )
    logger.info(
        "Frame limits: max request=%d bytes, max reply=%d bytes",
        model.max_request_frame_size,
        model.max_reply_frame_size,
    )

    for typ in named_types:
        logger.debug("Type %s: kind=%s, wire_size=%d", typ.name, _type_kind(typ), typ.size())

    for telem in model.telemetry:
        field_names = ", ".join(fld.name for fld in telem.fields) or "(empty)"
        logger.debug(
            "Telemetry %s: %d field(s) [%s], wire_size=%d",
            telem.name,
            len(telem.fields),
            field_names,
            telem.wire_size,
        )

    for cmd in model.commands:
        if cmd.is_telemetry_get:
            logger.debug(
                "Telemetry request %s: code=%d, response=%s, wire_size=%d",
                cmd.name,
                cmd.code,
                cmd.telemetry_name,
                cmd.response_wire_size,
            )
        else:
            response = "Ok" if cmd.uses_ok_response else f"{len(cmd.response)} field(s)"
            logger.debug(
                "Command %s: code=%d, params=%d byte(s), response=%s",
                cmd.name,
                cmd.code,
                cmd.params_wire_size,
                response,
            )


def log_generation_plan(
    logger: logging.Logger,
    lang: str,
    output_dir: str | Path,
    handlers: str | None = None,
) -> None:
    msg = "Starting %s code generation into %s"
    args: list[str | Path] = [lang, output_dir]
    if handlers is not None:
        msg += " (handlers=%s)"
        args.append(handlers)
    logger.info(msg, *args)


def log_section_start(logger: logging.Logger, section: str) -> None:
    logger.info("Generating %s...", section)


def log_section_done(logger: logging.Logger, section: str, file_count: int) -> None:
    logger.info("%s generated successfully (%d file(s))", section, file_count)


def log_file_written(logger: logging.Logger, path: str | Path) -> None:
    logger.debug("Wrote %s", path)


from generators.v2.descriptor import describe_container


def log_descriptor_size(logger: logging.Logger, blob: bytes) -> None:
    info = describe_container(blob)
    version = info["container_version"]
    if info["compressed"]:
        logger.info(
            "HPD binary descriptor: %d bytes (v%d zlib, %d bytes uncompressed)",
            info["total_size"],
            version,
            info["uncompressed_size"],
        )
    else:
        logger.info("HPD binary descriptor: %d bytes (v%d)", info["total_size"], version)
