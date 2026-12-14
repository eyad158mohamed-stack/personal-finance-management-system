# ADR-0029: Registration currency resolution and startup validation

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Complements | ADR-0011 (configuration and the currency registry), ADR-0012 |
| Records | DQ-03 |
| Requirement source | Requirements-change register v1.1 (approved), RC-02 (CR-2): RC-02.1 (addition to FR-AUTH-01), RC-02.2 (FR-AUTH-12, Should), RC-02.3 (FR-CUR-05, Must), acceptance criteria RC-02-AC1 to AC9 |
| Source AD | D3 v0.7: DQ-03, F-01, F-02. D4 scope v0.7 (approved 2026-12-13): MD-5, Q-1, Q-2, Q-4, R-1, R-3. D4 v0.2 (approved 2026-12-13): OD-9 item N-11; SD-02, SD-03. D4 follow-up governance report v0.4 (approved): NA-7, G-3, AM-6. Owner decisions on the review of this ADR, 2026-12-13: Q-6 (valid country code), Q-4 (binding until D2 v0.7 and D3 v0.8). |

## Context

The owner decided DQ-03 in D3: a configurable country-to-currency mapping suggests the default currency at registration, the user may override it, the result must be on the allow-list, and a currency change never converts balances. D3 left two follow-up items open: where the country comes from (F-01) and the mapping's edge cases (F-02).

MD-5 (scope v0.7) answered both: optional `country` and `default_currency` inputs, a configurable fallback currency (initially EGP), one resolution function shared with a public suggestion endpoint, and startup validation of every mapping entry and the fallback. These inputs and the endpoint are not in SRS v0.3. Under G-3 the SRS is not changed. The approved requirements-change register records them as RC-02 and is the requirement source for this ADR.

AM-6 placed the resolution function in `core.currency` and the suggestion endpoint in the `auth` router. OD-9 (N-11) added two startup rules: no database connection is required at startup, and the breached-password blocklist is loaded and validated at startup.

ADR-0011 already makes the application refuse to start on an invalid currency list, and on the in-memory email backend or the Mailpit host in production. It does not cover the mapping, the fallback or the blocklist.

## Decision

**1. Registration inputs (MD-5; RC-02.1)**

In addition to email, password and full name, the client may send:
- `country`: optional; an ISO 3166-1 alpha-2 code, case-insensitive on input. The schema accepts any string, so a malformed country is not a validation error (R-3; D4 SD-03). A **valid** country code is a value that, compared case-insensitively, is a member of the ISO 3166-1 alpha-2 list of officially assigned codes; a value that only has the two-letter format but is not an assigned code is not valid and is treated as malformed (owner decision Q-6);
- `default_currency`: optional; an explicit override.

**2. Resolution, in order (MD-5, R-3)**

1. If `default_currency` is present, it must pass the central currency validation, including the allow-list (FR-CUR-03). If it fails, the result is **422**. If it passes, it is used.
2. Otherwise, if `country` is a valid code with an entry in the configured country-to-currency mapping, the mapped currency is used.
3. Otherwise, when the country is **missing, malformed or unmapped**, the configured **fallback currency** is used. A malformed country, including a two-letter value that is not an assigned ISO 3166-1 alpha-2 code (item 1), is not an error.

An explicitly supplied `default_currency` that is not supported returns 422. It never falls back.

**3. One resolution function (MD-5, AM-6)**

- The resolution function lives in **`core.currency`**, next to the `CurrencyRegistry` (ADR-0011).
- Registration and the suggestion endpoint both call it, so a client's preselection always matches what registration would choose for the same country (RC-02-AC4).
- In registration, resolution runs before the password policy, the hashing and the first SQL statement (ADR-0025 item 5).

**4. Suggestion endpoint (MD-5, Q-2, AM-6; RC-02.2, FR-AUTH-12)**

- A **public, read-only** endpoint takes a country code and returns the suggested currency, using steps 2 and 3 of item 2.
- It is served by the **`auth` router**. It has **no database Session**, touches no database and calls no service that does. Like the OpenAPI endpoints in D2 §7.2, it uses only the middleware and header steps.
- Its path and schema are defined in D5 (D5-RC02-3).
- FR-AUTH-12 has priority **Should**. If the endpoint is not delivered in v1.0, RC-02-AC4 and the suggestion half of RC-02-AC9 do not apply; registration is unaffected (register §5).

**5. Not stored (MD-5; RC-02-AC6)**

The country is used only for this resolution. It is not persisted in the user's record or any other application data store. Only the resolved `default_currency` is stored (D3 §4.1, §14.2).

