# ADR-0023: HMAC rate-limit keys, scopes and subjects

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Supersedes | ADR-0022 |
| Complements | ADR-0021 (S2) |
| Source AD | D2 owner review, gap B (through ADR-0022); D3 DQ-09 (owner decisions of 2026-12-13, D3 v0.5 to v0.7); D4 follow-up governance report v0.4: NA-4, G-5, X-3, X-4, X-11 |

## Context

ADR-0022 made rate-limit counters (ADR-0007) privacy-preserving. Counters are keyed by an HMAC of the normalised email, with versioned keys, a rotation that keeps counts continuous, bounded retention and explicit deletion on account deletion.

ADR-0022 left one question open. Item 12 says the reset-completion request "carries a reset token, not an email", and D2 open question Q-03 asks what identifies the requester. The owner decided this in D3 **DQ-09**, approved across D3 v0.5, v0.6 and v0.7:
- **Combined counters.** Reset completion uses an account-based counter and an IP-based counter.
- **Account-based counter.** Scope `reset_complete`, with the subject being the HMAC of the account's normalised email.
- **IP-based counter.** A new scope `reset_complete_ip`, with the subject being the HMAC of the client IP address under the same keys and rotation.
- **Applicability.** It depends only on whether the submitted token hash matches a reset-token row.
- **Check and increment rules.** The consistency rules (a) to (e) of D3 §4.5 apply. A request refused with 429 writes nothing, and a successful completion increments nothing.

Two parts of ADR-0022 become incorrect as a result:
- **Item 2** allows exactly three scopes and defines every subject as an HMAC of a normalised email.
- **Item 12** records a question that is now decided.

D3 F-06 and governance report v0.4 (X-3) therefore require a successor. Under ADR-0000 and owner decision G-1, a decision that becomes incorrect is replaced by a new ADR that supersedes the old one, and the old ADR's content is never edited.

ADR-0021 lists S2 as "Failed password-reset-completion counter increment" and says that adding to its allowlist requires a new ADR. DQ-09 increments up to two counters on one failure. The owner decided under G-5 that S2 covers the whole applicable counter set, so ADR-0021 stays valid. This ADR records that reading.

This ADR restates every still-valid decision of ADR-0022 (items 1 to 11), so that the rate-limit key design is complete in one place. It changes only what DQ-09 requires.

## Decision

**1. One canonical email normalisation (ADR-0022 item 1, plus one cross-reference)**

- `core.identity.normalize_email` is the **only** normalisation function. It is used for:
  - registration and the uniqueness check;
  - sign-in lookup;
  - reset-request lookup;
  - rate-limit keys.
- Rule: trim leading and trailing whitespace, then apply Unicode-aware lower-casing. There are no provider-specific rewrites (dots and `+tags` are kept).
- Rate-limit keys use it for the three email-keyed scopes (item 2).
- The exact function and its test cases are fixed in D6. Identity lookup and rate limiting can never disagree, because they call the same function.

**2. Scopes and counter keys (replaces ADR-0022 item 2)**

Rate-limit counters use exactly four scopes:

| Scope | Limits | Subject input | Email-keyed |
|---|---|---|---|
| `sign_in` | Failed sign-in attempts per email | `normalize_email(email)` | Yes |
| `reset_request` | Password-reset requests per email | `normalize_email(email)` | Yes |
| `reset_complete` | Failed reset completions per account | `normalize_email(...)` of the account identified by the submitted token's row (item 12) | Yes |
| `reset_complete_ip` | Failed reset completions per client address | The client IP address (item 13) | No |

- **Subject:** `subject = HMAC-SHA256(K_v, "pfms-rate-limit|" + scope + "|" + subject_input)`, where `v` is the key version.
- **Domain separation** comes from the fixed prefix `pfms-rate-limit|`, and **scope separation** from the scope name. The same input under two scopes therefore never gives the same subject.
- Every scope, including `reset_complete_ip`, uses the same configured keys, versions and rotation (items 3 and 7).
- Conceptually, a counter record holds: scope, key version, subject, window start and count. It is unique per (scope, key version, subject, window start). Tables are designed in D3.
- The table is defined in D3 §4.5. It stores only the 32-byte HMAC output, never a raw email or a raw IP address.

**3. Keys (unchanged from ADR-0022 item 3)**

- HMAC keys are separate from the JWT signing keys. They are versioned and come from environment variables or a secret manager (SEC-DATA-02). Each is at least 32 bytes, validated at startup, and never logged.
- Configuration holds one **current** key and optionally one **previous** key.

**4. Windows (unchanged from ADR-0022 item 4)**

- Fixed windows per scope (ADR-0007). The window start is the current time from the injected clock, rounded down to the window length (for example 15 minutes for sign-in, 1 hour for reset requests).
- Limit values and window lengths are configuration (ADR-0007). This ADR sets no value for `reset_complete` or `reset_complete_ip`. Their values must avoid blocking legitimate users who share one address (DQ-09; D3 F-08, assigned to D6/D7).

