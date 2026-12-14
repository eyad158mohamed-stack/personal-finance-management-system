"""Transaction request and response bodies (D5 §6.3). A transaction is an income or expense
ledger entry; its currency always follows its account and is never input (G-9)."""

import datetime as dt
import uuid
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.clock import UtcTimestamp
from app.core.http import PageParams, check_date_range, reject_null
from app.core.money import Money, PositiveMoney

TransactionType = Literal["income", "expense"]  # FR-TXN-01
Description = Annotated[str, StringConstraints(max_length=255)]  # stored as sent (G-13)
Notes = Annotated[str, StringConstraints(max_length=2000)]


class TransactionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: uuid.UUID
    type: TransactionType
    amount: PositiveMoney
    date: dt.date
    category_id: uuid.UUID
    description: Description | None = None
    notes: Notes | None = None


class TransactionUpdate(BaseModel):
    """PATCH (G-11): `null` clears `description` or `notes` and is a 422 elsewhere."""

    model_config = ConfigDict(extra="forbid")

    account_id: uuid.UUID | None = None
    type: TransactionType | None = None
    amount: PositiveMoney | None = None
    date: dt.date | None = None
    category_id: uuid.UUID | None = None
    description: Description | None = None
    notes: Notes | None = None

    _not_null = field_validator(
        "account_id", "type", "amount", "date", "category_id", mode="before"
    )(reject_null)


class TransactionQuery(PageParams):
    """E-20 query parameters (unknown ones are refused app-wide)."""

    date_from: dt.date | None = None
    date_to: dt.date | None = None
    account_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    type: TransactionType | None = None
    amount_min: Money | None = None
    amount_max: Money | None = None
    q: str | None = Field(default=None, min_length=1, max_length=255)
    sort: Literal["-date", "date", "-amount", "amount"] = "-date"

    _range = model_validator(mode="after")(check_date_range)


class TransactionOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    type: TransactionType
    amount: Money
    currency: str
    date: dt.date
    category_id: uuid.UUID
    description: str | None
    notes: str | None
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
