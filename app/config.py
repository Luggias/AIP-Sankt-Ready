"""Settings from environment variables (.env locally, Container App secrets on Azure)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://sanktready:sanktready@localhost:5433/sanktready"
    secret_key: str = "dev-only-not-secret"
    tick_secret: str = "dev-only-not-secret"
    app_base_url: str = "http://localhost:5173"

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
