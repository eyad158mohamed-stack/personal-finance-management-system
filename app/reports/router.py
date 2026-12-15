"""Report endpoints E-40 to E-44 (D5 §6.7). Read-only: no user lock (ADR-0024 item 4)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser
from app.core.clock import ClockDep
from app.core.db import get_session
from app.core.http import PageParams
from app.reports import service
from app.reports.schemas import (
    Balances,
    Dashboard,
    MonthlyTrend,
    PagedRangeQuery,
    RangeQuery,
    SpendingByCategory,
    Summary,
    TrendQuery,
)

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/summary")
def summary(
    user: CurrentUser, session: SessionDep, query: Annotated[RangeQuery, Query()]
) -> Summary:
    return service.summary(session, user, query)


@router.get("/spending-by-category")
def spending_by_category(
    user: CurrentUser, session: SessionDep, query: Annotated[PagedRangeQuery, Query()]
) -> SpendingByCategory:
    return service.spending_by_category(session, user, query)


@router.get("/monthly-trend")
def monthly_trend(
    user: CurrentUser, session: SessionDep, clock: ClockDep, query: Annotated[TrendQuery, Query()]
) -> MonthlyTrend:
    return service.monthly_trend(session, user, clock, query)


@router.get("/balances")
def balances(
    user: CurrentUser, session: SessionDep, paging: Annotated[PageParams, Query()]
) -> Balances:
    return service.balances(session, user, paging.page, paging.page_size)


@router.get("/dashboard")
def dashboard(user: CurrentUser, session: SessionDep, clock: ClockDep) -> Dashboard:
    return service.dashboard(session, user, clock)
