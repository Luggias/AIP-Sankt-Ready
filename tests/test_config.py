"""Review of PR #2: missing secrets must stop the app, not fall back to a public default."""

import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.mark.parametrize("missing", ["SECRET_KEY", "TICK_SECRET"])
def test_app_refuses_to_start_without_secret(monkeypatch: pytest.MonkeyPatch, missing: str):
    monkeypatch.delenv(missing)
    with pytest.raises(ValidationError, match=missing.lower()):
        Settings(_env_file=None)


def test_secret_must_not_be_trivially_short(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SECRET_KEY", "short")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_brevo_needs_an_api_key(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MAIL_BACKEND", "brevo")
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    with pytest.raises(ValidationError, match="BREVO_API_KEY"):
        Settings(_env_file=None)


def test_production_is_the_default_environment(monkeypatch: pytest.MonkeyPatch):
    """Review of package B: a forgotten ENVIRONMENT must not open /api/docs."""
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    assert Settings(_env_file=None).environment == "production"
