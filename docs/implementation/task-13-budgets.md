# Task 13: budgets

| Field | Value |
|---|---|
| Branch | `feat/task-13-budgets` (from `feat/task-12-transfers`) |
| Requirements | FR-BUD-01 to 06, AC-08 |
| Design sources | D5 §6.6 E-34 to E-39; ADR-0010; ADR-0024 items 5 and 10; ADR-0027; ADR-0033; **ADR-0035 (new)**; D6 §4.5; DR-08 (accepted by the owner on 2026-12-15) |
| Status | Complete; PR open (owner merges) |

## What was built

| File | Purpose |
|---|---|
| `app/budgets/schemas.py` | `BudgetCreate`, `BudgetUpdate`, `BudgetQuery`, `BudgetOut` (with spent, remaining, percentage, status), `BudgetCopy`, `CopyResult` |
| `app/budgets/repository.py` | Insert, get (optionally `FOR UPDATE`), column-exact update, delete, sorted page, a month's budgets, insert-unless-present |
| `app/budgets/service.py` | Create, list, get, edit, delete, copy; `progress()`; `budget_not_found`, `budget_already_exists`, `same_month` |
| `app/budgets/router.py` | E-34 to E-39 |
| `app/reports/queries.py` | `budget_spent`: expense totals per category, currency and month (ADR-0010) |
| `app/core/clock.py` | `Month` type: `YYYY-MM` in and out, held as the month's first day |
| `app/categories/service.py` | `try_lock_reference`: like `lock_reference`, but a missing category is `None` |
| `docs/adr/0035-budget-copy-concurrency.md` | Records DR-08 as accepted; registered in the ADR index |

## How it works

- **Create.** The category is locked `FOR KEY SHARE` (own or system) and must be an expense category. A duplicate category, currency and month is a 409 from the unique index (FR-BUD-02).
- **Progress (FR-BUD-04, 05).** `spent` sums expense entries of the budget's category, currency and month, never transfers or income. `status` uses exact decimals: `on_track` below 80%, `warning` from 80% to 100% inclusive, `exceeded` above. `percentage_used` is display-only, rounded half-up to 2 places.
- **Edit (ADR-0024 item 10).** `{}` writes nothing. A supplied `category_id` is locked first, even when unchanged (ADR-0033 item 5(d)). Then the budget is locked `FOR UPDATE` and only supplied columns plus `updated_at` are written.
- **Delete.** One `DELETE` by ID and requester.
- **Copy (ADR-0035).** Equal months are refused first. The source month's budgets are read without a lock. Each distinct category is locked `FOR KEY SHARE` once, in ascending ID order; a category that is gone skips its budgets. Each remaining budget is inserted with `ON CONFLICT DO NOTHING`. The response gives the created and skipped counts.

## Interview notes

- *Why compute spent on read instead of storing it?* A stored figure would need updating on every transaction write, move and category reassignment. Computing it from the I-21 index keeps one source of truth (ADR-0003, ADR-0010).
- *Why compare `spent × 100` with `amount × 80`?* It decides the status on exact values. The rounded percentage could show 80.00 for 79.997%, which must still be `on_track`.
- *Why `ON CONFLICT DO NOTHING` for copy?* It is the skip rule in one atomic statement, and it avoids locking budgets that already exist.

## Tests added

- `tests/unit/budgets/test_progress.py` (9): status thresholds and half-up percentage; month parsing.
- `tests/api/budgets/test_budgets.py`: create with progress; spent counts only matching expenses (not other months, currencies, categories, income or transfers); exceeded budgets; create refusals; duplicates; own and foreign categories; list sort, filters and paging; column-exact edit with lock order; same-value category lock; empty edit; edit refusals, including a duplicate; spent follows a month change; delete and isolation; copy creates and skips (T-BUD-COPY-1); one category lock per distinct category and no budget locks (T-BUD-COPY-2); a vanished category is skipped (T-BUD-COPY-3); copy refusals; copying an empty month.

## Self-audit findings

| # | Severity | Finding | Fix |
|---|---|---|---|
| F-1 | High | The `Month` serializer ran in Python mode too, so `model_dump()` sent `"2026-12"` to a date column and every budget write failed with a 500 (found by CI). | Serializer limited to JSON output. |
| F-2 | High | `parse_month` refused the stored `date`, so building any budget response failed with a 500 (found by CI). | First-day `date` values pass through; unit test added. |
| F-3 | Medium | Transaction and transfer lists accepted `date_from > date_to` (D5 §5 requires 422). | Fixed on the Task 11 and 12 branches and merged up; regression tests added. |
| F-4 | Note | T-BUD-COPY-3 simulates the concurrent deletion by moving the category to another user, because the suite has no second connection. | Task 16 concurrency suite. |
