# ADR-0033: Server-maintained `updated_at` in changed-columns-only updates

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Revision | r2 (item 5 case (b) and item 6 restated for transaction-start timestamps). r1 (same-value PATCH semantics). The r0 text is kept in `work/adr-0033/adr-0033-r0-pre-same-value-revision.md`; the r1 text in `work/adr-0033/adr-0033-r1.md`. |
| Complements | ADR-0027 (changed-columns-only updates) |
| Records | — (no new D3 storage decision; applies the approved D3 §1.3 audit-column convention) |
| Source AD | SRS FR-TXN-09; D3 v0.7 §1.3 and §4.1 (`updated_at` set by the application on each update); ADR-0027 items 1, 2, 4, 5, 6 and 7 (T-UPD-1); D3 v0.8 audit B-5 and `work/d3-v0.8/b5-adr-0027-updated-at-analysis.md`; governance rule G-1 (complement when the accepted decision stays valid). Owner decision B-5 of 2026-12-13 (complementary ADR, option (a)), refined by the owner's instruction of 2026-12-13 (final architecture completion, item 2): an empty PATCH issues no `UPDATE`; a PATCH whose supplied values equal the stored values keeps the ADR-0027 item 2 semantics and is not treated as empty. |

## Context

ADR-0027 requires every partial update to write only the columns its request changes. Its test T-UPD-1 asserts that the emitted `SET` list **equals the request's changed columns**.

The approved D3 §1.3 gives every mutable business table an `updated_at` column, "set by the application on each update". SRS FR-TXN-09 (Must) requires the last-update time of each transaction. ADR-0027 does not mention `updated_at`. The evidence behind it (D4 decision report, N-13) used a table without that column. Read literally, T-UPD-1 therefore fails for every update that maintains `updated_at`.

A second gap concerns a **supplied field whose value equals the stored value**:

- ADR-0027 item 2 says such a field **counts as set**: it triggers the category lock and check, or the resulting-account rules.
- ADR-0027 item 4 allows two write paths that treat it differently. The ORM unit of work compares each assigned value with the loaded value and leaves an equal one out of the `SET` list. A Core `update().values(**changes)` built from the supplied fields includes it.
- T-UPD-1 is therefore not deterministic for such a request: the expected `SET` list depends on the write path chosen.

The r0 text of this ADR (owner option (a)) skipped the `UPDATE` when no supplied value differed from the stored row. That treats a same-value PATCH like an empty PATCH. The owner rejected this reading on 2026-12-13 because it weakens ADR-0027 item 2.

ADR-0027 remains correct in its purpose: an update must never write back a stale value of a column the request did not supply. Under G-1, an accepted decision that stays valid is complemented, not superseded. ADR-0027 is not edited.

## Decision

**1. `updated_at` is a server-maintained audit column.**

- It is never accepted from a request. Request schemas do not contain it and reject unknown fields (ADR-0006, SEC-AUTHZ-04).
- It is never one of "the request's changed columns".

**2. Three kinds of partial-update request.** "Supplied fields" are the fields of `model_dump(exclude_unset=True)` (ADR-0027 item 1), mapped to their columns.

| Request | Locks and checks | `UPDATE` issued | `SET` list | `updated_at` |
|---|---|---|---|---|
| **Empty PATCH**: no supplied field | The route's own locks only (on a write route, the user `FOR KEY SHARE` of ADR-0024 item 4). The resource is read by `id` and requester; missing or another user's gives 404. No category, account or row lock. | **None** | — | Unchanged |
| **PATCH with at least one supplied value that differs** from the stored value | All locks and checks of the resource (ADR-0024 items 5 to 10; ADR-0027 item 2) | Yes | Every supplied column, plus `updated_at` | Set |
| **Same-value PATCH**: every supplied value equals the stored value | **The same as the row above.** A supplied field counts as set (ADR-0027 item 2): `category_id` takes the category lock and check, `account_id` the resulting-account rules. | **Yes.** It is not treated as an empty PATCH. | Every supplied column, plus `updated_at` | Set |

A request that mixes changed and equal supplied values is the second row: every supplied column is written, the equal ones with their identical supplied value.

The response to all three is the resource's normal success response (D5), built from the row as it stands after the request.

**3. The `SET` list is "supplied columns plus `updated_at`".** For each `UPDATE` in ADR-0027's scope, the `SET` list:

- contains **exactly** the supplied columns of the table being updated, plus `updated_at`;
- contains no other column;
- does not depend on whether a supplied value equals the stored value.

This is how this ADR reads ADR-0027's "the request's changed columns" (items 4 and 7): the columns the request **sets**, in the sense of ADR-0027 item 2. It narrows the two write paths of ADR-0027 item 4 to one observable result:

- a Core `update(...).where(id, user_id).values(**supplied, updated_at=…)` satisfies it directly and is the recommended form;
- the ORM unit of work satisfies it only if every supplied attribute is marked modified even when equal (for example with `sqlalchemy.orm.attributes.flag_modified`). Plain attribute assignment does **not** satisfy it.

