"""`categories` table (D3 §4.7; FR-CAT-01 to 05). A null `user_id` is a system category."""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamp, UuidPk

CATEGORY_TYPES = ("income", "expense")


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="name_length"),  # C-25
        CheckConstraint("type IN ('income', 'expense')", name="type_values"),  # C-09
        UniqueConstraint("id", "type"),  # I-11: composite FK target for type matching (DP-03)
        # C-08, I-11: case-insensitive names per owner and type.
        Index(
            "uq_categories_system_name",
            func.lower(text("name")),
            "type",
            unique=True,
            postgresql_where=text("user_id IS NULL"),
        ),
        Index(
            "uq_categories_user_name",
            "user_id",
            func.lower(text("name")),
            "type",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
        ),
    )

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(Text)
    created_at: Mapped[Timestamp]
    updated_at: Mapped[Timestamp]

    @property
    def is_system(self) -> bool:
        return self.user_id is None
