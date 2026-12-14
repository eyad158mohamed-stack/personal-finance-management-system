"""Schema-test helpers. `build_graph` makes a user who owns rows of every user-owned kind
(D3 §7.2 T-DEL-1 set-up), in plain SQL so the schema tests depend on no service code."""

import hashlib
import uuid
from dataclasses import dataclass

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

GROCERIES = uuid.UUID("00000000-0000-4000-8000-000000000101")
SALARY = uuid.UUID("00000000-0000-4000-8000-000000000001")


@dataclass(frozen=True)
class Graph:
    user_id: uuid.UUID
    email: str
    account_id: uuid.UUID
    other_account_id: uuid.UUID
    category_id: uuid.UUID
    transfer_id: uuid.UUID


def _one(connection: Connection, sql: str, **params: object) -> uuid.UUID:
    value = connection.execute(text(sql), params).scalar_one()
    assert isinstance(value, uuid.UUID)
    return value


def build_graph(connection: Connection) -> Graph:
    email = f"{uuid.uuid4().hex}@example.test"
    user = _one(
        connection,
        "INSERT INTO users (email, password_hash, full_name, default_currency) "
        "VALUES (:email, 'not-a-real-hash', 'Test User', 'EGP') RETURNING id",
        email=email,
    )
    accounts = [
        _one(
            connection,
            "INSERT INTO accounts (user_id, name, type, currency) "
            "VALUES (:u, :name, 'cash', 'EGP') RETURNING id",
            u=user,
            name=name,
        )
        for name in ("Wallet", "Bank")
    ]
    category = _one(
        connection,
        "INSERT INTO categories (user_id, name, type) "
        "VALUES (:u, 'Coffee', 'expense') RETURNING id",
        u=user,
    )
    for category_id, kind in ((category, "expense"), (GROCERIES, "expense"), (SALARY, "income")):
        connection.execute(
            text(
                "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, "
                "entry_date, category_id) VALUES (:u, :a, 'EGP', :k, 10, '2026-12-01', :c)"
            ),
            {"u": user, "a": accounts[0], "k": kind, "c": category_id},
        )
    connection.execute(
        text(
            "INSERT INTO budgets (user_id, category_id, currency, month, amount) "
            "VALUES (:u, :c, 'EGP', '2026-12-01', 100)"
        ),
        {"u": user, "c": category},
    )
    transfer = _one(
        connection,
        "INSERT INTO transfers (user_id, from_account_id, to_account_id, currency, amount, "
        "transfer_date) VALUES (:u, :f, :t, 'EGP', 5, '2026-12-02') RETURNING id",
        u=user,
        f=accounts[0],
        t=accounts[1],
    )
    for kind, account in (("transfer_out", accounts[0]), ("transfer_in", accounts[1])):
        connection.execute(
            text(
                "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, "
                "entry_date, transfer_id) VALUES (:u, :a, 'EGP', :k, 5, '2026-12-02', :t)"
            ),
            {"u": user, "a": account, "k": kind, "t": transfer},
        )
    family = _one(
        connection, "INSERT INTO token_families (user_id) VALUES (:u) RETURNING id", u=user
    )
    for n in range(2):
        connection.execute(
            text(
                "INSERT INTO refresh_tokens (family_id, token_hash, expires_at, used_at) "
                "VALUES (:f, :h, now() + interval '1 day', CASE WHEN :n = 0 THEN now() END)"
            ),
            {"f": family, "h": hashlib.sha256(f"{family}{n}".encode()).digest(), "n": n},
        )
    connection.execute(
        text(
            "INSERT INTO password_reset_tokens (user_id, token_hash, expires_at) "
            "VALUES (:u, :h, now() + interval '1 hour')"
        ),
        {"u": user, "h": hashlib.sha256(email.encode()).digest()},
    )
    connection.execute(
        text(
            "INSERT INTO rate_limit_counters (scope, key_version, subject, window_start, "
            "window_end, count) VALUES ('sign_in', 1, :s, now(), now() + interval '15 minutes', 1)"
        ),
        {"s": hashlib.sha256(email.encode()).digest()},
    )
    return Graph(user, email, accounts[0], accounts[1], category, transfer)


def violated_constraint(connection: Connection, sql: str, **params: object) -> str | None:
    """Run `sql` in a savepoint; return the name of the constraint it broke, or None."""
    savepoint = connection.begin_nested()
    try:
        connection.execute(text(sql), params)
    except DBAPIError as error:
        savepoint.rollback()
        diag = getattr(error.orig, "diag", None)
        return getattr(diag, "constraint_name", None)
    savepoint.rollback()
    return None
