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
    return engine


@pytest.fixture
def db(engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture
def outbox() -> Outbox:
    return Outbox()


@pytest.fixture
def client(engine, outbox: Outbox) -> Iterator[TestClient]:
    make_session = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with make_session() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_email_sender] = lambda: outbox
    for limiter in rate_limit.ALL:
        limiter.reset()
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


PROFILE = {
    "name": "Anna Muster",
    "programme": "Master in Strategy and International Management (SIM)",
    "semester": 3,
    "tracks": ["consulting"],
    "formats": ["case_study", "personal_fit"],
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


def sign_up(client: TestClient, outbox: Outbox, email: str = "anna.muster@student.unisg.ch"):
    """Register and click the confirmation link: the client is logged in afterwards."""
    assert register(client, email).status_code == 202
    response = client.post("/api/auth/confirm", json={"token": outbox.last_token()})
    assert response.status_code == 201, response.text
    return response.json()
