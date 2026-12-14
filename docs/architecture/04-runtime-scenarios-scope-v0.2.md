# D4 scope proposal: runtime scenarios (sequence diagrams), v0.2 draft

| Field | Value |
|---|---|
| Document | Scope proposal for D4, revised after independent review. It contains no diagrams. |
| Phase | 2: System Architecture, deliverable D4 |
| Version | 0.2 (draft; v0.1 is kept unchanged in `04-runtime-scenarios-scope.md`) |
| Status | Proposal. The decisions in section 2 await owner approval. No diagram is drawn, no approved document or ADR is changed, and no ADR is created. |
| Date | 2026-12-13 |
| Baseline | SRS v0.3; D1 v0.2; D2 v0.6; D3 v0.7; ADR-0000 to ADR-0022 |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. What changed since v0.1

The independent review of v0.1 asked for proposals on six findings: C-1 and MD-1 to MD-5. While working out C-1, I found a second lock-order problem, between user deletion and ordinary financial writes. I reproduced it on PostgreSQL 16 and recorded it as **C-2**. Section 2 proposes a decision for all seven. Section 3 analyses their impact, section 4 lists the questions that remain for the owner, and section 5 is the revised D4 scope.

---

## 2. Proposed decisions

### 2.1 Decision table

| ID | Finding | Proposed decision (summary) | Reviewer recommendation followed? |
|---|---|---|---|
| C-1 | Opposite lock orders on the user row and the reset-token row | One global auth lock order: **user row → reset-token row → token-family rows**. Reset completion finds the token **without a lock**, then locks the user, then locks and **re-validates** the token row. | Yes |
| C-2 (new) | User deletion versus financial writes and category deletion: opposite lock orders, deadlock reproduced | Every write use case on a user's own data takes `FOR KEY SHARE` on the user row **as its first lock**, so the user row is always locked first. | New finding |
| MD-1 | Argon2id placement | Password change, reset completion and account deletion follow the sign-in pattern: a read transaction, Argon2id work outside any transaction, then a locked transaction that **re-checks** state before writing. | Yes |
| MD-2 | Archived accounts | Archived accounts are read-only for ledger changes. No create, edit or delete of a transaction or transfer that involves an archived account, before or after the change. Moving a transaction to another account requires an active account **with the same currency**. | Yes, with one rule (same currency) for owner confirmation |
| MD-3 | Transfer editing | Only **amount, date and description** can be edited. Source and destination accounts cannot change in v1.0. | Yes |
| MD-4 | Reset-request rate limiting | Read-only check first; a 429 writes nothing; otherwise one atomic increment, then the ADR-0011 request path. | Yes |
| MD-5 | Registration currency | The client may send an optional `country` and an optional `default_currency` override at registration. The fallback for a missing or unsupported country is **left open** for the owner. | Yes; the final fallback is not invented |

### 2.2 C-1: global auth lock order

**Proposed wording**

> **Auth lock order.** Every transaction that takes more than one of these locks takes them in this order: (1) the user row, (2) the user's reset-token row, (3) token-family rows. Refresh-token rows are read only after their family lock (ADR-0005 rule 13) and are never locked first. A flow that has to find a reset token by its hash before it knows the user does so **without a lock**. It then locks the user row, then locks the reset-token row and re-validates it.
>
> **Reset completion, locked transaction.**
> (1) `SELECT … FOR UPDATE` on the user, using the user ID found by the unlocked lookup. If the row is gone, the completion fails.
> (2) `SELECT … FOR UPDATE` on the reset-token row, by its ID and hash. Re-validate it: the row still exists, it still belongs to the same user, and `expires_at > now`, using the single `now` of the request (ADR-0005 rule 14). If any check fails, the completion fails. Typical reasons are that the token was used, replaced by a newer request, or removed by a password change or by account deletion.
> (3) Update the password hash, revoke all of the user's families, delete the reset-token row, and commit.
>
> **Password change and account deletion** already lock the user row first and touch the reset-token row afterwards (deletion, or the cascade). No change is needed in them.

