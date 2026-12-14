# ADR-0019: Module dependency rules

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | D2 proposals P-05 and P-06, with the owner's scope clarification and E2 correction |

## Context

ADR-0001 defines feature modules with four layers, and says a feature may call another feature's service, never its repository. It does not say which services may call which. Without a rule, cycles appear naturally (for example `accounts` ↔ `transactions`, `categories` ↔ `budgets`, `budgets` ↔ `reports`). The owner asked for the scope of the rule and its exceptions to be explicit.

## Decision

**1. Fixed module order for service-to-service calls.** A service may call only the services of modules **below** it in this order, lowest first:

| Rank | Modules |
|---|---|
| 0 | `core` |
| 1 | `ledger` (ADR-0015), `auth` |
| 2 | `categories`, `accounts` |
| 3 | `transactions`, `transfers`, `reports.queries` |
| 4 | `budgets` |
| 5 | `reports.service` |

Modules of the same rank do not call each other. The rule governs **service-to-service calls**, including calls from a service into `ledger`.

**2. Models (P-05).** A `models.py` imports only `core` (the declarative base and shared types). Foreign keys refer to other modules' tables by name. No ORM relationship is declared across modules.

**3. Explicit exceptions:**

| ID | Exception | Basis |
|---|---|---|
| E1 | Every router may use `auth.dependencies.current_user` and `core`. A router calls only its own module's service. | ADR-0006, ADR-0016 |
| E2 | Services outside `auth` receive the user as a `core.identity.UserContext` (or its plain values). They never import `auth.models` or call the `auth` service. | ADR-0016 |
| E3 | `reports.queries` may read any module's models. `budgets.service` may call `reports.queries` for spent amounts. | ADR-0010 |
| E4 | The category reassignment interface is defined in `categories` and implemented structurally by `ledger` and `budgets` without importing `categories`. Only `app.main` wires them. | ADR-0018 |
| E5 | `app.main` (composition root), the Alembic model registry and the tests sit outside the order and may import any module. | — |
| E6 | `auth` is called by no other service. Its only outward surface is the `current_user` dependency and `UserContext`. | ADR-0016 |

**4. Enforcement.** A code review checklist item covers this rule. Automated enforcement (for example import-linter) is not adopted in v1.0 (D2 open question Q-01).

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Any service may call any other | Cycles appear and are found only at import time or in review. |
| Events or a message bus between modules | Hides control flow and makes one-transaction operations harder (ADR-0008). |
| Full ORM relationships across modules | Convenient navigation, but creates import cycles between model files and hidden lazy loads. |

## Consequences

- Cycles are impossible as long as the order is followed. A change to a low module can affect modules above it, never below.
- Cross-module data navigation uses explicit queries rather than ORM relationships.
- Adding a module means choosing its rank. Needing to call a higher module signals a design problem to resolve by review.

## Related Requirements

NFR-MNT-01, NFR-MNT-04, OBJ-06; ADR-0001, ADR-0006, ADR-0010, ADR-0015, ADR-0016, ADR-0018.