**5. Incrementing (unchanged from ADR-0022 item 5)**

- A single atomic upsert: insert the row for (scope, **current** key version, subject, window start) with count 1, or, on conflict, add 1 and return the new count.
- PostgreSQL serialises concurrent upserts on the same row through the unique index and the row lock, so no increment is ever lost.
- Increments always use the current key only.

**6. Checking (ADR-0022 item 6; one wording change for multi-scope attempts)**

- The check sums the counts for the current window across every configured key version: the current subject, plus the previous subject while a previous key exists.
- Each attempt increments exactly one row per applicable scope, so the sum never double counts.
- Rows written under the previous key are never incremented again after rotation, so their contribution is frozen and exact.

**7. Continuity across planned rotation (from ADR-0022 item 7, applied to all four scopes)**

- (a) Add the new key as current and move the old key to previous. Deploy.
- (b) Old counters keep counting through the aggregation in item 6. New attempts land under the new key. No counter resets. This holds for all four scopes.
- (c) After one full overlap period (step d) has passed since step (a) was deployed, no live window can contain old-key rows. Remove the previous key and deploy.
- (d) **The overlap period.** This is the longest window length plus the retention grace, taken over all four scopes. The SRS gives example windows only for sign-in (15 minutes) and reset requests (1 hour). The reset-completion window lengths are configuration, so the overlap period depends on their configured values.

**Spacing between planned rotations (unchanged)**

- **A second planned rotation is prohibited while a previous key is configured.** Counters written under the previous key may still be live during that time. Rotating again would push that key out of the configuration, and its counts would silently stop being included.
- **Configuration enforces this.** Startup validation accepts at most one previous key. A planned rotation needs an empty previous-key slot, which only step (c) creates.
- **When the next planned rotation becomes safe.** Once the previous key has been removed in step (c), which may happen no earlier than one full overlap period after the rotation was deployed. From that moment, every live counter is under the current key, and steps (a) to (c) can start again.
- The D7 operator procedure records the rotation deployment time and the earliest permitted removal time.

**Emergency rotation (key leaked; unchanged)**

- Replace the key and drop the old one at once, even if a previous key is still configured.
- Counts for the current windows restart in every scope. This is an accepted, bounded effect: at most one extra window of attempts per subject.
- After an emergency rotation, the next planned rotation follows the spacing rule above.

**8. Concurrency between check and increment (ADR-0022 item 8; "email" generalised to "subject")**

- The check runs before the attempt, and the increment after a failure (ADR-0021, S1 and S2). Concurrent attempts with the same subject can therefore pass the check before their increments land.
- The overshoot is bounded by the number of requests for that subject in flight at the same moment, and counts are never lost.
- This is accepted for v1.0; the SRS gives the limits as examples. Reserving an attempt before verification was considered and rejected as more complex (see Alternatives).

**9. Retention and cleanup (based on ADR-0022 item 9; index reference aligned with D3)**

- A row is expired once its window has ended plus a short configured grace. Expired rows are never counted.
- Every counter write also deletes a bounded batch of expired rows (an index on window_end makes this cheap), so no scheduler is needed (ADR-0007).
- Maximum retention is about the longest window plus the grace.

**10. Account deletion (ADR-0022 item 10, plus the list of email-keyed scopes)**

- In the same transaction that deletes the user (ADR-0017), the service:
  - computes the subject for each email-keyed scope under every configured key version;
  - deletes the matching rows.
- The email-keyed scopes are `sign_in`, `reset_request` and `reset_complete` (item 2).
- `reset_complete_ip` counters are not linked to any user and are not deleted on account deletion. They expire through item 9 (D3 §4.5).

**11. Unknown email addresses (unchanged from ADR-0022 item 11)**

- Counters for unknown emails are created by exactly the same code path, with the same key, retention and responses.
- No user lookup influences the key.
- A 429 therefore reveals nothing about whether an account exists (SEC-AUTH-05). The rows hold only HMAC values and expire on schedule.

**12. Reset-completion subjects and applicability (replaces ADR-0022 item 12; D3 DQ-09)**

The open question of ADR-0022 item 12 and D2 Q-03 is closed. Which counters apply depends only on whether the **hash of the submitted reset token** matches a row of the reset-token table:

| Hash of the submitted token | `reset_complete` (account-based) | `reset_complete_ip` (IP-based) |
|---|---|---|
| Matches a row, which identifies an account, **even if the token is expired or otherwise unusable** | Applies. The subject is the HMAC of the normalised email of the account that row belongs to. | Applies |
| Matches no row, so no account can be identified | Does not apply | Applies |

The check and increment follow DQ-09 rules (a) to (e) (D3 §4.5):

- **(a) One lookup fixes the set.** The token hash is looked up once. That lookup decides the **applicable set**: either {`reset_complete_ip`} or {`reset_complete`, `reset_complete_ip`}.
  - Where the lookup runs is decided by D4 C-1 and MD-1: in the read transaction, without a lock, before credential work.
  - D3 §4.5 rule (a) still describes it as the start of the completion transaction; D3 v0.8 will align that wording (governance report R-D3-03).
