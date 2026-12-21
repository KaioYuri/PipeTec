"""Structured JSON logging where every record carries the run identifier."""

import hashlib
import json
import logging
import re
import sys
import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TextIO

# Redaction is a last line of defense: callers still must not pass secrets to the logger.
# Structured fields use an allow list (only known names show their value) and text passes
# through pattern redaction for known secret formats, including the message itself.
_REDACTED = "[redacted]"
_FORMAT_ERROR_MESSAGE = "[log message could not be formatted]"
_MAX_DEPTH = 5
_DEPTH_EXCEEDED = "[max depth exceeded]"

# Field names whose values may appear in logs. Anything else keeps its key and loses its
# value. Add a name here only when a log call needs it and the value cannot be sensitive.
_ALLOWED_FIELDS = frozenset(
    {
        "source",
        "file_name",
        "sha256",
        "rows",
        "row_count",
        "attempts",
        "duration_ms",
        "status",
        "reason_code",
        "quarantined",
        "table",
        "window_start",
        "window_end",
        "environment",
    }
)
# Keys can come from untrusted data (column names), so only plain identifiers are logged.
_VALID_KEY = re.compile(r"[a-z][a-z0-9_]{0,63}")

# All patterns have bounded or linear matching and no nested quantifiers.
_OPAQUE_CHARS = r"A-Za-z0-9._~+/\-"
_SECRET_VALUE_PATTERNS = (
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bdapi[0-9a-f]{32}(?:-\d+)?"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"),
    # A bearer credential is long and has a digit, a separator or a lower-to-upper change;
    # this keeps ordinary prose such as "bearer of bad news" untouched.
    re.compile(
        rf"\b(?i:bearer)\s+(?=[{_OPAQUE_CHARS}]{{0,2048}}?(?:[0-9._~+/\-]|[a-z][A-Z]))"
        rf"[{_OPAQUE_CHARS}]{{16,2048}}=*"
    ),
    re.compile(
        r"\b(?i:basic)\s+(?=[A-Za-z0-9+/]{0,2048}?(?:[0-9+/]|[a-z][A-Z]))"
        r"[A-Za-z0-9+/]{8,2048}={0,2}"
    ),
    re.compile(
        r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----.*?(?:-----END [A-Z ]{0,30}PRIVATE KEY-----|\Z)",
        re.DOTALL,
    ),
)
_URL_CREDENTIALS = re.compile(
    r"(\b[A-Za-z][A-Za-z0-9+.\-]{1,20}://)[^/\s:@]{1,256}:[^/\s@]{1,256}@"
)
_URL_SECRET_PARAM = re.compile(
    r"([?&](?:key|api_key|apikey|token|access_token|sig|signature)=)[^&\s#]+", re.IGNORECASE
)
# Libraries that log full request URLs at INFO, and URLs may carry keys.
_NOISY_LOGGERS = ("httpx", "httpcore", "urllib3")
# Only these exact types are formatted into messages; anything else could expose data
# through its own __str__.
_PLAIN_TYPES = frozenset({str, int, float, bool, type(None), Decimal, datetime, date})


def new_run_id() -> str:
    return uuid.uuid4().hex


def redact_text(text: str) -> str:
    for pattern in _SECRET_VALUE_PATTERNS:
        text = pattern.sub(_REDACTED, text)
    text = _URL_CREDENTIALS.sub(rf"\1{_REDACTED}@", text)
    return _URL_SECRET_PARAM.sub(rf"\1{_REDACTED}", text)


def _field_name(key: object) -> str:
    name = key if isinstance(key, str) else type(key).__name__
    if _VALID_KEY.fullmatch(name):
        return name
    digest = hashlib.sha256(name.encode("utf-8", errors="replace")).hexdigest()[:8]
    return f"<invalid_key:{digest}>"


def _redact_value(value: object, depth: int = 0) -> object:
    if depth > _MAX_DEPTH:
        return _DEPTH_EXCEEDED
    if isinstance(value, Mapping):
        return {
            name: _redact_value(item, depth + 1) if name in _ALLOWED_FIELDS else _REDACTED
            for key, item in value.items()
            for name in (_field_name(key),)
        }
    if isinstance(value, list | tuple | set | frozenset):
        return [_redact_value(item, depth + 1) for item in value]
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


def _plain_arg(arg: object) -> object:
    return arg if type(arg) in _PLAIN_TYPES else f"<{type(arg).__name__}>"


def _format_message(record: logging.LogRecord) -> str:
    template = record.msg if isinstance(record.msg, str) else f"<{type(record.msg).__name__}>"
    args = record.args
    if isinstance(args, tuple):
        args = tuple(_plain_arg(arg) for arg in args)
    elif isinstance(args, Mapping):
        args = {key: _plain_arg(arg) for key, arg in args.items()}
    try:
        text = template % args if args else template
    except (TypeError, ValueError, KeyError, IndexError, OverflowError):
        # The template and arguments may hold data, so none of it goes to the output.
        return _FORMAT_ERROR_MESSAGE
    return redact_text(text)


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
            "message": _format_message(record),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, Mapping):
            entry["fields"] = _redact_value(fields)
        if record.exc_info and record.exc_info[0] is not None:
            # Only the exception class: tracebacks and messages can carry data values.
            entry["exception"] = record.exc_info[0].__name__
        return json.dumps(entry, ensure_ascii=False)


class _SafeStreamHandler(logging.StreamHandler[TextIO]):
    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802 - stdlib name
        # The default prints the raw message and arguments to stderr.
        sys.stderr.write("logging error: a log record could not be written\n")


def configure_logging(level: str, run_id: str, stream: TextIO | None = None) -> None:
    """Replace the root handlers with a single JSON handler."""
    handler = _SafeStreamHandler(stream)
    handler.setFormatter(JsonFormatter(run_id))
    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)
    for name in _NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
