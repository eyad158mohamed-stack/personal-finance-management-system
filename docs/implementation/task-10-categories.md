# Task 10: categories

| Field | Value |
|---|---|
| Branch | `feat/task-10-categories` (from `feat/task-09-rate-limits-reset`) |
| Requirements | FR-CAT-01 to 05, AC-07 |
| Design sources | D5 E-29 to E-33; ADR-0018 (reference interface), ADR-0024 items 4, 5, 10, ADR-0026 (deletion), ADR-0027, ADR-0033; D3 §4.7; D4 SD-18; DR-10 (accepted: 404 for a system or foreign category in a rename or delete) |
| Status | Complete; PR open (owner merges) |

## What was built

| File | Purpose |
|---|---|
| `app/categories/references.py` | `CategoryReferences` Protocol: `in_use`, `reassign` (ADR-0018) |
| `app/categories/schemas.py` | `CategoryCreate`, `CategoryUpdate` (name only), `CategoryOut` |
| `app/categories/repository.py` | Visible reads (own or system), owner-scoped `FOR UPDATE`, visible `FOR KEY SHARE`, system-name clash check, insert, rename, delete, sorted page |
| `app/categories/service.py` | List, get, create, rename, delete with or without a replacement |
| `app/categories/router.py` | E-29 to E-33; the registered reference holders come from `app.state` |
| `app/ledger/service.py` | `CategoryReferences` for entries |
| `app/budgets/service.py` | `CategoryReferences` for budgets; a duplicate after reassignment is 409 `budget_reassignment_conflict` |
| `app/main.py` | Registers the two holders, entries first (ADR-0018 item 3, ADR-0026 item 1.4) |

## How it works

- **Visibility.** A user sees the ten system categories and their own. Another user's category is a 404 with the same body as a missing one (G-12).
- **Names (FR-CAT-04).** Case-insensitive per owner and type. The database enforces own names (partial unique index); the service checks the system names first, because no index spans owners (D3 §4.7).
- **Rename (E-32).** Only `name`; `type` is an unknown field. The `UPDATE` is owner-scoped, so a system category matches nothing and gives 404 (DR-10). An empty body writes nothing.
- **Delete without a replacement.** Lock the category `FOR UPDATE` (owner-scoped; 404 otherwise), ask every holder whether it is in use, and refuse with 409 `category_in_use` if so.
- **Delete with a replacement (ADR-0026).** The same ID is refused before any lock. Both rows are locked by separate statements in ascending ID order: the deleted one `FOR UPDATE` (owner-scoped), the replacement `FOR KEY SHARE` (own or system). The re-check then covers existence, ownership and type. Entries are reassigned first, then budgets; a duplicate budget rolls everything back.

## Interview notes

- *Why a Protocol and not an import?* `categories` ranks below `ledger` users and `budgets`. Having them implement an interface that `app.main` wires in keeps the dependency direction one-way (D2 E4) and avoids a cycle.
- *Why lock in ascending ID order with one statement per row?* PostgreSQL does not guarantee the order in which one statement locks several rows. Two deletions naming each other's categories could otherwise deadlock.
- *Why `FOR UPDATE` on the deleted category but `FOR KEY SHARE` on the replacement?* `FOR UPDATE` blocks new references to the deleted category (they take `FOR KEY SHARE`), while `FOR KEY SHARE` on the replacement only stops it being deleted and lets other writes use it at the same time.
- *Why 404 and not 403 for a system category?* The owner-scoped lock simply returns no row, so no extra query is needed, and a 403 would treat system categories differently from other invisible rows (DR-10).

## Tests added

- `tests/api/categories/test_categories.py` (29): visible list sorted by type and lower-case name; type filter; get system, own and foreign; create with trimming and `Location`; clashes with own and system names case-insensitively; the same name in another type or for another user; shape errors and server fields; rename, rename to the same name in another case, rename refusals (taken, system clash, system, foreign, type, null); empty patch writes nothing; delete unused; in use by an entry or a budget; system and foreign deletes are 404; replacement moves entries and budgets of this user only; own replacement; refusals (same, wrong type, foreign, missing) move nothing; budget clash rolls the entry move back; no category statement before the same-ID refusal; two lock statements in ID order with the right modes; anonymous requests are 401; another user gets 404.

## Self-audit findings

| # | Severity | Finding | Fix |
|---|---|---|---|
| F-1 | Note | The rename reads the category's type without a lock before checking the system names. | Accepted: a category's type never changes, and system names change only by migration (D3 §4.7). |
| F-2 | Note | T-CAT-1 to T-CAT-13 (racing edits and deletions on separate connections) need concurrency. | Task 16 concurrency suite. The lock order and modes are asserted from the statement log. |
| F-3 | Note | Budget endpoints arrive with Task 13; the budget holder is exercised here with rows inserted directly. | Task 13 adds the API-level cases. |
