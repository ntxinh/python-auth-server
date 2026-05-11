import logging
import sys
from pathlib import Path

from loguru import logger as loguru_logger


def configure_loguru(*, env: str, level: str) -> None:
    loguru_logger.remove()
    loguru_logger.add(
        sys.stdout,
        level=level,
        format="{message}",
        enqueue=False,
        backtrace=False,
        diagnose=False,
    )
    if env == "dev":
        Path("logs").mkdir(exist_ok=True)
        loguru_logger.add(
            "logs/app.log",
            level=level,
            rotation="10 MB",
            retention=5,
            format="{message}",
            enqueue=False,
        )


class LoguruHandler(logging.Handler):
    """Stdlib logging handler that forwards records to loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = loguru_logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        depth = 6
        loguru_logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )
