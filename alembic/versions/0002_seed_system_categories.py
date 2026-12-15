"""Seed the ten system categories (D3 §4.7, DQ-05) with fixed literal UUIDs (DR-24).

Fixed ids make the seed identical in every environment, so tests and clients can refer to a
system category without looking it up.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM_CATEGORIES: tuple[tuple[str, str, str], ...] = (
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
)

_categories = sa.table(
    "categories",
    sa.column("id", sa.Uuid()),
    sa.column("user_id", sa.Uuid()),
    sa.column("name", sa.Text()),
    sa.column("type", sa.Text()),
)


def upgrade() -> None:
    op.bulk_insert(
        _categories,
        [{"id": i, "user_id": None, "name": n, "type": t} for i, n, t in SYSTEM_CATEGORIES],
    )


def downgrade() -> None:
    op.execute(
        _categories.delete().where(_categories.c.id.in_([i for i, _, _ in SYSTEM_CATEGORIES]))
    )
