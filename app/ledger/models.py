"""`ledger_entries`, the single ledger table (D3 §4.10, §5; ADR-0003, ADR-0004, ADR-0015).

Income and expense entries are the API's transactions; `transfer_out` and `transfer_in` are
the two legs of a transfer. Balances are computed from these rows, never stored.
"""

import uuid
from datetime import date

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CurrencyCode, MoneyValue, Timestamp, UuidPk, currency_format_check

ENTRY_KINDS = ("income", "expense", "transfer_out", "transfer_in")


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        # C-17: same owner and currency as the account (DP-02); NO ACTION blocks FR-ACC-06/07.
        ForeignKeyConstraint(
            ["account_id", "user_id", "currency"],
            ["accounts.id", "accounts.user_id", "accounts.currency"],
        ),
        # C-16: category type equals the entry kind (DP-03); MATCH SIMPLE skips null categories.
        ForeignKeyConstraint(["category_id", "kind"], ["categories.id", "categories.type"]),
        # Deleting a transfer deletes both legs (FR-TRF-05).
        ForeignKeyConstraint(
            ["transfer_id", "user_id", "currency"],
            ["transfers.id", "transfers.user_id", "transfers.currency"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "kind IN ('income', 'expense', 'transfer_out', 'transfer_in')", name="kind_values"
        ),  # C-15
        CheckConstraint(
            "(kind IN ('income', 'expense')) = (category_id IS NOT NULL)", name="category_iff_txn"
        ),
        CheckConstraint(
            "(kind IN ('transfer_out', 'transfer_in')) = (transfer_id IS NOT NULL)",
            name="transfer_iff_leg",
        ),
        CheckConstraint(
            "transfer_id IS NULL OR (description IS NULL AND notes IS NULL)", name="leg_no_text"
        ),
        CheckConstraint("amount > 0", name="amount_positive"),  # C-13
        CheckConstraint("char_length(description) <= 255", name="description_length"),  # C-20
        CheckConstraint("char_length(notes) <= 2000", name="notes_length"),  # C-20
        currency_format_check(),
        UniqueConstraint("transfer_id", "kind"),  # C-19, I-23
        Index(  # I-18: balance with index-only scans; FK check on account delete
            "ix_ledger_entries_account_id",
            "account_id",
            postgresql_include=["kind", "amount"],
        ),
        Index(  # I-19: transaction list, default sort and pagination
            "ix_ledger_entries_txn_list",
            "user_id",
            text("entry_date DESC"),
            text("created_at DESC"),
            "id",
            postgresql_where=text("transfer_id IS NULL"),
        ),
        Index(  # I-20: reports
            "ix_ledger_entries_reports",
            "user_id",
            "currency",
            "entry_date",
            postgresql_include=["kind", "amount", "category_id"],
            postgresql_where=text("transfer_id IS NULL"),
        ),
        Index(  # I-21: budget spent
            "ix_ledger_entries_budget_spent",
            "user_id",
            "category_id",
            "entry_date",
            postgresql_include=["amount", "currency"],
            postgresql_where=text("kind = 'expense'"),
        ),
        Index("ix_ledger_entries_category_id", "category_id"),  # I-22
        Index("ix_ledger_entries_user_id", "user_id"),  # I-24: user cascade
    )

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    account_id: Mapped[uuid.UUID]
    currency: Mapped[CurrencyCode]
    kind: Mapped[str] = mapped_column(Text)
    amount: Mapped[MoneyValue]
    entry_date: Mapped[date] = mapped_column(Date)
    category_id: Mapped[uuid.UUID | None]
    transfer_id: Mapped[uuid.UUID | None]
    description: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[Timestamp]
    updated_at: Mapped[Timestamp]
