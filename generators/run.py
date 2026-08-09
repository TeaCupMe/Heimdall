"""Programmatic API for loading, validating, and generating protocol code."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

from generators import getGenerator
from generators.v2.log_utils import (
    log_generation_plan,
    log_protocol_model_summary,
    log_yaml_loaded,
)
from generators.v2.model import ProtocolModel, build_protocol_model

logger = logging.getLogger(__name__)

SUPPORTED_LANGS = ("cpp", "c", "python")
HANDLERS_MODES = ("none", "stub", "object")


def package_version() -> str:
    version_file = Path(__file__).resolve().parent.parent / "VERSION"
    return version_file.read_text(encoding="utf-8").strip()


def load_protocol(yaml_path: str | Path) -> dict:
    path = Path(yaml_path)
    if not path.is_file():
        raise FileNotFoundError(f"Protocol file not found: {path}")

    logger.debug("Reading protocol YAML from %s", path)
    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, dict):
        raise ValueError(f"Protocol YAML must be a mapping: {path}")

    if "module" not in data:
        raise ValueError(f"Protocol file must contain 'module': {path}")
    if "protocol_version" not in data:
        raise ValueError(f"Protocol file must contain 'protocol_version': {path}")

    log_yaml_loaded(logger, path, data)
    return data


def protocol_major_version(protocol: dict) -> int:
    return int(str(protocol["protocol_version"]).split(".")[0])


def validate_protocol(protocol: dict) -> ProtocolModel:
    """Build and validate the protocol model; raises ValueError on schema issues."""
    logger.info("Building and validating protocol model...")
    model = build_protocol_model(protocol)
    log_protocol_model_summary(logger, model)
    logger.info("Protocol model validated successfully")
    return model


def resolve_output_paths(output_dir: str | Path, lang: str, module_name: str) -> dict[str, str]:
    base = Path(output_dir)
    if lang == "python":
        paths = {
            "output_dir": str(base),
            "output_path": str(base / "python" / module_name),
        }
    elif lang in ("cpp", "c"):
        paths = {
            "output_dir": str(base),
            "include_dir": str(base / "include"),
            "source_dir": str(base / "src"),
            "header_path": str(base / "include" / module_name),
            "source_path": str(base / "src" / module_name),
        }
    else:
        raise ValueError(f"Unsupported language: {lang}")

    logger.debug("Output paths for %s: %s", lang, paths)
    return paths


def generate_protocol(
    yaml_path: str | Path,
    lang: str,
    output_dir: str | Path,
    *,
    handlers: str = "none",
    protocol_version: int | None = None,
) -> dict:
    if lang not in SUPPORTED_LANGS:
        raise ValueError(f"Unsupported language '{lang}', expected one of {SUPPORTED_LANGS}")
    if handlers not in HANDLERS_MODES:
        raise ValueError(f"Unsupported handlers mode '{handlers}', expected one of {HANDLERS_MODES}")
    if handlers == "object" and lang != "cpp":
        raise ValueError("handlers='object' is only supported for lang='cpp'")

    protocol = load_protocol(yaml_path)
    major = protocol_major_version(protocol)
    if protocol_version is not None and protocol_version != major:
        raise ValueError(
            f"Selected protocol version {protocol_version} does not match YAML ({major})"
        )

    model = validate_protocol(protocol)
    module_name = model.module_name
    module_version = model.module_version

    log_generation_plan(logger, lang, output_dir, handlers if lang == "cpp" else None)
    logger.info(
        "Target: module %s %s, protocol v%s",
        module_name,
        module_version,
        model.protocol_version,
    )

    generator = getGenerator(major, lang)
    kwargs = resolve_output_paths(output_dir, lang, module_name)
    kwargs["handlers"] = handlers
    kwargs["model"] = model
    generator.generate(protocol, **kwargs)

    logger.info(
        "Code generation completed successfully: %s -> %s",
        lang,
        output_dir,
    )
    return {
        "lang": lang,
        "module_name": module_name,
        "output_dir": str(output_dir),
        "handlers": handlers,
        "protocol_version": major,
    }
