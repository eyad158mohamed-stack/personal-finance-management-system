# Task 6: accounts (with access-token verification and `current_user`)

| Field | Value |
|---|---|
| Branch | `feat/task-06-accounts` (from `feat/task-05-schema` at 651779d) |
| Requirements | FR-ACC-01 to 07, FR-CUR-01, 03, NFR-REL-03, SEC-AUTHZ-01, 02, 05, SEC-AUTH-02, AC-04 (balance part), AC-15 |
| Design sources | D5 §2, §4, §5, §6.2; D6 §2.2, §3.1, §3.3, §3.4, §4.2, §4.3; D3 §5.2, §5.3, §11.2; ADR-0003, ADR-0005 rules 4 to 9, ADR-0006, ADR-0015, ADR-0016, ADR-0020, ADR-0024 items 1 to 4 and 7, ADR-0027, ADR-0033 r2; DR-01, DR-04, DR-05, DR-11 (accepted 2026-12-14) |
| Status | Technically complete; PR open (owner merges) |

## What was built and why

The handoff places accounts (task 6) before sign-in (task 8), but every account endpoint is
protected. So this task also builds the verifying half of authentication: the JWT settings,
`core.security` verification and `auth.dependencies.current_user`. Token **issuing** at
sign-in stays in Task 8; `issue_access_token` exists now because tests need real tokens.

| File | Purpose |
|---|---|
| `app/core/config.py` | `PFMS_JWT_CURRENT_KID`, `_CURRENT_KEY`, `_PREVIOUS_KEYS`, `_ISSUER`, `_AUDIENCE`, `_LEEWAY_SECONDS` (D6 §2.2): keys ≥ 32 bytes, previous kids different from the current one, development keys refused in production. |
| `app/core/security.py` | `KeyRing`, `issue_access_token`, `verify_access_token` (ADR-0005 rules 4 to 9). |
| `app/core/identity.py` | `UserContext` (frozen) and `normalize_email` (D6 §3.3). |
| `app/core/clock.py` | `UtcTimestamp`: RFC 3339, UTC, `Z`, microseconds (D5 G-6). |
| `app/core/http.py` | `PageParams` and `Page[T]` (D5 §5). |
| `app/core/errors.py` | `AuthenticationFailed` carries `WWW-Authenticate: Bearer` (D5 §2.1). |
| `app/auth/repository.py`, `app/auth/dependencies.py` | `current_user` (A-R) and `current_user_for_write` (A-W): one path, two lock modes (ADR-0024 item 4). Both set `Cache-Control: no-store`. |
| `app/ledger/service.py` | The balance query (ADR-0003) and "does this account have entries" (FR-ACC-06, 07). |
| `app/accounts/` | Schemas, repository, service and router for E-12 to E-18. |
| `compose.yaml`, `.env.example` | Development JWT key (published on purpose, refused in production) and placeholders. |

## How it works

- **Authentication.** The bearer token is verified before any SQL. On write routes the first
  statement is `SELECT … FROM users … FOR KEY SHARE`; on read routes the user is read with no
  lock. A missing, invalid or expired token, or a user who is gone, all give the same 401.
- **Balance.** `opening_balance + Σ(income, transfer_in) − Σ(expense, transfer_out)`, summed
  by PostgreSQL over `numeric` and added with `Decimal`: exact. Each balance is checked against
  ±999,999,999,999,999,999.99; outside it the whole response is 422 `aggregate_out_of_range`
  (DR-04), list included.
- **Partial update.** `model_dump(exclude_unset=True)`; empty means no `UPDATE` and the current
  row (DR-05); otherwise one Core `UPDATE` with exactly the supplied columns plus
  `updated_at = now()` (DR-01, DR-11), even when the value is unchanged.
- **Currency change (FR-ACC-07).** The account is locked `FOR UPDATE`, then checked for entries.
  The lock makes the check authoritative, because any new entry or transfer needs the account
  `FOR SHARE`. The foreign keys remain the backstop and map to the same 409.
- **Delete (ADR-0024 item 7).** Account `FOR UPDATE`, in-use check, `DELETE`; the `NO ACTION`
  foreign keys are the backstop (mapped to `account_in_use`).
- **Archive and unarchive.** One conditional `UPDATE … WHERE archived_at IS [NOT] NULL`: an
  account already in the requested state is not written, so `archived_at` is kept.
