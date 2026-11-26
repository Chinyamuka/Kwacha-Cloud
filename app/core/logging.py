"""Structured logging configuration.

JSON-shaped log lines are greppable and machine-parseable, which matters
when debugging at 2 a.m. or filtering logs in a report.
"""

import logging
import sys

from app.core.config import settings

LOG_FORMAT = (
    '{"time":"%(asctime)s","level":"%(levelname)s",'
    '"logger":"%(name)s","message":"%(message)s"}'
)


def configure_logging() -> None:
    """Configure the root logger once, at application startup."""
    logging.basicConfig(
        level=settings.log_level,
        format=LOG_FORMAT,
        stream=sys.stdout,
        force=True,
    )
