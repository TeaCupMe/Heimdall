import os

from jinja2 import Environment, FileSystemLoader

from generators.Generator import Generator
from generators.cmake_manifest import write_cmake_manifest
from generators.v2.model import build_protocol_model


class CppGenerator(Generator):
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
        model = build_protocol_model(protocol)
        env = Environment(
            loader=FileSystemLoader(self.template_folder),
            trim_blocks=True,
            lstrip_blocks=True,
        )

        os.makedirs(include_dir, exist_ok=True)
        os.makedirs(source_dir, exist_ok=True)

        source_files = [
            "types.cpp",
            "results.cpp",
            "telemetry.cpp",
            "commands.cpp",
            "server.cpp",
        ]
        if handlers == "stub":
            source_files.insert(4, "handlers.cpp")

        outputs = [
            ("pack.h.j2", os.path.join(include_dir, "pack.h")),
            ("types.h.j2", os.path.join(include_dir, "types.h")),
            ("types.cpp.j2", os.path.join(source_dir, "types.cpp")),
            ("results.h.j2", os.path.join(include_dir, "results.h")),
            ("results.cpp.j2", os.path.join(source_dir, "results.cpp")),
            ("telemetry.h.j2", os.path.join(include_dir, "telemetry.h")),
            ("telemetry.cpp.j2", os.path.join(source_dir, "telemetry.cpp")),
            ("requests.h.j2", os.path.join(include_dir, "requests.h")),
            ("commands.h.j2", os.path.join(include_dir, "commands.h")),
            ("commands.cpp.j2", os.path.join(source_dir, "commands.cpp")),
            ("handlers.h.j2", os.path.join(include_dir, "handlers.h")),
            ("server.h.j2", os.path.join(include_dir, "server.h")),
            ("server.cpp.j2", os.path.join(source_dir, "server.cpp")),
            ("protocol.h.j2", os.path.join(include_dir, "protocol.h")),
        ]
        if handlers == "stub":
            outputs.insert(
                11,
                ("handlers.cpp.j2", os.path.join(source_dir, "handlers.cpp")),
            )

        for template_name, path in outputs:
            rendered = env.get_template(template_name).render(model=model)
            with open(path, "w", encoding="utf-8") as file:
                file.write(rendered)
            self.logger.info(f"C++ файл сгенерирован: {path}")

        write_cmake_manifest(output_dir, include_dir, source_files, "cpp")
