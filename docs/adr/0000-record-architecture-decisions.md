# ADR-0000: Record architecture decisions

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | Process rule (architecture proposal v0.2, section 11) |

## Context

The SRS requires non-obvious decisions to be recorded as short Architecture Decision Records in `docs/adr/` (NFR-MNT-04) and requires traceability from requirements to the decisions behind them (SRS section 10). Phase 2 produced fourteen approved decisions (AD-01 to AD-14) in `docs/architecture/architecture-proposal.md`.

## Decision

- Each approved architectural decision is recorded as one Markdown file in `docs/adr/`, named `NNNN-short-title.md`.
- ADR numbers 0001 to 0014 match AD-01 to AD-14. Later ADRs continue from 0015.
- Every ADR has these sections: Status, Date, Context, Decision, Alternatives Considered, Consequences, Related Requirements, Source AD.
- Status values: `Proposed`, `Accepted`, `Superseded by ADR-NNNN`, `Deprecated`.
- An accepted ADR is never edited, except to change its status. A changed decision is a new ADR that supersedes the old one, and the old one's status points to it.
- The architecture proposal stays as the decision history: it holds the full option tables and the owner's review outcome. ADRs hold the final decision in short form.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Decisions only inside the architecture documents | Decisions get edited in place, so the reasoning and history are lost. |
| Wiki or issue tracker | Not versioned with the code; the SRS asks for `docs/adr/`. |
| Heavier templates (for example MADR with full option scoring) | Option tables already exist in the proposal; repeating them adds length, not value. |

## Consequences

- Reviewers can see why the code looks the way it does, decision by decision.
- Changing a decision costs one new short file, which makes changes deliberate and visible.
- Two places mention each decision (proposal and ADR). The ADR is authoritative for the final wording; the proposal is authoritative for the history.

## Related Requirements

NFR-MNT-04, NFR-MNT-05, SRS section 10 (Traceability).
