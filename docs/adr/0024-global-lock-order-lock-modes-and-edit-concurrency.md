# ADR-0024: Global lock order, lock modes and edit concurrency

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Complements | ADR-0005 (rule 22; rule 15 for a vanished family), ADR-0006, ADR-0016, ADR-0018 (item 4), ADR-0020 (rule 3) |
| Records | DP-09 (as refined by MD-2, OD-4 and OD-5), DP-15A, DP-15B (as revised by C-2, C-3 and OD-6), DP-16 (OD-7) |
| Source AD | D4 scope v0.7 (approved 2026-12-13): C-1, C-2, the lock parts of MD-2 and MD-3, U-2, U-3. D4 v0.2 (approved 2026-12-13): owner decisions OD-1 to OD-7, and OD-9 items N-4 and N-12. D3 v0.7: DP-09, DP-15A, DP-15B. D4 follow-up governance report v0.4 (approved): NA-1, G-4, AM-1, AM-2, AM-3, AM-4, AM-11, AM-12. Owner decisions on the review of this ADR, 2026-12-13: Q-1 (budget edits), Q-3 (retry), Q-4 (binding until D2 v0.7 and D3 v0.8), Q-5 (rule 15 in this header). |

## Context

ADR-0005 rule 22 orders only two locks: the user row (for password change and sign-in), then the token-family row. D3 added further row locks (DP-09 on accounts, DP-15A on user deletion, DP-15B on category deletion) without a global order. The D4 review then reproduced the following failures on PostgreSQL 16.15 with real concurrent sessions:

- a transaction insert racing a user deletion deadlocked (scope v0.7 §2.2);
- two category deletions naming each other as replacement deadlocked, and writes that pointed at a category being deleted failed with raw foreign-key violations (scope v0.7 §2.2a, CD-1 to CD-7);
- an edit validated against an unlocked read could leave an entry edited inside an archived account, or fail with a raw foreign-key violation; a transfer edit racing a delete committed as success with 0 rows; two transfer edits deadlocked (decision report, N-5);
- an account deletion racing a create failed with a raw foreign-key violation instead of the service's 409 (decision report, N-8 (b)).

The owner approved the lock rules C-1, C-2 and C-3 (scope v0.7) and the decisions OD-1 to OD-7 and OD-9 (D4 v0.2 §6.1). The governance report v0.4 then settled who takes the user lock (G-4), how that relates to ADR-0006 and ADR-0016 (AM-1) and how ADR-0005 rule 22 is read (AM-2). D2 §7.2 step 5 says repositories take row locks "where an ADR requires them", so these locks need an ADR before coding (R-D2-12).

This ADR records the lock order, the lock modes and the edit-concurrency rules, and the four storage decisions about locks that D3 made (DP-09, DP-15A, DP-15B, DP-16). The category-deletion flow that uses the DP-15B locks is recorded in ADR-0026. The credential flows that use the user `FOR UPDATE` lock are recorded in ADR-0025.

**Terminology.** In this ADR, **user deletion** means deleting a user's own account and all their data (FR-AUTH-08; called "account deletion" in D4 C-1, MD-1 and SD-12). **Financial-account deletion** means deleting one of the user's accounts (FR-ACC-06; called "account deletion" in OD-7, DP-16 and SD-17b).

## Decision

**1. Global lock order (C-1)**

When an operation takes more than one of the locks below, it takes them in this order and never in another:

1. the **user row**;
2. **auth rows** of that user: first the reset-token row, then token-family rows. Refresh-token rows are read only after their family lock (ADR-0005 rule 13);
3. **financial rows** of that user, in three steps:
   - (a) **categories**: every category the operation locks, in ascending `id` order;
   - (b) **accounts**, in ascending `id` order;
   - (c) the **existing rows being changed** (ledger entries, transfers, budgets), by the operation's own statements.

Category locks are always taken before any account lock and before any existing ledger-entry or budget row is locked.

**Only the locks an operation needs.** An operation never takes a lock just to follow the order. When an operation needs both a user lock and a reset-token or family lock, the user lock comes first.

**One row per locking statement.** Where an operation locks more than one row of the same table, it issues one single-row locking statement per row, in ascending `id` order. It never locks several rows with one statement (for example `WHERE id IN (…)`), because the order in which PostgreSQL locks rows inside one statement is not guaranteed (C-3, OD-5). A statement that returns 0 rows still takes its turn in the order.

