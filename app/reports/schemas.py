"""Report and dashboard bodies (D5 §6.7). Every report says which kind of figure it holds
(FR-REP-00); every amount is grouped by currency and never converted (FR-REP-05)."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.budgets.schemas import BudgetOut
from app.core.clock import Month
from app.core.currency import Currency
from app.core.http import PageParams, check_date_range
from app.core.money import AggregateMoney


class RangeQuery(BaseModel):
    date_from: dt.date
    date_to: dt.date
    currency: Currency | None = None

    _range = model_validator(mode="after")(check_date_range)


class PagedRangeQuery(PageParams):
    date_from: dt.date
    date_to: dt.date
    currency: Currency | None = None

    _range = model_validator(mode="after")(check_date_range)


class TrendQuery(BaseModel):
    months: int = Field(default=12, ge=1, le=12)
    currency: Currency | None = None


class CurrencySummary(BaseModel):
    currency: str
    income: AggregateMoney
    expenses: AggregateMoney
    net: AggregateMoney


class Summary(BaseModel):
    kind: Literal["performance"] = "performance"
    date_from: dt.date
    date_to: dt.date
    currencies: list[CurrencySummary]


class CurrencyExpenses(BaseModel):
    currency: str
    expenses: AggregateMoney


class CategorySpending(BaseModel):
    currency: str
    category_id: uuid.UUID
    category_name: str
    amount: AggregateMoney
    share: str


class SpendingByCategory(BaseModel):
    kind: Literal["performance"] = "performance"
    totals: list[CurrencyExpenses]
    items: list[CategorySpending]
    total: int
    page: int
    page_size: int


class MonthFigures(BaseModel):
    month: Month
    income: AggregateMoney
    expenses: AggregateMoney


class CurrencyTrend(BaseModel):
    currency: str
    months: list[MonthFigures]


class MonthlyTrend(BaseModel):
    kind: Literal["performance"] = "performance"
    currencies: list[CurrencyTrend]


class CurrencyBalance(BaseModel):
    currency: str
    balance: AggregateMoney


class AccountBalance(BaseModel):
    account_id: uuid.UUID
    name: str
    currency: str
    archived: bool
    balance: AggregateMoney


class Balances(BaseModel):
    kind: Literal["balance"] = "balance"
    totals: list[CurrencyBalance]
    items: list[AccountBalance]
    total: int
    page: int
    page_size: int


class MonthSummary(BaseModel):
    kind: Literal["performance"] = "performance"
    currencies: list[CurrencySummary]


class DashboardBalances(BaseModel):
    kind: Literal["balance"] = "balance"
    totals: list[CurrencyBalance]
    items: list[AccountBalance]
    total: int


class BudgetStatusSection(BaseModel):
    kind: Literal["performance"] = "performance"
    items: list[BudgetOut]
    total: int


class Dashboard(BaseModel):
    month: Month
    month_summary: MonthSummary
    account_balances: DashboardBalances
    budget_status: BudgetStatusSection
