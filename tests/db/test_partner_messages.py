"""#91 against Postgres (SQLite has no row locks): the 100 messages a day hold when requests come
in together, no message is left behind with an account that is deleted at the same moment, and the
constraints of the migration hold.
Fixtures from test_nfr3_concurrency.py; runs only with TEST_DATABASE_URL, like there."""

import contextlib
import threading
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, event, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.models as m
from app.services import accounts, partners
from app.services.security import hash_password
from domain.types import Format
from tests.db.test_nfr3_concurrency import POSTGRES_URL, Scenario
from tests.db.test_nfr3_concurrency import engine as engine  # noqa: F401  (fixture)
from tests.db.test_nfr3_concurrency import scenario as scenario  # noqa: F401  (fixture)

pytestmark = [
    pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)"),
    pytest.mark.parametrize("scenario", [2], indirect=True),
]
PASSWORD = "a password for this test"


def past_session(engine, scenario: Scenario) -> tuple[int, int]:
    """The student and the owner had a session two hours ago. Returns (student, owner)."""
    student_id = scenario.clients[0].get("/api/me").json()["id"]
    with Session(engine) as db:
        slot = db.get(m.Slot, scenario.slot_id)
        slot.start = datetime.now(UTC) - timedelta(hours=2)
        db.add(m.Booking(slot_id=slot.id, booker_id=student_id))
        db.commit()
        return student_id, slot.owner_id


