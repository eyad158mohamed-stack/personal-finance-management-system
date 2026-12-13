# D4 scope proposal: runtime scenarios (sequence diagrams), v0.3 draft

| Field | Value |
|---|---|
| Document | Scope proposal for D4, revised with the owner's decisions on the v0.2 findings. It contains no diagrams. |
| Phase | 2: System Architecture, deliverable D4 |
| Version | 0.3 (draft; v0.1 and v0.2 are kept unchanged) |
| Status | **Proposal.** The decisions below reflect the owner's direction of 2026-12-13 and await the owner's formal approval of this draft. Nothing is formally approved, no approved document or ADR is changed, and no ADR is created. |
| Date | 2026-12-13 |
| Baseline | SRS v0.3; D1 v0.2; D2 v0.6; D3 v0.7; ADR-0000 to ADR-0022 |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Decision table

"Owner direction" means the owner has stated how the finding should be decided. The wording in section 2 still awaits the owner's formal approval.

| ID | Finding | Decision | Status |
|---|---|---|---|
| C-1 | Lock order between reset completion, password change and account deletion | User row first, with lock order kept separate from lock mode. Reset completion: unlocked lookup → user `FOR UPDATE` → reset-token `FOR UPDATE` and revalidation. Operations take only the locks they need. | Owner direction: approve with clarification. Wording pending approval. |
| C-2 | User deletion versus ordinary writes (deadlock reproduced) | Every write to user-owned financial or organisational data takes the user row first, `FOR KEY SHARE`. Category deletion locks the user before the category. Concurrency tests added. | Owner direction: approve. Wording pending approval. |
| MD-1 | Where Argon2id runs | Read → end transaction → credential work → locked write → revalidation → commit. | Owner direction: approve. Wording pending approval. |
| MD-2 | Archived accounts | Create and edit need active accounts; **delete is allowed** even if an account is archived; reassignment only to an active, same-currency account of the user; SRS change request for the same-currency rule. | Owner direction: replaces the v0.2 proposal. Wording pending approval. |
| MD-3 | Transfer editing | Amount, date and description only; accounts cannot change; header and both legs updated atomically. | Owner direction: approve. Wording pending approval. |
| MD-4 | Reset-request rate limiting | Read-only check; 429 writes nothing; increment only after the check passes; otherwise unchanged. | Owner direction: approve. Wording pending approval. |
| MD-5 | Registration currency | Optional `country` and `default_currency`; configurable global fallback, initially EGP, validated at startup; country not stored; public suggestion endpoint; SRS change request. | Owner direction: approve with fallback. Wording pending approval. |
| Q-1 | Registration fallback | Configured fallback currency, initially EGP | Answered by the owner (folded into MD-5) |
| Q-2 | Suggestion endpoint | Yes | Answered (MD-5) |
| Q-3 | SRS change request for MD-2 | Raise one for the same-currency restriction; archived history may be deleted | Answered (MD-2, CR-1) |
| Q-4 | SRS change request for MD-5 | Raise one | Answered (CR-2) |
| Q-5 | Fix or accept C-2 | Fix | Answered (C-2) |
| Q-6 | Rate limit for wrong current passwords | Deferred beyond v1.0; limitation recorded (L-1) | Answered |

---

## 2. Revised wording

### 2.1 C-1: lock order and lock modes

