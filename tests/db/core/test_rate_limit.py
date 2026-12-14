"""core.rate_limit against PostgreSQL (ADR-0023 items 2 to 10, D6 §3.6)."""

import dataclasses
import hashlib
import hmac
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import RateLimited
from app.core.rate_limit import Limit, RateLimiter
from tests.support import TEST_RL_KEY, make_settings

pytestmark = pytest.mark.db

NOW = datetime(2026, 12, 15, 10, 7, 30, tzinfo=UTC)
SUBJECTS = {"sign_in": "eyad@example.com"}


@pytest.fixture
def limiter() -> RateLimiter:
    return RateLimiter.from_settings(make_settings())


def rows(session: Session) -> list[tuple[str, int, int]]:
    result = session.execute(
        text(
            "SELECT scope, key_version, count FROM rate_limit_counters ORDER BY scope, key_version"
        )
    )
    return [(scope, version, count) for scope, version, count in result]


def test_subject_is_the_scoped_hmac(limiter: RateLimiter) -> None:
    expected = hmac.new(
        TEST_RL_KEY.encode(), b"pfms-rate-limit|sign_in|eyad@example.com", hashlib.sha256
    ).digest()

    assert limiter.subject(1, "sign_in", "eyad@example.com") == expected
    assert limiter.subject(1, "reset_request", "eyad@example.com") != expected


def test_windows_are_fixed(limiter: RateLimiter) -> None:
    assert limiter.window("sign_in", NOW) == (
        datetime(2026, 12, 15, 10, 0, tzinfo=UTC),
        datetime(2026, 12, 15, 10, 15, tzinfo=UTC),
    )
    assert limiter.window("reset_request", NOW)[0] == datetime(2026, 12, 15, 10, tzinfo=UTC)


def test_increment_then_check(limiter: RateLimiter, rollback_session: Session) -> None:
    for _ in range(4):
        limiter.increment(rollback_session, SUBJECTS, NOW)
        limiter.check(rollback_session, SUBJECTS, NOW)
    limiter.increment(rollback_session, SUBJECTS, NOW)

    with pytest.raises(RateLimited) as exc_info:
        limiter.check(rollback_session, SUBJECTS, NOW)

    assert exc_info.value.retry_after == 450  # 10:07:30 to 10:15:00
    assert rows(rollback_session) == [("sign_in", 1, 5)]
    limiter.check(rollback_session, SUBJECTS, NOW + timedelta(minutes=8))  # next window


def test_retry_after_is_the_latest_limiting_window(
    limiter: RateLimiter, rollback_session: Session
) -> None:
    both = {"reset_complete": "eyad@example.com", "reset_complete_ip": "203.0.113.7"}
    tight = dataclasses.replace(
        limiter, limits={**limiter.limits, "reset_complete_ip": Limit(1, timedelta(hours=1))}
    )
    for _ in range(5):
        tight.increment(rollback_session, both, NOW)

    with pytest.raises(RateLimited) as exc_info:
        tight.check(rollback_session, both, NOW)

    assert exc_info.value.retry_after == 3150  # the hour window ends at 11:00


def test_rotation_keeps_counting(limiter: RateLimiter, rollback_session: Session) -> None:
    """ADR-0023 items 6 and 7: the check sums every key version; increments use the current."""
    for _ in range(3):
        limiter.increment(rollback_session, SUBJECTS, NOW)
    rotated = RateLimiter.from_settings(
        make_settings(
            rl_key_current_version=2,
            rl_key_current=SecretStr("a-second-rate-limit-key-of-32-bytes-or-more"),
            rl_key_previous_version=1,
            rl_key_previous=SecretStr(TEST_RL_KEY),
        )
    )
    for _ in range(2):
        rotated.increment(rollback_session, SUBJECTS, NOW)

    with pytest.raises(RateLimited):
        rotated.check(rollback_session, SUBJECTS, NOW)
    assert rows(rollback_session) == [("sign_in", 1, 3), ("sign_in", 2, 2)]


def test_sweep_removes_a_bounded_batch_of_expired_rows(
    limiter: RateLimiter, rollback_session: Session
) -> None:
    small = dataclasses.replace(limiter, sweep_batch=2)
    for n in range(3):
        small.increment(rollback_session, {"sign_in": f"old{n}@example.com"}, NOW)

    small.increment(rollback_session, SUBJECTS, NOW + timedelta(hours=2))

    assert len(rows(rollback_session)) == 2  # two expired rows swept, one left for next time


def test_forget_removes_every_key_version(limiter: RateLimiter, rollback_session: Session) -> None:
    """ADR-0023 item 10: email-keyed scopes only; IP counters stay until they expire."""
    limiter.increment(rollback_session, {**SUBJECTS, "reset_complete_ip": "203.0.113.7"}, NOW)
    limiter.increment(rollback_session, {"reset_request": "eyad@example.com"}, NOW)

    limiter.forget(
        rollback_session,
        {scope: "eyad@example.com" for scope in ("sign_in", "reset_request", "reset_complete")},
    )

    assert rows(rollback_session) == [("reset_complete_ip", 1, 1)]
