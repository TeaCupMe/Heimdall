import os
from jinja2 import Environment, FileSystemLoader
import coloredlogs, logging
from generators.Generator import Generator

class CGenerator(Generator):    
    def generate(self, protocol:dict, *args, **kwargs):
        """Генерирует C-заголовок и реализацию из списка команд."""
        env = Environment(
            loader=FileSystemLoader(self.template_folder),
            trim_blocks=True,
            lstrip_blocks=True
        )
        
        self.logger.debug(kwargs)
        if ("header_path" not in kwargs.keys()):
            self.logger.critical("Для генерации C-файлов необходимо передать параметр header_path")
            exit()
            
        if ("source_path" not in kwargs.keys()):
            self.logger.critical("Для генерации C-файлов необходимо передать параметр source_path")
            exit()
            
        if ("commands" not in protocol.keys()):
            self.logger.critical("В описании протокола отсутствует блок 'commands'")
            exit()
        commands = protocol["commands"]
        
        header_path = kwargs["header_path"]
        source_path = kwargs["source_path"]
        
        template_h = env.get_template('protocol.h.j2')
        rendered_h = template_h.render(commands=commands)
        os.makedirs(os.path.dirname(header_path), exist_ok=True)
        with open(header_path+".h", 'w', encoding='utf-8') as f:
            f.write(rendered_h)
        self.logger.info(f"C-заголовок сгенерирован: {header_path}")

        template_c = env.get_template('protocol.c.j2')
        rendered_c = template_c.render(commands=commands)
        os.makedirs(os.path.dirname(source_path), exist_ok=True)
        with open(source_path+".c", 'w', encoding='utf-8') as f:
            f.write(rendered_c)
        self.logger.info(f"C-реализация сгенерирована: {source_path}")