> **Lock order.** When an operation takes more than one of the locks below, it takes them in this order and never in another:
> 1. the **user row**;
> 2. **auth rows** of that user: first the reset-token row, then token-family rows (refresh-token rows are read only after their family lock, ADR-0005 rule 13);
> 3. **financial rows** of that user: first a category that is being deleted, then accounts in ascending `id` order, then the rows being written (C-2).
>
> **Lock order is not lock mode.** The mode on the user row depends on the operation:
>
> | Operation | User row | Then |
> |---|---|---|
> | Sign-in, success transaction (ADR-0005 rule 25) | `FOR SHARE` | Insert family and first token |
> | Password change, password-reset completion, account deletion | `FOR UPDATE` | Reset-token row `FOR UPDATE` where needed; then families (revocation) or the cascade |
> | Profile update | The `UPDATE` of the user row itself is the first lock (PostgreSQL takes it implicitly) | — |
> | Reset-token issuance (background task, ADR-0011) | `FOR KEY SHARE` | Upsert the reset-token row |
> | Ordinary user-data writes (C-2) | `FOR KEY SHARE` | Financial rows as above |
> | Refresh, sign-out | **None**: they take only the family row lock (ADR-0005 rules 13, 15, 23) | — |
>
> **Only the locks an operation needs.** An operation never takes a lock just to follow the order. Refresh and sign-out take no user lock, because they never take a later lock on the user row. When an operation needs both a user lock and a reset-token or family lock, the user lock comes first.
>
> **Reset completion.**
> (1) In the read transaction (MD-1), the token is found **without a lock**, by its hash. This one lookup gives the user ID and the token row ID, and fixes the counter set of D3 §4.5 rule (a).
> (2) In the locked transaction, `SELECT … FOR UPDATE` the user by that ID. If the user is gone, the completion fails.
> (3) Then `SELECT … FOR UPDATE` the reset-token row by its ID and hash, and **revalidate** it: it still exists, it belongs to the same user, and `expires_at > now`, using the request's single `now` (ADR-0005 rule 14). If any check fails, the completion fails and the fixed counter set is incremented through ADR-0021 S2 (D3 §4.5 rule (d)).
> (4) Update the password hash, revoke every family of the user, delete the reset-token row, and commit.

### 2.2 C-2: user row first for every write on user data

> **User row first.** Every write use case that modifies a user's financial or organisational data (accounts, transactions, transfers, categories and budgets) first takes `SELECT … FOR KEY SHARE` on the user row. Only after that does it take any other lock or write any row.
> - `FOR KEY SHARE` does not conflict with another `FOR KEY SHARE` or with `FOR SHARE`. Two ordinary writes by the same user therefore proceed concurrently, and a write does not block sign-in.
> - It conflicts with `FOR UPDATE`. An ordinary write therefore waits for an in-progress user deletion, password change or reset completion of that user, and they wait for it.
> - **Category deletion** takes the user `FOR KEY SHARE` first, then the category `FOR UPDATE` (refining D3 DP-15B), then runs the reassigners.
> - **Transfers** take the user `FOR KEY SHARE`, then both accounts `FOR SHARE` in ascending `id` order (D3 DP-09).

