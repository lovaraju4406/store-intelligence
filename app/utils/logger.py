"""
Structured JSON logger — all logs are in JSON format so they can
be parsed by log aggregation tools (Datadog, CloudWatch, etc.)

Usage:
    from app.utils.logger import get_logger
    logger = get_logger(__name__)
    logger.info("Person entered", extra={"person_id": 5, "zone": "entrance"})
"""

import logging
import sys
from pythonjsonlogger import jsonlogger
from app.config import get_settings

settings = get_settings()


def get_logger(name: str) -> logging.Logger:
    """Get a named logger with JSON formatting."""
    logger = logging.getLogger(name)

    # Avoid adding duplicate handlers
    if logger.handlers:
        return logger

    logger.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))

    # ── Console handler (stdout) ──
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))

    # JSON format: timestamp + level + name + message + any extra fields
    formatter = jsonlogger.JsonFormatter(
        fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # Don't propagate to root logger (avoids double logging)
    logger.propagate = False

    return logger