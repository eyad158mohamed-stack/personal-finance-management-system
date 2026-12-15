"""`transfers` table (D3 §4.9, §5.4; FR-TRF-01 to 07, ADR-0004, ADR-0030)."""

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


class Transfer(Base):
    __tablename__ = "transfers"
    __table_args__ = (
        # C-17: both accounts have the transfer's owner and currency (DP-02).
        ForeignKeyConstraint(
            ["from_account_id", "user_id", "currency"],
            ["accounts.id", "accounts.user_id", "accounts.currency"],
        ),
        ForeignKeyConstraint(
            ["to_account_id", "user_id", "currency"],
            ["accounts.id", "accounts.user_id", "accounts.currency"],
        ),
        CheckConstraint("to_account_id <> from_account_id", name="accounts_differ"),  # C-18
        currency_format_check(),
        CheckConstraint("amount > 0", name="amount_positive"),  # C-13
        CheckConstraint("char_length(description) <= 255", name="description_length"),  # C-20
        UniqueConstraint("id", "user_id", "currency"),  # I-17: target of the legs' FK
        Index("ix_transfers_user_id_date", "user_id", text("transfer_date DESC"), "id"),  # I-15
        Index("ix_transfers_from_account_id", "from_account_id"),  # I-16
        Index("ix_transfers_to_account_id", "to_account_id"),  # I-16
    )

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    from_account_id: Mapped[uuid.UUID]
    to_account_id: Mapped[uuid.UUID]
    currency: Mapped[CurrencyCode]
    amount: Mapped[MoneyValue]
    transfer_date: Mapped[date] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[Timestamp]
    updated_at: Mapped[Timestamp]
