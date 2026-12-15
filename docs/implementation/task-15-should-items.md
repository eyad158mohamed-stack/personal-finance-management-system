# Task 15: Should items

Scope (handoff §G): budget copy and the currency suggestion (DR-08, DR-44).

| Item | Requirement | Where | State |
|---|---|---|---|
| Budget copy | FR-BUD-06 (Should) | Built in Task 13 with the owner's DR-08 answer; ADR-0035; `POST /api/v1/budgets/copy` | Done (PR #12) |
| Currency suggestion | FR-AUTH-12 (Should), RC-02-AC4, RC-02-AC9 | E-02 `GET /api/v1/auth/currency-suggestion?country=..` in `app/auth/router.py` | Done (this task) |
| Upcoming-budget dashboard block | FR-REP-06 (Should) | Built in Task 14 | Done (PR #13) |

## Design

E-02 calls `core.currency.resolve_registration_currency(None, country, mapping, fallback)`,
the same function registration uses (ADR-0029 item 4), so the two cannot drift. It is public,
opens no database session and never fails on the country: a missing, malformed or unmapped
value gets the configured fallback. Unknown query parameters are refused app-wide (D5 G-9).

## Tests

`tests/api/auth/test_currency_suggestion.py`:

- RC-02-AC4: for mapped, padded, unmapped, unassigned, malformed, empty and missing countries,
  the suggestion equals the currency a fresh registration gets.
- RC-02-AC9: after the fallback changes to USD, both the suggestion and registration use it.
- The route runs no SQL, and an unknown query parameter is a 422.

## Audit

- Security: public and read-only; it returns one value from configuration, with no user data and
  nothing that reveals other users. No rate limit is specified for it (D5 E-02).
- No new dependency, no schema change, no ADR change.

## Interview notes

- *Why reuse the registration function rather than a lookup in the router?* RC-02-AC4 asks for
  exactly the same answer in every case. One function makes that true by construction; the test
  then guards it.
- *Why no database session?* The answer depends only on settings, so a session would only add
  cost and a failure mode (ADR-0029: no database at startup, none needed here).
