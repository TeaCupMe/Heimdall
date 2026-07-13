from generators.v2.pythonGenerator import PythonGenerator
from generators.v2.cGenerator import CGenerator
from generators.v2.cppGenerator import CppGenerator
from generators.Generator import Generator
import logging
import os

__version__ = 2
supported_generators = {
    "python": PythonGenerator,
    "c": CGenerator,
    "cpp": CppGenerator,
}

template_root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")


def getGenerator(lang, template_folder=None) -> Generator:
    logger = logging.getLogger(__name__)
    if lang not in supported_generators:
        logger.critical(f"Версия {__version__} не поддерживает генерацию в {lang}")
        exit()

    lang_templates = template_folder or os.path.join(template_root, lang)
    return supported_generators[lang](template_folder=lang_templates)


# Backward-compatible alias used by tests
template_folder = template_root
