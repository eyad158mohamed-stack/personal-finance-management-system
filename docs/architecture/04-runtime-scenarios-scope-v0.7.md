# D4 scope proposal: runtime scenarios (sequence diagrams), v0.7 draft

| Field | Value |
|---|---|
| Document | Scope proposal for D4, revised with the owner's decisions on v0.3 (R-1 to R-3, the MD-2 correction) and a category-deletion concurrency review. It contains no diagrams. |
| Phase | 2: System Architecture, deliverable D4 |
| Version | 0.7 (draft; v0.1 to v0.6 are kept unchanged) |
| Status | **Proposal.** The decisions below reflect the owner's direction of 2026-12-13, including the decisions on v0.3, and await the owner's formal approval of this draft. The owner's direction on C-3 (approve with clarifications) is applied in v0.5. Nothing is formally approved, no approved document or ADR is changed, and no ADR is created. |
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
| MD-2 | Archived accounts | Create needs active accounts. A transaction edit must **result** in an active account; moving out of an archived account into an active one is allowed; editing while staying in an archived account is not. A transfer edit needs both accounts active. **Delete is always allowed.** Moves only to an account of the user with the same currency. SRS change request CR-1, covering FR-ACC-05 and FR-ACC-08. | Owner direction: v0.3 rule corrected (v0.4). Wording pending approval. |
| MD-3 | Transfer editing | Amount, date and description only; accounts cannot change; header and both legs updated atomically. | Owner direction: approve. Wording pending approval. |
| MD-4 | Reset-request rate limiting | Read-only check; 429 writes nothing; increment only after the check passes; otherwise unchanged. | Owner direction: approve. Wording pending approval. |
| MD-5 | Registration currency | Optional `country` and `default_currency`; configurable global fallback, initially EGP; **every mapping entry and the fallback validated at startup**; a missing, malformed or unmapped country uses the fallback; an unsupported explicit currency gives 422; identical resolution in registration and the suggestion endpoint; country not stored; SRS change request CR-2. | Owner direction: approve with fallback; R-1 and R-3 folded in (v0.4). Wording pending approval. |
| C-3 | Category deletion racing another category deletion (deadlock reproduced) and edits that point at the category being deleted (raw foreign-key error) | Category locks come before account and row locks. A deletion locks the deleted category `FOR UPDATE` and its replacement `FOR KEY SHARE`, **in ascending `id` order**. Each lock is taken **individually by the application**. A deletion whose replacement equals the deleted category is rejected. A **mandatory re-check** runs after both locks and before any reassignment. A write that sets a category reference takes `FOR KEY SHARE` on that category before its account and row locks. | Owner direction: approve with clarifications (v0.5). Wording pending approval. |
| Q-1 | Registration fallback | Configured fallback currency, initially EGP | Answered by the owner (folded into MD-5) |
| Q-2 | Suggestion endpoint | Yes | Answered (MD-5) |
| Q-3 | SRS change request for MD-2 | Raise one for the same-currency restriction; archived history may be deleted | Answered (MD-2, CR-1) |
| Q-4 | SRS change request for MD-5 | Raise one | Answered (CR-2) |
| Q-5 | Fix or accept C-2 | Fix | Answered (C-2) |
| Q-6 | Rate limit for wrong current passwords | Deferred beyond v1.0; limitation recorded (L-1) | Answered |
| R-1 | Mapping entry with an unsupported currency | Reject startup; validate every entry; never skip or substitute | Answered by the owner (folded into MD-5) |
| R-2 | Archived-account clarification in the SRS | CR-1 extended to cover FR-ACC-05 | Answered (MD-2, CR-1) |
| R-3 | Malformed country code | Missing, malformed or unmapped → fallback; unsupported explicit currency → 422; identical in both endpoints | Answered (MD-5) |

---

## 2. Revised wording

### 2.1 C-1: lock order and lock modes

