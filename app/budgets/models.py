"""`budgets` table (D3 §4.8; FR-BUD-01 to 05)."""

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


class Budget(Base):
    __tablename__ = "budgets"
    __table_args__ = (
        # C-12: the composite FK proves the category is an expense category (DP-03).
        CheckConstraint("category_type = 'expense'", name="category_type_expense"),
        ForeignKeyConstraint(
            ["category_id", "category_type"], ["categories.id", "categories.type"]
        ),
        currency_format_check(),
        CheckConstraint("extract(day FROM month) = 1", name="month_first_day"),  # C-11
        CheckConstraint("amount > 0", name="amount_positive"),  # C-11, C-13
        UniqueConstraint("user_id", "category_id", "currency", "month"),  # C-10, I-12
        Index("ix_budgets_category_id", "category_id"),  # I-13
        Index("ix_budgets_user_id_month", "user_id", "month"),  # I-14
    )

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    category_id: Mapped[uuid.UUID]
    category_type: Mapped[str] = mapped_column(Text, server_default=text("'expense'"))
    currency: Mapped[CurrencyCode]
    month: Mapped[date] = mapped_column(Date)
    amount: Mapped[MoneyValue]
    created_at: Mapped[Timestamp]
    updated_at: Mapped[Timestamp]
