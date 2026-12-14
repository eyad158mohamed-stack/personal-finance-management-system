"""Reports and dashboard E-40 to E-44 (D5 §6.7; FR-REP-00 to 06, FR-TRF-04, AC-05, AC-09;
ADR-0010; DR-12) through the real app, rollback-isolated."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection

from app.core.clock import FixedClock
from tests.support import bearer, insert_user

pytestmark = pytest.mark.api

R = "/api/v1/reports"
SALARY = "00000000-0000-4000-8000-000000000001"
GROCERIES = "00000000-0000-4000-8000-000000000101"
RENT = "00000000-0000-4000-8000-000000000102"


@pytest.fixture(autouse=True)
def clock(rollback_app: FastAPI) -> FixedClock:
    fixed = FixedClock(datetime(2026, 12, 15, 12, 0, tzinfo=UTC))
    rollback_app.state.clock = fixed
    return fixed


def account(
    client: TestClient, currency: str = "EGP", opening: str = "0.00", name: str = ""
) -> str:
    response = client.post(
        "/api/v1/accounts",
        json={"name": name or uuid.uuid4().hex[:8], "type": "cash", "currency": currency,
              "opening_balance": opening},
    )  # fmt: skip
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def entry(client: TestClient, acc: str, kind: str, amount: str, day: str, category: str) -> None:
    response = client.post(
        "/api/v1/transactions",
        json={"account_id": acc, "type": kind, "amount": amount, "date": day,
              "category_id": category},
    )  # fmt: skip
    assert response.status_code == 201, response.text


def transfer(client: TestClient, source: str, target: str, amount: str, day: str) -> None:
    response = client.post(
        "/api/v1/transfers",
        json={"from_account_id": source, "to_account_id": target, "amount": amount, "date": day},
    )
    assert response.status_code == 201, response.text


@pytest.fixture
def ledger(user_client: TestClient) -> dict[str, str]:
    """AC-09-style data: two EGP accounts with opening balances, a USD one, a transfer."""
    egp = account(user_client, opening="1000.00", name="Cash")
    bank = account(user_client, opening="500.00", name="Bank")
    usd = account(user_client, "USD", name="Dollars")
    entry(user_client, egp, "income", "3000.00", "2026-12-01", SALARY)
    entry(user_client, egp, "expense", "300.00", "2026-12-02", GROCERIES)
    entry(user_client, bank, "expense", "100.00", "2026-12-03", GROCERIES)
    entry(user_client, egp, "expense", "200.00", "2026-12-04", RENT)
    entry(user_client, usd, "expense", "50.00", "2026-12-05", RENT)
    entry(user_client, egp, "expense", "70.00", "2026-10-20", GROCERIES)
    transfer(user_client, egp, bank, "400.00", "2026-12-06")
    return {"egp": egp, "bank": bank, "usd": usd}


def get(client: TestClient, path: str, **params: Any) -> dict[str, Any]:
    response = client.get(f"{R}/{path}", params=params)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def test_summary_excludes_transfers_and_opening_balances(
    user_client: TestClient, ledger: dict[str, str]
) -> None:
    """FR-REP-00 a, FR-REP-01, FR-TRF-04: per currency, never added together."""
    body = get(user_client, "summary", date_from="2026-12-01", date_to="2026-12-31")

    assert body == {
        "kind": "performance", "date_from": "2026-12-01", "date_to": "2026-12-31",
        "currencies": [
            {"currency": "EGP", "income": "3000.00", "expenses": "600.00", "net": "2400.00"},
            {"currency": "USD", "income": "0.00", "expenses": "50.00", "net": "-50.00"},
        ],
    }  # fmt: skip
    usd_only = get(user_client, "summary", date_from="2026-12-01", date_to="2026-12-31",
                   currency="usd")  # fmt: skip
    assert [c["currency"] for c in usd_only["currencies"]] == ["USD"]
    inclusive = get(user_client, "summary", date_from="2026-12-02", date_to="2026-12-02")
    assert inclusive["currencies"] == [
        {"currency": "EGP", "income": "0.00", "expenses": "300.00", "net": "-300.00"}
    ]
    assert (
        get(user_client, "summary", date_from="2025-01-01", date_to="2025-01-31")["currencies"]
        == []
    )


def test_spending_by_category(user_client: TestClient, ledger: dict[str, str]) -> None:
    """FR-REP-02: amount and share per currency; totals over all rows (DR-12)."""
    body = get(user_client, "spending-by-category", date_from="2026-12-01", date_to="2026-12-31")

    assert body["kind"] == "performance"
    assert body["totals"] == [
        {"currency": "EGP", "expenses": "600.00"},
        {"currency": "USD", "expenses": "50.00"},
    ]
    assert [(i["currency"], i["category_id"], i["category_name"], i["amount"], i["share"])
            for i in body["items"]] == [
        ("EGP", GROCERIES, "Groceries", "400.00", "66.67"),
        ("EGP", RENT, "Rent", "200.00", "33.33"),
        ("USD", RENT, "Rent", "50.00", "100.00"),
    ]  # fmt: skip
    paged = get(user_client, "spending-by-category", date_from="2026-12-01",
                date_to="2026-12-31", page=2, page_size=2)  # fmt: skip
    assert (paged["total"], len(paged["items"]), len(paged["totals"])) == (3, 1, 2)


def test_monthly_trend_fills_empty_months(user_client: TestClient, ledger: dict[str, str]) -> None:
    """FR-REP-03: the window includes the current month; months without activity are zero."""
    body = get(user_client, "monthly-trend", months=3)

    assert body == {
        "kind": "performance",
        "currencies": [
            {"currency": "EGP", "months": [
                {"month": "2026-10", "income": "0.00", "expenses": "70.00"},
                {"month": "2026-11", "income": "0.00", "expenses": "0.00"},
                {"month": "2026-12", "income": "3000.00", "expenses": "600.00"},
            ]},
            {"currency": "USD", "months": [
                {"month": "2026-10", "income": "0.00", "expenses": "0.00"},
                {"month": "2026-11", "income": "0.00", "expenses": "0.00"},
                {"month": "2026-12", "income": "0.00", "expenses": "50.00"},
            ]},
        ],
    }  # fmt: skip
    assert len(get(user_client, "monthly-trend")["currencies"][0]["months"]) == 12
    one = get(user_client, "monthly-trend", months=1, currency="EGP")["currencies"]
    assert one == [{"currency": "EGP", "months": [
        {"month": "2026-12", "income": "3000.00", "expenses": "600.00"}]}]  # fmt: skip


def test_balances_include_transfers_and_opening_balances(
    user_client: TestClient, ledger: dict[str, str]
) -> None:
    """FR-REP-00 b, FR-REP-04, AC-09: archived accounts count too."""
    user_client.post(f"/api/v1/accounts/{ledger['usd']}/archive")

    body = get(user_client, "balances")

    assert body["kind"] == "balance"
    assert body["totals"] == [
        {"currency": "EGP", "balance": "3830.00"},  # 1500 opening + 3000 - 670 (transfer nets 0)
        {"currency": "USD", "balance": "-50.00"},
    ]
    rows = {i["name"]: (i["balance"], i["archived"]) for i in body["items"]}
    assert rows == {"Bank": ("800.00", False), "Cash": ("3030.00", False),
                    "Dollars": ("-50.00", True)}  # fmt: skip
    assert [i["name"] for i in body["items"]] == ["Bank", "Cash", "Dollars"]
    paged = get(user_client, "balances", page=2, page_size=2)
    assert (paged["total"], [i["name"] for i in paged["items"]]) == (3, ["Dollars"])
    assert len(paged["totals"]) == 2


def test_dashboard(user_client: TestClient, ledger: dict[str, str]) -> None:
    """FR-REP-06: current-month summary, balances and budget status."""
    budget = user_client.post(
        "/api/v1/budgets",
        json={"category_id": GROCERIES, "currency": "EGP", "month": "2026-12", "amount": "500.00"},
    )
    assert budget.status_code == 201
    user_client.post("/api/v1/budgets", json={"category_id": GROCERIES, "currency": "EGP",
                     "month": "2026-11", "amount": "1.00"})  # fmt: skip

    body = get(user_client, "dashboard")

    assert body["month"] == "2026-12"
    assert body["month_summary"] == {"kind": "performance", "currencies": [
        {"currency": "EGP", "income": "3000.00", "expenses": "600.00", "net": "2400.00"},
        {"currency": "USD", "income": "0.00", "expenses": "50.00", "net": "-50.00"},
    ]}  # fmt: skip
    balances = body["account_balances"]
    assert (balances["kind"], balances["total"], len(balances["items"])) == ("balance", 3, 3)
    assert balances["totals"][0] == {"currency": "EGP", "balance": "3830.00"}
    status = body["budget_status"]
    assert (status["kind"], status["total"]) == ("performance", 1)
    assert (status["items"][0]["spent"], status["items"][0]["status"]) == ("400.00", "warning")


def test_dashboard_month_follows_the_users_time_zone(
    rollback_app: FastAPI, db_connection: Connection, clock: FixedClock
) -> None:
    clock.set(datetime(2026, 12, 31, 20, 0, tzinfo=UTC))  # already January in Tokyo
    tokyo = insert_user(db_connection, time_zone="Asia/Tokyo")
    with TestClient(rollback_app, raise_server_exceptions=False, headers=bearer(tokyo)) as client:
        assert get(client, "dashboard")["month"] == "2027-01"


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("summary", {}),
        ("summary", {"date_from": "2026-12-02", "date_to": "2026-12-01"}),
        ("summary", {"date_from": "2026-12-01", "date_to": "2026-12-31", "currency": "XYZ"}),
        ("spending-by-category", {"date_from": "2026-12-01"}),
        (
            "spending-by-category",
            {"date_from": "2026-12-01", "date_to": "2026-12-31", "page_size": 101},
        ),
        ("monthly-trend", {"months": 0}),
        ("monthly-trend", {"months": 13}),
        ("balances", {"page": 0}),
        ("dashboard", {"x": 1}),
    ],
)
def test_query_validation(user_client: TestClient, path: str, params: dict[str, Any]) -> None:
    assert user_client.get(f"{R}/{path}", params=params).status_code == 422


def test_isolation_and_auth(
    rollback_app: FastAPI,
    user_client: TestClient,
    ledger: dict[str, str],
    db_connection: Connection,
) -> None:
    stranger = insert_user(db_connection)
    with TestClient(rollback_app, raise_server_exceptions=False, headers=bearer(stranger)) as other:
        assert (
            get(other, "summary", date_from="2026-01-01", date_to="2026-12-31")["currencies"] == []
        )
        assert get(other, "balances")["total"] == 0
        dash = get(other, "dashboard")
        assert dash["account_balances"]["total"] == 0 and dash["budget_status"]["total"] == 0
    with TestClient(rollback_app, raise_server_exceptions=False) as anonymous:
        assert anonymous.get(f"{R}/dashboard").status_code == 401