- **(b) Subjects saved before rollback.** If an account is identified, its normalised email is read and copied into a local variable together with the client IP. This happens before any rollback that ADR-0021 requires, so both subjects survive it.
- **(c) Check.** The check sums, across key versions (item 6), exactly the counters in the applicable set. The request is refused with **429** if any of them has reached its limit.
- **(d) Increment.** Counters are incremented **only** when an attempt passes the check at (c) and then fails reset-token completion, for example because the token is expired or the new password is refused.
  - The ADR-0021 S2 transaction then increments exactly the counters in the same applicable set, using the saved subjects.
  - The set is not recomputed, so a concurrent change to the token row between (a) and (d) cannot make the increment differ from the check.
- **(e) Success.** A **successful** reset completion increments **neither** counter.
- **429.** A request refused with **HTTP 429** at the check (c) increments **neither** counter. It writes nothing.

Token states and the applicable set (D3 §4.5):
- An expired token whose row still exists identifies its account.
- A token that was already used, replaced by a newer request or removed by a password change has no row. Only the IP-based counter applies to it.

**13. The client IP address**

- The `reset_complete_ip` subject input is the client IP address.
- This ADR does **not** decide how the application obtains a trusted client address behind the TLS proxy, how IPv6 addresses are grouped, or the textual form passed to the HMAC. Those belong to D6 and D7 (D3 F-08; ADR-0012 trusted proxies).
- Whatever they decide must give one deterministic subject input per client address, so that the check and the increment use the same subject.

**14. ADR-0021 S2 (complement; owner decision G-5)**

- ADR-0021 S2, "Failed password-reset-completion counter increment", covers the failed-completion increments of the **entire applicable counter set** of item 12. That means both the account-based and the IP-based counter when both apply, and the IP-based counter alone otherwise.
- The increments run in the single S2 transaction of ADR-0021 item 2. No further ADR-0021 allowlist entry is created, and ADR-0021 stays in force unchanged.
- The ADR-0021 Consequences statement that the S2 subject is open is resolved by item 12.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Plain email | Stores personal data outside the user's cascade (ADR-0022). |
| Unkeyed SHA-256 of the email | Reversible by guessing addresses (ADR-0022). |
| Reusing the JWT signing key | Couples two unrelated secrets and their rotation schedules (ADR-0022). |
| Recomputing all counters under the new key at rotation | Impossible without the original emails (ADR-0022). |
| Reserving an attempt before password verification (exact limit) | Exact under concurrency, but needs a refund on success and adds a write to every sign-in; not needed for the SRS limits (ADR-0022). |
| A scheduled cleanup job | Adds a scheduler that v1.0 does not otherwise need (ADR-0022). |
| Reset completion limited only by an HMAC of the client address | One of the D2 Q-03 candidates. The owner chose combined account-based and IP-based limiting (DQ-09). |
| Adding the email to the reset-completion request | One of the D2 Q-03 candidates. Not chosen: DQ-09 identifies the account from the submitted token hash. |
| Recomputing the applicable set when incrementing | A concurrent change to the token row could make the increment differ from the check (D3 §4.5 rule (d)). |
| Counting a request refused with 429 | Rejected by the owner (DQ-09, D3 v0.7): a 429 writes nothing. |
| Separate keys or a separate rotation for the IP scope | Not needed. DQ-09 places the IP subject under the same keys and rotation. |

## Consequences

- No email address and no IP address is stored in rate-limit data. Only HMAC values are stored.
- Erasure on account deletion is explicit and tested for the three email-keyed scopes (ADR-0017 deletion test). `reset_complete_ip` rows are not linked to any user and expire within the retention period.
- Rotation never resets counters in any scope, except in an emergency rotation, which is documented.
- A small, bounded overshoot under concurrent attempts is accepted.
- The HMAC keys join the secret-rotation procedures in D7.
- **Reset completion** is limited per account whenever the submitted token identifies one, and always per client address. Legitimate users who share an address depend on the limit values chosen in D6/D7 (F-08).
- The D3 `scope` check constraint already lists the four scopes (D3 §4.5, C-23). D3 F-06 is resolved by this ADR. D3 v0.8 updates F-06 and the rule (a) wording (governance report R-D3-03, R-D3-11).
- D2 Q-03 and the matching notes in D2 §7.4 and ADR-0021 Consequences are resolved. D2 v0.7 records this (governance report R-D2-11).
- ADR-0022's status becomes "Superseded by ADR-0023". Its content is unchanged.

## Related Requirements

SEC-AUTH-04, SEC-AUTH-05, SEC-DATA-02, SEC-DATA-07, NFR-PERF-04, FR-AUTH-01, FR-AUTH-03, FR-AUTH-09; ADR-0007, ADR-0011, ADR-0012, ADR-0017, ADR-0021, ADR-0022 (superseded); D3 DQ-09, §4.5, C-23, F-06, F-08.
