"""T-LOCK-6 (reset completion racing a password change and an account deletion) and T-LOCK-8
(AM-12: every authenticated write locks the user `FOR KEY SHARE` first and only once; no read
locks the user)."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from sqlalchemy import Engine, event

from tests.commit.concurrency.harness import PASSWORD, Request, World, race, statement
from tests.commit.concurrency.test_lock import WRITES

pytestmark = pytest.mark.commit

NEW_PASSWORD = "another long and unusual passphrase"


def reset_token(world: World) -> str:
    sent = world.app.state.email_sender.sent
    response = world.client.post("/api/v1/auth/password-reset/request", json={"email": world.email})
    assert response.status_code == 202, response.text
    match = re.search(r"Reset token: (\S+)", sent[-1].get_content())
    assert match is not None
    return match.group(1)


def complete(world: World, token: str) -> Request:
    return world.call(
        "POST", "/auth/password-reset/complete", json={"token": token, "new_password": NEW_PASSWORD}
    )


@pytest.mark.parametrize("loser", ["password-change", "deletion"])
def test_lock_6_reset_completion_racing(world: World, db_engine: Engine, loser: str) -> None:
    """C-1: the completion commits first; the other waits, then fails its re-check (the
    password it verified is no longer the stored one): 409 `concurrent_modification`, nothing
    written (ADR-0025 §4; D5 E-10, E-11). The autouse fixture proves it was not a deadlock."""
    other = (
        world.call(
            "POST",
            "/users/me/password",
            json={"current_password": PASSWORD, "new_password": "a third long passphrase"},
        )
        if loser == "password-change"
        else world.call("POST", "/users/me/deletion", json={"password": PASSWORD})
    )

    done, lost = race(
        world.app.state.engine,
        db_engine,
        complete(world, reset_token(world)),
        statement("UPDATE users"),
        other,
    )

    assert done.status_code == 204, done.text
    assert (lost.status_code, lost.json()["code"]) == (409, "concurrent_modification")
    assert world.scalar(db_engine, "SELECT count(*) FROM users WHERE id = :u") == 1


@contextmanager
def user_statements(engine: Engine) -> Iterator[list[str]]:
    seen: list[str] = []

    def record(_conn: Any, _cursor: Any, sql: str, *_: Any) -> None:
        seen.append(" ".join(sql.split()))

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(engine, "before_cursor_execute", record)


def locks_user(sql: str) -> bool:
    return " FROM users " in f"{sql} " and " FOR " in sql


@pytest.mark.parametrize("name", WRITES)
def test_lock_8_writes_lock_the_user_first_and_once(world: World, name: str) -> None:
    with user_statements(world.app.state.engine) as seen:
        response = WRITES[name][1](world)()

    assert response.status_code < 300, response.text
    assert seen[0].endswith("FOR KEY SHARE") and locks_user(seen[0]), seen[0]
    assert sum(locks_user(sql) for sql in seen) == 1


READS = [
    "/accounts",
    "/accounts/{A}",
    "/categories",
    "/categories/{X}",
    "/transactions",
    "/transactions/{txn}",
    "/transfers",
    "/transfers/{transfer}",
    "/budgets",
    "/budgets/{budget}",
    "/reports/summary?date_from=2026-01-01&date_to=2026-01-31",
    "/reports/spending-by-category?date_from=2026-01-01&date_to=2026-01-31",
    "/reports/monthly-trend",
    "/reports/balances",
    "/reports/dashboard",
    "/users/me",
]


@pytest.mark.parametrize("path", READS)
def test_lock_8_reads_never_lock_the_user(world: World, path: str) -> None:
    with user_statements(world.app.state.engine) as seen:
        response = world.client.get("/api/v1" + path.format(**world.ids))

    assert response.status_code == 200, response.text
    assert not any(locks_user(sql) for sql in seen)
