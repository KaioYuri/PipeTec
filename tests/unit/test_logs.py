import io
import json
import logging
from collections.abc import Iterator

import pytest

from pipetec.logs import configure_logging, new_run_id

pytestmark = pytest.mark.unit


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    root = logging.getLogger()
    saved_handlers, saved_level = list(root.handlers), root.level
    stream = io.StringIO()
    configure_logging("INFO", run_id="run-123", stream=stream)
    yield stream
    for handler in list(root.handlers):
        root.removeHandler(handler)
    for handler in saved_handlers:
        root.addHandler(handler)
    root.setLevel(saved_level)


def _records(stream: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_each_record_is_json_with_run_id(log_stream: io.StringIO) -> None:
    logging.getLogger("pipetec.ingestion").info("file received", extra={"fields": {"rows": 3}})

    (record,) = _records(log_stream)
    assert record["run_id"] == "run-123"
    assert record["level"] == "INFO"
    assert record["logger"] == "pipetec.ingestion"
    assert record["message"] == "file received"
    assert record["fields"] == {"rows": 3}
    assert str(record["timestamp"]).endswith("+00:00")


def test_sensitive_keys_are_redacted_at_any_depth(log_stream: io.StringIO) -> None:
    fields = {
        "databricks_token": "dapi-secret",
        "Api-Key": "k1",
        "request": {"headers": {"Authorization": "abc"}, "attempts": [{"pat": "p1"}]},
        "path": "/Volumes/raw/orders",
        "rows": 1,
    }
    logging.getLogger("pipetec").info("auth", extra={"fields": fields})

    (record,) = _records(log_stream)
    assert record["fields"] == {
        "databricks_token": "[redacted]",
        "Api-Key": "[redacted]",
        "request": {
            "headers": {"Authorization": "[redacted]"},
            "attempts": [{"pat": "[redacted]"}],
        },
        "path": "/Volumes/raw/orders",
        "rows": 1,
    }


@pytest.mark.parametrize(
    "secret",
    [
        "ghp_" + "a" * 36,
        "github_pat_" + "b" * 40,
        "dapi" + "0" * 32,
        "AIza" + "c" * 35,
        "Bearer eyJhbGciOi.payload.sig",
    ],
)
def test_known_secret_formats_are_redacted_in_message_and_values(
    log_stream: io.StringIO, secret: str
) -> None:
    logging.getLogger("pipetec").info("calling with %s", secret, extra={"fields": {"note": secret}})

    assert secret not in log_stream.getvalue()
    (record,) = _records(log_stream)
    assert record["message"] == "calling with [redacted]"


def test_secret_url_parameters_are_redacted(log_stream: io.StringIO) -> None:
    logging.getLogger("pipetec").warning("GET https://api.example.com/v1?key=abc123&page=2")

    (record,) = _records(log_stream)
    assert record["message"] == "GET https://api.example.com/v1?key=[redacted]&page=2"


def test_unknown_objects_are_not_stringified(log_stream: io.StringIO) -> None:
    class Client:
        def __str__(self) -> str:
            return "client with password=hunter2"

    logging.getLogger("pipetec").info("ready", extra={"fields": {"client": Client()}})

    (record,) = _records(log_stream)
    assert record["fields"] == {"client": "<Client>"}


def test_noisy_http_loggers_are_raised_to_warning(log_stream: io.StringIO) -> None:
    logging.getLogger("httpx").info("GET https://example.com")

    assert logging.getLogger("httpx").level == logging.WARNING
    assert log_stream.getvalue() == ""


def test_exception_logs_class_without_message(log_stream: io.StringIO) -> None:
    try:
        raise ValueError("amount=123.45 for customer 42")
    except ValueError:
        logging.getLogger("pipetec").exception("load failed")

    (record,) = _records(log_stream)
    assert record["exception"] == "ValueError"
    assert "123.45" not in log_stream.getvalue()


def test_records_below_level_are_dropped(log_stream: io.StringIO) -> None:
    logging.getLogger("pipetec").debug("noise")

    assert log_stream.getvalue() == ""


def test_run_ids_are_unique() -> None:
    assert new_run_id() != new_run_id()