> **Lock order.** When an operation takes more than one of the locks below, it takes them in this order and never in another:
> 1. the **user row**;
> 2. **auth rows** of that user: first the reset-token row, then token-family rows (refresh-token rows are read only after their family lock, ADR-0005 rule 13);
> 3. **financial rows** of that user, in three steps:
>    - (a) **categories**: every category the operation locks, in ascending `id` order (C-3);
>    - (b) **accounts**, in ascending `id` order;
>    - (c) the **existing rows being changed** (ledger entries, transfers, budgets), by the operation's own statements.
>
>    **Category locks are always taken before any account lock and before any existing ledger-entry or budget row is locked.** This is the answer to the review question, and section 2.2a gives the evidence.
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
> | Category deletion with reassignment | `FOR KEY SHARE` | Same-category rejection; then the deleted category `FOR UPDATE` and the replacement `FOR KEY SHARE`, each locked by its own statement in ascending `id` order; mandatory re-check; then the reassigners update entries and budgets; then delete (C-3) |
> | Transaction or budget write that sets a category reference (create, or an edit that changes the category) | `FOR KEY SHARE` | That category `FOR KEY SHARE` (C-3); then accounts `FOR SHARE`; then the row |
> | Transaction or budget edit that keeps its category | `FOR KEY SHARE` | No category lock; accounts `FOR SHARE` where MD-2 requires; then the row |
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
> - **Category deletion** takes the user `FOR KEY SHARE` first, then its category locks (C-3: the deleted category `FOR UPDATE` and the replacement `FOR KEY SHARE`, in ascending `id` order), which refines D3 DP-15B, then runs the reassigners.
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

### 2.2a C-3: category deletion concurrency

**What was tested.** I ran each race below on PostgreSQL 16.15 with two real sessions, using a minimal schema with the D3 composite foreign keys (`(category_id, kind)` and `(category_id, category_type)` → `categories(id, type)`, `NO ACTION`). Deletion followed the v0.3 rule: user `FOR KEY SHARE`, deleted category `FOR UPDATE`, reassign entries, reassign budgets, delete. One session paused inside its transaction, so the other ran into its locks. No result below is assumed from how foreign keys behave.

| Case | Race | Result under the v0.3 rule |
|---|---|---|
| CD-1a | Transaction edit **changes** the category away from the deleted one; the edit locks the entry first | Safe. The deletion waits for the entry row, re-reads it after the edit commits, and skips it. Both commit. |
| CD-1b | Deletion first; a transaction edit **changes** another entry **to** the category being deleted | No deadlock, but the edit fails with a **raw foreign-key violation** after the deletion commits. |
| CD-2a, CD-2b | Transaction edit that **keeps** the category (amount only), in either order | Safe. The edit takes no category lock (its foreign key is unchanged). The deletion waits for the entry row or the edit waits for the deletion, and the entry ends up reassigned with the new amount. |
| CD-3a | Budget edit **changes** the category away from the deleted one, edit first | Safe; both commit. |
| CD-3b | Deletion first; a budget edit **changes** to the category being deleted | Raw foreign-key violation, as CD-1b. |
| CD-4a, CD-4b | Budget edit that **keeps** the category, in either order | Safe; both commit, and the budget is reassigned. |
| CD-5 | **Two category deletions, each naming the other as its replacement** (X → Y and Y → X) | **`deadlock detected`.** Each holds its own category `FOR UPDATE` and waits for the other's in the foreign-key check of its reassignment. |
| CD-6 | Chained deletions (X → Y while Y → Z) | No deadlock, but the X → Y deletion fails with a raw foreign-key violation, because Y is deleted under it. |

**Proposed wording**

