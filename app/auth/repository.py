"""User persistence for `auth` (ADR-0016). Repositories never commit (ADR-0020)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.auth.models import PasswordResetToken, RefreshToken, TokenFamily, User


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


def find_user_by_email(session: Session, email: str) -> User | None:
    return session.scalars(select(User).where(User.email == email)).one_or_none()


def lock_user(session: Session, user_id: uuid.UUID, *, share: bool) -> User | None:
    """ADR-0005 rules 24, 25: `FOR SHARE` for sign-in, `FOR UPDATE` for a password change.
    Always re-reads the row (the stored hash is compared against a copy)."""
    statement = (
        select(User)
        .where(User.id == user_id)
        .with_for_update(read=share)
        .execution_options(populate_existing=True)
    )
    return session.scalars(statement).one_or_none()


def set_password_hash(session: Session, user_id: uuid.UUID, password_hash: str) -> None:
    session.execute(
        update(User)
        .where(User.id == user_id)
        .values(password_hash=password_hash, updated_at=func.now())
    )


def add_family(session: Session, user_id: uuid.UUID, now: datetime) -> uuid.UUID:
    family_id: uuid.UUID = session.scalars(
        insert(TokenFamily).values(user_id=user_id, created_at=now).returning(TokenFamily.id)
    ).one()
    return family_id


def add_refresh_token(
    session: Session, family_id: uuid.UUID, token_hash: bytes, now: datetime, expires_at: datetime
) -> None:
    session.execute(
        insert(RefreshToken).values(
            family_id=family_id, token_hash=token_hash, created_at=now, expires_at=expires_at
        )
    )


def find_refresh_token(session: Session, token_hash: bytes) -> RefreshToken | None:
    """Unlocked lookup (ADR-0005 rule 15 (a)); read again after the family lock."""
    statement = (
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .execution_options(populate_existing=True)
    )
    return session.scalars(statement).one_or_none()


def lock_family(session: Session, family_id: uuid.UUID) -> TokenFamily | None:
    """ADR-0005 rule 13: every rotation, revocation or classification locks the family."""
    statement = (
        select(TokenFamily)
        .where(TokenFamily.id == family_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return session.scalars(statement).one_or_none()


def mark_used(session: Session, token_id: uuid.UUID, now: datetime) -> None:
    session.execute(update(RefreshToken).where(RefreshToken.id == token_id).values(used_at=now))


def revoke_family(session: Session, family_id: uuid.UUID, now: datetime) -> None:
    session.execute(
        update(TokenFamily)
        .where(TokenFamily.id == family_id, TokenFamily.revoked_at.is_(None))
        .values(revoked_at=now)
    )


def revoke_all_families(session: Session, user_id: uuid.UUID, now: datetime) -> None:
    """ADR-0005 rule 24 (b); runs under the user FOR UPDATE lock."""
    session.execute(
        update(TokenFamily)
        .where(TokenFamily.user_id == user_id, TokenFamily.revoked_at.is_(None))
        .values(revoked_at=now)
    )


def delete_reset_tokens(session: Session, user_id: uuid.UUID) -> None:
    session.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id))


def find_reset_token(session: Session, token_hash: bytes) -> tuple[Any, ...] | None:
    """D3 §4.5 rule (a), C-1 (1): one unlocked lookup; the row's id, owner, expiry and the
    owner's normalised email, even when the token has expired."""
    statement = (
        select(
            PasswordResetToken.id,
            PasswordResetToken.user_id,
            PasswordResetToken.expires_at,
            User.email,
        )
        .join(User, User.id == PasswordResetToken.user_id)
        .where(PasswordResetToken.token_hash == token_hash)
    )
    row = session.execute(statement).one_or_none()
    return None if row is None else tuple(row)


def lock_reset_token(
    session: Session, token_id: uuid.UUID, token_hash: bytes
) -> PasswordResetToken | None:
    """C-1 (3), DP-08: the reset-token row `FOR UPDATE`, after the user."""
    statement = (
        select(PasswordResetToken)
        .where(PasswordResetToken.id == token_id, PasswordResetToken.token_hash == token_hash)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return session.scalars(statement).one_or_none()


def replace_reset_token(
    session: Session, user_id: uuid.UUID, token_hash: bytes, now: datetime, expires_at: datetime
) -> None:
    """DP-08, ADR-0031: one row per user; a new request replaces the previous token."""
    statement = pg_insert(PasswordResetToken).values(
        user_id=user_id, token_hash=token_hash, created_at=now, expires_at=expires_at
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=[PasswordResetToken.user_id],
            set_={"token_hash": token_hash, "created_at": now, "expires_at": expires_at},
        )
    )


def delete_user(session: Session, user_id: uuid.UUID) -> None:
    """ADR-0017: one delete; the foreign keys cascade to everything the user owns."""
    session.execute(delete(User).where(User.id == user_id))
