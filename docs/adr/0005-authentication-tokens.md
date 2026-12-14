# ADR-0005: Authentication tokens: validation, separation, atomic rotation and key management

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 (rotation and reuse-detection logic corrected twice during owner review, 2026-12-13) |
| Source AD | AD-05 (changed by owner) |

## Context

The SRS fixes Argon2id password hashing (SEC-AUTH-01), signed JWT access tokens valid for 15 minutes (SEC-AUTH-02), and refresh tokens valid for 7 days, stored only as a hash, rotated on every use and revocable (SEC-AUTH-03). Sign-out invalidates the refresh token (FR-AUTH-05); a password change or reset invalidates all refresh tokens (FR-AUTH-07, FR-AUTH-09). Secrets must stay out of Git (SEC-DATA-02). The API serves any client type, not only browsers.

## Decision

**Token formats and transport**

1. Access tokens are JWTs signed with **HS256** using a secret key.
2. Refresh tokens are **opaque** random values of 256 bits from a cryptographically secure generator, stored only as a SHA-256 hash.
3. Both tokens are returned in JSON response bodies. The access token is sent in the `Authorization: Bearer` header. Refresh tokens are sent in the JSON body, and only to the refresh and sign-out endpoints.

**Access-token validation**

4. Every access token is verified for:
   - signature, with the algorithm pinned to `HS256`; any other `alg`, including `none`, is rejected;
   - key ID header `kid`: a **missing `kid`, or a `kid` that does not match a configured key, causes rejection**;
   - issuer `iss` equal to the configured issuer;
   - audience `aud` equal to the configured audience;
   - expiry `exp` present and not passed;
   - issued-at `iat` present;
   - token type claim `typ` equal to `access`.
5. Allowed clock skew is a small configured leeway, default 30 seconds.
6. Every validation failure returns the same 401 response.
7. The token carries only `sub` (user UUID), `iss`, `aud`, `iat`, `exp`, `jti`, `typ`, and the `kid` header. It carries no email, role or financial data.

**Separation of access and refresh tokens**

8. Access tokens are accepted only through the `Authorization` header. Refresh tokens are accepted only by the refresh and sign-out endpoints.
9. A refresh token is opaque, so it can never pass JWT verification. The access-token dependency rejects any JWT whose `typ` is not `access`, so a future token type cannot be substituted.

**Token families: the unit of revocation and serialisation**

10. Each sign-in starts a **token family**, a record of its own that belongs to one user and has a one-way **revoked** state. Each refresh token belongs to one family and has an expiry time and a one-way **used** marker. Once set, a marker or state is never cleared.
11. A refresh token is **usable** only if it exists, is unused, `expires_at > now`, **and its family is not revoked**. Revoking the family makes every token in it unusable at once, including any token issued a moment earlier. No token row needs updating, so "revoke every token in the family" is a single-row change.
12. **Invariant:** a family has at most one usable token at any time, because rotation marks the old token used and issues its successor in the same transaction, under the family lock.
13. **Serialisation rule:** every operation that rotates, revokes or classifies a token in a family first takes a row lock on the **family record** (`SELECT ... FOR UPDATE`). All token state changes within a family therefore happen one at a time, in lock order.
14. One time value, `now`, is read from the injected clock once per request and used for every check in that request.

**Refresh: one transaction, decided under the family lock**

15. The refresh endpoint runs one database transaction:
    - (a) Find the token by hash. If there is no row, return 401.
    - (b) Lock its family record (`FOR UPDATE`).
    - (c) Read the token again. The family lock is now held, so no other request can change it.
    - (d) Decide, in this fixed order. The first matching case wins:

    | Order | State found under the lock | Meaning | Action | Response |
    |---|---|---|---|---|
    | 1 | Family revoked | Signed out, password changed or reset, or reuse already detected | None | 401 |
    | 2 | `expires_at <= now` | Expired, whether or not it was used | None | 401 |
    | 3 | Token used | **Genuine reuse** | Mark the family revoked, **commit**, then respond | 401 |
    | 4 | Unused, unexpired, family active | Valid | Mark the token used, issue the successor in the same family, **commit** | 200 with new tokens |

16. Only case 3 counts as evidence of token theft. Unknown, revoked and expired tokens never trigger revocation.
17. Every failure returns the same 401 response, so the response does not reveal which case occurred.
18. In case 3, the revocation commits before the 401 is returned, so the failed request cannot roll it back (see ADR-0008).

**Why this is safe under concurrency**

19. **Two requests with the same valid token.**
    - The first to lock the family rotates the token and commits.
    - The second then gets the lock and re-reads the token, which is now used. That is case 3, so it revokes the family.
    - The family-level revoked state covers the successor the first request just issued, so that successor is unusable too.
20. **Reuse of an old token (request A) racing a rotation of the family's current token (request B).** Both requests need the same family lock, so one of two orders happens:
    - *B first:* B rotates and commits. A then gets the lock, finds its token used, and revokes the family. B's new token is unusable from that moment, because usability checks the family state rather than a list of token rows.
    - *A first:* A revokes the family and commits. B then gets the lock, finds the family revoked (case 1), and returns 401 without issuing anything.
    - In neither order can B leave an active token behind.
21. **Why the family record is needed.** The family-wide revocation used to be an update over token rows. Under `READ COMMITTED`, that statement uses a snapshot taken when it starts, so a token that B commits after that moment is not seen and stays active. A single family row, locked by every participant, closes this gap: there is nothing new to miss, and rotation checks the same row.
22. **Deadlock freedom.** Locks are always taken in this order: user record (only for the password-change and sign-in cases below), then family record. Token rows are read after the family lock, never locked first. There are no lock cycles.

