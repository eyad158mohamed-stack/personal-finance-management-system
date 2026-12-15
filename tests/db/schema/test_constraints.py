"""D3 §8 constraints checked directly in the database (the backstops behind the services)."""

import uuid

import pytest
from sqlalchemy import Connection, text

from tests.db.schema.support import GROCERIES, SALARY, Graph, violated_constraint

pytestmark = pytest.mark.db


@pytest.mark.parametrize(
    ("sql", "constraint"),
    [
        (
            "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date, "
            "category_id) VALUES (:u, :a, 'EGP', 'expense', 1, '2026-12-01', :salary)",
            "fk_ledger_entries_category_id_kind_categories",
        ),
        (
            "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date, "
            "category_id) VALUES (:u, :a, 'USD', 'expense', 1, '2026-12-01', :groceries)",
            "fk_ledger_entries_account_id_user_id_currency_accounts",
        ),
        (
            "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date) "
            "VALUES (:u, :a, 'EGP', 'expense', 1, '2026-12-01')",
            "ck_ledger_entries_category_iff_txn",
        ),
        (
            "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date, "
            "category_id) VALUES (:u, :a, 'EGP', 'expense', 0, '2026-12-01', :groceries)",
            "ck_ledger_entries_amount_positive",
        ),
        (
            "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date, "
            "transfer_id, description) VALUES (:u, :a, 'EGP', 'transfer_out', 5, '2026-12-02', "
            ":t, 'x')",
            "ck_ledger_entries_leg_no_text",
        ),
        (
            "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date, "
            "transfer_id) VALUES (:u, :a, 'EGP', 'transfer_out', 5, '2026-12-02', :t)",
            "uq_ledger_entries_transfer_id_kind",
        ),
        (
            "INSERT INTO transfers (user_id, from_account_id, to_account_id, currency, amount, "
            "transfer_date) VALUES (:u, :a, :a, 'EGP', 5, '2026-12-02')",
            "ck_transfers_accounts_differ",
        ),
        (
            "INSERT INTO budgets (user_id, category_id, currency, month, amount) "
            "VALUES (:u, :salary, 'EGP', '2026-12-01', 10)",
            "fk_budgets_category_id_category_type_categories",
        ),
        (
            "INSERT INTO budgets (user_id, category_id, currency, month, amount) "
            "VALUES (:u, :groceries, 'EGP', '2026-12-02', 10)",
            "ck_budgets_month_first_day",
        ),
        (
            "INSERT INTO accounts (user_id, name, type, currency) "
            "VALUES (:u, 'Wallet', 'cash', 'EGP')",
            "uq_accounts_user_id_name",
        ),
        (
            "INSERT INTO accounts (user_id, name, type, currency) VALUES (:u, 'X', 'cash', 'egp')",
            "ck_accounts_currency_format",
        ),
        (
            "INSERT INTO categories (user_id, name, type) VALUES (:u, 'COFFEE', 'expense')",
            "uq_categories_user_name",
        ),
        ("UPDATE users SET role = 'admin' WHERE id = :u", "ck_users_role_user"),
        ("UPDATE users SET status = 'locked' WHERE id = :u", "ck_users_status_active"),
        (
            "INSERT INTO refresh_tokens (family_id, token_hash, expires_at) "
            "SELECT id, :hash, now() + interval '1 day' FROM token_families WHERE user_id = :u",
            "uq_refresh_tokens_family_id_unused",
        ),
    ],
)
def test_backstop(db_connection: Connection, graph: Graph, sql: str, constraint: str) -> None:
    params = {
        "u": graph.user_id,
        "a": graph.account_id,
        "t": graph.transfer_id,
        "salary": SALARY,
        "groceries": GROCERIES,
        "hash": uuid.uuid4().bytes * 2,
    }
    names = text(sql).compile().params
    assert violated_constraint(db_connection, sql, **{k: params[k] for k in names}) == constraint


def test_another_users_account_cannot_be_referenced(
    db_connection: Connection, graph: Graph
) -> None:
    """The composite key includes user_id, so an entry cannot point at someone else's account."""
    from tests.db.schema.support import build_graph

    stranger = build_graph(db_connection)
    assert (
        violated_constraint(
            db_connection,
            "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date, "
            "category_id) VALUES (:u, :a, 'EGP', 'expense', 1, '2026-12-01', :c)",
            u=stranger.user_id,
            a=graph.account_id,
            c=GROCERIES,
        )
        == "fk_ledger_entries_account_id_user_id_currency_accounts"
    )
