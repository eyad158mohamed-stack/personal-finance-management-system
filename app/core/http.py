"""HTTP rules applied once, around every route (D6 §6, D5 G-3, G-9 and G-14).

Pure ASGI middleware (plan decision 8): each layer sees the raw scope and the `send` callable,
so it can reject a request before the app runs and add headers to any response, errors
included, without buffering bodies. Starlette runs the first middleware in the list
outermost; `build_middleware` fixes the order:

1. RequestContextMiddleware: request ID, access event.
2. SecurityHeadersMiddleware: headers on every response.
3. ProxyHeadersMiddleware (Uvicorn): client address from trusted proxies only (D6 §3.6).
4. CORSMiddleware (Starlette): configured origins only.
5. BodyLimitMiddleware: 413 before parsing.
6. UnhandledErrorMiddleware: any exception left over becomes a logged 500.
Then FastAPI's exception handlers (`app.core.errors`) and the router, whose app-wide
dependencies apply the 415 and unknown-query-parameter rules.
"""

import logging
import time
from typing import Any

from fastapi import Request
from fastapi.dependencies.models import Dependant
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.core.config import Settings
from app.core.errors import log_unhandled_exception, problem_response
from app.core.request_id import bind_request_id, reset_request_id, resolve_request_id

access_logger = logging.getLogger("app.access")

REQUEST_ID_HEADER = "X-Request-ID"

# Routes whose successful responses are logged at DEBUG only (D6 §10: health stays quiet).
_QUIET_ROUTES = frozenset({"/health/live", "/health/ready"})

# Swagger UI and ReDoc load their own scripts and styles, so they get no CSP (D6 §6).
DOCS_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/redoc"})

_CSP = "default-src 'none'; frame-ancestors 'none'"
_HSTS = "max-age=31536000"

# Set on request.state by `no_store`; read by SecurityHeadersMiddleware for every response.
_NO_STORE_STATE_KEY = "pfms_no_store"


class RequestContextMiddleware:
    """Binds the request ID, echoes it on every response and writes the access event."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = [value for name, value in scope["headers"] if name == b"x-request-id"]
        request_id = resolve_request_id(incoming)
        token = bind_request_id(request_id)
        started = time.perf_counter()
        status = 500  # stays 500 if no response is sent at all

        async def send_with_request_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            _log_access(scope, status, started)
            reset_request_id(token)


def _log_access(scope: Scope, status: int, started: float) -> None:
    """D6 §7 `http.request`: method, route template, status, duration. Never the raw path,
    query string, headers or body. An unmatched path has no route and logs `route: null`.
    """
    route = getattr(scope.get("route"), "path", None)
    quiet = route in _QUIET_ROUTES and status < 400
    access_logger.log(
        logging.DEBUG if quiet else logging.INFO,
        "http.request",
        extra={
            "method": scope["method"],
            "route": route,
            "status": status,
            "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        },
    )


class SecurityHeadersMiddleware:
    """D6 §6 headers on every response, including errors and CORS preflights."""

    def __init__(
        self, app: ASGIApp, *, hsts: bool, docs_paths: frozenset[str] = DOCS_PATHS
    ) -> None:
        self.app = app
        self.hsts = hsts
        self.docs_paths = docs_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "no-referrer"
                headers["X-Frame-Options"] = "DENY"
                if scope["path"] not in self.docs_paths:
                    headers["Content-Security-Policy"] = _CSP
                if self.hsts:
                    headers["Strict-Transport-Security"] = _HSTS
                if scope.get("state", {}).get(_NO_STORE_STATE_KEY):
                    headers["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send_with_headers)


class PayloadTooLarge(StarletteHTTPException):
    """Raised while a body is read; FastAPI re-raises HTTPException, and the 413 handler of
    `app.core.errors` turns it into Problem Details."""

    def __init__(self) -> None:
        super().__init__(status_code=413)


class BodyLimitMiddleware:
    """413 `payload_too_large` above the limit (DR-40), before the body is parsed.

    A declared Content-Length above the limit is refused before the app runs. A body without
    one (chunked) is counted while it streams, and refused at the first chunk past the limit.
    """

    def __init__(self, app: ASGIApp, *, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = _content_length(scope)
        if declared is not None and declared > self.max_body_bytes:
            await problem_response(413, "payload_too_large")(scope, receive, send)
            return
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_body_bytes:
                    raise PayloadTooLarge()
            return message

        await self.app(scope, limited_receive, send)


def _content_length(scope: Scope) -> int | None:
    for name, value in scope["headers"]:
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None  # the server rejects a malformed length; streaming still counts
    return None


class UnhandledErrorMiddleware:
    """Innermost layer: an exception no handler claimed becomes a logged generic 500.

    Starlette sends its own 500 from its outermost layer, outside every middleware here, so the
    response would miss the request ID and security headers. Catching it here keeps them.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        response_started = False

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            log_unhandled_exception(exc)
            if response_started:
                raise  # nothing can be sent now; the server closes the connection
            await problem_response(500, "internal_error")(scope, receive, send)


