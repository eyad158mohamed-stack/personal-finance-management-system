"""Budget progress (FR-BUD-05; D5 §6.6; DR-22)."""

from decimal import Decimal

import pytest

from app.budgets.service import progress

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("amount", "spent", "status", "percentage"),
    [
        ("400.00", "0.00", "on_track", "0.00"),
        ("400.00", "319.99", "on_track", "80.00"),  # rounded display, exact status
        ("400.00", "320.00", "warning", "80.00"),
        ("400.00", "400.00", "warning", "100.00"),
        ("400.00", "400.01", "exceeded", "100.00"),
        ("3.00", "1.00", "on_track", "33.33"),
        ("3.00", "2.00", "on_track", "66.67"),  # half-up
        ("0.08", "0.01", "on_track", "12.50"),
    ],
)
def test_progress(amount: str, spent: str, status: str, percentage: str) -> None:
    """FR-BUD-05 thresholds on exact decimals; DR-22 half-up display."""
    result = progress(Decimal(amount), Decimal(spent))

    assert (result.status, result.percentage_used) == (status, percentage)
    assert result.remaining == Decimal(amount) - Decimal(spent)


def test_month_accepts_text_and_first_day_dates_only() -> None:
    """D5 G-6: `YYYY-MM` from clients; stored first-day dates when responses are built."""
    from datetime import date, datetime

    from app.core.clock import parse_month

    assert parse_month("2026-03") == date(2026, 3, 1)
    assert parse_month(date(2026, 3, 1)) == date(2026, 3, 1)
    for bad in ("2026-3", "2026-00", "0000-01", "2026-03-01", 202603, date(2026, 3, 2),
                datetime(2026, 3, 1)):  # fmt: skip
        with pytest.raises(ValueError):
            parse_month(bad)
