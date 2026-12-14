# ADR-0002: Synchronous request handling and data access

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-02 |

## Context

FastAPI supports both synchronous (`def`) and asynchronous (`async def`) endpoints, and SQLAlchemy 2.x offers both sync and async sessions. The performance targets are p95 under 300 ms for reads and 500 ms for writes at up to 50,000 transactions per user on 2 vCPU / 2 GB (NFR-PERF-01/02). Password hashing with Argon2id is CPU-bound (SEC-AUTH-01). This is also a learning project (OBJ-06).

## Decision

- Endpoints are synchronous `def` functions; FastAPI runs them in its thread pool.
- Data access uses SQLAlchemy 2.x **synchronous** sessions with the **psycopg 3** driver.
- Scaling in v1.0 is horizontal: more identical stateless containers (NFR-PERF-04, ADR-0012).

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Fully asynchronous stack (`async def`, `AsyncSession`, asyncpg) | Every call path must be async; implicit lazy loads fail; Argon2 still needs a thread; test fixtures are more complex. The concurrency benefit does not appear at the expected scale. |

## Consequences

- Simpler code, debugging and tests.
- Each in-flight request holds a thread while waiting on the database; concurrency per process is bounded by the thread pool. Acceptable at the expected scale and verified by the measurements required in ADR-0003.
- Moving to async later is a contained refactor of endpoints and the data layer, done only if measurements show the need, through a new ADR.

## Related Requirements

NFR-PERF-01, NFR-PERF-02, NFR-PERF-04, SEC-AUTH-01, OBJ-06.
