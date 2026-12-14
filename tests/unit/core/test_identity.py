"""T-SEC-2 (D6 §3.3) and UserContext immutability (ADR-0016)."""

import dataclasses
import uuid

import pytest

from app.core.identity import UserContext, normalize_email

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Eyad@Example.COM ", "eyad@example.com"),
        ("a.b+tag@Example.com", "a.b+tag@example.com"),
        ("ÄLI@x.eg", "äli@x.eg"),
        (" x@y.com\t", "x@y.com"),
    ],
)
def test_t_sec_2_normalize_email(raw: str, expected: str) -> None:
    assert normalize_email(raw) == expected


def test_t_sec_2_no_casefold() -> None:
    assert normalize_email("STRASSE@x.de") != normalize_email("straße@x.de")


def test_user_context_is_immutable() -> None:
    context = UserContext(user_id=uuid.uuid4(), time_zone="UTC", default_currency="EGP")

    with pytest.raises(dataclasses.FrozenInstanceError):
        context.time_zone = "Africa/Cairo"  # type: ignore[misc]
