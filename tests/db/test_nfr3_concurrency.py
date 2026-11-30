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
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.orm import Session, sessionmaker

import app.models as m
from app.auth import SESSION_COOKIE
from app.db import get_db
from app.main import create_app
from app.services import rate_limit, rules
from app.services.email import get_email_sender
from app.services.security import new_token
from domain.types import Format

POSTGRES_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")


@dataclass
class Scenario:
    slot_id: int
    clients: list[TestClient]  # one logged-in student per client
    owner: TestClient  # the owner of the slot, logged in too
    mails: list  # what the app sent (FR-10 cancellation mails)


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
    mails: list = []
    app.dependency_overrides[get_email_sender] = lambda: SimpleNamespace(send=mails.append)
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
        for user in users:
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

    yield Scenario(slot_id=slot_id, clients=clients[1:], owner=clients[0], mails=mails)

    with make_session() as db:  # clean up in the order the foreign keys require
        bookings = select(m.Booking.id).where(m.Booking.slot_id == slot_id)
        db.execute(delete(m.Point).where(m.Point.booking_id.in_(bookings)))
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


@pytest.mark.parametrize("scenario", [1], indirect=True)
def test_fr10_both_students_cancel_at_the_same_moment_it_happens_once(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch
):
    """FR-10 (review of FR-10): the booking row is locked, so of two simultaneous cancellations by
    the owner and the booker exactly one succeeds; the other sees no active booking any more.

    Each cancellation waits 0.3 s between reading the booking and committing, so the two really
    overlap; without the lock both would succeed (checked by removing lock=True)."""
    [booker] = scenario.clients
    booking_id = booker.post("/api/bookings", json={"slot_id": scenario.slot_id}).json()["id"]
    points = rules.cancellation_points

    def slow_points(cancelled_at, start):
        time.sleep(0.3)
        return points(cancelled_at, start)

    monkeypatch.setattr(rules, "cancellation_points", slow_points)
    barrier = threading.Barrier(2, timeout=30)
    results: list[int | str] = []
    lock = threading.Lock()

    def attempt(client: TestClient) -> None:
        try:
            barrier.wait()
            result: int | str = client.post(f"/api/bookings/{booking_id}/cancel").status_code
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            barrier.abort()
            result = f"{type(error).__name__}: {error}"
        with lock:
            results.append(result)

    threads = [threading.Thread(target=attempt, args=(c,)) for c in (booker, scenario.owner)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert Counter(results) == Counter({200: 1, 404: 1}), results
    assert active_bookings(engine, scenario.slot_id) == 0
    # Only one cancellation went out: its two mails (partner and the one who cancelled) remove the
    # calendar entry once (FR-37).
    removals = [
        mail for mail in scenario.mails if mail.calendar and mail.calendar.method == "CANCEL"
    ]
    assert len(removals) == 2


def test_fr27_two_ticks_at_the_same_moment_send_the_end_of_a_suspension_once(engine):
    """Review of PR #28 by CS 1: the mail is marked as sent only after it went out, so the
    notice stays locked while it is sent. A second tick at the same moment waits and then finds
    it sent. The mail takes 0.5 s, so the two really overlap; without the lock both send it."""
    from app.services import jobs

    tag = uuid4().hex[:8]
    with Session(engine) as db:
        user = m.User(email=f"fr27-{tag}@student.unisg.ch", password_hash="x")
        db.add(user)
        db.flush()
        db.add(m.SuspensionNotice(student_id=user.id, until=datetime.now(UTC) - timedelta(days=1)))
        db.commit()
        user_id, email = user.id, user.email

    sent: list[str] = []
    lock = threading.Lock()

    class Slow:
        def send(self, mail) -> None:
            time.sleep(0.5)
            with lock:
                sent.append(mail.to)

    barrier = threading.Barrier(2, timeout=30)
    errors: list[str] = []

    def run_tick() -> None:
        try:
            with Session(engine, expire_on_commit=False) as db:
                barrier.wait()
                jobs.suspension_lifted(db, datetime.now(UTC), Slow(), until={})
        except Exception as error:  # noqa: BLE001  (reported below)
            barrier.abort()
            errors.append(f"{type(error).__name__}: {error}")

    try:
        threads = [threading.Thread(target=run_tick) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
        assert errors == []
        assert sent.count(email) == 1
    finally:
        with Session(engine) as db:
            db.execute(delete(m.SuspensionNotice).where(m.SuspensionNotice.student_id == user_id))
            db.execute(delete(m.User).where(m.User.id == user_id))
            db.commit()


@pytest.mark.parametrize("scenario", [1], indirect=True)
def test_fr9_two_ticks_at_the_same_moment_remind_once(engine, scenario: Scenario):
    """FR-9, package H: the tick may run twice at the same moment (two job runs). Both find the
    booking due, but it is locked and ``reminded_at`` checked again under the lock, so only one
    sends the two mails. Each run waits at a barrier after finding the due bookings, so the two
    really overlap; without the lock both would send (checked by removing with_for_update)."""
    from app.services import jobs

    [booker] = scenario.clients
    booking = booker.post("/api/bookings", json={"slot_id": scenario.slot_id}).json()
    with Session(engine) as db:
        start = db.get(m.Slot, scenario.slot_id).start
    barrier = threading.Barrier(2, timeout=30)

    class Overlapping(Session):
        found = False

        def execute(self, *args, **kwargs):
            if self.found:
                return super().execute(*args, **kwargs)
            self.found = True  # the first query: the due bookings
            result = super().execute(*args, **kwargs).all()
            barrier.wait()
            return SimpleNamespace(all=lambda: result)

    mails: list = []
    counts: list[int | str] = []
    lock = threading.Lock()

    def run() -> None:
        try:
            with Overlapping(engine) as db:
                outbox = SimpleNamespace(send=mails.append)
                result: int | str = jobs.session_reminders(db, start - timedelta(hours=23), outbox)[
                    "session_reminders"
                ]
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            barrier.abort()
            result = f"{type(error).__name__}: {error}"
        with lock:
            counts.append(result)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert sorted(counts, key=str) == [0, 1], counts
    assert len(mails) == 2  # one to each student, not four
    with Session(engine) as db:
        assert db.get(m.Booking, booking["id"]).reminded_at is not None


def test_calendar_failing_mail_two_ticks_at_the_same_moment_send_once(engine):
    """Package H: two ticks find the same failing calendar; the row is locked and checked again
    (told since the last good read?), so only one sends. Each run waits at a barrier after the
    query, so the two really overlap; without the check under the lock both send."""
    from app.services import jobs

    tag = uuid4().hex[:8]
    now = datetime.now(UTC)
    with Session(engine) as db:
        user = m.User(email=f"cal-{tag}@student.unisg.ch", password_hash="x")
        db.add(user)
        db.flush()
        db.add(
            m.CalendarSettings(
                student_id=user.id,
                source_url="https://calendar.example/feed.ics",
                source_connected_at=now - timedelta(days=3),
                source_synced_at=now - timedelta(hours=25),
                source_error="The calendar server is too slow. Try again later.",
            )
        )
        db.commit()
        user_id, email = user.id, user.email
    for limiter in rate_limit.ALL:
        limiter.reset()
    barrier = threading.Barrier(2, timeout=30)
    sent: list[str] = []
    errors: list[str] = []
    lock = threading.Lock()

    class Overlapping(Session):
        found = False

        def scalars(self, *args, **kwargs):
            if self.found:
                return super().scalars(*args, **kwargs)
            self.found = True  # the first query: the due calendars
            result = super().scalars(*args, **kwargs).all()
            barrier.wait()
            return SimpleNamespace(all=lambda: result)

    def run() -> None:
        try:
            with Overlapping(engine, expire_on_commit=False) as db:
                outbox = SimpleNamespace(
                    send=lambda mail: (lock.acquire(), sent.append(mail.to), lock.release())
                )
                jobs.calendar_failing_mails(db, now, outbox)
        except Exception as error:  # noqa: BLE001  (reported below)
            barrier.abort()
            errors.append(f"{type(error).__name__}: {error}")

    try:
        threads = [threading.Thread(target=run) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
        assert errors == []
        assert sent.count(email) == 1
    finally:
        with Session(engine) as db:
            db.execute(delete(m.CalendarSettings).where(m.CalendarSettings.student_id == user_id))
            db.execute(delete(m.User).where(m.User.id == user_id))
            db.commit()
