# ADR-0026: Category deletion with replacement: concurrency

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Complements | ADR-0018 (item 4), ADR-0024 |
| Records | — (no D3 storage decision; the category locks are recorded in ADR-0024) |
| Source AD | D4 scope v0.7 (approved 2026-12-13): C-3 and its evidence CD-1 to CD-7. D4 v0.2 (approved 2026-12-13): OD-6, SD-18. D4 follow-up governance report v0.4 (approved): NA-6, X-5, X-6. |

## Context

ADR-0018 item 4 defines delete-with-replacement as one service operation in one transaction: check the replacement (owned or system, same type), call every registered reassigner, delete the category. It says nothing about locks or concurrency.

The D4 review tested category deletion against concurrent edits and deletions on PostgreSQL 16.15 with two real sessions (scope v0.7 §2.2a). With only the deleted category locked:
- two deletions naming each other as replacement deadlocked (CD-5);
- chained deletions (X → Y while Y → Z) failed with a raw foreign-key violation (CD-6);
- an edit or create that set the category being deleted failed with a raw foreign-key violation after the deletion committed (CD-1b, CD-3b).

The owner approved C-3 to fix these, and OD-6 to scope the lock statements to the requester. ADR-0024 records the lock order and the lock statements (DP-15B). This ADR records the deletion flow that uses them.

## Decision

**1. Deletion with a replacement (C-3)**

After the user row `FOR KEY SHARE` lock (ADR-0024 item 4), inside one helper transaction:

1. **Same-category rejection.** If the replacement category ID equals the ID of the category being deleted, the request is rejected with a domain error (code in D5) **before any category lock is acquired**, and nothing is changed.
2. **Category locks.** Both categories are locked as ADR-0024 item 5 requires: one requester-scoped single-row statement per category, in ascending `id` order. The deleted category is locked `FOR UPDATE`, the replacement `FOR KEY SHARE`. A statement that returns 0 rows still takes its turn in the order.
3. **Mandatory re-check.** After **both** locks are held and **before any reassignment begins**, the service verifies all five of these:
   - the deleted category still exists and belongs to the requester;
   - the replacement still exists;
   - the replacement is owned by the requester or is a system category;
   - both categories have the same type;
   - the replacement is not the deleted category itself.

   If any check fails, the service returns a domain error (codes in D5) and rolls back. No ledger entry or budget has been modified at that point. A 0-row lock result fails the first check, or the second and third.
4. **Reassignment.** The registered reassigners run, ledger entries first and then budgets (ADR-0018). A duplicate budget for the same category, month and currency raises `Conflict`: 409, and the whole operation rolls back (FR-CAT-05).
5. **Delete** the category and commit.

**2. Deletion without a replacement**

After the user lock, the category to delete is locked `FOR UPDATE`, requester-scoped (ADR-0024 item 5). 0 rows gives 404. The in-use check (ADR-0018 item 1) then runs through both registered implementations under that lock. If the category is in use, the request fails because a replacement is required (code in D5). Otherwise the category is deleted and the transaction commits (D4 SD-18a).

**3. Writes that point at categories**

These rules are recorded in ADR-0024 item 5 and are restated here only because the deletion depends on them:
- a write that sets a category reference locks that category `FOR KEY SHARE` first. If the category is being deleted, the write waits, then finds 0 rows and fails with "category not found", never a raw foreign-key violation;
- an edit that keeps its category takes no category lock. It waits for the deletion's row update, or the deletion waits for it, and the entry or budget ends up reassigned with the edit applied (CD-2, CD-4). This outcome depends on the edit writing only its changed columns (ADR-0027).

**4. Foreign keys as a backstop**

The `NO ACTION` category foreign keys stay in place (D3 §7.1). They prove that no orphan or wrong-type reference can exist (T-DEL-4), but under these rules they are never the expected failure path.

**5. Error codes**

The error for naming a system category, or another user's category, in a deletion request is a D5 decision (D4 v0.2 §6.3). System categories are visible to every user (FR-CAT-02) and are never locked `FOR UPDATE`; another user's category is never locked at all (ADR-0024 item 5).

**6. Tests (inputs to D8; real PostgreSQL, separate connections, forced interleavings)**

- **T-CAT-1 to T-CAT-12** (scope v0.7 §2.2a): edits that change the category away from, to, or keep the category being deleted, for entries and budgets; mutual and chained deletions without a deadlock or raw foreign-key error; same-user writes in parallel; the same-category rejection; each re-check failure modifying nothing; separate lock statements in ascending `id`.
- **T-CAT-13** (D4 v0.2 §6.4): a deletion naming a system category, and one naming another user's category, returns an error while a second connection can lock that row `NOWAIT`.
- **T-EDIT-3, T-EDIT-4** (D4 v0.2 §6.4) and **T-LOCK-2** (scope v0.7 §2.2).
- Re-run on the real D3 schema in Phase 3 (U-3).

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Lock only the deleted category `FOR UPDATE` (D3 DP-15B as first approved) | Deadlocked with a mutual deletion (CD-5); raw foreign-key violations in CD-1b, CD-3b and CD-6. |
| Lock both categories with one statement | The order inside one statement is not guaranteed (C-3). |
| No re-check after the locks | The replacement or the deleted category may have changed or gone between the request and the locks (T-CAT-11 cases). |
| Rely on foreign-key violations and map them to an error | The user gets a raw or generic database error instead of a domain error, and only after work was done. |
| Merge this flow into ADR-0024 | Allowed by the governance report (NA-6), but the numbering approved a separate ADR-0026. |

## Consequences

- The category races found in the D4 review end in a defined outcome: success, a domain error, or 409 for a budget conflict. None ends in a deadlock or a raw foreign-key error.
- A deletion holds the deleted category `FOR UPDATE` while the reassigners run. Writes that set that category wait for it; writes that keep it are unaffected until their row is reached.
- **Follow-up wording, no decision reversed:** D3 v0.8 §11.1, §11.3 and DP-15B (R-D3-04, R-D3-05, R-D3-09). Until then, D3 §11.3 still describes the earlier flow and the foreign-key failure path. Once accepted, this ADR is binding until D2 v0.7 and D3 v0.8 incorporate these changes; D2 and D3 are not modified now (owner decision Q-4).

## Related Requirements

FR-CAT-02, FR-CAT-03, FR-CAT-05, FR-BUD-01, FR-BUD-02, FR-TXN-02, SEC-AUTHZ-01, SEC-AUTHZ-02, NFR-REL-01, AC-07; ADR-0006, ADR-0018, ADR-0024, ADR-0027.
