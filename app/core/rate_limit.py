"""PostgreSQL-backed rate limiting (ADR-0007, ADR-0023, D3 §4.5, D6 §3.6).

Fixed windows; one counter row per (scope, key version, HMAC subject, window start). The
check is read-only and sums every configured key version; the increment is one atomic upsert
under the current key followed by a bounded sweep of expired rows. Rate limiting is a
technical concern, so `core` owns this storage (D2 §6).
"""

import hashlib
import hmac
import ipaddress
import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    Text,
    delete,
    func,
    select,
    text,
    tuple_,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.config import Settings
from app.core.db import Base
from app.core.errors import RateLimited

logger = logging.getLogger(__name__)

# D6 §3.6: a bounded batch of expired rows (index I-08 on window_end keeps it cheap).
_SWEEP = text(
    "DELETE FROM rate_limit_counters WHERE ctid IN (SELECT ctid FROM rate_limit_counters "
    "WHERE window_end < :cutoff LIMIT :batch)"
)

SCOPES = ("sign_in", "reset_request", "reset_complete", "reset_complete_ip")


class RateLimitCounter(Base):
    __tablename__ = "rate_limit_counters"
    __table_args__ = (
        CheckConstraint(
            "scope IN ('sign_in', 'reset_request', 'reset_complete', 'reset_complete_ip')",
            name="scope_values",
        ),
        CheckConstraint("key_version > 0", name="key_version_positive"),
        CheckConstraint("octet_length(subject) = 32", name="subject_length"),  # C-22
        CheckConstraint("window_end > window_start", name="window_order"),  # C-23
        CheckConstraint("count > 0", name="count_positive"),
        Index("ix_rate_limit_counters_window_end", "window_end"),  # I-08: bounded sweep
    )

    # I-07: the primary key is the upsert conflict target (ADR-0023 item 5).
    scope: Mapped[str] = mapped_column(Text, primary_key=True)
    key_version: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    subject: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)  # HMAC, never raw
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    count: Mapped[int] = mapped_column(Integer)


@dataclass(frozen=True, slots=True)
class Limit:
    limit: int
    window: timedelta


@dataclass(frozen=True, slots=True)
class RateLimiter:
    """Built once at startup (D6 §2.3 step 4). `keys` maps key version to HMAC key."""

    current_version: int
    keys: Mapping[int, bytes]
    limits: Mapping[str, Limit]
    grace: timedelta
    sweep_batch: int

    @classmethod
    def from_settings(cls, settings: Settings) -> "RateLimiter":
        keys = {settings.rl_key_current_version: settings.rl_key_current.get_secret_value()}
        if settings.rl_key_previous is not None and settings.rl_key_previous_version:
            keys[settings.rl_key_previous_version] = settings.rl_key_previous.get_secret_value()
        limits = {
            scope: Limit(
                getattr(settings, f"rl_{scope}_limit"),
                timedelta(seconds=getattr(settings, f"rl_{scope}_window_seconds")),
            )
            for scope in SCOPES
        }
        return cls(
            current_version=settings.rl_key_current_version,
            keys={version: key.encode() for version, key in keys.items()},
            limits=limits,
            grace=timedelta(seconds=settings.rl_grace_seconds),
            sweep_batch=settings.rl_sweep_batch,
        )

    def subject(self, version: int, scope: str, subject_input: str) -> bytes:
        """ADR-0023 item 2: domain- and scope-separated HMAC; the raw input is never stored."""
        message = b"pfms-rate-limit|" + scope.encode() + b"|" + subject_input.encode("utf-8")
        return hmac.new(self.keys[version], message, hashlib.sha256).digest()

    def window(self, scope: str, now: datetime) -> tuple[datetime, datetime]:
        """The fixed window containing `now` (ADR-0023 item 4), aligned to the Unix epoch."""
        length = int(self.limits[scope].window.total_seconds())
        start = math.floor(now.timestamp() / length) * length
        window_start = datetime.fromtimestamp(start, UTC)
        return window_start, window_start + self.limits[scope].window

    def check(self, session: Session, subjects: Mapping[str, str], now: datetime) -> None:
        """ADR-0023 items 6 and 12 (c): read-only; 429 if any scope has reached its limit.
        `subjects` maps scope to subject input. Writes nothing."""
        retry_after = 0
        for scope, subject_input in subjects.items():
            window_start, window_end = self.window(scope, now)
            pairs = [(v, self.subject(v, scope, subject_input)) for v in self.keys]
            count = session.scalar(
                select(func.coalesce(func.sum(RateLimitCounter.count), 0)).where(
                    RateLimitCounter.scope == scope,
                    tuple_(RateLimitCounter.key_version, RateLimitCounter.subject).in_(pairs),
                    RateLimitCounter.window_start == window_start,
                )
            )
            if (count or 0) >= self.limits[scope].limit:
                seconds = math.ceil((window_end - now).total_seconds())
                retry_after = max(retry_after, seconds, 1)
        if retry_after:
            raise RateLimited(retry_after)

    def increment(self, session: Session, subjects: Mapping[str, str], now: datetime) -> None:
        """ADR-0023 items 5 and 9: one atomic upsert per scope under the current key, then a
        bounded sweep of expired rows. Runs inside the caller's transaction."""
        for scope, subject_input in subjects.items():
            window_start, window_end = self.window(scope, now)
            statement = insert(RateLimitCounter).values(
                scope=scope,
                key_version=self.current_version,
                subject=self.subject(self.current_version, scope, subject_input),
                window_start=window_start,
                window_end=window_end,
                count=1,
            )
            session.execute(
                statement.on_conflict_do_update(
                    index_elements=["scope", "key_version", "subject", "window_start"],
                    set_={"count": RateLimitCounter.count + 1},
                )
            )
        session.execute(_SWEEP, {"cutoff": now - self.grace, "batch": self.sweep_batch})

    def forget(self, session: Session, subjects: Mapping[str, str]) -> None:
        """ADR-0023 item 10: on account deletion, every window of every key version."""
        for scope, subject_input in subjects.items():
            pairs = [(v, self.subject(v, scope, subject_input)) for v in self.keys]
            session.execute(
                delete(RateLimitCounter).where(
                    RateLimitCounter.scope == scope,
                    tuple_(RateLimitCounter.key_version, RateLimitCounter.subject).in_(pairs),
                )
            )


def client_address(request: Request) -> str:
    """DR-06 (D6 §3.6): the address `ProxyHeadersMiddleware` set from trusted proxies only.
    IPv4-mapped IPv6 becomes IPv4; IPv6 is grouped by its /64; anything else is `unknown`."""
    host = request.client.host if request.client else None
    try:
        address = ipaddress.ip_address(host or "")
    except ValueError:
        logger.warning("rate_limit.client_address_unknown")
        return "unknown"
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.IPv6Network(f"{address}/64", strict=False))
    return str(address)


def get_rate_limiter(request: Request) -> RateLimiter:
    limiter: RateLimiter = request.app.state.rate_limiter
    return limiter
