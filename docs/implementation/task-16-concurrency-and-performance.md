# Task 16: concurrency suite, performance check and release checklist

Phase 2 handoff, row 16. Sources: D8 §6 (test catalogue), ADR-0024 (lock order), ADR-0025 (multi-transaction flows), ADR-0003 and D3 §9.2 (measure before indexing), D7 §9.4 (release checklist).

No application code changed in this task. Every race and every measurement already behaved as the architecture says.

## 1. Concurrency suite

**Location.** `tests/commit/concurrency/` and `tests/commit/ledger/`. Marker: `commit` (real PostgreSQL, real commits, separate connections). They run in CI with the other commit tests.

**How a race is made deterministic.** `harness.race()` runs two API requests on two threads against the same app:

1. The first request is held right after a chosen SQL statement (a one-shot `after_cursor_execute` hook), so it still holds its locks.
2. The second request is started. The harness checks in `pg_locks` that it is waiting on a lock. For T-LOCK-5 and T-CAT-9 it checks the opposite: that it finishes without waiting.
3. The first request is released, and both responses and the final rows are checked.

An autouse fixture fails any test that logged `db.conflict` (a deadlock or serialisation failure, DR-03) or an unhandled error. So a passing race also proves that no deadlock happened. The `world` fixture removes its user and every rate-limit counter the test created.

| Catalogue IDs | File | What is proved |
|---|---|---|
| T-LOCK-1 to 4, 7 | `test_lock.py` | User deletion racing 18 kinds of write (transactions, categories, accounts, transfers, budgets), in both orders. Deletion first: the write gets 401. Write first: the deletion then removes everything. No row is left. |
| T-LOCK-5, T-CAT-9 | `test_lock.py` | Two writes by one user, and two writes naming one category, do not wait on each other (`FOR KEY SHARE` only). |
| T-LOCK-6 | `test_auth_and_routes.py` | Reset completion racing a password change and an account deletion. The completion wins; the other fails its re-check with 409 `concurrent_modification` and writes nothing (ADR-0025 §4; D5 E-10, E-11). |
| T-LOCK-8 | `test_auth_and_routes.py` | Every authenticated write runs `users … FOR KEY SHARE` as its first statement, exactly once. No read locks the user. |
| T-CAT-1 to 8, 10, 11, 13; T-EDIT-3, T-EDIT-4 | `test_category_races.py` | Category deletion with reassignment racing edits and creates (moving away, keeping, naming the deleted category), budgets, other deletions (mutual, chained, already gone), the replacement equal to the deleted one, and rows not owned by the user (never locked). |
| T-EDIT-1, 2, 5 to 9 | `test_edit_races.py` | Transaction edits racing moves, kind changes, deletes, source-account deletion and each other: 409 where D4 §6.4 says so, last writer wins per field otherwise. |
| T-TRF-E1 to E3, T-TRF-L2 | `test_edit_races.py` | Transfer edits keep header and both legs equal; edit racing delete or archive; a mixed stress run of transfers in both directions with archive and unarchive (no deadlock). |
| T-ACC-DEL-1 | `test_edit_races.py` | Account deletion racing a transaction create, a transfer create and a move into the account, in both orders. |
| T-BUD-E1, E2 | `test_edit_races.py` | Budget edit racing delete; field-level merge and last writer wins. (T-BUD-E3 is the budget part of T-CAT-6.) |
| T-BAL-1 | `tests/commit/ledger/test_invariants.py` | After a seeded random mix of 120 creates, edits, moves and deletes, every reported balance (account and report) equals an SQL recomputation. |
| T-TRF-INV-1 | same | Every transfer has exactly two legs, matching its header in account, amount, date and currency. |

T-TRF-E4 and T-TRF-L1 (statement order of a transfer edit) were already covered in `tests/api/transfers`.

**Results (local, PostgreSQL 16.16 in Compose).** Full suite: 929 passed, coverage 98.46%. The concurrency group alone, run four times in a row: 83 of 83 each time.

## 2. Performance check (T-PERF-1)

**Script.** `tests/perf/run_perf.py`. It is not collected by pytest and does not run in CI (D8 §2: perf runs before a release). It:

