# Task 8: sign-in, refresh, sign-out (token families), password change

| Field | Value |
|---|---|
| Branch | `feat/task-08-sign-in` (from `feat/task-07-registration`) |
| Requirements | FR-AUTH-03, 04, 05, 07, SEC-AUTH-02, 03, 05, AC-02 |
| Design sources | D5 E-03, E-04, E-05, E-10; ADR-0005 rules 2, 3, 10 to 25; ADR-0020 rule 9; ADR-0021 S3 (item 4); ADR-0025 items 1 to 4; D4 SD-04 to SD-09; DR-02 (sign-out takes the refresh token only, accepted) |
| Status | Complete; PR open (owner merges) |

## What was built

| File | Purpose |
|---|---|
| `app/auth/token_service.py` | `sign_in`, `refresh`, `sign_out`, `change_password` |
| `app/auth/repository.py` | User lookup and lock (`FOR SHARE` / `FOR UPDATE`), family and refresh-token rows, revocation, reset-token removal |
| `app/auth/schemas.py` | `SignInRequest`, `RefreshTokenRequest`, `PasswordChangeRequest`, `TokenPair` |
| `app/auth/router.py` | E-03, E-04, E-05 (all `no-store`), E-10 |
| `app/core/db.py` | An allowlisted security-state action may take bound arguments (`functools.partial`), so S3 can carry the family ID |
| `app/main.py` | A dummy Argon2 hash made at startup, verified for unknown emails |

E-10 (password change) was moved here from Task 7, because it revokes every refresh-token family (ADR-0025 item 3), which this task introduces.

## How it works

- **Sign-in (ADR-0020 rule 9).** Read the user by normalised email; copy the ID and hash; end the read transaction; assert none is open; verify with Argon2 (the dummy hash for unknown emails, so both paths cost the same); then a second transaction takes the user `FOR SHARE`, checks that the hash is unchanged, creates the family and its first refresh token, and commits. Every failure is the same 401.
- **Refresh (ADR-0005 rule 15).** One transaction: find by SHA-256 hash, lock the family `FOR UPDATE`, read the token again, then decide in order: revoked → 401; expired → 401; used → **S3**; otherwise mark used and issue the successor.
- **S3 (ADR-0021 item 4).** Roll back, take the family lock again by its saved ID, revoke it if it still exists and is active, commit, then return 401. A test checks through a separate connection that the revocation persists.
- **Sign-out.** Locks the presented token's family and revokes it. An unknown token also gets 204.
- **Password change (ADR-0025).** Read and copy; end the transaction; verify the current password, check the policy on the new one (PWD-06 against the copied email), and hash it with nothing held. Then lock the user `FOR UPDATE`; if the stored hash changed, return 409 `concurrent_modification` and write nothing. Otherwise update the hash, delete any reset token and revoke every family.
- **Tokens.** Refresh tokens are 256 random bits (43 base64url characters), stored only as SHA-256 of the raw bytes (D6 §3.5). Lifetime is 7 days (SEC-AUTH-03); the access token is 15 minutes.

## Interview notes

- *Why lock a family row and not the token rows?* Under READ COMMITTED, an `UPDATE` over token rows does not see a token committed after the statement started. One row that every participant locks removes that gap (ADR-0005 rule 21).
- *Why commit the reuse revocation separately?* The request ends in a 401. If the revocation lived in the same transaction, the error would roll it back and the stolen token family would stay usable.
- *Why verify a dummy hash for unknown emails?* Otherwise the response time would reveal which emails are registered.
- *Why `FOR SHARE` at sign-in but `FOR UPDATE` at password change?* They conflict, so a sign-in with the old password either sees the new hash and fails, or finishes first and has its family revoked by the change.
- *Why hash the refresh token with SHA-256 instead of Argon2?* It is 256 random bits, not a human password, so brute force is impossible and a fast hash is enough. A lookup by hash also needs a deterministic function.

## Tests added

- `tests/api/auth/test_tokens.py` (27 tests): token pair shape and no-store; SEC-AUTH-05 identical 401s (wrong password, unknown, malformed or case-changed); statement order of sign-in; rotation; reuse revoking the family including the successor; other families unaffected; expiry without revocation; unknown tokens; sign-out; password change revoking every session and deleting reset tokens; wrong current password writes nothing; policy errors on `new_password`; revalidation 409; sign-in racing a password change; unreadable stored hash; secrets never logged.
- `tests/commit/auth/test_reuse_revocation.py`: ADR-0021 C6, the S3 revocation visible from a separate connection after the 401.

## Self-audit findings

| # | Severity | Finding | Fix |
|---|---|---|---|
| F-1 | High | A stored hash that argon2 cannot parse raised `InvalidHashError` (not a `VerificationError`), so sign-in returned 500. | Caught alongside mismatches; regression test. |
| F-2 | Note | Failed sign-ins are not yet counted (ADR-0021 S1, `rate_limited`). | Task 9; marked with a `shortcut:` comment in `sign_in`. |
| F-3 | Note | The S3 race cases C1 to C5 need concurrent connections. | Task 16 concurrency suite. |
| F-5 | Medium | Refresh tokens were hashed from their text form; D6 §3.5 hashes the 32 raw bytes. | `core.security.new_opaque_token` / `opaque_token_hash` (also used by Task 9's reset tokens); unit test. |
| F-4 | Note | Access tokens are verified against the real time (PyJWT), not the injected clock. Tests that use a fixed clock start it at the current time. | Accepted: token expiry is a security check against the real time. |
