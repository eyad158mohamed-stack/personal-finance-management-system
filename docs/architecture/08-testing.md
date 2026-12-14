# D8: Test Architecture

| Field | Value |
|---|---|
| Document | Test levels, isolation, fixtures, test catalogue, coverage and CI gates |
| Phase | 2: System Architecture, deliverable D8 |
| Version | 0.1 r4 |
| Status | **Approved** by the owner on 2026-12-14 (decision register DR-45). |
| Date | 2026-12-13 |
| Baseline | SRS v0.3 (§6.4, §9); register v1.1; D2 v0.7 r2 §10.1; D3 v0.8 r1; D4 v0.2 §6.4 and scope v0.7 §2; D5 v0.1 r1; D6 v0.1 r3; D7 v0.1 r1; ADR-0013, ADR-0021 item 8, ADR-0024 item 14, ADR-0025 item 10, ADR-0026 item 6, ADR-0027 item 7, ADR-0029 item 9, ADR-0033 r2 item 5 |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose and scope

D8 makes NFR-TST-01 to 06 achievable from the first line of code. It defines the test levels and their isolation, the fixtures, the directory layout, and **one catalogue of every test ID** that the SRS, the register, D3, D4, D5, D6, D7 and the ADRs ask for, with the level, group and requirement of each. It defines the test IDs that ADR-0024 item 14 and owner decision Q-7 left to D8. Test code is Phase 3.

---

## 2. Test levels and groups

| Group (pytest marker) | What it tests | Database | Isolation | Runs in CI | Source |
|---|---|---|---|---|---|
| `unit` | Pure functions: password policy, `normalize_email`, `Money`, budget status, currency registry, country resolution, `user_today`, IP form, HMAC subject | none | none needed | yes | ADR-0013, NFR-TST-01 |
| `api` (default group) | Every endpoint through `TestClient`, services end to end | real PostgreSQL 16 | **one outer transaction per test, rolled back** (section 3.1) | yes | ADR-0013, NFR-TST-02 |
| `db` | Database characterisation and schema guards (T-MON-4, T-DEL-1 to 4, schema guard, constraint mapping) | real PostgreSQL | rollback, or a disposable schema for T-DEL-2 | yes | D3 §1.4, §7 |
| `commit` | Behaviour that depends on real commits: ADR-0021 persistence, ADR-0025 multi-transaction flows, reset background task, every concurrency test | real PostgreSQL, **separate connections** | **truncate after each test** (section 3.2) | yes, serially after `api` | ADR-0021 item 8, ADR-0024 item 14 |
| `contract` | OpenAPI document (T-API-1) | none | none | yes | D5 §7 |
| `startup` | Settings and startup refusals; liveness without a database | none or unreachable | new process or app factory per test | yes | D6 §13 |
| `perf` | p95 latency with 50,000 transactions (Locust) | production-like | dedicated environment | **no** (before release) | NFR-PERF-01, 02; DR-29 |

Every test is independent: it creates its own users and data through factories and leaves no state (NFR-TST-05).

---

## 3. Database isolation

### 3.1 Rollback isolation (`api`, `db`)

1. The schema is created once per session with `alembic upgrade head` on a dedicated test database (ADR-0013); the system-category seed is part of it.
2. Each test opens one connection, begins an outer transaction, and binds the application's Session to that connection with `join_transaction_mode="create_savepoint"`, so the service helper's `commit()` releases a savepoint instead of committing.
3. At teardown the outer transaction is rolled back.

**Limit.** Code that calls `end_read_transaction` (ADR-0020 rule 9, ADR-0025) or `persist_security_state_then_raise` (ADR-0021) needs real transaction boundaries. Those flows are tested functionally in `api` only where the boundaries do not affect the assertion, and always in `commit` for persistence.

### 3.2 Real-commit isolation (`commit`)

