"""NFR-3 against Postgres: simultaneous booking requests for one slot create exactly one booking.
Also the row locks of the tick: mails sent once by two ticks at the same moment, and a calendar
the tick reads while the student changes it (FR-31, FR-32; review of PR #14 by CS 2).

Test setup by CS 1 (package D); further test cases are BWL 2's (plan, package D). Use the
fixtures below: `scenario` creates an owner with one free slot and N students who are logged
in, and `book_simultaneously` sends their requests at the same moment.

Runs only with TEST_DATABASE_URL (CI sets it; locally a database of its own, see the README,
"Tests gegen Postgres":
TEST_DATABASE_URL=postgresql+psycopg://sanktready:sanktready@localhost:5433/sanktready_test).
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
from functools import partial
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.orm import Session, sessionmaker

import app.models as m
from app.auth import SESSION_COOKIE
from app.db import get_db
from app.main import create_app
from app.services import busy, rate_limit, rules
from app.services.email import get_email_sender
from app.services.security import new_token
from domain.programmes import Level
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
    # A wait for a lock gives up after 30 s instead of hanging the run (review of PR #41 by CS 2)
    engine = create_engine(
        POSTGRES_URL,
        pool_size=25,
        max_overflow=5,
        connect_args={"options": "-c lock_timeout=30000"},
    )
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
                    level=Level.MASTER,
                    university_key="unisg.ch",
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
        slots = select(m.Slot.id).where(m.Slot.owner_id.in_(user_ids))  # also rows a move made
        bookings = select(m.Booking.id).where(m.Booking.slot_id.in_(slots))
        db.execute(delete(m.Point).where(m.Point.booking_id.in_(bookings)))
        db.execute(delete(m.Rating).where(m.Rating.booking_id.in_(bookings)))  # A12 tests
        db.execute(delete(m.Booking).where(m.Booking.slot_id.in_(slots)))
        db.execute(delete(m.Slot).where(m.Slot.owner_id.in_(user_ids)))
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


@pytest.mark.parametrize("scenario", [2], indirect=True)
def test_giving_up_an_own_slot_while_someone_books_it_happens_only_one_way(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch
):
    """#83 (review by CS 1): Ben books the owner's slot and gives up his own open slot at that
    time (``replace_slot_id``) while Carla books that own slot of his. Both lock Ben and his slot
    (lock_student, FOR UPDATE), so one waits for the other: his slot ends up booked by Carla or
    deleted for his booking, never both.

    Each booking waits 0.3 s before its commit, so the two really overlap. Without the two locks
    this fails; with either one alone it passes (checked on 10.12.2026)."""
    from app.services import calendar

    ben, carla = scenario.clients
    with Session(engine) as db:
        start = db.get(m.Slot, scenario.slot_id).start
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    own = ben.post("/api/slots", json=body | {"online": True}).json()["id"]
    claim = calendar.claim_entries

    def claim_slowly(*args, **kwargs):
        time.sleep(0.3)
        return claim(*args, **kwargs)

    monkeypatch.setattr(calendar, "claim_entries", claim_slowly)
    barrier = threading.Barrier(2, timeout=30)
    codes: dict[str, int | str] = {}

    def attempt(who: str, client: TestClient, payload: dict) -> None:
        try:
            barrier.wait()
            codes[who] = client.post("/api/bookings", json=payload).status_code
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            barrier.abort()
            codes[who] = f"{type(error).__name__}: {error}"

    threads = [
        threading.Thread(
            target=attempt,
            args=("ben", ben, {"slot_id": scenario.slot_id, "replace_slot_id": own}),
        ),
        threading.Thread(target=attempt, args=("carla", carla, {"slot_id": own})),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    with Session(engine) as db:
        deleted = db.get(m.Slot, own).deleted_at is not None
    booked = active_bookings(engine, own) == 1
    assert deleted != booked, (codes, deleted, booked)
    if booked:  # Carla first: Ben's own slot is no longer open, nothing of his changes
        assert codes == {"carla": 201, "ben": 409}, codes
        assert active_bookings(engine, scenario.slot_id) == 0
    else:  # Ben first: his slot is gone for Carla
        assert codes == {"ben": 201, "carla": 404}, codes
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


@pytest.mark.parametrize("scenario", [1], indirect=True)
def test_fr9_a_session_moved_while_the_tick_waits_for_its_lock_is_not_reminded_now(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch
):
    """Review of #61 by CS 2: the tick finds the session due (it starts in 20 h); the move (#54)
    holds the booking's lock while the tick waits for it, and moves it five days later. A query
    that waited for a lock returns the other rows of a join as they were when it began, so the
    old start; the tick reads the slot again after the lock (jobs._slot_of) and sends nothing.
    The move waits 0.5 s before it commits, so the tick really waits (fails with the slot of the
    join, checked)."""
    from app.services import calendar, jobs

    [booker] = scenario.clients
    booking_id = booker.post("/api/bookings", json={"slot_id": scenario.slot_id}).json()["id"]
    with Session(engine) as db:
        start = db.get(m.Slot, scenario.slot_id).start
    later = start + timedelta(days=5)
    body = {"kind": "time", "start": later.isoformat()}
    proposal = booker.post(f"/api/bookings/{booking_id}/proposal", json=body).json()["proposal"]
    found, locked = threading.Event(), threading.Event()
    claim = calendar.claim_entries

    def claim_slowly(*args):  # in the move: slot moved, booking locked, not committed yet
        locked.set()
        time.sleep(0.5)  # meanwhile the tick waits for the lock
        return claim(*args)

    monkeypatch.setattr(calendar, "claim_entries", claim_slowly)

    class WaitsForTheMove(Session):
        due = False

        def execute(self, *args, **kwargs):
            if self.due:
                return super().execute(*args, **kwargs)
            self.due = True  # the first query: the due bookings, before the move
            result = super().execute(*args, **kwargs).all()
            found.set()
            assert locked.wait(timeout=30)
            return SimpleNamespace(all=lambda: result)

    mails: list = []
    results: dict[str, object] = {}

    def tick() -> None:
        try:
            with WaitsForTheMove(engine) as db:
                outbox = SimpleNamespace(send=mails.append)
                now = start - timedelta(hours=20)
                results["tick"] = jobs.session_reminders(db, now, outbox, until={})
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            locked.set()
            results["tick"] = f"{type(error).__name__}: {error}"

    def move() -> None:
        try:
            assert found.wait(timeout=30)
            answer = {"created_at": proposal["created_at"]}
            url = f"/api/bookings/{booking_id}/proposal/accept"
            results["move"] = scenario.owner.post(url, json=answer).status_code
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            results["move"] = f"{type(error).__name__}: {error}"

    threads = [threading.Thread(target=tick), threading.Thread(target=move)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert results == {"tick": {"session_reminders": 0}, "move": 200}, results
    assert mails == []
    with Session(engine) as db:
        booking = db.get(m.Booking, booking_id)
        assert booking.reminded_at is None  # reminded 24 h before the new start
        assert db.get(m.Slot, booking.slot_id).start == later


@pytest.mark.parametrize("scenario", [1], indirect=True)
def test_fr10_a_cancellation_that_waits_for_a_move_counts_from_the_new_start(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch
):
    """Approval of #61 by CS 2: the routes lock the booking with active_session(lock=True); a
    route that waited for the lock of a move got the slot of the join as it was before, with the
    old start. Here the session starts in 20 h and moves five days later while the cancellation
    waits: it is counted from the new start, so no point (with the join: 1 point, checked)."""
    from app.services import calendar

    [booker] = scenario.clients
    booking_id = booker.post("/api/bookings", json={"slot_id": scenario.slot_id}).json()["id"]
    soon = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(hours=20)
    with Session(engine) as db:
        db.get(m.Slot, scenario.slot_id).start = soon
        db.commit()
    later = soon + timedelta(days=5)
    body = {"kind": "time", "start": later.isoformat()}
    proposal = booker.post(f"/api/bookings/{booking_id}/proposal", json=body).json()["proposal"]
    locked = threading.Event()
    claim = calendar.claim_entries

    def claim_slowly(*args):  # in the move: slot moved, booking locked, not committed yet
        locked.set()
        time.sleep(0.5)  # meanwhile the cancellation waits for the lock
        return claim(*args)

    monkeypatch.setattr(calendar, "claim_entries", claim_slowly)
    results: dict[str, object] = {}

    def move() -> None:
        answer = {"created_at": proposal["created_at"]}
        url = f"/api/bookings/{booking_id}/proposal/accept"
        results["move"] = scenario.owner.post(url, json=answer).status_code

    def cancel() -> None:
        assert locked.wait(timeout=30)
        results["cancel"] = booker.post(f"/api/bookings/{booking_id}/cancel").json()

    assert run_threads(move, cancel) == []
    assert results == {"move": 200, "cancel": {"points": 0}}, results
    with Session(engine) as db:
        assert db.get(m.Booking, booking_id).status == m.BookingStatus.CANCELLED
        assert db.scalars(select(m.Point).where(m.Point.booking_id == booking_id)).all() == []


@pytest.mark.parametrize("scenario", [2], indirect=True)
def test_fr29_a_session_moved_to_a_new_slot_while_the_tick_waits_is_cancelled_now(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch
):
    """Approval of #61 by CS 2: the tick finds the session of a suspended owner; the move (#54)
    holds the booking's lock while the tick waits for it and moves the session to a new slot row
    (an earlier, cancelled booking keeps the old one). With the slot in the join of the lock the
    tick found no row and cancelled the session only in the next tick; now it locks the booking
    alone and reads the slot after it (jobs._slot_of). Fails with the join (checked)."""
    from app.services import calendar, jobs

    first, booker = scenario.clients
    earlier = first.post("/api/bookings", json={"slot_id": scenario.slot_id}).json()["id"]
    assert first.post(f"/api/bookings/{earlier}/cancel").status_code == 200
    booking_id = booker.post("/api/bookings", json={"slot_id": scenario.slot_id}).json()["id"]
    with Session(engine) as db:
        slot = db.get(m.Slot, scenario.slot_id)
        start, owner_id = slot.start, slot.owner_id
    later = start + timedelta(days=5)
    body = {"kind": "time", "start": later.isoformat()}
    proposal = booker.post(f"/api/bookings/{booking_id}/proposal", json=body).json()["proposal"]
    found, locked = threading.Event(), threading.Event()
    claim = calendar.claim_entries

    def claim_slowly(*args):  # in the move: new slot row, booking locked, not committed yet
        locked.set()
        time.sleep(0.5)  # meanwhile the tick waits for the lock
        return claim(*args)

    monkeypatch.setattr(calendar, "claim_entries", claim_slowly)

    class WaitsForTheMove(Session):
        due = False

        def scalars(self, *args, **kwargs):
            if self.due:
                return super().scalars(*args, **kwargs)
            self.due = True  # the first query: the due bookings, before the move
            result = super().scalars(*args, **kwargs).all()
            found.set()
            assert locked.wait(timeout=30)
            return SimpleNamespace(all=lambda: result)

    results: dict[str, object] = {}

    def tick() -> None:
        try:
            with WaitsForTheMove(engine) as db:
                outbox = SimpleNamespace(send=lambda mail: None)
                until = {owner_id: start + timedelta(days=30)}
                counts = jobs.suspension_cancellations(db, start - timedelta(days=2), outbox, until)
                results["tick"] = counts["suspension_cancellations"]
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            locked.set()
            results["tick"] = f"{type(error).__name__}: {error}"

    def move() -> None:
        try:
            assert found.wait(timeout=30)
            answer = {"created_at": proposal["created_at"]}
            url = f"/api/bookings/{booking_id}/proposal/accept"
            results["move"] = scenario.owner.post(url, json=answer).status_code
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            results["move"] = f"{type(error).__name__}: {error}"

    threads = [threading.Thread(target=tick), threading.Thread(target=move)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert results == {"tick": 1, "move": 200}, results
    with Session(engine) as db:
        booking = db.get(m.Booking, booking_id)
        assert booking.status == m.BookingStatus.CANCELLED
        assert booking.slot_id != scenario.slot_id  # it had moved to a new row
        moved = db.get(m.Slot, booking.slot_id)
        assert moved.start == later
        assert moved.deleted_at is not None  # the suspended owner's slot is withdrawn


CALL = {"focus": "", "online": True, "location": "", "video_call": True, "preparation": ""}


def call_agreed(scenario: Scenario, monkeypatch: pytest.MonkeyPatch) -> int:
    """The scenario's slot booked by its one student, with the video call agreed by both."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "zoom_sdk_key", "test-sdk-key")
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", "test-sdk-secret-0123456789")
    [booker] = scenario.clients
    booking_id = booker.post("/api/bookings", json={"slot_id": scenario.slot_id}).json()["id"]
    setup = scenario.owner.put(f"/api/bookings/{booking_id}/setup", json=CALL).json()
    agreed = booker.post(
        f"/api/bookings/{booking_id}/setup/agree", json={"version": setup["version"]}
    )
    assert agreed.status_code == 200, agreed.text
    return booking_id


