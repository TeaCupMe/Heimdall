from generators.v1.pythonGenerator import PythonGenerator
from generators.v1.cGenerator import CGenerator
from generators.Generator import Generator
import logging
import os

__version__ = 1
supported_generators = dict({
    "python": PythonGenerator,
    "c": CGenerator
})

template_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")

def getGenerator(lang, template_folder = template_folder) -> Generator:
    logger = logging.getLogger(__name__)
    if (lang in supported_generators):
        return supported_generators[lang](template_folder=template_folder)
    else: 
        logger.critical(f"Версия {__version__} не поддерживает генератор в {lang}")
        raise ValueError(f"Версия {__version__} не поддерживает генератор в {lang}")