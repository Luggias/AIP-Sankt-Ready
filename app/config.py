"""Settings from environment variables (.env locally, Container App secrets on Azure)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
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
    # "development" shows the API docs at /api/docs and accepts both localhost and 127.0.0.1
    # as origin. Default "production", so a forgotten variable on Azure is safe (NFR-1).
    environment: str = "production"
    # Proxies in front of the app that append to X-Forwarded-For: 1 on Azure Container Apps
    # (the ingress), 0 locally. Used to find the student's IP for rate limits.
    trusted_proxy_hops: int = 0
    session_days: int = 14

    mail_backend: str = "console"  # console | smtp | brevo
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    mail_from: str = "noreply@sanktready.tsuhner.com"
    mail_reply_to: str = ""  # a mailbox someone reads; replies to noreply would get lost
    brevo_api_key: str = ""

    # CV upload (CS 2, FR-19/20). Without a key the upload answers "unavailable" and the student
    # fills in by hand (FR-22), so local development works without an account at Anthropic.
    anthropic_api_key: str = ""
    cv_model: str = "claude-opus-5-5"

    # Built frontend, served by FastAPI in production (see Dockerfile).
    static_dir: Path = ROOT / "static"

    @model_validator(mode="after")
    def _mail_backend_is_complete(self) -> "Settings":
        if self.mail_backend not in {"console", "smtp", "brevo"}:
            raise ValueError("MAIL_BACKEND must be console, smtp or brevo")
        if self.mail_backend == "brevo" and not self.brevo_api_key:
            raise ValueError("MAIL_BACKEND=brevo needs BREVO_API_KEY")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


def cookie_secure(settings: Settings) -> bool:
    """Send the session cookie only over HTTPS whenever the app runs on HTTPS."""
    return settings.app_base_url.startswith("https://")
