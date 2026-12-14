#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import logging
import sys

import coloredlogs
import yaml

from generators.run import (
    HANDLERS_MODES,
    SUPPORTED_LANGS,
    generate_protocol,
    load_protocol,
    package_version,
    protocol_major_version,
    validate_protocol,
)


def _configure_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    coloredlogs.install(level=level)


LEGACY_GENERATE_FLAGS = {
    "--yaml",
    "--cpp",
    "--c-output",
    "--py-output",
    "--h-output",
    "--lang",
    "--output",
    "--handlers",
    "--protocol-version",
    "--create-dirs",
}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Heimdall protocol code generator",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"Heimdall {package_version()}",
    )

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Debug logging",
    )

    subparsers = parser.add_subparsers(dest="command")

    generate_parser = subparsers.add_parser(
        "generate",
        help="Generate protocol sources",
        parents=[common],
    )
    generate_parser.add_argument("--yaml", required=True, help="Path to protocol YAML")
    generate_parser.add_argument(
        "--lang",
        choices=SUPPORTED_LANGS,
        help="Target language",
    )
    generate_parser.add_argument(
        "--output",
        help="Output directory (include/ and src/ for C/C++, python/<module>/ for Python)",
    )
    generate_parser.add_argument(
        "--handlers",
        choices=HANDLERS_MODES,
        default="none",
        help="C++ handlers: none (default), stub (weak), or object (ABC Protocol for devices)",
    )
    generate_parser.add_argument(
        "--protocol-version",
        type=int,
        help="Expected major protocol version from YAML",
    )
    generate_parser.add_argument("--cpp", action="store_true", help=argparse.SUPPRESS)
    generate_parser.add_argument("--py-output", help=argparse.SUPPRESS)
    generate_parser.add_argument("--c-output", help=argparse.SUPPRESS)
    generate_parser.add_argument("--h-output", help=argparse.SUPPRESS)
    generate_parser.add_argument("--create-dirs", action="store_true", help=argparse.SUPPRESS)

    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate protocol YAML",
        parents=[common],
    )
    validate_parser.add_argument("--yaml", required=True, help="Path to protocol YAML")
    validate_parser.add_argument("--against", metavar="RELEASED_YAML",
                                 help="Check compatibility with a released protocol")
    validate_parser.add_argument(
        "--protocol-version",
        type=int,
        help="Expected major protocol version from YAML",
    )

    decode_parser = subparsers.add_parser(
        "decode-hpd",
        help="Decode an HPD binary blob to YAML",
        parents=[common],
    )
    decode_parser.add_argument("--input", required=True, help="Path to HPD .bin file")
    decode_parser.add_argument(
        "--output",
        help="Write restored protocol YAML (stdout if omitted)",
    )

    return parser


def _normalize_argv(argv: list[str]) -> list[str]:
    if not argv:
        return argv
    if argv[0] in ("generate", "validate"):
        return argv
    if argv[0] in LEGACY_GENERATE_FLAGS:
        return ["generate", *argv]
    return argv


def _resolve_generate_args(args: argparse.Namespace) -> None:
    if args.cpp:
        args.lang = "cpp"
    if args.py_output:
        args.output = args.py_output
        args.lang = "python"
    if args.c_output:
        args.output = args.c_output
        if args.cpp:
            args.lang = "cpp"
        elif not args.lang:
            args.lang = "c"

    if not args.lang:
        raise ValueError("--lang is required (or use deprecated --cpp / --py-output / --c-output)")
    if not args.output:
        raise ValueError("--output is required (or use deprecated --py-output / --c-output)")


def main(argv: list[str] | None = None) -> int:
    argv = _normalize_argv(argv if argv is not None else sys.argv[1:])
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.error("the following arguments are required: command (generate, validate, or decode-hpd)")

    logger = logging.getLogger(__name__)
    _configure_logging(verbose=args.verbose)

    try:
        if args.command == "decode-hpd":
            from generators.v2.descriptor import decode_protocol

            blob = open(args.input, "rb").read()
            protocol = decode_protocol(blob)
            text = yaml.dump(protocol, allow_unicode=True, sort_keys=False)
            if args.output:
                with open(args.output, "w", encoding="utf-8") as file:
                    file.write(text)
                logger.info("Decoded HPD written to %s", args.output)
            else:
                sys.stdout.write(text)
            return 0

        if args.command == "validate":
            protocol = load_protocol(args.yaml)
            if args.protocol_version is not None:
                major = protocol_major_version(protocol)
                if args.protocol_version != major:
                    raise ValueError(
                        f"Selected protocol version {args.protocol_version} "
                        f"does not match YAML ({major})"
                    )
            model = validate_protocol(protocol)
            if args.against:
                from generators.v2.compatibility import check_compatibility

                check_compatibility(validate_protocol(load_protocol(args.against)), model)
            logger.info("Validation complete — protocol YAML is valid")
            return 0

        _resolve_generate_args(args)
        logger.info("Starting code generation (lang=%s, output=%s)", args.lang, args.output)
        generate_protocol(
            args.yaml,
            args.lang,
            args.output,
            handlers=args.handlers,
            protocol_version=args.protocol_version,
        )
        logger.info("All done.")
        return 0
    except (ValueError, FileNotFoundError) as exc:
        logger.error("%s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
