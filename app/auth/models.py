"""`auth` tables (D3 §4.1 to §4.4, §10; ADR-0005, ADR-0031)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, CurrencyCode, Timestamp, UuidPk, currency_format_check


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("char_length(email) <= 254", name="email_length"),  # C-25
        CheckConstraint("char_length(full_name) BETWEEN 1 AND 100", name="full_name_length"),
        CheckConstraint("role = 'user'", name="role_user"),  # C-02, NFR-MNT-06
        CheckConstraint("status = 'active'", name="status_active"),  # C-02
        currency_format_check("default_currency"),
    )

    id: Mapped[UuidPk]
    email: Mapped[str] = mapped_column(Text, unique=True)  # normalised form only (C-01)
    password_hash: Mapped[str] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(Text)
    default_currency: Mapped[CurrencyCode]
    time_zone: Mapped[str] = mapped_column(Text, server_default=text("'UTC'"))
    role: Mapped[str] = mapped_column(Text, server_default=text("'user'"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'active'"))
    created_at: Mapped[Timestamp]
    updated_at: Mapped[Timestamp]


class TokenFamily(Base):
    __tablename__ = "token_families"

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,  # I-02
    )
    created_at: Mapped[Timestamp]
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        CheckConstraint("octet_length(token_hash) = 32", name="token_hash_length"),  # C-22
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
        # C-04: at most one unused token per family (ADR-0005 rule 12, DP-07).
        Index(
            "uq_refresh_tokens_family_id_unused",
            "family_id",
            unique=True,
            postgresql_where=text("used_at IS NULL"),
        ),
    )

    id: Mapped[UuidPk]
    family_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("token_families.id", ondelete="CASCADE"),
        index=True,  # I-04
    )
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)  # I-03
    created_at: Mapped[Timestamp]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        CheckConstraint("octet_length(token_hash) = 32", name="token_hash_length"),
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
    )

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,  # C-05, I-06
    )
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)  # I-06
    created_at: Mapped[Timestamp]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
