import os

from jinja2 import Environment, FileSystemLoader

from generators.Generator import Generator
from generators.v2.model import build_protocol_model


class PythonGenerator(Generator):
    def generate(self, protocol: dict, *args, **kwargs):
        if "output_path" not in kwargs:
            self.logger.critical("Для генерации Python-модуля необходимо передать параметр output_path")
            exit()

        model = build_protocol_model(protocol)
        env = Environment(
            loader=FileSystemLoader(self.template_folder),
            trim_blocks=True,
            lstrip_blocks=True,
        )

        package_dir = kwargs["output_path"]
        os.makedirs(package_dir, exist_ok=True)

        for template_name, file_name in (
            ("types.py.j2", "types.py"),
            ("protocol.py.j2", "protocol.py"),
            ("__init__.py.j2", "__init__.py"),
        ):
            rendered = env.get_template(template_name).render(model=model)
            path = os.path.join(package_dir, file_name)
            with open(path, "w", encoding="utf-8") as file:
                file.write(rendered)
            self.logger.info(f"Python-файл сгенерирован: {path}")
