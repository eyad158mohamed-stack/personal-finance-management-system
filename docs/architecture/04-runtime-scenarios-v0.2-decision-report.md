# D4 v0.1 open items: technical decision report

| Field | Value |
|---|---|
| Document | Investigation and proposed resolution of the open items N-1 to N-13 recorded in D4 v0.1 (`04-runtime-scenarios.md` §6.1) |
| Version | 0.1 (proposal for owner approval) |
| Date | 2026-12-13 |
| Status | **Proposal.** Nothing below is applied. D4 v0.2 will be produced only after the owner approves the decisions in section 4. No approved document or ADR was changed, and no ADR was created. |
| Baseline | SRS v0.3; D1 v0.2; D2 v0.6; D3 v0.7; D4 scope v0.7 (approved); D4 v0.1; ADR-0000 to ADR-0022 |
| Evidence | PostgreSQL 16.15, real concurrent sessions. Scripts and raw output in the project files at `work/d4-lock-tests/` (`schema.sql`, `h.py`, `n5.py`, `n7.py`, `n8b.py`, `n13.py` and their `.out` files). SQLAlchemy 2.1.10 with psycopg 3.3.10 for N-13. |

---

## 1. Summary

| ID | Topic | Recommendation | Changes an approved decision? |
|---|---|---|---|
| N-5 | Concurrent transaction and transfer edits | **Option B:** keep the C-1 order; after the category and account locks, lock the existing row `FOR UPDATE` **last**, re-read it, and re-check the fields the validation depended on. A mismatch rolls back with a conflict error. Transfers: lock the header `FOR UPDATE` after both accounts, then update header, out leg and in leg in that fixed order. | Refines C-1 step 3(c) and MD-2 (a new re-check rule). Needs approval. |
| N-7 | Transfer account locks | Separate single-row statements in ascending `id` order, as an implementation rule for consistency with C-3. Not needed for correctness today (all transfer account locks are `FOR SHARE`). | Clarifies D3 DP-09 wording. Needs approval. |
| N-8 (a) | Deleted-category lock | The `FOR UPDATE` statement is filtered by `id` **and** `user_id = requester`. The replacement `FOR KEY SHARE` statement is filtered by `id` **and** (requester **or** system). | Clarifies C-3 step 2. Needs approval. |
| N-8 (b) | Account deletion lock | Lock the account `FOR UPDATE` (requester-scoped) after the user lock, then run the in-use check, then delete. | New lock rule (like DP-15A and DP-15B). Needs approval. |
| N-13 | Changed-columns-only updates | Implementation rule plus tests: row re-read under `FOR UPDATE` with `populate_existing`, assign only `exclude_unset` request fields, ORM unit of work; `merge` and full-row writes forbidden. | No approved decision changes. Implementation rule for D6, tests for D8. |
| N-1 | Hashing in registration | Hash before the first SQL statement; no pre-check of email uniqueness. | No. Fold into the planned ADR-0020 extension. |
| N-2 | Sign-in hash changed after verification | 401, no S1 increment. | No. Clarification for the planned ADR-0005/0020 work. |
| N-3 | Reset task: user gone; commit before send | User gone: roll back, no token, no email, safe log event. Commit the token, then send. | No. Fold into the planned ADR-0011 clarification. |
| N-4 | Write whose user was deleted while it waited | 401, the same response as `current_user` finding no user. | No. D5 confirms the code. |
| N-6 | Schema 422 and reset-completion counters | Confirm: schema rejections are not counted. Schema checks only shape; the password policy runs in the service, so a policy failure is counted. | No. D5 implementation rule. |
| N-9 | Sign-out with unknown, used or expired token | Same success response for every token; revoke the family whenever the token row exists. | No. D5 decision. |
| N-10 | MD-4 step order versus ADR-0016 | Follow ADR-0016 (router schedules after the service commit). Wording note only. | No. |
| N-11 | Startup database check; blocklist loading | No database connection required at startup; readiness through the health endpoint. Load and validate the PWD-05 blocklist at startup, fail fast. | No. D6 and D7 decisions. |
| N-12 | Family gone between lookup and lock | 401, nothing written. | No. Clarification for the planned ADR-0005 amendment. |

---

## 2. Critical items

### N-5: Concurrent transaction and transfer edits

