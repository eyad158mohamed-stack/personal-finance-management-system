# ADR-0018: Category reassignment interface

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | D2 proposal P-04 |

## Context

A user category that is in use can be deleted only with a replacement of the same type. Its transactions and budgets are reassigned in one database transaction, and the deletion is rejected with a conflict if this would create a duplicate budget (FR-CAT-05). `budgets` depends on `categories` to validate a budget's category (FR-BUD-01). If `categories` also called `budgets` to reassign, the two would depend on each other.

## Decision

1. `categories` defines a small interface, a Python `Protocol`, with two operations for a given user:
   - "Is category X in use?"
   - "Reassign references from X to Y."
2. `ledger` (entries) and `budgets` (budgets) each provide an implementation. They satisfy the Protocol structurally, so neither imports `categories` for it.
3. `app.main`, the composition root, registers both implementations with the `categories` service at startup.
4. Delete-with-replacement runs inside one service operation and one transaction (ADR-0008, ADR-0020):
   - check the replacement category (owned or system, same type);
   - call every registered implementation;
   - delete the category.

   The `budgets` implementation raises `Conflict` if a duplicate budget for the same category, month and currency would result, and the whole operation rolls back.
5. This interface is allowed under ADR-0001's rule because it has two real implementations.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| `categories` imports `budgets` | Creates a `categories` ↔ `budgets` cycle. |
| `budgets` owns category deletion | Puts a categories use case in the wrong module. |
| Reassignment through database cascades (`ON UPDATE`) | Cannot express "replace with category Y" or the budget conflict rule. |

## Consequences

- No cycle between `categories`, `budgets` and `ledger`.
- A future module that references categories (for example recurring templates) adds an implementation and one registration line.
- A forgotten registration would leave references behind. An integration test of AC-07 covering both entries and budgets protects against this.

## Related Requirements

FR-CAT-03, FR-CAT-05, FR-BUD-01, FR-BUD-02, AC-07; ADR-0001, ADR-0008, ADR-0015, ADR-0019.
