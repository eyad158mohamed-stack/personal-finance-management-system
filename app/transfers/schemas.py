"""Transfer request and response bodies (D5 §6.4). Legs are never exposed (DR-09)."""

import datetime as dt
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator, model_validator

from app.core.clock import UtcTimestamp
from app.core.http import PageParams, check_date_range, reject_null
from app.core.money import Money, PositiveMoney

Description = Annotated[str, StringConstraints(max_length=255)]  # stored as sent (G-13)


class TransferCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: PositiveMoney
    date: dt.date
    description: Description | None = None


class TransferUpdate(BaseModel):
    """E-27: the accounts cannot change (MD-3), so sending them is an unknown field."""

    model_config = ConfigDict(extra="forbid")

    amount: PositiveMoney | None = None
    date: dt.date | None = None
    description: Description | None = None

    _not_null = field_validator("amount", "date", mode="before")(reject_null)


class TransferQuery(PageParams):
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    account_id: uuid.UUID | None = None  # either side
    sort: Literal["-date", "date"] = "-date"

    _range = model_validator(mode="after")(check_date_range)


class TransferOut(BaseModel):
    id: uuid.UUID
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount: Money
    currency: str
    date: dt.date
    description: str | None
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
