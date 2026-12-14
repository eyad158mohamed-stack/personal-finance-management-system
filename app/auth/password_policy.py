"""Password policy PWD-01 to PWD-08 (D6 §3.2). Pure functions: no I/O except loading the
blocklist once at startup."""

import unicodedata
from pathlib import Path

from app.core.config import SettingsError
from app.core.errors import BusinessRuleViolation
from app.core.identity import normalize_email

MIN_LENGTH = 15  # PWD-01
MAX_LENGTH = 128  # PWD-02
_REQUIRED_HEADERS = ("source:", "version:", "licence:")  # PWD-08

_MESSAGES = {
    "pwd_min_length": f"The password must be at least {MIN_LENGTH} characters long.",
    "pwd_max_length": f"The password must be at most {MAX_LENGTH} characters long.",
    "pwd_breached": "The password appears in a list of common or breached passwords.",
    "pwd_equals_email": "The password must not be the same as the email address.",
}


class PasswordPolicyViolation(BusinessRuleViolation):
    code = "password_policy_violation"
    detail = "The password does not meet the password policy."

    def __init__(self, rules: list[str], field: str) -> None:
        super().__init__()
        self.errors = [
            {"location": "body", "field": field, "code": rule, "message": _MESSAGES[rule]}
            for rule in rules
        ]


def normalize_password(password: str) -> str:
    """PWD-03: NFKC, never trimmed. Used for the checks and for hashing."""
    return unicodedata.normalize("NFKC", password)


def violations(password: str, email: str, blocklist: frozenset[str]) -> list[str]:
    """PWD-07: every failed rule, as D5 rule codes. `password` is already NFKC-normalised."""
    rules = []
    if len(password) < MIN_LENGTH:
        rules.append("pwd_min_length")
    if len(password) > MAX_LENGTH:
        rules.append("pwd_max_length")
    folded = password.casefold()
    if folded in blocklist:
        rules.append("pwd_breached")
    if folded == normalize_email(email).casefold():  # PWD-06: exact match only (D-12)
        rules.append("pwd_equals_email")
    return rules


def check(password: str, email: str, blocklist: frozenset[str], field: str) -> None:
    rules = violations(password, email, blocklist)
    if rules:
        raise PasswordPolicyViolation(rules, field)


def _invalid(message: str) -> SettingsError:
    return SettingsError([("PFMS_BLOCKLIST_PATH", message)])


def load_blocklist(path: Path) -> frozenset[str]:
    """ADR-0029 item 7: the file must exist, carry its metadata and have entries, otherwise
    startup fails. Entries are compared NFKC-normalised and case-folded (PWD-05)."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        raise _invalid("the breached-password file cannot be read") from None
    headers = [line[1:].strip().lower() for line in lines if line.startswith("#")]
    for required in _REQUIRED_HEADERS:
        if not any(header.startswith(required) for header in headers):
            raise _invalid(f"the file has no '{required}' header")
    entries = frozenset(
        normalize_password(line).casefold() for line in lines if line and not line.startswith("#")
    )
    if not entries:
        raise _invalid("the breached-password file has no entries")
    return entries
