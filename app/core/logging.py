"""Structured logging (D6 §7, DR-36: standard logging with a JSON formatter).

Every record becomes one JSON object on stdout: `timestamp` (UTC, RFC 3339), `level`, `event`
(the message), `logger`, `request_id`, then the fields passed with `extra=`. Redaction by field
name is a last line of defence; code must not pass secrets in the first place (D6 §12 item 8).
"""

import json
import logging
import sys
import traceback
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from app.core.request_id import current_request_id

REDACTED = "[REDACTED]"

# D6 §7: a field whose name contains one of these is replaced, at any depth.
_SENSITIVE_NAME_PARTS = (
    "password",
    "token",
    "secret",
    "authorization",
    "cookie",
    "hash",
    "email",
    "key",
)

# Attributes every LogRecord has; anything else on a record came from `extra=`.
# `color_message` is uvicorn's ANSI-coloured copy of the message: noise in JSON.
_RECORD_ATTRIBUTES = frozenset(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "taskName",
    "color_message",
}

_HANDLER_MARK = "_pfms_json_handler"


def is_sensitive_name(name: str) -> bool:
    lowered = name.lower()
    return any(part in lowered for part in _SENSITIVE_NAME_PARTS)


def redact(value: Any) -> Any:
    """Replace the value of every sensitive field name, in nested mappings and sequences."""
    if isinstance(value, Mapping):
        return {
            key: REDACTED if is_sensitive_name(str(key)) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple | set | frozenset):
        return [redact(item) for item in value]
    return value


def safe_traceback(exc: BaseException) -> str:
    """The traceback without any exception message.

    Messages are arbitrary text: a database driver quotes row values, a library may include a
    URL with credentials, application code may interpolate personal data. Types and frames
    (file, line, function, source line) are kept, for every exception in the chain (`raise ...
    from`, exceptions raised while handling another) and every member of an exception group.
    """
    chain: list[BaseException] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(current)
        if current.__cause__ is not None:
            current = current.__cause__
        elif not current.__suppress_context__:
            current = current.__context__
        else:
            current = None
    blocks = [_frames_and_type(item) for item in reversed(chain)]
    return "\n--- which led to ---\n".join(blocks)


def _frames_and_type(exc: BaseException) -> str:
    text = "Traceback (most recent call last):\n" + "".join(traceback.format_tb(exc.__traceback__))
    text += _qualified_name(exc)
    if isinstance(exc, BaseExceptionGroup):
        members = ", ".join(_qualified_name(member) for member in exc.exceptions)
        text += f" [members: {members}]"
    return text + "\n"


def _qualified_name(exc: BaseException) -> str:
    kind = type(exc)
    return (
        kind.__qualname__
        if kind.__module__ == "builtins"
        else f"{kind.__module__}.{kind.__qualname__}"
    )


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC)
            .isoformat(timespec="microseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "event": record.getMessage(),
            "logger": record.name,
            "request_id": getattr(record, "request_id", None) or current_request_id(),
        }
        for key, value in vars(record).items():
            if key not in _RECORD_ATTRIBUTES and key not in entry:
                entry[key] = value
        if record.exc_info and record.exc_info[1] is not None:
            entry["exc_type"] = type(record.exc_info[1]).__name__
            entry["stack"] = safe_traceback(record.exc_info[1])
        return json.dumps(redact(entry), default=str, ensure_ascii=False)


class _StdoutHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """Writes to the current sys.stdout, so a replaced stdout (tests, reloads) is followed."""

    def emit(self, record: logging.LogRecord) -> None:
        self.stream = sys.stdout
        super().emit(record)


def configure_logging(level: str) -> None:
    """Route every logger through one JSON handler on stdout. Safe to call more than once.

    Only the handler this function installed is replaced, so handlers added by others (pytest's
    caplog, for example) stay. Uvicorn's loggers propagate to the root logger, and its access
    logger is disabled: it would log the raw URL, query string included (D6 §7, D7 §2).
    """
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_MARK, False):
            root.removeHandler(handler)
    handler = _StdoutHandler()
    handler.setFormatter(JsonFormatter())
    setattr(handler, _HANDLER_MARK, True)
    root.addHandler(handler)
    root.setLevel(level)

    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
        uvicorn_logger.setLevel(logging.NOTSET)
    access_logger = logging.getLogger("uvicorn.access")
    access_logger.handlers.clear()
    access_logger.propagate = False
    access_logger.disabled = True
