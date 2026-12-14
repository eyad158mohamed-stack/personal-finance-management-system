# ADR-0031: Authentication and rate-limit storage

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Complements | ADR-0005, ADR-0023 |
| Records | DP-07, DP-08 (as revised by C-1), DP-11, DP-12; DQ-04, DQ-06, DQ-07 |
| Source AD | D3 v0.7 §13 (DP-07, DP-08, DP-11, DP-12, approved by the owner on 2026-12-13) and §14.1 (DQ-04, DQ-06, DQ-07, decided on 2026-12-13); §4.1 to §4.5 and §10. D4 scope v0.7 (approved 2026-12-13): C-1 (reset-completion steps), MD-1. D4 follow-up governance report v0.4 (approved): §9 numbering and grouping (G-2), §9.2 rule 4, R-D3-01, R-D3-02. |

## Context

ADR-0005 defines token families, refresh-token rotation and password-reset revocation. ADR-0023 defines the rate-limit keys, scopes and subjects. Neither defines tables. D3 made the storage decisions for them (DP-07, DP-08, DP-11, DP-12), and the owner decided three related questions (DQ-04, DQ-06, DQ-07). The governance report v0.4 groups them in this ADR.

DP-08 as approved says the completion reads the reset-token row `FOR UPDATE`. The owner later approved C-1 (scope v0.7): the completion finds the row by hash without a lock, in the read transaction of MD-1, and locks it only after the user row. Under the approved numbering rule, a revised DP is recorded in its revised form with the approving decision cited (§9.2 rule 4), so this ADR records DP-08 as revised by C-1.

## Decision

### Storage decisions

| ID | Decision as recorded | D3 section | Text status |
|---|---|---|---|
| DP-07 | Partial unique index: one unused refresh token per family. | §4.3 (I-05, C-04) | Unchanged |
| DP-08 | `password_reset_tokens`: at most one row per user; replace on issue; on completion find the row by hash **without a lock**, then lock it `FOR UPDATE` **after the user row**, revalidate it, and delete it in the password-change transaction; delete on profile password change. | §4.4, §11.4 | Approved DP-08 ("on completion read the row `FOR UPDATE` and delete it in the password-change transaction") **revised** by C-1. The wording is the governance report's R-D3-02 text. |
| DP-11 | Store only the normalised email. | §4.1 (C-01) | Unchanged |
| DP-12 | `rate_limit_counters` with a natural composite primary key and a stored `window_end`. | §4.5 (I-07, I-08) | Unchanged |

### Owner decisions

| ID | Decision (D3 §14.1, verbatim) | D3 section | Text status |
|---|---|---|---|
| DQ-04 | "Accept email addresses in any capitalization, normalize them internally to **lowercase**, and **store only the normalized email**. Original capitalization does not need to be preserved." | §4.1, DP-11 | Unchanged |
| DQ-06 | "**Lazy cleanup.** No scheduled cleanup job in v1.0. Expired tokens may be deleted or replaced when a new reset request is made. Outstanding reset tokens must also be cleaned up when the user changes their password. Expired tokens must never be usable, even if their records remain temporarily." | §4.4, DP-08 | Unchanged |
| DQ-07 | "**Retain** used refresh-token records and revoked token-family records in v1.0 rather than deleting them immediately. This preserves evidence for security investigations and troubleshooting. A formal retention/cleanup policy can be introduced later based on measured storage requirements." | §10 | Unchanged |

### What the decisions mean for the system

