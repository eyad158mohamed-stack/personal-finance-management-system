# ADR-0013: Test architecture: real PostgreSQL, rolled-back transactions, unit tests for pure rules

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-13 |

## Context

Unit tests must cover service-layer business logic (NFR-TST-01). Integration tests must hit every endpoint against real PostgreSQL, not SQLite (NFR-TST-02). Coverage must be at least 85% (NFR-TST-03). The suite runs with one command and in CI (NFR-TST-04). Tests must be independent (NFR-TST-05) and use a controllable clock (NFR-TST-06).

## Decision

- **Unit tests** cover pure business rules with no database: password policy, budget status thresholds, currency registry, "user's today", and balance arithmetic helpers.
- **Integration tests** exercise every endpoint through FastAPI's test client against real PostgreSQL, and cover services end to end.
- **Isolation:** the schema is created once per test session by running the real Alembic migrations. Each test runs inside a transaction that is rolled back at the end.
- **Test database:** the Compose `db` service locally and a PostgreSQL service container in CI.
- **Test doubles:** only the fixed `Clock` and the `InMemoryEmailSender` (ADR-0011). Repositories are not mocked.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Unit tests of services with mocked repositories | Mocks mirror the implementation and miss real SQL bugs. |
| SQLite for tests | Different SQL dialect and `NUMERIC` behaviour; ruled out by NFR-TST-02. |
| Truncating tables after each test | Slower than rollback. |
| A fresh database per test | Much slower. |
| Testcontainers library | Adds a dependency and may need Docker-in-Docker in some CI setups. |

## Consequences

- Tests exercise the real database, constraints and SQL.
- Running migrations in tests also tests the migrations.
- Code that commits in its own transaction (for example the ADR-0005 reuse revocation) needs special handling under rollback isolation; the details are designed in D8.
- Docker is required to run the integration tests locally.

## Related Requirements

NFR-TST-01 to NFR-TST-06, NFR-REL-07, NFR-REL-04, AC-01 to AC-10, AC-12 to AC-15.