**How the lookup, the locking and the revalidation fit together**
- The unlocked lookup by token hash (in the first, read-only transaction of MD-1) gives the user ID and the token row ID. This is the **same single lookup** that D3 §4.5 rule (a) uses to fix the set of counters that apply, so the counter set is still decided once and never recomputed (rule (d)).
- The token row can change between the lookup and the lock. Revalidation in step (2) is what makes this safe: completion only succeeds against a row that, under the user lock, still exists, belongs to that user and has not expired.
- A failed revalidation is a failed completion. It increments the counter set fixed by the lookup, through ADR-0021 S2. This matches D3 §4.5 rule (d) as approved.

### 2.3 C-2 (new): user row first for every write on user data

**The problem, reproduced on PostgreSQL 16.15**
- A financial write takes `FOR SHARE` on the account (DP-09), then inserts the entry. The insert's foreign-key check takes `FOR KEY SHARE` on the user row.
- User deletion takes `FOR UPDATE` on the user row (DP-15A), then the cascade deletes the account, which needs a lock that conflicts with `FOR SHARE`.
- Run together for the same user, PostgreSQL reported `deadlock detected` and aborted the financial write. Category deletion (DP-15B: category row first, then entries) has the same shape against user deletion.
- Nothing is corrupted, because PostgreSQL aborts one transaction. But that request fails with an unplanned error, and DP-15A's stated rationale ("the outcome is deterministic") does not hold.

**Proposed wording**

> **User row first.** Every write use case that changes a user's financial data takes `SELECT … FOR KEY SHARE` on the user row as its **first** lock, before any account, category, transfer or entry lock. This covers transactions, transfers, accounts, categories and budgets. `FOR KEY SHARE` does not conflict with other `FOR KEY SHARE` or `FOR SHARE` locks, so concurrent writes by the same user do not block each other. It conflicts with `FOR UPDATE`, so a write waits for an in-progress user deletion or password change, and vice versa.

**Verified fix.** With the financial write taking `FOR KEY SHARE` on the user first, the same test completed without a deadlock. The write committed first, then the deletion cascaded and removed the new entry.

**Cost.** One extra primary-key lock per write. A write waits for the locked transaction of a password change, which is short once Argon2id runs outside it (MD-1).

### 2.4 MD-1: Argon2id outside transactions and locks

**Proposed wording**

> **Credential operations outside transactions.** Password change, password-reset completion and account deletion follow the pattern of ADR-0020 rule 9:
> (a) **Read transaction.** Load what is needed, copy it into local variables, end the transaction with the `core.db` "end read transaction" operation, and assert that no transaction is active.
> (b) **Credential work with no transaction or connection held.** Policy checks (PWD-01 to PWD-07), Argon2id verification and Argon2id hashing.
> (c) **Locked transaction.** Take the locks in the auth lock order (C-1), **re-check** the state listed below, write, and commit through the helper. If a re-check fails, roll back and fail.

| Flow | (a) Copied in the read transaction | (b) Outside any transaction | (c) Re-checked under the lock (`FOR UPDATE` on the user) |
|---|---|---|---|
| Password change (FR-AUTH-07) | User ID, normalised email, stored password hash | Verify the current password against the copied hash; apply the policy to the new password (PWD-06 uses the copied email); hash the new password | User row exists; **stored hash equals the copied hash**, so no concurrent change or reset happened. Then update the hash, revoke all families, delete any reset-token row, commit. |
| Reset completion (FR-AUTH-09 c) | Result of the unlocked token lookup: token row ID, user ID, `expires_at`; the user's normalised email; the counter set and both counter subjects (D3 §4.5 rules (a) and (b)). The rate-limit check also runs here; a 429 ends the request and writes nothing. | Apply the policy (PWD-06 uses the copied email); hash the new password | User row exists; token row exists, has the same user and is unexpired (C-1). The hash is not compared: the reset token is the credential, and any password change or reset since the lookup deletes the token row, so the token check already detects it. Then update, revoke, delete the token, commit. |
| Account deletion (FR-AUTH-08) | User ID, normalised email, stored password hash | Verify the confirmation password | User row exists; **stored hash equals the copied hash**. Then delete the email-keyed counters for every key version (ADR-0022 item 10), delete the user (cascades), commit. |

