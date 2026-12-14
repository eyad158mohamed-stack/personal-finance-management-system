"""JSON logging and redaction (D6 §7, NFR-OBS-02)."""

import json
import logging
import sys
from datetime import datetime

import pytest

from app.core.logging import REDACTED, JsonFormatter, configure_logging, redact, safe_traceback
from app.core.request_id import bind_request_id, reset_request_id

pytestmark = pytest.mark.unit


def record(
    msg: str = "some.event", level: int = logging.INFO, extra: dict[str, object] | None = None
) -> logging.LogRecord:
    log_record = logging.LogRecord("app.test", level, __file__, 1, msg, None, None)
    for key, value in (extra or {}).items():
        setattr(log_record, key, value)
    return log_record


def formatted(log_record: logging.LogRecord) -> dict[str, object]:
    output = JsonFormatter().format(log_record)
    assert "\n" not in output  # one line per event
    parsed: dict[str, object] = json.loads(output)
    return parsed


def test_line_has_the_required_fields() -> None:
    entry = formatted(record("db.conflict", logging.WARNING, {"sqlstate": "40P01"}))

    assert entry["event"] == "db.conflict"
    assert entry["level"] == "WARNING"
    assert entry["logger"] == "app.test"
    assert entry["request_id"] is None
    assert entry["sqlstate"] == "40P01"


def test_timestamp_is_utc_rfc3339_with_z() -> None:
    timestamp = str(formatted(record())["timestamp"])

    assert timestamp.endswith("Z")
    parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    assert parsed.utcoffset() is not None and parsed.utcoffset().total_seconds() == 0  # type: ignore[union-attr]


def test_request_id_comes_from_the_context() -> None:
    token = bind_request_id("req-42")
    try:
        assert formatted(record())["request_id"] == "req-42"
    finally:
        reset_request_id(token)


@pytest.mark.parametrize(
    "field",
    [
        "password",
        "new_password",
        "access_token",
        "refresh_token",
        "client_secret",
        "Authorization",
        "cookie",
        "password_hash",
        "email",
        "user_email",
        "api_key",
        "HMAC_KEY",
    ],
)
def test_sensitive_fields_are_redacted(field: str) -> None:
    entry = formatted(record(extra={field: "s3cret-value"}))

    assert entry[field] == REDACTED
    assert "s3cret-value" not in json.dumps(entry)


def test_nested_values_are_redacted() -> None:
    value = {"user": {"id": 7, "email": "a@example.com"}, "items": [{"token": "t1"}, {"ok": 1}]}

    assert redact(value) == {
        "user": {"id": 7, "email": REDACTED},
        "items": [{"token": REDACTED}, {"ok": 1}],
    }


def test_non_sensitive_fields_are_kept() -> None:
    entry = formatted(record(extra={"route": "/health/ready", "status": 200, "duration_ms": 1.5}))

    assert (entry["route"], entry["status"], entry["duration_ms"]) == ("/health/ready", 200, 1.5)


def test_exception_adds_type_and_stack() -> None:
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        log_record = record("unhandled_exception", logging.ERROR)
        log_record.exc_info = sys.exc_info()

    entry = formatted(log_record)

    assert entry["exc_type"] == "RuntimeError"
    assert "Traceback" in str(entry["stack"])


def test_unserialisable_value_is_written_as_text() -> None:
    assert str(formatted(record(extra={"thing": object()}))["thing"]).startswith("<object")


def test_configure_logging_is_idempotent_and_keeps_other_handlers() -> None:
    root = logging.getLogger()
    other = logging.NullHandler()
    root.addHandler(other)
    try:
        configure_logging("INFO")
        configure_logging("WARNING")

        ours = [
            handler for handler in root.handlers if getattr(handler, "_pfms_json_handler", False)
        ]
        assert len(ours) == 1
        assert other in root.handlers
        assert root.level == logging.WARNING
    finally:
        root.removeHandler(other)
        configure_logging("INFO")


def test_uvicorn_loggers_go_through_the_json_handler_and_access_log_is_off() -> None:
    configure_logging("INFO")

    assert logging.getLogger("uvicorn.error").propagate is True
    assert logging.getLogger("uvicorn.error").handlers == []
    assert logging.getLogger("uvicorn.access").disabled is True


def test_level_filtering(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("WARNING")
    try:
        logging.getLogger("app.test").info("quiet.event")
        logging.getLogger("app.test").warning("loud.event")
    finally:
        configure_logging("INFO")

    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [line["event"] for line in lines] == ["loud.event"]


def test_uvicorn_color_message_is_dropped() -> None:
    entry = formatted(record("Started", extra={"color_message": "\x1b[36mStarted\x1b[0m"}))

    assert "color_message" not in entry


SECRET = "postgresql://user:pw_s3cret@db/x"  # noqa: S105 - a fake value to detect leaks


def raised(exc: BaseException) -> BaseException:
    try:
        raise exc
    except BaseException as caught:
        return caught


def test_exception_message_is_never_logged() -> None:
    log_record = record("unhandled_exception", logging.ERROR)
    error = raised(RuntimeError(SECRET))
    log_record.exc_info = (type(error), error, error.__traceback__)

    entry = formatted(log_record)

    assert entry["exc_type"] == "RuntimeError"
    assert "in raised" in str(entry["stack"])
    assert SECRET not in json.dumps(entry)


def test_chained_exceptions_keep_types_and_drop_messages() -> None:
    def failing() -> None:
        try:
            raise KeyError(SECRET)
        except KeyError:
            raise ValueError(SECRET)  # noqa: B904 - implicit context is what is tested

    def wrapped() -> None:
        try:
            failing()
        except ValueError as exc:
            raise RuntimeError(SECRET) from exc

    error = raised_from(wrapped)
    stack = safe_traceback(error)

    assert stack.index("KeyError") < stack.index("ValueError") < stack.index("RuntimeError")
    assert stack.count("--- which led to ---") == 2
    assert SECRET not in stack


def raised_from(function: object) -> BaseException:
    try:
        function()  # type: ignore[operator]
    except BaseException as caught:
        return caught
    raise AssertionError("no exception")


def test_suppressed_context_is_left_out() -> None:
    def failing() -> None:
        try:
            raise KeyError(SECRET)
        except KeyError:
            raise ValueError(SECRET) from None

    stack = safe_traceback(raised_from(failing))

    assert "KeyError" not in stack
    assert "ValueError" in stack


def test_exception_group_members_are_named_without_messages() -> None:
    error = raised(ExceptionGroup("group " + SECRET, [OSError(SECRET), KeyError(SECRET)]))

    stack = safe_traceback(error)

    assert "ExceptionGroup [members: OSError, KeyError]" in stack
    assert SECRET not in stack


def test_cyclic_chain_terminates() -> None:
    first = raised(KeyError(SECRET))
    second = raised(ValueError(SECRET))
    first.__context__ = second
    second.__context__ = first

    assert SECRET not in safe_traceback(second)


def test_library_exception_types_are_qualified() -> None:
    error = raised(json.JSONDecodeError(SECRET, "{}", 0))

    assert "json.decoder.JSONDecodeError" in safe_traceback(error)
