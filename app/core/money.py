"""Money types (D2 §4.3, D3 §1.4 and §5.3, D6 §5 and §11; FR-TXN-03, NFR-REL-03, NFR-API-05).

- `Money`: every monetary input and every individual stored value in responses. Input must be
  a JSON string matching `^-?[0-9]{1,12}(\\.[0-9]{1,2})?$`, so more than two decimals, JSON
  numbers, exponents, NaN and values beyond 999,999,999,999.99 are 422 before anything else.
- `PositiveMoney`: `Money` that must be strictly positive (amounts; FR-TXN-01, FR-TRF-01,
  FR-BUD-01). An opening balance uses plain `Money` (it may be negative).
- `AggregateMoney`: output only, for computed totals. Constructing a response with a value
  outside ±999,999,999,999,999,999.99 raises `AggregateOutOfRange` (422, DR-04), so no
  out-of-range aggregate can ever be serialised.

Money is `Decimal` end to end; `float` is never used (D6 §11).
"""

import re
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, PlainSerializer, PlainValidator, WithJsonSchema
from pydantic_core import PydanticCustomError

from app.core.errors import AggregateOutOfRange

MONEY_INPUT_PATTERN = r"^-?[0-9]{1,12}(\.[0-9]{1,2})?$"
MONEY_OUTPUT_PATTERN = r"^-?[0-9]{1,12}\.[0-9]{2}$"
AGGREGATE_OUTPUT_PATTERN = r"^-?[0-9]{1,18}\.[0-9]{2}$"

MAX_MONEY = Decimal("999999999999.99")  # FR-TXN-03, D3 C-14
MAX_AGGREGATE = Decimal("999999999999999999.99")  # D3 DQ-08, C-26

_INPUT = re.compile(MONEY_INPUT_PATTERN)
_CENT = Decimal("0.01")


def parse_money(value: object) -> Decimal:
    """String-only, strict format, exact `Decimal` (D2 §4.3 items 2 and 3).

    A `Decimal` is accepted too: only application code (a stored value from the database)
    can supply one, since parsed JSON never contains a Decimal. It is checked by formatting
    it, so it obeys exactly the same pattern.
    """
    if isinstance(value, Decimal) and value.is_finite():
        value = f"{value:f}"
    if not isinstance(value, str):  # numbers never reach Decimal, so never pass a float
        raise PydanticCustomError("money_type", 'Send money as a string, for example "12.50".')
    if not _INPUT.fullmatch(value):
        raise PydanticCustomError(
            "money_format",
            'Use up to 12 digits and at most 2 decimal places, for example "12.50".',
        )
    amount = Decimal(value).quantize(_CENT)  # exact: the pattern allows at most 2 places
    return amount if amount else Decimal("0.00")  # "-0" becomes 0.00


def _positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise PydanticCustomError("money_not_positive", "The amount must be greater than 0.")
    return value


def format_money(value: Decimal) -> str:
    """Two decimals, no exponent, no float (D2 §4.3 item 5)."""
    return f"{value.quantize(_CENT):f}"


def check_aggregate(value: Decimal) -> Decimal:
    """D6 §5: an aggregate outside the supported range is a controlled 422 (DR-04)."""
    if abs(value) > MAX_AGGREGATE:
        raise AggregateOutOfRange()
    return value


_serialize = PlainSerializer(format_money, return_type=str)

Money = Annotated[
    Decimal,
    PlainValidator(parse_money),
    _serialize,
    WithJsonSchema(
        {"type": "string", "pattern": MONEY_INPUT_PATTERN, "examples": ["12.50"]},
        mode="validation",
    ),
    WithJsonSchema(
        {"type": "string", "pattern": MONEY_OUTPUT_PATTERN, "examples": ["12.50"]},
        mode="serialization",
    ),
]

PositiveMoney = Annotated[Money, AfterValidator(_positive)]


_AGGREGATE_TEXT = re.compile(r"^-?[0-9]+\.[0-9]{2}$")


def _aggregate(value: object) -> Decimal:
    # Filled by services from SQL sums, never from client input. FastAPI may re-validate an
    # already serialised response, so the 2-decimal string form is accepted too.
    if isinstance(value, str) and _AGGREGATE_TEXT.fullmatch(value):
        value = Decimal(value)
    if not isinstance(value, Decimal):
        raise TypeError("AggregateMoney needs a Decimal")
    return check_aggregate(value)


AggregateMoney = Annotated[
    Decimal,
    PlainValidator(_aggregate),
    _serialize,
    WithJsonSchema(
        {"type": "string", "pattern": AGGREGATE_OUTPUT_PATTERN, "examples": ["1300.00"]},
    ),
]