- **Failures.** A wrong current or confirmation password, or a failed policy check, ends the request after step (b) with no write. That is a single read transaction, so no ADR-0021 persistence is needed. Reset completion is different: its failures are persisted through ADR-0021 S2 as D3 §4.5 already requires.
- **Email.** The normalised email cannot change in v1.0, because there is no email-change feature. A copied email is therefore still valid in step (c).
- **Implication for ADR-0020.** ADR-0020 allows more than one transaction per request "only where an accepted ADR requires them", and today that is sign-in and ADR-0021. This decision adds three flows, so a **new ADR** is needed that extends ADR-0020 rule 9 and amends ADR-0005 rule 24. Rule 24's guarantee (hash update and family revocation in one transaction under `FOR UPDATE`) is kept; only the hashing moves before that transaction. Nothing is changed now.

### 2.5 MD-2: archived accounts

**Proposed wording**

> **Archived accounts are read-only for ledger changes.** A transaction or transfer can be created, edited or deleted only if **every account it involves is active**, both before and after the change. A request that involves an archived account is rejected with the archived-account error (code in D5). To change such history, the user first unarchives the account (FR-ACC-05). Archived accounts still appear, with their history, in balances and reports.
>
> **Moving a transaction to another account** (FR-ACC-08) is allowed only if the new account belongs to the user, is active, and has **the same currency** as the transaction. The entry's currency therefore never changes on edit. A transaction cannot be converted between currencies; the user deletes it and creates a new one (no FX, D-01).
>
> **Locks.** Every create, edit or delete of an entry or transfer takes `FOR SHARE` on every account involved (old and new) in ascending `id` order, after the user row (C-2). This states explicitly that DP-09 covers updates and deletes as well as inserts.
>
> **Type and category on edit.** The rules for create apply to the new values: the category type matches the entry type (FR-TXN-02, enforced by DP-03), the category is the user's own or a system category, and the date is not later than the user's today (FR-TXN-08).

### 2.6 MD-3: transfer editing

**Proposed wording**

> **Editable transfer fields in v1.0:** amount, transfer date and description. The source and destination accounts cannot be changed by editing; the user deletes the transfer and creates a new one. An edit updates the transfer header and both legs (amount and date, DP-14) in one transaction, under `FOR SHARE` on both accounts in ascending `id` order (after the user row, C-2). Both accounts must be active (MD-2). The amount and date rules of creation apply (FR-TRF-07). Currency cannot change, because the accounts cannot.

### 2.7 MD-4: password-reset request rate limiting

**Proposed wording**

> **Reset request, request path.**
> (1) Validate the input.
> (2) Read-only check: sum the `reset_request` counter for the email's HMAC subject across key versions (ADR-0022 items 6 and 8). If the limit is reached, return **429 and write nothing**.
> (3) Otherwise, one atomic upsert increment under the current key, with the bounded sweep (ADR-0022 items 5 and 9). This happens for registered and unregistered emails alike (ADR-0011 rule 3).
> (4) Look up the user.
> (5) If the user exists, schedule the background task.
> (6) Commit through the helper and return the same 202 for every email.

- **Relevant decisions:** ADR-0007, ADR-0011 request-path step 2 ("check and update the per-email counter"), ADR-0022 items 5, 6, 8 and 9, and D2 §6 (`core.rate_limit`: read-only check, increment as a separate operation).
- **No ADR conflict.** This refines the order inside ADR-0011's step 2, and matches the sign-in rule (D2 §7.4) and the reset-completion rule (D3 §4.5). The background task is scheduled to run after the response, and it uses its own Session (ADR-0020 rule 11).