**Evidence.** On PostgreSQL 16.15, a transaction insert (account `FOR SHARE`, then the entry insert's foreign-key check on the user) racing a user deletion (user `FOR UPDATE`, then the cascade) produced `deadlock detected`. With the write taking `FOR KEY SHARE` on the user first, the same race completed without a deadlock.

**Required tests (inputs to D8, real-commit group, separate connections):**

| ID | Test |
|---|---|
| T-LOCK-1 | User deletion racing a **transaction** create, edit and delete: no deadlock; the write either commits first and is then removed by the cascade, or waits and then fails cleanly because the user is gone. |
| T-LOCK-2 | User deletion racing a **category** create, rename and delete-with-reassignment: the same outcomes. |
| T-LOCK-3 | User deletion racing an **account** create, rename, archive, unarchive and delete: the same outcomes. |
| T-LOCK-4 | User deletion racing a **transfer** create, edit and delete: the same outcomes. |
| T-LOCK-5 | **Two ordinary writes by the same user** (for example, two transaction creates on different accounts) run concurrently. Neither waits for the other's user-row lock. |
| T-LOCK-6 | Reset completion racing a password change, and racing account deletion: no deadlock (C-1); the loser fails its revalidation or re-check. |
| T-LOCK-7 | Budget writes racing user deletion: the same outcomes as T-LOCK-1. |

### 2.3 MD-1: credential work outside transactions and locks

> **Credential operations.** Password change, password-reset completion and account deletion run in this order:
> 1. **Read.** A transaction autobegins at the first statement. The service loads what it needs and copies it into local variables.
> 2. **End the transaction.** Use the `core.db` "end read transaction" operation, then assert that no transaction is active (as in ADR-0020 rule 9).
> 3. **Credential work, with no transaction, connection or row lock held:** NFKC normalisation and policy checks (PWD-01 to PWD-07), Argon2id verification, Argon2id hashing.
> 4. **Locked write.** A new transaction takes the locks of C-1.
> 5. **Revalidation** under those locks (table below). If it fails, roll back and fail.
> 6. **Commit** through the helper.

| Flow | Copied in step 1 | Step 3 | Step 5: revalidated under user `FOR UPDATE` | Step 4–6 writes |
|---|---|---|---|---|
| Password change (FR-AUTH-07) | User ID, normalised email, stored password hash | Verify the current password; check the new one against the policy (PWD-06 uses the copied email); hash it | User exists; **stored hash equals the copied hash** | Update the hash; delete any reset-token row; revoke all families |
| Reset completion (FR-AUTH-09 c) | Unlocked token lookup (token ID, user ID, `expires_at`); the user's normalised email; the counter set and subjects (D3 §4.5 (a), (b)). The read-only rate-limit check also runs here; a 429 ends the request and writes nothing. | Policy check (PWD-06 uses the copied email); hash the new password | User exists; reset-token row **exists, belongs to the same user and is unexpired** (C-1) | Update the hash; revoke all families; delete the reset-token row |
| Account deletion (FR-AUTH-08) | User ID, normalised email, stored password hash | Verify the confirmation password | User exists; **stored hash equals the copied hash** | Delete email-keyed counters for every key version (ADR-0022 item 10); delete the user (cascades) |

- **Failures before step 4** (wrong password, policy failure) write nothing in password change and account deletion. Reset-completion failures are persisted through ADR-0021 S2, as D3 §4.5 requires.
- **Email.** The normalised email cannot change in v1.0, so the copied value stays valid.
- **Future ADR work (recorded, not done):**
  - an **extension of ADR-0020**, so that rule 9's pattern also covers these three flows; ADR-0020 currently allows more than one transaction per request only where an ADR requires it;
  - a **clarification of ADR-0005 rule 24**, saying that hashing happens before its single locked transaction. The guarantee itself is unchanged: hash update and family revocation in one transaction under `FOR UPDATE`.

**Tests (inputs to D8):** a password change whose stored hash changed between the read and the locked write fails its re-check; the same for account deletion; a reset completion whose token was replaced or removed between the lookup and the lock fails its revalidation and increments the fixed counter set; an assertion fails if a transaction is active during Argon2id.

### 2.4 MD-2: archived accounts (replaces the v0.2 proposal)

> **Archived accounts and ledger changes.**
>
> | Operation | Rule |
> |---|---|
> | Create a transaction or transfer | Every account involved must be **active**. |
> | Edit a transaction | Every account involved **before and after** the edit must be active. |
> | Edit a transfer | **Both** accounts must be active (they cannot change, MD-3). |
> | Delete a transaction or transfer | **Allowed even if an account involved is archived.** Archived history may be deleted. |
> | Move a transaction to another account | The destination must belong to the user, be **active**, and have the **same currency** as the transaction. |
>
> A rejected request returns the archived-account error or the currency-mismatch error (codes in D5). Archived accounts keep appearing, with their history, in balances and reports (FR-ACC-05).
>
> **Locks.** All of these writes take the user `FOR KEY SHARE` first (C-2). Create and edit then take `FOR SHARE` on every account involved, old and new, in ascending `id` order, so the active check holds under concurrency (D3 DP-09, stated here to cover edits). Deletes do not check account state and take no account lock.
>
> **Edit rules otherwise as for create:** the category type matches the entry type (FR-TXN-02, D3 DP-03); the category is the user's own or a system category; the date is not later than the user's today (FR-TXN-08).

### 2.5 MD-3: transfer editing

> **Editable transfer fields in v1.0:** amount, transfer date and description. Source and destination accounts cannot change; to move a transfer, the user deletes it and creates a new one. An edit updates the transfer header and both ledger legs (amount and date, D3 DP-14) in **one transaction**. It takes the user `FOR KEY SHARE`, then both accounts `FOR SHARE` in ascending `id` order. Both accounts must be active (MD-2). The amount and date rules of creation apply (FR-TRF-07). Because the accounts are fixed, the currency cannot change.

### 2.6 MD-4: password-reset request rate limiting

> **Reset request, request path.**
> 1. Validate the input.
> 2. **Read-only check:** sum the `reset_request` counter for the email's HMAC subject across key versions (ADR-0022 items 6 and 8). If the limit is reached, return **429 and write nothing**.
> 3. **Only if the check passed:** one atomic upsert increment under the current key, with the bounded sweep (ADR-0022 items 5 and 9). This applies to registered and unregistered emails alike (ADR-0011 rule 3).
> 4. Look up the user.
> 5. If the user exists, schedule the background task.
> 6. Commit, and return the same 202 for every email.
>
> All other reset-request behaviour of ADR-0011 is unchanged, including the background task, token replacement, safe failure logging and identical responses. The background task takes the user `FOR KEY SHARE` before upserting the reset-token row (C-1 table).

Relevant decisions: ADR-0007; ADR-0011 request-path step 2 (this fixes the order inside "check and update"); ADR-0022 items 5, 6, 8 and 9; D2 §6 `core.rate_limit`.

### 2.7 MD-5: registration currency

> **Registration request.** In addition to email, password and full name, the client may send:
> - `country`: optional; an ISO 3166-1 alpha-2 code, case-insensitive on input;
> - `default_currency`: optional; an explicit override.
>
> **Resolution, in order:**
> 1. If `default_currency` is present, it must pass the central currency validation, including the allow-list (FR-CUR-03). If it fails, the result is 422. If it passes, it is used.
> 2. Otherwise, if `country` is a valid code with an entry in the configured country-to-currency mapping, the mapped currency is used.
> 3. Otherwise, when the country is missing, invalid or unmapped, the **configured global fallback currency** is used. Its initial value is **EGP**.
>
> **Startup validation.** The application refuses to start if the fallback currency is not on the supported allow-list, consistent with FR-CUR-02 and ADR-0011.
>
> **Not stored.** The country is used only for this resolution. Only `default_currency` is stored (D3 §14.2).
>
> **Suggestion endpoint.** A public, read-only endpoint takes a country code and returns the suggested currency. It applies steps 2 and 3 of the same resolution function as registration, so a client's preselection always matches what registration would choose. It touches no database and needs no Session (like the OpenAPI endpoints, D2 §7.2). Its path and schema are defined in D5.

### 2.8 L-1: recorded limitation (Q-6)

> **L-1.** In v1.0, wrong current-password attempts on password change and wrong confirmation passwords on account deletion are **not rate-limited**. SEC-AUTH-04 requires limits only for sign-in, reset request and reset completion. Both operations need a valid access token, and Argon2id makes each guess expensive. Rate limiting them is deferred beyond v1.0. To be carried into D6's security section and the project's limitations list.

---

## 3. Impact analysis

None of these documents is changed by this proposal. The table shows what would need a change once the owner approves.

| Decision | SRS | D2 v0.6 | D3 v0.7 | ADRs |
|---|---|---|---|---|
| C-1 | None | §7.4 "Password change or reset" row; §7.2 step 5 | §11.4 (token read `FOR UPDATE` becomes an unlocked lookup plus a later lock); §4.5 rule (a) ("the row read of section 11.4"); DP-08 wording | **ADR-0005 rule 22** (order and modes), rule 24 (reset path); ADR-0011 (background task lock) |
| C-2 | None | §7.2 step 5 | **DP-15B** (user before category); DP-09 (user first; edits included); §11.1, §11.2, §11.3; §7.4 (DP-15A rationale); new tests T-LOCK-1 to T-LOCK-7 | ADR-0005 rule 22 or a new lock-order ADR; ADR-0017 and ADR-0018 (deletion flows) |
| MD-1 | None | §7.1 ("Can a request have more than one transaction?"); §7.4 | §7.4 user-deletion steps; §4.5 rules (a) and (b) (the lookup moves into a read transaction) | **ADR-0020** rules 9 and 10 (extension); **ADR-0005 rule 24** (clarification) |
| MD-2 | **FR-ACC-08** limits changing a transaction's account to the same currency (CR-1). FR-ACC-05: create and edit need active accounts, delete is allowed (R-2). | None | DP-09 wording (covers edits; deletes take no account lock) | None |
| MD-3 | FR-TRF-05 satisfied | Q-02 (legs in the API) remains a D5 decision | None (DP-14 unchanged) | None |
| MD-4 | SEC-AUTH-04 satisfied | None | None | ADR-0011 step 2 (order clarified, no conflict) |
| MD-5 | **FR-AUTH-01**, new requirements for the fallback and the endpoint (CR-2) | §7.2 public endpoints list gains the suggestion endpoint | §14.3 F-01 and F-02 (F-01 resolved; F-02 partly, see R-1) | ADR-0011 (configuration validation gains the fallback; possibly an ADR for registration currency resolution) |
| L-1 | None (consistent with SEC-AUTH-04) | None | None | None; recorded for D6 |

**ADR work identified (not created):**
- **ADR-0005 amendment:** rule 22 (lock order and modes, C-1 and C-2) and rule 24 (hashing before the locked transaction, MD-1).
- **ADR-0020 extension:** credential operations outside transactions (MD-1).
- **New ADR:** user-row-first lock order for user-data writes (C-2). It could instead be merged into the ADR-0005 amendment.
- **ADR-0011 clarification:** the reset-request check and increment order (MD-4), the background-task user lock (C-1), and the fallback currency validation (MD-5).
- **ADR-0022 extension**, already pending: the `reset_complete_ip` scope (D3 F-06).

---

## 4. SRS change requests (descriptions only; the SRS is not changed)

### CR-1: same-currency restriction when moving a transaction (MD-2)

- **Current text, FR-ACC-08:** "Creating, editing (including changing amount, type or account) or deleting a transaction or transfer shall be reflected in every affected account balance in the same database transaction."
- **Why a change is needed:** FR-ACC-08 allows changing a transaction's account without limits. The decision allows it only to an active account of the same user with the same currency. Without this rule, an edit could silently change the transaction's currency. That would move the amount between currency groups in reports and budgets, and would amount to a conversion without FX, which D-01 excludes.
- **Proposed addition:** "A transaction may be moved to another account only if that account belongs to the user, is active, and has the same currency as the transaction. Changing a transaction's currency is not supported; the user deletes the transaction and creates a new one."
- **Placement:** a new sentence in FR-ACC-08, or a new requirement with a new ID (IDs are never renumbered). Acceptance criteria: a move to an account in another currency returns 422 (code in D5); a move to an archived account is rejected.

### CR-2: registration currency, fallback and suggestion endpoint (MD-5)

- **Current text, FR-AUTH-01:** "The system shall let a visitor register with email, password and full name. …"
- **Why a change is needed:** registration gains two optional inputs, the system gains a configurable fallback currency, and there is a new public endpoint. None of these is in the SRS.
- **Proposed changes:**
  1. **FR-AUTH-01**, add: "The visitor may also provide a country (ISO 3166-1 alpha-2) and a default currency. The default currency is resolved as: the provided currency if it is supported; otherwise the currency mapped to the provided country; otherwise the configured fallback currency. The country is not stored."
  2. **New FR-AUTH-12 (proposed ID):** "The system shall provide a public, read-only endpoint that returns the suggested default currency for a country code, using the same resolution as registration."
  3. **New FR-CUR-05 (proposed ID):** "The country-to-currency mapping and the fallback currency (initially EGP) shall be configurable. The system shall refuse to start if the fallback currency is not on the supported allow-list."
- **Acceptance criteria:**
  - an unsupported explicit currency returns 422;
  - a mapped country gives its currency;
  - a missing, invalid or unmapped country gives the fallback;
  - the suggestion endpoint returns the same value registration would choose;
  - startup fails when the fallback is not on the allow-list.

---

## 5. Revised D4 scope and traceability

The conventions of v0.1 section 2 and the exclusions of v0.1 section 4 are unchanged. One exception: the suggestion endpoint is a simple read with no database access, so it is shown inside SD-03 rather than as its own diagram. All 19 diagrams become drawable once this draft is approved.

| ID | Diagram | Requirements | Decisions shown |
|---|---|---|---|
| SD-01 | Protected request lifecycle and error paths | NFR-API-04, NFR-OBS-01 to 03, SEC-AUTHZ-01, 02, SEC-DATA-03 | ADR-0005 rules 4–9, ADR-0006, 0009, 0016, 0020; D2 §4.3, §7.2 |
| SD-02 | Application startup | FR-CUR-02, NFR-MNT-03, NFR-DEP-04; CR-2 (FR-CUR-05) | ADR-0005 rule 28, 0011, 0012, 0018, 0022; MD-5 fallback validation |
| SD-03 | Registration and currency suggestion | FR-AUTH-01, 02, PWD-01–07, SEC-AUTHZ-04; CR-2 (FR-AUTH-12) | ADR-0022 (`normalize_email`); D3 DQ-02, 03, 04; MD-5 |
| SD-04 | Sign-in | FR-AUTH-03, SEC-AUTH-01, 04, 05 | ADR-0005 rule 25, 0020 rule 9, 0021 S1, 0022; C-1 (user `FOR SHARE`) |
| SD-05 | Sign-in racing a password change | FR-AUTH-07, SEC-AUTH-03 | ADR-0005 rules 22, 24, 25; C-1; MD-1 |
| SD-06 | Token refresh and rotation | FR-AUTH-04, SEC-AUTH-03 | ADR-0005 rules 10–18; D3 DP-07; C-1 (no user lock) |
| SD-07 | Refresh-token reuse and concurrent refresh | SEC-AUTH-03 | ADR-0005 rules 19–21, 0021 item 4 |
| SD-08 | Sign-out | FR-AUTH-05 | ADR-0005 rules 3, 8, 23; D2 assumption 9 |
| SD-09 | Password change | FR-AUTH-02, 07; PWD-01–07 | ADR-0005 rule 24; D3 DP-08, DQ-06; C-1; MD-1 |
| SD-10 | Password-reset request and background delivery | FR-AUTH-09 a–b, 11, SEC-AUTH-04, 06, 07 | ADR-0007, 0011, 0020 rule 11, 0022; D3 DP-08; MD-4; C-1 (task lock) |
| SD-11 | Password-reset completion | FR-AUTH-09 c, SEC-AUTH-04, 06 | ADR-0005 rule 24, 0021 S2, 0022; D3 §4.5, DP-08, DQ-06, DQ-09; C-1; MD-1 |
| SD-12 | Account deletion, with a racing financial write | FR-AUTH-08, SEC-DATA-07 | ADR-0017, 0022 item 10; D3 §7.4, DP-15A; C-1; C-2; MD-1 |
| SD-13 | Create a transaction | FR-TXN-01–03, 08, FR-ACC-05, 08 | ADR-0006, 0008, 0011, 0015, 0020; D3 DP-02, 03, 09; C-2; MD-2 |
| SD-14 | Edit, move and delete a transaction | FR-TXN-04, FR-ACC-05, 08; CR-1 | as SD-13; MD-2 (active before and after, same currency, delete allowed) |
| SD-15 | Create a transfer | FR-TRF-01–04, 07 | ADR-0004, 0015; D3 DP-02, 09, 14; C-2 |
| SD-16 | Edit and delete a transfer | FR-TRF-05, 07, FR-ACC-05 | ADR-0004; D3 DP-14; C-2; MD-2; MD-3 |
| SD-17 | Archive versus a concurrent write; account deletion | FR-ACC-03, 05, 06 | D3 DP-09, §7.2, §11.1; C-2 |
| SD-18 | Delete a category with reassignment | FR-CAT-02, 05 | ADR-0018; D3 §11.3, DP-15B; C-2 (user before category) |
| SD-19 | Dashboard | FR-REP-00, 04–06, FR-BUD-04, 05 | ADR-0003, 0010, 0011; D2 assumption 8; D3 §5.2, §5.3 |

Concurrency tests T-LOCK-1 to T-LOCK-7 (section 2.2) and the MD-1 tests (section 2.3) are referenced from SD-12, SD-14, SD-16, SD-17 and SD-18, and are carried into D8.

---

## 6. Remaining questions

| ID | Question | Suggested handling |
|---|---|---|
| R-1 | A mapping entry whose currency is **not** on the allow-list (D3 F-02). Should startup reject such an entry, like FR-CUR-02, or should resolution skip it and use the fallback? | Owner decision. Rejecting at startup keeps the configuration honest; skipping is more forgiving. No option is assumed. |
| R-2 | FR-ACC-05 mentions only that archived accounts reject **new** transactions and transfers. MD-2 also blocks **edits** involving an archived account. Should CR-1 also clarify FR-ACC-05, or is this recorded as an interpretation in D4 and D5? | Owner decision. Q-3 asked for a change request only for the same-currency rule. |
| R-3 | The suggestion endpoint takes a country code. A malformed code is treated like an unmapped one and returns the fallback, rather than 422. This mirrors the registration rule that an invalid country uses the fallback. | Confirm when approving MD-5. |

Error codes for every rejection named here are D5's.

---

## 7. Changes from v0.2

1. **Status:** decisions marked "owner direction, wording pending approval". Nothing is marked formally approved.
2. **C-1:** added a lock-mode table separate from the lock order (sign-in `FOR SHARE`; credential changes and deletion `FOR UPDATE`; ordinary writes and reset-token issuance `FOR KEY SHARE`; refresh and sign-out no user lock). Added "only the locks an operation needs", the three-level order (user → auth rows → financial rows), and the background-task user lock.
3. **C-2:** wording now covers accounts, transactions, transfers, categories and budgets. Category deletion locks the user before the category. New tests T-LOCK-1 to T-LOCK-7, including the concurrent-writes test T-LOCK-5.
4. **MD-1:** six explicit steps; revalidation per flow; future ADR-0020 extension and ADR-0005 rule 24 clarification recorded; MD-1 tests added.
5. **MD-2:** replaced. Deletes are now allowed with archived accounts and take no account lock; edit needs active accounts before and after; transfer edit needs both accounts active.
6. **MD-3:** unchanged in substance; it now states the user-first lock.
7. **MD-4:** unchanged in substance; it now states that all other behaviour is preserved, and adds the background-task user lock.
8. **MD-5:** the fallback is decided (configurable, initially EGP, validated at startup); the suggestion endpoint is added and uses the same resolution function.
9. **New sections:**
   - L-1, the deferred rate limiting for wrong passwords;
   - CR-1 and CR-2, the SRS change requests;
   - section 6, the remaining questions R-1 to R-3;
   - this list of changes.
10. **Impact analysis** updated for every decision.
11. **Diagram table:**
    - the "blocked" column is replaced by a traceability column;
    - SD-03 now includes the suggestion endpoint, and SD-14 includes the account move;
    - all 19 diagrams are drawable once this draft is approved.
