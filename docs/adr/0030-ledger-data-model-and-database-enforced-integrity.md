# ADR-0030: Ledger data model and database-enforced integrity

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Complements | ADR-0004, ADR-0015 |
| Records | DP-01, DP-02, DP-03, DP-14 |
| Source AD | D3 v0.7 §13 (DP-01, DP-02, DP-03 and DP-14, approved by the owner on 2026-12-13), §5 and §6.2. D4 follow-up governance report v0.4 (approved): §9 numbering and grouping (G-2). |

## Context

ADR-0004 fixes the concept: one ledger entry with four kinds, a transfer that owns exactly two entries, and balances as opening balance plus signed entries. It left the physical form to a later phase, and noted that the "exactly two legs, same amount, same currency" invariant must be protected by the service and by database constraints. ADR-0015 gives the entries one owning module, `ledger`.

D3 made the storage decisions that ADR-0004 and ADR-0017 deferred, and the owner approved them on 2026-12-13 (D3 §13). D3 §13 recorded that they were not yet ADRs, and that the planned numbering starts at ADR-0023 with small decisions grouped. The governance report v0.4 approved the grouping: this ADR records the four decisions about the ledger's shape and the integrity the database proves. Each DP is recorded in exactly one ADR (§9.3).

## Decision

The four storage decisions below are recorded as approved, without change.

| ID | Decision (D3 §13, verbatim) | D3 section | Text status |
|---|---|---|---|
| DP-01 | One `ledger_entries` table for all four kinds | §5.1, §4.10 | Unchanged |
| DP-02 | Composite FKs `(account_id, user_id, currency)` and `(transfer_id, user_id, currency)`, with `currency` copied onto entries and transfers | §4.6, §4.9, §4.10, §6.2 | Unchanged |
| DP-03 | Composite FK `(category_id, kind)` → `categories(id, type)`; `budgets.category_type` fixed to `'expense'` | §4.7, §4.8, §4.10 | Unchanged |
| DP-14 | Transfer legs copy amount and date, kept in sync by the service | §5.4 | Unchanged |

What the decisions mean for the system:

1. **One ledger table (DP-01).** Income, expense, `transfer_out` and `transfer_in` rows live in `ledger_entries`, owned by `ledger` (ADR-0015). The balance is one aggregate over one table (ADR-0003). Performance figures read only `income` and `expense` rows, filtered in one place (ADR-0010).
2. **Same owner, same currency, proved by the database (DP-02).** The composite foreign keys reject an entry or transfer whose owner or currency differs from its account, and a leg whose owner or currency differs from its transfer. `accounts.currency` is part of the referenced key, so it cannot change while referenced (FR-ACC-07, D3 §7.3).
3. **Category type proved by the database (DP-03).** An income entry can reference only an income category, an expense entry only an expense category, and a budget only an expense category. A category's type cannot change once referenced (D3 §7.3).
4. **Leg amount and date (DP-14).** The `transfers` service writes the header and both legs with the same amount and date in one transaction, on create and on edit. On edit it writes header, out leg and in leg in that fixed order, each statement affecting exactly one row (ADR-0024 item 9).
5. **What the database cannot prove.** Exactly two legs per transfer, the out leg in the source account and the in leg in the destination, and leg amount and date equal to the header's are enforced by the service (D3 §5.4). With no triggers in v1.0 (DP-06, ADR-0032), they are covered by:
   - the AC-06 tests;
   - the NFR-REL-07 recomputation test, which compares every account's balance with an independent recomputation;
   - a consistency test that every transfer has exactly two legs matching it.

## Alternatives Considered

| Decision | Alternative (rejected, D3 §13) | Why not chosen (D3 §13 rationale) |
|---|---|---|
| DP-01 | Separate tables for transactions and transfer legs | One balance query and one activity scan; matches ADR-0004 and ADR-0015 |
| DP-02 | Plain FKs with ownership and currency checked by services | The database proves same-owner, same-currency transfers (FR-TRF-03) and currency immutability (FR-ACC-07) |
| DP-03 | Type checks only in services | The database proves FR-TXN-02 and the FR-BUD-01 expense rule, and protects type immutability once used |
| DP-14 | Carry amount and date into the legs' FK with `ON UPDATE CASCADE` | Simpler; recomputation and consistency tests cover drift |

## Consequences

- Most ledger invariants are proved by the database, so a service bug produces a rejected statement rather than inconsistent data (ADR-0008).
- `currency` is stored redundantly on entries and transfers, kept equal by the composite keys. Reports and budgets can filter on the entry's currency directly (D3 §5.2).
- A category reference to a system category cannot be expressed as a composite key with `user_id`, so "own or system category" stays a service rule (ADR-0006, ADR-0017 rule 5; D3 §6.2).
- D3 v0.8 adds a "Recorded in" column to §13 (R-D3-13). No D3 wording changes for these four decisions.

## Related Requirements

FR-ACC-04, FR-ACC-07, FR-TXN-01, FR-TXN-02, FR-TRF-01 to FR-TRF-07, FR-BUD-01, FR-REP-00, FR-REP-05, SEC-AUTHZ-01, NFR-REL-02, NFR-REL-07, AC-06; ADR-0003, ADR-0004, ADR-0006, ADR-0008, ADR-0010, ADR-0015, ADR-0017, ADR-0024, ADR-0032.