#### Problem

In D4 v0.1, an edit reads the existing row **without a lock**, takes its category and account locks (C-1 puts these before the row), and then runs `UPDATE`. The validation (archived state, same currency, category type) uses values from the unlocked read. If another transaction changes the row between the read and the `UPDATE`, the validation was done against stale state. Two reproduced failures:

| Case | Race | Result under the v0.1 flow |
|---|---|---|
| N5-1 | E1 edits the amount of e1 (in account 1). Meanwhile E2 moves e1 to account 2 and commits, and AR archives account 2. E1 then checks account 1 (still active) and updates. | **Invariant violated:** e1 is edited while it stays in archived account 2. MD-2 prohibits this. Final row: account 2 (archived), amount 111. |
| N5-2 | E1 changes e1's category to 20 (expense), validated against the stale kind `expense`. Meanwhile E2 changes e1 to kind `income`, category 30. | E1's `UPDATE` fails with a **raw foreign-key violation** (`(category_id, kind)`, DP-03). The database stopped the corruption, but the user gets a 500-class failure instead of a domain error. |

Other observations:
- **Lost updates.** With changed-columns-only updates (N-13), two edits of different fields merge (N5-B5: amount and description both kept). Two edits of the same field are last-writer-wins.
- **Transfers.** Accounts cannot change (MD-3), so the unlocked read of the two account IDs cannot be stale. Two hazards remain:
  - a concurrent transfer delete makes the edit's `UPDATE` statements affect **0 rows and still commit as success** (T2);
  - two edits that update the legs in different orders **deadlock** (T1b).

#### Alternatives

| Option | Description | Evidence | Trade-offs |
|---|---|---|---|
| A. Lock the row first | `SELECT … FOR UPDATE` on the entry before category and account locks, then validate against the locked row. | **Deadlocks** (40P01): with a category deletion when the request names the category being deleted (N5-A1), and with an account deletion that reaches the entry through its foreign-key check (N5-A2). | Simple validation, but it **reverses the approved C-1 order** (rows last) and reintroduces the deadlock class that C-1 and C-3 removed. Rejected. |
| **B. C-1 locks, then lock the row last and re-check (recommended)** | Unlocked read → user `FOR KEY SHARE` → category `FOR KEY SHARE` if the request sets one → resulting account `FOR SHARE` → **row `FOR UPDATE`, re-read** → re-check → `UPDATE` changed columns → commit. | N5-B1: stale account detected, 409, nothing written. N5-B2: stale kind detected, 409, no raw FK error. N5-B3a/b: edit keeping its category racing a deletion, both orders: both succeed and the entry is reassigned with the new amount (T-CAT-3 preserved). N5-B4: the request names the category being deleted: no deadlock, clean "category not found". N5-B5: different fields merge. N5-B6: move racing account deletion, both orders: no deadlock. | Keeps the approved order, **no new deadlock**. Costs one extra locking `SELECT`. A concurrent change to a validation field gives a conflict error, so the client must retry. |
| C. Optimistic version column | Add `version` to `ledger_entries` (SQLAlchemy `version_id_col`); `UPDATE … WHERE version = :v`, 0 rows → 409. | Not run; standard technique. | Detects **every** concurrent change, including same-field last-writer-wins. Needs a **D3 schema change**. Validation still has to be repeated under the account lock, so it does not replace B's locks. Could later back an `If-Match` API (D5). |
| D. `SERIALIZABLE` for edits | Let PostgreSQL detect conflicts. | Not run. | Serialisation failures and retries on many paths; ADR-0005 already rejected this style for refresh. Rejected. |
| E. Option B with an automatic retry | As B, but on a mismatch the service rolls back and re-runs the use case once. | Not run. | Hides rare conflicts from the client, but needs a second transaction per request, which ADR-0020 allows only where an ADR requires it. Recommend not in v1.0. |

#### Recommended resolution: transaction edits (Option B)

Lock and check order, inside the single helper transaction:

