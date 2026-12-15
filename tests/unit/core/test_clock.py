"""`core.clock` (D6 §8.3, NFR-TST-06, FR-TXN-08; AC-12 at unit level)."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from pydantic import BaseModel, ValidationError

from app.core.clock import (
    FixedClock,
    SystemClock,
    TimeZone,
    add_months,
    is_valid_time_zone,
    month_start,
    user_today,
)

pytestmark = pytest.mark.unit


def test_system_clock_is_aware_utc() -> None:
    now = SystemClock().now()
    assert now.tzinfo is not None and now.utcoffset() == timedelta(0)


def test_fixed_clock_requires_aware_instant_and_normalises_to_utc() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        FixedClock(datetime(2026, 1, 1))  # noqa: DTZ001 - the point of the test
    clock = FixedClock(datetime(2026, 1, 1, 2, tzinfo=timezone(timedelta(hours=2))))
    assert clock.now() == datetime(2026, 1, 1, 0, tzinfo=UTC)
    clock.advance(timedelta(minutes=30))
    assert clock.now() == datetime(2026, 1, 1, 0, 30, tzinfo=UTC)


def test_cairo_today_differs_from_utc_late_evening() -> None:
    clock = FixedClock(datetime(2026, 12, 13, 22, 30, tzinfo=UTC))  # 00:30 on the 14th in Cairo
    assert user_today(clock, "UTC") == date(2026, 12, 13)
    assert user_today(clock, "Africa/Cairo") == date(2026, 12, 14)


def test_kiritimati_is_a_day_ahead_of_utc() -> None:
    """AC-12: UTC+14 users have a local today one day ahead of UTC."""
    clock = FixedClock(datetime(2026, 12, 13, 12, 0, tzinfo=UTC))
    assert user_today(clock, "Pacific/Kiritimati") == date(2026, 12, 14)


def test_west_of_utc_is_a_day_behind_early_morning() -> None:
    clock = FixedClock(datetime(2026, 1, 1, 3, 0, tzinfo=UTC))
    assert user_today(clock, "America/New_York") == date(2025, 12, 31)


@pytest.mark.parametrize("name", ["UTC", "Africa/Cairo", "Pacific/Kiritimati", "Europe/London"])
def test_valid_zones(name: str) -> None:
    assert is_valid_time_zone(name)


@pytest.mark.parametrize("name", ["", "Mars/Olympus", "africa/cairo", "+02:00", "../etc/passwd"])
def test_invalid_zones(name: str) -> None:
    assert not is_valid_time_zone(name)


def test_time_zone_schema_type() -> None:
    class Profile(BaseModel):
        time_zone: TimeZone

    assert Profile(time_zone="Africa/Cairo").time_zone == "Africa/Cairo"
    with pytest.raises(ValidationError) as caught:
        Profile(time_zone="Nowhere/City")
    assert caught.value.errors()[0]["type"] == "time_zone"


def test_month_helpers() -> None:
    assert month_start(date(2026, 3, 31)) == date(2026, 3, 1)
    assert add_months(date(2026, 1, 1), -1) == date(2025, 12, 1)
    assert add_months(date(2026, 12, 1), 1) == date(2027, 1, 1)
    assert add_months(date(2026, 3, 1), -11) == date(2025, 4, 1)


def test_timestamps_are_rfc_3339_utc_with_microseconds() -> None:
    """D5 G-6."""
    from datetime import timezone

    from app.core.clock import format_timestamp

    cairo = timezone(timedelta(hours=2))
    assert format_timestamp(datetime(2026, 12, 13, 12, 15, 30, 123456, tzinfo=cairo)) == (
        "2026-12-13T10:15:30.123456Z"
    )
    assert format_timestamp(datetime(2026, 1, 1, tzinfo=UTC)) == "2026-01-01T00:00:00.000000Z"
