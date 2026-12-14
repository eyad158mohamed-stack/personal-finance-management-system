# ADR-0010: Reports computed on request in one read-only module

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-10 |

## Context

Reports must separate financial performance figures, which exclude transfers and opening balances, from account balances, which include them (FR-REP-00). Totals are always grouped by currency, never converted (FR-REP-05). Budget "amount spent" follows the same rules as performance figures (FR-BUD-04). Reads must stay within NFR-PERF-01 at 50,000 transactions.

## Decision

- All reporting is computed **on request with SQL aggregation** (grouped by currency, category and month) in PostgreSQL `NUMERIC` arithmetic.
- One read-only `reports` module owns every reporting query. It may read other features' models directly, and it never writes.
- The FR-REP-00 rules live in this one module: one query helper produces performance figures from `income` and `expense` entries only; account balances use the ADR-0003 balance query.
- Budget "amount spent" (FR-BUD-04) and the dashboard (FR-REP-06) reuse the same helpers, so budgets, reports and the dashboard cannot disagree.
- The performance of these queries is validated by the measurements required in ADR-0003.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Pre-computed summary tables updated on every write | A second source of truth that must stay in sync on every write, edit and delete; the same drift risk as a stored balance. |
| Loading entries and aggregating in Python | Slow and memory-heavy at 50,000 transactions; risk of float mistakes. |

## Consequences

- Reports are always current and exact.
- One module to review and test for the transfer and opening-balance exclusion rules (AC-09).
- Report queries are heavier than simple reads and depend on the right indexes (Phase 3).
- `reports` is the one documented exception to the "no cross-feature repository access" rule in ADR-0001.

## Related Requirements

FR-REP-00 to FR-REP-06, FR-BUD-04, FR-BUD-05, FR-TRF-04, NFR-PERF-01, NFR-PERF-05, NFR-REL-03, AC-08, AC-09.
