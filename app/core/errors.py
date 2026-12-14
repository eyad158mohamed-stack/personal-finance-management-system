"""Problem Details error handling (ADR-0009, D5 §3 and §4.1, D6 §4.4, §4.6 and §5).

Services raise domain errors and never know about HTTP. The handlers here turn every error,
domain, validation, routing or database, into one RFC 9457 body with media type
`application/problem+json`. A body never carries input values, SQL, a stack trace or a secret:
`detail` is a fixed message per code.
"""

import logging
from collections.abc import Callable, Sequence
from http import HTTPStatus
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"

# RFC 9110 reason phrases where Python's HTTPStatus still has the older RFC 7231 ones.
_TITLES = {413: "Content Too Large", 422: "Unprocessable Content"}

# Fixed details of the D5 §4.1 generic codes raised by core itself.
_DETAILS = {
    "validation_error": "The request contains invalid fields.",
    "not_found": "The requested resource was not found.",
    "method_not_allowed": "The method is not allowed for this resource.",
    "payload_too_large": "The request body is larger than the allowed size.",
    "unsupported_media_type": "Request bodies must be JSON (application/json).",
    "concurrent_modification": (
        "The data was changed by another request. Nothing was written; the request may be retried."
    ),
    "internal_error": "An unexpected error occurred.",
}

# SQLSTATEs of a deadlock and a serialisation failure (DR-03).
_CONFLICT_SQLSTATES = frozenset({"40P01", "40001"})


def title_for(status: int) -> str:
    return _TITLES.get(status) or HTTPStatus(status).phrase


def problem_body(
    status: int, code: str, detail: str, errors: list[dict[str, str]] | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": "about:blank",
        "title": title_for(status),
        "status": status,
        "detail": detail,
        "code": code,
    }
    if errors is not None:
        body["errors"] = errors
    return body