### 2.8 MD-5: registration currency

**Proposed wording**

> **Registration request.** Besides email, password and full name, the client may send:
> - `country`: an optional ISO 3166-1 alpha-2 code, case-insensitive on input;
> - `default_currency`: an optional currency code, the user's override.
>
> **Resolution order.**
> (1) If `default_currency` is present, it must pass the central currency validation (FR-CUR-03). Otherwise the result is 422. It is used as is.
> (2) Otherwise, if `country` is present and the configured country-to-currency mapping gives a currency that is on the allow-list, that currency is used.
> (3) Otherwise: **unresolved, owner decision required** (Q-1 below).
>
> The country is used only for this resolution and is **not stored** (D3 §14.2).
>
> **Preselection in the client.** For a client to preselect before submitting, it needs the suggestion first. One option is a public, read-only endpoint that returns the suggested currency for a country code. This would be a new endpoint, so it is listed as Q-2 and not assumed.

**Unresolved cases (not decided here):**
- `country` missing;
- `country` not a valid ISO 3166-1 code;
- a valid country with no entry in the mapping;
- a mapping entry whose currency is not on the allow-list. This one could instead be prevented at startup, like FR-CUR-02 (D3 F-02).

---

## 3. Impact analysis

None of these documents is changed by this proposal. The table shows what would need a change once the owner approves.

| Decision | SRS | D2 | D3 | ADRs |
|---|---|---|---|---|
| C-1 | None | §7.4 "Password change or reset" row describes one transaction (update with MD-1) | §11.4 ("reads the token row `FOR UPDATE` by `token_hash`"), §4.5 rule (a) ("the row read of section 11.4"), DP-08 wording ("on completion read the row `FOR UPDATE`") | **ADR-0005 rule 22** (lock order list gains the reset-token row); rule 24 (reset path) |
| C-2 | None | §7.2 step 5 ("takes row locks where an ADR requires them") | §11.1, §11.2 (DP-09), §11.3 (DP-15B), §7.4 (DP-15A rationale) | ADR-0005 rule 22, or a new ADR for a global lock order; ADR-0017 and ADR-0018 (deletion flows) |
| MD-1 | None | §7.1 ("Can a request have more than one transaction?"), §7.4 | §7.4 user deletion steps; §4.5 rules (a) and (b) (the lookup moves into a read transaction) | **ADR-0020** (rules 9 and 10: allowed multi-transaction requests); **ADR-0005 rule 24**; ADR-0021 unchanged |
| MD-2 | **FR-ACC-05** says only that archived accounts reject *new* transactions and transfers; the proposal also blocks edits and deletes. **FR-ACC-08** allows changing the account; the proposal limits this to the same currency. Both are stricter readings, so the owner should decide whether an SRS change request is needed. | None | DP-09 wording (inserts, updates and deletes) | None |
| MD-3 | FR-TRF-05 is satisfied; the SRS does not list editable fields | Q-02 (transfer legs in the API) remains a D5 decision | None (DP-14 unchanged) | None |
| MD-4 | SEC-AUTH-04 satisfied | None (consistent with §6 and §7.4) | None | ADR-0011 step 2: a clarification of order, no conflict |
| MD-5 | **FR-AUTH-01** lists email, password and full name only. Two optional fields go beyond its wording, so a change request may be needed (D3 F-01). | None | §14.3 F-01 and F-02 (would be partly resolved) | None |

**ADR work identified (not created):**
- an amendment to ADR-0005, for the global lock order and the rule 24 flow;
- an extension of ADR-0020, for credential operations outside transactions;
- possibly one ADR for "user row first" (C-2);
- the ADR-0022 extension already pending (D3 F-06).

---

## 4. Questions for the owner

