# ADR-0021: Security state that must survive a failed request

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 (reuse revocation and concurrency tests clarified after independent review, 2026-12-13) |
| Source AD | D2 owner review, gap A (narrow extension alongside ADR-0008, which is unchanged) |

## Context

Under ADR-0008 and ADR-0020, any error rolls back the operation's transaction. A few security updates exist precisely because a request fails, and they would be lost if they rolled back:

- A failed sign-in must still count towards the rate limit (SEC-AUTH-04, ADR-0007).
- A failed password-reset completion must still count towards its rate limit (SEC-AUTH-04).
- Genuine refresh-token reuse must still revoke the token family (ADR-0005).

ADR-0008 lists only the reuse revocation as an exception. A general "side effects may persist on failure" rule would be too broad.

## Decision

1. **Allowlist.** Only these updates may be committed by a request that then returns an error:

   | # | Security state | Error returned |
   |---|---|---|
   | S1 | Failed sign-in counter increment (known and unknown emails alike) | 401, or 429 when over the limit |
   | S2 | Failed password-reset-completion counter increment | The endpoint's normal error, or 429 when over the limit |
   | S3 | Token family revocation on genuine refresh-token reuse (ADR-0005, case 3) | 401 |

   Adding to this list requires a new ADR.

2. **No unrelated change can be committed.** These updates go through one operation in `core.db`: "persist security state, then raise". It runs in this order:
   - (a) Roll back the current transaction, discarding anything pending, including flushed but uncommitted writes and any locks held.
   - (b) Start a fresh transaction containing only the allowlisted update.
   - (c) Commit it.
   - (d) Raise the domain error.

   Because step (a) always discards the rest of the failed operation, unrelated work can never be committed by accident, even if it was flushed earlier.

3. **The updates are idempotent and monotonic, so the re-run in step (b) is safe.**
   - S1 and S2 are atomic counter increments (ADR-0022).
   - S3 follows the exact procedure in item 4.

4. **Refresh-token reuse revocation (S3), step by step.**
   - **(i) Detection.** Inside the refresh transaction, holding the family row lock, the service classifies the token as genuine reuse (ADR-0005 rule 15, case 3). It copies the family ID into a local variable, because rollback expires ORM objects.
   - **(ii) Rollback.** `session.rollback()` discards everything pending and releases the family lock.
   - **(iii) Reacquire the lock.** The fresh transaction autobegins at `SELECT … FOR UPDATE` on the family row, by the saved family ID. If another transaction holds the lock, this statement waits.
   - **(iv) Re-read and verify the family state under the lock.** Each statement in the new transaction takes a fresh `READ COMMITTED` snapshot, so this sees every change committed in the gap:
     - Family row gone (the user was deleted concurrently): nothing to revoke. Roll back and return 401.
     - Family already revoked (by sign-out, a password change or reset, or a concurrent reuse detection): nothing to change. Roll back and return 401.
     - Family active: set its one-way revoked state.
   - **(v) Commit independently.** The transaction contains only that one change, and it commits before the 401 is produced. If the commit fails, the response is a generic 500 (item 6).
   - **(vi) Return 401.**
   - **Why the gap between (ii) and (iii) is safe.** Token states and the family state only move forward (ADR-0005 rule 10), and usability always checks the family state (rule 11). If another request rotated the family's current token during the gap, step (iv) still finds the family active and revokes it, which makes the newly issued token unusable too. A reused token cannot become usable again, so the 401 is always correct. ADR-0005's guarantees are preserved: reuse is detected under the family lock, and the revocation is committed before the 401 is returned.

5. **Commit timing.** The commit always completes before the error response is produced. No response claims a failure that was not recorded.

6. **Error behaviour.**
   - The client receives the normal RFC 9457 error (ADR-0009). The response never says whether security state was recorded.
   - If the security commit itself fails, the request **fails closed** with a generic 500 and the failure is logged. It never returns a 401 that silently lost the counter or the revocation.

7. **Sign-in timing.** The ADR-0005 rule-25 flow is unchanged. S1 happens only in the post-verification transaction (ADR-0020 rule 9, step f), so no transaction is open during hashing.

8. **Tests.** These run in the real-commit test group (not the rollback-isolated group of ADR-0013) and check persistence through a separate database connection:
   - Five failed sign-ins each return 401, the counter rows exist afterwards, and a sixth attempt **with the correct password** returns 429.
   - The same for unknown emails, with identical responses.
   - Failed reset completions increase their counter and reach 429 at the limit.
   - After a token is rotated, replaying it returns 401. Its successor then also returns 401, and the family is revoked in the database.
   - A test that flushes an unrelated change before a security failure proves that the change was not committed.

   **Concurrency expectations for S3.** These use separate connections, and a test connection that holds the family lock to force an interleaving:
   - **C1, two concurrent replays of the same used token.** Both return 401. The family is revoked exactly once: the second request finds it already revoked in step (iv) and changes nothing.
   - **C2, a replay racing a rotation of the family's current token, in both orders.**
     - Rotation first: the rotation succeeds, then the replay revokes the family, and the token the rotation issued is rejected afterwards.
     - Replay first: the rotation finds the family revoked and returns 401 without issuing a token.
     - In both orders, no usable refresh token remains in the family.
   - **C3, a rotation injected into the gap between steps (ii) and (iii).** A test hook commits a rotation after the rollback and before the lock is reacquired. The family is still revoked, and the injected rotation's new token is rejected.
   - **C4, a replay racing sign-out or a password change.** The final state is a revoked family. Every request returns its normal response, and none returns 500.
   - **C5, a replay racing account deletion.** The replay returns 401, step (iv) finds no family, and nothing errors.
   - **C6, persistence.** After a reuse 401, a separate connection sees the family revoked, even when the original refresh transaction had flushed other changes before detection. Those changes are absent.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| General rule: any side effect may persist on failure | Too broad; invites accidental partial commits. |
| Commit the current transaction, then raise | Could commit unrelated changes flushed earlier in the same operation. |
| Record security state through a second, concurrent Session | Two transactions open at once, possible lock waits between them, harder reasoning. |
| Do not persist failures | Rate limits would never trigger and stolen-token reuse would go unanswered. |

## Consequences

- Persistence on failure is limited to three named cases with one mechanism and dedicated tests.
- In the reuse case the family lock is released and taken again. This is safe because revocation is family-level, monotonic and idempotent.
- The subject of the S2 counter (what identifies the requester, since the reset-completion request carries a token rather than an email) is an open question to settle before D5 (D2 open question Q-03).

## Related Requirements

SEC-AUTH-03, SEC-AUTH-04, SEC-AUTH-05, FR-AUTH-03, FR-AUTH-04, FR-AUTH-09, AC-02; ADR-0005, ADR-0007, ADR-0008, ADR-0009, ADR-0013, ADR-0020, ADR-0022.
