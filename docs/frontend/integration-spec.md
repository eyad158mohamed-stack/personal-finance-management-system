# Frontend integration spec

How the browser client uses the PFMS API. Every endpoint below exists in the API
(`/openapi.json`); the client invents none. Paths are under `/api/v1`.

## Conventions the client relies on

| Topic | Contract | Client behaviour |
|---|---|---|
| Bodies | JSON only; unknown fields and unknown query parameters give 422 | Sends only documented fields; drops empty query values |
| Money | Decimal string, `^-?[0-9]{1,12}(\.[0-9]{1,2})?$`; responses always have 2 decimals; aggregates up to 18 digits | Kept as strings; formatted with `Intl.NumberFormat` from the string; never summed in the browser |
| Dates | `YYYY-MM-DD`; months `YYYY-MM`; timestamps RFC 3339 UTC | "Today" and month boundaries use the profile's time zone |
| Pages | `{items, total, page, page_size}`, `page_size` at most 100 | Lists page in the UI; lookups (accounts, categories) fetch all pages |
| Errors | RFC 9457: `{type, title, status, detail, code, errors?[{location, field, code, message}]}` | `ApiError` by `code`; field errors shown on the matching input; `detail` otherwise |
| Rate limits | 429 `rate_limited` with `Retry-After` | "Too many attempts. Try again in N minutes." |
| Currencies | Never mixed by the API | Every figure is shown with its currency; multi-currency totals are listed per currency |

## Authentication and session

| Endpoint | Used by | Notes |
|---|---|---|
| `POST /auth/register` 201 | Register | Does not sign in; the client then calls sign-in with the same credentials |
| `GET /auth/currency-suggestion?country=` | Register | Public; country from the browser locale region; pre-fills the currency |
| `POST /auth/sign-in` | Sign in | Returns `{access_token, refresh_token, expires_in}` (15 min access, 7 day rotating refresh). Every credential failure is the same 401 `authentication_failed`, shown as one neutral message |
| `POST /auth/refresh` | API client | Single-flight; rotates the refresh token. Reusing an old one revokes the family, so refreshes are never parallel |
| `POST /auth/sign-out` | User menu, Settings | Best effort; local session is cleared regardless |
| `POST /auth/password-reset/request` 202 | Forgot password | Same response whether or not the email exists; the page says so neutrally |
| `POST /auth/password-reset/complete` 204 | Reset password | Token read from the URL fragment (`#token=`) and removed from the address bar; `reset_token_invalid` shows a "link can't be used" screen |
| `GET /users/me`, `PATCH /users/me` | Session restore, Settings | PATCH sends changed fields of `full_name`, `default_currency`, `time_zone` |
| `POST /users/me/password` 204 | Settings | Revokes every session, so the client signs out locally afterwards; `current_password_incorrect` on the field |
| `POST /users/me/deletion` 204 | Settings | Requires typing the email and the password; confirm button disabled until both are entered |

A 401 on any call triggers one refresh and one retry. If the refresh is rejected the session
ends with "Your session has ended. Sign in again to continue." and the user returns to sign-in, keeping the
page they were on. A network failure during refresh keeps the tokens and shows an offline
state instead of signing the user out.

Password rules shown before submit: 15 to 128 characters. The API also rejects breached
passwords and a password equal to the email (`password_policy_violation` with per-rule field
errors), which the client shows on the password field.

## Accounts

| Endpoint | Notes |
|---|---|
| `GET /accounts`, `GET /accounts/{id}` | Includes `balance` (opening balance plus all ledger entries) and `archived_at` |
| `POST /accounts` | `{name, type, currency, opening_balance}`; opening balance may be negative |
| `PATCH /accounts/{id}` | Only `name` and `currency`; type and opening balance are read-only after creation |
| `POST /accounts/{id}/archive`, `/unarchive` | Archived accounts are hidden from pickers but keep history |
| `DELETE /accounts/{id}` | 409 `account_in_use` when it has entries: the client suggests archiving instead |