1. registers one user through the running API and creates four accounts;
2. inserts 50,000 transactions for that user in one SQL statement (two years of dates, 20% income, 80% expense);
3. measures 200 requests per scenario item, 4 at a time, over HTTP, after a warm-up of 3;
4. deletes the user at the end (cascade).

**Deviation from D8 §2.** D8 names Locust. Locust is not a project dependency, and adding it for one single-user scenario is not needed, so the script uses a standard-library thread pool. The script says so in its docstring. Locust remains the choice if the scenario grows to many users.

**Environment.** The API container from `compose.yaml` (the production image), capped with `docker update --cpus 2 --memory 2g` as in NFR-PERF-01. PostgreSQL 16.16 in the Compose `db` container. Windows 11 laptop, Docker Engine 29.10.1. The client ran on the same machine, so the numbers include local HTTP overhead. The database was not capped.

**Results, 2026-12-15.** Targets: p95 under 300 ms for reads, under 500 ms for writes (Argon2 excluded: sign-in is not in the scenario).

| Request | p50 ms | p95 ms | Target ms | Result |
|---|---|---|---|---|
| account balance | 27.9 | 47.7 | < 300 | pass |
| account list | 31.0 | 51.7 | < 300 | pass |
| transactions, first page | 32.5 | 51.9 | < 300 | pass |
| transactions, date range | 31.5 | 52.4 | < 300 | pass |
| transactions, account and type | 30.9 | 52.4 | < 300 | pass |
| transactions, category and amount | 31.6 | 52.7 | < 300 | pass |
| transactions, sort by amount | 33.6 | 53.2 | < 300 | pass |
| transactions, text search | 48.3 | 68.2 | < 300 | pass |
| report: summary (year) | 30.2 | 47.9 | < 300 | pass |
| report: spending by category (year) | 45.7 | 64.6 | < 300 | pass |
| report: monthly trend (12) | 33.3 | 52.3 | < 300 | pass |
| report: balances | 37.5 | 56.8 | < 300 | pass |
| dashboard | 45.3 | 67.8 | < 300 | pass |
| create transaction | 28.5 | 48.5 | < 500 | pass |
| create transfer | 34.1 | 56.6 | < 500 | pass |

**T-PERF-1: pass.** The slowest read has a p95 of 68 ms, about a quarter of its target.

**A note on table bloat.** The first run used a local `ledger_entries` table that many test runs had left at 1.7 GB of dead rows. Even then every item passed (slowest read p95 204 ms). After `VACUUM FULL` the table was 72 kB and the run above was made. In production, autovacuum keeps this in check.

## 3. Query plans (T-IDX-1)

The same script replays each read in-process, captures every SELECT on `ledger_entries` with its real parameters, and records `EXPLAIN (ANALYZE, BUFFERS)`. The full output is in [task-16-query-plans.md](task-16-query-plans.md).

| D3 §9.2 pattern | Plan on 50,000 rows | Slowest execution |
|---|---|---|
| Balance of one account | Bitmap index scan on the account index (I-18) | 4.1 ms |
| Balances of all accounts, report balances, dashboard balances | Sequential scan of the user's rows, grouped | 11.9 ms |
| Transaction list, first page and filtered pages | Index scan on `ix_ledger_entries_txn_list` (I-19), stopping at 20 rows | 0.2 ms |
| Transaction list count | Sequential scan, or bitmap scan when a filter is selective | 6.7 ms |
| Sort by amount | Sequential scan and top-N heapsort | 8.0 ms |
| Text search in description | Sequential scan with filter | 16.5 ms |
| Reports for a year | Sequential scan (the year covers half the user's rows) | 13.3 ms |
| Spending by category | Sequential scan | 9.8 ms |

**Decision (ADR-0003).** No index is added, changed or dropped. The two candidates that D3 §9.2 left open are not needed:

- the `(user_id, amount, id)` index for sort by amount: 8 ms without it;
- `pg_trgm` for text search (DP-13): 16.5 ms without it.

Sequential scans appear where a query reads a large share of the table. Here one user holds every row, so that is the planner's correct choice. The data set has one user, so plans on a database shared by many users were not measured.

## 4. Release checklist

[release-checklist.md](release-checklist.md) applies D7 §9.4 to v1.0 and lists what is done and what is left for the owner.
