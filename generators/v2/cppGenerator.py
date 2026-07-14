import os

from jinja2 import Environment, FileSystemLoader

from generators.Generator import Generator
from generators.v2.model import build_protocol_model


class CppGenerator(Generator):
    def generate(self, protocol: dict, *args, **kwargs):
        if "header_path" not in kwargs:
            self.logger.critical("Для генерации C++ файлов необходимо передать параметр header_path")
            exit()
        if "source_path" not in kwargs:
            self.logger.critical("Для генерации C++ файлов необходимо передать параметр source_path")
            exit()

        model = build_protocol_model(protocol)
        env = Environment(
            loader=FileSystemLoader(self.template_folder),
            trim_blocks=True,
            lstrip_blocks=True,
        )

        header_path = kwargs["header_path"]
        source_path = kwargs["source_path"]
        out_dir = os.path.dirname(header_path) or "."
        source_dir = os.path.dirname(source_path) or out_dir
        os.makedirs(out_dir, exist_ok=True)
        os.makedirs(source_dir, exist_ok=True)

        outputs = (
            ("pack.h.j2", os.path.join(out_dir, "pack.h")),
            ("types.h.j2", os.path.join(out_dir, "types.h")),
            ("types.cpp.j2", os.path.join(source_dir, "types.cpp")),
            ("results.h.j2", os.path.join(out_dir, "results.h")),
            ("results.cpp.j2", os.path.join(source_dir, "results.cpp")),
            ("telemetry.h.j2", os.path.join(out_dir, "telemetry.h")),
            ("telemetry.cpp.j2", os.path.join(source_dir, "telemetry.cpp")),
            ("requests.h.j2", os.path.join(out_dir, "requests.h")),
            ("commands.h.j2", os.path.join(out_dir, "commands.h")),
            ("commands.cpp.j2", os.path.join(source_dir, "commands.cpp")),
            ("handlers.h.j2", os.path.join(out_dir, "handlers.h")),
            ("handlers.cpp.j2", os.path.join(source_dir, "handlers.cpp")),
            ("server.h.j2", os.path.join(out_dir, "server.h")),
            ("server.cpp.j2", os.path.join(source_dir, "server.cpp")),
            ("protocol.h.j2", os.path.join(out_dir, "protocol.h")),
        )

        for template_name, path in outputs:
            rendered = env.get_template(template_name).render(model=model)
            with open(path, "w", encoding="utf-8") as file:
                file.write(rendered)
            self.logger.info(f"C++ файл сгенерирован: {path}")
