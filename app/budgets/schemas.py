"""Budget request and response bodies (D5 §6.6)."""

import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.core.clock import Month, UtcTimestamp
from app.core.currency import Currency
from app.core.http import PageParams, reject_null
from app.core.money import AggregateMoney, Money, PositiveMoney

BudgetStatus = Literal["on_track", "warning", "exceeded"]  # FR-BUD-05


class BudgetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: uuid.UUID
    currency: Currency
    month: Month
    amount: PositiveMoney


class BudgetUpdate(BaseModel):
    """PATCH (G-11): every field is required on the resource, so `null` is a 422."""

    model_config = ConfigDict(extra="forbid")

    category_id: uuid.UUID | None = None
    currency: Currency | None = None
    month: Month | None = None
    amount: PositiveMoney | None = None

    _not_null = field_validator("category_id", "currency", "month", "amount", mode="before")(
        reject_null
    )


class BudgetQuery(PageParams):
    month: Month | None = None
    currency: Currency | None = None
    category_id: uuid.UUID | None = None


class BudgetOut(BaseModel):
    id: uuid.UUID
    category_id: uuid.UUID
    currency: str
    month: Month
    amount: Money
    spent: AggregateMoney
    remaining: AggregateMoney
    percentage_used: str
    status: BudgetStatus
    created_at: UtcTimestamp
    updated_at: UtcTimestamp


class Progress(BaseModel):
    """Internal: the computed part of a budget (FR-BUD-04, 05)."""

    spent: Decimal
    remaining: Decimal
    percentage_used: str
    status: BudgetStatus


class BudgetCopy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_month: Month
    target_month: Month


class CopyResult(BaseModel):
    created: int
    skipped: int
