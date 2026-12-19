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


def test_sensitive_fields_are_redacted(log_stream: io.StringIO) -> None:
    logging.getLogger("pipetec").info(
        "auth", extra={"fields": {"databricks_token": "dapi-secret", "Api_Key": "k", "rows": 1}}
    )

    (record,) = _records(log_stream)
    assert record["fields"] == {
        "databricks_token": "[redacted]",
        "Api_Key": "[redacted]",
        "rows": 1,
    }
    assert "dapi-secret" not in log_stream.getvalue()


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
