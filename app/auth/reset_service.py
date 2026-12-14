"""Password reset and account deletion (D5 E-06, E-07, E-11).

ADR-0011 and ADR-0028 (request path and background delivery, SD-10), ADR-0023 item 12 and
ADR-0021 S2 (completion counters, SD-11), ADR-0017 and ADR-0023 item 10 (deletion, SD-12),
ADR-0025 (credential work outside any transaction). The reset token, its hash, the link, the
message and the address never reach a log or a response (SEC-AUTH-07).
"""

import functools
import logging
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime, timedelta
from typing import NoReturn

from sqlalchemy.orm import Session

from app.auth import password_policy, repository
from app.auth.service import Credentials
from app.auth.token_service import CurrentPasswordIncorrect, _verifies, count_failures
from app.core.db import (
    assert_no_transaction,
    end_read_transaction,
    persist_security_state_then_raise,
    transaction,
)
from app.core.email import EmailSender
from app.core.errors import AuthenticationFailed, BusinessRuleViolation, Conflict
from app.core.identity import normalize_email
from app.core.rate_limit import RateLimiter
from app.core.security import new_opaque_token, opaque_token_hash

logger = logging.getLogger(__name__)

RESET_TOKEN_LIFETIME = timedelta(minutes=30)  # SEC-AUTH-06
RESET_SUBJECT = "Reset your PFMS password"
EMAIL_SCOPES = ("sign_in", "reset_request", "reset_complete")  # ADR-0023 item 10


class ResetTokenInvalid(BusinessRuleViolation):
    code = "reset_token_invalid"
    detail = "The reset token is invalid or has expired."


# E-06 request (ADR-0028 item 1)


def request_reset(
    session: Session, limiter: RateLimiter, email: str, now: datetime
) -> uuid.UUID | None:
    """The same work for every email. Returns the user to send to, if there is one; the
    router schedules delivery only after this commit (ADR-0016 rule 7)."""
    email = normalize_email(email)
    subjects = {"reset_request": email}
    with transaction(session):
        limiter.check(session, subjects, now)  # 429 writes nothing
        limiter.increment(session, subjects, now)  # registered or not (ADR-0011 rule 3)
        user = repository.find_user_by_email(session, email)
        return None if user is None else user.id


def deliver_reset(
    open_session: Callable[[], AbstractContextManager[Session]],
    sender: EmailSender,
    reset_url: str | None,
    user_id: uuid.UUID,
    now: datetime,
) -> None:
    """ADR-0028 item 2: own Session; lock the user FOR KEY SHARE, commit the token, then send."""
    token, token_hash = new_opaque_token()
    with open_session() as session:
        user = repository.get_user(session, user_id, key_share=True)
        if user is None:  # deleted meanwhile: no token, no email
            session.rollback()
            logger.info("auth.reset_skipped reason=user_gone")
            return
        address = user.email
        with transaction(session):
            repository.replace_reset_token(
                session, user_id, token_hash, now, now + RESET_TOKEN_LIFETIME
            )
    try:
        sender.send(address, RESET_SUBJECT, _reset_body(token, reset_url))
    except Exception as exc:  # ADR-0011 rule 1: the user asks again; only safe fields logged
        logger.error(
            "auth.reset_delivery_failed",
            extra={"user_id": str(user_id), "error_type": type(exc).__name__},
        )


def _reset_body(token: str, reset_url: str | None) -> str:
    """DR-32 (D6 §3.7): the token travels in the URL fragment, never the query."""
    lines = [
        "Someone asked to reset the password of your PFMS account.",
        "",
        f"Reset token: {token}",
        "It expires in 30 minutes and can be used once.",
    ]
    if reset_url:
        lines += ["", f"Or open this link: {reset_url}#token={token}"]
    lines += ["", "If you did not ask for this, ignore this message; your password is unchanged."]
    return "\n".join(lines)


# E-07 completion (SD-11, ADR-0023 item 12)


def complete_reset(
    session: Session,
    credentials: Credentials,
    limiter: RateLimiter,
    token: str,
    new_password: str,
    client: str,
    now: datetime,
) -> None:
    token_hash = opaque_token_hash(token)
    row = repository.find_reset_token(session, token_hash)  # (a) unlocked, fixes the set
    subjects = {"reset_complete_ip": client}
    if row is not None:
        token_id, user_id, expires_at, email = row  # (b) saved before any rollback
        subjects["reset_complete"] = email
    limiter.check(session, subjects, now)  # (c) 429 writes nothing
    end_read_transaction(session)
    assert_no_transaction(session)

    def fail(error: Exception) -> NoReturn:  # (d) S2 with the fixed set, never recomputed
        persist_security_state_then_raise(
            session, functools.partial(count_failures, limiter, subjects, now), error
        )

    if row is None or expires_at <= now:
        fail(ResetTokenInvalid())
    password = password_policy.normalize_password(new_password)
    try:
        password_policy.check(password, email, credentials.blocklist, field="new_password")
    except password_policy.PasswordPolicyViolation as violation:
        fail(violation)
    new_hash = credentials.hasher.hash(password)
    try:
        with transaction(session):
            if repository.lock_user(session, user_id, share=False) is None:  # C-1 (2)
                raise ResetTokenInvalid
            locked = repository.lock_reset_token(session, token_id, token_hash)  # C-1 (3)
            if locked is None or locked.user_id != user_id or locked.expires_at <= now:
                raise ResetTokenInvalid
            repository.set_password_hash(session, user_id, new_hash)
            repository.revoke_all_families(session, user_id, now)  # SEC-AUTH-06
            repository.delete_reset_tokens(session, user_id)
    except ResetTokenInvalid as error:  # rolled back by the helper
        fail(error)
    # (e) success increments neither counter


# E-11 deletion (SD-12, ADR-0017)


def delete_account(
    session: Session,
    credentials: Credentials,
    limiter: RateLimiter,
    user_id: uuid.UUID,
    password: str,
) -> None:
    user = repository.get_user(session, user_id)  # 1. read
    if user is None:
        raise AuthenticationFailed
    email, stored_hash = user.email, user.password_hash
    end_read_transaction(session)  # 2.
    assert_no_transaction(session)  # 3. verify with nothing held; not rate-limited (L-1)
    if not _verifies(credentials, stored_hash, password_policy.normalize_password(password)):
        raise CurrentPasswordIncorrect
    with transaction(session):  # 4. locked write
        locked = repository.lock_user(session, user_id, share=False)  # DP-15A
        if locked is None:
            raise AuthenticationFailed
        if locked.password_hash != stored_hash:  # 5. revalidation
            raise Conflict
        limiter.forget(session, {scope: email for scope in EMAIL_SCOPES})
        repository.delete_user(session, user_id)