Other codes shown: `account_name_taken`, `account_currency_locked`, `account_archived`.

## Categories

`GET/POST /categories`, `PATCH /categories/{id}` (name only), `DELETE /categories/{id}`.
System categories (`is_system`) are read-only and marked "Built-in". Deleting a category in use
returns 409 `category_in_use`; the client then asks for a replacement of the same type and
retries with `?replacement_category_id=`. Handles `category_type_mismatch`,
`replacement_is_same_category` and `budget_reassignment_conflict`.

## Transactions

| Endpoint | Notes |
|---|---|
| `GET /transactions` | Filters `date_from`, `date_to`, `account_id`, `category_id`, `type`, `q` (debounced search), `sort` (`-date`, `date`, `-amount`, `amount`), paging |
| `POST /transactions` | `{account_id, type, amount, date, category_id, description?, notes?}`; category type must match |
| `PATCH /transactions/{id}` | Changed fields only; `null` clears description or notes |
| `DELETE /transactions/{id}` | After confirmation |

`date_in_future` (today in the user's time zone) is also checked before submit.

## Transfers

`GET /transfers` (date range, account, sort), `POST /transfers`
`{from_account_id, to_account_id, amount, date, description}`, `PATCH` (amount, date and
description only), `DELETE`. The destination list only offers active accounts in the source
account's currency, and the two must differ (`same_account`, `currency_mismatch`). Transfers
appear on their own page and never in income, expenses or budgets.

## Budgets

`GET /budgets?month=&currency=&category_id=`, `POST /budgets` `{category_id, currency, month,
amount}`, `PATCH`, `DELETE`, `POST /budgets/copy` `{source_month, target_month}` returning
`{created, skipped}`. Responses carry `spent`, `remaining`, `percentage_used` and `status`
(`on_track` below 80 %, `warning` 80–100 %, `exceeded` above 100 %), which the client shows as
returned. Only expense categories are offered.

## Reports

| Endpoint | Screen |
|---|---|
| `GET /reports/dashboard` | Overview: month summary, balances per currency, budget status |
| `GET /reports/summary?date_from&date_to&currency` | Reports: income, expenses, net per currency |
| `GET /reports/monthly-trend?months&currency` | Charts (12 months on Reports, 6 on Overview); months without activity are zero |
| `GET /reports/spending-by-category` | Ranked categories with share |
| `GET /reports/balances` | Balance table with per-currency totals |

Performance figures exclude opening balances and transfers; balances include both (FR-REP-00).
Page copy says which kind each figure is.

## Screen states

Every data screen has: a skeleton while loading; an empty state with the next action (for
example "Add your first account"); an error state with "Try again" that also detects being
offline; success toasts named after the action ("Expense recorded."); and confirmations for
deletes and other destructive actions. Expired sessions return to sign-in with a message.

## Backend limitations and the smallest compatible changes

| Limitation | Effect | Smallest change |
|---|---|---|
| No endpoint lists supported currencies | Client keeps `VITE_SUPPORTED_CURRENCIES` in step with `PFMS_CURRENCIES` | `GET /api/v1/meta/currencies` returning the configured list |
| `PFMS_CORS_ORIGINS` is empty by default | A browser client on another origin is blocked | Set it to the frontend origin (done in `render.yaml`); the dev server uses a proxy instead |
| Reset emails are not sent on the Render demo (in-memory backend) | Reset cannot be completed there | Configure SMTP; the client already shows a notice when `VITE_RESET_EMAIL_DISABLED=true` |
| No rate-limit headers before a 429 | Client can only react to a 429 | Optional `RateLimit-*` headers |

No backend business logic was changed for the client. The only backend-side edits are
configuration: `PFMS_PASSWORD_RESET_URL` in `compose.yaml` for local reset links, and
`PFMS_CORS_ORIGINS` in `render.yaml` for the deployed static site.
