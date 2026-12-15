"""T-PERF-1 and T-IDX-1 (D8 §6; NFR-PERF-01, 02; ADR-0003; D3 §9.2). Run before a release,
never in CI:

    docker compose up --build --detach --wait db api
    docker update --cpus 2 --memory 2g --memory-swap 2g <api container>
    uv run python -m tests.perf.run_perf --database-url postgresql+psycopg://...

It registers one user through the running API, seeds 50,000 transactions for that user with
one SQL statement, measures p95 latency of the scenario's reads and writes over HTTP, then
replays each read in-process to capture the exact SQL the app runs and records
`EXPLAIN (ANALYZE, BUFFERS)` for it. The user is deleted at the end (cascade).

shortcut: a stdlib thread pool stands in for Locust (D8 §2), which is not a dependency;
switch to Locust if the scenario grows past one user.
"""

import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Any

from sqlalchemy import create_engine, event, text

from app.main import create_app
from tests.support import make_settings

PASSWORD = "a long and unusual passphrase for perf"
TRANSACTIONS = 50_000
SALARY = "00000000-0000-4000-8000-000000000001"
GROCERIES = "00000000-0000-4000-8000-000000000101"
READ_TARGET_MS, WRITE_TARGET_MS = 300.0, 500.0

SEED = """
INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date,
                            category_id, description)
SELECT :user_id, (CAST(:accounts AS uuid[]))[1 + g % 4], 'EGP',
       CASE WHEN g % 5 = 0 THEN 'income' ELSE 'expense' END,
       round((1 + random() * 5000)::numeric, 2),
       DATE '2026-12-15' - (g % 730),
       CASE WHEN g % 5 = 0 THEN CAST(:salary AS uuid) ELSE CAST(:groceries AS uuid) END,
       'item ' || g
FROM generate_series(1, :count) AS g
"""