**2. Lock order is not lock mode (C-1, with C-2, C-3, MD-2, MD-3, OD-1, OD-4, OD-7)**

| Operation | User row | Then |
|---|---|---|
| Sign-in, success transaction (ADR-0005 rule 25) | `FOR SHARE` | Insert the family and its first token |
| Password change, password-reset completion, user deletion (ADR-0025) | `FOR UPDATE` | Reset-token row `FOR UPDATE` where needed; then families (revocation) or the cascade |
| Profile update | The `UPDATE` of the user row itself is the first lock (PostgreSQL takes it implicitly) | — |
| Reset-token issuance, background task (ADR-0028) | `FOR KEY SHARE` | Upsert the reset-token row |
| Ordinary write to user data (item 4) | `FOR KEY SHARE` | Financial rows as in item 1 |
| Transaction or budget write that sets a category reference (create, or an edit whose request contains `category_id`) | `FOR KEY SHARE` | That category `FOR KEY SHARE` (item 5); then accounts `FOR SHARE` where item 6 requires; then the row |
| Transaction or budget edit that keeps its category | `FOR KEY SHARE` | No category lock; accounts `FOR SHARE` where item 6 requires; then the row |
| Transaction edit | `FOR KEY SHARE` | As the two rows above; then the entry `FOR UPDATE`, **last** (item 8) |
| Budget edit | `FOR KEY SHARE` | The category `FOR KEY SHARE` if the request contains `category_id` (item 5); then the budget `FOR UPDATE`, **last** (item 10) |
| Transfer create | `FOR KEY SHARE` | Both accounts `FOR SHARE` (item 6) |
| Transfer edit | `FOR KEY SHARE` | Both accounts `FOR SHARE` (item 6); then the transfer header `FOR UPDATE` (item 9) |
| Category deletion | `FOR KEY SHARE` | Category locks of item 5 (DP-15B); the flow is in ADR-0026 |
| Financial-account deletion | `FOR KEY SHARE` | The account `FOR UPDATE` (item 7, DP-16) |
| Refresh, sign-out | **None.** They take only the family row lock (ADR-0005 rules 13, 15, 23) | — |

**Reading of ADR-0005 rule 22 (AM-2).** Rule 22 states the order of the user lock and the family lock for the flows it names. It is not an exclusive list of the flows that may lock the user row. ADR-0005 stays in force unchanged. This ADR adds the other locks to the same order: the reset-token row between the user row and the families, and the financial rows after them.

**3. Mode compatibility relied on (C-2)**

- `FOR KEY SHARE` does not conflict with another `FOR KEY SHARE` or with `FOR SHARE`. Two ordinary writes by the same user therefore run concurrently, and a write does not block sign-in.
- `FOR KEY SHARE` conflicts with `FOR UPDATE`. An ordinary write therefore waits for an in-progress user deletion, password change or reset completion of the same user, and they wait for it.
- Account `FOR SHARE` conflicts with the row lock taken by archiving, unarchiving, renaming or changing the currency of the account, and with financial-account deletion `FOR UPDATE`. Under `READ COMMITTED`, a writer that waited sees the committed state (D3 §11.2).

**4. The user row first on every write to user data (C-2, G-4, AM-1, AM-3)**

- **Write routes** are the routes that create, change or delete accounts, transactions, transfers, categories or budgets (AM-3). The `auth` flows (profile update, password change, user deletion, sign-out, refresh, registration and password reset) are not write routes in this sense. They follow their own rules (ADR-0005, ADR-0025, ADR-0028).
- **Write routes use the write-specific `current_user`** in `auth.dependencies`. Its user query is `SELECT … FOR KEY SHARE` on the user row. That query is the first SQL statement of the request's transaction, which autobegins there (ADR-0020 rule 3). No relevant row lock is acquired before it.
- **Read-only routes** use the plain read of the user and take no user lock.
- **One authentication and user-loading path with two lock modes (AM-1).** The write-specific `current_user` verifies the access token exactly as ADR-0005 rule 4 requires, loads the user through `auth.repository` and builds the `UserContext` (ADR-0016). It differs only in the lock mode of its user query. ADR-0006 ("one FastAPI dependency, `current_user`") and ADR-0016 rule 2 (`current_user` lives in `auth`) remain valid and are complemented, not superseded.
- **Feature services do not lock the user row** and never take a second user lock. The lock stays inside `auth`, so ADR-0019 exception E6 is unchanged.
- **The user is gone (N-4).** If the user query returns 0 rows, for example because a user deletion committed while the request waited for the lock, the request returns **401** with the same body as `current_user` finding no user. Nothing is written.
- **Complement to ADR-0020 rule 3.** Rule 3 says the row locks required by ADR-0005 are taken later, by explicit statements. The C-2 lock is not an ADR-0005 lock. On write routes, the statement that autobegins the transaction is itself this locking statement.
- **Where D4 draws the lock.** D4 v0.2 SD-13 to SD-18 draw `SELECT user FOR KEY SHARE` inside the feature service. The order is the same. This ADR is the binding source for who takes the lock (AM-4); D4 is not revised for it.

