"""Structured logging setup.

Call `configure_logging()` once at process start (API startup, scripts, tests).
When `log_json` is enabled, every record is emitted as a single-line JSON object
so logs are greppable and ingestible by log aggregators. Otherwise a readable
console format is used for local development.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime

from rag.config import get_settings


class JsonFormatter(logging.Formatter):
    """Minimal dependency-free JSON log formatter."""

    _RESERVED = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys()) | {
        "message",
        "asctime",
        "taskName",
    }

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        # Promote any structured `extra={...}` fields into the JSON object.
        for key, value in record.__dict__.items():
            if key not in self._RESERVED and not key.startswith("_"):
                payload[key] = value
        return json.dumps(payload, default=str)


def configure_logging() -> None:
    """Configure the root logger from settings. Idempotent."""
    settings = get_settings()
    root = logging.getLogger()
    root.setLevel(settings.log_level)

    # Remove pre-existing handlers so repeated calls don't duplicate output.
    for handler in list(root.handlers):
        root.removeHandler(handler)

    handler = logging.StreamHandler(stream=sys.stdout)
    if settings.log_json:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-8s %(name)s | %(message)s")
        )
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Convenience accessor for a named module logger."""
    return logging.getLogger(name)
