"""Application settings (D6 §2).

One Settings object, read from `PFMS_*` environment variables and validated once at startup
(ADR-0011, D6 §2.1). Task 3 adds the settings its own components use (owner decision 2, option
A); later tasks add theirs, with their validation, when they need them.
"""

import ipaddress
import logging
import re
import unicodedata
from pathlib import Path
from typing import Annotated, Any, Literal, Self
from urllib.parse import urlsplit

from fastapi import Request
from pydantic import Field, SecretStr, ValidationError, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.core import currency

ENV_PREFIX = "PFMS_"

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

# NoDecode: pydantic-settings would otherwise expect JSON for list fields; D6 §2.2 says
# "comma list", so these are split by `_split_comma_list` instead.
CommaList = Annotated[list[str], NoDecode]

_DEFAULT_PORTS = {"http": 80, "https": 443}
_HOST_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
# Unicode categories a U-label may hold: lower-case and other letters, marks, decimal digits.
_U_LABEL_CATEGORIES = frozenset({"Ll", "Lm", "Lo", "Mn", "Mc", "Nd"})
_NUMERIC_LABEL = re.compile(r"[0-9]+|0x[0-9a-f]*")  # the URL Standard's "ends in a number"

logger = logging.getLogger(__name__)


class SettingsError(RuntimeError):
    """Invalid configuration. Names the variables, never their values (D6 §2.1)."""

    def __init__(self, problems: list[tuple[str, str]]) -> None:
        self.variables = [variable for variable, _ in problems]
        super().__init__(
            "Invalid configuration:\n" + "\n".join(f"{var}: {msg}" for var, msg in problems)
        )


def _settings_error(exc: ValidationError) -> SettingsError:
    """Pydantic's message includes every input value, which may be a secret; drop them."""
    return SettingsError(
        [
            (f"{ENV_PREFIX}{str(err['loc'][0]).upper() if err['loc'] else '?'}", err["msg"])
            for err in exc.errors(include_url=False, include_input=False, include_context=False)
        ]
    )


def _browser_ipv6(host: str) -> str | None:
    """IPv6 host text as browsers serialize it (URL Standard), or None if invalid.

    Lower-case hex pieces without leading zeros; the first longest run of two or more zero
    pieces becomes `::`; never a dotted IPv4 tail; no zone ID. Python's `compressed` differs
    for IPv4-mapped addresses (`::ffff:127.0.0.1`), so it is not used.
    """
    if "." in host or "%" in host:
        return None
    try:
        packed = ipaddress.IPv6Address(host).packed  # not `exploded`: dotted for IPv4-mapped
        pieces = [int.from_bytes(packed[i : i + 2]) for i in range(0, 16, 2)]
    except ValueError:
        return None
    best_start, best_len, start = -1, 1, None
    for index, piece in enumerate([*pieces, 1]):  # sentinel closes a trailing zero run
        if piece == 0 and start is None:
            start = index
        elif piece != 0 and start is not None:
            if index - start > best_len:
                best_start, best_len = start, index - start
            start = None
    text = [format(piece, "x") for piece in pieces]
    if best_start < 0:
        return ":".join(text)
    return ":".join(text[:best_start]) + "::" + ":".join(text[best_start + best_len :])


def _valid_label(label: str) -> bool:
    """An ASCII DNS label; an `xn--` label must also be valid Punycode for a Unicode label.

    Chromium keeps an invalid `xn--` label unchanged rather than rejecting it, so it would still
    match; it is refused because no registrable name has one (a typo or a crafted value).
    """
    if not _HOST_LABEL.fullmatch(label):
        return False
    if not label.startswith("xn--"):
        return True
    try:
        unicode_label = label[4:].encode("ascii").decode("punycode")
    except UnicodeError:
        return False
    return (
        not unicode_label.isascii()  # an all-ASCII name never needs an A-label
        # Round trip: one A-label per U-label, so `xn---ya` and similar aliases are refused.
        and "xn--" + unicode_label.encode("punycode").decode("ascii") == label
        and unicodedata.normalize("NFC", unicode_label) == unicode_label
        and unicode_label == unicode_label.lower()
        and unicodedata.category(unicode_label[0])[0] != "M"  # no leading combining mark
        and all(c == "-" or unicodedata.category(c) in _U_LABEL_CATEGORIES for c in unicode_label)
    )


