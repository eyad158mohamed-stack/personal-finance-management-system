"""Test-only routes (plan decision 7): core HTTP and error behaviour needs routes, and no
feature module exists yet. They are added to an app built by the real `create_app`."""

import logging
import uuid
from collections.abc import Iterator
from typing import Annotated, Any

import pytest
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import (
    AggregateOutOfRange,
    AuthenticationFailed,
    BusinessRuleViolation,
    Conflict,
    DomainError,
    NotFound,
    RateLimited,
)
from app.core.http import no_store
from app.main import create_app
from tests.support import make_settings

probe_logger = logging.getLogger("tests.probe")

SECRET_IN_MESSAGE = "probe_s3cret_in_exception"  # noqa: S105 - a fake value to detect leaks


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")  # D5 G-9

    name: str
    amount: int


def page_limit(limit: int = 10) -> int:
    return limit


DOMAIN_ERRORS: dict[str, DomainError] = {
    "not_found": NotFound(),
    "conflict": Conflict(),
    "rule": BusinessRuleViolation(code="account_name_taken", detail="An account has that name."),
    "aggregate": AggregateOutOfRange(),
    "auth": AuthenticationFailed(),
    "rate": RateLimited(retry_after=17),
}

router = APIRouter(prefix="/t")


@router.get("/ok")
def ok() -> dict[str, bool]:
    probe_logger.info("probe.sync")  # runs in the thread pool
    return {"ok": True}


@router.get("/async-ok")
async def async_ok() -> dict[str, bool]:
    probe_logger.info("probe.async")
    return {"ok": True}


@router.get("/items/{item_id}")
def get_item(item_id: uuid.UUID, page: int = 1) -> dict[str, Any]:
    return {"item_id": str(item_id), "page": page}


@router.get("/limited")
def limited(limit: Annotated[int, Depends(page_limit)]) -> dict[str, int]:
    return {"limit": limit}


@router.post("/items")
def create_item(item: Item) -> dict[str, Any]:
    return item.model_dump()


@router.post("/body-size")
async def body_size(request: Request) -> dict[str, int]:
    return {"size": len(await request.body())}


@router.get("/domain/{kind}")
def domain(kind: str) -> None:
    raise DOMAIN_ERRORS[kind]


@router.get("/boom")
def boom() -> None:
    raise RuntimeError(SECRET_IN_MESSAGE)


@router.get("/boom-nested")
def boom_nested() -> None:
    try:
        raise KeyError(SECRET_IN_MESSAGE)
    except KeyError as first:
        raise ValueError(SECRET_IN_MESSAGE) from first


@router.get("/unmapped-http")
def unmapped_http() -> None:
    raise StarletteHTTPException(status_code=418)


@router.get("/no-store", dependencies=[Depends(no_store)])
def with_no_store() -> dict[str, bool]:
    return {"ok": True}


@router.get("/no-store-error", dependencies=[Depends(no_store)])
def with_no_store_error() -> None:
    raise NotFound()


@router.get("/client")
def client_address(request: Request) -> dict[str, str | None]:
    return {"host": request.client.host if request.client else None, "scheme": request.url.scheme}


def build_app(**settings: Any) -> FastAPI:
    app = create_app(make_settings(**settings))
    app.include_router(router)
    return app


@pytest.fixture
def app() -> FastAPI:
    return build_app(max_body_bytes=4096, cors_origins=["https://app.example.com"])


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
