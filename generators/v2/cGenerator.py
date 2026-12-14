import os

from jinja2 import Environment, FileSystemLoader

from generators.Generator import Generator
from generators.cmake_manifest import write_cmake_manifest
from generators.v2 import hpd_wire
from generators.v2.descriptor import descriptor_crc32, encode_protocol_model
from generators.v2.log_utils import log_descriptor_size, log_file_written, log_section_done, log_section_start
from generators.v2.model import ProtocolModel, build_protocol_model


class CGenerator(Generator):
    def _render(self, env: Environment, model: ProtocolModel, template_name: str, path: str) -> None:
        rendered = env.get_template(template_name).render(model=model)
        with open(path, "w", encoding="utf-8") as file:
            file.write(rendered)
        log_file_written(self.logger, path)

    def _render_section(
        self,
        env: Environment,
        model: ProtocolModel,
        section: str,
        outputs: list[tuple[str, str]],
    ) -> None:
        log_section_start(self.logger, section)
        for template_name, path in outputs:
            self._render(env, model, template_name, path)
        log_section_done(self.logger, section, len(outputs))

    def _write_protocol_descriptor(self, env: Environment, model: ProtocolModel, include_dir: str) -> None:
        blob = encode_protocol_model(model, include_descriptions=True)
        log_descriptor_size(self.logger, blob)
        bin_path = os.path.join(include_dir, "protocol_descriptor.bin")
        header_path = os.path.join(include_dir, "protocol_descriptor.h")
        with open(bin_path, "wb") as file:
            file.write(blob)
        with open(header_path, "w", encoding="utf-8") as file:
            file.write(env.get_template("protocol_descriptor.h.j2").render(
                module=model.module_name, blob=blob, crc=descriptor_crc32(blob[:-4]),
                hpd_wire=hpd_wire,
            ))
        log_file_written(self.logger, bin_path)
        log_file_written(self.logger, header_path)

    def generate(self, protocol: dict, *args, **kwargs):
        include_dir = kwargs.get("include_dir")
        source_dir = kwargs.get("source_dir")
        header_path = kwargs.get("header_path")
        source_path = kwargs.get("source_path")
        output_dir = kwargs.get("output_dir")

        if include_dir is None or source_dir is None:
            if header_path is None or source_path is None:
                self.logger.critical(
                    "CGenerator requires include_dir/source_dir or header_path/source_path"
                )
                raise SystemExit(1)
            include_dir = os.path.dirname(header_path) or "."
            source_dir = os.path.dirname(source_path) or include_dir
            output_dir = output_dir or os.path.dirname(include_dir) or "."

        model: ProtocolModel = kwargs.get("model") or build_protocol_model(protocol)
        env = Environment(
            loader=FileSystemLoader(self.template_folder),
            trim_blocks=True,
            lstrip_blocks=True,
        )

        os.makedirs(include_dir, exist_ok=True)
        os.makedirs(source_dir, exist_ok=True)
        self.logger.debug("C output: include=%s, src=%s", include_dir, source_dir)

        type_count = len(model.registry.named_types())
        command_count = len(model.regular_commands)
        telemetry_count = len(model.telemetry)
        self.logger.info(
            "C generator plan: %d type(s), %d command(s), %d telemetry",
            type_count,
            command_count,
            telemetry_count,
        )

        module_header = os.path.join(include_dir, f"{model.module_name}.h")
        module_source = os.path.join(source_dir, f"{model.module_name}.c")

        self._render_section(
            env,
            model,
            "pack utilities",
            [("pack.h.j2", os.path.join(include_dir, "pack.h"))],
        )
        self._render_section(
            env,
            model,
            f"types ({type_count})",
            [
                ("types.h.j2", os.path.join(include_dir, "types.h")),
                ("types.c.j2", os.path.join(source_dir, "types.c")),
            ],
        )
        self._render_section(
            env,
            model,
            f"protocol module ({model.module_name})",
            [
                ("protocol.h.j2", module_header),
                ("protocol.c.j2", module_source),
            ],
        )
        log_section_start(self.logger, "protocol descriptor (HPD)")
        self._write_protocol_descriptor(env, model, include_dir)
        log_section_done(self.logger, "protocol descriptor (HPD)", 2)

        generated_paths = [
            os.path.join(include_dir, name)
            for name in ("pack.h", "types.h", "protocol_descriptor.bin", "protocol_descriptor.h")
        ]
        generated_paths.extend([module_header, module_source, os.path.join(source_dir, "types.c")])
        write_cmake_manifest(output_dir, include_dir, generated_paths, "c")
        log_file_written(self.logger, os.path.join(output_dir, "heimdall_targets.cmake"))
        self.logger.info("CMake manifest written successfully")
