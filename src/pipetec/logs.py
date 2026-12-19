"""Structured JSON logging where every record carries the run identifier."""

import json
import logging
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import TextIO

# Field names that suggest a credential. Values under these keys are replaced
# before the record is written, as a last line of defense: callers still must
# not pass secrets to the logger.
_SENSITIVE_KEY_PARTS = ("token", "secret", "password", "credential", "api_key", "private_key")
_REDACTED = "[redacted]"


def new_run_id() -> str:
    return uuid.uuid4().hex


def _is_sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def _redact(fields: Mapping[str, object]) -> dict[str, object]:
    return {key: _REDACTED if _is_sensitive(key) else value for key, value in fields.items()}


class JsonFormatter(logging.Formatter):
    def __init__(self, run_id: str) -> None:
        super().__init__()
        self._run_id = run_id

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "run_id": self._run_id,
            "message": record.getMessage(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, Mapping):
            entry["fields"] = _redact(fields)
        if record.exc_info and record.exc_info[0] is not None:
            # Only the exception class: tracebacks and messages can carry data values.
            entry["exception"] = record.exc_info[0].__name__
        return json.dumps(entry, ensure_ascii=False, default=str)


def configure_logging(level: str, run_id: str, stream: TextIO | None = None) -> None:
    """Replace the root handlers with a single JSON handler."""
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter(run_id))
    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)
