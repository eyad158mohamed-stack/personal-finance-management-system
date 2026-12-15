"""SRS acceptance criteria as literal end-to-end scenarios (SRS §8): AC-04, AC-06 (failure
mid-transfer), AC-09, AC-10 and AC-12, through the real app on PostgreSQL."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.core.clock import FixedClock
from app.ledger import service as ledger
from tests.support import bearer, insert_user

pytestmark = pytest.mark.api

SALARY = "00000000-0000-4000-8000-000000000001"
GROCERIES = "00000000-0000-4000-8000-000000000101"
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def clock(rollback_app: FastAPI) -> FixedClock:
    fixed = FixedClock(NOW)
    rollback_app.state.clock = fixed
    return fixed


def ok(response: Any, status: int = 200) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body: dict[str, Any] = response.json() if response.content else {}
    return body


def account(client: TestClient, opening: str = "0.00", currency: str = "EGP") -> str:
    payload = {"name": uuid.uuid4().hex[:8], "type": "checking", "currency": currency,
               "opening_balance": opening}  # fmt: skip
    body = ok(client.post("/api/v1/accounts", json=payload), 201)
    return str(body["id"])


def balance(client: TestClient, account_id: str) -> str:
    return str(ok(client.get(f"/api/v1/accounts/{account_id}"))["balance"])


def txn(client: TestClient, acc: str, kind: str, amount: str, **extra: Any) -> dict[str, Any]:
    category = SALARY if kind == "income" else GROCERIES
    body = {"account_id": acc, "type": kind, "amount": amount, "date": "2026-12-10",
            "category_id": category, **extra}  # fmt: skip
    return ok(client.post("/api/v1/transactions", json=body), 201)


def test_ac_04_balances_stay_consistent(user_client: TestClient) -> None:
    first, other = account(user_client, "1000.00"), account(user_client)
    txn(user_client, first, "income", "500.00")
    expense = txn(user_client, first, "expense", "200.00")
    assert balance(user_client, first) == "1300.00"

    ok(user_client.patch(f"/api/v1/transactions/{expense['id']}", json={"amount": "250.00"}))
    assert balance(user_client, first) == "1250.00"
    ok(user_client.patch(f"/api/v1/transactions/{expense['id']}", json={"account_id": other}))
    assert (balance(user_client, first), balance(user_client, other)) == ("1500.00", "-250.00")
    ok(user_client.delete(f"/api/v1/transactions/{expense['id']}"), 204)
    assert (balance(user_client, first), balance(user_client, other)) == ("1500.00", "0.00")


def test_ac_04_balances_equal_an_independent_recomputation(
    user_client: TestClient, db_connection: Connection
) -> None:
    a, b = account(user_client, "10.00"), account(user_client, "5.00")
    for amount in ("1.10", "2.20", "3.30"):
        txn(user_client, a, "income", amount)
    spent = txn(user_client, b, "expense", "0.70")
    ok(user_client.post("/api/v1/transfers", json={"from_account_id": a, "to_account_id": b,
       "amount": "4.00", "date": "2026-12-11"}), 201)  # fmt: skip
    ok(user_client.patch(f"/api/v1/transactions/{spent['id']}", json={"account_id": a}))

    for acc in (a, b):
        expected = db_connection.execute(
            text("SELECT a.opening_balance + coalesce(sum(CASE WHEN e.kind IN "
                 "('income','transfer_in') THEN e.amount ELSE -e.amount END), 0) "
                 "FROM accounts a LEFT JOIN ledger_entries e ON e.account_id = a.id "
                 "WHERE a.id = :a GROUP BY a.opening_balance"),
            {"a": acc},
        ).scalar_one()  # fmt: skip
        assert balance(user_client, acc) == f"{expected:.2f}"


def test_ac_06_a_failure_part_way_through_a_transfer_saves_neither_side(
    user_client: TestClient, db_connection: Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The header and both legs are written, then the use case fails: all rolls back."""
    x, y = account(user_client, "500.00"), account(user_client)
    real = ledger.add_transfer_legs

    def fail_after_the_legs(*args: Any) -> None:
        real(*args)
        raise RuntimeError("simulated failure after the legs were written")

    monkeypatch.setattr(ledger, "add_transfer_legs", fail_after_the_legs)
    body = {"from_account_id": x, "to_account_id": y, "amount": "200.00", "date": "2026-12-10"}
    response = user_client.post("/api/v1/transfers", json=body)

    assert (response.status_code, response.json()["code"]) == (500, "internal_error")
    assert db_connection.execute(text("SELECT count(*) FROM transfers")).scalar_one() == 0
    assert db_connection.execute(text("SELECT count(*) FROM ledger_entries")).scalar_one() == 0
    assert (balance(user_client, x), balance(user_client, y)) == ("500.00", "0.00")


