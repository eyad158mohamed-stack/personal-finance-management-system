"""`accounts` table (D3 §4.6; FR-ACC-01 to 07, ADR-0003: no balance column)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CurrencyCode, MoneyValue, Timestamp, UuidPk, currency_format_check

ACCOUNT_TYPES = ("checking", "savings", "cash", "credit_card", "other")


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="name_length"),  # C-25
        CheckConstraint(
            "type IN ('checking', 'savings', 'cash', 'credit_card', 'other')", name="type_values"
        ),  # C-07
        currency_format_check(),
        UniqueConstraint("user_id", "name"),  # C-06, I-09: case-sensitive (DQ-01)
        # I-10: target of the composite FKs that force same owner and currency (DP-02).
        UniqueConstraint("id", "user_id", "currency"),
    )

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(Text)
    currency: Mapped[CurrencyCode]
    opening_balance: Mapped[MoneyValue] = mapped_column(server_default=text("0"))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[Timestamp]
    updated_at: Mapped[Timestamp]

    @property
    def archived(self) -> bool:
        return self.archived_at is not None
