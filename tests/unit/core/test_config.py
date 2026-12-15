"""Unit tests for `core.config` (D6 §2.2; T-CFG-1 subset for the Task 3 settings)."""

import json
import logging
import os
import re
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.core.config import Settings, SettingsError, load_settings
from tests.support import TEST_JWT_KEY, TEST_JWT_KID, TEST_RL_KEY

JWT = {
    "jwt_current_kid": TEST_JWT_KID,
    "jwt_current_key": TEST_JWT_KEY,
    "rl_key_current": TEST_RL_KEY,
    # Valid in production too, so a production test fails only on what it sets.
    "email_backend": "smtp",
    "smtp_host": "smtp.example.com",
}

pytestmark = pytest.mark.unit

FAKE_DB_URL = "postgresql+psycopg://cfg_user:cfg_s3cret_value@db:5432/pfms"

# IP-literal origins already in the form a browser sends (URL Standard serialization).
CANONICAL_IP_ORIGINS = [
    "http://127.0.0.1:8000",
    "http://192.168.0.10",
    "http://[::1]:3000",
    "https://[2001:db8::1]",
    "http://[2001:db8::1:0:0:1]",  # first longest zero run compressed
    "http://[1:0:0:2::3]",  # the longer of two zero runs compressed
    "http://[2001:db8:0:1:1:1:1:1]",  # a single zero piece is not compressed
    "http://[::ffff:7f00:1]",  # IPv4-mapped, hex pieces as browsers write it
]

# IP spellings a browser accepts but rewrites, or refuses; each must be rejected.
NON_CANONICAL_IP_ORIGINS = [
    "https://0x7f.1",  # hexadecimal part
    "https://0x7f000001",  # hexadecimal integer
    "https://127.1",  # shortened
    "https://0177.0.0.1",  # octal
    "https://127.0.0.01",  # leading zero
    "https://2130706433",  # decimal integer
    "https://example.123",  # last label numeric: parsed as IPv4 by browsers, invalid
    "https://example.0x1",  # same, hexadecimal
    "http://[::ffff:127.0.0.1]",  # dotted IPv4 tail; browsers write ::ffff:7f00:1
    "http://[2001:db8:0:0:1:0:0:1]",  # zero run not compressed
    "http://[2001:db8::0:1]",  # zero run not fully compressed
    "http://[2001:db8::1:1:1:1:1]",  # single zero piece compressed
    "http://[fe80::1%25eth0]",  # zone ID
]

# Valid A-labels: each decodes to a lower-case NFC Unicode label and re-encodes to itself.
VALID_PUNYCODE_ORIGINS = [
    "https://xn--bcher-kva.example",  # bücher
    "https://xn--mnchen-3ya.example",  # münchen
    "https://xn--fiqs8s.example",  # two Han characters
    "https://xn--zca.example",  # ß, kept by non-transitional processing
    "https://www.xn--de-jg4avhby1noc0d.example",  # mixed scripts with ASCII
]

