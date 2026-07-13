#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import coloredlogs, logging
import yaml
import os
from jinja2 import Environment, FileSystemLoader

from generators import getGenerator


def load_protocol(yaml_path):
    """Загружает список команд из YAML."""
    with open(yaml_path, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)
        # Если data — словарь и содержит ключ 'commands', берём его
        if isinstance(data, dict):
            return data
        else:
            raise ValueError("YAML некорректен") # TODO add checks and error output




    
def generate_cpp(commands, header_path, source_path):
    logger.info(f"Cpp-заголовок сгенерирован: {header_path}")
    logger.info(f"Cpp-реализация сгенерирована: {source_path}")

if __name__ == '__main__':
    logger = logging.getLogger(__name__)
    coloredlogs.install(level='DEBUG')
    parser = argparse.ArgumentParser(description='Генератор протокола')
    parser.add_argument('--yaml', help='Путь к YAML-файлу', required=True)
    parser.add_argument('--protocol-version', help='Версия протокола')
    parser.add_argument('--py-output', help='Путь к выходному Python-файлу')
    parser.add_argument('--c-output', help='Путь к выходной C-реализации')
    parser.add_argument('--h-output', help='Путь к выходному C-заголовку')
    parser.add_argument('--cpp', action='store_true', help="Генерация C++ реализации")
    parser.add_argument('--create-dirs', action='store_true', help="Создать output-директории, если их не существует")

    args = parser.parse_args()
    
    

    protocol_description = load_protocol(args.yaml)
    if ("module" not in protocol_description.keys()):
        logger.critical(f"Файл описания {args.yaml} не содержит блока module.")
        exit()
    if ("protocol_version" not in protocol_description.keys()):
        logger.critical(f"Файл описания {args.yaml} не содержит поля protocol_version.")
        exit()
        
    protocol_version = int(str(protocol_description["protocol_version"]).split(".")[0])
    
    if (args.protocol_version and int(args.protocol_version) != protocol_version):
        logger.critical(f"Выбранная версия протокола ({args.protocol_version}) не совпадает с версией в файле {args.yaml} ({protocol_version})")
        exit()
    print(protocol_version)
    
    module = protocol_description["module"]
    module_name = module["name"]
    module_version = module["version"]

        
    logger.info(f"Генерация протокола версии {protocol_version} для модуля {module_name} {module_version}")
    
    # commands = protocol_description["commands"]
    
    if args.py_output:
        generator = getGenerator(protocol_version, "python")
        
        py_output_file = os.path.join(args.py_output, module_name)
        generator.generate(protocol_description, output_path = py_output_file)

    if args.c_output:
        c_output_file = os.path.join(args.c_output, module_name)
        h_output_file = os.path.join(args.h_output, module_name) if (args.h_output != None) else c_output_file
        
        if (args.cpp):
            generator = getGenerator(protocol_version, "cpp")
            generator.generate(
                protocol_description,
                source_path=c_output_file,
                header_path=h_output_file,
            )
        else:
            generator = getGenerator(protocol_version, "c")
            generator.generate(protocol_description, source_path = c_output_file, header_path = h_output_file)
    logger.info("Генерация завершена.")