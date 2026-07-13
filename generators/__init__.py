import generators.v1 as v1
import generators.v2 as v2
from generators.Generator import Generator
import logging

def getGenerator(version: int, lang: str) -> Generator:
    logger = logging.getLogger(__name__)
    if (version == 1):
        return v1.getGenerator(lang=lang)
    elif (version == 2):
        return v2.getGenerator(lang=lang)
    else:
        logger.critical(f"Версия протокола {version} не поддерживается")
        exit()
        
