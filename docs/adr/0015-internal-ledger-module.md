# ADR-0015: Internal ledger module

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | D2 proposal P-01 |

## Context

ADR-0004 defines one ledger concept: income, expense and the two legs of a transfer are all ledger entries, and the balance is the opening balance plus the sum of signed entries (ADR-0003). Several features need these entries:

- `accounts` needs the balance, and needs to know whether an account has entries before a delete or a currency change (FR-ACC-04, FR-ACC-06, FR-ACC-07).
- `transactions` and `transfers` write entries.
- `reports` reads them.

If entries belonged to `transactions`, then `accounts` and `transactions` would depend on each other, and `transfers` would depend on `transactions` (ADR-0001 forbids cross-feature repository access).

## Decision

- An internal module, `ledger`, owns the LedgerEntry concept, the ADR-0003 balance query, the "account has entries" check and the reassignment of entries to another category.
- `ledger` has no HTTP routes, no request or response schemas, and no business workflows. Business rules for creating entries stay in `transactions` and `transfers`.
- `ledger` imports only `core`. Features call it as a lower module (ADR-0019).
- `transactions` has no models of its own; income and expense records are ledger entries.
- `ledger` also implements the category reassignment interface for entries (ADR-0018).

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Entries owned by `transactions` | Creates an `accounts` ↔ `transactions` cycle, and forces `transfers` to depend on `transactions`. |
| Entries owned by `accounts` | Puts transaction and transfer data access inside `accounts`, which then grows into a second transactions module. |
| Separate entry stores per feature | Contradicts the single ledger concept of ADR-0004, and the balance would need several queries. |

## Consequences

- The module graph stays acyclic, and the balance query has exactly one home.
- `ledger` is a shared dependency; changes to it affect `accounts`, `transactions`, `transfers` and `reports`, so they need care.
- The directory structure gains `app/ledger/`.

## Related Requirements

FR-ACC-04, FR-ACC-06, FR-ACC-07, FR-ACC-08, FR-TXN-01 to 09, FR-TRF-01 to 07, FR-REP-00, NFR-MNT-01; ADR-0001, ADR-0003, ADR-0004, ADR-0010.
