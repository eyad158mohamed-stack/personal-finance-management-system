"""Account request and response bodies (D5 §6.2)."""

import uuid
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from app.core.clock import UtcTimestamp
from app.core.currency import Currency
from app.core.money import AggregateMoney, Money

AccountType = Literal["checking", "savings", "cash", "credit_card", "other"]  # FR-ACC-01
# D5 G-13: surrounding whitespace removed, then 1 to 100 characters (D3 C-25).
AccountName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def _no_null(value: Any) -> Any:
    """D5 G-11: `null` on a field that cannot be empty is a 422, not "leave unchanged"."""
    if value is None:
        raise ValueError("This field cannot be null.")
    return value


class AccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: AccountName
    type: AccountType
    currency: Currency | None = None  # absent: the user's default currency
    opening_balance: Money = Decimal("0.00")  # may be negative (FR-ACC-01)

    _not_null = field_validator("currency", mode="before")(_no_null)


class AccountUpdate(BaseModel):
    """PATCH: only supplied fields are applied (ADR-0027). `type` and `opening_balance` are not
    updatable, so sending them is an unknown field (D5 §6.2)."""

    model_config = ConfigDict(extra="forbid")

    name: AccountName | None = None
    currency: Currency | None = None

    _not_null = field_validator("name", "currency", mode="before")(_no_null)


class AccountOut(BaseModel):
    id: uuid.UUID
    name: str
    type: AccountType
    currency: str
    opening_balance: Money
    balance: AggregateMoney
    archived: bool
    archived_at: UtcTimestamp | None
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
