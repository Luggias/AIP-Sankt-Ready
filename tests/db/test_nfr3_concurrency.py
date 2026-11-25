"""NFR-3 against Postgres: simultaneous booking requests for one slot create exactly one booking.

Test setup by CS 1 (package D); further test cases are BWL 2's (plan, package D). Use the
fixtures below: `scenario` creates an owner with one free slot and N students who are logged
in, and `book_simultaneously` sends their requests at the same moment.

Runs only with TEST_DATABASE_URL (CI sets it; locally:
TEST_DATABASE_URL=postgresql+psycopg://sanktready:sanktready@localhost:5433/sanktready).
Unlike tests/db/test_schema.py this needs real commits from parallel connections, so the rows
are created for real and deleted again afterwards.
"""

import os
import threading
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.orm import Session, sessionmaker

import app.models as m
from app.auth import SESSION_COOKIE
from app.db import get_db
from app.main import create_app
from app.services import rate_limit
from app.services.security import new_token
from domain.types import Format

POSTGRES_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")


@dataclass
class Scenario:
    slot_id: int
    clients: list[TestClient]  # one logged-in student per client


@pytest.fixture
def engine():
    engine = create_engine(POSTGRES_URL, pool_size=25, max_overflow=5)
    yield engine
    engine.dispose()


@pytest.fixture
def scenario(engine, request) -> Iterator[Scenario]:
    """An owner with one free slot in 3 days and `students` logged-in students (default 20)."""
    students = getattr(request, "param", 20)
    tag = uuid4().hex[:8]
    make_session = sessionmaker(bind=engine, expire_on_commit=False)
    app = create_app()

    def override_db():
        with make_session() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    for limiter in rate_limit.ALL:
        limiter.reset()

    with make_session() as db:
        users = [
            m.User(email=f"nfr3-{tag}-{i}@student.unisg.ch", password_hash="x")
            for i in range(students + 1)
        ]
        db.add_all(users)
        db.flush()
        for user in users:
            db.add(
                m.Profile(
                    student_id=user.id,
                    name=f"Student {user.id}",
                    programme="Master in Banking and Finance (MBF)",
                    semester=1,
                    tracks=["consulting"],
                    languages=["en"],
                )
            )
        start = (datetime.now(UTC) + timedelta(days=3)).replace(minute=0, second=0, microsecond=0)
        slot = m.Slot(
            owner_id=users[0].id,
            start=start,
            format=Format.TECHNICAL,
            duration_minutes=60,
            online=True,
        )
        db.add(slot)
        clients = []
        for user in users[1:]:
            token, token_hash = new_token()
            db.add(
                m.AuthSession(
                    token_hash=token_hash,
                    user_id=user.id,
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                )
            )
            clients.append(TestClient(app, cookies={SESSION_COOKIE: token}))
        db.commit()
        user_ids = [u.id for u in users]
        slot_id = slot.id

    yield Scenario(slot_id=slot_id, clients=clients)

    with make_session() as db:  # clean up in the order the foreign keys require
        db.execute(delete(m.Booking).where(m.Booking.slot_id == slot_id))
        db.execute(delete(m.Slot).where(m.Slot.id == slot_id))
        db.execute(delete(m.AuthSession).where(m.AuthSession.user_id.in_(user_ids)))
        db.execute(delete(m.Profile).where(m.Profile.student_id.in_(user_ids)))
        db.execute(delete(m.User).where(m.User.id.in_(user_ids)))
        db.commit()


def book_simultaneously(scenario: Scenario) -> Counter:
    """Every student sends POST /api/bookings at the same moment; returns the status codes.

    A thread that fails reports its error as an entry in the Counter instead of hanging the
    others at the barrier (review of PR #5): the barrier gives up after 30 s.
    """
    barrier = threading.Barrier(len(scenario.clients), timeout=30)
    results: list[int | str] = []
    lock = threading.Lock()

    def attempt(client: TestClient) -> None:
        try:
            barrier.wait()  # all threads leave this line together
            result: int | str = client.post(
                "/api/bookings", json={"slot_id": scenario.slot_id}
            ).status_code
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            barrier.abort()
            result = f"{type(error).__name__}: {error}"
        with lock:
            results.append(result)

    threads = [threading.Thread(target=attempt, args=(c,)) for c in scenario.clients]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return Counter(results)


def active_bookings(engine, slot_id: int) -> int:
    with Session(engine) as db:
        return db.scalar(
            select(func.count(m.Booking.id)).where(
                m.Booking.slot_id == slot_id, m.Booking.status == m.BookingStatus.ACTIVE
            )
        )


def test_nfr3_20_simultaneous_requests_make_exactly_one_booking(engine, scenario: Scenario):
    codes = book_simultaneously(scenario)
    assert codes == Counter({201: 1, 409: 19}), codes
    assert active_bookings(engine, scenario.slot_id) == 1
