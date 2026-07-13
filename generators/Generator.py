import logging
import struct

class Generator:
    template_folder = ""
    logger: logging.Logger
    
    def __init__(self, template_folder):
        self.template_folder = template_folder
        self.logger = logging.getLogger(__name__)
        
    def generate(self, protocol, *args, **kwargs):
        logger = logging.getLogger(__name__)
        logger.critical("Использование абстрактного генератора не предусмотрено!")
        raise NotImplementedError()
