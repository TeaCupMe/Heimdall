import os

from jinja2 import Environment, FileSystemLoader

from generators.Generator import Generator
from generators.cmake_manifest import write_cmake_manifest
from generators.v2.model import build_protocol_model


class CGenerator(Generator):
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

        model = build_protocol_model(protocol)
        env = Environment(
            loader=FileSystemLoader(self.template_folder),
            trim_blocks=True,
            lstrip_blocks=True,
        )

        os.makedirs(include_dir, exist_ok=True)
        os.makedirs(source_dir, exist_ok=True)

        module_header = os.path.join(include_dir, f"{model.module_name}.h")
        module_source = os.path.join(source_dir, f"{model.module_name}.c")
        source_files = ["types.c", f"{model.module_name}.c"]

        outputs = [
            ("pack.h.j2", os.path.join(include_dir, "pack.h")),
            ("types.h.j2", os.path.join(include_dir, "types.h")),
            ("types.c.j2", os.path.join(source_dir, "types.c")),
            ("protocol.h.j2", module_header),
            ("protocol.c.j2", module_source),
        ]

        for template_name, path in outputs:
            rendered = env.get_template(template_name).render(model=model)
            with open(path, "w", encoding="utf-8") as file:
                file.write(rendered)
            self.logger.info(f"C-файл сгенерирован: {path}")

        write_cmake_manifest(output_dir, include_dir, source_files, "c")