> **Category lock rule (C-3).**
> - **Category deletion with reassignment** runs these steps, after the user row lock (C-2) and before anything else:
>   1. **Same-category rejection.** If the replacement category ID equals the ID of the category being deleted, the request is rejected with a domain error (code in D5) **before any category lock is acquired**, and nothing is changed. The user row `FOR KEY SHARE` lock (C-2) has already been acquired first, as for every user-data write, so the global lock order is preserved.
>   2. **Individual locks in ascending ID order.** The application issues **one locking statement per category row**, in ascending category ID order, each with its own mode: `SELECT … WHERE id = :id FOR UPDATE` for the category being deleted, and `SELECT … WHERE id = :id FOR KEY SHARE` for the replacement. It never locks both rows with one statement (for example `WHERE id IN (…)`). The order in which the database would lock rows inside a single statement is not guaranteed, so the order is fixed by the application, not assumed.
>   3. **Mandatory re-check.** After **both** locks are held and **before any reassignment begins**, the service verifies all of the following:
>      - the deleted category still exists and belongs to the requester;
>      - the replacement still exists;
>      - the replacement is owned by the requester or is a system category;
>      - both categories have the same type;
>      - the replacement is not the deleted category itself.
>      
>      If any check fails, the service returns a domain-level error (codes in D5) and rolls back. No ledger entry or budget has been modified at that point.
>   4. **Reassignment.** The reassigners run, ledger entries first and then budgets (ADR-0018). A budget conflict rolls everything back with 409 (FR-CAT-05).
>   5. **Delete** the category and commit.
> - **A write that sets a category reference** (transaction create, budget create, or an edit that changes the category) takes `FOR KEY SHARE` on the new category after the user row and **before** any account lock or row write. It checks that the category still exists and is usable. If the category is being deleted, the write waits, then finds it gone and fails with the normal "category not found" error, never a raw foreign-key violation.
> - **An edit that keeps its category** takes no category lock, because its foreign key does not change (CD-2, CD-4).
> - System categories are never locked `FOR UPDATE`, because they cannot be deleted. `FOR KEY SHARE` on them never conflicts with another `FOR KEY SHARE`.

**Evidence for the proposed rule (same harness):**

| Case | Result under the proposed rule |
|---|---|
| CD-5F (X → Y racing Y → X) | **No deadlock.** The second deletion waits on the lower-`id` category, finds that its replacement has gone, and fails. In the service this is the replacement re-check; the harness, which has no service, showed it as a foreign-key error. |
| CD-6F (X → Y racing Y → Z) | No deadlock. The deletions run one after the other; the first commits. The second then hit a budget duplicate in the test data, which is the approved FR-CAT-05 conflict (409), not a lock issue. |
| CD-1c (deletion first, then an edit that takes `FOR KEY SHARE` on the deleted category before its row) | The edit waits, then finds **0 rows** for the category, so the service can return "category not found" before writing anything. |
| CD-1d (edit with `FOR KEY SHARE` on its new category, then deletion) | Safe; both commit. |
| CD-7 (two edits by the same user setting the same category) | Both commit (`FOR KEY SHARE` locks are compatible). |

**Required tests (inputs to D8; real PostgreSQL, separate connections, a forced interleaving):**

| ID | Test |
|---|---|
| T-CAT-1 | Category deletion racing a transaction edit that **changes** the category away from it: both succeed; the entry keeps its new category. |
| T-CAT-2 | Category deletion racing a transaction edit or create that **changes to** the category being deleted: no deadlock; the write fails with "category not found" (not a raw database error); no orphan. |
| T-CAT-3 | Category deletion racing a transaction edit that **keeps** the category, in both orders: both succeed; the entry is reassigned and keeps the edit. |
| T-CAT-4 | As T-CAT-1 for a **budget** edit. |
| T-CAT-5 | As T-CAT-2 for a **budget** create or edit. |
| T-CAT-6 | As T-CAT-3 for a **budget** edit, including a budget conflict (409) that rolls the deletion back. |
| T-CAT-7 | **Two deletions naming each other as replacement**: no deadlock; one succeeds, and the other fails its replacement re-check. |
| T-CAT-8 | **Chained deletions** (X → Y and Y → Z): no deadlock; the outcome is one of the two orderings, never a raw foreign-key error. |
| T-CAT-9 | Two writes by the same user referencing the same category run concurrently, as T-LOCK-5. |
| T-CAT-10 | A deletion whose replacement ID equals the deleted category's ID is rejected with the domain error. No category lock is taken and no entry, budget or category changes. |
| T-CAT-11 | Each re-check failure, forced by a concurrent change between the request and the locks, returns its domain error with **no** ledger entry or budget modified: the deleted category is gone or belongs to someone else; the replacement is gone; the replacement belongs to another user; the types differ. |
| T-CAT-12 | The locks are taken by separate statements in ascending ID order, whichever of the two categories has the lower ID. This is checked with a test hook or statement log; correctness must not depend on a single multi-row lock statement. |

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

