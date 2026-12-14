"""Money and currency types through the real error handlers (D5 §3, §4; AC-05, AC-15)."""

from collections.abc import Iterator
from decimal import Decimal

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict

from app.core.currency import Currency
from app.core.money import AggregateMoney, PositiveMoney
from app.main import create_app
from tests.support import make_settings

pytestmark = pytest.mark.api


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: PositiveMoney
    currency: Currency


class Result(BaseModel):
    amount: PositiveMoney
    currency: str
    total: AggregateMoney


router = APIRouter()


@router.post("/t/money")
def echo(body: Body) -> Result:
    return Result(amount=body.amount, currency=body.currency, total=body.amount * 3)


@router.get("/t/huge")
def huge() -> Result:
    return Result(amount=Decimal("1"), currency="EGP", total=Decimal("1e19"))


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(make_settings())
    app.include_router(router)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_round_trip_strings(client: TestClient) -> None:
    response = client.post("/t/money", json={"amount": "12.5", "currency": "egp"})
    assert response.status_code == 200
    assert response.json() == {"amount": "12.50", "currency": "EGP", "total": "37.50"}


def test_unsupported_currency_code(client: TestClient) -> None:
    response = client.post("/t/money", json={"amount": "1.00", "currency": "JPY"})
    body = response.json()
    assert response.status_code == 422
    assert body["code"] == "unsupported_currency"
    assert body["errors"][0]["field"] == "currency"
    assert "JPY" not in response.text  # input values are never echoed


@pytest.mark.parametrize("amount", [1.5, "1.005", "0", "1e2"])
def test_bad_money_is_validation_error(client: TestClient, amount: object) -> None:
    response = client.post("/t/money", json={"amount": amount, "currency": "EGP"})
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_mixed_errors_stay_validation_error(client: TestClient) -> None:
    response = client.post("/t/money", json={"amount": 1, "currency": "XYZ"})
    assert response.json()["code"] == "validation_error"
    assert len(response.json()["errors"]) == 2


def test_aggregate_out_of_range_response(client: TestClient) -> None:
    """T-AGG-2 through HTTP: 422 aggregate_out_of_range, no partial body (DR-04)."""
    response = client.get("/t/huge")
    assert response.status_code == 422
    assert response.json()["code"] == "aggregate_out_of_range"
    assert "total" not in response.json()
