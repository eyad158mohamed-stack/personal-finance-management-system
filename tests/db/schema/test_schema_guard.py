"""D3 §7.4 schema guard and the D3 §7.1 foreign-key table, read from the live catalogue."""

import pytest
from sqlalchemy import Connection, text

pytestmark = pytest.mark.db

# D3 §7.1: (child, child columns, parent, parent columns, ON DELETE). c = CASCADE, a = NO ACTION.
EXPECTED_FOREIGN_KEYS = {
    ("token_families", ("user_id",), "users", ("id",), "c"),
    ("refresh_tokens", ("family_id",), "token_families", ("id",), "c"),
    ("password_reset_tokens", ("user_id",), "users", ("id",), "c"),
    ("accounts", ("user_id",), "users", ("id",), "c"),
    ("categories", ("user_id",), "users", ("id",), "c"),
    ("budgets", ("user_id",), "users", ("id",), "c"),
    ("budgets", ("category_id", "category_type"), "categories", ("id", "type"), "a"),
    ("transfers", ("user_id",), "users", ("id",), "c"),
    (
        "transfers",
        ("from_account_id", "user_id", "currency"),
        "accounts",
        ("id", "user_id", "currency"),
        "a",
    ),
    (
        "transfers",
        ("to_account_id", "user_id", "currency"),
        "accounts",
        ("id", "user_id", "currency"),
        "a",
    ),
    ("ledger_entries", ("user_id",), "users", ("id",), "c"),
    (
        "ledger_entries",
        ("account_id", "user_id", "currency"),
        "accounts",
        ("id", "user_id", "currency"),
        "a",
    ),
    ("ledger_entries", ("category_id", "kind"), "categories", ("id", "type"), "a"),
    (
        "ledger_entries",
        ("transfer_id", "user_id", "currency"),
        "transfers",
        ("id", "user_id", "currency"),
        "c",
    ),
}

FOREIGN_KEYS_SQL = """
SELECT c.conrelid::regclass::text AS child,
       array(SELECT a.attname::text FROM unnest(c.conkey) WITH ORDINALITY k(n, i)
             JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.n ORDER BY k.i),
       c.confrelid::regclass::text AS parent,
       array(SELECT a.attname::text FROM unnest(c.confkey) WITH ORDINALITY k(n, i)
             JOIN pg_attribute a ON a.attrelid = c.confrelid AND a.attnum = k.n ORDER BY k.i),
       c.confdeltype::text, c.confupdtype::text
FROM pg_constraint c
WHERE c.contype = 'f' AND c.connamespace = 'public'::regnamespace
"""


def _foreign_keys(
    connection: Connection,
) -> list[tuple[str, tuple[str, ...], str, tuple[str, ...], str, str]]:
    return [
        (child, tuple(cols), parent, tuple(pcols), on_delete, on_update)
        for child, cols, parent, pcols, on_delete, on_update in connection.execute(
            text(FOREIGN_KEYS_SQL)
        )
    ]


def test_foreign_keys_match_d3_exactly(db_connection: Connection) -> None:
    keys = _foreign_keys(db_connection)
    assert {key[:5] for key in keys} == EXPECTED_FOREIGN_KEYS
    assert len(keys) == len(EXPECTED_FOREIGN_KEYS)
    # D3 §7.1: every key is ON UPDATE NO ACTION.
    assert {key[5] for key in keys} == {"a"}


def test_every_user_id_table_cascades_to_users(db_connection: Connection) -> None:
    tables = set(
        db_connection.execute(
            text(
                "SELECT table_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND column_name = 'user_id'"
            )
        ).scalars()
    )
    cascading = {
        child
        for child, cols, parent, _, on_delete, _ in _foreign_keys(db_connection)
        if parent == "users" and cols == ("user_id",) and on_delete == "c"
    }
    assert tables, "no user-owned tables found"
    assert tables - cascading == set()


def test_every_table_has_a_cascading_path_to_users(db_connection: Connection) -> None:
    tables = set(
        db_connection.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
            )
        ).scalars()
    )
    cascades = [
        (child, parent) for child, _, parent, _, d, _ in _foreign_keys(db_connection) if d == "c"
    ]
    reached = {"users"}
    while True:
        more = {child for child, parent in cascades if parent in reached} - reached
        if not more:
            break
        reached |= more
    # D3 §7.4 exceptions; alembic_version is Alembic's own bookkeeping table.
    assert tables - reached == {"rate_limit_counters", "alembic_version"}


def test_constraint_names_follow_the_convention(db_connection: Connection) -> None:
    prefixes = {"p": "pk_", "u": "uq_", "c": "ck_", "f": "fk_"}
    names = db_connection.execute(
        text(
            "SELECT conname, contype::text FROM pg_constraint "
            "WHERE connamespace = 'public'::regnamespace AND contype IN ('p', 'u', 'c', 'f')"
        )
    ).all()
    wrong = [
        name
        for name, kind in names
        if not name.startswith(prefixes[kind]) and name != "alembic_version_pkc"
    ]
    assert wrong == []