### 2.4 MD-2: archived accounts (corrected in v0.4)

> **Archived accounts and ledger changes.**
>
> | Operation | Rule |
> |---|---|
> | Create a transaction | The account must be **active**. |
> | Create a transfer | **Both** accounts must be active. |
> | Edit a transaction | The **resulting** transaction must reference an **active** account. Editing a transaction while it stays in an archived account is **prohibited**. Moving a transaction **out of an archived account into an active account is allowed**. |
> | Move a transaction to another account | The destination must **belong to the user**, be **active** and have the **same currency** as the transaction. |
> | Edit a transfer | **Both** accounts must be active (they cannot change, MD-3). |
> | Delete a transaction or transfer | **Always allowed**, whether or not an account involved is archived. |
>
> A rejected request returns the archived-account error or the currency-mismatch error (codes in D5). Archived accounts keep appearing, with their history, in balances and reports (FR-ACC-05).
>
> **Locks** (after the user row and any category lock, sections 2.1 and 2.2a):
> - transaction create and edit: `FOR SHARE` on the **resulting** account only. That is the one account that must be active. A source account that is being left needs no state check, so it is not locked.
> - transfer create and edit: `FOR SHARE` on both accounts, in ascending `id` order.
> - deletes: no account state check and no account lock.
>
> This states explicitly how D3 DP-09 applies to edits.
>
> **Edit rules otherwise as for create:**
> - the category type matches the entry type (FR-TXN-02, D3 DP-03);
> - the category is the user's own or a system category;
> - the date is not later than the user's today (FR-TXN-08).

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
> 3. Otherwise, when the country is **missing, malformed or unmapped**, the **configured global fallback currency** is used. Its initial value is **EGP**. A malformed country is not an error (R-3).
>
> An **explicitly supplied** `default_currency` that is not supported still returns **422**. It never falls back.
>
> **Startup validation.** The application refuses to start if the fallback currency, or **any** entry of the country-to-currency mapping, references a currency that is not on the supported allow-list (R-1). Every entry is validated. An invalid entry is never skipped and never replaced by the fallback. This is consistent with FR-CUR-02 and ADR-0011.
>
> **Not stored.** The country is used only for this resolution. Only `default_currency` is stored (D3 §14.2).
>
> **Suggestion endpoint.** A public, read-only endpoint takes a country code and returns the suggested currency. It calls the **same resolution function** as registration (steps 2 and 3), so a missing, malformed or unmapped country also gives the fallback, and a client's preselection always matches what registration would choose (R-3). It touches no database and needs no Session (like the OpenAPI endpoints, D2 §7.2). Its path and schema are defined in D5.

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
| MD-2 | **FR-ACC-05** and **FR-ACC-08** clarified by CR-1: create needs active accounts; an edit must result in an active account; transfer edits need both active; deletes are allowed; moves only to the same currency. | None | DP-09 wording (edits lock only the resulting account; deletes take no account lock) | None |
| MD-3 | FR-TRF-05 satisfied | Q-02 (legs in the API) remains a D5 decision | None (DP-14 unchanged) | None |
| MD-4 | SEC-AUTH-04 satisfied | None | None | ADR-0011 step 2 (order clarified, no conflict) |
| MD-5 | **FR-AUTH-01**, new requirements for the mapping, the fallback and the endpoint (CR-2) | §7.2 public endpoints list gains the suggestion endpoint (no Session) | §14.3 F-01 and F-02 (both resolved by MD-5 with R-1 and R-3) | ADR-0011 (startup validation gains every mapping entry and the fallback; possibly an ADR for registration currency resolution) |
| C-3 | None | §7.2 step 5 | **DP-15B** (same-category rejection; deleted and replacement categories locked individually in ascending `id` order; mandatory re-check before reassignment); §11.1 and §11.3 (the "concurrent insert" paragraph is replaced by the C-3 rule); new tests T-CAT-1 to T-CAT-12 | **ADR-0018** item 4 (delete-with-replacement flow gains the lock step); the lock-order ADR of C-2 |
| L-1 | None (consistent with SEC-AUTH-04) | None | None | None; recorded for D6 |

