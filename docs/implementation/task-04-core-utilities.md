# Task 4: core utilities (`core.currency`, `core.clock`, `core.money`, ISO data)

| Field | Value |
|---|---|
| Branch | `feat/task-04-core-utilities` (from `main` at 13a0563) |
| Requirements | FR-CUR-01 to 04, FR-TXN-03, FR-TXN-08, NFR-REL-03, NFR-API-05, NFR-TST-06, AC-05, AC-12, AC-15 |
| Design sources | D2 §4.3 (money contract), D3 §1.4 and §5.3, D6 §2.2, §5, §8, §11; ADR-0011, ADR-0029, ADR-0032; DR-04, DR-19, DR-20, DR-23 |
| Status | Technically complete; PR open (owner merges) |

## What was built and why

| File | Purpose |
|---|---|
| `app/core/data/iso4217.json` | ISO 4217 code → minor units, generated from SIX List One (published 2026-09-17). DR-19: vendored, no runtime dependency or network. |
| `app/core/data/iso3166-alpha2.txt` | The 249 officially assigned ISO 3166-1 alpha-2 codes (Debian iso-codes). Reserved codes (`UK`, `EU`, `XK`) are absent on purpose (DR-19). |
| `app/core/currency.py` | The single place for currency rules (FR-CUR-03): startup checks (unknown code, more than 2 decimals, mapping keys and values, fallback), the `Currency` schema type (case-insensitive in, upper-case out, allow-list, 422 `unsupported_currency`) and the ADR-0029 registration resolution. |
| `app/core/clock.py` | `Clock` protocol, `SystemClock`, `FixedClock`, `user_today()`, IANA validation (`TimeZone` type, `tzdata` bundled), month helpers, the `get_clock` dependency. |
| `app/core/money.py` | `Money`, `PositiveMoney` and `AggregateMoney` exactly as D2 §4.3; `check_aggregate` (DR-04). |
| `app/core/config.py` | New settings `PFMS_CURRENCIES`, `PFMS_COUNTRY_CURRENCY_MAP`, `PFMS_FALLBACK_CURRENCY`, validated through `core.currency`. |
| `app/core/errors.py` | A 422 whose field errors are all `unsupported_currency` carries that as its top-level `code` (D5 §4.2 lists it as a code). |
| `app/main.py` | Configures the allow-list and stores a `SystemClock` on `app.state`. |

## How it works

**Money.** The validator receives the raw JSON value. Anything that is not a string is refused with `money_type` before `Decimal` is ever called, so a JSON number never passes through `float`. Strings must match `^-?[0-9]{1,12}(\.[0-9]{1,2})?$`; this one pattern enforces "at most 2 decimals" (which PostgreSQL would otherwise round silently, D3 §1.4), the ±999,999,999,999.99 range and the absence of exponents and NaN. The value is quantized to exactly 2 places. Output is always a 2-decimal string. `AggregateMoney` is output-only; building a response model with a value beyond ±999,999,999,999,999,999.99 raises `AggregateOutOfRange`, which the error handler turns into 422 `aggregate_out_of_range`. Because the check sits in the type, no service can forget it.

**Currency.** The allow-list is validated once at startup (ISO data, ≤ 2 minor units). Every currency field in every later schema uses the `Currency` type, so adding `CAD` is a configuration change only (AC-15).

**Clock.** Code never calls `datetime.now()` for business rules. `user_today(clock, tz)` converts the UTC instant to the user's zone, so a Kiritimati user (UTC+14) can record a transaction dated their local today while it is still yesterday in UTC (AC-12).

## Interview notes

- Why strings for money? JSON numbers are IEEE-754 doubles in most clients; `0.1 + 0.2 != 0.3`. Strings plus `Decimal` keep values exact end to end.
- Why check decimals in the app when the column is `NUMERIC(14,2)`? The column rounds (`1.005` → `1.01`); only the boundary can reject.
- Why inject a clock? Date rules ("not after today") would otherwise be untestable at midnight and across time zones.
- Trade-off: the `Currency` type reads a process-wide allow-list set at startup. Simple and fast; the limit is one allow-list per process (documented as a shortcut).

## Tests added

| File | Covers |
|---|---|
| `tests/unit/core/test_money.py` | T-MON-3, T-AGG-1, T-AGG-2, AC-05 at unit level, OpenAPI patterns |
| `tests/unit/core/test_currency.py` | AC-15, FR-CUR-02 refusals, DR-19, DR-20, RC-02-AC5, ADR-0029 resolution |
| `tests/unit/core/test_clock.py` | AC-12 at unit level (Cairo, Kiritimati, New York), IANA validation |
| `tests/api/core/test_core_types.py` | 422 codes through the real handlers, round trip, aggregate error over HTTP |

## Self-audit findings

| # | Severity | Finding | Fix |
|---|---|---|---|
| F-1 | Medium | `Money` rejected `Decimal` values from application code, so response models could not be built from stored values (500). | Accept a finite `Decimal`, checked through the same pattern; regression test `test_stored_decimals_are_accepted_from_application_code`. |
| F-2 | Low | A test used `pytest.skip`, which CI treats as a failure (D8 §7). | Removed; behaviour covered by its own test. |
| F-3 | Info | Narrowing the allow-list without updating the default mapping stops startup. This is the required RC-02-AC5 behaviour; test added. | — |

Security review: no secrets, no network access at runtime, inputs never echoed in 422 bodies (`test_unsupported_currency_code`), no `float` in money paths.

## Known limitations

- ISO data is refreshed manually (rare; source and date are in each file header).
- The allow-list is process-wide (see interview notes).
