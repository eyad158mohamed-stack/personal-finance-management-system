"""FR-CAT-01, DQ-05, DR-24: the ten system categories with fixed literal ids."""

import uuid

import pytest
from sqlalchemy import Connection, text

from tests.db.schema.support import violated_constraint

pytestmark = pytest.mark.db

EXPECTED = {
    ("00000000-0000-4000-8000-000000000001", "Salary", "income"),
    ("00000000-0000-4000-8000-000000000002", "Freelance", "income"),
    ("00000000-0000-4000-8000-000000000003", "Other income", "income"),
    ("00000000-0000-4000-8000-000000000101", "Groceries", "expense"),
    ("00000000-0000-4000-8000-000000000102", "Rent", "expense"),
    ("00000000-0000-4000-8000-000000000103", "Transport", "expense"),
    ("00000000-0000-4000-8000-000000000104", "Utilities", "expense"),
    ("00000000-0000-4000-8000-000000000105", "Entertainment", "expense"),
    ("00000000-0000-4000-8000-000000000106", "Health", "expense"),
    ("00000000-0000-4000-8000-000000000107", "Other", "expense"),
}


def test_system_categories_are_seeded(db_connection: Connection) -> None:
    rows = db_connection.execute(
        text("SELECT id, name, type FROM categories WHERE user_id IS NULL")
    ).all()
    assert {(str(i), n, t) for i, n, t in rows} == EXPECTED


def test_a_second_system_category_with_the_same_name_is_refused(
    db_connection: Connection,
) -> None:
    # Case-insensitive (lower(name)), so a later seed migration cannot add a clash.
    assert (
        violated_constraint(
            db_connection,
            "INSERT INTO categories (id, name, type) VALUES (:i, 'SALARY', 'income')",
            i=uuid.uuid4(),
        )
        == "uq_categories_system_name"
    )