- A separate test database (or schema) with the same migrations.
- The application uses its normal engine; tests open their own extra connections to force interleavings.
- After each test: `TRUNCATE` every table except `alembic_version` and the seeded system categories, `RESTART IDENTITY CASCADE`.
- Forced interleavings use a **holding connection** that takes a lock and releases it on a signal, plus `pg_locks` polling to wait until the other session is blocked (no `sleep`-based timing).
- A statement log fixture attaches a SQLAlchemy `before_cursor_execute` listener and records `(connection id, statement, parameters keys)`; parameter values are not recorded (they may contain hashes).

---

## 4. Fixtures and test doubles

| Fixture | Provides | Source |
|---|---|---|
| `settings` | Test Settings: `test` environment, in-memory email, throw-away keys, small rate limits, a tiny blocklist fixture file | AC-01 (own small list), D6 §2 |
| `clock` | `FixedClock` set per test; helpers to advance it | NFR-TST-06, ADR-0011 |
| `app` / `client` | App built by `create_app(settings, clock, email_sender)`; `TestClient` | ADR-0013 |
| `outbox` | The `InMemoryEmailSender` list | ADR-0011 |
| `user_factory` | Registers a user through the service and returns the user and its tokens | — |
| `auth_headers(user)` | `Authorization: Bearer …` | — |
| `make_account`, `make_category`, `make_transaction`, `make_transfer`, `make_budget` | Data through the services, never raw SQL (so invariants hold) | — |
| `statement_log` | Section 3.2 | ADR-0027 item 7 |
| `second_connection`, `lock_holder` | Concurrency helpers | ADR-0024 item 14 |
| `captured_logs` | All log records as JSON | NFR-OBS-02, AC-13 |

Only two doubles exist: the fixed clock and the in-memory email sender (ADR-0013). Repositories are never mocked.

---

## 5. Layout

```
tests/
  conftest.py              # settings, clock, app, client, db fixtures
  factories.py
  unit/                    # marker unit
  api/<module>/test_*.py   # marker api, one folder per feature
  db/                      # marker db
  commit/                  # marker commit: security_state/, credential_flows/, concurrency/, reset_task/
  contract/test_openapi.py
  startup/test_config.py
  perf/locustfile.py       # not collected by pytest
```

Test names carry the requirement or test ID, for example `test_ac04_balance_after_edit` or `test_t_edit_7_edit_racing_delete` (SRS §10).

---

## 6. Test catalogue

Every ID below must exist as at least one test. "Group" is from section 2.

### 6.1 SRS acceptance criteria (SRS §9.1; Definition of Done item 2)

| ID | Group | Requirements |
|---|---|---|
| AC-01 | api (+unit for the policy); the `role`/`status` case depends on DR-50 | FR-AUTH-01, 02, PWD-01 to 08 |
| AC-02 | api, commit (reuse) | FR-AUTH-03 to 05, SEC-AUTH-05 |
| AC-03 | api | SEC-AUTHZ-01, 02 (parametrised over every resource and method) |
| AC-04 | api, plus T-BAL-1 | FR-ACC-04, 08, NFR-REL-07 |
| AC-05 | api, unit | FR-TXN-03, NFR-REL-03 |
| AC-06 | api; the "database failure part-way" case in commit (a fault injected after the out leg) | FR-TRF-01 to 05 |
| AC-07 | api | FR-TXN-02, FR-CAT-02, 05 |
| AC-08 | api | FR-BUD-01 to 05 |
| AC-09 | api | FR-REP-00 to 06, FR-TRF-04 |
| AC-10 | api | FR-TXN-05 to 07 |
| AC-12 | api (fixed clock, `Africa/Cairo`, `Pacific/Kiritimati`) | FR-TXN-08, FR-TRF-07 |
| AC-13 | api, commit (background task), with `captured_logs` | FR-AUTH-09, 11, SEC-AUTH-06, 07, NFR-OBS-02 |
| AC-14 | api, contract | NFR-MNT-06, SEC-AUTHZ-04 |
| AC-15 | api, startup | FR-CUR-01 to 04 |

