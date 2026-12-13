# ADR-0001: Modular monolith organised by feature, with four layers per feature

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-01 |

## Context

The SRS requires a layered architecture (routers → services → repositories → models) with no business rules in route handlers (NFR-MNT-01). The system is built by one developer, phase by phase (SRS 8.4), at small-to-medium scale (SRS 8.3). Money operations such as transfers must be atomic (FR-TRF-02, FR-ACC-08).

## Decision

- PFMS is one deployable service: a **modular monolith**.
- Code is packaged **by feature**: `auth`, `accounts`, `transactions`, `transfers`, `categories`, `budgets`, `reports`. Each feature contains the same four layers: router, service, repository, models (plus Pydantic schemas).
- A shared `core` package holds configuration, database session handling, security primitives, the currency registry, the clock, error types, logging, the email backend and the rate limiter.
- Dependency rules:
  - Routers depend on services; services depend on repositories and `core`; repositories depend on models and `core`. Nothing in a lower layer imports a higher layer.
  - A feature may call another feature's **service**, never its repository.
  - `reports` is read-only and may query other features' models directly (see ADR-0010).
- Interfaces (Python `Protocol`) are introduced only where there are two real implementations: the email backend and the clock (see ADR-0011).

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Monolith packaged by layer | A feature is scattered across four folders; cross-feature coupling is hidden. |
| Hexagonal / clean architecture with ports and adapters everywhere | Many single-implementation interfaces and duplicate domain/ORM mapping; too heavy for the scope. |
| Microservices | Distributed transactions would make FR-TRF-02 and FR-ACC-08 much harder; operational cost far above the need. |

## Consequences

- Everything about one feature is in one folder, which helps learning, review and future extraction.
- Cross-feature calls go through services, so each business rule has one home.
- Layer rules are enforced by review; an automated import check can be added later if useful.
- One process and one database keep transactions simple and local.

## Related Requirements

NFR-MNT-01, NFR-MNT-04, NFR-MNT-06, OBJ-06, FR-TRF-02, FR-ACC-08, FR-CUR-03.
