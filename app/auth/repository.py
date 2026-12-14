"""User persistence for `auth` (ADR-0016). Repositories never commit (ADR-0020)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User


def get_user(session: Session, user_id: uuid.UUID, *, key_share: bool = False) -> User | None:
    """`key_share`: `FOR KEY SHARE` on the user row, the first lock of every write route
    (ADR-0024 item 4)."""
    statement = select(User).where(User.id == user_id)
    if key_share:
        statement = statement.with_for_update(read=True, key_share=True)
    return session.scalars(statement).one_or_none()