AC-11 is a deferred placeholder (SRS).

### 6.2 Requirements-change register

| IDs | Group | Notes |
|---|---|---|
| T-RC01-AC1 to T-RC01-AC8 | api | Register §3.4; expected codes from D5 (`account_archived`, `currency_mismatch`, `account_not_found`) |
| T-RC02-AC1 to T-RC02-AC9 | api, startup | Register §4.4; T-RC02-AC5, AC8, AC9 restart the app factory with other settings; T-RC02-AC6 scans `information_schema` |

### 6.3 Data architecture (D3)

| IDs | Group | Source |
|---|---|---|
| T-MON-1 to T-MON-5 | api, unit, db | D3 §1.4 |
| T-AGG-1, T-AGG-2 | api (values seeded through the services with large amounts across many entries; T-AGG-2 uses a direct insert in a `db`-style setup because the range cannot be reached through valid inputs at SRS scale) | D3 §5.3; DR-04 |
| T-DEL-1 to T-DEL-4, two-user test, schema guard | db, commit | D3 §7.2, §7.4; ADR-0017 item 7 |
| T-BAL-1 | commit | NFR-REL-07: after a random mix of creates, edits, moves and deletes of transactions and transfers (fixed seed), every reported balance equals an independent `SUM` recomputation |
| T-TRF-INV-1 | db | Every transfer has exactly two legs with matching amount, date, accounts and currency (D3 §5.4) |

### 6.4 Concurrency and locking (ADR-0024 item 14; D4 v0.2 §6.4; scope v0.7 §2)

All in `commit`, re-run on the real D3 schema (U-3).

| IDs | Source |
|---|---|
| T-LOCK-1 to T-LOCK-7 | Scope v0.7 §2.2 |
| **T-LOCK-8** | AM-12: statement log shows, for every A-W route, the user `FOR KEY SHARE` as the first statement; no A-R route locks the user; no service issues a second user lock. Parametrised over D5 §6. |
| T-CAT-1 to T-CAT-13 | Scope v0.7 §2.2a; D4 v0.2 §6.4; ADR-0026 item 6 |
| T-EDIT-1 to T-EDIT-9 | D4 v0.2 §6.4 |
| T-TRF-E1 to T-TRF-E4, T-TRF-L1, T-TRF-L2 | D4 v0.2 §6.4 |
| T-ACC-DEL-1 | D4 v0.2 §6.4 |
| **T-BUD-E1** | Budget edit racing a delete of the same budget: 404, nothing written (ADR-0024 item 10) |
| **T-BUD-E2** | Two edits of the same budget: different fields both persist; same field last-writer-wins; no 409 |
| **T-BUD-E3** | Budget edit supplying `category_id` racing that category's deletion: `category_not_found`, no deadlock |
| **T-BUD-COPY-1 to 3** | D6 §4.5 (DR-08) |
| T-UPD-1 | ADR-0027 item 7 applied as ADR-0033 r2 item 5: per update use case (profile, account, transaction, transfer, category, budget), cases (a) to (d); group `api` with `statement_log` |
| T-UPD-2 | T-CAT-3, T-CAT-6 and T-EDIT-3 with the production persistence code |
| T-ERR-2 | D6 §13: forced deadlock gives 409 and no retry |

### 6.5 Authentication flows (ADR-0021, ADR-0025, ADR-0028)

