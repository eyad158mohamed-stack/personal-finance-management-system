"""Deterministic races against real PostgreSQL (D8 §6.4; ADR-0024 item 14).

`race(first, pause_after, second)` runs `first` until the statement matched by `pause_after`
has executed, holds it there (its transaction and locks still open), starts `second`, waits
until `second` is blocked on a lock (or has finished, when it must not wait), then lets
`first` continue. Both are real requests through the app's production code.
"""

import threading
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text

from tests.support import wait_until

PASSWORD = "a long and unusual passphrase"
TIMEOUT = 20.0
Response = Any  # the test client's response type
Request = Callable[[], Response]


def waiting_on_locks(engine: Engine) -> int:
    """Backends of this database blocked on a lock right now."""
    with engine.connect() as connection:
        return int(
            connection.execute(
                text(
                    "SELECT count(*) FROM pg_locks l JOIN pg_stat_activity a USING (pid) "
                    "WHERE NOT l.granted AND a.datname = current_database()"
                )
            ).scalar_one()
        )


@contextmanager
def paused_after(engine: Engine, match: Callable[[str], bool]) -> Iterator["_Pause"]:
    pause = _Pause(match)
    event.listen(engine, "after_cursor_execute", pause.after_execute)
    try:
        yield pause
    finally:
        pause.release.set()
        event.remove(engine, "after_cursor_execute", pause.after_execute)


@dataclass
class _Pause:
    match: Callable[[str], bool]
    reached: threading.Event = field(default_factory=threading.Event)
    release: threading.Event = field(default_factory=threading.Event)
    _armed: bool = True
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def after_execute(self, _conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
        with self._lock:
            hit = self._armed and self.match(" ".join(statement.split()))
            if hit:
                self._armed = False
        if hit:  # one-shot: only the first matching statement, which belongs to `first`
            self.reached.set()
            self.release.wait(TIMEOUT)


def race(
    app_engine: Engine,
    observer: Engine,
    first: Request,
    pause_after: Callable[[str], bool],
    second: Request,
    *,
    second_waits: bool | None = True,
) -> tuple[Response, Response]:
    """`second_waits=None`: either outcome is allowed (only the final results are checked)."""
    with ThreadPoolExecutor(2) as pool, paused_after(app_engine, pause_after) as pause:
        one = pool.submit(first)
        assert pause.reached.wait(TIMEOUT), "the first request never reached its pause point"
        two = pool.submit(second)
        if second_waits:
            wait_until(lambda: two.done() or waiting_on_locks(observer) > 0, TIMEOUT)
            assert not two.done(), f"the second request did not wait: {two.result().text}"
        elif second_waits is False:  # it completes while the first holds its locks (T-LOCK-5)
            two.result(TIMEOUT)
        else:
            wait_until(lambda: two.done() or waiting_on_locks(observer) > 0, TIMEOUT)
        pause.release.set()
        return one.result(TIMEOUT), two.result(TIMEOUT)


def statement(*fragments: str) -> Callable[[str], bool]:
    return lambda sql: all(fragment in sql for fragment in fragments)


def first_write(sql: str) -> bool:
    return sql.startswith(("INSERT", "UPDATE", "DELETE"))


@dataclass
class World:
    """One committed user with two EGP accounts, categories, entries, a transfer and a budget."""

    app: FastAPI
    client: TestClient
    user_id: uuid.UUID
    ids: dict[str, str]
    email: str = ""

    def call(self, method: str, path: str, **kwargs: Any) -> Request:
        return lambda: self.client.request(method, f"/api/v1{path}", **kwargs)

    def post(self, path: str, body: dict[str, Any], status: int = 201) -> str:
        response = self.client.post(f"/api/v1{path}", json=body)
        assert response.status_code == status, response.text
        return str(response.json()["id"]) if response.content else ""

    def txn(self, account: str, category: str, amount: str = "1.00") -> str:
        return self.post(
            "/transactions",
            {
                "account_id": self.ids[account],
                "type": "expense",
                "amount": amount,
                "date": str(date(2026, 1, 2)),
                "category_id": self.ids[category],
            },
        )

    def scalar(self, engine: Engine, sql: str, **params: Any) -> Any:
        with engine.connect() as connection:
            return connection.execute(text(sql), {"u": self.user_id, **params}).scalar()


def build_world(app: FastAPI) -> World:
    client = TestClient(app, raise_server_exceptions=False)
    email = f"{uuid.uuid4().hex}@example.com"
    body = {"email": email, "password": PASSWORD, "full_name": "Race"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 201
    signed_in = client.post("/api/v1/auth/sign-in", json={"email": email, "password": PASSWORD})
    client.headers["Authorization"] = f"Bearer {signed_in.json()['access_token']}"
    user_id = uuid.UUID(client.get("/api/v1/users/me").json()["id"])
    world = World(app, client, user_id, {}, email)
    for name in ("A", "B", "C", "D"):
        world.ids[name] = world.post("/accounts", {"name": name, "type": "cash", "currency": "EGP"})
    for name in ("X", "Y", "Z"):
        world.ids[name] = world.post("/categories", {"name": name, "type": "expense"})
    world.ids["txn"] = world.txn("A", "X")
    world.ids["transfer"] = world.post(
        "/transfers",
        {
            "from_account_id": world.ids["A"],
            "to_account_id": world.ids["B"],
            "amount": "1.00",
            "date": "2026-01-02",
        },
    )
    world.ids["budget"] = world.post(
        "/budgets",
        {"category_id": world.ids["X"], "currency": "EGP", "month": "2026-01", "amount": "9.00"},
    )
    response = client.post(f"/api/v1/accounts/{world.ids['C']}/archive")
    assert response.status_code == 200, response.text
    return world
