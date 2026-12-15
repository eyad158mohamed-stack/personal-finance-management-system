"""Report and dashboard responses (D5 E-40 to E-44; FR-REP-00 to 06; ADR-0010). Rank 5: the
figures come from `reports.queries`; the dashboard's budget section from `budgets`."""

import uuid
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from app.budgets import service as budgets
from app.budgets.schemas import BudgetQuery
from app.core.clock import Clock, add_months, month_start, user_today
from app.core.identity import UserContext
from app.core.money import check_aggregate
from app.reports import queries
from app.reports.schemas import (
    AccountBalance,
    Balances,
    BudgetStatusSection,
    CategorySpending,
    CurrencyBalance,
    CurrencyExpenses,
    CurrencySummary,
    CurrencyTrend,
    Dashboard,
    DashboardBalances,
    MonthFigures,
    MonthlyTrend,
    MonthSummary,
    PagedRangeQuery,
    RangeQuery,
    SpendingByCategory,
    Summary,
    TrendQuery,
)

DASHBOARD_ROWS = 100  # DR-12


def _summaries(
    session: Session, user_id: uuid.UUID, date_from: date, date_to: date, currency: str | None
) -> list[CurrencySummary]:
    return [
        CurrencySummary(
            currency=code,
            income=check_aggregate(income),
            expenses=check_aggregate(expenses),
            net=check_aggregate(income - expenses),
        )
        for code, income, expenses in queries.income_and_expenses(
            session, user_id, date_from, date_to, currency
        )
    ]


def summary(session: Session, user: UserContext, query: RangeQuery) -> Summary:
    """E-40 (FR-REP-01)."""
    return Summary(
        date_from=query.date_from,
        date_to=query.date_to,
        currencies=_summaries(
            session, user.user_id, query.date_from, query.date_to, query.currency
        ),
    )


def _share(amount: Decimal, total: Decimal) -> str:
    """FR-REP-02: amount ÷ currency total × 100, half-up, 2 decimals (D5 E-41)."""
    return f"{(amount / total * 100).quantize(Decimal('0.01'), ROUND_HALF_UP):f}"


def spending_by_category(
    session: Session, user: UserContext, query: PagedRangeQuery
) -> SpendingByCategory:
    """E-41 (FR-REP-02): totals over every category, one page of rows (DR-12)."""
    totals, rows, count = queries.spending_by_category(
        session,
        user.user_id,
        query.date_from,
        query.date_to,
        query.currency,
        query.offset,
        query.page_size,
    )
    by_currency = dict(totals)
    return SpendingByCategory(
        totals=[CurrencyExpenses(currency=c, expenses=check_aggregate(t)) for c, t in totals],
        items=[
            CategorySpending(
                currency=code,
                category_id=category_id,
                category_name=name,
                amount=check_aggregate(amount),
                share=_share(amount, by_currency[code]),
            )
            for code, category_id, name, amount in rows
        ],
        total=count,
        page=query.page,
        page_size=query.page_size,
    )


def monthly_trend(
    session: Session, user: UserContext, clock: Clock, query: TrendQuery
) -> MonthlyTrend:
    """E-42 (FR-REP-03): the last `months` calendar months including the current one in the
    user's time zone; months with no activity are zero."""
    current = month_start(user_today(clock, user.time_zone))
    window = [add_months(current, offset) for offset in range(1 - query.months, 1)]
    rows = queries.monthly_income_and_expenses(
        session,
        user.user_id,
        window[0],
        add_months(current, 1) - timedelta(days=1),
        query.currency,
    )
    figures: dict[str, dict[date, tuple[Decimal, Decimal]]] = defaultdict(dict)
    for code, month, income, expenses in rows:
        figures[code][month] = (income, expenses)
    zero = (Decimal(0), Decimal(0))
    return MonthlyTrend(
        currencies=[
            CurrencyTrend(
                currency=code,
                months=[
                    MonthFigures(
                        month=month,
                        income=check_aggregate(figures[code].get(month, zero)[0]),
                        expenses=check_aggregate(figures[code].get(month, zero)[1]),
                    )
                    for month in window
                ],
            )
            for code in sorted(figures)
        ]
    )


def _balances(
    session: Session, user: UserContext
) -> tuple[list[CurrencyBalance], list[AccountBalance]]:
    rows = queries.account_balances(session, user.user_id)
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for account, balance in rows:
        totals[account.currency] += balance
    return (
        [CurrencyBalance(currency=c, balance=check_aggregate(totals[c])) for c in sorted(totals)],
        [
            AccountBalance(
                account_id=account.id,
                name=account.name,
                currency=account.currency,
                archived=account.archived_at is not None,
                balance=check_aggregate(balance),
            )
            for account, balance in rows
        ],
    )


def balances(session: Session, user: UserContext, page: int, page_size: int) -> Balances:
    """E-43 (FR-REP-04): totals over all accounts, archived included; one page of rows."""
    totals, items = _balances(session, user)
    start = (page - 1) * page_size
    return Balances(
        totals=totals,
        items=items[start : start + page_size],
        total=len(items),
        page=page,
        page_size=page_size,
    )


def dashboard(session: Session, user: UserContext, clock: Clock) -> Dashboard:
    """E-44 (FR-REP-06): the current month in the user's time zone."""
    month = month_start(user_today(clock, user.time_zone))
    month_end = add_months(month, 1) - timedelta(days=1)
    totals, items = _balances(session, user)
    budget_page = budgets.list_budgets(
        session, user, BudgetQuery(month=month, page_size=DASHBOARD_ROWS)
    )
    return Dashboard(
        month=month,
        month_summary=MonthSummary(
            currencies=_summaries(session, user.user_id, month, month_end, None)
        ),
        account_balances=DashboardBalances(
            totals=totals, items=items[:DASHBOARD_ROWS], total=len(items)
        ),
        budget_status=BudgetStatusSection(items=budget_page.items, total=budget_page.total),
    )
