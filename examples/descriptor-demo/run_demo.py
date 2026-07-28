#!/usr/bin/env python3
"""Demonstrate embedded HPD: generate, decode from .bin, simulated chunked fetch."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from generators.run import generate_protocol, load_protocol, validate_protocol
from generators.v2.descriptor import decode_protocol, describe_container
from generators.v2.descriptor_client import BlobTransport, fetch_and_decode_protocol
from generators.v2.model import build_protocol_model


def _print_model_summary(protocol: dict) -> None:
    model = build_protocol_model(protocol)
    print(f"  module: {model.module_name} {model.module_version}")
    print(f"  protocol: v{model.protocol_version}")
    print(f"  types: {len(model.registry.named_types())}")
    print(f"  telemetry: {len(model.telemetry)}")
    print(f"  commands: {len(model.regular_commands)} (+ {len(model.telemetry_requests)} telemetry requests)")


def main() -> int:
    parser = argparse.ArgumentParser(description="HPD descriptor demo")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent / "build" / "generated",
        help="Generated protocol output directory",
    )
    args = parser.parse_args()

    yaml_path = Path(__file__).resolve().parent / "protocol" / "protocol.yaml"
    output_dir = args.output

    print("== 1. Load and validate YAML ==")
    protocol = load_protocol(yaml_path)
    validate_protocol(protocol)
    _print_model_summary(protocol)

    print("\n== 2. Generate C++ (embeds HPD v2 + zlib in flash) ==")
    generate_protocol(yaml_path, "cpp", output_dir, handlers="none")
    include_dir = output_dir / "include"
    bin_path = include_dir / "protocol_descriptor.bin"
    header_path = include_dir / "protocol_descriptor.h"
    if not bin_path.is_file():
        print(f"ERROR: missing {bin_path}", file=sys.stderr)
        return 1
    print(f"  wrote {bin_path.relative_to(ROOT)}")
    print(f"  wrote {header_path.relative_to(ROOT)}")

    print("\n== 3. Decode embedded blob (as host tool would) ==")
    blob = bin_path.read_bytes()
    info = describe_container(blob)
    print(f"  container: v{info['container_version']}, compressed={info['compressed']}")
    print(f"  stored size: {info['total_size']} bytes", end="")
    if info["compressed"]:
        print(f", uncompressed body: {info['uncompressed_size']} bytes")
    else:
        print()

    decoded = decode_protocol(blob)
    print("  restored model:")
    _print_model_summary(decoded)

    print("\n== 4. Simulated fetch (meta-commands 0xFE / 0xFF, no serial) ==")
    model = build_protocol_model(protocol)
    max_chunk = model.max_reply_frame_size - 2 - 5
    transport = BlobTransport(blob, max_chunk_payload=max_chunk)
    fetched = fetch_and_decode_protocol(transport, chunk_size=32)
    if fetched["module"]["name"] != protocol["module"]["name"]:
        print("ERROR: fetch roundtrip mismatch", file=sys.stderr)
        return 1
    print("  fetch roundtrip OK")

    restored_path = output_dir / "restored.yaml"
    restored_path.parent.mkdir(parents=True, exist_ok=True)
    restored_path.write_text(
        yaml.dump(decoded, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    print(f"\n== 5. Restored YAML written to {restored_path.relative_to(ROOT)} ==")
    print("\nDone. Flash array lives in protocol_descriptor.h; host tools use decode_protocol() or fetch_hpd().")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