1. Unlocked, user-scoped read of the entry (income or expense only). Not found → 404.
2. User `FOR KEY SHARE` (C-2).
3. If the request **contains** `category_id` (even with the current value): that category `FOR KEY SHARE`, requester-scoped (own or system). 0 rows → "category not found" (C-3).
4. Resulting account `FOR SHARE`, requester-scoped (MD-2). The resulting account is the request's `account_id` if present, otherwise the account from step 1.
5. **New:** `SELECT … FOR UPDATE` on the entry by `id` and `user_id`, refreshing the loaded object. Not found → 404 (deleted concurrently).
6. **New: re-check against the locked row:**
   - if the request does not contain `account_id`: the locked row's account must equal the account locked in step 4;
   - if the request does not contain `kind`: the locked row's kind must equal the kind read in step 1;
   - the locked row's currency must equal the resulting account's currency.

   Any mismatch → roll back, **conflict error** (409, code in D5). Nothing is written.
7. Validation on the locked state: account active; same currency for a move; resulting category type equals resulting kind; date not later than the user's today.
8. `UPDATE` of the changed columns only (N-13); commit.

**Why `category_id` is deliberately not compared in step 6.** A category deletion may have reassigned the entry from X to Y meanwhile. Reassignment keeps the type (C-3 re-check), and category types never change (FR-CAT-03). So when the request changes neither kind nor category, the stored pair stays valid (DP-03). Comparing it would turn the safe CD-2 race into a needless 409 and break T-CAT-3.

**Why this cannot deadlock.** Every participant takes locks in the C-1 order: user, category, account, row. The row lock is the last lock the edit takes. A category deletion holds the category and then waits for rows. An account deletion (N-8 b) holds the account and does not wait for rows it does not already see. Neither of them waits on anything the edit holds while the edit waits on them. Reproduced: N5-B3a/b, B4, B6.

**Same-field concurrent edits.** These stay last-writer-wins in v1.0. No financial invariant is affected: balances are computed on read (ADR-0003), and every validated field is re-checked under the locks. Detecting stale clients needs option C plus `If-Match`. Recommendation: defer to D5 as an optional API feature, so this is the **owner's choice**.

#### Recommended resolution: transfer edits

