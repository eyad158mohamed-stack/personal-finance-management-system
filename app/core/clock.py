"""Time (ADR-0011, NFR-TST-06, D6 §8.3).

Every business time check reads an injected `Clock`, never `datetime.now()`, so tests can fix
"now" (NFR-TST-06). "User's today" (SRS §1.4, D-07) is the clock's instant converted to the
user's IANA time zone.
"""

import re
from datetime import UTC, date, datetime, timedelta
from functools import cache
from typing import Annotated, Protocol
from zoneinfo import ZoneInfo, available_timezones

from fastapi import Depends, Request
from pydantic import AfterValidator, PlainSerializer, PlainValidator, WithJsonSchema
from pydantic_core import PydanticCustomError


class Clock(Protocol):
    def now(self) -> datetime:
        """The current instant, timezone-aware, in UTC."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock:
    """A clock for tests: returns the instant it was given until moved."""

    def __init__(self, instant: datetime) -> None:
        self.set(instant)

    def set(self, instant: datetime) -> None:
        if instant.tzinfo is None:
            raise ValueError("FixedClock needs a timezone-aware instant")
        self._now = instant.astimezone(UTC)

    def advance(self, delta: timedelta) -> None:
        self._now += delta

    def now(self) -> datetime:
        return self._now


@cache
def _zone_names() -> frozenset[str]:
    return frozenset(available_timezones())


def is_valid_time_zone(name: str) -> bool:
    """An IANA name known to the bundled `tzdata` database (D6 §8.3)."""
    return name in _zone_names()


def user_today(clock: Clock, time_zone: str) -> date:
    """FR-TXN-08 and FR-REP-06: the calendar date now, in the user's time zone."""
    return clock.now().astimezone(ZoneInfo(time_zone)).date()


def month_start(day: date) -> date:
    return day.replace(day=1)


def add_months(month: date, months: int) -> date:
    """First day of the month `months` after (or before, if negative) `month`."""
    index = month.year * 12 + month.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


_MONTH = re.compile(r"^([0-9]{4})-(0[1-9]|1[0-2])$")


def parse_month(value: object) -> date:
    """D5 G-6: a budget month is `YYYY-MM`, held as its first day (D3 C-11). A first-day
    `date` (from the database, never from JSON) passes through."""
    if isinstance(value, date) and not isinstance(value, datetime) and value.day == 1:
        return value
    match = _MONTH.fullmatch(value) if isinstance(value, str) else None
    if match is None or int(match[1]) < 1:
        raise PydanticCustomError("month", "Use a month in the form YYYY-MM.")
    return date(int(match[1]), int(match[2]), 1)


Month = Annotated[
    date,
    PlainValidator(parse_month),
    PlainSerializer(lambda value: value.strftime("%Y-%m"), return_type=str, when_used="json"),
    WithJsonSchema(
        {"type": "string", "pattern": "^[0-9]{4}-(0[1-9]|1[0-2])$", "examples": ["2026-03"]}
    ),
]


def _check_time_zone(value: str) -> str:
    if not is_valid_time_zone(value):
        raise PydanticCustomError("time_zone", "Use a valid IANA time zone, for example UTC.")
    return value


TimeZone = Annotated[
    str,
    AfterValidator(_check_time_zone),
    WithJsonSchema({"type": "string", "examples": ["Africa/Cairo"]}),
]


def get_clock(request: Request) -> Clock:
    """FastAPI dependency: the clock `create_app()` stored on `app.state`."""
    clock: Clock = request.app.state.clock
    return clock


ClockDep = Annotated[Clock, Depends(get_clock)]


def format_timestamp(value: datetime) -> str:
    """D5 G-6: RFC 3339 in UTC with a `Z` suffix and microseconds."""
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


UtcTimestamp = Annotated[
    datetime,
    PlainSerializer(format_timestamp, return_type=str),
    WithJsonSchema({"type": "string", "format": "date-time", "readOnly": True}),
]