**ADR work identified (not created):**
- **ADR-0005 amendment:** rule 22 (lock order and modes, C-1 and C-2) and rule 24 (hashing before the locked transaction, MD-1).
- **ADR-0020 extension:** credential operations outside transactions (MD-1).
- **New ADR:** global lock order for user-data writes: user row first (C-2), then categories in `id` order (C-3), then accounts, then rows. It could instead be merged into the ADR-0005 amendment.
- **ADR-0018 clarification (C-3):** the delete-with-replacement flow gains:
  - same-category rejection;
  - individual category locks in ascending ID order;
  - the mandatory five-point re-check before the reassigners run, with domain errors and no modification on failure.
- **ADR-0011 clarification:** the reset-request check and increment order (MD-4), the background-task user lock (C-1), and startup validation of every mapping entry and the fallback (MD-5, R-1).
- **ADR-0022 extension**, already pending: the `reset_complete_ip` scope (D3 F-06).

---

## 4. SRS change requests (descriptions only; the SRS is not changed)

### CR-1: archived accounts and moving transactions (MD-2, R-2)

- **Current text.**
  - **FR-ACC-05:** "An archived account shall keep its history and appear in reports, but shall reject new transactions and new transfers in or out. It can be unarchived."
  - **FR-ACC-08:** "Creating, editing (including changing amount, type or account) or deleting a transaction or transfer shall be reflected in every affected account balance in the same database transaction."
- **Why a change is needed.**
  - FR-ACC-05 covers only *new* transactions and transfers. It says nothing about editing or deleting existing ones.
  - FR-ACC-08 allows changing a transaction's account without any condition. Without a same-currency rule, an edit could silently change the transaction's currency. The amount would then move between currency groups in reports and budgets, which amounts to a conversion without FX, and D-01 excludes that.
- **Proposed addition to FR-ACC-05:** "Creating a transaction or transfer requires every account involved to be active. Editing a transaction requires the resulting transaction to reference an active account; a transaction may be moved out of an archived account into an active account, but cannot be edited while it remains in an archived account. Editing a transfer requires both of its accounts to be active. Deleting an existing transaction or transfer is allowed even when an account involved is archived."
- **Proposed addition to FR-ACC-08:** "A transaction may be moved to another account only if that account belongs to the user, is active, and has the same currency as the transaction. Changing a transaction's currency is not supported; the user deletes the transaction and creates a new one."
- **Placement.** New sentences in FR-ACC-05 and FR-ACC-08, or new requirements with new IDs; IDs are never renumbered.
- **Acceptance criteria.**
  - Creating in an archived account is rejected.
  - Editing a transaction that stays in an archived account is rejected.
  - Moving a transaction from an archived account to an active account of the same currency succeeds.
  - A move to an account in another currency is rejected.
  - A move to an archived account is rejected.
  - Editing a transfer with an archived account is rejected.
  - Deleting a transaction or transfer in an archived account succeeds, and the balances reflect it.
  - Error codes are defined in D5.

