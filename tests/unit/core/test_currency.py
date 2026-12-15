"""`core.currency` (FR-CUR-01 to 04, ADR-0029, DR-19, DR-20; AC-15 and T-CFG-1 subset)."""

from collections.abc import Iterator

import pytest
from pydantic import BaseModel, ValidationError

from app.core import currency
from app.core.config import SettingsError
from app.core.currency import Currency, resolve_registration_currency
from tests.support import make_settings

pytestmark = pytest.mark.unit

DEFAULT = ["EGP", "USD", "EUR", "GBP", "SAR", "AED"]


@pytest.fixture(autouse=True)
def default_allow_list() -> Iterator[None]:
    previous = currency.allowed_currencies()
    currency.configure_currencies(DEFAULT)
    yield
    currency.configure_currencies(list(previous))


class Body(BaseModel):
    currency: Currency


def test_vendored_data_is_complete() -> None:
    units = currency.iso4217_minor_units()
    assert units["EGP"] == 2 and units["JPY"] == 0 and units["KWD"] == 3
    countries = currency.iso3166_alpha2()
    assert len(countries) == 249  # DR-19: officially assigned codes only
    assert {"EG", "GB", "US"} <= countries
    assert not {"UK", "EU", "XK"} & countries  # reserved or user-assigned (DR-19)


def test_default_settings_build_the_srs_allow_list() -> None:
    settings = make_settings()
    assert settings.currencies == DEFAULT
    assert settings.fallback_currency == "EGP"


@pytest.mark.parametrize("raw", ["egp", "EGP", "Egp"])
def test_currency_is_case_insensitive_and_upper_cased(raw: str) -> None:
    """AC-15: `egp` is accepted and returned as `EGP` (FR-CUR-04)."""
    assert Body(currency=raw).currency == "EGP"


@pytest.mark.parametrize("raw", ["JPY", "XYZ", "CAD", "EG", "EGPP", " EGP", "", 1, None])
def test_unsupported_currency(raw: object) -> None:
    """AC-15: JPY and XYZ give `unsupported_currency`; so does anything not allowed."""
    with pytest.raises(ValidationError) as caught:
        Body(currency=raw)
    assert caught.value.errors()[0]["type"] == "unsupported_currency"


def test_adding_cad_by_configuration_needs_no_code_change() -> None:
    """AC-15: a configuration with CAD accepts CAD."""
    settings = make_settings(currencies="EGP,cad", country_currency_map={"CA": "CAD"})
    currency.configure_currencies(settings.currencies)
    assert settings.currencies == ["EGP", "CAD"]
    assert Body(currency="cad").currency == "CAD"


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("EGP,KWD", "3 decimal places"),  # AC-15 / FR-CUR-02
        ("EGP,XYZ", "not an ISO 4217"),
        ("", "at least one"),
        ("EGP,,USD", "empty entry"),
    ],
)
def test_allow_list_startup_refusals(value: str, reason: str) -> None:
    with pytest.raises(SettingsError) as caught:
        make_settings(currencies=value)
    assert caught.value.variables == ["PFMS_CURRENCIES"]
    assert reason in str(caught.value)


def test_zero_decimal_currency_is_accepted_by_the_allow_list() -> None:
    """FR-CUR-02 refuses only more than two decimal places."""
    settings = make_settings(currencies="EGP,JPY", country_currency_map={})
    assert settings.currencies == ["EGP", "JPY"]


def test_mapping_value_not_allowed_stops_startup() -> None:
    """RC-02-AC5: every entry is validated; none is skipped or replaced by the fallback."""
    with pytest.raises(SettingsError) as caught:
        make_settings(country_currency_map={"EG": "EGP", "JP": "JPY"})
    assert caught.value.variables == ["PFMS_COUNTRY_CURRENCY_MAP"]


@pytest.mark.parametrize("key", ["UK", "EU", "XK", "ZZ", "EGY"])
def test_mapping_key_not_assigned_stops_startup(key: str) -> None:
    """DR-20."""
    with pytest.raises(SettingsError) as caught:
        make_settings(country_currency_map={key: "GBP"})
    assert caught.value.variables == ["PFMS_COUNTRY_CURRENCY_MAP"]


def test_mapping_is_normalised_and_read_from_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PFMS_COUNTRY_CURRENCY_MAP", '{"eg": "egp", "de": "EUR"}')
    assert make_settings().country_currency_map == {"EG": "EGP", "DE": "EUR"}


def test_fallback_must_be_allowed() -> None:
    with pytest.raises(SettingsError) as caught:
        make_settings(fallback_currency="CAD")
    assert caught.value.variables == ["PFMS_FALLBACK_CURRENCY"]
    assert make_settings(fallback_currency="usd").fallback_currency == "USD"


MAPPING = {"EG": "EGP", "US": "USD"}


@pytest.mark.parametrize(
    ("explicit", "country", "expected"),
    [
        ("USD", "EG", "USD"),  # explicit wins (ADR-0029 item 2.1)
        (None, "eg", "EGP"),  # mapped, case-insensitive
        (None, " us ", "USD"),  # surrounding whitespace removed (D6 §8.2)
        (None, "FR", "EGP"),  # assigned but unmapped -> fallback
        (None, "UK", "EGP"),  # reserved code -> fallback (DR-19)
        (None, "not a country", "EGP"),  # malformed -> fallback, never an error
        (None, None, "EGP"),  # missing -> fallback
    ],
)
def test_registration_currency_resolution(
    explicit: str | None, country: str | None, expected: str
) -> None:
    assert resolve_registration_currency(explicit, country, MAPPING, "EGP") == expected


def test_default_mapping_must_fit_a_narrowed_allow_list() -> None:
    """RC-02-AC5: removing USD from the allow-list without fixing the mapping stops startup."""
    with pytest.raises(SettingsError) as caught:
        make_settings(currencies="EGP")
    assert caught.value.variables == ["PFMS_COUNTRY_CURRENCY_MAP"]
