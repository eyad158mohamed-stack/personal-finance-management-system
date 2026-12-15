"""PostgreSQL-backed rate limiting (ADR-0007, ADR-0023, D3 §4.5, D6 §3.6).

Task 5 adds the counter table; the check, increment and sweep come with Task 9. Rate
limiting is a technical concern, so `core` owns this storage (D2 §6).
"""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, LargeBinary, SmallInteger, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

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