def problem_response(
    status: int,
    code: str,
    detail: str | None = None,
    errors: list[dict[str, str]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        problem_body(status, code, detail or _DETAILS[code], errors),
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


# Domain errors (ADR-0009). Each instance carries its status and D5 code.


class DomainError(Exception):
    status: int = 500
    code: str = "internal_error"
    detail: str = _DETAILS["internal_error"]
    errors: list[dict[str, str]] | None = None  # field-level entries (D5 §3), if any

    def __init__(self, detail: str | None = None, *, code: str | None = None) -> None:
        if code is not None:
            self.code = code
        if detail is not None:
            self.detail = detail
        if not self.code:
            raise TypeError(f"{type(self).__name__} needs a D5 error code")
        super().__init__(self.code)

    def headers(self) -> dict[str, str] | None:
        return None


class NotFound(DomainError):
    status = 404
    code = "not_found"
    detail = _DETAILS["not_found"]


class Conflict(DomainError):
    status = 409
    code = "concurrent_modification"
    detail = _DETAILS["concurrent_modification"]


class BusinessRuleViolation(DomainError):
    """A rule of a feature module; each raise names its D5 §4.2 code."""

    status = 422
    code = ""
    detail = "The request breaks a business rule."


class AggregateOutOfRange(BusinessRuleViolation):
    code = "aggregate_out_of_range"
    detail = "A computed total is outside the supported range."


class AuthenticationFailed(DomainError):
    status = 401
    code = "authentication_failed"
    detail = "Authentication failed."

    def headers(self) -> dict[str, str]:
        return {"WWW-Authenticate": "Bearer"}  # D5 §2.1


class RateLimited(DomainError):
    status = 429
    code = "rate_limited"
    detail = "Too many requests. Retry after the time given in Retry-After."

    def __init__(self, retry_after: int, detail: str | None = None) -> None:
        if retry_after < 1:
            raise ValueError("retry_after must be a positive number of seconds")
        self.retry_after = retry_after
        super().__init__(detail)

    def headers(self) -> dict[str, str]:
        return {"Retry-After": str(self.retry_after)}


# Constraint-name registry (D6 §4.4). The module that owns a constraint registers its mapping;
# core knows no feature.

ConstraintErrorFactory = Callable[[], DomainError]
_CONSTRAINT_ERRORS: dict[str, ConstraintErrorFactory] = {}


def register_constraint_error(constraint_name: str, factory: ConstraintErrorFactory) -> None:
    """Map a named constraint to the domain error its violation means. Names are unique."""
    if constraint_name in _CONSTRAINT_ERRORS:
        raise ValueError(f"constraint {constraint_name!r} is already registered")
    _CONSTRAINT_ERRORS[constraint_name] = factory


def constraint_error_for(constraint_name: str | None) -> DomainError | None:
    factory = _CONSTRAINT_ERRORS.get(constraint_name) if constraint_name else None
    return factory() if factory else None


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None)


def _constraint_name(exc: DBAPIError) -> str | None:
    diag = getattr(exc.orig, "diag", None)
    return getattr(diag, "constraint_name", None)


def _route(request: Request) -> str | None:
    route = request.scope.get("route")
    return getattr(route, "path", None)


# Pydantic error -> D5 `errors` entry.

_LOCATIONS = frozenset({"body", "query", "path", "header", "cookie"})


def validation_entries(errors: Sequence[Any]) -> list[dict[str, str]]:
    """`{location, field, code, message}` per Pydantic error. The input value is never copied."""
    entries = []
    for error in errors:
        loc = tuple(error.get("loc", ()))
        location = str(loc[0]) if loc and loc[0] in _LOCATIONS else "body"
        rest = loc[1:] if loc and loc[0] in _LOCATIONS else loc
        code = str(error.get("type", "invalid"))
        # A JSON syntax error is located by character offset, which is not a field.
        field = "" if code == "json_invalid" else ".".join(str(part) for part in rest)
        entries.append(
            {
                "location": location,
                "field": field,
                "code": code,
                "message": str(error.get("msg", "Invalid value.")),
            }
        )
    return entries


# Handlers.


async def _domain_error(request: Request, exc: Exception) -> JSONResponse:
    exc = cast(DomainError, exc)
    return problem_response(exc.status, exc.code, exc.detail, exc.errors, exc.headers())


# Field-error codes that D5 §4.2 also lists as top-level codes: when every field error has
# the same one of these codes, it becomes the response `code` (AC-15 `unsupported_currency`).
_PROMOTED_FIELD_CODES = {
    "unsupported_currency": "The currency is not supported. Use a supported ISO 4217 code."
}


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    exc = cast(RequestValidationError, exc)
    entries = validation_entries(exc.errors())
    codes = {entry["code"] for entry in entries}
    if len(codes) == 1 and (code := codes.pop()) in _PROMOTED_FIELD_CODES:
        return problem_response(422, code, _PROMOTED_FIELD_CODES[code], errors=entries)
    return problem_response(422, "validation_error", errors=entries)


_HTTP_CODES = {
    404: "not_found",
    405: "method_not_allowed",
    413: "payload_too_large",
    415: "unsupported_media_type",
}


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    exc = cast(StarletteHTTPException, exc)
    code = _HTTP_CODES.get(exc.status_code)
    if code is not None:
        allow = (exc.headers or {}).get("Allow") if exc.status_code == 405 else None
        return problem_response(exc.status_code, code, headers={"Allow": allow} if allow else None)
    if exc.status_code == 400:
        # FastAPI raises 400 when a body cannot be decoded (invalid UTF-8, for example).
        # D5 §4.1 classes malformed JSON as 422 validation_error.
        entry = {
            "location": "body",
            "field": "",
            "code": "json_invalid",
            "message": "The body is not valid JSON.",
        }
        return problem_response(422, "validation_error", errors=[entry])
    # Core raises no other HTTPException; services raise domain errors (ADR-0009). Anything
    # else is a programming error and must not leak a status the API does not document.
    logger.error(
        "http.unmapped_exception", extra={"status": exc.status_code, "route": _route(request)}
    )
    return problem_response(500, "internal_error")


async def _database_error(request: Request, exc: Exception) -> JSONResponse:
    exc = cast(DBAPIError, exc)
    sqlstate = _sqlstate(exc)
    if sqlstate in _CONFLICT_SQLSTATES:
        # D6 §4.6: no server retry; the client may retry.
        logger.warning("db.conflict", extra={"sqlstate": sqlstate, "route": _route(request)})
        return problem_response(409, "concurrent_modification")
    if isinstance(exc, IntegrityError):
        constraint = _constraint_name(exc)
        mapped = constraint_error_for(constraint)
        if mapped is not None:
            return problem_response(
                mapped.status, mapped.code, mapped.detail, headers=mapped.headers()
            )
        # The constraint and SQLSTATE identify the breach; the message holds row values.
        logger.error(
            "invariant.breach",
            extra={"sqlstate": sqlstate, "constraint": constraint, "route": _route(request)},
        )
        return problem_response(500, "internal_error")
    # The formatter logs the exception's type and frames, never its message (PostgreSQL
    # messages quote row and input values, which hide_parameters does not cover).
    logger.error(
        "unhandled_exception",
        exc_info=(type(exc), exc, exc.__traceback__),
        extra={"sqlstate": sqlstate, "route": _route(request)},
    )
    return problem_response(500, "internal_error")


async def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    """Last resort, used by Starlette's outermost error middleware (a failure in middleware)."""
    log_unhandled_exception(exc)
    return problem_response(500, "internal_error")


def log_unhandled_exception(exc: BaseException) -> None:
    """D6 §7 `unhandled_exception`: ERROR with the exception type and stack frames. The JSON
    formatter never writes exception messages (see app.core.logging.safe_traceback); the
    request ID is added by the formatter.
    """
    logger.error("unhandled_exception", exc_info=(type(exc), exc, exc.__traceback__))


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(DBAPIError, _database_error)
    app.add_exception_handler(Exception, _unhandled_error)
