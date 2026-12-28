"""API tests: the real app on an in-memory SQLite database, mails collected instead of sent."""

import re
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  (registers all tables)
from app.db import Base, get_db
from app.main import app
from app.services import rate_limit
from app.services.email import Mail, get_email_sender
from app.services.mail_blocks import get_blocklist


class Outbox:
    def __init__(self) -> None:
        self.mails: list[Mail] = []

    def send(self, mail: Mail) -> None:
        self.mails.append(mail)

    def last_token(self) -> str:
        match = re.search(r"token=([\w-]+)", self.mails[-1].text)
        assert match, self.mails[-1].text
        return match.group(1)


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()  # closes the in-memory database (no ResourceWarning at garbage collection)


@pytest.fixture
def db(engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture
def outbox() -> Outbox:
    return Outbox()


def _override(target, engine, outbox: Outbox) -> None:
    """Test database and collected mails for an app (the shared one or one from create_app)."""
    make_session = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with make_session() as session:
            yield session

    target.dependency_overrides[get_db] = override_db
    target.dependency_overrides[get_email_sender] = lambda: outbox
    # Never Brevo's real list, even with MAIL_BACKEND=brevo in a developer's .env
    target.dependency_overrides[get_blocklist] = lambda: None


@pytest.fixture
def make_app(engine, outbox: Outbox):
    """For tests that need their own app (other settings): create_app() with the same
    overrides as `client`, so it never reaches a real database."""
    from app.main import create_app

    def factory():
        new = create_app()
        _override(new, engine, outbox)
        return new

    return factory


@pytest.fixture
def client(engine, outbox: Outbox) -> Iterator[TestClient]:
    _override(app, engine, outbox)
    for limiter in rate_limit.ALL:
        limiter.reset()
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


PROFILE = {
    "name": "Anna Muster",
    "programme": "Master in Strategy and International Management (SIM)",
    "level": "master",
    "semester": 3,
    "tracks": ["consulting"],
    "languages": ["de", "en"],
    "gpa": "5.0-5.49",
    "internship_firms": ["mckinsey", "Start-up XY", "Migros"],
    "target_firms": ["mckinsey", "BCG"],
}
PASSWORD = "correct horse battery"


def register(
    client: TestClient,
    email: str = "anna.muster@student.unisg.ch",
    headers: dict[str, str] | None = None,
    **overrides,
):
    body = {"email": email, "password": PASSWORD, "profile": PROFILE} | overrides
    return client.post("/api/auth/register", json=body, headers=headers)


def confirm(client: TestClient, token: str, password: str = PASSWORD):
    """Open the link from the e-mail and confirm with the password chosen at registration."""
    return client.post("/api/auth/confirm", json={"token": token, "password": password})


def sign_up(
    client: TestClient,
    outbox: Outbox,
    email: str = "anna.muster@student.unisg.ch",
    name: str = "Anna Muster",
    **changes,
):
    """Register and click the confirmation link: the client is logged in afterwards.

    `changes` replace fields of PROFILE, e.g. sign_up(..., semester=5, target_firms=[]).
    """
    profile = PROFILE | {"name": name} | changes
    assert register(client, email, profile=profile).status_code == 202
    response = confirm(client, outbox.last_token())
    assert response.status_code == 201, response.text
    return response.json()