def until_blocked(engine, request: Future) -> None:
    """Until some connection waits for a lock, or the request is done because it did not wait."""
    waiting = text(
        "SELECT count(*) FROM pg_stat_activity"
        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    give_up = time.monotonic() + 20
    while not request.done() and time.monotonic() < give_up:
        with Session(engine) as db:
            if db.scalar(waiting):
                return
        time.sleep(0.02)


@pytest.fixture
def forget_kept_points(engine) -> Iterator[None]:
    """Deleted accounts leave rows the scenario does not know, before it deletes the users."""
    yield
    with Session(engine) as db:
        db.execute(delete(m.KeptPoints))
        db.commit()


def with_password(engine, *user_ids: int) -> None:
    with Session(engine) as db:
        for user_id in user_ids:
            db.get(m.User, user_id).password_hash = hash_password(PASSWORD)
        db.commit()


def count(engine, *where) -> int:
    with Session(engine) as db:
        return db.scalar(select(func.count()).select_from(m.PartnerMessage).where(*where))


def test_91_simultaneous_messages_keep_to_100_a_day(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch
):
    """The owner writes to two partners at once, 99 messages already sent. Each request waits
    after counting until another one has counted as well, at most half a second: under the lock of
    the sender none can. With a lock on the recipients only, both would count 99."""
    student_id, owner_id = past_session(engine, scenario)
    other_id = scenario.clients[1].get("/api/me").json()["id"]
    with Session(engine) as db:
        slot = m.Slot(
            owner_id=owner_id,
            start=datetime.now(UTC) - timedelta(hours=5),
            format=Format.TECHNICAL,
            duration_minutes=60,
            online=True,
        )
        db.add(slot)
        db.flush()
        db.add(m.Booking(slot_id=slot.id, booker_id=other_id))
        db.add_all(
            m.PartnerMessage(sender_id=owner_id, recipient_id=student_id, text="x")
            for _ in range(99)
        )
        db.commit()
    real, counted = partners.sent_today, threading.Barrier(2)

    def count_together(*args, **kwargs):
        n = real(*args, **kwargs)
        with contextlib.suppress(threading.BrokenBarrierError):
            counted.wait(0.5)
        return n

    monkeypatch.setattr(partners, "sent_today", count_together)
    start = threading.Barrier(6, timeout=30)

    def send(n: int) -> int:
        client = TestClient(scenario.owner.app, cookies=scenario.owner.cookies)
        start.wait()
        url = f"/api/partners/{(student_id, other_id)[n % 2]}/messages"
        return client.post(url, json={"text": "together"}).status_code

    with ThreadPoolExecutor(6) as pool:
        codes = Counter(pool.map(send, range(6)))
    assert codes == Counter({201: 1, 429: 5}), codes
    assert count(engine, m.PartnerMessage.sender_id == owner_id) == 100


def test_91_no_message_stays_with_an_account_deleted_meanwhile(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch, forget_kept_points
):
    """The message has passed every check when the owner deletes the account. The deletion waits
    for it (both lock the owner) and takes it along; without the lock it would be stored after."""
    student_id, owner_id = past_session(engine, scenario)
    with_password(engine, owner_id)
    checked, go_on = threading.Event(), threading.Event()
    real = partners.sent_today

    def paused(*args, **kwargs):
        checked.set()
        assert go_on.wait(30)
        return real(*args, **kwargs)

    monkeypatch.setattr(partners, "sent_today", paused)
    try:
        with ThreadPoolExecutor(2) as pool:
            url = f"/api/partners/{owner_id}/messages"
            sending = pool.submit(scenario.clients[0].post, url, json={"text": "last words"})
            assert checked.wait(30)
            deleting = pool.submit(
                scenario.owner.request, "DELETE", "/api/me", json={"password": PASSWORD}
            )
            until_blocked(engine, deleting)
            go_on.set()
            assert sending.result(60).status_code == 201
            assert deleting.result(60).status_code == 204
        assert count(engine, m.PartnerMessage.recipient_id == owner_id) == 0
    finally:
        go_on.set()


def test_91_no_message_from_an_account_deleted_meanwhile(
    engine, scenario: Scenario, monkeypatch: pytest.MonkeyPatch, forget_kept_points
):
    """The other way round (both reviews of #91): the owner deletes the account and sends from a
    second tab. The message is logged in and waits for the lock; after the deletion it must not
    be stored, or the partner would keep it."""
    student_id, owner_id = past_session(engine, scenario)
    with_password(engine, owner_id)
    erasing, go_on = threading.Event(), threading.Event()
    real = accounts.erase

    def paused(*args, **kwargs):
        erasing.set()
        assert go_on.wait(30)
        return real(*args, **kwargs)

    monkeypatch.setattr(accounts, "erase", paused)
    second_tab = TestClient(scenario.owner.app, cookies=scenario.owner.cookies)
    try:
        with ThreadPoolExecutor(2) as pool:
            deleting = pool.submit(
                scenario.owner.request, "DELETE", "/api/me", json={"password": PASSWORD}
            )
            assert erasing.wait(30)
            url = f"/api/partners/{student_id}/messages"
            sending = pool.submit(second_tab.post, url, json={"text": "last words"})
            until_blocked(engine, sending)
            go_on.set()
            assert deleting.result(60).status_code == 204
            assert sending.result(60).status_code == 401
        assert count(engine, m.PartnerMessage.sender_id == owner_id) == 0
    finally:
        go_on.set()


def test_91_two_partners_delete_their_accounts_at_once(
    engine, scenario: Scenario, forget_kept_points
):
    """Both delete the same messages. After its first statement on them each waits for the other,
    at most half a second: deleting those sent and then those received was a deadlock here."""
    student_id, owner_id = past_session(engine, scenario)
    with_password(engine, student_id, owner_id)
    with Session(engine) as db:
        for a, b in ((student_id, owner_id), (owner_id, student_id)):
            db.add(m.PartnerMessage(sender_id=a, recipient_id=b, text="x"))
        db.commit()
    met, seen = threading.Barrier(2), set()

    def meet(conn, cursor, statement, *_):
        if "partner_messages" in statement and threading.get_ident() not in seen:
            seen.add(threading.get_ident())
            with contextlib.suppress(threading.BrokenBarrierError):
                met.wait(0.5)

    event.listen(engine, "after_cursor_execute", meet)
    try:
        with ThreadPoolExecutor(2) as pool:
            requests = [
                pool.submit(c.request, "DELETE", "/api/me", json={"password": PASSWORD})
                for c in (scenario.owner, scenario.clients[0])
            ]
            assert [r.result(60).status_code for r in requests] == [204, 204]
    finally:
        event.remove(engine, "after_cursor_execute", meet)
    assert len(seen) == 2
    assert count(engine) == 0


@pytest.mark.parametrize("wrong", ["empty", "too long", "to oneself"])
def test_91_the_database_refuses_what_the_api_never_stores(engine, scenario: Scenario, wrong: str):
    """The constraints of the migration itself: ``alembic check`` does not compare them."""
    student_id, owner_id = past_session(engine, scenario)
    body = {"empty": "", "too long": "x" * 1001}.get(wrong, "x")
    to = student_id if wrong == "to oneself" else owner_id
    with Session(engine) as db:
        db.add(m.PartnerMessage(sender_id=student_id, recipient_id=owner_id, text="x" * 1000))
        db.commit()
        db.add(m.PartnerMessage(sender_id=student_id, recipient_id=to, text=body))
        with pytest.raises(IntegrityError):
            db.commit()
