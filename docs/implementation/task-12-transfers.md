# Task 12: transfers

| Field | Value |
|---|---|
| Branch | `feat/task-12-transfers` (from `feat/task-11-transactions`) |
| Requirements | FR-TRF-01 to 07, AC-06, AC-12, RC-01 |
| Design sources | D5 §6.4 E-24 to E-28; D4 SD-15, SD-16; ADR-0004; ADR-0024 items 6 and 9; ADR-0033 item 4; DR-09 (accepted: legs never exposed) |
| Status | Complete; PR open (owner merges) |

## What was built

| File | Purpose |
|---|---|
| `app/transfers/schemas.py` | `TransferCreate`, `TransferUpdate` (amount, date, description only: the accounts cannot change, MD-3), `TransferQuery`, `TransferOut` |
| `app/transfers/repository.py` | Header insert, get (optionally `FOR UPDATE`), column-exact update, delete, filtered page |
| `app/transfers/service.py` | Create, list, get, edit, delete; `transfer_not_found`, `same_account`, `currency_mismatch`, `date_in_future` |
| `app/transfers/router.py` | E-24 to E-28 |
| `app/ledger/service.py` | `add_transfer_legs` and `update_transfer_leg` (ADR-0004: the legs stay inside `ledger`) |

## How it works

- **Create (SD-15).** Same account and a future date are refused before any lock. Both accounts are locked `FOR SHARE` by two single-row statements in ascending ID order, whatever order the request names them. Both must be the requester's and active, with the same currency. Then the header, the out leg and the in leg are inserted in one transaction.
- **Edit (ADR-0024 item 9).** `{}` writes nothing. Otherwise: unlocked read for the account IDs, both accounts `FOR SHARE` (archived gives 422), the header `FOR UPDATE`, then `UPDATE` header, out leg, in leg. Each must change exactly one row; otherwise the transaction rolls back and the client gets a generic 500 (logged as `transfers.leg_invariant_broken`). Legs always get `SET updated_at`, even for a description-only edit (ADR-0033 item 4).
- **Delete (E-28).** One `DELETE` of the header; the legs cascade. No account lock, so transfers on archived accounts can be removed.
- **List (E-25).** Date range and `account_id` matching either side; `-date` (default) or `date`, with `created_at` and `id` as tie-breakers.
- **Legs stay hidden (DR-09).** No response carries leg IDs, and legs are excluded from the transaction endpoints (Task 11).

## Interview notes

- *Why lock the accounts in ID order and not request order?* Two transfers in opposite directions would otherwise lock the same pair in opposite orders and could deadlock.
- *Why `FOR SHARE` and not `FOR UPDATE` on the accounts?* Transfers do not change the account rows. `FOR SHARE` only blocks archiving, renaming or changing the currency mid-transfer, and lets other transfers on the same accounts run at the same time.
- *Why check that each update touched exactly one row?* The header and its two legs must always agree (ADR-0004). A missing leg means the data is already broken; failing loudly and rolling back is safer than half-updating it.

## Tests added

- `tests/api/transfers/test_transfers.py` (24 cases): header and two legs with balances, legs hidden from transactions; refusals (same account, currency, missing, foreign, archived, future) with nothing written; shape errors; account locks in ID order with request order reversed; list filters and sorts; header and both legs updated, lock order and statement order; description-only edit still touches the legs; empty edit; edit refusals, including changing an account; archived account on edit and delete with cascade; a missing leg is a generic 500 with nothing written; isolation and anonymous requests.

## Self-audit findings

| # | Severity | Finding | Fix |
|---|---|---|---|
| F-1 | Note | T-TRF concurrency cases (opposite-direction transfers, edit racing delete) need two connections. | Task 16 concurrency suite; ordering is asserted from captured statement parameters. |
| F-2 | Note | `_check_date` and `DateInFuture` are duplicated in `transactions` and `transfers`. | Kept: both rank 3, and neither may import the other (D2 §5.1). |
