# ADR-0025: Credential work outside transactions

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Complements | ADR-0020 (the list of requests with more than one transaction, rules 9 and 10), ADR-0005 (rules 24 and 25) |
| Records | — (no D3 storage decision) |
| Source AD | D4 scope v0.7 (approved 2026-12-13): MD-1, C-1 (reset-completion steps), L-1. D4 v0.2 (approved 2026-12-13): OD-9 items N-1 and N-2; SD-03, SD-04, SD-09, SD-11, SD-12a. D4 follow-up governance report v0.4 (approved): NA-2, X-8, X-9. |

## Context

Argon2id is deliberately slow (SEC-AUTH-01). ADR-0005 rule 25 and ADR-0020 rule 9 already keep it out of transactions for sign-in: read, end the read transaction, verify with nothing held, then a second transaction that re-checks the hash under `FOR SHARE`.

Three other flows also verify or hash passwords: password change (FR-AUTH-07), password-reset completion (FR-AUTH-09) and user deletion with password confirmation (FR-AUTH-08). D2 §7.4 describes password change and reset as one transaction, and ADR-0005 rule 24 describes the locked transaction without saying where hashing happens. Running Argon2id inside that transaction would hold the user row `FOR UPDATE` and a pool connection for the whole hash.

The owner approved MD-1 (scope v0.7): the same read, credential-work, locked-write pattern for these three flows. ADR-0020 allows a request to have more than one transaction "only where an accepted ADR requires them" (X-9), so the pattern needs an ADR. The owner also approved two related decisions (OD-9): registration hashes before its first SQL statement (N-1), and a sign-in whose hash changed is not counted as a failed attempt (N-2).

## Decision

**1. General rule (N-1)**

No Argon2id verification or hashing runs while a database transaction is open. The credential work of a flow (NFKC normalisation, the password policy PWD-01 to PWD-07, Argon2id verification and Argon2id hashing) runs with **no transaction, connection or row lock held**.

**2. The credential pattern (MD-1)**

Password change, password-reset completion and user deletion run in this order:

1. **Read.** A transaction autobegins at the first statement. The service loads what it needs and copies it into local variables.
2. **End the transaction.** The service calls the `core.db` "end read transaction" operation, then asserts that no transaction is active, as in ADR-0020 rule 9 (c) and (d).
3. **Credential work**, with nothing held (item 1).
4. **Locked write.** A new transaction takes the locks of ADR-0024.
5. **Revalidation** under those locks (item 3). If it fails, roll back and fail.
6. **Commit** through the helper (ADR-0020 rule 4).

**3. Per flow**

| Flow | Copied in step 1 | Step 3 | Step 5: revalidated under the user `FOR UPDATE` lock | Step 4 to 6 writes |
|---|---|---|---|---|
| Password change (FR-AUTH-07) | User ID, normalised email, stored password hash | Verify the current password; check the new one against the policy (PWD-06 uses the copied email); hash it | The user exists; the **stored hash equals the copied hash** | Update the hash; delete any reset-token row; revoke all families |
| Password-reset completion (FR-AUTH-09 (c)) | The unlocked token lookup by hash (token ID, user ID, `expires_at`); the user's normalised email; the counter set and subjects (ADR-0023 item 12 (a), (b)). The read-only rate-limit check also runs here; a 429 ends the request and writes nothing. | Check the new password against the policy (PWD-06 uses the copied email); hash it | The user exists; then the reset-token row, locked `FOR UPDATE` by its ID and hash, **exists, belongs to the same user and is unexpired** (`expires_at` later than the request's single `now`, ADR-0005 rule 14) | Update the hash; revoke all families; delete the reset-token row |
| User deletion (FR-AUTH-08) | User ID, normalised email, stored password hash | Verify the confirmation password | The user exists; the **stored hash equals the copied hash** | Delete the email-keyed rate-limit counters for every key version (ADR-0023 item 10); delete the user, whose rows cascade (ADR-0017) |

The lock order inside step 4 is ADR-0024 item 1: the user row first (`FOR UPDATE`), then the reset-token row where the flow needs it, then the families or the cascade.

**4. Failures**

