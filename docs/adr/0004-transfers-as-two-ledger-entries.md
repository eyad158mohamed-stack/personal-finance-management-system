# ADR-0004: Transfers modelled as a record owning two ledger entries

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-04 |

## Context

The SRS defines a transfer as a movement between two of the user's accounts in the same currency, "recorded as a linked pair of entries so both balances stay correct", and neither income nor expense. Transfers must be atomic on create, edit and delete (FR-TRF-02, FR-TRF-05), have no category (FR-TRF-06), and must never count in performance figures (FR-TRF-04, FR-REP-00).

## Decision

- The domain has one **ledger entry** concept with four kinds: `income`, `expense`, `transfer_out`, `transfer_in`.
- A **Transfer** record owns exactly two entries: an out leg in the source account and an in leg in the destination account, with the same amount and date, same user and same currency.
- Income and expense entries have a category of the matching type; transfer legs have none.
- Account balance = opening balance + sum of signed entries (income and transfer_in positive, expense and transfer_out negative).
- Performance figures read only `income` and `expense` entries (enforced in one place, ADR-0010).
- Creating, editing or deleting a transfer changes both legs in one database transaction (ADR-0008).
- Whether entries are stored in one table or several is decided in Phase 3; this ADR fixes the concept only.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| A single transfer record with source and destination, not stored as entries | Departs from the SRS wording ("linked pair of entries") and would need an SRS clarification; balance needs three sums and the activity list needs a union. |

## Consequences

- Balance logic is one sum; an account's activity list (FR-TRF-06) is one query over entries.
- Double-entry style matches common finance-software practice.
- Risk: a report query that forgets the kind filter would include transfers. Mitigated by the single reporting module (ADR-0010) and AC-09 tests.
- The "exactly two legs, same amount, same currency" invariant must be protected by the service and by database constraints designed in Phase 3.

## Related Requirements

FR-TRF-01 to FR-TRF-07, FR-ACC-04, FR-ACC-08, FR-REP-00, FR-BUD-04, AC-06, AC-09.