**5. Category locks (C-3, OD-6; records DP-15B as revised)**

- **A write that sets a category reference** (transaction create, budget create, or an edit whose request contains `category_id`, even with the current value; see ADR-0027) locks that category with one statement, after the user row and before any account lock or row write:

  `SELECT … FROM categories WHERE id = :id AND (user_id = :requester OR user_id IS NULL) FOR KEY SHARE`

  0 rows means the category is missing, belongs to another user or was deleted meanwhile. The write then fails with the normal "category not found" error (code in D5), never with a raw foreign-key violation.
- **An edit that keeps its category** takes no category lock, because its foreign key does not change.
- **Category deletion** locks, after the user row:
  - **without a replacement:** the category to delete, with `SELECT … FROM categories WHERE id = :x AND user_id = :requester FOR UPDATE` (0 rows gives 404);
  - **with a replacement:** after the same-category rejection of ADR-0026, both categories, each by its own single-row statement, in ascending `id` order. The category to delete uses `WHERE id = :x AND user_id = :requester FOR UPDATE`. The replacement uses `WHERE id = :y AND (user_id = :requester OR user_id IS NULL) FOR KEY SHARE`.
- PostgreSQL locks only the rows a statement returns after its filter. A system category is therefore never locked `FOR UPDATE`, and another user's category is never locked at all.

**6. Account locks (DP-09 as refined by MD-2, OD-5)**

- **Transaction create and edit:** `FOR SHARE` on the **resulting** account only, by `id` and requester. That is the one account that must be active. A source account that a move leaves is not locked.
- **Transfer create and edit:** both accounts `FOR SHARE`, by two separate single-row statements in ascending `id` order. Two transfers in opposite directions therefore lock the same two accounts in the same order.
- **Deleting a transaction or a transfer:** no account state check and no account lock.
- Archiving, unarchiving, renaming and changing the currency update the account row and so conflict with `FOR SHARE` (item 3).

**7. Financial-account deletion (OD-7; records DP-16)**

After the user `FOR KEY SHARE` lock:

1. `SELECT … FROM accounts WHERE id = :id AND user_id = :requester FOR UPDATE`. 0 rows gives 404.
2. The in-use check (does the account have entries or transfers?). While the lock is held, no entry, transfer or move-in can reach the account, because each of them needs `FOR SHARE` on it (item 6). The check is therefore authoritative. In use gives 409 (code in D5).
3. `DELETE` the account and commit.

The `NO ACTION` foreign keys remain the database backstop (D3 §7.2, T-DEL-3).

**8. Transaction edits (OD-1, OD-2, OD-3)**

Inside one helper transaction (ADR-0020 rule 4), after the user lock of item 4:

1. Read the entry by `id` and requester, income or expense only, **without a lock**. Not found gives 404.
2. If the request contains `category_id`: lock that category as in item 5.
3. Lock the **resulting** account `FOR SHARE` (item 6). The resulting account is the request's `account_id` if present, otherwise the account from step 1. Not found gives the not-found error (code in D5).
4. Lock the entry `SELECT … FOR UPDATE` by `id` and requester, **last**, and refresh the loaded object from it. 0 rows (deleted concurrently) gives 404 with nothing written.
5. **Re-check** against the locked row each validation field that the request did **not** supply:
   - `account_id` absent: the locked row's account must equal the account read in step 1;
   - `kind` absent: the locked row's kind must equal the kind read in step 1;
   - a field that the request supplies may intentionally replace the current value and is not compared;
   - the resulting currency must equal the resulting account's currency.

   A concurrent change to a validation field the request did not supply gives **409** (code in D5), with nothing written.
