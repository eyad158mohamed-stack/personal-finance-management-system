# Task 5: database schema and seed (Alembic, D3 tables, system categories)

| Field | Value |
|---|---|
| Branch | `feat/task-05-schema` (from `feat/task-04-core-utilities` at 255485b) |
| Requirements | FR-CAT-01, NFR-REL-02, NFR-REL-04, NFR-DEP-04, NFR-MNT-06, SEC-AUTHZ-01, AC-05 (database side) |
| Design sources | D3 v0.8 (all tables, §7 integrity, §8 constraints C-01 to C-25, indexes I-01 to I-24); D6 §4.7; D7 §2, §4, §5, §6; D8 §3; ADR-0004, ADR-0012, ADR-0013, ADR-0017, ADR-0030 to ADR-0032; DR-24 |
| Status | Technically complete; PR open (owner merges) |

## What was built and why

| File | Purpose |
|---|---|
| `app/core/db.py` | Shared column types (`UuidPk`, `Timestamp`, `CurrencyCode`, `MoneyValue`) and `currency_format_check()`, so every table spells a key, timestamp, currency and money column the same way. |
| `app/auth/models.py` | `users`, `token_families`, `refresh_tokens`, `password_reset_tokens`. |
| `app/core/rate_limit.py` | `rate_limit_counters` (owned by core, ADR-0023). |
| `app/accounts/models.py`, `app/categories/models.py`, `app/budgets/models.py`, `app/transfers/models.py`, `app/ledger/models.py` | The financial tables, each in the module that owns it (D2 ranks). |
| `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako` | Alembic setup. The URL comes only from `PFMS_DATABASE_URL`; tests hand in a connection instead. `env.py` imports every model module, which is the registry `alembic check` compares against. |
| `alembic/versions/0001_initial_schema.py` | The D3 schema: 10 tables, every key, check and index. Drafted by autogenerate, reviewed against D3 line by line. |
| `alembic/versions/0002_seed_system_categories.py` | The ten system categories with fixed literal UUIDs (DR-24), as a separate data migration (D6 §4.7). |
| `Dockerfile`, `.dockerignore` | The image now carries `alembic/` and `alembic.ini` (D7 §2). |
| `compose.yaml` | New one-off `migrate` service; `api` waits for it to exit 0 (D7 §4). |
| `.github/workflows/ci.yml` | Job 3 runs `alembic upgrade head` and `alembic check` on the empty database before the tests (D7 §6, T-DEP-4). |
| `tests/conftest.py`, `tests/support.py` | Session fixture `migrated_database_url` runs `alembic upgrade head` once (D8 §3.1 item 1); helpers `alembic_config` and `migrate`. |

System category ids: income `…0001` to `…0003`, expense `…0101` to `…0107`, all under the prefix `00000000-0000-4000-8000-000000000`.

## How it works

- **Naming convention.** `Base.metadata` (Task 3) names every constraint `pk_`, `uq_`, `ck_`, `fk_`, `ix_`. The migration uses the same names, so errors can be mapped from the constraint name (`register_constraint_error`) and a schema test checks the prefixes.
- **Ownership in the keys.** Ledger entries and transfers point at `accounts(id, user_id, currency)`, and entries at `categories(id, type)`. The database itself refuses an entry on another user's account, in another currency, or with a category of the wrong type.
- **NO ACTION inside user data, CASCADE from users.** Deleting a user removes everything in one statement; deleting an account or category that is still used fails.
- **Migrations are never run at startup** (ADR-0012). Compose and production run `alembic upgrade head` as a separate one-off job with the same image.

## Interview notes

