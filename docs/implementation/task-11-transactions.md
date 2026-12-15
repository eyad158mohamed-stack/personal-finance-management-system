# Task 11: transactions

| Field | Value |
|---|---|
| Branch | `feat/task-11-transactions` (from `feat/task-10-categories`) |
| Requirements | FR-TXN-01 to 09, FR-ACC-05, FR-ACC-08, AC-03 to 07, AC-10, AC-12, RC-01 |
| Design sources | D5 §6.3 E-19 to E-23; D4 SD-13, SD-14; ADR-0015, ADR-0024 items 1, 5, 6, 8, 10; ADR-0027; ADR-0033; D3 §9.2 (I-19, DP-13) |
| Status | Complete; PR open (owner merges) |

## What was built

| File | Purpose |
|---|---|
| `app/transactions/schemas.py` | `TransactionCreate`, `TransactionUpdate` (PATCH, `null` only for `description` and `notes`), `TransactionQuery`, `TransactionOut` |
| `app/transactions/service.py` | Create, list, get, edit, delete; `transaction_not_found`, `date_in_future`, `currency_mismatch` |
| `app/transactions/router.py` | E-19 to E-23 |
| `app/ledger/service.py` | Entry storage for the feature (ADR-0015): insert, get (optionally `FOR UPDATE`), column-exact update, delete, filtered page. Every statement is user-scoped and excludes transfer legs |
| `app/accounts/service.py` | `lock_active`: the account `FOR SHARE`, 404 if missing or foreign, 422 `account_archived` if archived |
| `app/categories/service.py` | `lock_reference`: own or system category `FOR KEY SHARE`, 404 otherwise |

## How it works

- **Create (SD-13).** The date is checked against the user's today first (no locks needed). Then, in one transaction: category `FOR KEY SHARE`, account `FOR SHARE` (must be active), type check, insert. The currency is copied from the account; it is never input.
- **Edit (ADR-0024 item 8).** `{}` returns the stored row and writes nothing. Otherwise: unlocked read (404), category lock if `category_id` is supplied, the resulting account `FOR SHARE`, the entry `FOR UPDATE` last. If the account or kind changed concurrently and the request did not supply it, the answer is 409 `concurrent_modification`. Then: the resulting account's currency must equal the entry's (a move keeps its currency, RC-01), and the category type must match the resulting kind. Only supplied columns plus `updated_at` are written (ADR-0027).
- **A kept category.** When `category_id` is not supplied, the stored category already matches the stored kind (DP-03 composite key), so changing only `type` is a 422 `category_type_mismatch`.
- **Delete (E-23).** One `DELETE` by ID and requester; no account lock, so entries on archived accounts can be removed.
- **List (E-20).** Filters on date range, account, category, type and amount range; `q` is a literal case-insensitive substring of `description` (`%` and `_` are escaped). Sorts `-date` (default, I-19), `date`, `-amount`, `amount`, always ending in `id`. Unknown filter IDs simply match nothing (G-12).

## Interview notes

- *Why lock the resulting account and not the source on a move?* Only the resulting account must be active (MD-2). Locking the source would block archiving it for no rule.
- *Why read the entry twice?* The first read finds which account to lock. Locking the entry before the account would break the global order (accounts before existing rows) and risk deadlocks. The second, locked read catches anything that changed in between.
- *Why check the date before opening the transaction?* It needs only the clock and the user's time zone, so a bad date costs no locks.
- *Why escape `%` and `_` in search?* FR-TXN-06 asks for a substring match. Without escaping, a user typing `%` would match everything.

## Tests added

- `tests/api/transactions/test_transactions.py`: create shape, location and stored-as-sent text; currency from the account (and `currency` refused as input); balances; create refusals with nothing written; the user's today in another time zone; archived accounts; own and foreign categories; shape errors; create lock order; list filters, sorts, literal search, paging, transfer legs hidden; query validation; get and isolation; column-exact edit; empty edit; type and category together; moves, including to another currency; archived accounts on edit (staying, moving in, moving out); edit lock order; transfer legs are 404 by path; delete; anonymous 401.

## Self-audit findings

| # | Severity | Finding | Fix |
|---|---|---|---|
| F-1 | Low | A pydantic field named `date` shadowed the `date` type in later annotations, which broke the schema at import time. | Import `datetime as dt` and annotate with `dt.date`. |
| F-2 | Note | The 409 re-check (concurrent account or kind change) needs two connections. | Task 16 concurrency suite; the lock order is asserted from the statement log. |
| F-4 | Low | The first time-zone test used Africa/Cairo, which is still the same date at 21:30 UTC, so CI failed it. | Use Asia/Tokyo (UTC+9). |
| F-3 | Note | Amount sort has no dedicated index (D3 §9.2). | As designed: measured first (ADR-0003). |