6. Validate on the locked state: the resulting account is active and, for a move, has the same currency (MD-2; requirements-change register RC-01); the category type equals the resulting kind (FR-TXN-02, DP-03); the date is not later than the user's today (FR-TXN-08).
7. Write only the changed columns (ADR-0027) and commit.

- **The category is not a re-checked field.** A concurrent category deletion may have reassigned the entry to another category of the same type (ADR-0026). That keeps the row valid (DP-03), so comparing it would turn a safe race into a needless 409.
- **Same-field concurrent edits (OD-2).** Fields the request supplies, and all non-validation fields (amount, date, description, notes) and the category, follow **last-writer-wins** in v1.0. Optimistic concurrency with an ETag and `If-Match` is kept as a possible future improvement for D5.
- **No automatic retry (OD-3, confirmed by owner decision Q-3).** A failed re-check returns 409 to the client. The server does not retry the use case.

**9. Transfer edits and deletes (OD-4, MD-3)**

Edit, after the user lock of item 4:

1. Read the transfer by `id` and requester without a lock. It gives the two account IDs, which cannot change (MD-3). Not found gives 404.
2. Lock both accounts as in item 6. Either archived gives the archived-account error (code in D5).
3. Lock the transfer header `SELECT … FOR UPDATE` by `id` and requester, **after both accounts**. 0 rows (deleted concurrently) gives 404 with nothing written.
4. Apply the date and amount rules of creation (FR-TRF-07).
5. Write in this fixed order: `UPDATE` the header, then the out leg, then the in leg. **Each statement must affect exactly one row.** Otherwise the helper rolls back and the request fails with a generic 500, logged as an invariant breach.
6. Commit.

No re-check of the accounts is needed, because they cannot change. Edits and deletes of one transfer serialise on the header row.

Delete: `DELETE` the header by `id` and requester. The legs are removed by `ON DELETE CASCADE`. No account lock is taken. 0 rows gives 404.

**10. Budget edits and other existing rows (budget edits: owner decision Q-1)**

**Budget edit.** Inside one helper transaction, after the user lock of item 4:

