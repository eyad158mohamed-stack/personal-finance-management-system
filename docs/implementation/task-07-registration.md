# Task 7: registration and profile, password policy, Argon2id

| Field | Value |
|---|---|
| Branch | `feat/task-07-registration` (from `feat/task-06-accounts`) |
| Requirements | FR-AUTH-01, 02, 06, PWD-01 to PWD-08, SEC-AUTH-01, SEC-AUTHZ-04, AC-01, AC-14, RC-02.1 |
| Design sources | D5 E-01, E-08, E-09, G-9, G-11, G-13; D6 §2.2, §3.2, §3.3; D4 SD-03; ADR-0025 items 1 and 5, ADR-0029 items 1 to 3 and 7, ADR-0034, ADR-0033 r2; DR-18, DR-35, DR-50 |
| Status | Code complete. The bundled breached-password list is waiting for the owner's approval to download it (see "Open item") |

## Scope

| Endpoint | In this task |
|---|---|
| E-01 `POST /api/v1/auth/register` | Yes |
| E-08 `GET /api/v1/users/me`, E-09 `PATCH /api/v1/users/me` | Yes |
| E-10 password change | Task 8: it revokes every refresh-token family (ADR-0025 item 3), which Task 8 builds |
| E-02 currency suggestion | Task 15 (Should item, handoff §G); the resolution function it shares already exists |

## What was built

| File | Purpose |
|---|---|
| `app/auth/password_policy.py` | NFKC normalisation, the four D5 rule codes (all failed rules reported together), and `load_blocklist` with the ADR-0029 item 7 startup checks |
| `app/core/security.py` | `make_password_hasher`: Argon2id with the configured parameters |
| `app/core/config.py` | `PFMS_BLOCKLIST_PATH`, `PFMS_ARGON2_*`; production refuses values below the OWASP minimum (DR-35) |
| `app/auth/schemas.py` | `RegisterRequest`, `ProfileUpdate` (ADR-0034 drops `role` and `status` before validation, any other unknown field is a 422), `UserProfile` |
| `app/auth/service.py`, `repository.py`, `router.py` | E-01, E-08, E-09 |
| `app/core/errors.py` | Domain errors can carry field-level `errors` entries (for `password_policy_violation`) |
| `app/core/http.py` | `reject_null`, moved from accounts so `auth` (rank 1) does not import `accounts` (rank 2) |

## How it works

- **Registration (SD-03, ADR-0025 item 5).** Schema validation; currency resolution (an explicit unsupported currency is 422, never a fallback); NFKC plus the policy; Argon2id hashing; then one transaction with one `INSERT`. No uniqueness pre-check: the unique index maps to 409 `email_already_registered`. A test asserts that the `INSERT` is the only statement, and that a policy failure runs no SQL.
- **Argon2 outside transactions (ADR-0025 item 1).** The service calls `assert_no_transaction` just before hashing.
- **Email.** Syntax checked with `email-validator` (no DNS), stored as `normalize_email` (strip and lower-case, not casefold), at most 254 characters.
- **Profile update.** A-R route: the `UPDATE … RETURNING` is the user lock (ADR-0024 item 2). It writes only the supplied columns plus `updated_at = now()`; an empty body writes nothing.

## Interview notes

- *Why hash before opening the transaction?* Argon2id takes tens of milliseconds and 19 MiB. Holding a pooled connection and an open transaction during that time would let a burst of registrations exhaust the pool.
- *Why NFKC?* Visually identical passwords typed on different keyboards (fullwidth forms, ligatures) must hash identically.
- *Why `casefold` for the blocklist but `lower` for emails?* The blocklist is a fuzzy match where wider folding protects more. An email is an identifier, and ADR-0023 fixes lower-casing so that stored values never change meaning.
- *Why drop `role`/`status` instead of rejecting them?* The SRS acceptance test AC-01 requires the request to succeed. ADR-0034 limits the exception to those two names on those two endpoints, and the names never appear in OpenAPI.
- *Why does the PHC string matter?* It stores the algorithm and parameters with each hash, so the parameters can be raised later without a migration.

## Tests added

- `tests/api/auth/test_registration.py`: every AC-01 bullet (length 14/15/128/129, breached list case-insensitive, equals-email, contains-email, role/status), 409 in any case, NFKC and no trimming, the currency resolution table, unsupported explicit currency, statement order, passwords and hashes never logged, AC-14 OpenAPI check.
- `tests/api/auth/test_profile.py`: get, update, role/status discarded, validation (null, bad zone, unsupported currency, email not changeable), T-UPD-1 cases (a) to (c), 401 cases.
- `tests/unit/auth/test_password_policy.py`: rule table, NFKC before length, never trimmed, blocklist startup failures.
- `tests/unit/core/test_security.py`, `test_config.py`: PHC parameters, DR-35 production floor.

All tests pass (566), 0 skipped; coverage 98%. Ruff and strict mypy are clean.

## Self-audit findings

| # | Severity | Finding | Resolution |
|---|---|---|---|
| F-1 | Medium | `auth` importing a helper from `accounts` would break the module rank rule (ADR-0019). | Helper moved to `core.http`. |
| F-2 | Low | Ruff's hardcoded-password rules (S105, S106) flagged every test password. | Ignored for `tests/**` only; the application code keeps the rule. |
| F-3 | Note | Registration has no rate limit until Task 9, so each request costs one Argon2 hash. | Task 9 (ADR-0023 scopes). |
| F-4 | Note | Two lines are not covered: a profile read or update for a user deleted between the token check and the statement. They return the same 401. | Covered by the Task 16 concurrency suite. |

## Open item

The bundled list `app/auth/data/breached-passwords.txt` (DR-18: SecLists, MIT, filtered to 15 to 128 code points) needs a download from GitHub. I asked the owner for approval on 2026-12-14. Until the file is added, the application refuses to start unless `PFMS_BLOCKLIST_PATH` points to a valid file (ADR-0029 item 7). Tests use their own fixture list, as AC-01 allows.