def start_at(engine, scenario: Scenario, start: datetime) -> None:
    with Session(engine) as db:
        db.get(m.Slot, scenario.slot_id).start = start
        db.commit()


@pytest.mark.parametrize("scenario", [1], indirect=True)
def test_a12_a_no_show_report_waits_for_a_token_got_just_before_the_no_show_moment(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch
):
    """Review of #62 by CS 2: the student gets a token for the call just before FR-26's moment
    (15 minutes after the start); the token's transaction holds the booking's lock until it
    commits. The partner's no-show report right after that moment waits for the lock (rate locks
    the booking like the token) and then sees the join: 422. The token waits 2 s before it
    commits, so the report really comes in between (without the lock it went through, checked)."""
    from app.api import ratings
    from app.services import video_call

    booking_id = call_agreed(scenario, monkeypatch)
    moment = datetime.now(UTC) + timedelta(seconds=1.5)  # FR-26's moment, 15 min after the start
    start_at(engine, scenario, moment - ratings.NO_SHOW_DELAY)
    locked = threading.Event()
    sign = video_call.sign_token

    def sign_slowly(*args):  # in the token route: join added, booking locked, not committed
        locked.set()
        time.sleep(2)
        return sign(*args)

    monkeypatch.setattr(video_call, "sign_token", sign_slowly)
    results: dict[str, object] = {}
    [booker] = scenario.clients

    def token() -> None:
        try:
            url = f"/api/bookings/{booking_id}/call-token"
            results["token"] = booker.post(url, json={"accept_notice": True}).status_code
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            locked.set()
            results["token"] = f"{type(error).__name__}: {error}"

    def report() -> None:
        try:
            assert locked.wait(timeout=30)
            time.sleep(max(0.0, (moment - datetime.now(UTC)).total_seconds()) + 0.2)
            url = f"/api/bookings/{booking_id}/rating"
            response = scenario.owner.post(url, json={"no_show": True})
            results["report"] = (response.status_code, response.json().get("detail"))
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            results["report"] = f"{type(error).__name__}: {error}"

    threads = [threading.Thread(target=token), threading.Thread(target=report)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert results == {"token": 200, "report": (422, ratings.PARTNER_JOINED)}, results
    with Session(engine) as db:
        assert db.scalar(select(m.Point).where(m.Point.booking_id == booking_id)) is None


@pytest.mark.parametrize("scenario", [1], indirect=True)
def test_a12_a_token_that_waits_for_a_move_sees_the_new_start(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch
):
    """Review of #62 by CS 2: the session starts in 5 minutes and moves to a day later; the move
    holds the booking's lock while a token request waits for it. After the lock, active_session
    reads the slot again (the join would give the old start), so the call is not open yet and no
    join is kept for the old time. The move waits 0.5 s before it commits (fails with the slot of
    the join, checked)."""
    from app.services import calendar

    booking_id = call_agreed(scenario, monkeypatch)
    with Session(engine) as db:
        later = db.get(m.Slot, scenario.slot_id).start + timedelta(days=1)  # on the hour
    start_at(engine, scenario, datetime.now(UTC) + timedelta(minutes=5))
    [booker] = scenario.clients
    body = {"kind": "time", "start": later.isoformat()}
    proposal = booker.post(f"/api/bookings/{booking_id}/proposal", json=body).json()["proposal"]
    locked = threading.Event()
    claim = calendar.claim_entries

    def claim_slowly(*args):  # in the move: slot moved, booking locked, not committed yet
        locked.set()
        time.sleep(0.5)  # meanwhile the token request waits for the lock
        return claim(*args)

    monkeypatch.setattr(calendar, "claim_entries", claim_slowly)
    results: dict[str, object] = {}

    def move() -> None:
        try:
            answer = {"created_at": proposal["created_at"]}
            url = f"/api/bookings/{booking_id}/proposal/accept"
            results["move"] = scenario.owner.post(url, json=answer).status_code
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            locked.set()
            results["move"] = f"{type(error).__name__}: {error}"

    def token() -> None:
        try:
            assert locked.wait(timeout=30)
            url = f"/api/bookings/{booking_id}/call-token"
            response = booker.post(url, json={"accept_notice": True})
            results["token"] = (response.status_code, response.json().get("detail"))
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            results["token"] = f"{type(error).__name__}: {error}"

    threads = [threading.Thread(target=move), threading.Thread(target=token)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    opens_later = (409, "The call opens 15 minutes before the start.")
    assert results == {"move": 200, "token": opens_later}, results
    with Session(engine) as db:
        assert db.scalar(select(m.CallJoin).where(m.CallJoin.booking_id == booking_id)) is None


@pytest.mark.parametrize("scenario", [1], indirect=True)
@pytest.mark.parametrize("what", ["first call token", "change to the frozen setup"])
def test_a12_a_request_while_a_move_is_accepted_does_not_deadlock(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch, what: str
):
    """Re-review of #62 by CS 2: accepting a new time locks both students, then the booking
    (session_changes.accept_proposal). A request that locks the booking first and then needs the
    student's row waited for that row while holding the booking: the first call token changes it
    (the notice on Zoom), and a new row naming the student checks the foreign key (KEY SHARE,
    which FOR UPDATE blocks). Postgres then aborted one of the two: a 500. Here the students are
    held as accepting does while the request runs, then the booking is taken, as accepting does
    next. The token waits for its student before it locks the booking (lock_student first), and
    the change does not wait at all (lock_student takes FOR NO KEY UPDATE). Each fails without
    its fix (deadlock detected, checked)."""
    from app.api.slots import lock_student

    booking_id = call_agreed(scenario, monkeypatch)
    start_at(engine, scenario, datetime.now(UTC) + timedelta(minutes=5))  # call open, frozen
    [booker] = scenario.clients
    with Session(engine) as db:
        booking = db.get(m.Booking, booking_id)
        students = sorted({booking.booker_id, db.get(m.Slot, booking.slot_id).owner_id})
    results: dict[str, object] = {}

    def request() -> None:
        try:
            if what == "first call token":
                url = f"/api/bookings/{booking_id}/call-token"
                response = booker.post(url, json={"accept_notice": True})
            else:
                body = CALL | {"focus": "Brain teasers"}
                response = booker.put(f"/api/bookings/{booking_id}/setup", json=body)
            results["request"] = response.status_code
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            results["request"] = f"{type(error).__name__}: {error}"

    with Session(engine) as accepting:
        for student in students:  # as accept_proposal, in the order of book()
            lock_student(accepting, student)
        pid = accepting.scalar(text("SELECT pg_backend_pid()"))
        thread = threading.Thread(target=request, daemon=True)
        thread.start()
        wait_for(lambda: blocked_by(engine, pid) or not thread.is_alive())
        try:
            locked = select(m.Booking.id).where(m.Booking.id == booking_id).with_for_update()
            accepting.execute(locked)
            results["accept"] = "booking locked"
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            results["accept"] = f"{type(error).__name__}: {error}"
        accepting.rollback()
    thread.join(timeout=60)
    assert not thread.is_alive(), "the request hangs"
    assert results == {"accept": "booking locked", "request": 200}, results


def test_calendar_failing_mail_two_ticks_at_the_same_moment_send_once(engine):
    """Package H: two ticks find the same failing calendar; the row is locked and checked again
    (told since the last good read?), so only one sends. Each run waits at a barrier after the
    query, so the two really overlap; without the check under the lock both send. Review of #60
    by CS 2: two failing calendars of the student, one mail for both, also here."""
    from app.services import jobs

    tag = uuid4().hex[:8]
    now = datetime.now(UTC)
    with Session(engine) as db:
        user = m.User(email=f"cal-{tag}@student.unisg.ch", password_hash="x")
        db.add(user)
        db.flush()
        for name in ("Uni", "Work"):
            db.add(
                m.CalendarSource(
                    student_id=user.id,
                    url=f"https://calendar.example/{name.lower()}.ics",
                    name=name,
                    connected_at=now - timedelta(days=3),
                    synced_at=now - timedelta(hours=25),
                    error="The calendar server is too slow. Try again later.",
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
            db.execute(delete(m.CalendarSource).where(m.CalendarSource.student_id == user_id))
            db.execute(delete(m.User).where(m.User.id == user_id))
            db.commit()


# --- FR-31, FR-32: the tick reads a calendar while the student changes it --------------------
# Review of PR #14 by CS 2: SQLite does not enforce row locks, so busy.sync is tested here. The
# tick reads the link for up to 20 s without a transaction, then locks the calendar's row, reads
# it again and saves only if it is still the calendar it read (#50: a row per calendar). The fetch
# and the parser are stubbed; events and Postgres's own lock view (pg_blocking_pids) set the
# order, not sleeps.

OLD_LINK = "https://calendar.example/old.ics"
NEW_LINK = "https://calendar.example/new.ics"
DAY = (datetime.now(UTC) + timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)


def hours(*starts: int) -> list[tuple[datetime, datetime]]:
    """One-hour busy times starting ``starts`` hours after DAY."""
    return [(DAY + timedelta(hours=h), DAY + timedelta(hours=h + 1)) for h in starts]


STORED = hours(8)  # what the last tick read from the old link
OLD_NOW = hours(9, 10)  # what the old link says now
NEW = hours(14)  # what the new link says

# Sessions as in the app (app.db.SessionLocal): objects keep their values after a commit, so the
# tick sees a change only because it reads the row again (populate_existing).
AppSession = partial(Session, expire_on_commit=False)


@dataclass
class Connected:
    student_id: int
    source_id: int  # the calendar with OLD_LINK
    client: TestClient  # the student, logged in
    began: datetime  # when the test started


@pytest.fixture
def connected(engine, scenario: Scenario) -> Iterator[Connected]:
    """The owner of the scenario's slot connected OLD_LINK; the last tick read it 10 minutes ago
    and stored STORED."""
    began = datetime.now(UTC)
    with Session(engine) as db:
        student_id = db.scalar(select(m.Slot.owner_id).where(m.Slot.id == scenario.slot_id))
        source = m.CalendarSource(
            student_id=student_id,
            url=OLD_LINK,
            connected_at=began - timedelta(days=1),
            synced_at=began - timedelta(minutes=10),
        )
        db.add(source)
        db.flush()
        db.add_all(
            m.BusyTime(student_id=student_id, source_id=source.id, starts=s, ends=e)
            for s, e in STORED
        )
        db.commit()
        source_id = source.id
    yield Connected(student_id, source_id, scenario.owner, began)
    with Session(engine) as db:
        db.execute(delete(m.CalendarSource).where(m.CalendarSource.student_id == student_id))
        db.execute(delete(m.CalendarSettings).where(m.CalendarSettings.student_id == student_id))
        db.commit()


def busy_times(engine, student_id: int) -> list[tuple[datetime, datetime]]:
    with Session(engine) as db:
        rows = db.execute(
            select(m.BusyTime.starts, m.BusyTime.ends).where(m.BusyTime.student_id == student_id)
        )
        return sorted(tuple(row) for row in rows)


def calendars(engine, student_id: int) -> list[m.CalendarSource]:
    with Session(engine, expire_on_commit=False) as db:
        return list(
            db.scalars(select(m.CalendarSource).where(m.CalendarSource.student_id == student_id))
        )


def blocked_by(engine, pid: int) -> bool:
    """Another connection waits for a lock that the connection with ``pid`` holds."""
    with engine.connect() as conn:
        waiting = text(
            "SELECT count(*) FROM pg_stat_activity WHERE :pid = ANY(pg_blocking_pids(pid))"
        )
        return conn.scalar(waiting, {"pid": pid}) > 0


def wait_for(condition, seconds: float = 30) -> None:
    """Checks ``condition`` until it holds; gives up after ``seconds`` instead of hanging. Only
    how often it looks depends on time, not what the test sees."""
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise TimeoutError("the other side never got there")
        time.sleep(0.01)


def stub_reading(monkeypatch: pytest.MonkeyPatch, tick_fetch=None, tick_busy=None) -> None:
    """busy.fetch and busy.parse_busy without network and process. The page (connect) reads NEW;
    the tick calls ``tick_fetch`` first and reads ``tick_busy`` (default OLD_NOW)."""

    def fetch(url: str, user: str = "page") -> bytes:
        if user == "tick":
            assert url == OLD_LINK
            if tick_fetch is not None:
                tick_fetch()
        return b"BEGIN:VCALENDAR"

    def parse_busy(ics, start, end, user="page", wait=None):
        if user == "page":
            return NEW
        return tick_busy() if tick_busy is not None else OLD_NOW

    monkeypatch.setattr(busy, "fetch", fetch)
    monkeypatch.setattr(busy, "parse_busy", parse_busy)


def change(connected: Connected, what: str) -> None:
    """The student removes the calendar, and then connects NEW_LINK or OLD_LINK again, through
    the API (#50: a link is not replaced in place)."""
    path = f"/api/calendar/sources/{connected.source_id}"
    assert connected.client.delete(path).status_code == 204
    if what != "disconnect":
        body = {"url": NEW_LINK if what == "new link" else OLD_LINK, "consent": True}
        assert connected.client.post("/api/calendar/sources", json=body).status_code == 201


def assert_the_change_won(engine, connected: Connected, what: str) -> None:
    """Nothing of the tick's read of OLD_LINK is left: neither its busy times nor its error. After
    "same link again" what the page read when connecting (NEW) stays, not the tick's older read."""
    rows = calendars(engine, connected.student_id)
    if what == "disconnect":
        assert rows == []
        assert busy_times(engine, connected.student_id) == []
        return
    [source] = rows
    assert source.url == (NEW_LINK if what == "new link" else OLD_LINK)
    assert source.connected_at >= connected.began
    assert source.synced_at >= connected.began  # the connect, not the old tick
    assert busy_times(engine, connected.student_id) == NEW
    assert source.error is None


def run_threads(*targets) -> list[str]:
    """Runs each target in a thread of its own; returns the errors instead of hanging."""
    errors: list[str] = []

    def run(target) -> None:
        try:
            target()
        except Exception as error:  # noqa: BLE001  (reported in the result instead)
            errors.append(f"{type(error).__name__}: {error}")

    # Daemons: one that hangs fails the assert below without keeping pytest from ending (review
    # of PR #41 by CS 2)
    threads = [
        threading.Thread(target=run, args=(t,), name=str(i), daemon=True)
        for i, t in enumerate(targets)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads), "a thread hangs"
    return errors


def tick(engine, source_id: int, now: datetime, session=AppSession) -> None:
    """What the tick does for one calendar (jobs._sync_due)."""
    with session(engine) as db:
        busy.sync(db, db.get(m.CalendarSource, source_id), now)


@pytest.mark.parametrize("scenario", [0], indirect=True)
@pytest.mark.parametrize("read", ["busy times", "error"])
@pytest.mark.parametrize("what", ["disconnect", "new link", "same link again"])
def test_fr31_a_change_while_the_tick_reads_the_link_wins(
    engine, connected: Connected, monkeypatch: pytest.MonkeyPatch, what: str, read: str
):
    """The student disconnects or pastes a new link while the tick reads the old one; the change
    commits before the tick saves. The tick reads the row again under the lock, sees another link
    and saves nothing: neither the old link's busy times nor, if it could not be read, its error.
    The tick's fetch waits until the change is committed. Fails without the check "link
    unchanged" in busy.sync, and without populate_existing (the tick would see its old copy).
    "same link again": disconnected and connected again, the same link; the time it was connected
    tells the two apart (review of PR #41 by CS 2), otherwise the tick wrote its older read, or its
    error right after the student connected."""
    reading, changed = threading.Event(), threading.Event()

    def tick_fetch() -> None:
        reading.set()
        assert changed.wait(30)
        if read == "error":
            raise busy.SourceError("The calendar server answered 404. Is it still published?")

    def student() -> None:
        assert reading.wait(30)
        try:
            change(connected, what)
        finally:
            changed.set()

    stub_reading(monkeypatch, tick_fetch)
    errors = run_threads(lambda: tick(engine, connected.source_id, datetime.now(UTC)), student)
    assert errors == []
    assert_the_change_won(engine, connected, what)


@pytest.mark.parametrize("scenario", [0], indirect=True)
@pytest.mark.parametrize("what", ["disconnect", "new link"])
def test_fr31_a_change_while_the_tick_saves_waits_for_it_and_wins(
    engine, connected: Connected, monkeypatch: pytest.MonkeyPatch, what: str
):
    """The other order: the tick has locked the row, found the link unchanged and is saving when
    the student removes the calendar (and connects a new link). The removal waits for the lock and
    then deletes what the tick saved. The tick stops right before its commit until Postgres shows
    the change waiting for the tick's lock. Fails without with_for_update in busy.sync or in the
    removal: the removal then deletes the busy times first and waits for the row, while the tick
    holds the row and waits for the busy times, and Postgres stops one of the two (deadlock;
    checked on 01.12.2026, again for #50)."""
    saving, done = threading.Event(), threading.Event()
    waited: list[bool] = []

    class Saving(Session):
        commits = 0

        def commit(self) -> None:
            self.commits += 1
            if self.commits == 2:  # busy.sync commits first before the fetch, then in store
                pid = self.connection().exec_driver_sql("SELECT pg_backend_pid()").scalar()
                saving.set()
                wait_for(lambda: done.is_set() or blocked_by(engine, pid))
                waited.append(not done.is_set())
            super().commit()

    def student() -> None:
        assert saving.wait(30)
        try:
            change(connected, what)
        finally:
            done.set()

    stub_reading(monkeypatch)
    errors = run_threads(
        lambda: tick(engine, connected.source_id, datetime.now(UTC), Saving), student
    )
    assert errors == []
    assert waited == [True]  # the change waited for the tick's lock
    assert_the_change_won(engine, connected, what)


@pytest.mark.parametrize("scenario", [0], indirect=True)
def test_fr32_two_ticks_read_the_same_calendar_at_the_same_moment(
    engine, connected: Connected, monkeypatch: pytest.MonkeyPatch
):
    """Two ticks (two replicas during a new revision: jobs._SYNCING holds only within one
    process) read the same calendar at the same moment. Both are past the fetch before either
    saves (barrier); the first to save stops before its commit until Postgres shows the other
    waiting for its lock. With the lock the second waits, reads the row again and replaces what
    the first saved: one set of busy times, and synced_at from the same tick. Fails without
    with_for_update: both delete the old busy times, and both sets end up stored."""
    read = {"0": hours(9, 10), "1": hours(11, 12)}  # what each tick read
    nows = {"0": datetime.now(UTC), "1": datetime.now(UTC) + timedelta(seconds=1)}
    barrier = threading.Barrier(2, timeout=30)
    done = {name: threading.Event() for name in read}
    saved: list[str] = []

    class Saving(Session):
        commits = 0

        def commit(self) -> None:
            self.commits += 1
            if self.commits != 2:  # busy.sync commits first before the fetch, then in store
                return super().commit()
            me = threading.current_thread().name
            other = done["1" if me == "0" else "0"]
            pid = self.connection().exec_driver_sql("SELECT pg_backend_pid()").scalar()
            wait_for(lambda: other.is_set() or blocked_by(engine, pid))
            # Before the commit: the other tick waits for this lock, so this is the order of the
            # commits; after it, the other could append first (review of PR #41 by CS 2)
            saved.append(me)
            super().commit()

    def run_tick() -> None:
        me = threading.current_thread().name
        try:
            tick(engine, connected.source_id, nows[me], Saving)
        finally:
            done[me].set()

    stub_reading(
        monkeypatch,
        tick_fetch=barrier.wait,
        tick_busy=lambda: read[threading.current_thread().name],
    )
    errors = run_threads(run_tick, run_tick)
    assert errors == []
    assert len(saved) == 2
    last = saved[-1]
    assert busy_times(engine, connected.student_id) == read[last]
    [source] = calendars(engine, connected.student_id)
    assert source.url == OLD_LINK
    assert source.synced_at == nows[last]
    assert source.error is None


@pytest.mark.parametrize("scenario", [0], indirect=True)
def test_60_a_rename_while_another_tab_removes_the_calendar_answers_404(
    engine, connected: Connected
):
    """Re-review of #60 by CS 2: rename read the calendar without a lock. A removal in another
    tab between its select and its commit gave a StaleDataError, a 500. Now rename locks the row
    as the removal does: here the removal holds it, the rename waits (Postgres shows it), and
    after the removal it answers 404. Fails without with_for_update in rename (500)."""
    answers: list[int] = []
    with Session(engine) as removal:
        pid = removal.connection().exec_driver_sql("SELECT pg_backend_pid()").scalar()
        mine = m.CalendarSource.id == connected.source_id
        removal.scalar(select(m.CalendarSource).where(mine).with_for_update())
        removal.execute(delete(m.BusyTime).where(m.BusyTime.source_id == connected.source_id))
        removal.execute(delete(m.CalendarSource).where(mine))

        def rename() -> None:
            path = f"/api/calendar/sources/{connected.source_id}"
            answers.append(connected.client.patch(path, json={"name": "Uni"}).status_code)

        def remove() -> None:
            wait_for(lambda: blocked_by(engine, pid))
            removal.commit()

        errors = run_threads(rename, remove)
    assert errors == []
    assert answers == [404]
    assert calendars(engine, connected.student_id) == []
