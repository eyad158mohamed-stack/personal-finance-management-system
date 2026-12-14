# ADR-0022: Privacy-preserving rate-limit keys with HMAC

| Field | Value |
|---|---|
| Status | Superseded by ADR-0023 |
| Date | 2026-12-13 (rotation spacing clarified after independent review, 2026-12-13) |
| Source AD | D2 owner review, gap B |

## Context

ADR-0007 stores rate-limit counters in PostgreSQL, keyed per email address (SEC-AUTH-04). An email address is personal data. The counters have no foreign key to a user, because they also exist for unknown emails, so the cascade of ADR-0017 would not remove them. A plain SHA-256 of an email can be reversed by guessing common addresses. The owner required a keyed HMAC, a documented key rotation that keeps counters continuous, retention rules and deletion behaviour.

## Decision

**1. One canonical email normalisation**

- `core.identity.normalize_email` is the **only** normalisation function. It is used for:
  - registration and the uniqueness check;
  - sign-in lookup;
  - reset-request lookup;
  - rate-limit keys.
- Rule: trim leading and trailing whitespace, then apply Unicode-aware lower-casing. There are no provider-specific rewrites (dots and `+tags` are kept).
- The exact function and its test cases are fixed in D6. Identity lookup and rate limiting can never disagree, because they call the same function.

**2. Counter key**

- `subject = HMAC-SHA256(K_v, "pfms-rate-limit|" + scope + "|" + normalize_email(email))`.
- `scope` is one of `sign_in`, `reset_request` or `reset_complete`.
- `v` is the key version.
- Conceptually, a counter record holds: scope, key version, subject, window start and count. It is unique per (scope, key version, subject, window start). Tables are designed in D3.

**3. Keys**

- HMAC keys are separate from the JWT signing keys. They are versioned and come from environment variables or a secret manager (SEC-DATA-02). Each is at least 32 bytes, validated at startup, and never logged.
- Configuration holds one **current** key and optionally one **previous** key.

**4. Windows**

- Fixed windows per scope (ADR-0007). The window start is the current time from the injected clock, rounded down to the window length (for example 15 minutes for sign-in, 1 hour for reset requests).

**5. Incrementing (concurrency-safe)**

- A single atomic upsert: insert the row for (scope, **current** key version, subject, window start) with count 1, or, on conflict, add 1 and return the new count.
- PostgreSQL serialises concurrent upserts on the same row through the unique index and the row lock, so no increment is ever lost.
- Increments always use the current key only.

**6. Checking (aggregation)**

- The check sums the counts for the current window across every configured key version: the current subject, plus the previous subject while a previous key exists.
- Each attempt increments exactly one row, so the sum never double counts.
- Rows written under the previous key are never incremented again after rotation, so their contribution is frozen and exact.

**7. Continuity across planned rotation**

- (a) Add the new key as current and move the old key to previous. Deploy.
- (b) Old counters keep counting through the aggregation in item 6. New attempts land under the new key. No counter resets.
- (c) After one full overlap period (step d) has passed since step (a) was deployed, no live window can contain old-key rows. Remove the previous key and deploy.
- (d) **The overlap period.** This is the longest window length plus the retention grace. With the SRS example limits, that is 1 hour plus the grace.

**Spacing between planned rotations**

- **A second planned rotation is prohibited while a previous key is configured.** Counters written under the previous key may still be live during that time. Rotating again would push that key out of the configuration, and its counts would silently stop being included.
- **Configuration enforces this.** Startup validation accepts at most one previous key. A planned rotation needs an empty previous-key slot, which only step (c) creates.
- **When the next planned rotation becomes safe.** Once the previous key has been removed in step (c), which may happen no earlier than one full overlap period after the rotation was deployed. From that moment, every live counter is under the current key, and steps (a) to (c) can start again.
- The D7 operator procedure records the rotation deployment time and the earliest permitted removal time.

**Emergency rotation** (key leaked): replace the key and drop the old one at once, even if a previous key is still configured. Counts for the current windows restart. This is an accepted, bounded effect: at most one extra window of attempts per email. After an emergency rotation, the next planned rotation follows the spacing rule above.

**8. Concurrency between check and increment**

- The check runs before the attempt, and the increment after a failure (ADR-0021, S1 and S2). Concurrent attempts for the same email can therefore pass the check before their increments land.
- The overshoot is bounded by the number of requests for that email in flight at the same moment, and counts are never lost.
- This is accepted for v1.0; the SRS gives the limits as examples. Reserving an attempt before verification was considered and rejected as more complex (see Alternatives).

**9. Retention and cleanup**

- A row is expired once its window has ended plus a short configured grace. Expired rows are never counted.
- Every counter write also deletes a bounded batch of expired rows (an index on window start makes this cheap), so no scheduler is needed (ADR-0007).
- Maximum retention is about the longest window plus the grace.

**10. Account deletion**

- In the same transaction that deletes the user (ADR-0017), the service:
  - computes the subject for each email-keyed scope under every configured key version;
  - deletes the matching rows.

**11. Unknown email addresses**

- Counters for unknown emails are created by exactly the same code path, with the same key, retention and responses.
- No user lookup influences the key.
- A 429 therefore reveals nothing about whether an account exists (SEC-AUTH-05). The rows hold only HMAC values and expire on schedule.

**12. Reset-completion subject**

- The reset-completion request carries a reset token, not an email. Which subject identifies the requester for `reset_complete` is open question Q-03 (D2) and must be decided before D5.
- Whatever subject is chosen uses this same HMAC, rotation and retention mechanism.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Plain email | Stores personal data outside the user's cascade. |
| Unkeyed SHA-256 of the email | Reversible by guessing addresses. |
| Reusing the JWT signing key | Couples two unrelated secrets and their rotation schedules. |
| Recomputing all counters under the new key at rotation | Impossible without the original emails. |
| Reserving an attempt before password verification (exact limit) | Exact under concurrency, but needs a refund on success and adds a write to every sign-in; not needed for the SRS limits. |
| A scheduled cleanup job | Adds a scheduler that v1.0 does not otherwise need. |

## Consequences

- No email address is stored in rate-limit data. Erasure on account deletion is explicit and tested (ADR-0017 deletion test).
- Rotation never resets counters, except in an emergency rotation, which is documented.
- Small, bounded overshoot under concurrent attempts is accepted.
- The HMAC keys join the secret-rotation procedures in D7.

## Related Requirements

SEC-AUTH-04, SEC-AUTH-05, SEC-DATA-02, SEC-DATA-07, NFR-PERF-04, FR-AUTH-01, FR-AUTH-03, FR-AUTH-09; ADR-0007, ADR-0011, ADR-0017, ADR-0021.
