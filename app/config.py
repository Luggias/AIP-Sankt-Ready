"""Settings from environment variables (.env locally, Container App secrets on Azure)."""

import re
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
    # Brevo's SMTP relay (calendar invitations Outlook understands): login and STARTTLS.
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    mail_from: str = "noreply@sanktready.ch"
    mail_reply_to: str = ""  # a mailbox someone reads; replies to noreply would get lost
    brevo_api_key: str = ""

    # CV upload (CS 2, FR-19/20): Claude on Amazon Bedrock (session 2). Without a key the upload
    # answers "unavailable" and the student fills in by hand (FR-22), so local development works
    # without an AWS account. The key is a Bedrock API key (bearer token), only a secret.
    aws_bearer_token_bedrock: str = ""
    # Own name, not AWS_REGION: a developer's shell often sets AWS_REGION for other work.
    bedrock_region: str = "eu-north-1"  # Stockholm; the EU profile routes to EU regions only
    cv_model: str = "eu.anthropic.claude-sonnet-4-6"

    # Video call in the app (ADR-0006, extension of FR-11): Zoom Video SDK. Without both values
    # the option is not offered, so local development and the CI run without a Zoom account.
    # In the Zoom account only Germany and the Netherlands are enabled (runbook, NFR-5).
    zoom_sdk_key: str = ""
    zoom_sdk_secret: str = ""

    # Built frontend, served by FastAPI in production (see Dockerfile).
    static_dir: Path = ROOT / "static"

    @model_validator(mode="after")
    def _mail_backend_is_complete(self) -> "Settings":
        if self.mail_backend not in {"console", "smtp", "brevo"}:
            raise ValueError("MAIL_BACKEND must be console, smtp or brevo")
        if self.mail_backend == "brevo" and not self.brevo_api_key:
            raise ValueError("MAIL_BACKEND=brevo needs BREVO_API_KEY")
        # NFR-5: a "global." profile or a plain model ID may run the CV outside the EU.
        # An old .env from before the switch to Bedrock still says CV_MODEL=claude-opus-5-5.
        if not self.cv_model.startswith("eu."):
            raise ValueError(
                "CV_MODEL must be an EU inference profile such as eu.anthropic.claude-sonnet-4-6; "
                "compare your .env with .env.example"
            )
        if not re.fullmatch(r"eu-[a-z]+-[0-9]", self.bedrock_region):
            raise ValueError("BEDROCK_REGION must be an EU region such as eu-north-1")
        if bool(self.zoom_sdk_key) != bool(self.zoom_sdk_secret):
            raise ValueError("Set both ZOOM_SDK_KEY and ZOOM_SDK_SECRET, or neither")
        return self

    @property
    def video_call_enabled(self) -> bool:
        return bool(self.zoom_sdk_key and self.zoom_sdk_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()


def cookie_secure(settings: Settings) -> bool:
    """Send the session cookie only over HTTPS whenever the app runs on HTTPS."""
    return settings.app_base_url.startswith("https://")
