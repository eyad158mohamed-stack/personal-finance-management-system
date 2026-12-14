# Task 9: rate limits, password reset, account deletion

| Field | Value |
|---|---|
| Branch | `feat/task-09-rate-limits-reset` (from `feat/task-08-sign-in`) |
| Requirements | FR-AUTH-08, 09, 11, SEC-AUTH-04, 05, 06, 07, SEC-DATA-07, AC-13 |
| Design sources | D5 E-06, E-07, E-11; ADR-0007, ADR-0011, ADR-0017, ADR-0021 S1 and S2, ADR-0023, ADR-0025, ADR-0028; D4 SD-04, SD-10, SD-11, SD-12; D6 §2.2, §3.5 to §3.7, §9; DR-06, DR-07, DR-32 (accepted) |
| Status | Complete; PR open (owner merges) |

## What was built

| File | Purpose |
|---|---|
| `app/core/rate_limit.py` | `RateLimiter`: HMAC subjects, fixed windows, read-only `check` (429 with `Retry-After`), atomic `increment` plus bounded sweep, `forget` for account deletion; `client_address` (DR-06) |
| `app/core/email.py` | `EmailSender` protocol, `SmtpEmailSender`, `InMemoryEmailSender`, built from Settings |
| `app/core/config.py` | Rate-limit keys, limits and windows; email backend, SMTP, mail-catcher hosts, reset URL; their startup checks |
| `app/core/db.py` | `get_background_sessions`: how a background task opens its own Session |
| `app/auth/reset_service.py` | `request_reset`, `deliver_reset` (background), `complete_reset`, `delete_account` |
| `app/auth/token_service.py` | Sign-in now checks the `sign_in` counter first and persists failures through S1 |
| `app/auth/repository.py` | Reset-token lookup, lock and replace; user delete |
| `app/auth/router.py` | E-06 (202), E-07 (204), E-11 (204) |
| `compose.yaml`, `.env.example` | The development rate-limit key and the new variables |

## How it works

- **Counters (ADR-0023).** A subject is `HMAC-SHA256(key, "pfms-rate-limit|" + scope + "|" + input)`, so a row never holds an email or an address. The check sums the current window over every configured key version (rotation keeps counting); the increment is one `INSERT … ON CONFLICT DO UPDATE` under the current key, then a `ctid`-bounded delete of expired rows. A 429 writes nothing.
- **Sign-in (SD-04).** The `sign_in` check is the first statement. A failed attempt (wrong password or unknown email) is counted in its own committed transaction before the 401 (ADR-0021 S1). Success counts nothing.
- **Reset request (ADR-0028).** One transaction: check, increment (registered or not), look the user up, commit. The router schedules delivery only for a registered user, and the response is the same 202 body for everyone. The background task locks the user `FOR KEY SHARE`, replaces the user's single reset-token row, commits, and only then sends. A send failure logs the user ID and error type only.
- **Reset completion (SD-11).** One unlocked lookup by token hash fixes the counter set: `{reset_complete_ip}` for an unknown token, plus `reset_complete` (the owner's email) when the row exists, even if expired. The check covers exactly that set. Every later failure (unknown, expired, policy, user gone, revalidation) increments that same saved set through S2. Policy check and hashing happen with no transaction open. The locked step takes the user, then the token row `FOR UPDATE`, sets the hash, revokes every family and deletes the token.
- **Deletion (SD-12).** Verify the password with nothing held (not rate-limited, L-1), then lock the user `FOR UPDATE`, re-check the hash (409 if it changed), delete the user's email-keyed counters under every key version, and delete the user; the foreign keys cascade.
- **Client address (DR-06).** Uvicorn's `ProxyHeadersMiddleware` (trusted proxies only) sets `request.client`; IPv4-mapped addresses become IPv4, IPv6 is grouped by /64, anything else is `unknown`.

## Interview notes

- *Why HMAC and not a plain hash of the email?* A plain hash of a guessable value is reversible by trying candidates. The keyed HMAC makes the stored subject useless without the key, and the scope prefix stops one scope's row matching another's.
- *Why count unknown emails?* If only registered emails were limited, a 429 would reveal which emails have accounts.
- *Why commit the failure counter separately?* The request ends in an error, which rolls the request's transaction back. A counter written there would never persist, and the limit would never trigger.
- *Why fix the completion counter set at the first lookup?* A concurrent request could delete or replace the token between the check and the increment. Recomputing would make the increment differ from what was checked.
- *Why send the email after the commit?* A delivered link then always points to a committed token. The opposite order could mail a token that a failed commit never stored.
- *Why put the token in the URL fragment?* Browsers never send the fragment to a server, so proxies and access logs cannot record it.

## Tests added

- `tests/db/core/test_rate_limit.py` (7): HMAC subject and scope separation, fixed windows, check after increments, `Retry-After` from the latest limiting window, rotation summing both key versions, bounded sweep, `forget` sparing IP counters.
- `tests/api/auth/test_tokens.py` (+4): five failures then 429 (even with the right password) and a new window; unknown emails counted alike; success not counted; only the HMAC stored. The sign-in statement-order test now expects the counter check first.
- `tests/api/auth/test_password_reset.py` (19): identical 202 for known and unknown emails; one email with a 43-character token never in the response; DR-32 fragment link; replacement invalidates the old token; per-email limit; delivery failure logged without secrets; delivery to a deleted user does nothing; completion resets the password and revokes sessions; single use; unknown token counts only the IP; expired token counts both; policy failure counts and keeps the token usable; per-account and per-address 429; shape errors count nothing; deletion cascades and keeps only IP counters; wrong password writes nothing and is not counted; deletion needs a token.
- `tests/commit/auth/test_security_state.py` (3): S1 and S2 visible from another connection after the error; the background task's token committed; deletion commits the counter removal.
- `tests/unit/core/test_config.py` (+14), `tests/unit/core/test_security.py` (+5): settings defaults and refusals, opaque tokens, client address forms.

## Self-audit findings

| # | Severity | Finding | Fix |
|---|---|---|---|
| F-1 | Medium | D6 §2.3 refuses known development JWT keys in production, but the rate-limit key had no such check; the published `compose.yaml` and `.env.example` values would have been accepted. | The two placeholders are refused in production; tests. |
| F-2 | Low | The expiry test assumed the `reset_request` row survives 30 minutes, which the sweep may remove when the hour window ends. | The test checks only the completion counters. |
| F-3 | Note | Compose has no Mailpit service, so local runs use the in-memory sender. | Accepted: D6 allows `memory` outside production; SMTP is configuration only. |
| F-4 | Note | T-LOCK-6 (completion racing deletion) and the concurrent-attempt overshoot (ADR-0023 item 8) need concurrent connections. | Task 16 concurrency suite. |
| F-5 | Note | Docker Desktop stopped mid-task on the development machine (a stale secrets-engine socket it cannot replace), so the database suites ran in CI rather than locally for this task. | CI runs every group on PostgreSQL 16; see the PR checks. |
