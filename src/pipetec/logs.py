"""Structured JSON logging where every record carries the run identifier."""

import json
import logging
import re
import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TextIO

# Redaction is a last line of defense: callers still must not pass secrets to the
# logger. It covers credential-like keys at any depth and known secret formats in
# any string, including the message itself.
_REDACTED = "[redacted]"
_SENSITIVE_KEY_PARTS = (
    "token",
    "secret",
    "password",
    "passwd",
    "credential",
    "apikey",
    "privatekey",
    "authorization",
    "cookie",
    "session",
)
# Short names are matched exactly, because as substrings they hit "path" or "author".
_SENSITIVE_KEYS_EXACT = frozenset({"auth", "pat", "dsn", "key"})
_SECRET_VALUE_PATTERNS = (
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bdapi[0-9a-f]{32}(?:-\d+)?"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/\-]+=*", re.IGNORECASE),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.DOTALL),
)
_URL_SECRET_PARAM = re.compile(
    r"([?&](?:key|api_key|apikey|token|access_token|sig|signature)=)[^&\s#]+", re.IGNORECASE
)
# Libraries that log full request URLs at INFO, and URLs may carry keys.
_NOISY_LOGGERS = ("httpx", "httpcore", "urllib3")


def new_run_id() -> str:
    return uuid.uuid4().hex


def _is_sensitive_key(key: str) -> bool:
    compact = key.lower().replace("_", "").replace("-", "")
    return compact in _SENSITIVE_KEYS_EXACT or any(
        part in compact for part in _SENSITIVE_KEY_PARTS
    )


def redact_text(text: str) -> str:
    for pattern in _SECRET_VALUE_PATTERNS:
        text = pattern.sub(_REDACTED, text)
    return _URL_SECRET_PARAM.sub(rf"\1{_REDACTED}", text)


def _redact_value(value: object) -> object:
    if isinstance(value, Mapping):
        return {
            str(key): _REDACTED if _is_sensitive_key(str(key)) else _redact_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple | set | frozenset):
        return [_redact_value(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    # Unknown objects are not stringified: their __str__ may expose data or secrets.
    return f"<{type(value).__name__}>"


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
            "message": redact_text(record.getMessage()),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, Mapping):
            entry["fields"] = _redact_value(fields)
        if record.exc_info and record.exc_info[0] is not None:
            # Only the exception class: tracebacks and messages can carry data values.
            entry["exception"] = record.exc_info[0].__name__
        return json.dumps(entry, ensure_ascii=False)


def configure_logging(level: str, run_id: str, stream: TextIO | None = None) -> None:
    """Replace the root handlers with a single JSON handler."""
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter(run_id))
    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)
    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
