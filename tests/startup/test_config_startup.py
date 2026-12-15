"""`create_app()` and configuration together (D6 §2.3 step 1; T-CFG-1, T-CFG-2)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app.core.config import Settings, SettingsError, get_settings
from app.main import create_app
from tests.support import TEST_BLOCKLIST, TEST_JWT_KEY, TEST_JWT_KID, TEST_RL_KEY

pytestmark = pytest.mark.startup

# Port 1 has no listener: startup must not need the database (ADR-0029 item 7).
FAKE_DB_URL = "postgresql+psycopg://start_user:start_s3cret@127.0.0.1:1/pfms"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.startswith("PFMS_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("PFMS_ENVIRONMENT", "test")
    monkeypatch.setenv("PFMS_DATABASE_URL", FAKE_DB_URL)
    monkeypatch.setenv("PFMS_JWT_CURRENT_KID", TEST_JWT_KID)
    monkeypatch.setenv("PFMS_JWT_CURRENT_KEY", TEST_JWT_KEY)
    monkeypatch.setenv("PFMS_BLOCKLIST_PATH", str(TEST_BLOCKLIST))
    monkeypatch.setenv("PFMS_RL_KEY_CURRENT", TEST_RL_KEY)


def test_create_app_reads_settings_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PFMS_MAX_BODY_BYTES", "8192")

    app = create_app()

    assert app.state.settings.max_body_bytes == 8192
    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503


def test_create_app_refuses_invalid_settings_before_serving(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PFMS_ENVIRONMENT", "production")
    monkeypatch.setenv("PFMS_CORS_ORIGINS", "*")

    with pytest.raises(SettingsError) as exc_info:
        create_app()

    assert "PFMS_CORS_ORIGINS" in str(exc_info.value)
    assert "start_s3cret" not in str(exc_info.value)


def test_invalid_settings_stop_the_process_with_a_sanitized_log_line() -> None:
    """D6 §2.3 step 1 end to end: non-zero exit, a log line naming the variable, no secret."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PFMS_")}
    env |= {
        "PFMS_ENVIRONMENT": "production",
        "PFMS_DATABASE_URL": FAKE_DB_URL,
        "PFMS_CORS_ORIGINS": "*",
        "PFMS_JWT_CURRENT_KID": TEST_JWT_KID,
        "PFMS_JWT_CURRENT_KEY": TEST_JWT_KEY,
        "PFMS_BLOCKLIST_PATH": str(TEST_BLOCKLIST),
        "PFMS_RL_KEY_CURRENT": TEST_RL_KEY,
        "PFMS_EMAIL_BACKEND": "smtp",
        "PFMS_SMTP_HOST": "smtp.example.com",
    }

    result = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-c", "from app.main import create_app; create_app()"],
        cwd=Path(__file__).resolve().parents[2],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert result.returncode != 0
    assert "config.invalid variables=PFMS_CORS_ORIGINS" in result.stderr
    assert "PFMS_EMAIL_BACKEND" not in result.stderr
    assert "start_s3cret" not in result.stderr + result.stdout
    assert "start_user" not in result.stderr + result.stdout


def test_get_settings_returns_the_app_state_object() -> None:
    app = create_app()

    @app.get("/_test/settings")
    def read_settings(settings: Settings = Depends(get_settings)) -> dict[str, bool]:  # noqa: B008
        return {"same": settings is app.state.settings}

    with TestClient(app) as client:
        assert client.get("/_test/settings").json() == {"same": True}


def test_two_apps_keep_their_own_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """No global singleton: each app owns the Settings it was built with."""
    first = create_app()
    monkeypatch.setenv("PFMS_DB_POOL_SIZE", "7")
    second = create_app()

    assert first.state.settings.db_pool_size == 5
    assert second.state.settings.db_pool_size == 7