def _canonical_origin(origin: str) -> str | None:
    """The origin as a browser serializes it in the `Origin` header, or None if invalid.

    Lower-case scheme and host, no default port, IPv4 in dotted decimal, IPv6 in brackets in
    browser form. Only ASCII hosts: an internationalized name must be in punycode (xn--) form.
    """
    try:
        parts = urlsplit(origin)
        port = parts.port
    except ValueError:  # unbalanced IPv6 brackets, non-numeric or out-of-range port
        return None
    host = parts.hostname  # urlsplit lower-cases it and strips IPv6 brackets
    scheme = parts.scheme.lower()
    if (
        scheme not in _DEFAULT_PORTS
        or not host
        or parts.path
        or parts.query
        or parts.fragment
        or "@" in parts.netloc
    ):
        return None
    if ":" in host:
        ipv6 = _browser_ipv6(host)
        if ipv6 is None:
            return None
        host = f"[{ipv6}]"
    elif _NUMERIC_LABEL.fullmatch(host.rsplit(".", 1)[-1]):
        # A browser parses any host whose last label is a number (decimal or 0x hex) as IPv4
        # and rewrites short, octal, hex and integer forms (127.1, 0177.0.0.1, 0x7f.1,
        # 2130706433) to dotted decimal. Only that dotted-decimal form is accepted.
        try:
            if str(ipaddress.IPv4Address(host)) != host:
                return None
        except ValueError:
            return None
    elif not all(_valid_label(label) for label in host.split(".")):
        return None
    suffix = "" if port is None or port == _DEFAULT_PORTS[scheme] else f":{port}"
    return f"{scheme}://{host}{suffix}"


def psycopg_url(url: str) -> str:
    """Hosting platforms (Render) hand out postgres:// or postgresql:// URLs; only the psycopg 3
    driver is installed, so name it explicitly. Any other URL is returned unchanged."""
    return re.sub(r"^postgres(?:ql)?://", "postgresql+psycopg://", url)


