# ADR-0027: Changed-columns-only updates

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Complements | ADR-0006 (mass-assignment protection), ADR-0020 |
| Records | — (no D3 storage decision) |
| Source AD | D4 v0.2 (approved 2026-12-13): owner decision OD-8 on open item N-13 (decision report, N-13). D4 follow-up governance report v0.4 (approved): NA-3; AM-9 (record as an ADR). Owner decision Q-2 of 2026-12-13 (scope: every partial-update operation). |

## Context

Some concurrent operations are safe only if an update writes exactly the columns its request changes. The main case is an edit that keeps its category while that category is deleted with a replacement (CD-2, T-CAT-3): the deletion reassigns the entry to the replacement, and the edit must not write the old category ID back.

The decision report tested this with SQLAlchemy 2.1.10 and PostgreSQL 16 (N-13). Another connection reassigned an entry from category 10 to 20 and deleted 10 between the edit's load and its flush:

| Case | Code pattern | Emitted `UPDATE` | Outcome |
|---|---|---|---|
| A | ORM object; assign only the requested `amount` | `SET amount` | Correct |
| B | ORM object loaded before the reassignment; assign every payload field | `SET amount` only | Correct **by accident**, because the stale value equals the loaded value |
| C | `session.merge` of a full snapshot | `SET category_id, amount` | Raw foreign-key violation |
| D | `SELECT … FOR UPDATE` with `populate_existing`, then assign `model_dump(exclude_unset=True)` | `SET amount` | Correct |

Case B shows that "assign everything and let the ORM diff it" is unsafe once the row has been refreshed under its lock (ADR-0024 item 8). The owner approved OD-8 and decided to record it as an ADR (AM-9), because it forbids a common library call and NFR-MNT-04 asks for non-obvious decisions to be recorded.

## Decision

**1. PATCH semantics.** Update request schemas use PATCH semantics. The service applies only the fields the request contains (`model_dump(exclude_unset=True)`). A field absent from the request is never assigned.

**2. A field present in the request counts as set,** even when its value equals the stored value. For `category_id` this triggers the category lock and check of ADR-0024 item 5. For `account_id` it triggers the resulting-account rules of ADR-0024 items 6 and 8.

**3. Re-read under the lock.** Where a use case locks the row it updates (ADR-0024 item 8), the row is re-read by that locking statement with `populate_existing`, so the ORM's committed state is the current row.

**4. How the write is issued.** The write goes through the ORM unit of work, which emits only changed columns, or through a Core `update().values(**changes)` built from the same changes. `session.merge`, full-object replacement and helpers that set every column are forbidden.

**5. Explicit repository signatures.** Repository update methods take the changes explicitly, for example `update_entry(entry_id, user_id, changes: Mapping[str, Any])`.

**6. Scope (owner decision Q-2).** The rule applies to **every partial-update operation**: ledger entries (transactions), transfers and their legs, budgets, accounts, categories and the user profile. The decision report named the first four (N-13 rule 4); the owner extended the rule to all partial updates.
   - Each resource keeps its own locking and validation rules. This ADR changes neither. For example, transaction edits keep the row lock and re-check of ADR-0024 item 8, transfer edits the header lock and write order of item 9, budget edits the sequence of item 10, and category deletion the flow of ADR-0026.
   - Item 3 applies only where the resource's rules lock the row before updating it. An update whose rules take no explicit row lock (for example renaming an account or a category, or a profile update) still applies items 1, 2, 4 and 5.

**7. Enforcement**

- a review-checklist item, written in D6 together with the persistence rules (D4 v0.2 §6.3);
- **T-UPD-1** (D4 v0.2 §6.4): a unit test per update use case captures the emitted SQL (for example with a SQLAlchemy `before_cursor_execute` listener) and asserts that the `SET` list equals the request's changed columns;
- **T-UPD-2** (D4 v0.2 §6.4): T-CAT-3, T-CAT-6 and T-EDIT-3 run with the production persistence code on real PostgreSQL.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Assign every payload field and let the ORM diff it (case B) | Correct only while the loaded object happens to be stale. Once the row is refreshed under its lock, unchanged payload values write stale data back. |
| `session.merge` or full-row writes (case C) | Writes columns the request did not change; reproduced a raw foreign-key violation. |
| Optimistic version column | Detects every concurrent change, but needs a D3 schema change. Kept as a possible D5 feature together with `If-Match` (OD-2, ADR-0024 item 8). |
| Record the rule only in D6 | Proposed as an option in the governance report (NA-3). The owner chose an ADR (AM-9). |

## Consequences

- Concurrent edits of different fields merge, and an edit never undoes a concurrent category reassignment (T-EDIT-6, T-CAT-3).
- The rule depends on SQLAlchemy's unit-of-work behaviour. T-UPD-1 fails if that behaviour changes.
- Every partial-update use case, including account, category and profile updates, is covered by T-UPD-1 (item 7).
- D6 states the persistence rules and the review checklist.

## Related Requirements

FR-AUTH-06, FR-ACC-02, FR-ACC-03, FR-TXN-04, FR-CAT-03, FR-CAT-05, FR-BUD-02, FR-BUD-03, FR-TRF-05, SEC-AUTHZ-04, NFR-MNT-04, NFR-REL-01; ADR-0006, ADR-0018, ADR-0020, ADR-0024, ADR-0026.
