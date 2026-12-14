import logging
import os

from jinja2 import Environment, FileSystemLoader

from generators.Generator import Generator
from generators.cmake_manifest import write_cmake_manifest
from generators.v2 import hpd_wire
from generators.v2.descriptor import encode_protocol_model, render_descriptor_header
from generators.v2.log_utils import log_descriptor_size, log_file_written, log_section_done, log_section_start
from generators.v2.model import ProtocolModel, build_protocol_model


class CppGenerator(Generator):
    def _render(
        self,
        env: Environment,
        model: ProtocolModel,
        template_name: str,
        path: str,
        *,
        handlers_mode: str = "none",
    ) -> None:
        rendered = env.get_template(template_name).render(
            model=model,
            handlers_mode=handlers_mode,
        )
        with open(path, "w", encoding="utf-8") as file:
            file.write(rendered)
        log_file_written(self.logger, path)

    def _render_section(
        self,
        env: Environment,
        model: ProtocolModel,
        section: str,
        outputs: list[tuple[str, str]],
        *,
        handlers_mode: str = "none",
    ) -> None:
        log_section_start(self.logger, section)
        for template_name, path in outputs:
            self._render(env, model, template_name, path, handlers_mode=handlers_mode)
        log_section_done(self.logger, section, len(outputs))

    def _write_protocol_descriptor(
        self,
        env: Environment,
        model: ProtocolModel,
        include_dir: str,
        source_dir: str,
        *,
        handlers_mode: str = "none",
    ) -> None:
        blob = encode_protocol_model(model, include_descriptions=True)
        log_descriptor_size(self.logger, blob)
        bin_path = os.path.join(include_dir, "protocol_descriptor.bin")
        header_path = os.path.join(include_dir, "protocol_descriptor.h")
        source_path = os.path.join(source_dir, "protocol_descriptor.cpp")
        with open(bin_path, "wb") as file:
            file.write(blob)
        with open(header_path, "w", encoding="utf-8") as file:
            file.write(render_descriptor_header(blob, module_name=model.module_name))
        self._render(
            env,
            model,
            "protocol_descriptor.cpp.j2",
            source_path,
            handlers_mode=handlers_mode,
        )
        log_file_written(self.logger, bin_path)
        log_file_written(self.logger, header_path)
        log_file_written(self.logger, source_path)

    def generate(self, protocol: dict, *args, **kwargs):
        include_dir = kwargs.get("include_dir")
        source_dir = kwargs.get("source_dir")
        header_path = kwargs.get("header_path")
        source_path = kwargs.get("source_path")
        output_dir = kwargs.get("output_dir")

        if include_dir is None or source_dir is None:
            if header_path is None or source_path is None:
                self.logger.critical(
                    "CppGenerator requires include_dir/source_dir or header_path/source_path"
                )
                raise SystemExit(1)
            include_dir = os.path.dirname(header_path) or "."
            source_dir = os.path.dirname(source_path) or include_dir
            output_dir = output_dir or os.path.dirname(include_dir) or "."

        handlers = kwargs.get("handlers", "none")
        model: ProtocolModel = kwargs.get("model") or build_protocol_model(protocol)
        env = Environment(
            loader=FileSystemLoader(self.template_folder),
            trim_blocks=True,
            lstrip_blocks=True,
        )

        os.makedirs(include_dir, exist_ok=True)
        env.globals["hpd_wire"] = hpd_wire
        os.makedirs(source_dir, exist_ok=True)
        self.logger.debug("C++ output: include=%s, src=%s", include_dir, source_dir)

        type_count = len(model.registry.named_types())
        command_count = len(model.regular_commands)
        telemetry_count = len(model.telemetry)

        generated_paths = []

        def section(name: str, outputs: list[tuple[str, str]]) -> None:
            self._render_section(env, model, name, outputs, handlers_mode=handlers)
            generated_paths.extend(path for _, path in outputs)

        section("pack utilities", [("pack.h.j2", os.path.join(include_dir, "pack.h"))])
        section(
            f"types ({type_count})",
            [
                ("types.h.j2", os.path.join(include_dir, "types.h")),
                ("types.cpp.j2", os.path.join(source_dir, "types.cpp")),
            ],
        )
        section(
            "results",
            [
                ("results.h.j2", os.path.join(include_dir, "results.h")),
                ("results.cpp.j2", os.path.join(source_dir, "results.cpp")),
            ],
        )
        section(
            f"telemetry ({telemetry_count})",
            [
                ("telemetry.h.j2", os.path.join(include_dir, "telemetry.h")),
                ("telemetry.cpp.j2", os.path.join(source_dir, "telemetry.cpp")),
            ],
        )
        section("telemetry requests", [("requests.h.j2", os.path.join(include_dir, "requests.h"))])
        section(
            f"commands ({command_count})",
            [
                ("commands.h.j2", os.path.join(include_dir, "commands.h")),
                ("commands.cpp.j2", os.path.join(source_dir, "commands.cpp")),
            ],
        )
        section("client helpers", [("client.h.j2", os.path.join(include_dir, "client.h"))])

        if handlers == "object":
            section(
                "server (object Protocol ABC)",
                [
                    ("server_object.h.j2", os.path.join(include_dir, "server.h")),
                    ("server_object.cpp.j2", os.path.join(source_dir, "server.cpp")),
                ],
            )
        else:
            handler_outputs = [("handlers.h.j2", os.path.join(include_dir, "handlers.h"))]
            if handlers == "stub":
                handler_outputs.append(
                    ("handlers.cpp.j2", os.path.join(source_dir, "handlers.cpp"))
                )
            handler_label = (
                "handlers (stub)" if handlers == "stub" else "handlers (declarations only)"
            )
            section(handler_label, handler_outputs)
            section(
                "server",
                [
                    ("server.h.j2", os.path.join(include_dir, "server.h")),
                    ("server.cpp.j2", os.path.join(source_dir, "server.cpp")),
                ],
            )

        section(
            "protocol umbrella header",
            [("protocol.h.j2", os.path.join(include_dir, "protocol.h"))],
        )
        log_section_start(self.logger, "protocol descriptor (HPD)")
        self._write_protocol_descriptor(
            env, model, include_dir, source_dir, handlers_mode=handlers
        )
        log_section_done(self.logger, "protocol descriptor (HPD)", 3)

        generated_paths.extend([
            os.path.join(include_dir, "protocol_descriptor.bin"),
            os.path.join(include_dir, "protocol_descriptor.h"),
            os.path.join(source_dir, "protocol_descriptor.cpp"),
        ])
        write_cmake_manifest(output_dir, include_dir, generated_paths, "cpp")
        log_file_written(self.logger, os.path.join(output_dir, "heimdall_targets.cmake"))
        self.logger.info("CMake manifest written successfully")
