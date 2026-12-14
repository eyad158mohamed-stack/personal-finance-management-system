"""Request ID context (D6 §6, NFR-OBS-01).

The ID lives in a ContextVar so that log lines and error handlers can read it without it being
passed around. The middleware in `app.core.http` sets it for each request.
"""

import re
import uuid
from contextvars import ContextVar, Token

# D6 §6. No CR, LF, quotes or spaces, so an accepted ID cannot forge a log line or a header.
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")

_request_id: ContextVar[str | None] = ContextVar("pfms_request_id", default=None)


def current_request_id() -> str | None:
    """The ID of the request being handled, or None outside a request."""
    return _request_id.get()


def bind_request_id(request_id: str) -> Token[str | None]:
    return _request_id.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    _request_id.reset(token)


def resolve_request_id(incoming: list[bytes]) -> str:
    """Keep one valid incoming X-Request-ID value; otherwise generate a UUID4.

    Several X-Request-ID headers are ambiguous, so they are replaced like an invalid one. The
    rejected value is never returned or logged.
    """
    if len(incoming) == 1:
        candidate = incoming[0].decode("latin-1")
        if _VALID_REQUEST_ID.fullmatch(candidate):
            return candidate
    return str(uuid.uuid4())
