# D4 scope proposal: runtime scenarios (sequence diagrams)

| Field | Value |
|---|---|
| Document | Scope proposal for D4. It contains no diagrams. |
| Phase | 2: System Architecture, deliverable D4 |
| Version | 0.1 (for independent review) |
| Status | Proposal. Nothing in D4 is drawn until this scope is approved. |
| Date | 2026-12-13 |
| Baseline | SRS v0.3; D1 v0.2; D2 v0.6; D3 v0.7; ADR-0000 to ADR-0022 |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose

The architecture proposal defines D4 as "Key runtime scenarios": sequence diagrams that show the layers and transactions satisfying the hardest requirements. The approved file name is `docs/architecture/04-runtime-scenarios.md`.

This proposal sets out:
- the end-to-end flows that need a diagram, and why (section 3);
- the flows deliberately left out (section 4);
- contradictions and missing decisions found while reading the approved documents (section 5). Some diagrams cannot be drawn without inventing behaviour until these are decided.

---

## 2. Conventions for every diagram

| Topic | Convention |
|---|---|
| Notation | Mermaid `sequenceDiagram` with `autonumber`, checked with mermaid-cli as in D1 to D3 |
| Participants | Client; D2 components (router, `current_user`, services, `ledger`, `core.db` helper, `core.rate_limit`); PostgreSQL; `EmailSender` and `Clock` where used. Repositories appear only when a lock or a specific statement matters. |
| Transactions | Each database transaction is drawn as a shaded block labelled with how it starts (autobegin) and ends (commit through the helper, explicit rollback, or Session close). |
| Locks | Every row lock names its mode (`FOR SHARE`, `FOR UPDATE`, `FOR KEY SHARE`) and the ADR or DP that requires it. |
| Errors | Error exits are drawn with `alt` blocks and their status code. Responses use RFC 9457 (ADR-0009). Codes that D5 has not fixed yet are written as "error (code in D5)". |
| Traceability | Each diagram is followed by a short table: step number → requirement and ADR, DP or DQ. |
| Restating, not deciding | Diagrams only restate approved behaviour. Any step that needs a new decision is marked in the diagram and listed in section 5. |

---

## 3. Proposed diagrams

The architecture proposal named seven scenarios: sign-in, token refresh and rotation, create or edit transaction, create transfer, password reset, delete category with reassignment, and dashboard. All seven are kept (marked ★). The others are added because an approved document defines non-trivial ordering, locking or transaction rules for them that a reviewer should be able to see.

### 3.1 Foundation

| ID | Diagram | Purpose and coverage | Requirements | Decisions | Blocked by |
|---|---|---|---|---|---|
| SD-01 | Protected request lifecycle and error paths | The common path of a database-backed protected request, with every exit: JWT rejection (including missing or unknown `kid`) → 401; schema or `Money` failure → 422; domain error → RFC 9457; unexpected error → logged with a stack trace, generic 500; Session close rolls back anything uncommitted. | NFR-API-04, NFR-OBS-01 to 03, SEC-AUTHZ-01, SEC-AUTHZ-02, SEC-DATA-03 | ADR-0005 rules 4 to 9; ADR-0006; ADR-0009; ADR-0016; ADR-0020; D2 §4.3, §7.2 | — |
| SD-02 | Application startup | Configuration validation, with refusal to start on: an invalid currency list (FR-CUR-02), a missing, short or development JWT key in production (ADR-0005 rule 28), the in-memory email backend or Mailpit in production (ADR-0011). Also covers the composition root registering the category reassigners (ADR-0018). Notes that migrations are a separate step and never run at startup (ADR-0012). | FR-CUR-02, NFR-MNT-03, NFR-DEP-04 | ADR-0005, ADR-0011, ADR-0012, ADR-0018, ADR-0022 | — |

### 3.2 Authentication and account security