**6. Configuration (Q-1, MD-5; RC-02.3, FR-CUR-05)**

- The country-to-currency mapping and the fallback currency are configuration, held in the validated Settings object (ADR-0011).
- When no fallback is explicitly configured, the fallback is **EGP** (RC-02-AC8).
- Changing the configured fallback to another supported currency changes the fallback for subsequent registration and suggestion requests (RC-02-AC9).

**7. Startup validation (R-1, N-11)**

The application refuses to start, before serving any request, if:
- the fallback currency is not on the supported allow-list;
- **any** entry of the country-to-currency mapping references a currency that is not on the allow-list. Every entry is validated. An invalid entry is never skipped and never replaced by the fallback (RC-02-AC5);
- the PWD-05 breached-password blocklist cannot be loaded and validated: the file must be present, carry version metadata (PWD-08) and not be empty.

**No database connection is required at startup.** The connection pool connects lazily (D4 SD-02). How liveness and readiness are reported is not decided here; D6 and D7 define it (OD-9 clarification).

Secret values are never logged when a check fails. Which module loads the blocklist (`core.security` or `auth`) is a D6 detail (R-D2-04).

**8. No balance conversion (DQ-03)**

Changing a user's or an account's default currency never converts any balance. This ADR adds nothing to that rule; it is recorded here because DQ-03 is recorded here.

**9. Tests (inputs to D8)**

T-RC02-AC1 to T-RC02-AC9 (requirements-change register §4.4), one per acceptance criterion. No D4 concurrency test applies.

### Records: owner decision recorded by this ADR

| ID | Decision as recorded (D3 §14.1, verbatim) | D3 section | Text status |
|---|---|---|---|
| DQ-03 | "Use a **configurable country-to-currency mapping** to preselect the suggested default currency during registration. The user may override the suggestion. The selected currency must still belong to the supported currency allow-list. Changing an account's or user's default currency must **never convert existing balances**." | §4.1, §4.6, §14.1 | Unchanged. Its open details F-01 (source of the country) and F-02 (edge cases) are answered by MD-5 with R-1 and R-3 (items 1 to 7); D3 v0.8 marks them resolved (R-D3-10). |

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| No fallback: reject a missing or unmapped country | The owner chose a configured fallback (Q-1). |
| Reject a malformed country with 422 | The owner decided that a missing, malformed or unmapped country uses the fallback (R-3). |
| Skip an invalid mapping entry, or replace it with the fallback | The owner decided that startup fails and no entry is ever skipped or substituted (R-1). |
| Store the country | Not needed; only the chosen currency matters (MD-5, D3 §14.2). |
| Separate resolution logic for the suggestion endpoint | Its result could drift from registration (R-3). |
| Resolution function or endpoint in another module | The owner placed the function in `core.currency` and the endpoint in the `auth` router (AM-6). |
| Check database connectivity at startup | The container could not start while the database is briefly unavailable; readiness belongs to the health endpoint (N-11). |

## Consequences

- Registration has two optional inputs, and there is one more public endpoint without a Session.
- A misconfigured mapping, fallback or blocklist stops the process at startup instead of failing at runtime.
- **Not decided here:** the source and version of the ISO 3166-1 alpha-2 assigned-code list and how it is kept up to date (D6); whether startup validation also checks that every mapping key is an assigned code (D6; item 7 validates the mapped currencies and the fallback); the configuration format of the mapping (D6); input size limits on `country` (D5 schema); the suggestion endpoint's path and response (D5); liveness and readiness (D6, D7).
- **D5 follow-up (Q-6):** the registration schema keeps accepting any string for `country` (with a size limit); the suggestion endpoint returns the fallback for an unassigned code; both are documented in OpenAPI.
- **Follow-up wording, no decision reversed:** D2 v0.7 §6 `core.config` row and §7.2 public endpoints (R-D2-04, R-D2-05); D3 v0.8 §14.3 F-01 and F-02 (R-D3-10). Once accepted, this ADR is binding until D2 v0.7 and D3 v0.8 incorporate these changes; D2 and D3 are not modified now (owner decision Q-4).

## Related Requirements

FR-AUTH-01, FR-AUTH-12 (register RC-02.2), FR-CUR-01 to FR-CUR-04, FR-CUR-05 (register RC-02.3), PWD-05, PWD-08, NFR-MNT-03, NFR-REL-06, SEC-AUTHZ-04; requirements-change register RC-02, RC-02-AC1 to AC9; ADR-0011, ADR-0012, ADR-0016, ADR-0025.
