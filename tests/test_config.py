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