class Api:
    def __init__(self, base: str) -> None:
        self.base, self.token = base.rstrip("/") + "/api/v1", ""

    def call(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        request = urllib.request.Request(  # noqa: S310  (the URL is the operator's own API)
            self.base + path,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
                raw = response.read()
                return response.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"null")


def measure(
    name: str, call: Callable[[], tuple[int, Any]], runs: int, workers: int
) -> dict[str, Any]:
    def timed(_: int) -> float:
        start = time.perf_counter()
        status, body = call()
        elapsed = (time.perf_counter() - start) * 1000
        assert status < 300, (name, status, body)
        return elapsed

    for _ in range(3):  # warm-up: connection pool and plan cache
        timed(0)
    with ThreadPoolExecutor(workers) as pool:
        samples = list(pool.map(timed, range(runs)))
    p95 = statistics.quantiles(samples, n=20)[18]
    return {"name": name, "p50": statistics.median(samples), "p95": p95}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--runs", type=int, default=200)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    api = Api(args.base_url)
    email = f"perf-{uuid.uuid4().hex[:12]}@example.com"
    status, body = api.call(
        "POST",
        "/auth/register",
        {"email": email, "password": PASSWORD, "full_name": "Perf", "country": "EG",
         "default_currency": "EGP"},
    )  # fmt: skip
    assert status == 201, body
    status, body = api.call("POST", "/auth/sign-in", {"email": email, "password": PASSWORD})
    assert status == 200, body
    api.token = body["access_token"]
    accounts = [
        api.call("POST", "/accounts", {"name": f"Acc {i}", "type": "checking",
                 "currency": "EGP", "opening_balance": "1000.00"})[1]["id"]
        for i in range(4)
    ]  # fmt: skip
    engine = create_engine(args.database_url)
    user_id = None
    try:
        with engine.begin() as connection:
            user_id = connection.execute(
                text("SELECT id FROM users WHERE email = :e"), {"e": email}
            ).scalar_one()
            start = time.perf_counter()
            connection.execute(
                text(SEED),
                {"user_id": user_id, "accounts": accounts, "salary": SALARY,
                 "groceries": GROCERIES, "count": TRANSACTIONS},
            )  # fmt: skip
            seeded = time.perf_counter() - start
        with engine.begin() as connection:
            connection.execute(text("ANALYZE ledger_entries"))
        print(f"seeded {TRANSACTIONS} transactions in {seeded:.1f}s")

        a, year = accounts[0], "date_from=2026-01-01&date_to=2026-12-31"
        reads = {
            "account balance": f"/accounts/{a}",
            "account list": "/accounts",
            "transactions, first page": "/transactions",
            "transactions, date range": "/transactions?date_from=2026-12-01&date_to=2026-12-31",
            "transactions, account and type": f"/transactions?account_id={a}&type=expense",
            "transactions, category and amount": f"/transactions?category_id={GROCERIES}"
            "&amount_min=100.00&amount_max=900.00",
            "transactions, sort by amount": "/transactions?sort=-amount",
            "transactions, text search": "/transactions?q=item%20499",
            "report: summary (year)": f"/reports/summary?{year}",
            "report: spending by category (year)": f"/reports/spending-by-category?{year}",
            "report: monthly trend (12)": "/reports/monthly-trend?months=12",
            "report: balances": "/reports/balances",
            "dashboard": "/reports/dashboard",
        }
        rows = [
            (measure(name, partial(api.call, "GET", path), args.runs, args.workers),
             READ_TARGET_MS)
            for name, path in reads.items()
        ]  # fmt: skip
        transaction = {"account_id": a, "type": "expense", "amount": "12.34",
                       "date": "2026-12-10", "category_id": GROCERIES}  # fmt: skip
        transfer = {"from_account_id": a, "to_account_id": accounts[1], "amount": "5.00",
                    "date": "2026-12-10"}  # fmt: skip
        rows += [
            (measure("create transaction", lambda: api.call("POST", "/transactions", transaction),
                     args.runs, args.workers), WRITE_TARGET_MS),
            (measure("create transfer", lambda: api.call("POST", "/transfers", transfer),
                     args.runs, args.workers), WRITE_TARGET_MS),
        ]  # fmt: skip

        print("\n| Request | p50 ms | p95 ms | Target ms | Result |\n|---|---|---|---|---|")
        failed = False
        for row, target in rows:
            ok = row["p95"] < target
            failed |= not ok
            print(f"| {row['name']} | {row['p50']:.1f} | {row['p95']:.1f} | < {target:.0f} | "
                  f"{'pass' if ok else 'FAIL'} |")  # fmt: skip

        explain(args.database_url, email, reads)
        print("\nT-PERF-1:", "FAIL" if failed else "pass")
    finally:
        if user_id is not None:
            with engine.begin() as connection:
                connection.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        engine.dispose()


def explain(database_url: str, email: str, reads: dict[str, str]) -> None:
    """T-IDX-1: replay each read in-process and EXPLAIN every SELECT it ran on the ledger."""
    from fastapi.testclient import TestClient

    app = create_app(make_settings(database_url))
    captured: list[tuple[str, Any]] = []

    def record(_c: Any, _cur: Any, sql: str, params: Any, *_: Any) -> None:
        if sql.lstrip().upper().startswith("SELECT") and "ledger_entries" in sql:
            captured.append((sql, params))

    with TestClient(app) as client:
        response = client.post("/api/v1/auth/sign-in", json={"email": email, "password": PASSWORD})
        client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
        engine = app.state.engine
        print("\n## EXPLAIN (ANALYZE, BUFFERS)\n")
        for name, path in reads.items():
            captured.clear()
            event.listen(engine, "before_cursor_execute", record)
            try:
                assert client.get("/api/v1" + path).status_code == 200
            finally:
                event.remove(engine, "before_cursor_execute", record)
            for sql, params in captured:
                with engine.connect() as connection:
                    cursor = connection.connection.cursor()
                    cursor.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, params)
                    plan = "\n".join(row[0] for row in cursor.fetchall())
                    connection.rollback()
                print(f"### {name}\n\n```\n{plan}\n```\n")
        engine.dispose()


if __name__ == "__main__":
    main()