| ID | Diagram | Purpose and coverage | Requirements | Decisions | Blocked by |
|---|---|---|---|---|---|
| SD-03 | Registration | Validation, password policy, email normalisation, hashing, user insert, duplicate email. | FR-AUTH-01, FR-AUTH-02, PWD-01 to 07, SEC-AUTHZ-04 | ADR-0022 (`normalize_email`); D3 DQ-02, DQ-03, DQ-04 | MD-5 (registration currency, D3 F-01) |
| SD-04 ★ | Sign-in | Read-only rate-limit check (429 writes nothing); load user and copy values into local variables; end the read transaction with a guard; Argon2id outside any transaction (dummy hash for unknown emails); success transaction with `FOR SHARE` and hash re-check; failure persisted through ADR-0021 S1, then 401. | FR-AUTH-03, SEC-AUTH-01, 04, 05 | ADR-0005 rule 25; ADR-0020 rule 9; ADR-0021 S1; ADR-0022 | — |
| SD-05 | Sign-in racing a password change | Both lock orders of ADR-0005 rule 25: change first (sign-in's hash re-check fails) and sign-in first (the new family is revoked with the hash change). | FR-AUTH-07, SEC-AUTH-03 | ADR-0005 rules 22, 24, 25 | MD-1 (where the password-change hashing happens) |
| SD-06 ★ | Token refresh and rotation | One transaction: find by hash, `FOR UPDATE` on the family, re-read, classify in the fixed order (revoked, expired, used, valid), rotate and commit. Every failure gives the same 401. | FR-AUTH-04, SEC-AUTH-03 | ADR-0005 rules 10 to 18; D3 DP-07 | — |
| SD-07 | Refresh-token reuse and concurrent refresh | Two clients with the same token (rule 19), and old-token reuse racing a rotation, in both orders (rule 20). Reuse revocation through ADR-0021: save the family ID, roll back, re-acquire `FOR UPDATE`, re-read, commit alone, then 401. | SEC-AUTH-03 | ADR-0005 rules 19 to 21; ADR-0021 item 4 (tests C1 to C6) | — |
| SD-08 | Sign-out | Lock the presented token's family and revoke it (rule 23). | FR-AUTH-05 | ADR-0005 rules 3, 8, 23 | D2 assumption 9: D5 confirms the sign-out credential. Drawn as ADR-0005 specifies; not blocking. |
| SD-09 | Password change | Verify the current password, apply the policy, `FOR UPDATE` on the user, update the hash, revoke all families, delete any pending reset token (DQ-06), commit. | FR-AUTH-02, FR-AUTH-07 | ADR-0005 rule 24; D3 DP-08, DQ-06 | MD-1, C-1 |
| SD-10 ★ | Password-reset request and background delivery | Request path: validate, rate-limit by email HMAC, look up the user, schedule the task, the same 202 for every email. Background task (own Session): replace the token row (upsert), send through `EmailSender`, safe failure logging. | FR-AUTH-09 (a, b), FR-AUTH-11, SEC-AUTH-04, 06, 07 | ADR-0007, ADR-0011, ADR-0020 rule 11, ADR-0022; D3 DP-08 | MD-4 (does a refused request count?) |
| SD-11 ★ | Password-reset completion | Token-hash lookup decides the counter set; check of the applicable counters; success: policy (including PWD-06 against the user's email), hash, `FOR UPDATE` on the user, update, revoke families, delete the token row, commit; failure: ADR-0021 S2 increments the same set; 429 writes nothing. | FR-AUTH-09 (c), SEC-AUTH-04, 06 | ADR-0005 rule 24; ADR-0021 S2; ADR-0022; D3 §4.5 (a) to (e), DP-08, DQ-06, DQ-09 | MD-1, C-1 |
| SD-12 | Account deletion (right to erasure) | Confirm the password; `FOR UPDATE` on the user (DP-15A); delete the email-keyed counters for every key version; delete the user and let the cascades run; commit. IP-based counters are not touched. | FR-AUTH-08, SEC-DATA-07 | ADR-0017, ADR-0022 item 10; D3 §7.4, DP-15A | MD-1, C-1 |

### 3.3 Financial data

| ID | Diagram | Purpose and coverage | Requirements | Decisions | Blocked by |
|---|---|---|---|---|---|
| SD-13 ★ | Create a transaction | Extends the D2 §7.3 example with: `FOR SHARE` on the account (DP-09), category usable (own or system) and type match, user's today from the clock and time zone, `ledger` insert, commit. | FR-TXN-01 to 03, FR-TXN-08, FR-ACC-05, FR-ACC-08 | ADR-0006, ADR-0008, ADR-0011, ADR-0015, ADR-0020; D3 DP-02, DP-03, DP-09 | — |
| SD-14 ★ | Edit and delete a transaction | Update (including changing amount, type, category or account) and delete, in one transaction. | FR-TXN-04, FR-ACC-08 | as SD-13 | MD-2 |
| SD-15 ★ | Create a transfer | Lock both accounts `FOR SHARE` in ascending `id` order; check active, same user, same currency, different accounts; insert the header and both legs; commit. | FR-TRF-01 to 04, FR-TRF-07 | ADR-0004, ADR-0015; D3 DP-02, DP-09, DP-14 | — |
| SD-16 | Edit and delete a transfer | Both legs change or go together. | FR-TRF-05 | ADR-0004; D3 DP-14 | MD-2, MD-3 |
| SD-17 | Archive versus a concurrent write; account deletion | Archive racing a transaction insert (the writer waits on `FOR SHARE` and then rejects). Account deletion: service check, then the `NO ACTION` foreign key as a backstop. | FR-ACC-03, FR-ACC-05, FR-ACC-06 | D3 DP-09, §7.2, §11.1 | — |
| SD-18 ★ | Delete a category with reassignment | `FOR UPDATE` on the category (DP-15B); check the replacement; run the `ledger` then `budgets` reassigners; a budget conflict rolls everything back (409); delete; commit. Includes a concurrent insert waiting on the lock. | FR-CAT-02, FR-CAT-05 | ADR-0018; D3 §11.3, DP-15B | — |

### 3.4 Reporting

| ID | Diagram | Purpose and coverage | Requirements | Decisions | Blocked by |
|---|---|---|---|---|---|
| SD-19 ★ | Dashboard | The current month in the user's time zone; the three sections through `reports.queries`; performance figures exclude opening balances and transfers, balances include them; grouped by currency; aggregate range check with a controlled error (DQ-08); read-only, no helper. | FR-REP-00, FR-REP-04 to 06, FR-BUD-04, FR-BUD-05 | ADR-0003, ADR-0010, ADR-0011; D2 assumption 8; D3 §5.2, §5.3 | — (the error code is D5's) |

**Total: 19 diagrams.** 11 can be drawn now; 8 are blocked by section 5. The 7 originally planned scenarios are SD-04, SD-06, SD-10, SD-11, SD-13, SD-14, SD-15, SD-18 and SD-19: "token refresh and rotation" became SD-06, and "password reset" was split into SD-10 and SD-11.

---

## 4. Flows proposed for exclusion

| Flow | Reason |
|---|---|
| Profile view and update; account create, list and rename; category create and rename; budget CRUD and copy (FR-BUD-06); transaction list with filters; other reports | Simple single-transaction reads or writes that follow SD-01 and the D2 §7.3 pattern. Their contracts belong to D5. |
| Health endpoint | D2 §7.2 leaves its mechanism to D6 and D7. |
| JWT signing-key rotation; HMAC key rotation; migration job | Operational procedures assigned to D7 (ADR-0005 rule 32, ADR-0012, ADR-0022). |
| Rate-limit sweep | Part of every counter write (ADR-0022); shown as one step inside SD-04, SD-10 and SD-11. |

---

## 5. Contradictions and missing decisions

### 5.1 Contradiction

**C-1. Lock order between reset completion and the user-row lock holders: a possible deadlock.**
- Reset completion reads the reset-token row `FOR UPDATE` first (D3 §11.4, DP-08; D3 §4.5 rule (a)) and then takes `FOR UPDATE` on the user row (ADR-0005 rule 24).
- A profile password change takes `FOR UPDATE` on the user first (rule 24) and then deletes the user's pending reset-token row (D3 DP-08, DQ-06), which locks that row.
- User deletion locks the user first (DP-15A) and then the cascade deletes the reset-token row.
- Two of these running together for the same user take the same two locks in opposite orders. PostgreSQL would detect the deadlock and abort one transaction, but ADR-0005 rule 22 states that the lock order is fixed and that there are no lock cycles.
- **Decision needed:** a single lock order. For example, reset completion could look up the token without a lock, lock the user `FOR UPDATE`, then lock and re-read the token row; or the token row could be locked first everywhere. This touches an accepted ADR (rule 22 lists the order) and an approved D3 rule, so it is the owner's decision. I have not chosen one.

### 5.2 Missing decisions

| ID | Missing decision | Why the diagrams need it | Affects |
|---|---|---|---|
| MD-1 | **Where Argon2id runs in password change, reset completion and account deletion.** ADR-0005 rule 25 and ADR-0020 rule 9 keep hashing outside any transaction only for sign-in. ADR-0020 allows more than one transaction per request only where an ADR requires it. Password change (verify the current password and hash the new one), account deletion (verify the password) and reset completion (hash the new password) are not covered. Either hashing runs inside the transaction, possibly while `FOR UPDATE` is held and sign-ins for that user wait, or these flows need the sign-in pattern (read, end the transaction, hash, then lock and re-check the hash), which needs an ADR change. | Transaction blocks and lock duration | SD-05, SD-09, SD-11, SD-12 |
| MD-2 | **Edits and deletes involving archived accounts, and changing a transaction's account.** FR-ACC-05 rejects *new* transactions and transfers on archived accounts; edits and deletes of existing ones are not specified. FR-ACC-08 allows changing a transaction's account, but does not say whether the new account may have a different currency (the entry's copied currency would then change, D3 DP-02) or whether the DP-09 `FOR SHARE` lock applies to updates and deletes. | Validation steps and locks | SD-14, SD-16 |
| MD-3 | **Which transfer fields can be edited.** FR-TRF-05 requires both sides to change together, but not whether the accounts can change, only amount, date and description. This is related to D2 Q-02 (whether transfer legs are exposed in the API, decided in D5). | Lock set and validation | SD-16 |
| MD-4 | **Reset-request rate limit on refusal.** ADR-0011 says the request path checks and updates the per-email counter. D3 v0.7 settled refusal behaviour only for reset completion (a 429 writes nothing), and D2 §7.4 only for sign-in. Whether a reset request refused with 429 is also counted is not stated. | One step of SD-10 | SD-10 |
| MD-5 | **Registration currency (D3 F-01).** How the country reaches the API, and how an overridden currency is submitted at registration. FR-AUTH-01 lists only email, password and full name. | The registration request and its validation | SD-03 |

**Labelled in diagrams, not blocking:**
- the client IP source behind the proxy (D3 F-08; ADR-0012 trusted proxy addresses);
- the sign-out credential (D2 assumption 9);
- error codes (D5).

### 5.3 Known wording issues (unchanged, already recorded)

- D2 §7.4 still describes the reset-completion subject as unresolved (Q-03). D3 DQ-09 has since decided it. ADR-0021 and ADR-0022 item 12 say the same (D3 F-06). D4 will follow D3 v0.7 and cite this.
- D2 §1 notation paragraph and D2 header status (D3 §14.4).

---

## 6. Proposed next step

1. The owner reviews this scope and decides C-1 and MD-1 to MD-5, or defers any of them.
2. D4 v0.1 is then drafted in `docs/architecture/04-runtime-scenarios.md` with the approved diagrams. A blocked diagram is either drawn once its decision exists, or left out and listed as pending.
3. Decisions that change an accepted ADR (C-1, and MD-1 if the sign-in pattern is extended) are identified for new ADRs. None is created until the owner says so.