### CR-2: registration currency, fallback and suggestion endpoint (MD-5)

- **Current text, FR-AUTH-01:** "The system shall let a visitor register with email, password and full name. …"
- **Why a change is needed:** registration gains two optional inputs, the system gains a configurable fallback currency, and there is a new public endpoint. None of these is in the SRS.
- **Proposed changes:**
  1. **FR-AUTH-01**, add: "The visitor may also provide a country (ISO 3166-1 alpha-2) and a default currency. If a default currency is provided, it must be a supported currency, otherwise registration is rejected. If none is provided, the currency mapped to the country is used; if the country is missing, malformed or has no mapping, the configured fallback currency is used. The country is not stored."
  2. **New FR-AUTH-12 (proposed ID):** "The system shall provide a public, read-only endpoint that returns the suggested default currency for a country code, using exactly the same resolution as registration, including the fallback for a missing, malformed or unmapped country."
  3. **New FR-CUR-05 (proposed ID):** "The country-to-currency mapping and the fallback currency (initially EGP) shall be configurable. The system shall refuse to start if the fallback currency, or any currency in the mapping, is not on the supported allow-list. Invalid mapping entries are never skipped or replaced."
- **Acceptance criteria:**
  - an unsupported explicit currency returns 422;
  - a mapped country gives its currency;
  - a missing, malformed or unmapped country gives the fallback, with no error;
  - the suggestion endpoint returns the same value registration would choose, for every case above;
  - startup fails when the fallback, or any mapping entry, is not on the allow-list.

---

## 5. Revised D4 scope and traceability

The conventions of v0.1 section 2 and the exclusions of v0.1 section 4 are unchanged. One exception: the suggestion endpoint is a simple read with no database access, so it is shown inside SD-03 rather than as its own diagram. All 19 diagrams become drawable once this draft is approved.