def test_ac_06_transfers_move_balances_and_deleting_restores_them(user_client: TestClient) -> None:
    x, y = account(user_client, "500.00"), account(user_client)
    transfer = ok(user_client.post("/api/v1/transfers", json={"from_account_id": x,
                  "to_account_id": y, "amount": "200.00", "date": "2026-12-10"}), 201)  # fmt: skip
    assert (balance(user_client, x), balance(user_client, y)) == ("300.00", "200.00")

    ok(user_client.delete(f"/api/v1/transfers/{transfer['id']}"), 204)
    assert (balance(user_client, x), balance(user_client, y)) == ("500.00", "0.00")


def test_ac_09_performance_figures_versus_balances(user_client: TestClient) -> None:
    main, savings = account(user_client, "2000.00"), account(user_client)
    usd = account(user_client, currency="USD")
    txn(user_client, main, "income", "1000.00")
    txn(user_client, main, "expense", "300.00")
    txn(user_client, usd, "income", "40.00")
    ok(user_client.post("/api/v1/transfers", json={"from_account_id": main,
       "to_account_id": savings, "amount": "500.00", "date": "2026-12-12"}), 201)  # fmt: skip
    ok(user_client.post("/api/v1/budgets", json={"category_id": GROCERIES, "currency": "EGP",
       "month": "2026-12", "amount": "1000.00"}), 201)  # fmt: skip

    month = {"date_from": "2026-12-01", "date_to": "2026-12-31"}
    summary = ok(user_client.get("/api/v1/reports/summary", params=month))["currencies"]
    assert summary == [
        {"currency": "EGP", "income": "1000.00", "expenses": "300.00", "net": "700.00"},
        {"currency": "USD", "income": "40.00", "expenses": "0.00", "net": "40.00"},
    ]
    spending = ok(user_client.get("/api/v1/reports/spending-by-category", params=month))
    assert spending["totals"] == [{"currency": "EGP", "expenses": "300.00"}]
    trend = ok(user_client.get("/api/v1/reports/monthly-trend", params={"months": 2}))
    assert trend["currencies"][0]["months"] == [
        {"month": "2026-11", "income": "0.00", "expenses": "0.00"},
        {"month": "2026-12", "income": "1000.00", "expenses": "300.00"},
    ]
    dashboard = ok(user_client.get("/api/v1/reports/dashboard"))
    assert dashboard["month_summary"]["currencies"] == summary
    balances = dashboard["account_balances"]
    assert balances["totals"][0] == {"currency": "EGP", "balance": "2700.00"}
    rows = {r["account_id"]: r["balance"] for r in balances["items"]}
    assert (rows[main], rows[savings]) == ("2200.00", "500.00")  # both sides of the transfer
    assert dashboard["budget_status"]["items"][0]["spent"] == "300.00"


def test_ac_10_pagination_and_filtering(user_client: TestClient) -> None:
    acc = account(user_client)
    for day in range(45):
        txn(user_client, acc, "expense", "1.00",
            date=str(NOW.date() - timedelta(days=day)))  # fmt: skip

    page = ok(user_client.get("/api/v1/transactions", params={"page": 3, "page_size": 20}))
    assert (len(page["items"]), page["total"]) == (5, 45)
    too_big = user_client.get("/api/v1/transactions", params={"page_size": 500})
    assert too_big.status_code == 422
    filtered = ok(user_client.get("/api/v1/transactions", params={
        "date_from": "2026-12-01", "date_to": "2026-12-10", "category_id": GROCERIES}))  # fmt: skip
    assert filtered["total"] == 10


@pytest.mark.parametrize(
    ("zone", "instant", "today"),
    [
        ("Africa/Cairo", datetime(2026, 12, 15, 12, 0, tzinfo=UTC), "2026-12-15"),
        # 11:00 UTC is already 01:00 the next day at UTC+14.
        ("Pacific/Kiritimati", datetime(2026, 12, 15, 11, 0, tzinfo=UTC), "2026-12-16"),
    ],
)
def test_ac_12_transaction_dates_use_the_users_today(
    rollback_app: FastAPI,
    db_connection: Connection,
    clock: FixedClock,
    zone: str,
    instant: datetime,
    today: str,
) -> None:
    clock.set(instant)
    user = insert_user(db_connection, time_zone=zone)
    with TestClient(rollback_app, raise_server_exceptions=False, headers=bearer(user)) as client:
        acc, other = account(client), account(client)
        txn(client, acc, "expense", "1.00", date=today)
        ok(client.post("/api/v1/transfers", json={"from_account_id": acc, "to_account_id": other,
           "amount": "1.00", "date": today}), 201)  # fmt: skip
        tomorrow = str(datetime.fromisoformat(today).date() + timedelta(days=1))
        for response in (
            client.post("/api/v1/transactions", json={"account_id": acc, "type": "expense",
                        "amount": "1.00", "date": tomorrow, "category_id": GROCERIES}),
            client.post("/api/v1/transfers", json={"from_account_id": acc, "to_account_id": other,
                        "amount": "1.00", "date": tomorrow}),
        ):  # fmt: skip
            assert (response.status_code, response.json()["code"]) == (422, "date_in_future")
