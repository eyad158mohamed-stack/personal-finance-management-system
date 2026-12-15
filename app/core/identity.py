"""The user as other modules see it (ADR-0016), and the one email normalisation (D6 §3.3)."""

import uuid
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UserContext:
    """Immutable view of the signed-in user. Feature services receive this, never the ORM
    `User` (ADR-0019 E2)."""

    user_id: uuid.UUID
    time_zone: str
    default_currency: str


def normalize_email(raw: str) -> str:
    """ADR-0023 item 1: surrounding Unicode whitespace removed, then lower-cased. Not
    `casefold()`: "ß" stays "ß"."""
    return raw.strip().lower()
