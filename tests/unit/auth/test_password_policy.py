"""PWD-01 to PWD-08 (D6 §3.2) and the startup check of the blocklist file (ADR-0029 item 7)."""

from pathlib import Path

import pytest

from app.auth.password_policy import load_blocklist, normalize_password, violations
from app.core.config import SettingsError
from tests.support import TEST_BLOCKLIST

pytestmark = pytest.mark.unit

BLOCKLIST = load_blocklist(TEST_BLOCKLIST)
EMAIL = "eyad@example.com"


@pytest.mark.parametrize(
    ("password", "expected"),
    [
        ("x" * 14, ["pwd_min_length"]),
        ("x" * 15, []),
        ("x" * 128, []),
        ("x" * 129, ["pwd_max_length"]),
        ("lowercase and spaces", []),  # PWD-04: no composition rules
        ("CORRECTHORSEBATTERYSTAPLE", ["pwd_breached"]),
        ("EYAD@EXAMPLE.COM", ["pwd_equals_email"]),
        ("eyad@example.com and more", []),  # contains the email: allowed (D-12)
        ("é" * 15, []),  # code points, not bytes
    ],
)
def test_rules(password: str, expected: list[str]) -> None:
    assert violations(normalize_password(password), EMAIL, BLOCKLIST) == expected


def test_nfkc_runs_before_the_length_check() -> None:
    """'ﬁ' (one code point) is 'fi' (two) after NFKC."""
    password = normalize_password("ﬁ" * 8)

    assert len(password) == 16
    assert violations(password, EMAIL, BLOCKLIST) == []


def test_never_trimmed() -> None:
    assert normalize_password("  padded  ") == "  padded  "


def test_bundled_fixture_entries_are_case_folded() -> None:
    assert "correcthorsebatterystaple" in BLOCKLIST
    assert all(entry == entry.casefold() for entry in BLOCKLIST)


@pytest.mark.parametrize(
    "content",
    [
        "# version: 1\n# licence: MIT\nentry-of-fifteen-chars\n",  # no source
        "# source: x\n# licence: MIT\nentry-of-fifteen-chars\n",  # no version
        "# source: x\n# version: 1\nentry-of-fifteen-chars\n",  # no licence
        "# source: x\n# version: 1\n# licence: MIT\n",  # no entries
    ],
)
def test_invalid_blocklist_stops_startup(tmp_path: Path, content: str) -> None:
    path = tmp_path / "list.txt"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(SettingsError) as exc_info:
        load_blocklist(path)

    assert exc_info.value.variables == ["PFMS_BLOCKLIST_PATH"]


def test_missing_or_unreadable_blocklist_stops_startup(tmp_path: Path) -> None:
    binary = tmp_path / "binary.txt"
    binary.write_bytes(b"\xff\xfe\x00")
    for path in (tmp_path / "absent.txt", binary):
        with pytest.raises(SettingsError):
            load_blocklist(path)


def test_the_shipped_blocklist_loads_and_is_filtered() -> None:
    """PWD-05, PWD-08: the bundled SecLists file starts the app and holds only 15-128 entries."""
    from app.core.config import DEFAULT_BLOCKLIST_PATH

    entries = load_blocklist(DEFAULT_BLOCKLIST_PATH)

    assert len(entries) > 10_000
    assert "123456789987654321" in entries
    assert all(15 <= len(entry) <= 128 for entry in entries)