- **Password change and user deletion.** A failure before step 4 (wrong password, policy failure) writes nothing. A failed revalidation in step 5 (user gone, or the stored hash changed) rolls back and writes nothing. Error codes are defined in D5.
- **Password-reset completion.** After the rate-limit check has passed, every failure of the completion is persisted through ADR-0021 S2, which increments exactly the saved counter set (ADR-0023 items 12 and 14). That covers:
  - the token hash matching no row, or a row whose `expires_at` is not later than `now`, detected after step 2 and before any hashing (D4 SD-11);
  - a policy failure in step 3;
  - the user gone at the user lock in step 4;
  - a failed revalidation of the reset-token row in step 5 (replaced, removed, expired or completed concurrently).

  A request refused with 429 at the check and a successful completion increment nothing (ADR-0023 item 12).
- A reset-completion request rejected by schema validation (422) never reaches the check and is not counted. The schema checks only shape; the password policy runs in the service, so a policy failure is counted (OD-9, N-6).

**5. Registration (N-1)**

Registration validates the input, resolves the currency (ADR-0029), checks the password policy and hashes the password **before its first SQL statement**. It then runs one transaction containing the `INSERT`. There is no separate email-uniqueness pre-check: a duplicate email is detected by the unique index and mapped to 409 (D3 §11.1). Registration has one transaction, so it needs no addition to ADR-0020's list.

**6. Sign-in whose hash changed (N-2; complements ADR-0005 rule 25)**

When the sign-in success transaction (ADR-0005 rule 25, ADR-0020 rule 9 (f)) finds that the stored hash differs from the verified one, or that the user row is gone, it rolls back and returns the same generic 401. This is **not** counted as a failed attempt: ADR-0021 S1 is not applied. The password was correct when it was verified.

**7. Complement to ADR-0020**

Password change, password-reset completion and user deletion are added to the requests that ADR-0020 allows to have more than one transaction. They use the rule 9 mechanism: values copied before the rollback, the "end read transaction" operation, the guard, and a second transaction autobegun by its first statement. ADR-0020 is not otherwise changed.

**8. Complement to ADR-0005 rule 24**

Rule 24's guarantee is unchanged: the hash update and the revocation of every family happen in **one** transaction under the user `FOR UPDATE` lock, and commit together. What this ADR adds is that the hashing happens before that transaction, and that the transaction first revalidates what step 1 copied.

**9. Values copied across the gap**

The normalised email cannot change in v1.0, so the copied value stays valid for PWD-06 and for the rate-limit subjects. Every other copied value that the locked write depends on is revalidated in step 5.

**10. Tests (inputs to D8; scope v0.7 §2.3)**

- A password change whose stored hash changed between the read and the locked write fails its re-check; the same for user deletion.
- A reset completion whose token was replaced or removed between the lookup and the lock fails its revalidation and increments the fixed counter set.
- An assertion fails if a transaction is active during Argon2id.
- T-LOCK-6: reset completion racing a password change, and racing a user deletion, with no deadlock.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| One transaction with hashing inside it (D2 §7.4 as written) | Holds the user row `FOR UPDATE` and a pool connection for the whole Argon2id run, so concurrent sign-ins and writes of that user wait, and the pool drains under load. |
| Hash outside but without revalidation | A password change or reset committed between the read and the locked write would be silently overwritten. |
| An email-uniqueness pre-check before registering | One more statement, and still racy; the unique index decides anyway (N-1). |
| Count a changed hash at sign-in as a failed attempt (S1) | Penalises a user who changed their password on another device; it is not a failed guess (N-2). |
| Rate-limit wrong current or confirmation passwords | Not required by SEC-AUTH-04; deferred beyond v1.0 and recorded as limitation L-1. |

## Consequences

- No Argon2id run holds a row lock, a transaction or a connection.
- Each of the three flows uses two transactions and copies values across the gap. Revalidation makes a concurrent change visible as an error instead of a lost update.
- Wrong current passwords (password change) and wrong confirmation passwords (user deletion) are not rate-limited in v1.0 (limitation L-1, carried into D6).
- **Follow-up wording, no decision reversed:** D2 v0.7 §7.1 and §7.4 (R-D2-08, R-D2-09); D3 v0.8 §7.4 and §11.4 (R-D3-01, R-D3-07); D1 §5.1 (R-D1, deferrable). Once accepted, this ADR is binding until D2 v0.7 and D3 v0.8 incorporate these changes; D2 and D3 are not modified now (owner decision Q-4).

## Related Requirements

FR-AUTH-01, FR-AUTH-02, FR-AUTH-03, FR-AUTH-07, FR-AUTH-08, FR-AUTH-09, SEC-AUTH-01, SEC-AUTH-03, SEC-AUTH-04, SEC-AUTH-06, PWD-01 to PWD-07; ADR-0005, ADR-0017, ADR-0020, ADR-0021, ADR-0023, ADR-0024, ADR-0029.