DEFAULT_BLOCKLIST_PATH = Path(__file__).resolve().parents[1] / "auth/data/breached-passwords.txt"
# DR-35: OWASP Password Storage Cheat Sheet minimum (m=19 MiB, t=2, p=1).
ARGON2_MINIMUM = {"argon2_memory_kib": 19456, "argon2_time_cost": 2, "argon2_parallelism": 1}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX)

    # Declared first: later validators read it from `info.data` for production-only rules.
    environment: Literal["development", "test", "production"]
    database_url: SecretStr
    db_pool_size: int = Field(default=5, ge=1)  # DR-33
    db_max_overflow: int = Field(default=5, ge=0)  # DR-33
    log_level: LogLevel = "INFO"
    cors_origins: CommaList = Field(default_factory=list)  # DR-30: empty until a client exists
    max_body_bytes: int = Field(default=65536, ge=4096)  # DR-40
    trusted_proxies: CommaList = Field(default_factory=lambda: ["127.0.0.1"])
    # FR-CUR-01, 02; ADR-0029 items 6, 7; DR-20, DR-23. Validated by app.core.currency.
    currencies: CommaList = Field(
        default_factory=lambda: ["EGP", "USD", "EUR", "GBP", "SAR", "AED"]
    )
    country_currency_map: dict[str, str] = Field(
        default_factory=lambda: {"EG": "EGP", "US": "USD", "GB": "GBP", "SA": "SAR", "AE": "AED"}
    )
    fallback_currency: str = "EGP"
    # Access tokens (ADR-0005 rules 4, 5, 27 to 31; D6 §2.2).
    jwt_current_kid: str = Field(min_length=1)
    jwt_current_key: SecretStr
    jwt_previous_keys: dict[str, SecretStr] = Field(default_factory=dict)
    jwt_issuer: str = Field(default="pfms", min_length=1)
    jwt_audience: str = Field(default="pfms-api", min_length=1)
    jwt_leeway_seconds: int = Field(default=30, ge=0, le=60)
    # Passwords (D6 §2.2, §3.2). The blocklist file itself is checked at startup (ADR-0029
    # item 7) by app.auth.password_policy.load_blocklist.
    blocklist_path: Path = DEFAULT_BLOCKLIST_PATH
    argon2_memory_kib: int = Field(default=ARGON2_MINIMUM["argon2_memory_kib"], ge=8)
    argon2_time_cost: int = Field(default=ARGON2_MINIMUM["argon2_time_cost"], ge=1)
    argon2_parallelism: int = Field(default=ARGON2_MINIMUM["argon2_parallelism"], ge=1)
    # Rate limiting (ADR-0007, ADR-0023 items 3 to 9; D6 §2.2; DR-07).
    rl_key_current_version: int = Field(default=1, gt=0, le=32767)
    rl_key_current: SecretStr
    rl_key_previous_version: int | None = Field(default=None, gt=0, le=32767)
    rl_key_previous: SecretStr | None = None
    rl_sign_in_limit: int = Field(default=5, gt=0)
    rl_sign_in_window_seconds: int = Field(default=900, gt=0)
    rl_reset_request_limit: int = Field(default=3, gt=0)
    rl_reset_request_window_seconds: int = Field(default=3600, gt=0)
    rl_reset_complete_limit: int = Field(default=5, gt=0)
    rl_reset_complete_window_seconds: int = Field(default=900, gt=0)
    rl_reset_complete_ip_limit: int = Field(default=20, gt=0)
    rl_reset_complete_ip_window_seconds: int = Field(default=900, gt=0)
    rl_grace_seconds: int = Field(default=60, gt=0)
    rl_sweep_batch: int = Field(default=100, gt=0)
    # Email (ADR-0011, FR-AUTH-11; D6 §2.2, §9) and the reset link (DR-32).
    email_backend: Literal["smtp", "memory"] = "memory"
    dev_mailcatcher_hosts: CommaList = Field(
        default_factory=lambda: ["mailpit", "localhost", "127.0.0.1"]
    )
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, gt=0, le=65535)
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = True
    email_from: str = "no-reply@localhost"
    password_reset_url: str | None = None

    def __init__(self, **values: Any) -> None:
        """Validate, replacing Pydantic's error (which prints input values) with SettingsError.

        Covers both paths: `Settings(...)` with arguments and `Settings()` from the environment.
        """
        try:
            super().__init__(**values)
        except ValidationError as exc:
            raise _settings_error(exc) from None

    # Pydantic's public validation classmethods bypass __init__; the deprecated v1 ones
    # (parse_obj, parse_raw, parse_file, validate, from_orm) delegate to these.
    # `model_construct` skips validation entirely and must not be used for Settings.

    @classmethod
    def model_validate(cls, obj: Any, *args: Any, **kwargs: Any) -> Self:
        try:
            return super().model_validate(obj, *args, **kwargs)
        except ValidationError as exc:
            raise _settings_error(exc) from None

    @classmethod
    def model_validate_json(
        cls, json_data: str | bytes | bytearray, *args: Any, **kwargs: Any
    ) -> Self:
        try:
            return super().model_validate_json(json_data, *args, **kwargs)
        except ValidationError as exc:
            raise _settings_error(exc) from None

    @classmethod
    def model_validate_strings(cls, obj: Any, *args: Any, **kwargs: Any) -> Self:
        try:
            return super().model_validate_strings(obj, *args, **kwargs)
        except ValidationError as exc:
            raise _settings_error(exc) from None

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("database_url", mode="before")
    @classmethod
    def _psycopg_scheme(cls, value: Any) -> Any:
        return psycopg_url(value) if isinstance(value, str) else value

    @field_validator(
        "cors_origins", "trusted_proxies", "currencies", "dev_mailcatcher_hosts", mode="before"
    )
    @classmethod
    def _split_comma_list(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        if not value.strip():
            return []
        items = [item.strip() for item in value.split(",")]
        if "" in items:
            raise ValueError("contains an empty entry")
        return items

    @field_validator("cors_origins")
    @classmethod
    def _check_origins(cls, origins: list[str], info: ValidationInfo) -> list[str]:
        for origin in origins:
            if origin == "*":
                if info.data.get("environment") == "production":
                    raise ValueError("'*' is not allowed in production")
                continue
            canonical = _canonical_origin(origin)
            if canonical is None:
                raise ValueError("each entry must be an absolute origin, scheme://host[:port]")
            # Starlette's CORSMiddleware compares strings, so a non-canonical entry never matches.
            if canonical != origin:
                raise ValueError(
                    "each entry must be in browser form: lower-case scheme and host, "
                    "no default port, compressed IPv6 in brackets"
                )
        return origins

    @field_validator("trusted_proxies")
    @classmethod
    def _check_proxies(cls, proxies: list[str], info: ValidationInfo) -> list[str]:
        for proxy in proxies:
            if proxy == "*":
                if info.data.get("environment") == "production":
                    raise ValueError("'*' is not allowed in production")
                continue
            try:
                ipaddress.ip_network(proxy)  # strict: host bits set (10.0.0.1/8) is refused
            except ValueError:
                raise ValueError("each entry must be an IP address or network") from None
        return proxies

    @field_validator("currencies")
    @classmethod
    def _check_currencies(cls, codes: list[str]) -> list[str]:
        return currency.check_allow_list(codes)

    @field_validator("country_currency_map")
    @classmethod
    def _check_country_map(cls, mapping: dict[str, str], info: ValidationInfo) -> dict[str, str]:
        allowed = info.data.get("currencies")
        if allowed is None:  # the allow-list itself failed; that error is already reported
            return mapping
        return currency.check_country_map(mapping, allowed)

    @field_validator("fallback_currency")
    @classmethod
    def _check_fallback(cls, code: str, info: ValidationInfo) -> str:
        allowed = info.data.get("currencies")
        return code if allowed is None else currency.check_fallback(code, allowed)

    @field_validator("jwt_current_key")
    @classmethod
    def _check_jwt_key(cls, key: SecretStr, info: ValidationInfo) -> SecretStr:
        _check_key_length(key)
        if info.data.get("environment") == "production" and key.get_secret_value() in (
            DEVELOPMENT_JWT_KEYS
        ):
            raise ValueError("a development key is not allowed in production")
        return key

    @field_validator("argon2_memory_kib", "argon2_time_cost", "argon2_parallelism")
    @classmethod
    def _check_argon2(cls, value: int, info: ValidationInfo) -> int:
        """DR-35: the OWASP minimum is a floor in production; tests may use cheaper values."""
        minimum = ARGON2_MINIMUM[info.field_name or ""]
        if info.data.get("environment") == "production" and value < minimum:
            raise ValueError(f"must be at least {minimum} in production")
        return value

    @field_validator("rl_key_current")
    @classmethod
    def _check_rl_key(cls, key: SecretStr, info: ValidationInfo) -> SecretStr:
        """ADR-0023 item 3: at least 32 bytes and separate from every JWT key."""
        _check_key_length(key)
        if info.data.get("environment") == "production" and key.get_secret_value() in (
            DEVELOPMENT_RL_KEYS
        ):
            raise ValueError("a development key is not allowed in production")
        jwt_keys = [
            info.data.get("jwt_current_key"),
            *info.data.get("jwt_previous_keys", {}).values(),
        ]
        if any(k is not None and k.get_secret_value() == key.get_secret_value() for k in jwt_keys):
            raise ValueError("must differ from every JWT key")
        return key

    @field_validator("rl_key_previous")
    @classmethod
    def _check_rl_previous(cls, key: SecretStr | None, info: ValidationInfo) -> SecretStr | None:
        """ADR-0023 item 7: at most one previous key; version and key both or neither."""
        version = info.data.get("rl_key_previous_version")
        if (key is None) != (version is None):
            raise ValueError(
                "set both PFMS_RL_KEY_PREVIOUS and PFMS_RL_KEY_PREVIOUS_VERSION, or neither"
            )
        if key is not None:
            _check_key_length(key)
            if version == info.data.get("rl_key_current_version"):
                raise ValueError("the previous key version must differ from the current one")
        return key

    @field_validator("email_backend")
    @classmethod
    def _check_email_backend(cls, backend: str, info: ValidationInfo) -> str:
        if backend == "memory" and info.data.get("environment") == "production":
            raise ValueError("the in-memory email backend is not allowed in production")
        return backend

    @field_validator("smtp_host")
    @classmethod
    def _check_smtp_host(cls, host: str | None, info: ValidationInfo) -> str | None:
        if info.data.get("email_backend") == "smtp" and not host:
            raise ValueError("required when PFMS_EMAIL_BACKEND is smtp")
        catchers = {h.lower() for h in info.data.get("dev_mailcatcher_hosts", [])}
        if host and info.data.get("environment") == "production" and host.lower() in catchers:
            raise ValueError("a development mail catcher is not allowed in production")
        return host

    @field_validator("password_reset_url")
    @classmethod
    def _check_reset_url(cls, url: str | None, info: ValidationInfo) -> str | None:
        """DR-32: an absolute URL; https in production. The token goes in its fragment."""
        if url is None:
            return None
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc or parts.fragment:
            raise ValueError("must be an absolute http(s) URL without a fragment")
        if info.data.get("environment") == "production" and parts.scheme != "https":
            raise ValueError("must use https in production")
        return url

    @field_validator("jwt_previous_keys")
    @classmethod
    def _check_previous_keys(
        cls, keys: dict[str, SecretStr], info: ValidationInfo
    ) -> dict[str, SecretStr]:
        if info.data.get("jwt_current_kid") in keys:
            raise ValueError("a previous kid must differ from the current kid")
        for key in keys.values():
            _check_key_length(key)
        return keys


# Development keys published in compose.yaml and .env.example; refused in production (D6 §2.3).
DEVELOPMENT_JWT_KEYS = frozenset(
    {
        "pfms-development-jwt-key-not-for-production-use",
        "change-me-to-a-random-value-of-at-least-32-bytes",
    }
)


DEVELOPMENT_RL_KEYS = frozenset(
    {
        "pfms-development-rate-limit-key-not-for-production",
        "change-me-to-another-random-value-of-32-bytes-or-more",
    }
)


def _check_key_length(key: SecretStr) -> None:
    if len(key.get_secret_value().encode()) < 32:
        raise ValueError("each key must be at least 32 bytes")


def load_settings() -> Settings:
    """Build Settings from the environment at startup (D6 §2.3 step 1).

    On failure, log one line naming the variables (never their values), then re-raise so the
    process stops with a non-zero exit. Component 3 moves this event onto the JSON formatter.
    """
    try:
        return Settings()
    except SettingsError as exc:
        logger.error("config.invalid variables=%s", ",".join(exc.variables))
        raise


def get_settings(request: Request) -> Settings:
    """FastAPI dependency: the Settings that `create_app()` stored on `app.state`."""
    settings: Settings = request.app.state.settings
    return settings
