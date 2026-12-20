"""
CLIPTORA - Manual application logging.

Laravel-style logging:

    Log.debug("Debug message")
    Log.info("Information")
    Log.warning("Warning message")
    Log.error("Error message")

Output:
    storage/logs/cliptora.log

No automatic HTTP logging.
No automatic exception logging.
No automatic Uvicorn logging.
No automatic startup logging.
No log rotation.
"""

from __future__ import annotations

import json
import logging
import os
import threading

from pathlib import Path
from typing import Any


LOGGER_NAME = "cliptora.manual"

_handler: logging.FileHandler | None = None
_handler_path: Path | None = None

_lock = threading.RLock()


# ==================================================
# LOG PATH
# ==================================================

def _configured_level() -> int:
    from app.core.Config import settings

    raw = os.getenv("LOG_LEVEL", "").strip().lower() or settings().log_level
    return {
        "debug": logging.DEBUG,
        "info": logging.INFO,
        "warning": logging.WARNING,
        "error": logging.ERROR,
        "critical": logging.CRITICAL,
    }.get(raw, logging.DEBUG)


def log_path() -> Path:
    from app.core.Config import settings

    override = (
        os.getenv("LOG_FILE", "").strip()
        or os.getenv("CLIPTORA_LOG_FILE", "").strip()
        or settings().log_file.strip()
    )

    if override:
        return Path(
            override
        ).expanduser().resolve()

    from app.services.storage.StorageManager import Storage

    return Storage.disk("logs").path("cliptora.log")


# ==================================================
# LOGGER
# ==================================================

logger = logging.getLogger(LOGGER_NAME)

logger.setLevel(logging.DEBUG)

# Never propagate manual logs to root or Uvicorn.
logger.propagate = False


def _formatter() -> logging.Formatter:

    return logging.Formatter(
        fmt=(
            "[%(asctime)s] "
            "%(levelname)-8s: "
            "%(message)s"
        ),
        datefmt="%Y-%m-%d %H:%M:%S",
    )


# ==================================================
# CONFIGURATION
# ==================================================

def configure_logging() -> Path:

    global _handler
    global _handler_path

    with _lock:

        path = log_path()
        level = _configured_level()
        logger.setLevel(level)

        if (
            _handler is not None
            and _handler_path == path
        ):
            _handler.setLevel(level)
            return path

        if _handler is not None:

            logger.removeHandler(_handler)

            _handler.close()

            _handler = None

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        handler = logging.FileHandler(
            filename=path,
            mode="a",
            encoding="utf-8",
            delay=True,
        )

        handler.setLevel(level)

        handler.setFormatter(
            _formatter()
        )

        logger.addHandler(handler)

        _handler = handler
        _handler_path = path

        return path


def install_cliptora_logging(
    app: Any = None,
) -> Path:

    """
    Backward-compatible initialization.

    Does not install middleware.
    Does not install exception hooks.
    Does not write startup messages.
    """

    return configure_logging()


# ==================================================
# SERIALIZATION
# ==================================================

def _serialize(value: Any) -> str:

    if isinstance(value, str):
        return value

    try:

        return json.dumps(
            value,
            ensure_ascii=False,
            default=str,
            indent=2,
        )

    except (TypeError, ValueError):

        return str(value)


# ==================================================
# LARAVEL STYLE LOG CLASS
# ==================================================

class Log:

    @staticmethod
    def _write(
        level: int,
        message: Any,
        context: Any = None,
        *,
        exc_info: bool = False,
    ) -> None:

        with _lock:

            configure_logging()

            text = _serialize(message)

            if context is not None:

                text += (
                    "\n"
                    + _serialize(context)
                )

            logger.log(
                level,
                text,
                exc_info=exc_info,
            )

    # ----------------------------------------------
    # DEBUG
    # ----------------------------------------------

    @staticmethod
    def debug(message: Any, context: Any = None):

        Log._write(
            logging.DEBUG,
            message,
            context,
        )

    # ----------------------------------------------
    # INFO
    # ----------------------------------------------

    @staticmethod
    def info(message: Any, context: Any = None):

        Log._write(
            logging.INFO,
            message,
            context,
        )

    # ----------------------------------------------
    # WARNING
    # ----------------------------------------------

    @staticmethod
    def warning(message: Any, context: Any = None):

        Log._write(
            logging.WARNING,
            message,
            context,
        )

    # ----------------------------------------------
    # ERROR
    # ----------------------------------------------

    @staticmethod
    def error(message: Any, context: Any = None):

        Log._write(
            logging.ERROR,
            message,
            context,
        )

    # ----------------------------------------------
    # CRITICAL
    # ----------------------------------------------

    @staticmethod
    def critical(message: Any, context: Any = None):

        Log._write(
            logging.CRITICAL,
            message,
            context,
        )

    # ----------------------------------------------
    # EXCEPTION WITH TRACEBACK
    # ----------------------------------------------

    @staticmethod
    def exception(message: Any, context: Any = None):

        Log._write(
            logging.ERROR,
            message,
            context,
            exc_info=True,
        )

    # ----------------------------------------------
    # CUSTOM LEVEL
    # ----------------------------------------------

    @staticmethod
    def log(
        level: str | int,
        message: Any,
        context: Any = None,
    ):

        if isinstance(level, str):

            levels = {
                "debug": logging.DEBUG,
                "info": logging.INFO,
                "warning": logging.WARNING,
                "error": logging.ERROR,
                "critical": logging.CRITICAL,
            }

            level = levels.get(
                level.lower()
            )

        if not isinstance(level, int):

            raise ValueError(
                "Invalid log level"
            )

        Log._write(
            level,
            message,
            context,
        )

    # ----------------------------------------------
    # CLEAR LOG
    # ----------------------------------------------

    @staticmethod
    def clear():

        global _handler
        global _handler_path

        with _lock:

            if _handler is not None:

                logger.removeHandler(
                    _handler
                )

                _handler.close()

                _handler = None
                _handler_path = None

            path = log_path()

            if path.exists():

                path.write_text(
                    "",
                    encoding="utf-8",
                )

            configure_logging()

    # ----------------------------------------------
    # GET LOG PATH
    # ----------------------------------------------

    @staticmethod
    def path() -> Path:

        return log_path()

    # ----------------------------------------------
    # GET LOG SIZE
    # ----------------------------------------------

    @staticmethod
    def size() -> int:

        path = log_path()

        return (
            path.stat().st_size
            if path.exists()
            else 0
        )