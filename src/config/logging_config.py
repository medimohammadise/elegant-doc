"""Structured logging configuration for the portal."""

from __future__ import annotations

import logging
import os
import sys
from typing import Any


_CONFIGURED = False


def configure_logging() -> None:
    """Configure root logger with JSON-style structured output.

    Call once at application startup. Safe to call multiple times (idempotent).
    """
    global _CONFIGURED
    if _CONFIGURED:
        return

    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_StructuredFormatter())

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(handler)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a named logger, ensuring logging is configured first."""
    configure_logging()
    return logging.getLogger(name)


class _StructuredFormatter(logging.Formatter):
    """Formats log records as key=value pairs for easy grep/parsing."""

    def format(self, record: logging.LogRecord) -> str:
        parts: list[str] = [
            f"level={record.levelname}",
            f"logger={record.name}",
            f"msg={record.getMessage()!r}",
        ]
        # Include any extra fields passed via the `extra` kwarg
        standard_keys = {
            "name", "msg", "args", "levelname", "levelno", "pathname",
            "filename", "module", "exc_info", "exc_text", "stack_info",
            "lineno", "funcName", "created", "msecs", "relativeCreated",
            "thread", "threadName", "processName", "process", "message",
            "taskName",
        }
        extra: dict[str, Any] = {
            k: v for k, v in record.__dict__.items() if k not in standard_keys
        }
        for key, value in extra.items():
            parts.append(f"{key}={value!r}")

        if record.exc_info:
            parts.append(f"exc={self.formatException(record.exc_info)!r}")

        return " ".join(parts)


# --- Shared exception types ---

class PortalError(Exception):
    """Base class for all portal errors."""


class SyncError(PortalError):
    """Raised when a git clone/pull operation fails."""


class BuildError(PortalError):
    """Raised when an mkdocs build fails."""


class WebhookError(PortalError):
    """Raised for webhook processing errors."""