1. **One usable refresh token per family (DP-07).** A partial unique index on `refresh_tokens (family_id) WHERE used_at IS NULL` proves ADR-0005 rule 12 in the database. Rotation marks the old token used and then inserts its successor in the same transaction, so each statement satisfies the index.
2. **Reset-token lifecycle (DP-08, DQ-06).**
   - At most one row per user (unique `user_id`). Issuing a token replaces the user's row (ADR-0028).
   - **Completion** (ADR-0025): the read transaction finds the row by `token_hash` without a lock. The locked transaction takes the user `FOR UPDATE`, then the reset-token row `FOR UPDATE` by its ID and hash, and revalidates it: it still exists, belongs to the same user and `expires_at` is later than the request's single `now`. It then deletes the row with the password change. Two concurrent completions with the same token still serialise on the user and token rows: the first deletes the row, and the second fails its revalidation.
   - A password change through the profile also deletes the row (ADR-0025).
   - **Lazy cleanup:** no scheduled job. An expired row may remain until the user's next reset request, a password change or the user's deletion, but an expired token is **never usable**.
   - The rows hold only the SHA-256 hash of the token (SEC-AUTH-06, SEC-AUTH-07).
3. **Normalised email only (DP-11, DQ-04).** `users.email` holds only the normalised form produced by `core.identity.normalize_email`, the same function that builds the rate-limit subjects (ADR-0023 item 1). The original capitalisation is not shown back.
4. **Counter table (DP-12).** The primary key is `(scope, key_version, subject, window_start)`. It is the conflict target of the atomic upsert (ADR-0023 item 5). `window_end` is stored, so the bounded sweep removes expired rows with one indexed range condition on `window_end` (index I-08; ADR-0023 item 9), whatever each scope's window length is. The table has no foreign key to users and no email column (ADR-0023 item 10).
5. **Retention (DQ-07).** Used refresh-token rows and revoked family rows are kept in v1.0. They are removed when the user is deleted (cascade, SEC-DATA-07). Storage grows with each refresh; a formal retention policy may follow measured storage needs.

## Alternatives Considered

| Decision | Alternative (rejected) | Why not chosen |
|---|---|---|
| DP-07 | Rely on ADR-0005 locking only | The database also proves ADR-0005 rule 12 (D3 §13). |
| DP-08 | A row per issued token, with `used_at` and `invalidated_at` | The simplest model meeting SEC-AUTH-06; single use because the second of two concurrent completions finds no row (D3 §13). |
| DP-08 revision | Read the reset-token row `FOR UPDATE` by hash at the start of the completion transaction (DP-08 as first approved) | Conflicts with the global lock order (user row first) and with credential work outside transactions (C-1, MD-1; ADR-0024, ADR-0025). |
| DP-11 | Keep both the as-entered and the normalised email | One source of truth with the rate-limit keys. The cost, that the original capitalisation is not shown back, is accepted by DQ-04 (D3 §13). |
| DP-12 | A surrogate `uuid` key; computing the end at sweep time | The natural key matches the upsert target, and the stored end lets the sweep use one range condition (D3 §13). |
| DQ-06 | A scheduled cleanup job | No scheduler in v1.0; expired tokens are never usable anyway (DQ-06). |
| DQ-07 | Delete used tokens and revoked families immediately | Loses evidence for security investigations (DQ-07). |

## Consequences

- Two security invariants (one usable refresh token per family; one pending reset token per user) are proved by the database as well as by the services.
- The reset-token row is never locked before the user row, so reset completion keeps the global lock order (ADR-0024 item 1).
- Refresh-token storage grows with use until a retention policy is adopted; ADR-0003's measurements cover the effect.
- **Follow-up wording, no decision reversed:** D3 v0.8 §11.4 and the DP-08 cell of §13 (R-D3-01, R-D3-02), and the "Recorded in" column (R-D3-13). Until D3 v0.8, D3 still shows the earlier DP-08 wording. Once accepted, this ADR is binding until D2 v0.7 and D3 v0.8 incorporate these changes; D2 and D3 are not modified now (owner decision Q-4).

## Related Requirements

FR-AUTH-01, FR-AUTH-03 to FR-AUTH-05, FR-AUTH-07, FR-AUTH-08, FR-AUTH-09, SEC-AUTH-03, SEC-AUTH-04, SEC-AUTH-06, SEC-AUTH-07, SEC-DATA-07; ADR-0003, ADR-0005, ADR-0017, ADR-0023, ADR-0024, ADR-0025, ADR-0028.
