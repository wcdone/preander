"""Логирование (аналог pino из Node-версии — строка + поля)."""
from __future__ import annotations

import logging
import sys

from .config import config

_logger = logging.getLogger("preander")
_logger.setLevel(getattr(logging, config.log_level.upper(), logging.INFO))
if not _logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    _logger.addHandler(_handler)


def _fmt(message: str, fields: dict) -> str:
    if not fields:
        return message
    parts = ", ".join(f"{k}={v}" for k, v in fields.items())
    return f"{message} {parts}"


class Logger:
    def info(self, message: str = "", **fields) -> None:
        _logger.info(_fmt(message, fields))

    def warn(self, message: str = "", **fields) -> None:
        _logger.warning(_fmt(message, fields))

    def error(self, message: str = "", **fields) -> None:
        _logger.error(_fmt(message, fields))

    def debug(self, message: str = "", **fields) -> None:
        _logger.debug(_fmt(message, fields))


logger = Logger()
