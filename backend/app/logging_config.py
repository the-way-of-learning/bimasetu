"""Process-wide logging setup: one format, one level, request IDs everywhere.

Why this module exists: before it, each module logged through whatever
`basicConfig` happened to set up, uvicorn used its own format, and nothing tied
a log line to the HTTP request that caused it. Now:

  * `configure_logging()` is called once, at app creation. It sets the level
    and format for the app AND for uvicorn's loggers, so every line looks the
    same.
  * `LOG_FORMAT=text` (default) prints readable lines for a terminal;
    `LOG_FORMAT=json` prints one JSON object per line for log collectors
    (Google Cloud Logging, Loki, ELK). `severity` is set so Cloud Logging
    picks up the level.
  * Every record carries `request_id` from a context variable set by
    `app/api/middleware.py`, so all lines of one request can be grouped.

What it must never do: log secrets or customer PII. Code passes IDs and
counts to the logger, never API keys, names, phone numbers, transcripts or
audio. This module does not try to scrub messages; the rule is enforced in
code review (see CONTRIBUTING.md).
"""

from __future__ import annotations

import contextvars
import json
import logging
import logging.config
from datetime import UTC, datetime
from typing import Any

#: The current request's ID ("-" outside a request). Set by the middleware.
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default="-"
)

_TEXT_FORMAT = (
    "%(asctime)s %(levelname)-7s [%(request_id)s] %(name)s: %(message)s"
)

# Attributes every LogRecord has; anything else was passed via `extra=`.
_STANDARD_ATTRS = frozenset(
    logging.LogRecord("", 0, "", 0, "", None, None).__dict__
) | {"message", "asctime", "request_id"}


class RequestIdFilter(logging.Filter):
    """Copies the current request ID onto every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Adds `record.request_id`; never drops a record."""
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    """Formats a record as a single-line JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        """Returns the record as JSON, including `extra=` fields."""
        payload: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_ATTRS and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO", fmt: str = "text") -> None:
    """Configures the root, app and uvicorn loggers.

    Safe to call more than once (tests create several apps); the last call
    wins.

    Args:
        level: Minimum level name, e.g. "INFO" or "DEBUG".
        fmt: "text" for terminals, "json" for log collectors.
    """
    level = level.upper()
    formatter: dict[str, Any] = (
        {"()": JsonFormatter}
        if fmt == "json"
        else {"format": _TEXT_FORMAT, "datefmt": "%Y-%m-%dT%H:%M:%S%z"}
    )
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {"request_id": {"()": RequestIdFilter}},
            "formatters": {"default": formatter},
            "handlers": {
                "stdout": {
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stdout",
                    "formatter": "default",
                    "filters": ["request_id"],
                }
            },
            "root": {"level": level, "handlers": ["stdout"]},
            "loggers": {
                # uvicorn's own handlers are replaced so its lines share our
                # format. Its per-request access log is turned off: the
                # middleware writes one richer line per request instead.
                "uvicorn": {"level": level, "handlers": [], "propagate": True},
                "uvicorn.error": {
                    "level": level,
                    "handlers": [],
                    "propagate": True,
                },
                "uvicorn.access": {
                    "level": "WARNING",
                    "handlers": [],
                    "propagate": True,
                },
                # Third-party chatter stays at WARNING unless debugging.
                "httpx": {"level": "WARNING"},
                "httpx2": {"level": "WARNING"},
                "httpcore": {"level": "WARNING"},
                "google_genai": {"level": "WARNING"},
                "websockets": {"level": "WARNING"},
            },
        }
    )
