"""`core.money` (D2 §4.3, D3 §1.4 and §5.3): T-MON-3, T-AGG-1 and T-AGG-2 at unit level."""

from decimal import Decimal

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from app.core.errors import AggregateOutOfRange
from app.core.money import (
    AggregateMoney,
    Money,
    PositiveMoney,
    check_aggregate,
    format_money,
)

pytestmark = pytest.mark.unit


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: PositiveMoney
    opening: Money = Decimal("0.00")


class Out(BaseModel):
    amount: Money
    total: AggregateMoney


def error_code(exc: ValidationError) -> str:
    return str(exc.errors()[0]["type"])


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12.5", Decimal("12.50")),
        ("12.50", Decimal("12.50")),
        ("12", Decimal("12.00")),
        ("0.01", Decimal("0.01")),
        ("999999999999.99", Decimal("999999999999.99")),
    ],
)
def test_accepts_strings_up_to_two_decimals(raw: str, expected: Decimal) -> None:
    value = In(amount=raw).amount
    assert value == expected
    assert value.as_tuple().exponent == -2  # always held with exactly two places


def test_twelve_and_a_half_are_the_same_value() -> None:
    assert In(amount="12.5").amount == In(amount="12.50").amount


BAD_FORMATS = [
    "1.005", "0.001", "1.000", "1e3", "1E3", "NaN", "Infinity", "+1.00", "1,000.00",
    " 1.00", "1.00 ", "", ".5", "5.", "1000000000000.00", "--1", "0x10", "١٢",
]  # fmt: skip


@pytest.mark.parametrize("raw", BAD_FORMATS)
def test_rejects_bad_format(raw: str) -> None:
    with pytest.raises(ValidationError) as caught:
        In(amount=raw)
    assert error_code(caught.value) == "money_format"


@pytest.mark.parametrize("raw", [12.5, 12, True, None, ["1"], {"v": "1"}])
def test_rejects_non_strings(raw: object) -> None:
    with pytest.raises(ValidationError) as caught:
        In(amount=raw)
    assert error_code(caught.value) == "money_type"


def test_json_number_is_rejected_before_any_float_conversion() -> None:
    with pytest.raises(ValidationError) as caught:
        In.model_validate_json('{"amount": 0.1}')
    assert error_code(caught.value) == "money_type"


@pytest.mark.parametrize("raw", ["0", "0.00", "-0.01", "-5"])
def test_positive_money_rejects_zero_and_negative(raw: str) -> None:
    with pytest.raises(ValidationError) as caught:
        In(amount=raw)
    assert error_code(caught.value) == "money_not_positive"


def test_plain_money_allows_negative_and_normalises_negative_zero() -> None:
    assert In(amount="1", opening="-999999999999.99").opening == Decimal("-999999999999.99")
    zero = In(amount="1", opening="-0.00").opening
    assert zero == 0 and not zero.is_signed()


def test_serialises_as_two_decimal_strings() -> None:
    out = Out(amount=Decimal("12.5"), total=Decimal("1300"))
    assert out.model_dump(mode="json") == {"amount": "12.50", "total": "1300.00"}
    assert format_money(Decimal("-0.10")) == "-0.10"


def test_sums_are_exact() -> None:
    """AC-05 at unit level: 0.10 + 0.20 + 0.30 is exactly 0.60."""
    total = sum((In(amount=v).amount for v in ("0.10", "0.20", "0.30")), Decimal(0))
    assert format_money(total) == "0.60"


def test_aggregate_beyond_individual_limit_is_returned_exactly() -> None:
    """T-AGG-1."""
    big = Decimal("999999999999999999.99")
    dumped = Out(amount=Decimal("1"), total=big).model_dump(mode="json")
    assert dumped["total"] == "999999999999999999.99"
    assert check_aggregate(-big) == -big


def test_aggregate_outside_range_is_a_controlled_error() -> None:
    """T-AGG-2: AggregateOutOfRange (422 aggregate_out_of_range), never silent rounding."""
    too_big = Decimal("1000000000000000000.00")
    with pytest.raises(AggregateOutOfRange):
        check_aggregate(too_big)
    with pytest.raises(AggregateOutOfRange):
        Out(amount=Decimal("1"), total=-too_big)


def test_aggregate_accepts_its_own_serialised_form() -> None:
    assert Out.model_validate({"amount": "1.00", "total": "1300.00"}).total == Decimal("1300.00")


def test_aggregate_refuses_other_types() -> None:
    with pytest.raises(TypeError):
        Out(amount=Decimal("1"), total=1.5)


def test_openapi_documents_strings_with_patterns() -> None:
    validation = In.model_json_schema(mode="validation")["properties"]["amount"]
    serialization = Out.model_json_schema(mode="serialization")["properties"]
    assert validation["type"] == "string"
    assert validation["pattern"] == r"^-?[0-9]{1,12}(\.[0-9]{1,2})?$"
    assert serialization["amount"]["pattern"] == r"^-?[0-9]{1,12}\.[0-9]{2}$"
    assert serialization["total"]["pattern"] == r"^-?[0-9]{1,18}\.[0-9]{2}$"


def test_stored_decimals_are_accepted_from_application_code() -> None:
    """Values loaded from NUMERIC(14,2) arrive as Decimal; the same pattern still applies."""
    assert Out(amount=Decimal("12.50"), total=Decimal("0")).amount == Decimal("12.50")
    with pytest.raises(ValidationError):
        Out(amount=Decimal("1.005"), total=Decimal("0"))
    with pytest.raises(ValidationError):
        Out(amount=Decimal("NaN"), total=Decimal("0"))