| ID | Diagram | Requirements | Decisions shown |
|---|---|---|---|
| SD-01 | Protected request lifecycle and error paths | NFR-API-04, NFR-OBS-01 to 03, SEC-AUTHZ-01, 02, SEC-DATA-03 | ADR-0005 rules 4–9, ADR-0006, 0009, 0016, 0020; D2 §4.3, §7.2 |
| SD-02 | Application startup | FR-CUR-02, NFR-MNT-03, NFR-DEP-04; CR-2 (FR-CUR-05) | ADR-0005 rule 28, 0011, 0012, 0018, 0022; MD-5 (fallback and every mapping entry validated, R-1) |
| SD-03 | Registration and currency suggestion | FR-AUTH-01, 02, PWD-01–07, SEC-AUTHZ-04; CR-2 (FR-AUTH-12) | ADR-0022 (`normalize_email`); D3 DQ-02, 03, 04; MD-5 with R-3 (one resolution function; 422 only for an unsupported explicit currency) |
| SD-04 | Sign-in | FR-AUTH-03, SEC-AUTH-01, 04, 05 | ADR-0005 rule 25, 0020 rule 9, 0021 S1, 0022; C-1 (user `FOR SHARE`) |
| SD-05 | Sign-in racing a password change | FR-AUTH-07, SEC-AUTH-03 | ADR-0005 rules 22, 24, 25; C-1; MD-1 |
| SD-06 | Token refresh and rotation | FR-AUTH-04, SEC-AUTH-03 | ADR-0005 rules 10–18; D3 DP-07; C-1 (no user lock) |
| SD-07 | Refresh-token reuse and concurrent refresh | SEC-AUTH-03 | ADR-0005 rules 19–21, 0021 item 4 |
| SD-08 | Sign-out | FR-AUTH-05 | ADR-0005 rules 3, 8, 23; D2 assumption 9 |
| SD-09 | Password change | FR-AUTH-02, 07; PWD-01–07 | ADR-0005 rule 24; D3 DP-08, DQ-06; C-1; MD-1 |
| SD-10 | Password-reset request and background delivery | FR-AUTH-09 a–b, 11, SEC-AUTH-04, 06, 07 | ADR-0007, 0011, 0020 rule 11, 0022; D3 DP-08; MD-4; C-1 (task lock) |
| SD-11 | Password-reset completion | FR-AUTH-09 c, SEC-AUTH-04, 06 | ADR-0005 rule 24, 0021 S2, 0022; D3 §4.5, DP-08, DQ-06, DQ-09; C-1; MD-1 |
| SD-12 | Account deletion, with a racing financial write | FR-AUTH-08, SEC-DATA-07 | ADR-0017, 0022 item 10; D3 §7.4, DP-15A; C-1; C-2; MD-1 |
| SD-13 | Create a transaction | FR-TXN-01–03, 08, FR-ACC-05, 08 | ADR-0006, 0008, 0011, 0015, 0020; D3 DP-02, 03, 09; C-2; C-3 (category `FOR KEY SHARE` before the account); MD-2 |
| SD-14 | Edit, move and delete a transaction | FR-TXN-04, FR-ACC-05, 08; CR-1 | as SD-13; MD-2 as corrected (resulting account active, moving out of an archived account allowed, same currency, delete always allowed); C-3 (category lock only when the category changes) |
| SD-15 | Create a transfer | FR-TRF-01–04, 07 | ADR-0004, 0015; D3 DP-02, 09, 14; C-2 |
| SD-16 | Edit and delete a transfer | FR-TRF-05, 07, FR-ACC-05 | ADR-0004; D3 DP-14; C-2; MD-2; MD-3 |
| SD-17 | Archive versus a concurrent write; account deletion | FR-ACC-03, 05, 06 | D3 DP-09, §7.2, §11.1; C-2 |
| SD-18 | Delete a category with reassignment, with racing edits and a racing deletion | FR-CAT-02, 05, FR-BUD-02 | ADR-0018; D3 §11.3, DP-15B; C-2; C-3 (same-category rejection; individual locks in ascending `id` order; mandatory re-check before reassignment; tests T-CAT-1 to T-CAT-12) |
| SD-19 | Dashboard | FR-REP-00, 04–06, FR-BUD-04, 05 | ADR-0003, 0010, 0011; D2 assumption 8; D3 §5.2, §5.3 |

Concurrency tests T-LOCK-1 to T-LOCK-7 (section 2.2), T-CAT-1 to T-CAT-12 (section 2.2a) and the MD-1 tests (section 2.3) are referenced from SD-12, SD-13, SD-14, SD-16, SD-17 and SD-18, and are carried into D8.

---

## 6. Status of R-1 to R-3, and unresolved issues

| ID | Status |
|---|---|
| R-1 | Answered by the owner and folded into MD-5 and CR-2: every mapping entry and the fallback are validated at startup; invalid entries stop startup. |
| R-2 | Answered and folded into MD-2 and CR-1: CR-1 now also clarifies FR-ACC-05. |
| R-3 | Answered and folded into MD-5 and CR-2: missing, malformed or unmapped country → fallback; unsupported explicit currency → 422; one resolution function for both endpoints. |

**Unresolved issues**

| ID | Issue | Needed from |
|---|---|---|
| U-1 | *Closed in v0.5.* The owner directed: approve C-3 with clarifications. Those clarifications are applied in section 2.2a. | — |
| U-2 | **Deadlocks not prevented by design.** The lock-order rules remove every deadlock found so far, and PostgreSQL detects any remaining one and aborts a transaction (SQLSTATE 40P01). How such an error is reported (generic 500, or a retryable error code) and whether any operation retries automatically is not decided. | **Deferred** to D5 (error code) and D6 (retry policy) |
| U-3 | **Scope of the test evidence.** The C-2 and C-3 races were run on a minimal schema that reproduces the relevant keys, not on the full D3 schema, which does not exist yet. T-LOCK and T-CAT must be re-run on the real schema in Phase 3. | **Assigned** to Phase 3 integration testing (via D8) |