`session.merge`, full-object replacement and helpers that set every column stay forbidden (ADR-0027 item 4).

**4. Transfer edits.** A transfer edit with at least one supplied field issues all three statements of ADR-0024 item 9, in its fixed order, each affecting exactly one row:

| Statement | `SET` list |
|---|---|
| `UPDATE transfers` (header) | the supplied header columns among `amount`, `transfer_date` and `description`, plus `updated_at` |
| `UPDATE ledger_entries`, out leg, then in leg | supplied `amount` → `amount`, supplied `transfer_date` → `entry_date`, plus `updated_at` |

A description-only edit therefore writes `SET updated_at` on each leg. An empty transfer PATCH issues no statement.

**5. T-UPD-1 is applied as:** for each update use case, the emitted `SET` list of each `UPDATE` equals the request's supplied columns of that table **plus `updated_at`**, and contains no other column. Each use case has at least these cases:

- (a) a changed value: `SET` = {that column, `updated_at`};
- (b) a same-value supplied field: the same `SET` list as (a), so `updated_at` is written; the test checks that the column is in the `SET` list and does not assume the new value differs from the old one;
- (c) an empty PATCH: no `UPDATE` statement, and `updated_at` is unchanged;
- (d) for transactions and budgets, a same-value `category_id`: the category `FOR KEY SHARE` statement is emitted (ADR-0024 item 5).

**6. Meaning of `updated_at`.** `updated_at` records the last `UPDATE` issued for a request that supplied at least one field; an empty PATCH leaves it unchanged. It is not the time a value last differed. With the value source selected in D6 (DR-11, Proposed: PostgreSQL `now()`), the stored value is the start timestamp of the database transaction that issued that `UPDATE`. It is therefore not the exact time the request was received, the row was locked or the change was committed, and it is not guaranteed to differ from or be later than the previous value: two updates can store the same value, and a transaction that started earlier but waited for the row lock can store an earlier value than the update before it. `updated_at` is informational; no rule or test may rely on it to order changes or detect concurrent modification.

**7. Not decided here (D6):**

- whether the value comes from the injected clock (ADR-0011) or the database `now()`;
- the exact SQLAlchemy mechanism within item 3 (a Core statement, or `flag_modified` plus an explicit `updated_at` assignment). A column `onupdate` is allowed only if T-UPD-1 still holds.

Triggers are excluded by DP-06 (ADR-0032).

**8.** ADR-0027 stays in force unchanged. Items 1 to 7 apply as written. This ADR states how `updated_at` and same-value supplied fields relate to them and to T-UPD-1.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Supersede ADR-0027 | ADR-0027 is not incorrect, only silent on audit columns and same-value fields. G-1 prescribes a complement. |
| Partial updates do not touch `updated_at` | Contradicts FR-TXN-09 and D3 §1.3. |
| Skip the `UPDATE` when no supplied value differs (r0, owner option (a)) | Treats a same-value PATCH as empty. Rejected by the owner on 2026-12-13: it weakens ADR-0027 item 2, and it needs a value comparison after the lock that T-UPD-1 cannot pin down. |
| Write only the supplied columns whose values differ, plus `updated_at` | Matches plain ORM assignment. But the `SET` list then depends on stored data, a same-value PATCH writes `SET updated_at` only, and the two write paths of ADR-0027 item 4 give different statements. T-UPD-1 becomes data-dependent. |
| Bump `updated_at` on an empty PATCH | The request sets nothing. A write for it adds a row lock and a write with no requested change. |
| Reject an empty PATCH with 422 | Not required by the SRS, and it makes an empty body behave differently from a same-value body. Recorded as a D5 option in the decision register (DR-05). |
| Leave it to D6 | T-UPD-1 cannot pass as written until then, and D3 v0.8 would carry a known conflict. |
| Database trigger | Excluded by DP-06 (no triggers in v1.0). |

## Consequences

- T-UPD-1 is deterministic and can pass while D3 §1.3 and FR-TXN-09 hold.
- ADR-0027's guarantee is unchanged: no column the request did not supply is written with a loaded value. A same-value supplied column is written with the client's own value, which is the intentional-overwrite rule of OD-1 and ADR-0024 item 8.
- A same-value PATCH costs the same locks and the same single `UPDATE` as any other PATCH. Its `UPDATE` takes the row lock that every `UPDATE` takes, so it serialises with concurrent edits of the same row.
- An implementation that uses plain ORM assignment fails T-UPD-1 case (b). D6 states the persistence rule and the review-checklist item.
- D3 v0.8 §1.3 and §11.5 cite this ADR. D5 states the empty-PATCH response. D8 words T-UPD-1 as in item 5.
- **Not decided here:** item 7 (D6).

## Related Requirements

FR-TXN-09, FR-AUTH-06, FR-ACC-02, FR-ACC-03, FR-TXN-04, FR-CAT-03, FR-BUD-03, FR-TRF-05, SEC-AUTHZ-04, NFR-MNT-04; ADR-0006, ADR-0011, ADR-0020, ADR-0024, ADR-0027, ADR-0032.