| IDs | Group | Test |
|---|---|---|
| T-S1-1 to T-S1-3 | commit | ADR-0021 item 8: five failed sign-ins persist; sixth with the correct password gives 429; identical for unknown emails |
| T-S2-1, T-S2-2 | commit | Failed completions increment exactly the applicable set (IP only; IP and account), reach 429; a 429 and a success write nothing (ADR-0023 item 12) |
| T-S3-C1 to T-S3-C6 | commit | ADR-0021 item 8 concurrency C1 to C6 |
| T-S-UNREL-1 | commit | A flushed unrelated change before a security failure is not committed (ADR-0021 item 8) |
| T-CRED-1 to T-CRED-4 | commit | ADR-0025 item 10: hash changed between read and lock (password change; user deletion); token replaced between lookup and lock; assertion fails if a transaction is active during Argon2 (a test hook) |
| **T-RST-REQ-1** | commit | MD-4: at the limit, a reset request returns 429 and writes no counter and schedules no task |
| **T-RST-REQ-2** | commit | N-10: the background task is scheduled only after the service commit (a hook asserts the counter row is committed when the task starts) |
| **T-RST-TASK-1** | commit | N-3: the token row is committed before the email is sent (a failing `EmailSender` leaves a committed, usable token and logs `email.delivery_failed` without secrets) |
| **T-RST-TASK-2** | commit | C-1: user deleted before the task runs: no token row, no email, `reset.user_gone` logged |
| T-SIGNIN-N2 | commit | ADR-0025 item 6: hash changed between verification and the success transaction gives 401 without an S1 increment |

### 6.6 API, cross-cutting and deployment

| IDs | Group | Source |
|---|---|---|
| T-API-1 to T-API-10 | contract, api | D5 §9 |
| T-CFG-1, T-CFG-2, T-SEC-1 to T-SEC-3, T-IP-1, T-LOG-1, T-HDR-1, T-ERR-1 | startup, unit, api | D6 §13 |
| T-DEP-1 to T-DEP-4 | manual, CI | D7 §10 |
| T-PERF-1 | perf | NFR-PERF-01, 02; scenario of the architecture proposal §4 (reads: balance, account list, transaction list with filters, each report, dashboard; writes: transaction and transfer create), 50,000 transactions for one user, 2 vCPU and 2 GB, p95 < 300 ms reads and < 500 ms writes (excluding Argon2) |
| T-IDX-1 | perf | ADR-0003, D3 §9.2: `EXPLAIN (ANALYZE, BUFFERS)` of each D3 query pattern on the 50,000-row data set; results recorded before v1.0 |

---

## 7. Coverage and gates

- `pytest --cov=app --cov-branch --cov-fail-under=85` over all CI groups combined (NFR-TST-03). Branch coverage is reported; the gate is on lines, as the SRS states.
- Excluded from coverage: `if TYPE_CHECKING` blocks and the `__main__` guard only.
- CI fails on any failed or errored test; `xfail` is not allowed on `main`; skipping a test to get green is forbidden.
- One command runs everything locally: `docker compose up -d db && uv run pytest` (NFR-TST-04); a Make or `uv` script target wraps it.
- The `perf` run and T-DEP-1 are release checks recorded in the release notes.

---

## 8. Traceability rule

Each test docstring names its requirement IDs or test IDs. A script in CI (`scripts/trace.py`) lists every Must requirement of SRS v0.3 and register v1.1 without a referencing test and fails when one is missing once Phase 3 declares the feature complete (SRS §9.2 item 1; D10 §5).

---

## 9. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First draft: levels and groups, isolation, fixtures, layout, catalogue (including the new IDs T-LOCK-8 placement, T-BUD-E1 to 3, T-BUD-COPY-1 to 3, T-RST-REQ-1, 2, T-RST-TASK-1, 2, T-BAL-1, T-TRF-INV-1), gates. Proposed. |
| 0.1 r1 | 2026-12-13 | References to ADR-0033 updated from r1 to r2 (baseline, T-UPD-1). No semantic change. Proposed. |
| 0.1 r2 | 2026-12-13 | Baseline: D5 reference updated to v0.1 r1 and D6 to v0.1 r2. No other change. Proposed. |
| 0.1 r3 | 2026-12-13 | Baseline: D6 reference updated from v0.1 r2 to v0.1 r3. No other change. Proposed. |
| 0.1 r4 | 2026-12-14 | Baseline: D7 reference updated from v0.1 to v0.1 r1. No other change. Proposed. |
