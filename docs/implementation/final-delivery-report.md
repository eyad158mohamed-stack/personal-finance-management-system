# Final delivery report: Phase 3, Tasks 3 to 14

Date: 2026-12-15. Audit branch: `chore/acceptance-audit` (head 977801e). Requirements
traceability: [`traceability.md`](traceability.md). Progress and owner decisions:
[`PROGRESS.md`](PROGRESS.md).

## Addendum, 2026-12-15: Tasks 15 and 16, and the merges

This addendum replaces the "not declared finished" list in section 1 and the open items in sections 14, 19, 20 and 21. The rest of the report still describes Tasks 3 to 14 as audited.

- **Merged.** The owner approved "do all left" and then "merge everything left if all is complete". PRs #3 to #14 were merged in order, followed by #15, #16 and #17, each after CI passed on its head.
- **Breached-password list (PR #15).** The list is shipped: SecLists, MIT licence, filtered to 15 to 128 characters, 10,908 lines. The application now starts.
- **Docker Compose (PR #15).** CI now runs `docker compose up` for PostgreSQL, the migration, the API and Mailpit, and checks `/health/live`, `/health/ready` and the Mailpit UI. Docker Desktop was also repaired on the development machine, so the database suites run locally too.
- **Task 15 (PR #16).** Adds E-02 `GET /api/v1/auth/currency-suggestion` (FR-AUTH-12). The other Should items had already been delivered in Tasks 13 and 14. See [`task-15-should-items.md`](task-15-should-items.md).
- **Task 16 (PR #17).** The concurrency and ledger-invariant suite from D8 §6 and the performance check, NFR-PERF-01: every read p95 is under 70 ms and every write under 60 ms, at 50,000 transactions, on an API limited to 2 CPU and 2 GB. Query plans were recorded and no index change was needed. See [`task-16-concurrency-and-performance.md`](task-16-concurrency-and-performance.md).
- **Tests.** 929 passed locally on PostgreSQL 16.16, with 98.46% branch coverage.
- **What is left before v1.0** is the owner's part of [`release-checklist.md`](release-checklist.md):
  - production secrets and settings;
  - TLS;
  - backups;
  - a repeat of the performance check on the production platform;
  - the release steps.
- **Still open as a note to the owner:** finding F-5, the D3 wording, in section 20.

## 1. Executive summary

The v1.0 backend for Tasks 3 to 14 is implemented. That covers authentication, accounts,
categories, transactions, transfers, budgets, and reports with the dashboard.

- Every task went through its own audit and has an open pull request (PRs #3 to #13, stacked).
  Each one passed CI on PostgreSQL 16.
- The final CI run passed all six D7 §6 jobs: 808 tests passed, none were skipped, and branch
  coverage was 98.23%. The run also covered the dependency audit, the image build, the non-root
  check and the production-refusal smoke test.

**The project is not declared finished.** Four things stand in the way:

- **Runtime start is blocked by an owner decision.** The breached-password list
  (PWD-05, Task 7) is awaiting the owner's approval to download it. Without it the
  application deliberately refuses to start outside the test suite.
- **Docker Compose was not run.** It could not be run on the development machine
  (Docker Desktop is broken there).
- **Performance targets are not verified.** NFR-PERF-01 and 02 belong to Task 16.
- **No PR is merged.** Merging needs the owner's authorization.

Tasks 15 and 16 are outside this scope.

### Status by category

**Completed and verified:**
- All 43 in-scope endpoints.
- 108 of the 115 requirement and acceptance IDs: Verified, Verified in CI, Met by design or
  Met by configuration (see `traceability.md`).
- AC-01 to AC-10 and AC-12 to AC-15.

**Implemented but not verified:**
- Positive container start, and `docker compose up`. Both are blocked by the next category
  (the breached-password list) and by local Docker.
- NFR-DEP-02 (Compose).
- NFR-PERF-01 and 02 (latency at 50,000 rows).

**Blocked by an owner decision:**
- The breached-password list download (Task 7).
- Merging PRs #3 to #14.

**Deferred by approved scope:**
- FR-CAT-06, FR-REC-01, FR-EXP-01 (Could).
- FR-AUTH-10, FR-ADM-01 to 03 and AC-11 (Won't v1.0, F8).
- E-02 (currency suggestion) and the remaining Should items in Task 15.
- Concurrency and performance suites (Task 16).
- DR-41.

## 2. Architecture overview

The application is a modular monolith: FastAPI with synchronous SQLAlchemy 2 and psycopg 3
on PostgreSQL 16 (D2).

**Module ranks** (D2 §5.1): `core` 0; `ledger` and `auth` 1; `categories` and `accounts` 2;
`transactions`, `transfers` and `reports.queries` 3; `budgets` 4; `reports.service` 5.

**Exceptions to the rank rule:**
- E3: `reports.queries` reads any model, and `budgets` calls it.
- E4: the categories interface is implemented by the owning modules and wired in `app.main`.

**Layering inside each module:** router, then service (the use case, which owns the
transaction), then repository (which never commits).

**Commits:** `core.db.transaction(session)` is the only commit point, and the session
dependency never commits.

**Locking:** writes take the user row `FOR KEY SHARE` first. Locks then follow the ADR-0024
global order: user, categories by ascending id, accounts by ascending id, then existing rows.

## 3. Completed tasks

| Task | Scope | Branch | PR | State |
|---|---|---|---|---|
| 3 | Core infrastructure | `feat/task-03-core-infrastructure` | [#2](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/2) | Merged (13a0563) |
| 4 | Core utilities | `feat/task-04-core-utilities` | [#3](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/3) | CI verified, open |
| 5 | Schema and seed | `feat/task-05-schema` | [#4](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/4) | CI verified, open |
| 6 | Accounts | `feat/task-06-accounts` | [#5](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/5) | CI verified, open |
| 7 | Registration, profile, password policy | `feat/task-07-registration` | [#6](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/6) | CI verified, open; blocked by owner decision (list download) |
| 8 | Sign-in, refresh, sign-out, password change | `feat/task-08-sign-in` | [#7](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/7) | CI verified, open |
| 9 | Rate limits, password reset, deletion | `feat/task-09-rate-limits-reset` | [#8](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/8) | CI verified, open |
| 10 | Categories | `feat/task-10-categories` | [#9](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/9) | CI verified, open |
| 11 | Transactions | `feat/task-11-transactions` | [#10](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/10) | CI verified, open |
| 12 | Transfers | `feat/task-12-transfers` | [#11](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/11) | CI verified, open |
| 13 | Budgets and budget copy (ADR-0035) | `feat/task-13-budgets` | [#12](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/12) | CI verified, open |
| 14 | Reports and dashboard | `feat/task-14-reports` | [#13](https://github.com/eyad158mohamed-stack/personal-finance-management-system/pull/13) | CI verified, open |
| Audit | CI jobs 4 and 6, acceptance tests, this report | `chore/acceptance-audit` | #14 | CI verified, open |

**Branch heads (items 17 and 18):**

| Branch | Head |
|---|---|
| `main` | 13a0563 |
| Task 4 | 255485b |
| Task 5 | 651779d |
| Task 6 | dddb99b |
| Task 7 | 9dbe017 |
| Task 8 | 7143bca |
| Task 9 | 08dc533 |
| Task 10 | f5bfb9c |
| Task 11 | a26af40 |
| Task 12 | 33279bc |
| Task 13 | 6afd53c |
| Task 14 | aa069b2 |
| Audit | 977801e plus the commit that adds this report |

## 4. API endpoint inventory (D5 catalogue)

The full catalogue is in D5. Only E-02 (currency suggestion, Task 15) is not built.

**Health:**
- `GET /health/live`, `GET /health/ready`.

**Auth (`/api/v1/auth`):**
- `register`, `sign-in`, `refresh`, `sign-out`.
- `password-reset/request`, `password-reset/complete`.

**Users (`/api/v1/users/me`):**
- `GET`, `PATCH`.
- `POST /password`, `POST /deletion`.

**Accounts:**
- Create, list, get, `PATCH`, `DELETE`.
- `archive`, `unarchive`.

**Categories, transactions, transfers and budgets:**
- Create, list, get, `PATCH`, `DELETE` for each.
- Budgets also have `POST /budgets/copy`.

**Reports:**
- `summary`, `spending-by-category`, `monthly-trend`, `balances`, `dashboard`.

## 5. Database schema

The schema is built by Alembic migrations (D3), and CI runs `alembic upgrade head` followed by
`alembic check` on an empty database.

**Tables:**
- `users`, `token_families`, `refresh_tokens`, `password_reset_tokens`, `rate_limit_counters`.
- `accounts`, `categories` (system rows seeded), `ledger_entries`, `transfers`, `budgets`.

**Integrity:**
- Money is `NUMERIC(19,4)` with positive-amount checks.
- Uniqueness per user: account names, category names, and budgets by (category, currency,
  month).
- Deleting a user cascades to all of that user's data (SEC-DATA-07, proved by
  `test_deletion_erases_every_financial_row`).

## 6. Authentication and authorization

**Credentials and tokens:**
- Passwords: Argon2id, NFKC normalization, and the PWD-01 to PWD-08 policy, including the
  breached-password list.
- Access tokens: JWT, with key ids and rotation.
- Refresh tokens: opaque 32-byte tokens, stored only as a hash. They rotate on every use, and
  reusing one revokes its whole family.
- Sign-out revokes the family. A password change or reset revokes every family.

**Rate limiting and errors:**
- Rate limits are stored in PostgreSQL, using HMAC-keyed counters.
- Responses use the same generic 401 whether the email exists or not, and password reset always
  answers 202.

**Authorization:**
- Every query is scoped by `user_id`.
- A foreign resource returns the same 404 as a missing one (G-12).

## 7. Financial logic

**Money:**
- Money is `Decimal` end to end and travels as strings in JSON. No `float` appears in `app/`.
- Scale is checked against the ISO 4217 minor units (FR-CUR-03).

**Ledger:**
- Transactions and transfer legs are rows in one ledger.
- A balance is the opening balance plus all of the account's entries.

**Performance figures** (income, expenses, net, spending, trend, budgets):
- They count only income and expense entries. Transfers and opening balances are excluded
  (FR-REP-00).
- Every total is grouped by currency and never converted (FR-REP-05).

**Dates and time:**
- "Today" is the user's own date in their time zone (AC-12: Cairo and Kiritimati).
- Timestamps are stored in UTC.

**Budgets:**
- Status: `on_track` below 80%, `warning` from 80% up to 100%, `exceeded` above 100%.
- These thresholds are computed with exact decimals.

## 8. Security audit results

**Per-task security audits** are recorded in the `task-NN-*.md` files. Every finding was fixed
or recorded.

**Final checks run on the audit branch:**
- **Logging:** no logger call carries a token, password, secret or email.
- **Error responses:** unhandled errors return a generic 500 and log only the type and stack
  frames (NFR-OBS-03, proved by the AC-06 failure test).
- **SQL:** no SQL is built from strings (Ruff S608 is enforced; the one test hit was rewritten).
- **Secrets:** they come only from environment variables. A production container started
  without them refuses to start (CI image job).
- **Headers:** security headers are set, plus HSTS in production.
- **Ruff `S` (Bandit rules):** clean.

## 9 to 12. Test, coverage, static analysis and type-checking results

These are the actual results of CI run 49427517131 on 977801e:

| Check | Result |
|---|---|
| Ruff lint and format | Passed (133 files) |
| mypy, strict mode | Passed (130 source files) |
| pytest on PostgreSQL 16 | 808 passed, 0 skipped, 0 failed |
| Branch coverage | 98.23% (gate: 85%) |
| Migrations | `alembic upgrade head` then `alembic check` on an empty database: passed |

Ruff and mypy were also run locally on every commit with the same result. The database suites
were not run locally, because Docker Desktop is broken on the development machine.

## 13. Dependency security

`pip-audit` runs as CI job 4 over the locked dependency set. Its result: "No known
vulnerabilities found". It gave the same result locally.

## 14. Docker verification

**Verified in CI (job 6):**
- The multi-stage image builds.
- The runtime user is not root.
- A production container started without secrets exits with an error and does not hang.
- `compose.yaml` is valid (`docker compose config`). The audit found that the Mailpit service
  promised by D7 §4 for the password-reset task was missing. It was added, pinned by digest,
  and the API in Compose now sends reset email to it over SMTP.

**Not verified:**
- A running container that serves requests.
- `docker compose up` (API, PostgreSQL and Mailpit).

Both need the breached-password list, and the second also needs working local Docker.

## 15. CI results

All six D7 §6 jobs pass on the audit branch:
1. Lint and format.
2. Type check.
3. Tests on PostgreSQL 16.
4. Dependency audit.
5. Static security (inside job 1).
6. Image build.

Each task PR passed jobs 1 to 3 on its own head. Jobs 4 and 6 were added by the audit.

## 16. Requirements traceability

See [`traceability.md`](traceability.md). It covers 115 IDs: FR, NFR, SEC, PWD and AC.
- Every Must requirement in scope is marked Verified, Verified in CI, Met by design or Met by
  configuration.
- Not verified: NFR-PERF-01 and 02 (Task 16), and NFR-DEP-02 (Compose, not run here).

**Literal acceptance scenarios** are in `tests/api/test_acceptance.py`:
- AC-04: balance consistency, including an independent recomputation.
- AC-06: a failure part-way through a transfer saves nothing.
- AC-09: performance figures versus balances.
- AC-10: pagination.
- AC-12: Cairo and Kiritimati.

## 19. Pull requests

PRs #2 to #14 are listed in section 3. Only #2 is merged. The others stay open until the owner
authorizes merging. They are stacked, so merge them in order, from #3 to #14.

## 20. Outstanding owner decisions

1. **Breached-password list:** download SecLists into
   `app/auth/data/breached-passwords.txt` (Task 7). This blocks runtime start.
2. **Merges:** authorize merging PRs #3 to #14, in order.
3. **D3 wording (Task 5, finding F-5):** D3 §7.2's claim that `RESTRICT` breaks user deletion
   does not hold on PostgreSQL 16.16. The schema follows D3, and D3 was not edited. This is a
   note to the owner only.

## 21. Known limitations

- Nothing was verified on the development machine with Docker, because Docker Desktop is broken
  there. The database suites ran only in CI.
- Concurrency is protected by the lock order and by row locks (ADR-0024, ADR-0035), and the
  lock order is tested by statement capture. Multi-session race tests are Task 16.
- Lists that grow with user data are paged (DR-12). The dashboard shows at most 100 rows per
  section.

## 22. Deferred functionality

- **Could:** FR-CAT-06, FR-REC-01, FR-EXP-01.
- **Won't for v1.0 (F8):** FR-AUTH-10, FR-ADM-01 to 03, AC-11.
- **Task 15:** E-02 and the remaining Should items.
- **Task 16:** performance and concurrency suites.
- **DR-41.**

## 23 to 25. Fresh setup, running the application, running the tests

**Fresh setup.** Python 3.12, uv and Docker are required.

```
git clone https://github.com/eyad158mohamed-stack/personal-finance-management-system
cd personal-finance-management-system
git checkout chore/acceptance-audit
export UV_PYTHON=3.12
uv sync --frozen
```

**Running the application.** This needs the breached-password list to be in place (see
decision 1 above).

```
docker compose up --build    # db, migrate (alembic upgrade head, ADR-0012), api, mailpit
# API docs: http://127.0.0.1:8000/docs   Mailpit: http://127.0.0.1:8025
```

**Running the tests.** The test suite brings its own small breached-password list.

```
export PFMS_TEST_DATABASE_URL=postgresql+psycopg://pfms:pfms_dev_only@127.0.0.1:5432/pfms
uv run ruff check . && uv run ruff format --check . && uv run mypy app tests
uv run pytest --cov=app --cov-branch --cov-fail-under=85
```

## 26. Review bundle

The bundle is `pfms-final-review-bundle.zip`, delivered beside this report. It contains:
- `app/`, `tests/`, `alembic/`, the workflow, the Dockerfile, `compose.yaml`, `pyproject.toml`
  and `uv.lock`.
- The `docs/implementation/` files.
- A `MANIFEST.sha256` with the SHA256 hash of every file.

## Acceptance audit checklist (mandate §15)

| # | Item | Result |
|---|---|---|
| 1 | In-scope SRS requirements implemented | Yes; see `traceability.md` |
| 2 | Evidence for every acceptance criterion | AC-01 to 10 and 12 to 15 tested; AC-11 deferred |
| 3 | Endpoints work | 43 of 43 in-scope endpoints tested |
| 4 | Schema matches the architecture | `alembic check` plus schema tests |
| 5 | Migrations run from a clean database | CI, every run |
| 6 to 11 | Registration, authentication, refresh rotation, sign-out, password reset, rate limiting | Verified (auth suites) |
| 12 | User isolation | Verified in every suite |
| 13 to 15 | Accounts, categories, transactions | Verified |
| 16 | Atomic transfers | Verified (AC-06 failure test) |
| 17 to 19 | Budgets, reports, dashboard | Verified (AC-08, AC-09) |
| 20 | Decimal money | Verified |
| 21 | Opening balances | Verified (AC-09) |
| 22 | Transfers excluded from income and expenses | Verified (AC-08, AC-09) |
| 23 | Time zones | Verified (AC-12) |
| 24 | Database integrity | Verified (constraint tests) |
| 25 | Concurrency protections | Lock order verified; race suites are Task 16 |
| 26 | Docker deployment | Image verified in CI; runtime blocked by decision 1 |
| 27 | CI passes | Yes, all six jobs |
| 28 | Security review | Done (section 8) |
| 29 | Docs match the implementation | Task docs, PROGRESS and this report updated |
| 30 | No approved ADR or baseline doc modified | ADR files unchanged. ADR README gained the 0035 row. Decision register: status lines only (r6 DR-46 and DR-47, r7 recording the owner's acceptances) |
| 31 | Unrelated user files untouched | `git log --all -- 'e2-approval*'` is empty |

## Learning notes

**Why one commit point?** Locks and rollbacks are only correct when a single place decides that
a use case is finished. A repository that committed on its own would let half a transfer reach
the disk. The AC-06 failure test shows this protection working.

**Why a global lock order?** Two requests that lock the same rows in different orders can
deadlock. When every write locks user, then categories, then accounts, then rows, always in
ascending id order, that cycle cannot form.

**Why separate performance figures from balances?** A transfer moves money between your own
accounts, so it is not income or spending. An opening balance is money you already had. Counting
either one would distort budgets and reports. A balance, on the other hand, must include both.
