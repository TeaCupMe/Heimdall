"""Programmatic API for loading, validating, and generating protocol code."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

from generators import getGenerator
from generators.v2.model import build_protocol_model

logger = logging.getLogger(__name__)

SUPPORTED_LANGS = ("cpp", "c", "python")
HANDLERS_MODES = ("none", "stub")


def package_version() -> str:
    version_file = Path(__file__).resolve().parent.parent / "VERSION"
    return version_file.read_text(encoding="utf-8").strip()


def load_protocol(yaml_path: str | Path) -> dict:
    path = Path(yaml_path)
    if not path.is_file():
        raise FileNotFoundError(f"Protocol file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, dict):
        raise ValueError(f"Protocol YAML must be a mapping: {path}")

    if "module" not in data:
        raise ValueError(f"Protocol file must contain 'module': {path}")
    if "protocol_version" not in data:
        raise ValueError(f"Protocol file must contain 'protocol_version': {path}")

    return data


def protocol_major_version(protocol: dict) -> int:
    return int(str(protocol["protocol_version"]).split(".")[0])


def validate_protocol(protocol: dict) -> None:
    """Build the protocol model; raises ValueError on schema issues."""
    build_protocol_model(protocol)


def resolve_output_paths(output_dir: str | Path, lang: str, module_name: str) -> dict[str, str]:
    base = Path(output_dir)
    if lang == "python":
        return {
            "output_dir": str(base),
            "output_path": str(base / "python" / module_name),
        }
    if lang in ("cpp", "c"):
        return {
            "output_dir": str(base),
            "include_dir": str(base / "include"),
            "source_dir": str(base / "src"),
            "header_path": str(base / "include" / module_name),
            "source_path": str(base / "src" / module_name),
        }
    raise ValueError(f"Unsupported language: {lang}")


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

    protocol = load_protocol(yaml_path)
    major = protocol_major_version(protocol)
    if protocol_version is not None and protocol_version != major:
        raise ValueError(
            f"Selected protocol version {protocol_version} does not match YAML ({major})"
        )

    validate_protocol(protocol)
    module_name = protocol["module"]["name"]
    module_version = protocol["module"].get("version", "")
    logger.info(
        "Generating protocol v%s for module %s %s (%s)",
        protocol["protocol_version"],
        module_name,
        module_version,
        lang,
    )
    generator = getGenerator(major, lang)
    kwargs = resolve_output_paths(output_dir, lang, module_name)
    kwargs["handlers"] = handlers
    generator.generate(protocol, **kwargs)

    logger.info(
        "Generated %s protocol for module %s into %s",
        lang,
        module_name,
        output_dir,
    )
    return {
        "lang": lang,
        "module_name": module_name,
        "output_dir": str(output_dir),
        "handlers": handlers,
        "protocol_version": major,
    }
