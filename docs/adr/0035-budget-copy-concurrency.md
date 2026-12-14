# ADR-0035: Budget copy concurrency

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-15 |
| Complements | ADR-0024 (global lock order and row-lock modes) |
| Source | Decision register DR-08; D6 §4.5. Accepted by the owner on 2026-12-15 ("yes do what you see better", in reply to the DR-08 question). Governance rule G-1: a complementary ADR, because ADR-0024 stays valid. |

## Context

FR-BUD-06 (Should) asks for copying all budgets from one month to another, skipping any that already exist in the target month. ADR-0024 lists the lock order for every other write but leaves budget copy open (its Consequences, D3 F-10). Copying reads many budgets and references many categories, so it can race a category deletion (ADR-0026) or another budget write.

## Decision

`POST /api/v1/budgets/copy` (D5 E-39) is a write route: the user row is locked `FOR KEY SHARE` first (ADR-0024 item 4). Then, inside one helper transaction (ADR-0020):

1. Read the user's source-month budgets without a lock.
2. For each **distinct category** among them, in ascending `id` order, one statement each: `SELECT … FROM categories WHERE id = :id AND (user_id = :me OR user_id IS NULL) FOR KEY SHARE`. A 0-row result marks that category's budgets as skipped.
3. For each remaining source budget: `INSERT … (user_id, category_id, currency, month = :target, amount) ON CONFLICT (user_id, category_id, currency, month) DO NOTHING RETURNING id`. No row returned means skipped.
4. Commit and return `{"created": n, "skipped": m}`.

Equal source and target months give 422 `same_month` before any lock.

## Consequences

- The order is user, categories ascending, then new rows, so it follows ADR-0024 item 1. Only `FOR KEY SHARE` is taken on categories, which is compatible with other writers. No existing budget is locked.
- A concurrent category deletion either finishes first (that category is skipped) or waits for the copy. In the second case its reassignment then sees the new budgets and may return 409, as FR-CAT-05 requires.
- Tests T-BUD-COPY-1 to 3 (D8).

## Alternatives considered

- **Lock the target-month budgets.** Adds locks with no benefit: `ON CONFLICT DO NOTHING` already gives the skip semantics atomically.

## Traceability

FR-BUD-06, FR-BUD-02, FR-CAT-05; ADR-0024, ADR-0026; D5 E-39; D6 §4.5; DR-08.
