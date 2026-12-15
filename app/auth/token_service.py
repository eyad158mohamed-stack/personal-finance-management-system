"""Sign-in, refresh, sign-out and password change (D5 E-03, E-04, E-05, E-10).

ADR-0005 (token families), ADR-0020 rule 9 (sign-in), ADR-0021 S3 (reuse revocation),
ADR-0025 (credential work outside transactions). One `now` per request (ADR-0005 rule 14).
"""

import functools
import uuid
from collections.abc import Mapping
from datetime import datetime, timedelta

from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy.orm import Session

from app.auth import password_policy, repository
from app.auth.schemas import TokenPair
from app.auth.service import Credentials
from app.core.db import (
    allowlisted_security_state,
    assert_no_transaction,
    end_read_transaction,
    persist_security_state_then_raise,
    transaction,
)
from app.core.errors import AuthenticationFailed, BusinessRuleViolation, Conflict
from app.core.identity import normalize_email
from app.core.rate_limit import RateLimiter
from app.core.security import (
    ACCESS_TOKEN_LIFETIME,
    KeyRing,
    issue_access_token,
    new_opaque_token,
    opaque_token_hash,
)

REFRESH_TOKEN_LIFETIME = timedelta(days=7)  # SEC-AUTH-03


class CurrentPasswordIncorrect(BusinessRuleViolation):
    code = "current_password_incorrect"
    detail = "The current password is incorrect."


def _issue(
    session: Session, ring: KeyRing, user_id: uuid.UUID, family_id: uuid.UUID, now: datetime
) -> TokenPair:
    """Adds the family's next refresh token (the caller's transaction commits it)."""
    refresh_token, token_hash = new_opaque_token()  # ADR-0005 rule 2: only the hash is stored
    repository.add_refresh_token(session, family_id, token_hash, now, now + REFRESH_TOKEN_LIFETIME)
    return TokenPair(
        access_token=issue_access_token(ring, user_id, now),
        expires_in=int(ACCESS_TOKEN_LIFETIME.total_seconds()),
        refresh_token=refresh_token,
    )


def _verifies(credentials: Credentials, password_hash: str, password: str) -> bool:
    try:
        return credentials.hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):  # mismatch, or a hash that cannot be read
        return False


@allowlisted_security_state
def count_failures(
    limiter: RateLimiter, subjects: Mapping[str, str], now: datetime, session: Session
) -> None:
    """ADR-0021 S1 (failed sign-in) and S2 (failed reset completion): only the counters."""
    limiter.increment(session, subjects, now)


def sign_in(
    session: Session,
    ring: KeyRing,
    credentials: Credentials,
    limiter: RateLimiter,
    email: str,
    password: str,
    now: datetime,
) -> TokenPair:
    """ADR-0020 rule 9 (a) to (f). Known and unknown emails take the same path and the same
    Argon2 cost (dummy hash), and fail with the same 401 (SEC-AUTH-05)."""
    email = normalize_email(email)
    subjects = {"sign_in": email}  # ADR-0023 items 2 and 11: the same key, known or not
    limiter.check(session, subjects, now)  # (a) the first statement; 429 writes nothing
    user = repository.find_user_by_email(session, email)
    user_id, stored_hash = (user.id, user.password_hash) if user else (None, None)  # (b)
    end_read_transaction(session)  # (c)
    assert_no_transaction(session)  # (d)
    valid = _verifies(  # (e)
        credentials,
        stored_hash or credentials.dummy_hash,
        password_policy.normalize_password(password),
    )
    if user_id is None or not valid:
        persist_security_state_then_raise(
            session,
            functools.partial(count_failures, limiter, subjects, now),
            AuthenticationFailed(),
        )
    with transaction(session):  # (f)
        locked = repository.lock_user(session, user_id, share=True)
        if locked is None or locked.password_hash != stored_hash:
            raise AuthenticationFailed  # password changed or user deleted meanwhile
        family_id = repository.add_family(session, user_id, now)
        pair = _issue(session, ring, user_id, family_id, now)
    return pair


@allowlisted_security_state
def _revoke_reused_family(family_id: uuid.UUID, now: datetime, session: Session) -> None:
    """ADR-0021 item 4 steps (iii) and (iv): relock by the saved ID, then revoke if active.
    A family that is gone or already revoked needs nothing."""
    family = repository.lock_family(session, family_id)
    if family is not None and family.revoked_at is None:
        repository.revoke_family(session, family_id, now)


def refresh(session: Session, ring: KeyRing, refresh_token: str, now: datetime) -> TokenPair:
    """ADR-0005 rule 15: one transaction, decided under the family lock."""
    with transaction(session):
        found = repository.find_refresh_token(session, opaque_token_hash(refresh_token))  # (a)
        if found is None:
            raise AuthenticationFailed
        family_id = found.family_id
        family = repository.lock_family(session, family_id)  # (b)
        token = repository.find_refresh_token(session, opaque_token_hash(refresh_token))  # (c)
        if family is None or token is None or family.revoked_at is not None:  # case 1
            raise AuthenticationFailed
        if token.expires_at <= now:  # case 2
            raise AuthenticationFailed
        if token.used_at is not None:  # case 3: genuine reuse (ADR-0021 S3)
            persist_security_state_then_raise(
                session,
                functools.partial(_revoke_reused_family, family_id, now),
                AuthenticationFailed(),
            )
        repository.mark_used(session, token.id, now)  # case 4: rotate
        pair = _issue(session, ring, family.user_id, family_id, now)
    return pair


def sign_out(session: Session, refresh_token: str, now: datetime) -> None:
    """ADR-0005 rule 23; D5 E-05: 204 for an unknown token too (N-9)."""
    with transaction(session):
        found = repository.find_refresh_token(session, opaque_token_hash(refresh_token))
        if found is not None and repository.lock_family(session, found.family_id) is not None:
            repository.revoke_family(session, found.family_id, now)


def change_password(
    session: Session,
    credentials: Credentials,
    user_id: uuid.UUID,
    current_password: str,
    new_password: str,
    now: datetime,
) -> None:
    """ADR-0025 items 2 to 4 (SD-09). Nothing is written before the locked step."""
    user = repository.get_user(session, user_id)  # 1. read
    if user is None:
        raise AuthenticationFailed
    email, stored_hash = user.email, user.password_hash
    end_read_transaction(session)  # 2.
    assert_no_transaction(session)  # 3. credential work, nothing held
    if not _verifies(
        credentials, stored_hash, password_policy.normalize_password(current_password)
    ):
        raise CurrentPasswordIncorrect
    password = password_policy.normalize_password(new_password)
    password_policy.check(password, email, credentials.blocklist, field="new_password")
    new_hash = credentials.hasher.hash(password)
    with transaction(session):  # 4. locked write
        locked = repository.lock_user(session, user_id, share=False)
        if locked is None:
            raise AuthenticationFailed
        if locked.password_hash != stored_hash:  # 5. revalidation
            raise Conflict
        repository.set_password_hash(session, user_id, new_hash)
        repository.delete_reset_tokens(session, user_id)
        repository.revoke_all_families(session, user_id, now)  # FR-AUTH-07
