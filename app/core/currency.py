"""Currencies and countries (FR-CUR-01 to 04, ADR-0029, D6 §8.1 and §8.2).

The one central place for currency validation (FR-CUR-03):

- ISO data comes from vendored files in `app/core/data` (DR-19), never from the network.
- `check_allow_list`, `check_country_map` and `check_fallback` are the startup rules that
  `core.config` applies (FR-CUR-02, RC-02-AC5, DR-20).
- `Currency` is the schema type every module uses for currency input: any case in,
  upper case out, allow-list membership checked (422 `unsupported_currency`).
- `resolve_registration_currency` implements the ADR-0029 resolution order.
"""

import json
from functools import cache
from pathlib import Path
from typing import Annotated

from pydantic import BeforeValidator, WithJsonSchema
from pydantic_core import PydanticCustomError

_DATA = Path(__file__).parent / "data"
MAX_MINOR_UNITS = 2  # FR-CUR-02: v1.0 money has at most two decimals


@cache
def iso4217_minor_units() -> dict[str, int]:
    """ISO 4217 code to minor units, from the vendored list (DR-19)."""
    data = json.loads((_DATA / "iso4217.json").read_text(encoding="utf-8"))
    units: dict[str, int] = data["minor_units"]
    return units


@cache
def iso3166_alpha2() -> frozenset[str]:
    """The officially assigned ISO 3166-1 alpha-2 codes (DR-19). `#` lines are the header."""
    lines = (_DATA / "iso3166-alpha2.txt").read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip() for line in lines if line.strip() and not line.startswith("#"))


def check_allow_list(codes: list[str]) -> list[str]:
    """FR-CUR-02: refuse an unknown code or one with more than two minor units.

    Returns the codes upper-cased and de-duplicated, in configured order.
    """
    if not codes:
        raise ValueError("at least one currency is required")
    units = iso4217_minor_units()
    result: list[str] = []
    for code in (raw.strip().upper() for raw in codes):
        if code not in units:
            raise ValueError(f"{code!r} is not an ISO 4217 currency code")
        if units[code] > MAX_MINOR_UNITS:
            raise ValueError(f"{code} has {units[code]} decimal places; at most 2 are allowed")
        if code not in result:
            result.append(code)
    return result


def check_country_map(mapping: dict[str, str], allowed: list[str]) -> dict[str, str]:
    """DR-20 and RC-02-AC5: every key an assigned alpha-2 code, every value allowed."""
    countries = iso3166_alpha2()
    result: dict[str, str] = {}
    for raw_key, raw_value in mapping.items():
        key, value = raw_key.strip().upper(), raw_value.strip().upper()
        if key not in countries:
            raise ValueError(f"key {key!r} is not an assigned ISO 3166-1 alpha-2 code")
        if value not in allowed:
            raise ValueError(f"value for {key} is not on the currency allow-list")
        result[key] = value
    return result


def check_fallback(code: str, allowed: list[str]) -> str:
    """ADR-0029 item 6: the fallback currency must be on the allow-list."""
    code = code.strip().upper()
    if code not in allowed:
        raise ValueError("the fallback currency is not on the currency allow-list")
    return code


# The allow-list the `Currency` schema type checks. `create_app` sets it from Settings
# before any request (D6 §2.3 step 2).
# shortcut: one allow-list per process; two apps with different lists in one process (only
# tests do that) see the one configured last. Upgrade to request-scoped context if needed.
_allowed: frozenset[str] = frozenset()


def configure_currencies(codes: list[str]) -> None:
    global _allowed
    _allowed = frozenset(codes)


def allowed_currencies() -> frozenset[str]:
    return _allowed


_UNSUPPORTED = "unsupported_currency"
_UNSUPPORTED_MESSAGE = "Use a supported ISO 4217 currency code."


def parse_currency(value: object) -> str:
    """Case-insensitive input, upper-case result, allow-list membership (FR-CUR-01, 04)."""
    if not isinstance(value, str):
        raise PydanticCustomError(_UNSUPPORTED, _UNSUPPORTED_MESSAGE)
    code = value.upper()
    if code not in _allowed:  # also rejects anything that is not exactly 3 letters
        raise PydanticCustomError(_UNSUPPORTED, _UNSUPPORTED_MESSAGE)
    return code


Currency = Annotated[
    str,
    BeforeValidator(parse_currency),
    WithJsonSchema({"type": "string", "pattern": "^[A-Za-z]{3}$", "examples": ["EGP"]}),
]


def resolve_registration_currency(
    default_currency: str | None,
    country: str | None,
    mapping: dict[str, str],
    fallback: str,
) -> str:
    """ADR-0029 items 1 to 3: an explicit (already validated) currency wins; otherwise the
    country's mapped currency; otherwise the fallback. A malformed or unassigned country is
    never an error, it simply gets the fallback (RC-02-AC3)."""
    if default_currency is not None:
        return default_currency
    if country is not None:
        mapped = mapping.get(country.strip().upper())
        if mapped is not None:
            return mapped
    return fallback