- **Errors never leave partial writes.** Responses are built inside the transaction, so a
  422 from the balance check rolls the change back.

## Interview notes

- *Why verify the token before touching the database?* A bad token then costs no SQL, and on
  write routes the user lock is still the first statement of the transaction, as ADR-0024
  requires.
- *Why one `current_user` with a flag instead of two functions?* Two code paths could drift:
  one might forget a check. ADR-0024 says "one path, two lock modes".
- *Why `FOR KEY SHARE` and not `FOR SHARE`?* It does not conflict with other ordinary writes
  or with sign-in, but it does conflict with user deletion and password change (`FOR UPDATE`),
  which is exactly the serialisation needed.
- *Why not store the balance?* A stored balance can diverge from the entries; a computed one
  cannot (ADR-0003). Index I-18 makes it an index-only scan.
- *Why does the in-use check need a lock?* Without it, a transaction could be created between
  the check and the delete. With the account `FOR UPDATE`, every writer that needs the
  account waits.
- *Why translate the account foreign keys in the service instead of registering them?* The
  same key means "in use" on delete and "currency locked" on update; only the use case knows.

## Tests added

| File | Covers |
|---|---|
| `tests/api/accounts/test_accounts.py` | E-12 to E-18: creation defaults, trimming, case-sensitive unique names, T-MON-1, 2, 5 for the opening balance, `unsupported_currency`, unknown and null fields, pagination and the `archived` filter, 404 for another user's account on every route, FR-ACC-04 balance with entries and transfers, T-AGG-1, T-AGG-2 (a million entries inserted directly, as D8 allows), T-UPD-1 cases (a) to (c), archive idempotency, delete and currency rules with both foreign-key backstops, T-LOCK-8 for the account routes, the delete lock order, 401 cases with `WWW-Authenticate` and `no-store`, and no partial write behind a 422. |
| `tests/unit/core/test_security.py` | T-SEC-1: 17 failure cases (wrong algorithm, `none`, missing, unknown or non-string `kid`, bad signature, wrong `iss`, `aud`, `typ`, expired beyond leeway, missing claims, bad `sub`, garbage); previous keys; leeway. |
| `tests/unit/core/test_identity.py` | T-SEC-2 table; `UserContext` immutability. |
| `tests/unit/core/test_config.py` | T-CFG-1 for the JWT settings, including the development key in production. |
| `tests/unit/core/test_clock.py` | `UtcTimestamp` format. |

Results on PostgreSQL 16.16: all tests pass, 0 skipped; coverage 99%. Ruff and strict mypy
are clean. `docker compose up` gives `/health/ready` 200, and a call to
`/api/v1/accounts` without a token returns 401 with `WWW-Authenticate: Bearer`.

## Self-audit findings

| # | Severity | Finding | Fix |
|---|---|---|---|
| F-1 | High | A 422 `aggregate_out_of_range` on rename or archive was raised after the commit, so the change was saved behind an error response. | Responses are built inside the transaction; regression test `test_an_out_of_range_balance_leaves_a_rename_unwritten`. |
| F-2 | Medium | `PageParams` with `extra="forbid"` made FastAPI refuse every other query parameter of the route (`archived`). | Unknown parameters are already refused app-wide; the model no longer forbids extras. |
| F-3 | Medium (tests) | The rollback test session kept a savepoint open between requests, so an error in one request rolled back rows a test had inserted before it. | The test override now rolls back at request end, as `get_session` does in production. |
| F-4 | Low | Both foreign-key backstops were unreachable in tests. | Tests insert a transfer header without legs (never created by the services) to reach them. |
| F-5 | Interpretation | FR-ACC-07 says the currency cannot be **changed**; sending the stored currency again is accepted (written as a same-value PATCH). | Recorded here; covered by a test. |

Security review: tokens never logged; one 401 body for every failure; development JWT keys
refused in production; keys are `SecretStr`; every query is scoped by `user_id`; another
user's account is indistinguishable from a missing one.

## Known limitations

- The T-ACC-DEL-1 race (deletion against a concurrent transaction create) needs the
  transactions endpoints; it is in the Task 16 concurrency suite.
- Sign-in, refresh and sign-out (issuing tokens to real users) are Task 8.
