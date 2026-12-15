# Task 14: reports and dashboard

| Field | Value |
|---|---|
| Branch | `feat/task-14-reports` (from `feat/task-13-budgets`) |
| Requirements | FR-REP-00 to 06, FR-TRF-04, AC-05, AC-09 |
| Design sources | D5 §6.7 E-40 to E-44 and §5 (bounded lists, date ranges); ADR-0010; D2 §5.1 (reports.queries rank 3, reports.service rank 5, E3); D3 §5.2, §9.2; DR-12 (accepted) |
| Status | Complete; PR open (owner merges) |

## What was built

| File | Purpose |
|---|---|
| `app/reports/queries.py` | Read-only aggregates: income and expenses per currency, per currency and month, spending per category (totals, one page and the count), account balances (opening balance plus the `ledger` entry totals), budget spent |
| `app/reports/service.py` | Builds E-40 to E-44: nets, shares, the month window with zero months, balance totals, the dashboard |
| `app/reports/schemas.py` | Query models (dates required and ordered, 1 to 12 months) and responses, each with `kind` |
| `app/reports/router.py` | E-40 to E-44, all read-only (no user lock) |

## How it works

- **Two kinds of figures (FR-REP-00).** Performance figures read only `income` and `expense` entries, so transfers and opening balances never count. Balances are the opening balance plus every entry, so transfers move money between accounts and net to zero in a currency total.
- **Currencies stay apart (FR-REP-05).** Every query groups by currency. Nothing is converted or summed across currencies.
- **Summary (E-40).** Currencies with any income or expense in the inclusive range, sorted by code; `net = income − expenses`.
- **Spending by category (E-41).** Totals per currency over all categories; rows sorted by currency, amount descending and category ID, one page at a time; `share` is half-up to 2 places.
- **Monthly trend (E-42).** The last `months` months including the current month in the user's time zone. Months with no activity show `0.00`.
- **Balances (E-43).** All accounts, archived included, sorted by name and ID. Totals cover every account; rows are paged.
- **Dashboard (E-44).** The current month (user's time zone): month summary, balance totals with at most 100 account rows and the full count, and at most 100 of the month's budgets with the full count (DR-12).
- Every figure passes `check_aggregate`, so an out-of-range total is a controlled 422 (DR-04).

## Interview notes

- *Why put the queries in `reports.queries` and the responses in `reports.service`?* Budgets need the same spent rule, and budgets rank below the dashboard that uses budgets. Splitting the module lets budgets call the queries (rank 3) while the dashboard calls budgets (rank 5), with no cycle (D2 E3).
- *Why compute balance totals in Python?* Each account's balance already comes from the `ledger` query used by the accounts endpoints (ADR-0003). Summing those exact `Decimal`s per currency keeps one balance rule and loses no precision.
- *Why fill empty months in the service?* SQL returns only months with rows; the requirement says empty months show zero, and the window is at most 12 months.

## Tests added

- `tests/api/reports/test_reports.py`: summary excludes transfers and opening balances, filters by currency, inclusive dates, empty range; spending rows, shares, totals across pages; monthly trend with zero months, default 12 months, one month with a currency filter; balances with opening balances and transfers, archived accounts, sorting and paging; dashboard sections and budget status; the dashboard month in the user's time zone; query validation (missing or reversed dates, bad currency, page size, months 0 and 13, unknown parameters); isolation and anonymous 401.

## Self-audit findings

| # | Severity | Finding | Fix |
|---|---|---|---|
| F-1 | Note | Balances read all of a user's accounts to compute totals, then page in memory. | Bounded by accounts per user, which is small; the response itself is paged (DR-12). |
| F-2 | Note | No dedicated index for performance sums by date range (D3 §9.2 uses I-19 and I-21). | As designed; measured in Task 16 (NFR-PERF-01). |
