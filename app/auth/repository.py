"""User persistence for `auth` (ADR-0016). Repositories never commit (ADR-0020)."""

import uuid
from typing import Any

from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session

from app.auth.models import User


def get_user(session: Session, user_id: uuid.UUID, *, key_share: bool = False) -> User | None:
    """`key_share`: `FOR KEY SHARE` on the user row, the first lock of every write route
    (ADR-0024 item 4)."""
    statement = select(User).where(User.id == user_id)
    if key_share:
        statement = statement.with_for_update(read=True, key_share=True)
    return session.scalars(statement).one_or_none()


def add_user(
    session: Session, *, email: str, password_hash: str, full_name: str, default_currency: str
) -> User:
    """FR-AUTH-01: role, status and time zone come from the column defaults, never a request."""
    statement = (
        insert(User)
        .values(
            email=email,
            password_hash=password_hash,
            full_name=full_name,
            default_currency=default_currency,
        )
        .returning(User)
    )
    return session.scalars(statement).one()


def update_user(session: Session, user_id: uuid.UUID, changes: dict[str, Any]) -> User | None:
    """ADR-0033 r2: exactly the supplied columns plus `updated_at = now()`. The UPDATE is the
    user lock (ADR-0024 item 2); None when the user is gone."""
    statement = (
        update(User)
        .where(User.id == user_id)
        .values(**changes, updated_at=func.now())
        .returning(User)
        .execution_options(populate_existing=True)
    )
    return session.scalars(statement).one_or_none()