---

## 7. Changes from v0.6

1. **Section 2.2a, T-CAT-10:** "No lock is taken" now reads "No category lock is taken", to match step 1.
2. **Section 7b (formerly 7a), historical change description:** "same-category rejection before any lock" now reads "same-category rejection before any category lock".

Nothing else changed. The changelog headings were relettered (7a → 7b, 7b → 7c, 7c → 7d) to make room for this entry.

## 7a. Changes from v0.5 (kept from v0.6)

1. **Section 2.2a, step 1:** the same-category rejection now happens explicitly **before any category lock is acquired**, after the user row `FOR KEY SHARE` lock that C-2 requires first. The global lock order is unchanged.
2. **Section 3, C-3 impact row:** the test reference now reads T-CAT-1 to T-CAT-12.

Nothing else changed.

## 7b. Changes from v0.4 (kept from v0.5)

1. **Status:** the owner's C-3 direction (approve with clarifications) recorded in the header and the decision table. Nothing is marked formally approved.
2. **C-3 wording (2.2a):** category deletion is now five explicit steps:
   - same-category rejection before any category lock;
   - individual per-row locking statements in ascending category ID order, each with its own mode, never one multi-row statement;
   - the mandatory five-point re-check after both locks and before any reassignment, with a domain error and no modification on failure;
   - reassignment;
   - delete.
3. **Tests:** T-CAT-10 (same-category rejection), T-CAT-11 (each re-check failure modifies nothing), T-CAT-12 (individual lock statements in ID order) added.
4. **Impact analysis:** the C-3 row and the ADR-0018 clarification list the three additions. No ADR is created.
5. **Section 6:** U-1 closed. U-2 is explicitly deferred to D5 and D6. U-3 is assigned to Phase 3 integration testing.
6. **Unchanged:** the C-3 design, the race evidence (CD-1 to CD-7), T-CAT-1 to T-CAT-9, the global lock order, and every other decision.

## 7c. Changes from v0.3 (kept from v0.4)

1. **Status.** R-1 to R-3 recorded as answered. C-3 added as a new finding with no owner direction yet. Nothing is marked formally approved.
2. **Global lock order (2.1).** The financial level is split into categories (ascending `id`), then accounts (ascending `id`), then existing rows. Category locks always come before account and row locks. Three rows were added to the lock-mode table: category deletion, writes that set a category, and edits that keep their category.
3. **C-2 (2.2).** The category-deletion bullet now refers to the C-3 locks.
4. **New section 2.2a (C-3).**
   - The category concurrency review: 8 races tested on PostgreSQL 16.15. One deadlock was found (CD-5), and two raw foreign-key errors (CD-1b, CD-3b).
   - The proposed category lock rule, with evidence for it (CD-5F, CD-6F, CD-1c, CD-1d, CD-7).
   - New tests T-CAT-1 to T-CAT-9.
5. **MD-2 (2.4)** corrected to the owner's rule.
   - A transaction edit must result in an active account; moving out of an archived account is allowed; staying in it is prohibited; delete is always allowed.
   - Edits lock only the resulting account.
6. **MD-5 (2.7).** R-1 adds startup validation of every mapping entry. R-3 says a malformed country uses the fallback, that an explicit unsupported currency gives 422, and that both endpoints share one resolution function.
7. **Impact analysis (3).** MD-2 and MD-5 rows updated; a C-3 row added; ADR work now includes an ADR-0018 clarification and a global lock-order ADR.
8. **CR-1** extended to FR-ACC-05 (R-2), with acceptance criteria for every MD-2 case. **CR-2** updated for R-1 and R-3.
9. **Traceability (5).** SD-02, SD-03, SD-13, SD-14 and SD-18 updated.
10. **Section 6** replaced: R-1 to R-3 status, and unresolved issues U-1 to U-3.

## 7d. Changes from v0.2 (kept from v0.3)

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