1. If the request contains `category_id`: lock that category `FOR KEY SHARE` as in item 5. 0 rows gives "category not found" (code in D5).
2. Lock the budget `SELECT … FOR UPDATE` by `id` and requester, **last**, refreshing the loaded object from it (ADR-0027 item 3). 0 rows (missing, another user's, or deleted concurrently) gives 404 with nothing written. No unlocked read is needed before this step: a budget has no account to lock, and the category lock depends only on the request.
3. **Revalidate** the resulting budget, that is the locked row overlaid with the request's fields, against the rules the requirements give and nothing else:
   - the category is an expense category (FR-BUD-01; also proved by the database, DP-03) and the user's own or a system category (ADR-0017 rule 5). A category the request supplies was checked under its lock in step 1;
   - the currency is a supported currency (FR-BUD-01, FR-CUR-03);
   - the month is a calendar month, stored as its first day (FR-BUD-01, D3 C-11);
   - the amount is strictly positive (FR-BUD-01).
4. Write only the changed columns (ADR-0027). Uniqueness per user, category, currency and month (FR-BUD-02) is decided by the unique index, which gives 409 (D3 §11.1).
5. Commit.

- **No concurrent-modification 409 for budgets.** Every check in step 3 uses the locked row or a locked category, never a value read before the lock, so there is nothing stale to compare. A stored category that the request does not supply may have been reassigned by a concurrent category deletion; reassignment keeps the expense type (ADR-0026), so the budget stays valid, as in item 8.
- Fields the request supplies, and same-field concurrent edits, follow last-writer-wins, as for transactions (OD-2). The server does not retry (OD-3).
- The order is user, category, then the budget row, so it follows item 1. A category deletion holds its categories and then waits for budget rows; a budget edit never waits for a category the deletion holds while holding a budget row the deletion needs, because the edit takes its category lock before its row lock.

**Budget delete** is a `DELETE` by `id` and requester, with no category lock. 0 rows gives 404.

**Other existing rows.** Deleting a transaction is a `DELETE` by `id` and requester, income or expense only, with no account lock (0 rows gives 404). The remaining updates (for example renaming an account or a category, archiving or unarchiving an account, a profile update) take the row lock through their own `UPDATE` statement at step 3(c) of item 1, and write only their changed columns (ADR-0027).

**11. User deletion lock (records DP-15A)**

User deletion locks the user row `FOR UPDATE` first, in the locked transaction of ADR-0025. A concurrent sign-in (`FOR SHARE`), password change (`FOR UPDATE`) or ordinary write (`FOR KEY SHARE`) waits for the deletion, so the outcome is deterministic.

**12. A token family that vanishes (N-12; complements ADR-0005 rule 15)**

If the family row is gone between the refresh-token lookup (rule 15 (a)) and the family lock (rule 15 (b)), because the user was deleted, the request returns 401 and writes nothing. This matches ADR-0021 item 4 (iv).

**13. Deadlocks (U-2)**

The lock order removes every deadlock found so far, but it is not a proof that none can occur. PostgreSQL detects any remaining deadlock and aborts one transaction (SQLSTATE 40P01). How that error is reported is deferred to D5 (error code), and whether any operation retries after it remains deferred to D6 (retry policy; owner decision Q-3). Until then, SD-01 shows it as a generic 500.

**14. Tests (inputs to D8)**

All run against real PostgreSQL with separate connections and forced interleavings, in the real-commit group (ADR-0013, ADR-0021 item 8):

- **T-LOCK-1 to T-LOCK-7** (scope v0.7 §2.2): user deletion racing each kind of write; two writes by the same user run concurrently; reset completion racing a password change and a user deletion.
- **T-LOCK-8** (AM-12): a statement log shows that, for every write route, the first statement is the user `FOR KEY SHARE`; that no read-only route locks the user row; and that no service takes a second user lock.
- **T-CAT-12, T-CAT-13** (lock statements and predicates; the rest of T-CAT is listed in ADR-0026).
- **Budget edits (item 10):** the existing budget races T-CAT-4 to T-CAT-6 and T-LOCK-7 apply. Further tests for the budget row lock (for example an edit racing a delete of the same budget) are defined and named in D8.
- **T-EDIT-1 to T-EDIT-9, T-TRF-E1 to T-TRF-E4, T-TRF-L1, T-TRF-L2, T-ACC-DEL-1** (D4 v0.2 §6.4), and **T-DEL-3** (D3 §7.2).
- The evidence came from a minimal schema with the relevant D3 keys. Every one of these tests is re-run on the real D3 schema in Phase 3 (U-3).

### Records: storage decisions recorded by this ADR

Each D3 storage decision below is recorded here and in no other ADR. Revised decisions are recorded in their revised form, with the approving decision cited (governance report v0.4 §9.2 rule 4). D3 v0.8 aligns its own wording (R-D3-04, R-D3-06, R-D3-08) and adds a "Recorded in" column (R-D3-13).

| ID | Decision as recorded | D3 section | Text status |
|---|---|---|---|
| DP-09 | Writes of entries or transfers lock account rows `FOR SHARE`. Transaction create and edit lock only the **resulting** account; transfer create and edit lock both accounts, each by its own statement, in ascending `id` order; deletes take no account lock (item 6). | §11.2, §13 | Approved DP-09 ("`FOR SHARE` on account rows when writing entries or transfers; transfers lock accounts in `id` order"), refined by MD-2 (resulting account only; no lock on delete), OD-4 and OD-5 (one statement per account). Not reversed. |
| DP-15A | User deletion locks the user row `FOR UPDATE` first (item 11). | §7.4, §13 | Unchanged. |
| DP-15B | Category deletion locks after the user row `FOR KEY SHARE`. Without a replacement: the deleted category `FOR UPDATE`, requester-scoped. With a replacement: after the same-category rejection, the deleted category `FOR UPDATE` (requester-scoped) and the replacement `FOR KEY SHARE` (requester or system), one statement each, in ascending `id` order (item 5). | §11.3, §13 | Approved DP-15B ("locks the category row `FOR UPDATE` first") **revised** by C-2 (user first), C-3 (both categories, ascending `id`, one statement each) and OD-6 (requester-scoped predicates). |
| DP-16 | Financial-account deletion locks the account `FOR UPDATE` (requester-scoped) after the user `FOR KEY SHARE` and before the in-use check; the `NO ACTION` keys remain a backstop (item 7). | §7.2, §11.2, §13 (added in D3 v0.8) | New. Approved as "proposed DP-16" by OD-7; identifier confirmed by AM-11. |

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| No global order; each flow orders its own locks | Reproduced deadlocks: transaction insert against user deletion (C-2 evidence) and two mutual category deletions (CD-5). |
| Feature services lock the user row through a narrow `auth` function (G-4 option b) | Contradicts ADR-0019 E6 ("`auth` is called by no other service"), which would have to be superseded. |
| A `core.db` operation that locks the `users` row by table name (G-4 option c) | Contradicts D2 §6: `core` knows no feature. |
| Lock the existing row first, then validate (N-5 option A) | Reverses the C-1 order and deadlocked with a category deletion (N5-A1) and with an account deletion (N5-A2). |
| Optimistic version column with `If-Match` (N-5 option C) | Needs a D3 schema change, and validation must still be repeated under the account lock. Kept as a possible D5 feature (OD-2). |
| `SERIALIZABLE` isolation for edits (N-5 option D) | Serialisation failures and retries on many paths; ADR-0005 rejected this style for refresh. |
| Automatic retry after a failed re-check (N-5 option E) | Needs a second transaction per request, which ADR-0020 allows only where an ADR requires it. Not in v1.0 (OD-3). |
| One locking statement for several rows (`WHERE id IN (…)`) | The lock order inside one statement depends on the plan, not on a guarantee (C-3, N-7). |
| Category lock filtered by `id` only | Locks system categories `FOR UPDATE` and other users' categories before the re-check rejects them (N-8 (a) evidence). |
| No explicit lock on financial-account deletion | A racing create makes the `DELETE` fail with a raw foreign-key violation (23503) instead of the service's 409 (N-8 (b) evidence). |
| Record the lock DPs in a separate "data-integrity row locks" ADR | Considered in governance report v0.4 §9.4. Not chosen: the D4 decisions revise exactly these DPs, and one text is easier to keep consistent. |

## Consequences

- Every deadlock and raw constraint error found in the D4 review is removed by design. Concurrent writes by the same user still run in parallel (T-LOCK-5).
- Write routes hold the user `FOR KEY SHARE` lock from authentication to commit. It waits only for an in-progress password change, reset completion or user deletion of the same user. A request that then fails body validation (422) has taken and released the lock, which is harmless (G-4).
- An edit costs one extra locking statement, and a transfer write one extra round trip. A client can receive 409 when another request changed a validation field concurrently; it must retry itself.
- Correct behaviour depends on every use case following the order. Statement-log tests (T-LOCK-8, T-CAT-12, T-TRF-L1, T-TRF-E4) and the race tests enforce it.
- **Not decided here:** the concurrency rule and lock ordering for budget copy (FR-BUD-06). A copy creates several budgets in one operation and may involve several categories, so the single-budget edit sequence in item 10 does not cover it, and its lock sequence has not been decided; the deadlock error code and retry policy (item 13, U-2; Q-3); every error and status code marked "code in D5".
- **Budget-copy follow-up (D5 with D6):** D5 defines the budget-copy API (request and response) together with the locking and persistence design in D6, and the owner decides its lock sequence. Until then this ADR sets no lock sequence for budget copy.
- **Follow-up wording, no decision reversed:** D2 v0.7 (R-D2-07, R-D2-10, R-D2-12, R-D2-14); D3 v0.8 (R-D3-04, R-D3-06, R-D3-08, R-D3-09, R-D3-13). Until D3 v0.8, D3 still shows the earlier DP-09 and DP-15B wording and has no DP-16. Once accepted, this ADR is binding until D2 v0.7 and D3 v0.8 incorporate these changes; D2 and D3 are not modified now (owner decision Q-4).

## Related Requirements

FR-ACC-03, FR-ACC-05, FR-ACC-06, FR-ACC-08, FR-TXN-02, FR-TXN-04, FR-TRF-02, FR-TRF-05, FR-TRF-07, FR-CAT-02, FR-CAT-05, FR-BUD-01, FR-BUD-02, FR-BUD-03, FR-CUR-03, FR-AUTH-04, FR-AUTH-07, FR-AUTH-08, FR-AUTH-09, SEC-AUTHZ-01, SEC-AUTHZ-02, SEC-DATA-07, NFR-REL-01, NFR-REL-02; requirements-change register RC-01 (FR-ACC-05, FR-ACC-08 changes); ADR-0001, ADR-0005, ADR-0006, ADR-0013, ADR-0016, ADR-0017, ADR-0018, ADR-0019, ADR-0020, ADR-0021, ADR-0025, ADR-0026, ADR-0027, ADR-0028.