1. Unlocked, user-scoped read of the transfer (gives the two account IDs, which are immutable). Not found → 404.
2. User `FOR KEY SHARE`.
3. Both accounts `FOR SHARE`, one statement each, ascending `id` (N-7). Either archived → error.
4. **New:** `SELECT … FOR UPDATE` on the transfer header by `id` and `user_id`. 0 rows → 404, nothing written (fixes T2; T2b shows the clean 404).
5. Date and amount rules (FR-TRF-07).
6. **New fixed write order:** `UPDATE` header, then the out leg, then the in leg. Each must affect exactly one row, otherwise roll back (invariant error, 500). The header lock serialises concurrent edits, so the leg order can never interleave (T1: final header and both legs equal one edit's values; T1b shows the deadlock when the order is not fixed and the header is not locked first).
7. Commit.

No re-check of the accounts is needed, because they cannot change (MD-3).

Transfer delete is unchanged: `DELETE` on the header, legs by `ON DELETE CASCADE`. It takes the header lock first, so it serialises with edits through the same row.

#### Affected diagrams

SD-14 (edit branch: steps for the row lock, re-check and 409; `[OPEN: N-5]` removed), SD-16 (header lock, fixed leg order, rowcount checks), SD-18b (race 3 shows the row lock).

#### Required changes (proposals, not applied)

- **D4 v0.2:** SD-14, SD-16, SD-18b.
- **Scope v0.7 / planned lock-order ADR:** C-1 step 3(c) gains "an edit locks the existing row `FOR UPDATE` last and re-checks it" and "transfer edits lock the header before the legs; legs in fixed order out, then in". This is new decision text: an ADR item (the planned lock-order ADR or the ADR-0005 amendment).
- **D3:** DP-09 wording (edits lock the row last); §11.2.
- **D5:** conflict error code for a concurrent modification (409); whether `If-Match` is offered (owner choice).
- **D6:** persistence rules (N-13).

#### Tests (inputs to D8; real commits, separate connections, forced interleavings)

| ID | Test |
|---|---|
| T-EDIT-1 | N5-1: amount edit racing a move to another account followed by an archive of that account: the edit returns 409; the entry is unchanged. |
| T-EDIT-2 | N5-2: category edit racing a kind change: 409, never a raw FK error. |
| T-EDIT-3 | Edit keeping its category racing a category deletion, both orders: both succeed; final row reassigned with the edited amount (extends T-CAT-3). |
| T-EDIT-4 | Edit whose request names the category being deleted: "category not found", no deadlock. |
| T-EDIT-5 | Move racing deletion of the source account, both orders: no deadlock; the deletion either succeeds after the move or returns 409. |
| T-EDIT-6 | Two edits of different fields both persist; two edits of the same field: last writer wins, no error. |
| T-EDIT-7 | Edit racing delete of the same entry: 404, nothing written. |
| T-TRF-E1 | Two concurrent transfer edits: header and both legs end with the values of one edit. |
| T-TRF-E2 | Transfer edit racing transfer delete: 404, no silent success. |
| T-TRF-E3 | Transfer edit racing archive of either account: archived-account error when the archive commits first. |
| T-TRF-E4 | Statement-log check: header lock before legs; legs updated out then in; each `UPDATE` affects one row. |

---

### N-7: Transfer account locking

#### Problem

C-3 requires one lock statement per category row because the lock order inside one multi-row statement is not guaranteed. DP-09 ("transfers lock accounts in `id` order") does not say whether the two account locks may be one statement.

#### Findings

1. **No deadlock is possible today between operations that lock accounts.** All transfer and transaction account locks are `FOR SHARE`, which never conflicts with `FOR SHARE`. The only conflicting account locks (archive, unarchive, rename, currency change, deletion) each touch **one** account and wait for nothing else on accounts. A cycle needs two parties that each hold one account and want the other, so it cannot form.
2. **Stress test** (8 sessions × 150 operations: transfers in random directions mixed with archive/unarchive):

   | Locking style | Deadlocks |
   |---|---|
   | One statement `WHERE id IN (a, b) FOR SHARE` | 0 of 1,200 |
   | Two statements in request order (not `id` order) | 0 of 1,200 |
   | Two statements in ascending `id` | 0 of 1,200 |
   | Counter-example: two exclusive locks (`FOR NO KEY UPDATE`) in request order | **818** of 1,200 |

3. The plan for the multi-row statement is an index scan, which happens to return ascending `id`. That is a plan property, not a guarantee, which is the C-3 reasoning.

#### Recommended resolution

Implementation rule: **two separate single-row `FOR SHARE` statements, in ascending `id` order**, for transfer create and edit.
- It is not required for correctness today (findings 1–2).
- It keeps one rule for all multi-row locks (C-3, T-CAT-12), so the order never silently depends on the plan.
- It stays correct if a future change makes an account lock stronger (the counter-example shows what happens then).

Cost: one extra round trip per transfer write.

**Affected diagrams:** SD-15 and SD-16 (remove `[OPEN: N-7]`).

**Required changes:** D3 DP-09 wording ("each account locked by its own statement in ascending `id` order"); the planned lock-order ADR. No approved decision is reversed.

**Tests:** T-TRF-L1: a statement-log check that transfer create and edit issue two single-row lock statements in ascending `id` order, for both directions (like T-CAT-12). T-TRF-L2: the stress scenario above with transfers in both directions and archive toggles: no deadlock.

---

### N-8: Category locking and ownership; account-deletion locking

#### (a) Deleted-category `FOR UPDATE`

**Problem.** C-3 step 2 writes the lock as `SELECT … WHERE id = :id FOR UPDATE`. If the statement is filtered by `id` only, a request naming a system category or another user's category takes `FOR UPDATE` on it before the re-check rejects it.

**Evidence.**
- Unscoped `FOR UPDATE` on system category 100 blocks every other session that needs that row (`55P03` under `NOWAIT`).
- Requester-scoped statements (`id = 100 AND user_id = 1`, and `id = 40 AND user_id = 1` for user 2's category) return **0 rows and lock nothing**; another session can lock both rows immediately.
- The same holds for the replacement statement filtered by (requester or system) on another user's category.

PostgreSQL locks only the rows that the statement returns, after its filter.

**Recommended resolution (clarification of C-3 step 2, needs approval):**

| Lock | Statement |
|---|---|
| Deleted category | `SELECT … FROM categories WHERE id = :x AND user_id = :requester FOR UPDATE` |
| Replacement category | `SELECT … FROM categories WHERE id = :y AND (user_id = :requester OR user_id IS NULL) FOR KEY SHARE` |

- The ascending-`id` order and one statement per row are unchanged.
- A statement that returns 0 rows still takes its turn in the order.
- The five-point re-check stays mandatory. A 0-row result fails the first check (deleted category missing or not the requester's) or the second and third (replacement missing, or another user's).
- System categories are therefore never locked `FOR UPDATE`, and another user's category is never locked at all.
- The error for naming a system category or another user's category is a D5 decision. Recommendation: 404 for another user's category (SEC-AUTHZ-02); a domain error for a system category (FR-CAT-02 makes them visible).

**Affected diagrams:** SD-18a (predicates shown, `[OPEN: N-8]` removed).

**Required changes:** a clarification of C-3 step 2, carried into the planned ADR-0018 clarification and D3 DP-15B. **Tests:** T-CAT-13: a deletion naming a system category, and one naming another user's category: domain error/404, and a second connection can lock that row `NOWAIT` while the request is in flight.

#### (b) Account deletion

**Problem.** No approved document gives account deletion an explicit lock. In v0.1 the service check (plain read) can race a concurrent create. The database then rejects the `DELETE` with a foreign-key violation, which the helper must map to 409.

**Evidence (N8b, both orders):**

| Variant | Create first | Delete first |
|---|---|---|
| v0.1 (plain read, then `DELETE`) | Service check sees no entries; `DELETE` waits for the create, then fails with **raw FK violation 23503** (needs mapping to 409) | Create waits on its account `FOR SHARE`, finds 0 rows: "account not found" |
| Explicit account `FOR UPDATE` first | Deletion waits for the create's `FOR SHARE`, then its in-use check sees the new entry: **clean 409 from the service** | Same as v0.1 |

There is no deadlock in either variant. With option B for edits (N5-B6), a move out of the account racing its deletion also completes without a deadlock in both orders: the deletion returns 409 or succeeds after the move.

**Recommended resolution (new lock rule, needs approval):** account deletion runs:
1. user `FOR KEY SHARE`;
2. `SELECT … FROM accounts WHERE id = :id AND user_id = :requester FOR UPDATE` (0 rows → 404);
3. in-use check (entries or transfers) → 409;
4. `DELETE`;
5. commit.

`FOR UPDATE` conflicts with the `FOR SHARE` that every write into the account takes (DP-09), so once it is held no new entry, transfer or move-in can appear. The in-use check becomes authoritative, and the `NO ACTION` foreign key stays as the database backstop (T-DEL-3). This matches the pattern of DP-15A and DP-15B.

**Affected diagrams:** SD-17b. **Required changes:** a new D3 DP (proposed DP-16) and D3 §11.2; the planned lock-order ADR. **Tests:** T-ACC-DEL-1: deletion racing a transaction create, a transfer create and a move-in, both orders: 409 or success, never a raw constraint error or a deadlock.

---

### N-13: Changed-columns-only updates

#### Problem

The safe outcome of an edit that keeps its category while the category is deleted (CD-2, T-CAT-3) depends on the edit's `UPDATE` not rewriting `category_id`. A statement that writes the old category ID back fails with a raw foreign-key error, because that category is gone.

#### Evidence (SQLAlchemy 2.1, PostgreSQL 16; another connection reassigns e1 from 10 to 20 and deletes 10 between load and flush)

| Case | Code pattern | Emitted `UPDATE` | Outcome |
|---|---|---|---|
| A | ORM object; assign only the requested `amount` | `SET amount` | OK; category 20 kept |
| B | ORM object loaded **before** the reassignment; assign **every** field from the payload | `SET amount` only, because the stale value equals the loaded value | OK **by accident**: it depends on the object being stale |
| C | `session.merge` of a full snapshot | `SET category_id, amount` | **Raw FK violation** |
| D (recommended) | `SELECT … FOR UPDATE` with `populate_existing`, then assign `model_dump(exclude_unset=True)` | `SET amount` | OK; category 20 kept |
| E | As D, but the request contains `category_id = 10` | `SET category_id, amount` | Raw FK violation **if** the C-3 category lock is skipped. With the N-5 flow, step 3 locks category 10 first, gets 0 rows and returns "category not found" before any `UPDATE`. |

Case B shows why "assign everything and let the ORM diff it" is unsafe. Once the row is refreshed under its lock (N-5 step 5), assigning unchanged payload values writes stale data back.

#### Recommended resolution (implementation rule; D6 persistence section)

1. **Update schemas use PATCH semantics.** The service applies only `model_dump(exclude_unset=True)`. A field absent from the request is never assigned.
2. **A field present in the request counts as set,** even when its value equals the stored value. For `category_id` this triggers the C-3 category lock and check (N-5 step 3); for `account_id` the MD-2 account rules.
3. **The row is re-read under its lock** (`with_for_update()`, `populate_existing=True`), so the ORM's committed state is the current row (N-5 step 5).
4. **Writes go through the ORM unit of work,** which emits only changed columns, or through a Core `update().values(**changes)` built from the same `changes` dict. `session.merge`, full-object replacement and "set every column" helpers are forbidden for ledger entries, transfers, legs and budgets.
5. The repository method signature makes this explicit, for example `update_entry(entry_id, user_id, changes: Mapping[str, Any])`.

**Enforcement:**
- a review-checklist item (D6);
- a unit test of each update use case that captures the emitted SQL with a SQLAlchemy `before_cursor_execute` listener and asserts that the `SET` list equals the request's changed columns (T-UPD-1);
- the concurrency tests T-CAT-3, T-CAT-6 and T-EDIT-3 on real PostgreSQL (T-UPD-2).

**Affected diagrams:** SD-14 and SD-18b (remove `[OPEN: N-13]`, cite the rule). **Required changes:** D6 persistence rules; D8 tests. No approved decision changes.

---

## 3. Smaller items

| ID | Problem | Recommended decision | Implications | Change needed |
|---|---|---|---|---|
| **N-1** | No approved document places Argon2id in registration relative to the transaction (MD-1 covers three other flows). | Validate, resolve the currency, check the policy and hash **before the first SQL statement**, then one transaction with the `INSERT`. No separate uniqueness pre-check: a duplicate email is detected by the unique index and mapped to 409 (D3 §11.1). | No transaction or connection is held during hashing. A duplicate registration costs one Argon2id hash, which is acceptable. One transaction, so ADR-0020 needs no exception. | Record as a general rule, "no Argon2id while a transaction is open", in the planned ADR-0020 extension. D4 SD-03: remove `OPEN`. |
| **N-2** | When sign-in finds the hash changed between verification and the `FOR SHARE` lock, ADR-0005 r25 says 401, but not whether S1 counts it. | **No S1 increment.** Return the same generic 401. | The password was correct when verified; counting it would penalise users who changed their password on another device. ADR-0021's allowlist is about failed attempts, and this is not one. The response stays identical, so nothing is revealed. | Clarification in the planned ADR-0005 / ADR-0020 work. D4 SD-04: remove `OPEN`. |
| **N-3** | (a) The reset background task finds the user deleted. (b) Order of the token commit and the send. | (a) Roll back; no token, no email; log a structured event with the request ID and the reason only, no user data. (b) **Commit the token, then send.** | (a) Nothing remains to deliver to. (b) A delivered link always refers to a committed token. A send failure after the commit leaves an unused token that expires in 30 minutes and is replaced by the next request (ADR-0011 rule 2). The opposite order could deliver a link to a token that was never committed. A crash between the commit and the send is the accepted ADR-0011 rule-5 limitation. | Planned ADR-0011 clarification (already listed in scope §3). D4 SD-10: remove `OPEN`. |
| **N-4** | A write's user-row lock returns 0 rows because the user was deleted while it waited. | **401** with the same generic body as `current_user` finding no user (SD-01). Roll back; nothing written. | Consistent: the token's subject no longer exists, whether that is noticed at `current_user` or at the lock. No information is revealed beyond what a later request would show. | D5 confirms the code. D4 SD-12b and SD-13: show 401. |
| **N-6** | A reset completion rejected by schema validation (422) never reaches the rate-limit check, so it is not counted. | **Confirm.** Rule: the completion schema checks only the shape (types, presence, maximum sizes that protect the server). The token is never checked beyond shape, and the password policy (PWD-01 to PWD-07) runs in the service, so a policy failure is counted (D3 §4.5 rule (d)). | Schema rejections cannot test a token, so not counting them weakens no limit. Keeping the policy out of the schema keeps "new password refused" inside the counted path. Sign-in follows the same principle. | D5 implementation rule (schema content). D4 SD-11: remove `OPEN`. |
| **N-9** | Sign-out with an unknown token; and whether a used or expired token still revokes its family. | **Same success response for every presented token.** If the token row exists (unused, used or expired), lock the family and revoke it (idempotent). If not, do nothing. | Sign-out cannot become an oracle for token validity. Revoking on a used token is the safe outcome: it may be a replay. This stays within ADR-0005 r23. It interacts with D2 assumption 9 (whether an access token is also required), which D5 still decides. | D5 decision. D4 SD-08: remove `OPEN` for N-9; assumption 9 stays open. |
| **N-10** | MD-4 lists "schedule the task" before "commit"; ADR-0016 r7 has the router schedule after the service call (after the commit). | Follow **ADR-0016**: the service commits, the router schedules, then the 202. Record that MD-4 steps 5 and 6 are not an execution order, because the task runs only after the response either way. | No behaviour change. | Wording note in D4 v0.2 and in the planned ADR-0011 clarification. Scope v0.7 is not changed. |
| **N-11** | Startup: database connectivity or schema-version check; when the PWD-05 blocklist is loaded. | (a) **No database connection at startup.** The pool connects lazily; readiness is reported by the health endpoint (NFR-REL-06, D6/D7). Migrations remain a separate step (ADR-0012). (b) **Load and validate the blocklist at startup** (file present, version metadata present per PWD-08, not empty); otherwise refuse to start. | (a) The container starts while the database is briefly unavailable; the orchestrator uses the health endpoint. (b) A missing blocklist would silently disable PWD-05, so failing fast matches FR-CUR-02 and NFR-MNT-03. | D6 (startup validation list, a D2 §6 `core.config` row change proposed there) and D7 (readiness). D4 SD-02: add the blocklist step after approval. |
| **N-12** | The family row disappears between the token lookup and the family lock (user deleted). ADR-0005 r15 does not cover it. | **401**, nothing written, same body. | Same outcome as ADR-0021 item 4 (iv). The user is gone, so no session can continue. | Clarification in the planned ADR-0005 amendment. D4 SD-06: remove `OPEN`. |

---

## 4. Decisions requested from the owner

| # | Decision | Recommendation |
|---|---|---|
| 1 | N-5 transaction edits: Option B (row locked last, re-check of account and kind, 409 on mismatch) | Approve |
| 2 | N-5: same-field concurrent edits stay last-writer-wins in v1.0; `If-Match` / version column deferred to D5 as optional | Approve (or choose option C now, which needs a D3 change) |
| 3 | N-5: conflict returned to the client, no automatic retry | Approve |
| 4 | N-5 transfer edits: header `FOR UPDATE` after both accounts; fixed write order header → out leg → in leg; each `UPDATE` must affect one row | Approve |
| 5 | N-7: separate single-row account lock statements in ascending `id` | Approve |
| 6 | N-8 (a): requester-scoped category lock predicates | Approve |
| 7 | N-8 (b): account deletion takes account `FOR UPDATE` before its in-use check (proposed DP-16) | Approve |
| 8 | N-13: changed-columns-only implementation rule and its tests | Approve |
| 9 | N-1 to N-4, N-6, N-9 to N-12 as in section 3 | Approve |

After approval I will produce D4 v0.2 (affected diagrams: SD-02, 03, 04, 06, 08, 10, 11, 12b, 13, 14, 15, 16, 17b, 18a, 18b), a complete v0.1-to-v0.2 diff, the new tests in the traceability tables, a re-validation of every Mermaid block, and an updated list of follow-up document and ADR work. D4 v0.1 will be kept unchanged.

## 5. Limits of the evidence

- The schema in `work/d4-lock-tests/schema.sql` reproduces the D3 keys that matter (composite account, category and transfer FKs, `NO ACTION` within user data, `CASCADE` from users and from transfers to legs). It is not the full D3 schema, so U-3 still applies: re-run every test on the real schema in Phase 3.
- Interleavings were forced with timed pauses and checked in the logs. Option C (version column), D (`SERIALIZABLE`) and E (retry) were evaluated by reasoning only.
- The SQLAlchemy observations are for version 2.1.10 with the default unit-of-work behaviour. T-UPD-1 protects against a change in that behaviour.