**Revocation**

23. **Sign-out** locks the presented token's family and marks it revoked. A family has at most one usable token (rule 12), so this has the same effect as revoking the presented refresh token. It also invalidates any older tokens from that session.
24. **Password change or reset** runs in one transaction:
    - (a) It takes `SELECT ... FOR UPDATE` on the user row. This lock mode conflicts with `FOR SHARE`.
    - (b) It updates the password hash and marks every family of that user revoked.
    - (c) It commits.
    A rotation in progress either finishes first, and its new token is then revoked with its family, or it waits and finds its family revoked.
25. **Sign-in racing a password change.**
    - Sign-in verifies the password against the hash it read, outside the lock, so no Argon2id hashing happens while a lock is held.
    - It then opens the transaction that creates the new family:
      - (a) Take `SELECT ... FOR SHARE` on the user row.
      - (b) Check that the stored password hash is still the one it verified. If not, roll back and return 401.
      - (c) Create the token family and its first refresh token.
      - (d) Commit.
    - **Both row locks are held until their transaction commits or rolls back.** PostgreSQL never releases row locks earlier.
    - **Why an old-password session cannot survive.** `FOR SHARE` and `FOR UPDATE` conflict on the same row, so the two transactions are strictly ordered:
      - *Password change first:* sign-in's `FOR SHARE` waits until the change commits. Under `READ COMMITTED`, the statement then returns the new hash, the check in (b) fails, and no family is created.
      - *Sign-in first:* the password change's `FOR UPDATE` waits until sign-in commits. Its revocation statement starts after that, with a fresh snapshot that includes the new family, so that family is revoked in the same transaction as the hash change.
      - In both orders, a family created with the old password is either never created or revoked atomically with the password change.
26. **Accepted risk:** an access token stays valid until it expires, at most 15 minutes after sign-out or a password change. There is no access-token deny-list.

**Signing secrets**

27. Signing keys come from environment variables or the platform's secret manager, never from the repository (SEC-DATA-02). Only an `.env.example` with placeholders is committed; `.env` files are git-ignored.
28. The application refuses to start if the current key is missing or shorter than 32 bytes, or, in production, if it equals a known development default.

**Signing-secret rotation procedure**

29. Configuration holds one **current** key, which signs and verifies, and optionally **previous** keys, which only verify. Each key has an ID, written to and selected by the token's `kid`.
30. **Planned rotation** signs no user out:
    - (a) Add the new key as current and move the old key to previous.
    - (b) Deploy.
    - (c) Wait at least the access-token lifetime (15 minutes) plus the leeway.
    - (d) Remove the old key and deploy again.
31. **Emergency rotation** (key leaked):
    - Replace the current key and remove the old one in a single deploy.
    - All access tokens become invalid at once. Clients get new ones with their refresh tokens, which are opaque and not affected.
    - If refresh tokens may also be compromised, revoke all refresh tokens too.
32. The step-by-step operator procedure is written in deliverable D7.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| RS256 (asymmetric keys) | Useful when other services verify tokens; there are none. Can be introduced later through a new ADR. |
| JWT refresh tokens | Still need a server lookup to revoke, so they add nothing over opaque tokens. |
| HttpOnly cookies for tokens | Suit browser-only clients but need CSRF protection; the API serves any client type. |
| Rotation without reuse detection | Simpler, but misses the main signal of a stolen refresh token. |
| Access-token deny-list | Every request would hit the database for token state, removing the benefit of JWTs. |
| Unlocked read-then-write rotation | Two concurrent requests could both pass the check and both rotate. |
| Revoking a family by updating its token rows, without a family record | Under `READ COMMITTED`, a token committed by a concurrent rotation after the revoking statement starts is not seen and stays active (rule 21). |
| Treating every failed rotation as reuse | Expired and revoked tokens would falsely trigger revocation and sign users out with no evidence of theft. |
| PostgreSQL advisory lock keyed by family ID, with no family record | Works, but the lock is invisible in the data model, every code path must remember it, and revocation still has to update token rows. |
| `SERIALIZABLE` isolation for refresh transactions | Also correct, but adds serialisation-failure retries to every refresh, for no benefit over one explicit row lock. |

## Consequences

- Strong, explicit validation closes algorithm-confusion and token-substitution attacks.
- Only genuine reuse revokes a family; expired and revoked tokens fail quietly with the standard 401.
- All token changes within a family are serialised by one row lock, and revocation is one row update that cannot miss a concurrently issued token.
- Refresh requests of the same family queue behind each other. Each holds the lock only for a few short statements; no password hashing happens under it.
- Rotation is race-free. If a client sends the same refresh token twice at the same moment, the user is signed out and must sign in again; clients must serialise refresh calls. This is accepted as the safe outcome.
- Keys can be rotated without signing users out, and a leaked key can be killed in one deploy.
- The conceptual domain model gains a **token family** entity (owned by a user, owning refresh tokens). Tables and columns are designed in Phase 3.
- Concurrency behaviour needs tests with real concurrent connections (see ADR-0013 consequences).
- Up to 15 minutes of access after sign-out remains an accepted risk.

## Related Requirements

FR-AUTH-03, FR-AUTH-04, FR-AUTH-05, FR-AUTH-07, FR-AUTH-09, SEC-AUTH-01, SEC-AUTH-02, SEC-AUTH-03, SEC-AUTH-05, SEC-DATA-02, NFR-PERF-04, NFR-OBS-02, AC-02, AC-13.
