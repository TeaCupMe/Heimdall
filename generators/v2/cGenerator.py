import os

from jinja2 import Environment, FileSystemLoader

from generators.Generator import Generator
from generators.v2.model import build_protocol_model


class CGenerator(Generator):
    def generate(self, protocol: dict, *args, **kwargs):
        if "header_path" not in kwargs:
            self.logger.critical("Для генерации C-файлов необходимо передать параметр header_path")
            exit()
        if "source_path" not in kwargs:
            self.logger.critical("Для генерации C-файлов необходимо передать параметр source_path")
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
        os.makedirs(out_dir, exist_ok=True)
        if os.path.dirname(source_path):
            os.makedirs(os.path.dirname(source_path), exist_ok=True)

        outputs = (
            ("pack.h.j2", os.path.join(out_dir, "pack.h")),
            ("types.h.j2", os.path.join(out_dir, "types.h")),
            ("types.c.j2", os.path.join(os.path.dirname(source_path) or ".", "types.c")),
            ("protocol.h.j2", f"{header_path}.h"),
            ("protocol.c.j2", f"{source_path}.c"),
        )

        for template_name, path in outputs:
            rendered = env.get_template(template_name).render(model=model)
            with open(path, "w", encoding="utf-8") as file:
                file.write(rendered)
            self.logger.info(f"C-файл сгенерирован: {path}")
