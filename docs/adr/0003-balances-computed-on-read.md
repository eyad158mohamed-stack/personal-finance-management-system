# ADR-0003: Account balances computed on read, with measured performance validation

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-03 (approved with owner change) |

## Context

An account's current balance must equal its opening balance plus income, minus expenses, plus transfers in, minus transfers out, and must be derived from posted entries, never maintained as an independently editable value (FR-ACC-04). Every write must be reflected in affected balances in the same database transaction (FR-ACC-08). Read endpoints must meet p95 under 300 ms for a user with 50,000 transactions (NFR-PERF-01).

## Decision

1. Balances are **computed on read** with an indexed aggregation query: opening balance plus the sum of signed ledger entries (see ADR-0004). No balance value is stored.
2. **Performance is validated by measurement, not assumed from estimates:**
   - **Representative data set:** a reproducible, seeded generator creates at least one user with 50,000 transactions across several accounts and currencies, about three years of dates, transfers, user categories and budgets, plus other users so per-user filtering runs on a shared table.
   - **Measurement conditions:** the production image with container limits of 2 vCPU and 2 GB RAM, against PostgreSQL in Docker. A load tool measures p95 latency for balances, account list, filtered transaction list, every report and the dashboard (target under 300 ms) and for transaction and transfer writes (target under 500 ms). The tool is chosen in deliverable D8; Locust is the candidate.
   - **Query evidence:** `EXPLAIN (ANALYZE, BUFFERS)` is captured for the balance and report queries to confirm intended index use.
   - **Recording:** results are stored in `docs/performance/` with date, data-set parameters, resource limits and p95 figures. The run is repeated before the v1.0 release.
3. **Escalation order if a target is missed:** rewrite queries, then add or change indexes, then measure again. A stored balance is considered only if targets are still missed after that, and only through a new ADR that supersedes this one.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Stored balance column updated in every write transaction | Every create, edit, delete, transfer and account move must update it correctly under concurrency; one bug causes permanent drift. Kept only as a measured last resort. |
| Materialised view or summary table refreshed periodically | Stale data; contradicts FR-ACC-08. |

## Consequences

- Balances cannot diverge from entries by construction, and FR-ACC-08 holds automatically.
- Every balance read runs an aggregate; correct indexes (Phase 3) are essential.
- The project needs a data generator, a load-test setup and a recorded results file; these become tasks in later phases.
- Any later optimisation stays behind the same repository method, so the API does not change.

## Related Requirements

FR-ACC-04, FR-ACC-08, FR-REP-04, NFR-PERF-01, NFR-PERF-02, NFR-PERF-05, NFR-REL-07, AC-04.
