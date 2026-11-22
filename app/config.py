"""Settings from environment variables (.env locally, Container App secrets on Azure)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://sanktready:sanktready@localhost:5433/sanktready"
    # No defaults on purpose (review of PR #2): if a secret is missing on Azure, the app must
    # refuse to start instead of running with a value that is public in this repository.
    secret_key: str = Field(min_length=16)
    tick_secret: str = Field(min_length=16)
    app_base_url: str = "http://localhost:5173"  # origin of the frontend; links in e-mails
    # "development" shows the API docs at /api/docs; "production" hides them (NFR-1).
    environment: str = "development"
    session_days: int = 14

    mail_backend: str = "console"  # console | smtp | brevo
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    mail_from: str = "noreply@sanktready.tsuhner.com"
    brevo_api_key: str = ""

    # Built frontend, served by FastAPI in production (see Dockerfile).
    static_dir: Path = ROOT / "static"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def cookie_secure(settings: Settings) -> bool:
    """Send the session cookie only over HTTPS whenever the app runs on HTTPS."""
    return settings.app_base_url.startswith("https://")
