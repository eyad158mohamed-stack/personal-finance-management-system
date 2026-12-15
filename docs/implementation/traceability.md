# Requirements traceability (Tasks 3 to 14)

Generated on 2026-12-15 from `docs/requirements.md` (SRS) against the code on `chore/acceptance-audit` (commit 977801e). "Code" and "Tests" list files that cite the requirement ID; "Status" is the audit's verdict. Test evidence is the CI run on PostgreSQL 16: 808 passed, 0 skipped, 98.23% branch coverage.

Statuses: **Verified** (a test on real PostgreSQL proves it), **Verified in CI** (a CI job proves it), **Met by design** (structural, no single test), **Not verified** (implemented, evidence pending), **Deferred** (outside v1.0 or Tasks 3 to 14).

| ID | Priority | Status | Code | Tests / evidence |
|---|---|---|---|---|
| FR-AUTH-01 | Must | Verified | auth/repository.py | `api/auth/test_registration.py` (E-01 register, normalized email, duplicate 409) |
| FR-AUTH-02 | Must | Verified | — | `auth/password_policy.py` on register, change, reset; tests `api/auth/test_registration.py`, `api/auth/test_tokens.py` (E-10), `api/auth/test_password_reset.py` (PWD-01 to 08 rows) |
| FR-AUTH-03 | Must | Verified | — | api/auth/test_tokens.py |
| FR-AUTH-04 | Must | Verified | — | E-05 refresh with rotation; `api/auth/test_tokens.py` |
| FR-AUTH-05 | Must | Verified | — | E-06 sign-out revokes the family; `api/auth/test_tokens.py` |
| FR-AUTH-06 | Must | Verified | — | api/auth/test_profile.py |
| FR-AUTH-07 | Must | Verified | auth/token_service.py | `api/auth/test_tokens.py` (E-10: current password required; refresh tokens revoked) |
| FR-AUTH-08 | Must | Verified | — | api/auth/test_password_reset.py |
| FR-AUTH-09 | Must | Verified | — | E-06/E-07 reset; `api/auth/test_password_reset.py` (AC-13) |
| FR-AUTH-10 | Won't | Deferred (Won't v1.0) | — | With F8 administration |
| FR-AUTH-11 | Must | Verified | core/config.py, core/email.py | `unit/core/test_config.py`, `startup/test_config_startup.py` (backend selection; production refuses in-memory/Mailpit), `api/auth/test_password_reset.py` (in-memory delivery) |
| FR-ACC-01 | Must | Verified | accounts/models.py, accounts/schemas.py | api/accounts/test_accounts.py |
| FR-ACC-02 | Must | Verified | — | Unique index per user; `api/accounts/test_accounts.py::test_names_are_unique_per_user_and_case_sensitive` |
| FR-ACC-03 | Must | Verified | — | E-12 to E-17; `api/accounts/test_accounts.py` |
| FR-ACC-04 | Must | Verified | accounts/service.py | `api/accounts/test_accounts.py` balance tests; `api/test_acceptance.py` AC-04 |
| FR-ACC-05 | Must | Verified | accounts/service.py | api/transactions/test_transactions.py |
| FR-ACC-06 | Must | Verified | ledger/models.py, ledger/service.py | `api/accounts/test_accounts.py` (delete refused with entries, 409) |
| FR-ACC-07 | Must | Verified | accounts/service.py | api/accounts/test_accounts.py, db/schema/test_deletion.py |
| FR-ACC-08 | Must | Verified | — | api/transactions/test_transactions.py |
| FR-TXN-01 | Must | Verified | core/money.py, transactions/schemas.py, transactions/service.py | api/transactions/test_transactions.py |
| FR-TXN-02 | Must | Verified | transactions/service.py | `api/transactions/test_transactions.py` (`category_type_mismatch`) |
| FR-TXN-03 | Must | Verified | core/money.py, transactions/service.py | `api/transactions/test_transactions.py` and `unit/core/test_money.py` (scale, zero, negative refused) |
| FR-TXN-04 | Must | Verified | — | E-21 to E-23; `api/transactions/test_transactions.py`, `api/test_acceptance.py` (AC-04) |
| FR-TXN-05 | Must | Verified | core/http.py | `api/test_acceptance.py` AC-10; page tests in every list suite |
| FR-TXN-06 | Must | Verified | ledger/service.py | `api/transactions/test_transactions.py::test_list_filters_sorts_and_hides_transfer_legs`; AC-10 |
| FR-TXN-07 | Must | Verified | — | Sorts `-date`, `date`, `-amount`, `amount`; `test_list_filters_sorts_and_hides_transfer_legs` |
| FR-TXN-08 | Must | Verified | core/clock.py, transactions/service.py | api/transactions/test_transactions.py, unit/core/test_clock.py |
| FR-TXN-09 | Must | Verified | — | `created_at`/`updated_at` in every Transaction response; ADR-0033 tests (column-exact updates) |
| FR-TRF-01 | Must | Verified | core/money.py, transfers/models.py, transfers/service.py | api/transfers/test_transfers.py |
| FR-TRF-02 | Must | Verified | — | One transaction; `api/test_acceptance.py::test_ac_06_a_failure_part_way_through_a_transfer_saves_neither_side`, `api/transfers/test_transfers.py::test_a_missing_leg_is_a_generic_500_and_nothing_is_written` |
| FR-TRF-03 | Must | Verified | transfers/service.py | `api/transfers/test_transfers.py` (same account, `currency_mismatch`, archived) |
| FR-TRF-04 | Must | Verified | — | api/reports/test_reports.py |
| FR-TRF-05 | Must | Verified | ledger/models.py | `api/transfers/test_transfers.py` (edit/delete both legs; leg invariant 500) |
| FR-TRF-06 | Must | Verified | — | No category on transfers; E-25 list; legs hidden from E-20 (`test_create_writes_the_header_and_two_legs`). The optional account activity list is not built ("may"). |
| FR-TRF-07 | Must | Verified | transfers/service.py | `api/transfers/test_transfers.py` and `api/test_acceptance.py` AC-12 (`date_in_future`) |
| FR-CAT-01 | Must | Verified | categories/models.py, categories/service.py | api/categories/test_categories.py, db/schema/test_seed.py |
| FR-CAT-02 | Must | Verified | categories/repository.py | `api/categories/test_categories.py` (system category edit/delete refused), `db/schema/test_seed.py` |
| FR-CAT-03 | Must | Verified | — | E-31 to E-33; type not editable (`type` is an unknown field); `api/categories/test_categories.py` |
| FR-CAT-04 | Must | Verified | — | api/categories/test_categories.py |
| FR-CAT-05 | Must | Verified | budgets/service.py | api/categories/test_categories.py |
| FR-CAT-06 | Could | Deferred (Could) | — | Not in v1.0 scope |
| FR-BUD-01 | Must | Verified | budgets/models.py, budgets/service.py, core/money.py | api/budgets/test_budgets.py |
| FR-BUD-02 | Must | Verified | budgets/service.py | api/budgets/test_budgets.py |
| FR-BUD-03 | Must | Verified | — | E-36 to E-38; `api/budgets/test_budgets.py` |
| FR-BUD-04 | Must | Verified | budgets/schemas.py, reports/queries.py | api/budgets/test_budgets.py |
| FR-BUD-05 | Must | Verified | budgets/schemas.py, budgets/service.py | unit/budgets/test_progress.py |
| FR-BUD-06 | Should | Verified | budgets/service.py | api/budgets/test_budgets.py |
| FR-REP-00 | Must | Verified | reports/queries.py, reports/schemas.py, reports/service.py | api/reports/test_reports.py |
| FR-REP-01 | Must | Verified | reports/queries.py, reports/service.py | api/reports/test_reports.py |
| FR-REP-02 | Must | Verified | reports/queries.py, reports/service.py | api/reports/test_reports.py |
| FR-REP-03 | Must | Verified | reports/queries.py, reports/service.py | api/reports/test_reports.py |
| FR-REP-04 | Must | Verified | reports/queries.py, reports/service.py | api/reports/test_reports.py |
| FR-REP-05 | Must | Verified | reports/schemas.py | `api/reports/test_reports.py`, `api/test_acceptance.py` AC-09 (EGP and USD totals apart) |
| FR-REP-06 | Should | Verified | core/clock.py, reports/service.py | api/reports/test_reports.py |
| FR-CUR-01 | Must | Verified | core/config.py, core/currency.py | unit/core/test_currency.py |
| FR-CUR-02 | Must | Verified | core/currency.py | unit/core/test_currency.py |
| FR-CUR-03 | Must | Verified | core/currency.py | `unit/core/test_currency.py`, `api/core/test_core_types.py` |
| FR-CUR-04 | Must | Verified | — | unit/core/test_currency.py |
| FR-ADM-01 | Won't | Deferred (Won't v1.0) | — | F8 |
| FR-ADM-02 | Won't | Deferred (Won't v1.0) | — | F8 |
| FR-ADM-03 | Won't | Deferred (Won't v1.0) | — | F8 |
| FR-REC-01 | Could | Deferred (Could) | — | Not in v1.0 scope |
| FR-EXP-01 | Could | Deferred (Could) | — | Not in v1.0 scope |
| NFR-PERF-01 |  | Verified (local, before release) | — | `tests/perf/run_perf.py` (T-PERF-1, T-IDX-1): 50,000 transactions, API capped at 2 CPU / 2 GB, every read p95 < 70 ms, writes < 60 ms; see `task-16-concurrency-and-performance.md`. Re-run on the production platform (release checklist) |
| NFR-PERF-03 |  | Verified | core/http.py | `page_size` max 100 tests in every list suite; AC-10 (500 refused) |
| NFR-PERF-05 |  | Met by design | — | Migrations create I-12 to I-24 (D3 §9); `alembic check` in CI |
| NFR-REL-01 |  | Verified | — | `core.db.transaction` per use case; rollback tests in `tests/commit`, AC-06 failure test |
| NFR-REL-03 |  | Verified | core/money.py | `unit/core/test_money.py`, `db/schema/test_money_columns.py`, AC-05 |
| NFR-REL-05 |  | Verified | — | UTC timestamps (G-6); `unit/core/test_clock.py` |
| NFR-REL-07 |  | Verified | — | `api/test_acceptance.py::test_ac_04_balances_equal_an_independent_recomputation` |
| NFR-MNT-01 |  | Met by design / CI | — | Ruff, strict mypy, pytest gates, OpenAPI at `/openapi.json`, `/api/v1`; see D7 §6 |
| NFR-MNT-03 |  | Met by design / CI | — | Ruff, strict mypy, pytest gates, OpenAPI at `/openapi.json`, `/api/v1`; see D7 §6 |
| NFR-MNT-05 |  | Met by design / CI | — | Ruff, strict mypy, pytest gates, OpenAPI at `/openapi.json`, `/api/v1`; see D7 §6 |
| NFR-TST-01 |  | Met by design / CI | — | Ruff, strict mypy, pytest gates, OpenAPI at `/openapi.json`, `/api/v1`; see D7 §6 |
| NFR-TST-03 |  | Met by design / CI | — | Ruff, strict mypy, pytest gates, OpenAPI at `/openapi.json`, `/api/v1`; see D7 §6 |
| NFR-TST-05 |  | Met by design / CI | — | Ruff, strict mypy, pytest gates, OpenAPI at `/openapi.json`, `/api/v1`; see D7 §6 |
| NFR-API-01 |  | Met by design / CI | — | Ruff, strict mypy, pytest gates, OpenAPI at `/openapi.json`, `/api/v1`; see D7 §6 |
| NFR-API-03 |  | Met by design / CI | — | Ruff, strict mypy, pytest gates, OpenAPI at `/openapi.json`, `/api/v1`; see D7 §6 |
| NFR-API-05 |  | Verified | core/money.py | `api/core/test_core_types.py` (money as strings), response assertions in every suite |
| NFR-OBS-01 |  | Verified | core/request_id.py | api/core/test_request_correlation.py, unit/core/test_request_id.py |
| NFR-OBS-03 |  | Verified | — | Generic 500 `internal_error`, type and frames logged, never the message; core error tests and AC-06 failure test |
| NFR-DEP-01 |  | Verified in CI | — | Multi-stage Dockerfile; CI job "Image build" asserts `id -u` ≠ 0 |
| NFR-DEP-02 |  | Verified in CI | — | CI job "Image build": `docker compose up --wait` of db, migrate, api and Mailpit, then `/health/live`, `/health/ready` and the Mailpit UI (PR #15) |
| NFR-DEP-03 |  | Met by design | — | One image; configuration only by `PFMS_*` variables (`core/config.py`) |
| SEC-AUTH-01 |  | Verified | — | Argon2id via argon2-cffi; `unit/core/test_security.py` |
| SEC-AUTH-03 |  | Verified | auth/token_service.py | `api/auth/test_tokens.py` (rotation, reuse revokes the family, expiry) |
| SEC-AUTH-05 |  | Verified | auth/schemas.py, auth/token_service.py | `api/auth/test_tokens.py` (unknown email and wrong password give the same 401) |
| SEC-AUTH-07 |  | Verified | auth/reset_service.py, core/email.py | `api/auth/test_password_reset.py` (AC-13: token absent from responses and captured logs) |
| PWD-01 |  | Verified | auth/password_policy.py | unit/auth/test_password_policy.py |
| PWD-03 |  | Verified | auth/password_policy.py | `unit/auth/test_password_policy.py` (NFKC, spaces allowed) |
| PWD-05 |  | Verified | auth/password_policy.py | `unit/auth/test_password_policy.py`, `api/auth/test_registration.py` (breached list), `unit/auth/test_password_policy.py::test_the_shipped_blocklist_loads_and_is_filtered` (shipped SecLists list, PR #15) |
| PWD-07 |  | Verified | auth/password_policy.py | api/auth/test_registration.py |
| SEC-AUTHZ-01 |  | Verified | — | Every query scoped by `user_id`; isolation tests in every feature suite (AC-03) |
| SEC-AUTHZ-03 |  | Verified | — | Token required on every non-public route; 401 tests per feature |
| SEC-AUTHZ-05 |  | Verified | — | Malformed UUIDs are 422; accounts tests |
| SEC-DATA-01 |  | Met by configuration | — | HTTPS at the proxy; HSTS in production (`test_hsts_only_in_production`) |
| SEC-DATA-03 |  | Verified | — | Pydantic schemas with `extra="forbid"` and unknown query parameters refused |
| SEC-DATA-05 |  | Verified | — | api/core/test_http_rules.py |
| SEC-DATA-07 |  | Verified | — | `api/auth/test_password_reset.py::test_deletion_erases_every_financial_row` |
| SEC-DEV-01 |  | Verified in CI | — | Base images and actions pinned by digest; pip-audit job |
| SEC-DEV-03 |  | Verified in CI | — | Non-root runtime image without build tools (image job) |
| AC-01 |  | Verified | — | api/auth/test_registration.py |
| AC-02 |  | Verified | — | api/auth/test_tokens.py |
| AC-03 |  | Verified | — | api/transactions/test_transactions.py |
| AC-04 |  | Verified | — | `api/test_acceptance.py::test_ac_04_*` (literal scenario and independent recomputation) |
| AC-05 |  | Verified | — | api/core/test_core_types.py, api/reports/test_reports.py, unit/core/test_money.py |
| AC-06 |  | Verified | — | api/test_acceptance.py, api/transfers/test_transfers.py |
| AC-07 |  | Verified | — | api/categories/test_categories.py |
| AC-08 |  | Verified | — | api/budgets/test_budgets.py |
| AC-09 |  | Verified | — | api/reports/test_reports.py, api/test_acceptance.py |
| AC-10 |  | Verified | — | `api/test_acceptance.py::test_ac_10_pagination_and_filtering` |
| AC-11 |  | Deferred | — | Placeholder for F8; not part of v1.0 acceptance |
| AC-12 |  | Verified | — | api/test_acceptance.py, api/transfers/test_transfers.py, unit/core/test_clock.py |
| AC-13 |  | Verified | — | api/auth/test_password_reset.py |
| AC-14 |  | Verified | — | api/auth/test_registration.py |
| AC-15 |  | Verified | core/errors.py | api/core/test_core_types.py, unit/core/test_currency.py |