def build_middleware(settings: Settings) -> list[Middleware]:
    """The middleware stack, outermost first (see the module docstring)."""
    return [
        Middleware(RequestContextMiddleware),
        Middleware(SecurityHeadersMiddleware, hsts=settings.environment == "production"),
        Middleware(ProxyHeadersMiddleware, trusted_hosts=settings.trusted_proxies),
        Middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER],
            expose_headers=["Location", "Retry-After", REQUEST_ID_HEADER],
            allow_credentials=False,
        ),
        Middleware(BodyLimitMiddleware, max_body_bytes=settings.max_body_bytes),
        Middleware(UnhandledErrorMiddleware),
    ]


# App-wide dependencies (applied to every route by create_app).


def require_json_body(request: Request) -> None:
    """D5 G-3: a request body must be `application/json` (parameters such as charset allowed),
    otherwise 415 `unsupported_media_type`. A missing Content-Type counts as not JSON."""
    content_length = request.headers.get("content-length")
    has_body = "transfer-encoding" in request.headers or content_length not in (None, "0")
    if not has_body:
        return
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        raise StarletteHTTPException(status_code=415)


_QUERY_NAMES_ATTRIBUTE = "_pfms_query_names"


def _declared_query_parameters(route: APIRoute) -> frozenset[str]:
    declared: frozenset[str] | None = getattr(route, _QUERY_NAMES_ATTRIBUTE, None)
    if declared is None:  # computed once per route; routes do not change after startup
        declared = frozenset(_query_names(route.dependant))
        setattr(route, _QUERY_NAMES_ATTRIBUTE, declared)
    return declared


def _query_names(dependant: Dependant) -> set[str]:
    """Query parameter names of a route and all its sub-dependencies. A Pydantic model used as
    a set of query parameters contributes its fields' names."""
    names: set[str] = set()
    pending = [dependant]
    while pending:
        current = pending.pop()
        pending.extend(current.dependencies)
        for param in current.query_params:
            model = param.field_info.annotation
            if isinstance(model, type) and issubclass(model, BaseModel):
                names.update(info.alias or name for name, info in model.model_fields.items())
            else:
                names.add(param.alias)
    return names


def reject_unknown_query_parameters(request: Request) -> None:
    """D5 G-9: a query parameter the route does not declare gives 422 `validation_error`."""
    route = request.scope.get("route")
    if not isinstance(route, APIRoute):
        return
    unknown = sorted(set(request.query_params) - _declared_query_parameters(route))
    if unknown:
        errors: list[dict[str, Any]] = [
            {"type": "extra_forbidden", "loc": ("query", name), "msg": "Unknown query parameter."}
            for name in unknown
        ]
        raise RequestValidationError(errors)


def no_store(request: Request) -> None:
    """Dependency for D6 §6 / D5 G-14: `Cache-Control: no-store` on this route's responses,
    error responses included. Used by the auth endpoints and authenticated routes."""
    setattr(request.state, _NO_STORE_STATE_KEY, True)


# Pagination (D5 §5; FR-TXN-05; NFR-PERF-03).


class PageParams(BaseModel):
    """`page` and `page_size` query parameters: use as `Annotated[PageParams, Query()]`. Not
    `extra="forbid"`: FastAPI would then refuse the route's other query parameters; unknown
    ones are refused app-wide by `reject_unknown_query_parameters`."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Page[T](BaseModel):
    """`{items, total, page, page_size}`; `total` counts every matching row."""

    items: list[T]
    total: int
    page: int
    page_size: int


def reject_null(value: Any) -> Any:
    """D5 G-11: `null` on a field that cannot be empty is a 422, not "leave unchanged".
    Use as a `field_validator(..., mode="before")`."""
    if value is None:
        raise ValueError("This field cannot be null.")
    return value


def check_date_range[M: BaseModel](query: M) -> M:
    """D5 §5 "Date ranges": `date_from` and `date_to` are inclusive; `date_from > date_to`
    is a 422. Use as a `model_validator(mode="after")` on a query model with both fields."""
    start, end = getattr(query, "date_from", None), getattr(query, "date_to", None)
    if start is not None and end is not None and start > end:
        raise ValueError("date_from cannot be later than date_to.")
    return query
