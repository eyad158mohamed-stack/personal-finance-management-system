"""Registration and profile use cases (D5 E-01, E-08, E-09; SD-03)."""

import uuid
from dataclasses import dataclass
from typing import Any

from argon2 import PasswordHasher
from sqlalchemy.orm import Session

from app.auth import password_policy, repository
from app.auth.models import User
from app.auth.schemas import ProfileUpdate, RegisterRequest, UserProfile
from app.core.config import Settings
from app.core.currency import resolve_registration_currency
from app.core.db import assert_no_transaction, transaction
from app.core.errors import AuthenticationFailed, DomainError, register_constraint_error


class EmailAlreadyRegistered(DomainError):
    status = 409
    code = "email_already_registered"
    detail = "An account with this email address already exists."


# ADR-0025 item 5: no pre-check; the unique index on the normalised email decides (D3 I-01).
register_constraint_error("uq_users_email", EmailAlreadyRegistered)


@dataclass(frozen=True, slots=True)
class Credentials:
    """What the credential flows need, built once at startup (D6 §2.3)."""

    hasher: PasswordHasher
    blocklist: frozenset[str]
    dummy_hash: str  # verified for unknown emails, so both paths cost the same (D6 §3.2)


def _profile(user: User) -> UserProfile:
    return UserProfile.model_validate(user, from_attributes=True)


def register(
    session: Session, settings: Settings, credentials: Credentials, body: RegisterRequest
) -> UserProfile:
    """ADR-0025 item 5, ADR-0029 item 3: currency, policy and hashing all run before the first
    SQL statement; then one transaction with the INSERT. `body.email` is already normalised."""
    currency = resolve_registration_currency(
        body.default_currency,
        body.country,
        settings.country_currency_map,
        settings.fallback_currency,
    )
    password = password_policy.normalize_password(body.password)
    password_policy.check(password, body.email, credentials.blocklist, field="password")
    assert_no_transaction(session)  # ADR-0025 item 1; T-CRED-4
    password_hash = credentials.hasher.hash(password)
    with transaction(session):
        user = repository.add_user(
            session,
            email=body.email,
            password_hash=password_hash,
            full_name=body.full_name,
            default_currency=currency,
        )
        profile = _profile(user)
    return profile


def get_profile(session: Session, user_id: uuid.UUID) -> UserProfile:
    user = repository.get_user(session, user_id)
    if user is None:  # deleted after the token check
        raise AuthenticationFailed
    return _profile(user)


def update_profile(session: Session, user_id: uuid.UUID, body: ProfileUpdate) -> UserProfile:
    """E-09 (ADR-0027, ADR-0033 r2; DR-05): an empty body writes nothing."""
    changes: dict[str, Any] = body.model_dump(exclude_unset=True)
    if not changes:
        return get_profile(session, user_id)
    with transaction(session):
        user = repository.update_user(session, user_id, changes)
        if user is None:
            raise AuthenticationFailed
        profile = _profile(user)
    return profile
