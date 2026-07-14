import os

from jinja2 import Environment, FileSystemLoader

from generators.Generator import Generator
from generators.v2.log_utils import log_file_written, log_section_done, log_section_start
from generators.v2.model import ProtocolModel, build_protocol_model


class PythonGenerator(Generator):
    def generate(self, protocol: dict, *args, **kwargs):
        if "output_path" not in kwargs:
            self.logger.critical("Для генерации Python-модуля необходимо передать параметр output_path")
            exit()

        model: ProtocolModel = kwargs.get("model") or build_protocol_model(protocol)
        env = Environment(
            loader=FileSystemLoader(self.template_folder),
            trim_blocks=True,
            lstrip_blocks=True,
        )

        package_dir = kwargs["output_path"]
        os.makedirs(package_dir, exist_ok=True)
        self.logger.debug("Python output: %s", package_dir)

        type_count = len(model.registry.named_types())
        command_count = len(model.commands)
        telemetry_count = len(model.telemetry)
        self.logger.info(
            "Python generator plan: %d type(s), %d command(s), %d telemetry",
            type_count,
            command_count,
            telemetry_count,
        )

        log_section_start(self.logger, "Python types")
        outputs = [("types.py.j2", "types.py")]
        for template_name, file_name in outputs:
            rendered = env.get_template(template_name).render(model=model)
            path = os.path.join(package_dir, file_name)
            with open(path, "w", encoding="utf-8") as file:
                file.write(rendered)
            log_file_written(self.logger, path)
        log_section_done(self.logger, "Python types", len(outputs))

        log_section_start(self.logger, "Python protocol module")
        outputs = [
            ("protocol.py.j2", "protocol.py"),
            ("__init__.py.j2", "__init__.py"),
        ]
        for template_name, file_name in outputs:
            rendered = env.get_template(template_name).render(model=model)
            path = os.path.join(package_dir, file_name)
            with open(path, "w", encoding="utf-8") as file:
                file.write(rendered)
            log_file_written(self.logger, path)
        log_section_done(self.logger, "Python protocol module", len(outputs))