# Invalid A-labels. Chromium keeps these unchanged, so they would match; they are refused
# because no registrable name has them.
INVALID_PUNYCODE_ORIGINS = [
    "https://xn--zz.example",  # not decodable
    "https://xn--bcher-kv.example",  # truncated
    "https://xn--99999999.example",  # code point overflow
    "https://xn--.example",  # empty
    "https://xn--ascii-.example",  # decodes to ASCII only
    "https://xn--a-.example",  # decodes to ASCII only
    "https://xn---ya.example",  # alias: re-encodes as xn--ya
    "https://xn--abc.example",  # control characters
    "https://xn--bcher-2pa.example",  # upper-case Ü
    "https://xn--bucher-xyd.example",  # not NFC (u + combining diaeresis)
    "https://xn--a-bcb.example",  # starts with a combining mark
    "https://xn--ab-1ca.example",  # no-break space
    "https://xn--x-6zn.example",  # Roman numeral one, a mapped character
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Only the variables a test sets are visible; required ones get safe values."""
    for name in list(os.environ):
        if name.startswith("PFMS_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("PFMS_ENVIRONMENT", "development")
    monkeypatch.setenv("PFMS_DATABASE_URL", FAKE_DB_URL)
    monkeypatch.setenv("PFMS_JWT_CURRENT_KID", TEST_JWT_KID)
    monkeypatch.setenv("PFMS_JWT_CURRENT_KEY", TEST_JWT_KEY)
    monkeypatch.setenv("PFMS_RL_KEY_CURRENT", TEST_RL_KEY)
    return monkeypatch


def load_error(monkeypatch: pytest.MonkeyPatch, **env: str) -> str:
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(SettingsError) as exc_info:
        load_settings()
    return str(exc_info.value)


def test_defaults_match_d6() -> None:
    settings = load_settings()

    assert settings.db_pool_size == 5
    assert settings.db_max_overflow == 5
    assert settings.log_level == "INFO"
    assert settings.cors_origins == []
    assert settings.max_body_bytes == 65536
    assert settings.trusted_proxies == ["127.0.0.1"]


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_platform_database_urls_use_psycopg(monkeypatch: pytest.MonkeyPatch, scheme: str) -> None:
    monkeypatch.setenv("PFMS_DATABASE_URL", f"{scheme}://u:p@dpg-x-a/pfms")
    url = load_settings().database_url.get_secret_value()
    assert url == "postgresql+psycopg://u:p@dpg-x-a/pfms"


def test_values_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PFMS_DB_POOL_SIZE", "1")
    monkeypatch.setenv("PFMS_DB_MAX_OVERFLOW", "0")
    monkeypatch.setenv("PFMS_LOG_LEVEL", " debug ")
    monkeypatch.setenv("PFMS_CORS_ORIGINS", "https://app.example.com, http://localhost:3000")
    monkeypatch.setenv("PFMS_MAX_BODY_BYTES", "4096")
    monkeypatch.setenv("PFMS_TRUSTED_PROXIES", "10.0.0.0/8,::1, 192.168.1.10")

    settings = load_settings()

    assert settings.db_pool_size == 1
    assert settings.db_max_overflow == 0
    assert settings.log_level == "DEBUG"
    assert settings.cors_origins == ["https://app.example.com", "http://localhost:3000"]
    assert settings.max_body_bytes == 4096
    assert settings.trusted_proxies == ["10.0.0.0/8", "::1", "192.168.1.10"]


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_lists(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("PFMS_CORS_ORIGINS", value)
    monkeypatch.setenv("PFMS_TRUSTED_PROXIES", value)

    settings = load_settings()

    assert settings.cors_origins == []
    assert settings.trusted_proxies == []


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("PFMS_DB_POOL_SIZE", "0"),
        ("PFMS_DB_POOL_SIZE", "five"),
        ("PFMS_DB_MAX_OVERFLOW", "-1"),
        ("PFMS_MAX_BODY_BYTES", "4095"),
        ("PFMS_LOG_LEVEL", "VERBOSE"),
        ("PFMS_ENVIRONMENT", "staging"),
        ("PFMS_CORS_ORIGINS", "https://a.example.com,,https://b.example.com"),
        ("PFMS_CORS_ORIGINS", "https://a.example.com,"),
        ("PFMS_CORS_ORIGINS", "app.example.com"),
        ("PFMS_CORS_ORIGINS", "ftp://app.example.com"),
        ("PFMS_CORS_ORIGINS", "https://app.example.com/"),
        ("PFMS_CORS_ORIGINS", "https://app.example.com/path"),
        ("PFMS_CORS_ORIGINS", "https://app.example.com?x=1"),
        ("PFMS_CORS_ORIGINS", "https://user@app.example.com"),
        ("PFMS_CORS_ORIGINS", "https://app.example.com:99999"),
        # Non-canonical: a browser would send a different string, so it could never match.
        ("PFMS_CORS_ORIGINS", "HTTPS://app.example.com"),
        ("PFMS_CORS_ORIGINS", "https://App.Example.com"),
        ("PFMS_CORS_ORIGINS", "https://app.example.com:443"),
        ("PFMS_CORS_ORIGINS", "http://app.example.com:80"),
        ("PFMS_CORS_ORIGINS", "http://[::0001]:3000"),
        ("PFMS_CORS_ORIGINS", "http://[::ABCD]:3000"),
        # Invalid host representations.
        ("PFMS_CORS_ORIGINS", "https://bücher.example"),
        ("PFMS_CORS_ORIGINS", "https://exa_mple.com"),
        ("PFMS_CORS_ORIGINS", "https://-bad.example.com"),
        ("PFMS_CORS_ORIGINS", "https://example.com."),
        ("PFMS_CORS_ORIGINS", "https://300.1.1.1"),
        ("PFMS_CORS_ORIGINS", "http://[::1"),
        ("PFMS_CORS_ORIGINS", "http://[zz::1]:3000"),
        *(("PFMS_CORS_ORIGINS", origin) for origin in NON_CANONICAL_IP_ORIGINS),
        *(("PFMS_CORS_ORIGINS", origin) for origin in INVALID_PUNYCODE_ORIGINS),
        ("PFMS_TRUSTED_PROXIES", "proxy.internal"),
        ("PFMS_TRUSTED_PROXIES", "10.0.0.1/8"),
        ("PFMS_TRUSTED_PROXIES", "300.1.1.1"),
        ("PFMS_TRUSTED_PROXIES", "127.0.0.1,"),
    ],
)
def test_invalid_value_is_refused_naming_only_the_variable(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    message = load_error(monkeypatch, **{name: value})

    assert name in message
    assert value not in message


@pytest.mark.parametrize(
    "origin",
    [
        "https://app.example.com",
        "https://app.example.com:8443",
        "http://localhost:3000",
        "http://127.0.0.1:8000",
        *VALID_PUNYCODE_ORIGINS,
        *CANONICAL_IP_ORIGINS,
    ],
)
def test_canonical_origins_are_accepted(monkeypatch: pytest.MonkeyPatch, origin: str) -> None:
    monkeypatch.setenv("PFMS_CORS_ORIGINS", origin)

    assert load_settings().cors_origins == [origin]


@pytest.mark.parametrize("name", ["PFMS_CORS_ORIGINS", "PFMS_TRUSTED_PROXIES"])
def test_wildcard_refused_in_production(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    message = load_error(monkeypatch, PFMS_ENVIRONMENT="production", **{name: "*"})

    assert name in message
    assert "production" in message


@pytest.mark.parametrize("environment", ["development", "test"])
def test_wildcard_allowed_outside_production(
    monkeypatch: pytest.MonkeyPatch, environment: str
) -> None:
    monkeypatch.setenv("PFMS_ENVIRONMENT", environment)
    monkeypatch.setenv("PFMS_CORS_ORIGINS", "*")
    monkeypatch.setenv("PFMS_TRUSTED_PROXIES", "*")

    settings = load_settings()

    assert settings.cors_origins == ["*"]
    assert settings.trusted_proxies == ["*"]


def test_missing_required_variables_are_named(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PFMS_ENVIRONMENT")
    monkeypatch.delenv("PFMS_DATABASE_URL")

    with pytest.raises(SettingsError) as exc_info:
        load_settings()

    assert "PFMS_ENVIRONMENT" in str(exc_info.value)
    assert "PFMS_DATABASE_URL" in str(exc_info.value)


def test_error_never_contains_the_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    message = load_error(monkeypatch, PFMS_DB_POOL_SIZE="0")

    assert "cfg_s3cret_value" not in message
    assert "cfg_user" not in message


def test_error_hides_the_pydantic_chain(monkeypatch: pytest.MonkeyPatch) -> None:
    """`from None`: the ValidationError (which prints input values) is not chained."""
    monkeypatch.setenv("PFMS_DB_POOL_SIZE", "0")

    with pytest.raises(SettingsError) as exc_info:
        load_settings()

    assert exc_info.value.__cause__ is None
    assert exc_info.value.__suppress_context__


def test_secret_not_in_repr() -> None:
    settings = load_settings()

    assert "cfg_s3cret_value" not in repr(settings)
    assert "cfg_s3cret_value" not in str(settings)
    assert settings.database_url.get_secret_value() == FAKE_DB_URL


def test_direct_construction_still_works() -> None:
    """Task 2 tests build Settings directly; that must keep working."""
    settings = Settings(environment="test", database_url=FAKE_DB_URL, **JWT)

    assert settings.environment == "test"


@pytest.mark.parametrize(
    "overrides",
    [
        {"db_pool_size": 0},
        {"cors_origins": ["https://fake_user:fake_pw_9931@app.example.com"]},
        {"environment": "postgresql://fake_user:fake_pw_9931@db/pfms"},
    ],
)
def test_direct_construction_errors_hide_the_secret(overrides: dict[str, Any]) -> None:
    """D6 §2.1 on the `Settings(...)` path too, not only `load_settings()`."""
    values: dict[str, Any] = {
        "environment": "production",
        "database_url": "postgresql+psycopg://fake_user:fake_pw_9931@db:5432/pfms",
        **JWT,
        **overrides,
    }

    with pytest.raises(SettingsError) as exc_info:
        Settings(**values)

    rendered = "".join(traceback.format_exception(exc_info.value))
    assert "fake_pw_9931" not in rendered
    assert "fake_user" not in rendered
    assert exc_info.value.variables == [f"PFMS_{next(iter(overrides)).upper()}"]


LEAKY_VALUES = {
    "environment": "production",
    "database_url": "postgresql+psycopg://fake_user:fake_pw_9931@db:5432/pfms",
    "db_pool_size": 0,
    **JWT,
}


def _validate_json() -> Settings:
    return Settings.model_validate_json(json.dumps(LEAKY_VALUES))


def _validate_strings() -> Settings:
    return Settings.model_validate_strings({**LEAKY_VALUES, "db_pool_size": "0"})


def _parse_obj() -> Settings:
    with pytest.deprecated_call():
        return Settings.parse_obj(LEAKY_VALUES)


def _parse_raw() -> Settings:
    with pytest.deprecated_call():
        return Settings.parse_raw(json.dumps(LEAKY_VALUES))


def _validate_v1() -> Settings:
    with pytest.deprecated_call():
        return Settings.validate(LEAKY_VALUES)


@pytest.mark.parametrize(
    "build",
    [
        lambda: Settings(**LEAKY_VALUES),
        lambda: Settings.model_validate(LEAKY_VALUES),
        _validate_json,
        _validate_strings,
        _parse_obj,
        _parse_raw,
        _validate_v1,
    ],
    ids=[
        "init",
        "model_validate",
        "model_validate_json",
        "model_validate_strings",
        "parse_obj",
        "parse_raw",
        "validate",
    ],
)
def test_every_validation_entry_point_hides_the_secret(build: Callable[[], Settings]) -> None:
    """D6 §2.1 on every public Pydantic validation path (model_construct validates nothing)."""
    with pytest.raises(SettingsError) as exc_info:
        build()

    rendered = "".join(traceback.format_exception(exc_info.value))
    assert "fake_pw_9931" not in rendered
    assert "fake_user" not in rendered
    assert exc_info.value.variables == ["PFMS_DB_POOL_SIZE"]


def test_valid_model_validate_still_works() -> None:
    settings = Settings.model_validate({"environment": "test", "database_url": FAKE_DB_URL, **JWT})

    assert settings.database_url.get_secret_value() == FAKE_DB_URL


def test_load_failure_logs_one_sanitized_line(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """D6 §2.3 step 1: a log line naming the variable, then the failure still propagates."""
    monkeypatch.setenv("PFMS_DB_POOL_SIZE", "0")

    with caplog.at_level(logging.ERROR, logger="app.core.config"), pytest.raises(SettingsError):
        load_settings()

    assert [record.getMessage() for record in caplog.records] == [
        "config.invalid variables=PFMS_DB_POOL_SIZE"
    ]
    assert "cfg_s3cret_value" not in caplog.text


# os.environ, os.getenv, os.environb, `from os import environ` and similar spellings. The
# word "environment" (a Settings field) is not a match.
ENVIRONMENT_ACCESS = re.compile(r"\benviron(b)?\b|\bgetenv(b)?\b|\bputenv\b")


def test_environment_access_pattern() -> None:
    for code in ("os.environ['X']", "os.getenv('X')", "from os import environ", "os.environb"):
        assert ENVIRONMENT_ACCESS.search(code)
    assert not ENVIRONMENT_ACCESS.search('settings.environment == "production"')


def test_no_app_module_outside_config_reads_the_environment() -> None:
    """D6 §2.1: nothing reads `os.environ` except through Settings."""
    app_dir = Path(__file__).resolve().parents[3] / "app"
    config_file = app_dir / "core" / "config.py"
    offenders = [
        path.relative_to(app_dir.parent).as_posix()
        for path in app_dir.rglob("*.py")
        if path != config_file and ENVIRONMENT_ACCESS.search(path.read_text(encoding="utf-8"))
    ]

    assert offenders == []


@pytest.mark.parametrize("origin", VALID_PUNYCODE_ORIGINS)
def test_accepted_punycode_labels_round_trip(origin: str) -> None:
    """Each accepted A-label decodes to a Unicode label that encodes back to the same A-label."""
    host = origin.removeprefix("https://")
    for label in host.split("."):
        if label.startswith("xn--"):
            unicode_label = label[4:].encode("ascii").decode("punycode")
            assert not unicode_label.isascii()
            assert "xn--" + unicode_label.encode("punycode").decode("ascii") == label


# T-CFG-1: access-token keys (D6 §2.2, §2.3).


@pytest.mark.parametrize(
    ("env", "variable"),
    [
        ({"PFMS_JWT_CURRENT_KEY": "short"}, "PFMS_JWT_CURRENT_KEY"),
        ({"PFMS_JWT_CURRENT_KID": ""}, "PFMS_JWT_CURRENT_KID"),
        ({"PFMS_JWT_PREVIOUS_KEYS": '{"old": "short"}'}, "PFMS_JWT_PREVIOUS_KEYS"),
        (
            {"PFMS_JWT_PREVIOUS_KEYS": f'{{"{TEST_JWT_KID}": "{TEST_JWT_KEY}"}}'},
            "PFMS_JWT_PREVIOUS_KEYS",
        ),
        ({"PFMS_JWT_LEEWAY_SECONDS": "61"}, "PFMS_JWT_LEEWAY_SECONDS"),
        ({"PFMS_JWT_ISSUER": ""}, "PFMS_JWT_ISSUER"),
        (
            {
                "PFMS_ENVIRONMENT": "production",
                "PFMS_JWT_CURRENT_KEY": "pfms-development-jwt-key-not-for-production-use",
            },
            "PFMS_JWT_CURRENT_KEY",
        ),
        (
            {
                "PFMS_ENVIRONMENT": "production",
                "PFMS_JWT_CURRENT_KEY": "change-me-to-a-random-value-of-at-least-32-bytes",
            },
            "PFMS_JWT_CURRENT_KEY",
        ),
    ],
)
def test_t_cfg_1_jwt_refusals(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], variable: str
) -> None:
    message = load_error(monkeypatch, **env)

    assert variable in message
    assert "pfms-development-jwt-key" not in message


def test_jwt_defaults_and_previous_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PFMS_JWT_PREVIOUS_KEYS", '{"old": "an-old-key-that-is-at-least-32-bytes"}')

    settings = load_settings()

    assert (settings.jwt_issuer, settings.jwt_audience, settings.jwt_leeway_seconds) == (
        "pfms",
        "pfms-api",
        30,
    )
    assert "an-old-key" not in repr(settings)
    assert settings.jwt_previous_keys["old"].get_secret_value().startswith("an-old-key")


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("PFMS_ARGON2_MEMORY_KIB", "19455"),
        ("PFMS_ARGON2_TIME_COST", "1"),
        ("PFMS_ARGON2_PARALLELISM", "0"),
    ],
)
def test_dr_35_argon2_floor_in_production(
    monkeypatch: pytest.MonkeyPatch, variable: str, value: str
) -> None:
    message = load_error(monkeypatch, PFMS_ENVIRONMENT="production", **{variable: value})

    assert variable in message


def test_argon2_defaults_are_the_owasp_minimum(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = load_settings()

    assert (settings.argon2_memory_kib, settings.argon2_time_cost, settings.argon2_parallelism) == (
        19456,
        2,
        1,
    )


# Rate limiting and email (ADR-0023 items 3 and 7, ADR-0011, DR-07, DR-32; D6 §2.2)


def test_rate_limit_and_email_defaults() -> None:
    settings = load_settings()

    assert (settings.rl_sign_in_limit, settings.rl_sign_in_window_seconds) == (5, 900)
    assert (settings.rl_reset_request_limit, settings.rl_reset_request_window_seconds) == (3, 3600)
    assert (settings.rl_reset_complete_limit, settings.rl_reset_complete_window_seconds) == (5, 900)
    assert (settings.rl_reset_complete_ip_limit, settings.rl_reset_complete_ip_window_seconds) == (
        20,
        900,
    )
    assert (settings.rl_grace_seconds, settings.rl_sweep_batch) == (60, 100)
    assert settings.email_backend == "memory"
    assert settings.dev_mailcatcher_hosts == ["mailpit", "localhost", "127.0.0.1"]
    assert settings.password_reset_url is None


@pytest.mark.parametrize(
    ("env", "variable"),
    [
        ({"PFMS_RL_KEY_CURRENT": "short"}, "PFMS_RL_KEY_CURRENT"),
        ({"PFMS_RL_KEY_CURRENT": TEST_JWT_KEY}, "PFMS_RL_KEY_CURRENT"),
        ({"PFMS_RL_KEY_PREVIOUS": "p" * 32}, "PFMS_RL_KEY_PREVIOUS"),
        (
            {"PFMS_RL_KEY_PREVIOUS": "p" * 32, "PFMS_RL_KEY_PREVIOUS_VERSION": "1"},
            "PFMS_RL_KEY_PREVIOUS",
        ),
        ({"PFMS_RL_SIGN_IN_LIMIT": "0"}, "PFMS_RL_SIGN_IN_LIMIT"),
        ({"PFMS_EMAIL_BACKEND": "smtp"}, "PFMS_SMTP_HOST"),
        ({"PFMS_PASSWORD_RESET_URL": "app.example.com/reset"}, "PFMS_PASSWORD_RESET_URL"),
        ({"PFMS_PASSWORD_RESET_URL": "https://a.example/r#x"}, "PFMS_PASSWORD_RESET_URL"),
    ],
)
def test_rate_limit_and_email_refusals(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], variable: str
) -> None:
    assert variable in load_error(monkeypatch, **env)


@pytest.mark.parametrize(
    ("env", "variable"),
    [
        ({"PFMS_EMAIL_BACKEND": "memory"}, "PFMS_EMAIL_BACKEND"),
        ({"PFMS_SMTP_HOST": "Mailpit"}, "PFMS_SMTP_HOST"),
        ({"PFMS_PASSWORD_RESET_URL": "http://app.example.com/r"}, "PFMS_PASSWORD_RESET_URL"),
        (
            {"PFMS_RL_KEY_CURRENT": "pfms-development-rate-limit-key-not-for-production"},
            "PFMS_RL_KEY_CURRENT",
        ),
    ],
)
def test_production_refusals_for_rate_limit_and_email(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], variable: str
) -> None:
    production = {
        "PFMS_ENVIRONMENT": "production",
        "PFMS_EMAIL_BACKEND": "smtp",
        "PFMS_SMTP_HOST": "smtp.example.com",
    }
    message = load_error(monkeypatch, **{**production, **env})

    assert variable in message
    assert "PFMS_EMAIL_BACKEND" not in message or variable == "PFMS_EMAIL_BACKEND"


def test_rotation_with_a_previous_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PFMS_RL_KEY_CURRENT_VERSION", "2")
    monkeypatch.setenv("PFMS_RL_KEY_PREVIOUS_VERSION", "1")
    monkeypatch.setenv("PFMS_RL_KEY_PREVIOUS", "an-old-rate-limit-key-of-32-bytes-or-more")

    settings = load_settings()

    assert settings.rl_key_previous is not None
    assert "an-old-rate-limit-key" not in repr(settings)