- *Why composite foreign keys instead of checks in the service?* A check in Python can race or be forgotten; a key cannot. `(account_id, user_id, currency)` makes cross-user and cross-currency writes impossible, even for a buggy service.
- *Why `NO ACTION` and not `RESTRICT`?* `NO ACTION` is checked at the end of the statement, so a user deletion that cascades through accounts and their entries succeeds. D3 chose it for that reason (see finding F-5 for what PostgreSQL 16 actually does with `RESTRICT`).
- *Why a separate seed migration?* Schema and data change for different reasons. Fixed UUIDs make the rows the same everywhere, so a client or test can refer to "Groceries" by id.
- *Why does `alembic/env.py` refuse offline mode?* Offline SQL generation is not part of the deployment procedure (D7 §5), and refusing it avoids an untested path.
- *Why rounding tests (T-MON-4)?* `NUMERIC(14,2)` silently rounds `1.005` to `1.01`. The test documents that the database cannot reject excess decimals, which is why the `Money` type must.

## Tests added

| File | Covers |
|---|---|
| `tests/db/schema/test_schema_guard.py` | D3 §7.4 schema guard: every `user_id` table cascades to `users`; every table except `rate_limit_counters` has a cascading path; the full foreign-key table of D3 §7.1, with every `ON DELETE` and `ON UPDATE` action; constraint name prefixes. |
| `tests/db/schema/test_seed.py` | The ten system categories and ids; case-insensitive name uniqueness. |
| `tests/db/schema/test_deletion.py` | T-DEL-1 (with a second user unchanged), T-DEL-3, T-DEL-4, transfer delete removes both legs, account currency frozen while referenced (D3 §7.3). |
| `tests/db/schema/test_constraints.py` | 15 database backstops (C-02, C-04, C-06, C-08, C-11, C-12, C-13, C-15 to C-19, C-21) plus a cross-user reference. |
| `tests/db/schema/test_money_columns.py` | T-MON-4: all four money columns are `NUMERIC(14,2)`; rounding, overflow, and a value rounding to zero. |
| `tests/db/schema/test_migrations.py` | In a disposable database: upgrade from empty agrees with the models (`compare_metadata`), downgrade to base and upgrade again, T-DEL-2. |

Results on PostgreSQL 16.16: 413 passed, 0 skipped; total branch coverage 98%. Ruff and strict mypy clean. `alembic upgrade head`, `alembic check` and `downgrade base` run clean. `docker compose up`: `migrate` exits 0, then `api` reports `/health/ready` 200.

## Self-audit findings

| # | Severity | Finding | Fix |
|---|---|---|---|
| F-1 | Medium | A scripted edit truncated `app/core/db.py` during development. | Restored from Git, edit reapplied with asserts; full suite re-run. |
| F-2 | Low | T-DEL-4 assumed which of two violated keys PostgreSQL reports first; the order is unspecified. | The test accepts either for the doubly used category and proves each key separately. |
| F-3 | Low | Alembic printed nothing when run from the CLI (no logging configured). | `env.py` configures logging from `alembic.ini` for CLI runs only, never in tests. |
| F-4 | Info | Autogenerate output exceeded the line length. | Formatted with Ruff; reviewed content unchanged. |
| F-5 | **Owner note** | D3 §7.2 says `RESTRICT` keys can make user deletion fail (T-DEL-2). On PostgreSQL 16.16 they do not for the T-DEL-1 data: the user deletion succeeds even with all five keys set to `RESTRICT`. | No schema change; `NO ACTION` stays as D3 decides. T-DEL-2 now characterises the observed behaviour, and `test_foreign_keys_match_d3_exactly` pins every `ON DELETE` action, which is what catches a future change to `RESTRICT`. D3 is approved and was not edited; a wording correction there is the owner's call. |

Security review: no credential in `alembic.ini` or the migrations (URL from the environment only); the disposable-database names in tests are generated, never input; no new runtime dependency besides Alembic (approved by ADR-0012).

## Known limitations

- `rate_limit_counters` has no link to users by design (HMAC subject, D3 §7.4); the user-deletion service in Task 6 deletes the email-keyed counters itself.
- The two-user test of D3 §7.4 also needs the user-deletion service and refresh-token rejection, so it belongs to Task 6; T-DEL-1 covers the database half now.
