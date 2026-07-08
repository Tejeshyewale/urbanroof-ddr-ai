"""
Centralized logging for DDR AI System.

Provides:
- Console + file logging
- Structured log format with timestamps, module names, levels
- Log directory auto-creation
- Named loggers per module
- Configurable log level

Usage:
    from app.utils.logger import get_logger, configure_root_logger

    configure_root_logger(level="INFO", log_file="logs/app.log")
    logger = get_logger(__name__)
    logger.info("PDF opened: %s", filename)
"""

import logging
import sys
from pathlib import Path
from typing import Optional


_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-30s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_root_configured = False


def configure_root_logger(
    level: str = "INFO",
    log_file: Optional[str] = None,
) -> None:
    """
    Configure the root logger with console and optional file handlers.

    Call this once at application startup (e.g., in main.py or pipeline).
    Subsequent calls are safe — handlers are not duplicated.

    Args:
        level: Logging level string: 'DEBUG', 'INFO', 'WARNING', 'ERROR'.
        log_file: Optional path to log file. Directory is created if absent.
    """
    global _root_configured

    root_logger = logging.getLogger()
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    # Avoid adding duplicate handlers
    if root_logger.handlers:
        root_logger.setLevel(numeric_level)
        for handler in root_logger.handlers:
            handler.setLevel(numeric_level)
        return

    root_logger.setLevel(numeric_level)
    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # File handler
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = logging.FileHandler(str(log_path), encoding="utf-8")
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

    _root_configured = True


def get_logger(name: str) -> logging.Logger:
    """
    Get a named logger.

    If root logger is not yet configured, applies minimal default config
    so logs are visible even in test environments.

    Args:
        name: Logger name (typically __name__ or class name).

    Returns:
        logging.Logger: Named logger instance.
    """
    if not _root_configured and not logging.getLogger().handlers:
        configure_root_logger(level="INFO")

    return logging.getLogger(name)
