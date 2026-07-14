import logging
import struct

class Generator:
    template_folder = ""
    _logger: logging.Logger
    
    def __init__(self, template_folder):
        self.template_folder = template_folder
        self._logger = logging.getLogger(self.__class__.__module__)

    @property
    def logger(self) -> logging.Logger:
        return self._logger
        
    def generate(self, protocol, *args, **kwargs):
        logger = logging.getLogger(__name__)
        logger.critical("Использование абстрактного генератора не предусмотрено!")
        raise NotImplementedError()