| ID | Question | Options |
|---|---|---|
| Q-1 | Registration fallback when the country is missing, invalid or unmapped (MD-5) | For example: reject with 422 and require a currency; or a configured global default currency on the allow-list. **No option is assumed.** |
| Q-2 | Should the API offer a public endpoint that returns the suggested currency for a country (MD-5)? | Yes (a new endpoint, catalogued in D5), or no (the client holds its own copy of the mapping) |
| Q-3 | Are the stricter readings of FR-ACC-05 and FR-ACC-08 (MD-2) acceptable without an SRS change request? | Accept as an interpretation recorded in D4 and D5; or raise an SRS change request |
| Q-4 | Is a change request needed for FR-AUTH-01 (MD-5)? | Same choice as Q-3 |
| Q-5 | Should C-2 be fixed with "user row first" (recommended), or accepted and documented? | Fix (proposed); or accept that PostgreSQL aborts one of the two transactions, with an error code in D5 |
| Q-6 | Should repeated wrong current-password attempts on password change and account deletion be rate-limited? The SRS does not require it (SEC-AUTH-04 lists only sign-in and reset). | Not in v1.0 (no change); or an SRS change request. Raised for completeness only; nothing is proposed. |

---

## 5. Revised D4 scope

The scope keeps the 19 diagrams of v0.1 and the conventions of v0.1 section 2. Changes:
- every diagram that takes locks shows the auth lock order (C-1) and "user row first" (C-2);
- SD-12 and SD-17 add the concurrent-write case that C-2 fixes;
- the blocked diagrams become drawable once section 2 is approved.

| ID | Diagram | Change from v0.1 | Status after approval |
|---|---|---|---|
| SD-01 | Protected request lifecycle and error paths | — | Drawable |
| SD-02 | Application startup | Adds mapping validation if Q-1 or F-02 settles it | Drawable (mapping step depends on F-02) |
| SD-03 | Registration | Adds the MD-5 resolution steps | Drawable except the fallback branch, which waits for Q-1 |
| SD-04 | Sign-in | — | Drawable |
| SD-05 | Sign-in racing a password change | Password change follows MD-1 (hash re-check in its locked transaction) | Drawable |
| SD-06 | Token refresh and rotation | — | Drawable |
| SD-07 | Refresh-token reuse and concurrent refresh | — | Drawable |
| SD-08 | Sign-out | — | Drawable |
| SD-09 | Password change | MD-1 three-step flow; lock order C-1 | Drawable |
| SD-10 | Password-reset request and background delivery | MD-4 check, then increment | Drawable |
| SD-11 | Password-reset completion | Unlocked lookup, read transaction with the check, hashing outside, then user lock → token lock and revalidation (C-1, MD-1) | Drawable |
| SD-12 | Account deletion | MD-1 flow; adds a concurrent financial write waiting on the user row (C-2) | Drawable |
| SD-13 | Create a transaction | User `FOR KEY SHARE` first (C-2), then account `FOR SHARE` | Drawable |
| SD-14 | Edit and delete a transaction | MD-2 rules, including the account move and the same-currency check | Drawable |
| SD-15 | Create a transfer | User first (C-2), then both accounts in `id` order | Drawable |
| SD-16 | Edit and delete a transfer | MD-3 fields; MD-2 active-account rule | Drawable |
| SD-17 | Archive versus a concurrent write; account deletion | Lock order C-2 | Drawable |
| SD-18 | Delete a category with reassignment | User `FOR KEY SHARE` first (C-2), then the category `FOR UPDATE` (DP-15B) | Drawable |
| SD-19 | Dashboard | — | Drawable |

v0.1 section 4 (exclusions) is unchanged.

**Next step.** The owner approves, changes or defers each decision in section 2 and answers Q-1 to Q-6. Then D4 v0.1 is drafted in `docs/architecture/04-runtime-scenarios.md`. Decisions that touch accepted ADRs are listed for new ADRs, and none is created until the owner says so.
