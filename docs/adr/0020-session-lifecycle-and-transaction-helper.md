# ADR-0020: Session lifecycle and transaction completion

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 (sign-in rule clarified after independent review, 2026-12-13) |
| Source AD | D2 owner review, issue 1 (complements ADR-0008 without changing it) |

## Context

ADR-0008 decides: one session per request, the service owns the transaction boundary, and repositories never commit. In SQLAlchemy 2.x, a Session starts a transaction automatically at its first SQL statement (autobegin). Calling `session.begin()` while a transaction is active raises an error. The `current_user` dependency (ADR-0016) runs a query before the service is called, so the transaction can already be active when the service starts. This ADR defines precisely how ADR-0008 is realised.

## Decision

**Sessions**

1. `core.db` provides a `get_session` dependency that creates **one Session per request** with `expire_on_commit=False`.
   - A Session borrows a pool connection when it first runs SQL, so this is not necessarily one connection per request.
   - At the end of the request the dependency closes the Session, which rolls back anything not committed. **It never commits.**
2. FastAPI caches dependencies within a request, so `current_user` and the route receive the same Session.
3. The transaction **may begin through autobegin** during `current_user`. Under `READ COMMITTED` each statement takes a fresh snapshot, and a plain SELECT takes no row locks, so this early start makes nothing stale and blocks nothing. The row locks required by ADR-0005 are taken later, by explicit statements.

**Ownership of completion**

4. The service owns **transaction completion** (commit or rollback), not necessarily its start. It does this through one helper in `core.db`:
   - **On entry:** the helper marks the Session as having an active operation. If an operation is already active, it raises a programming error, so accidental nesting fails in tests. It never calls `begin()` and never creates a savepoint.
   - **On normal exit:** the helper commits once. If the commit fails (for example a constraint violation at flush), it rolls back and re-raises. Known constraint violations become domain errors through the ADR-0009 handlers; anything else becomes a generic 500.
   - **On an exception inside the block:** the helper rolls back, clears the mark and re-raises the exception unchanged.
5. Only router-facing use cases open the helper. **Methods that one service exposes to another join the caller's transaction and never commit.**
6. **Repositories only flush.**
7. **Read-only requests** do not use the helper. Their autobegun transaction is rolled back when the Session closes.
8. `expire_on_commit=False` lets routers serialise returned objects after commit without lazy reloads that would start a new transaction.

**Requests with more than one transaction.** These are allowed only where an accepted ADR requires them:

9. **Sign-in (ADR-0005, rule 25).** The service runs these steps in order:
   - **(a) Read transaction.** The first statement (the rate-limit check, ADR-0022) autobegins the transaction. The service then loads the user by normalised email.
   - **(b) Copy into local variables** the values needed later: user ID, stored password hash, whether the user exists. `rollback()` expires ORM objects, and touching an expired attribute would lazily reload it and silently start a new transaction, so these values must be copied first.
   - **(c) End the read transaction explicitly** with `session.rollback()`, through a `core.db` operation named for this purpose ("end read transaction"). It wrote nothing, so there is nothing to commit. The Session returns its connection to the pool.
   - **(d) Guard.** Immediately before verification, the operation asserts that the Session has no active transaction (`session.in_transaction()` is false). If one is active, it raises a programming error, so a regression fails in tests instead of silently holding a transaction during hashing.
   - **(e) Verify the password outside any transaction.** Argon2id verification uses only the local hash value (or a dummy hash for unknown emails). No SQL runs during this step, so no transaction or connection is held.
   - **(f) Second transaction, autobegun by its first statement.** On success, it takes `FOR SHARE` on the user row, checks that the stored hash still equals the local value from step (b), creates the token family and its first refresh token, and commits through the helper. A changed hash means rollback and 401. On failure, it records the failed attempt through ADR-0021.
   - ADR-0005's guarantee is unchanged. The race with a password change is decided in step (f), under `FOR SHARE`, by comparing against the hash that was actually verified.
10. **Security state that must survive an error response:** only through ADR-0021.

**Background tasks**

11. Background tasks never use the request Session. They open their own Session and transaction from `core.db`. Correctness must not depend on when FastAPI tears down request dependencies.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Service calls `session.begin()` | Fails when `current_user` has already autobegun a transaction. |
| Separate Session for `current_user` | Two sessions per request, a detached User object, and more pool pressure, for no benefit. |
| Savepoints (`begin_nested`) for service operations | Hides nesting bugs and adds complexity; ADR-0008 wants one transaction per operation. |
| Session with autobegin disabled | Every read, including `current_user`, would need explicit transaction code. |
| Commit in the request-teardown dependency | Makes the boundary invisible and contradicts ADR-0008. |

## Consequences

- No nested-transaction errors, and the service still decides when work is committed.
- A missing helper on a write use case means the write is silently rolled back at teardown. Integration tests that check persisted results catch this.
- The nesting guard turns misuse into an immediate test failure.

## Related Requirements

NFR-REL-01, FR-ACC-08, FR-TRF-02, FR-TRF-05, FR-CAT-05; ADR-0002, ADR-0005, ADR-0008, ADR-0009, ADR-0011, ADR-0016, ADR-0021.
