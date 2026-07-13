import os
from jinja2 import Environment, FileSystemLoader
import coloredlogs, logging
from generators.Generator import Generator

class PythonGenerator(Generator):
    def generate(self, protocol, *args, **kwargs):
        """Генерирует Python-модуль из списка команд."""
        env = Environment(
            loader=FileSystemLoader(self.template_folder),
            trim_blocks=True,
            lstrip_blocks=True
        )
        
        if ("output_path" not in kwargs.keys()):
            self.logger.critical("Для генерации C-файлов необходимо передать параметр source_path")
            exit()
            
        if ("commands" not in protocol.keys()):
            self.logger.critical("В описании протокола отсутствует блок 'commands'")
            exit()
        commands = protocol["commands"]
        
        output_path = kwargs["output_path"]
        
        template = env.get_template('protocol.py.j2')
        rendered = template.render(commands=commands)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path+".py", 'w', encoding='utf-8') as f:
            f.write(rendered)
        self.logger.info(f"Python-модуль сгенерирован: {output_path}")