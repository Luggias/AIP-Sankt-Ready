"""The connected calendars through the API (CS 1): connect with consent, removing deletes the
data (FR-31), busy times (FR-32), proposed slots (FR-33), clashing slots (FR-34), own sessions do
not count as busy (FR-38), up to three calendars (#50). The calendar server is faked: ``fetch``
returns a prepared .ics.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models as m
from app.config import get_settings
from app.services import busy, ics_parse, jobs, rate_limit
from tests.api.conftest import Outbox, sign_up
from tests.api.test_calendar_invitations import booked  # noqa: F401  (fixture)
from tests.api.test_setup_deadline import quarter_hour

URL = "webcal://calendar.example.com/published/secret.ics"


def ics_with(*busy_times) -> bytes:
    busy_times = [(s.astimezone(UTC), e.astimezone(UTC)) for s, e in busy_times]
    events = "".join(
        f"BEGIN:VEVENT\r\nUID:{i}@t\r\nDTSTART:{s:%Y%m%dT%H%M%SZ}\r\n"
        f"DTEND:{e:%Y%m%dT%H%M%SZ}\r\nSUMMARY:Private\r\nEND:VEVENT\r\n"
        for i, (s, e) in enumerate(busy_times)
    )
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:t\r\n{events}END:VCALENDAR\r\n".encode()


@pytest.fixture
def server(monkeypatch):
    """The fake calendar server; set ``server.body`` or ``server.error``, or per link in
    ``server.bodies`` and ``server.errors`` (#50)."""

    class Server:
        body = ics_with()
        error: str | None = None
        bodies: dict[str, bytes] = {}
        errors: dict[str, str] = {}
        urls: list[str] = []

    def fetch(url, user="page"):
        Server.urls.append(url)
        error = Server.errors.get(url, Server.error)
        if error:
            raise busy.SourceError(error)
        return Server.bodies.get(url, Server.body)

    monkeypatch.setattr(busy, "fetch", fetch)
    return Server


def connect(client: TestClient, consent: bool = True, url: str = URL, name: str | None = None):
    body = {"url": url, "consent": consent} | ({"name": name} if name is not None else {})
    return client.post("/api/calendar/sources", json=body)


def disconnect(client: TestClient, index: int = 0):
    """Remove the student's ``index``-th calendar, as the page does."""
    source_id = client.get("/api/calendar").json()["sources"][index]["id"]
    return client.delete(f"/api/calendar/sources/{source_id}")


@pytest.fixture
def anna(client: TestClient, outbox: Outbox) -> TestClient:
    sign_up(client, outbox)
    return client


def busy_rows(db: Session) -> list[m.BusyTime]:
    return list(db.scalars(select(m.BusyTime)))


def sources(db: Session) -> list[m.CalendarSource]:
    return list(db.scalars(select(m.CalendarSource).order_by(m.CalendarSource.id)))


def test_fr31_connecting_needs_explicit_consent(anna, server):
    response = connect(anna, consent=False)
    assert response.status_code == 422
    assert "Agree" in response.json()["detail"]
    assert server.urls == []  # nothing was read


def test_fr31_a_link_that_cannot_be_read_is_not_stored(anna, server, db: Session):
    server.error = "The calendar server answered 404. Is the calendar still published?"
    response = connect(anna)
    assert response.status_code == 422
    assert "404" in response.json()["detail"]
    assert anna.get("/api/calendar").json()["connected"] is False


def test_fr31_fr32_connect_reads_the_busy_times_right_away(anna, server, db: Session):
    soon = quarter_hour(timedelta(days=2))
    server.body = ics_with((soon, soon + timedelta(hours=1)))
    response = connect(anna)
    assert response.status_code == 201
    state = response.json()
    [source] = state["sources"]
    assert state["connected"] is True and source["error"] is None
    assert (source["name"], source["host"]) == (None, "calendar.example.com")
    assert server.urls == ["https://calendar.example.com/published/secret.ics"]  # webcal -> https
    [row] = busy_rows(db)
    assert (row.starts, row.ends) == (soon, soon + timedelta(hours=1))
    assert "secret" not in response.text  # the link is never sent back
    assert "secret" not in anna.get("/api/calendar").text


def test_fr31_disconnecting_deletes_the_link_and_all_busy_times(anna, server, db: Session):
    soon = quarter_hour(timedelta(days=2))
    server.body = ics_with((soon, soon + timedelta(hours=1)))
    connect(anna)
    assert disconnect(anna).status_code == 204
    assert busy_rows(db) == []
    assert sources(db) == []
    assert anna.get("/api/calendar").json()["connected"] is False


def test_fr32_the_tick_job_reads_again_and_keeps_old_times_on_errors(
    anna, server, db: Session, outbox: Outbox
):
    soon = quarter_hour(timedelta(days=2))
    connect(anna)
    now = db.scalar(select(m.CalendarSource)).synced_at
    assert jobs.sync_calendars(db, now + timedelta(minutes=5))["calendars_synced"] == 0
    server.body = ics_with((soon, soon + timedelta(hours=1)))
    assert jobs.sync_calendars(db, now + timedelta(minutes=10))["calendars_synced"] == 1
    assert len(busy_rows(db)) == 1

    server.error = "The calendar could not be loaded. Try again later."
    jobs.sync_calendars(db, now + timedelta(minutes=20))
    assert len(busy_rows(db)) == 1  # the last known busy times stay
    assert anna.get("/api/calendar").json()["sources"][0]["error"] == server.error


def test_fr33_proposals_avoid_busy_times_and_own_slots(anna, server, db: Session):
    day = quarter_hour(timedelta(days=3)).astimezone(busy.ZURICH).date()
    start = lambda h: busy.datetime.combine(day, busy.time(h), busy.ZURICH)  # noqa: E731
    server.body = ics_with((start(15), start(16)))
    connect(anna)
    window = {"weekday": day.weekday(), "earliest": "14:00", "latest": "18:00"}
    state = anna.put(
        "/api/calendar/availability",
        json={"windows": [window], "minutes": 60, "format": "technical"},
    ).json()
    assert state["windows"] == [window | {"earliest": "14:00:00", "latest": "18:00:00"}]
    body = {"start": start(16).isoformat(), "format": "technical", "duration_minutes": 60}
    anna.post("/api/slots", json=body | {"online": True})  # an own slot 16:00-17:00

    found = [p["start"] for p in anna.get("/api/calendar/proposals").json()]
    on_day = [
        p for p in found if busy.datetime.fromisoformat(p).astimezone(busy.ZURICH).date() == day
    ]
    hours = [busy.datetime.fromisoformat(p).astimezone(busy.ZURICH).hour for p in on_day]
    assert hours == [14, 17]  # 15:00 busy, 16:00 own slot


def test_fr33_proposals_need_a_connected_calendar(anna, server):
    assert anna.get("/api/calendar/proposals").status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"windows": [], "minutes": 45, "format": "case_study"},  # case study is 90 or 120 minutes
        {
            "windows": [{"weekday": 7, "earliest": "14:00", "latest": "15:00"}],
            "minutes": 60,
            "format": "technical",
        },
        {
            "windows": [{"weekday": 1, "earliest": "15:00", "latest": "14:00"}],
            "minutes": 60,
            "format": "technical",
        },
        {
            "windows": [{"weekday": 1, "earliest": "14:10", "latest": "15:00"}],
            "minutes": 60,
            "format": "technical",
        },
    ],
)
def test_fr33_invalid_windows_are_refused(anna, body):
    assert anna.put("/api/calendar/availability", json=body).status_code == 422


def test_fr34_a_clashing_free_slot_gets_a_note_but_no_mail(
    anna, server, db: Session, outbox: Outbox
):
    """CS 1, 25.11.2026: a quiet note on Publish slots, no mail."""
    slot_start = quarter_hour(timedelta(days=3))
    body = {"start": slot_start.isoformat(), "format": "technical", "duration_minutes": 60}
    anna.post("/api/slots", json=body | {"online": True})
    connect(anna)
    assert anna.get("/api/slots/mine").json()[0]["calendar_clash"] is False

    server.body = ics_with((slot_start + timedelta(minutes=30), slot_start + timedelta(hours=2)))
    now = db.scalar(select(m.CalendarSource)).synced_at
    outbox.mails.clear()
    jobs.sync_calendars(db, now + timedelta(minutes=10))
    assert anna.get("/api/slots/mine").json()[0]["calendar_clash"] is True
    assert outbox.mails == []


def test_fr38_the_entry_of_an_own_session_is_not_busy(booked, server, db: Session):  # noqa: F811
    """The accepted invitation shows the session in the calendar; it must not block proposals or
    count as a clash."""
    anna, ben, booking_id, start = booked
    server.body = ics_with((start, start + timedelta(minutes=60)))  # exactly the session
    connect(ben)
    day = start.astimezone(busy.ZURICH)
    window = {
        "weekday": day.weekday(),
        "earliest": f"{day.hour:02d}:{day.minute:02d}",
        "latest": f"{(day + timedelta(hours=2)).hour:02d}:{day.minute:02d}",
    }
    ben.put(
        "/api/calendar/availability",
        json={"windows": [window], "minutes": 60, "format": "technical"},
    )
    proposed = [
        busy.datetime.fromisoformat(p["start"]) for p in ben.get("/api/calendar/proposals").json()
    ]
    assert start not in proposed  # the session itself is still taken
    assert start + timedelta(hours=1) in proposed  # but its calendar entry does not block more
    assert busy.busy_of(db, ben_id(db), start - timedelta(days=1), start + timedelta(days=1)) == []


def ben_id(db: Session) -> int:
    return db.scalar(select(m.User.id).where(m.User.email == "ben.beispiel@student.unisg.ch"))


def test_connecting_is_limited_to_10_tries_an_hour(anna, server):
    """Review: each try makes the server fetch a typed link."""
    server.error = "The calendar server answered 404. Is the calendar still published?"
    for _ in range(10):
        assert connect(anna).status_code == 422
    response = connect(anna)
    assert response.status_code == 429
    assert len(server.urls) == 10  # the eleventh was not fetched


def test_one_broken_calendar_does_not_stop_the_others(
    client: TestClient, outbox: Outbox, server, db: Session, monkeypatch
):
    sign_up(client, outbox)
    ben = TestClient(client.app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    connect(client)
    connect(ben)
    real_sync = busy.sync
    first = sources(db)[0]

    def sync(db, source, now):
        if source.id == first.id:
            raise RuntimeError("unexpected")
        return real_sync(db, source, now)

    monkeypatch.setattr(busy, "sync", sync)
    later = first.synced_at + timedelta(minutes=10)
    assert jobs.sync_calendars(db, later)["calendars_synced"] == 1


# --- Review of PR #14 by CS 2 --------------------------------------------------------------------


def test_connecting_counts_the_try_before_fetching(anna, server, monkeypatch):
    """Checked and counted in one step: tries sent at the same time cannot all pass the check."""
    calls = []

    def try_hit(key):
        calls.append(key)
        return False

    monkeypatch.setattr(rate_limit.calendar_connects_by_student, "try_hit", try_hit)
    assert connect(anna).status_code == 429
    assert len(calls) == 1
    assert server.urls == []  # nothing fetched


def test_the_tick_reads_calendars_for_at_most_a_minute(
    client: TestClient, outbox: Outbox, server, db: Session, monkeypatch
):
    """Slow calendars must not hold up the tick: what is left over waits for the next tick. The
    oldest first; a calendar that failed last time comes last."""
    names = ["anna", "ben", "carla"]
    for name in names:
        student = TestClient(client.app)
        sign_up(student, outbox, f"{name}.test@student.unisg.ch", name=f"{name.title()} Test")
        connect(student)
    rows = sources(db)
    first_sync = rows[0].synced_at
    rows[0].error = "The calendar server answered 404. Is the calendar still published?"
    rows[1].synced_at = first_sync - timedelta(minutes=5)  # the oldest
    for row in rows:
        row.seconds = 0.5  # quick lately (a new link counts as slow, see below)
    db.commit()

    clock = [0.0]
    monkeypatch.setattr(jobs, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    order = []
    real_sync = busy.sync

    def sync(db, source, now):  # every calendar takes 40 seconds
        order.append(source.id)
        stored = real_sync(db, source, now)
        clock[0] += 40
        return stored

    monkeypatch.setattr(busy, "sync", sync)
    counts = jobs.sync_calendars(db, first_sync + timedelta(minutes=10))
    assert counts == {"calendars_synced": 2, "calendars_postponed": 1}
    assert order == [rows[1].id, rows[2].id]  # the failed one waits


def test_the_tick_runs_the_fr12_deadlines_before_reading_calendars(client: TestClient, monkeypatch):
    order = []
    monkeypatch.setattr(jobs, "setup_deadlines", lambda *a: order.append("fr12") or {})
    monkeypatch.setattr(jobs, "sync_calendars", lambda *a: order.append("calendars") or {})
    secret = get_settings().tick_secret
    assert client.post("/internal/tick", headers={"X-Tick-Secret": secret}).status_code == 200
    assert order == ["fr12", "calendars"]


def test_a_calendar_that_cannot_be_read_for_24_hours_is_reported(anna, server, db: Session):
    """Idea of CS 2 (review of PR #14): the overview says so after 24 h without a successful read;
    before that a failure only shows on the calendar page."""
    connect(anna)
    source = db.scalar(select(m.CalendarSource))
    assert anna.get("/api/calendar").json()["failing"] is False
    server.error = "The calendar server answered 404. Is the calendar still published?"
    jobs.sync_calendars(db, source.synced_at + timedelta(minutes=10))
    db.refresh(source)
    for hours, failing in ((23, False), (24, True)):
        source.synced_at = datetime.now(UTC) - timedelta(hours=hours)
        db.commit()
        state = anna.get("/api/calendar").json()
        [shown] = state["sources"]
        assert (state["failing"], shown["failing"], shown["error"]) == (
            failing,
            failing,
            server.error,
        )

    server.error = None  # readable again: the note goes away
    jobs.sync_calendars(db, datetime.now(UTC))
    assert anna.get("/api/calendar").json()["failing"] is False


# --- Review of PR #14 by CS 2, third round --------------------------------------------------


@pytest.mark.parametrize("change", ["disconnect", "new link"])
def test_a_tick_does_not_write_back_what_the_student_changed_while_it_read(
    anna, server, db: Session, monkeypatch, change
):
    """Reading takes up to 21 seconds (10 to load, 11 to parse); disconnecting meanwhile brought
    the busy times back. "new link": removed and another one connected (#50: no link is replaced
    in place)."""
    soon = quarter_hour(timedelta(days=2))
    connect(anna)
    later = db.scalar(select(m.CalendarSource)).synced_at + timedelta(minutes=10)
    server.body = ics_with((soon, soon + timedelta(hours=1)))

    def fetch_while_the_student_acts(url, user="page"):
        assert disconnect(anna).status_code == 204
        if change == "new link":
            server.body = ics_with()
            monkeypatch.setattr(busy, "fetch", lambda url, user="page": ics_with())
            assert connect(anna, url="https://calendar.example.com/new.ics").status_code == 201
        return ics_with((soon, soon + timedelta(hours=1)))

    monkeypatch.setattr(busy, "fetch", fetch_while_the_student_acts)
    jobs.sync_calendars(db, later)
    db.expire_all()
    assert busy_rows(db) == []
    state = anna.get("/api/calendar").json()
    assert state["connected"] is (change == "new link")


def test_two_first_requests_at_the_same_moment_give_no_500(anna, db: Session, monkeypatch):
    """A double click on "Create my calendar link": both requests found no settings yet."""
    from app.api import calendar as calendar_api

    student = db.scalar(select(m.User.id))
    db.add(m.CalendarSettings(student_id=student, invitations=True))
    db.commit()
    monkeypatch.setattr(calendar_api.calendar, "settings_of", lambda db, student_id: None)
    response = anna.post("/api/calendar/feed")
    assert response.status_code == 200
    assert response.json()["feed_url"]


# --- Fifth round ----------------------------------------------------------------------------


def test_connect_holds_no_transaction_while_the_link_is_read(anna, server, engine, monkeypatch):
    """Reading takes up to 30 seconds; no transaction and no connection from the pool stays open
    meanwhile (fourth round, now with a test)."""
    from sqlalchemy import event

    open_ = []
    event.listen(engine, "begin", lambda conn: open_.append(1))
    event.listen(engine, "commit", lambda conn: open_.pop())
    event.listen(engine, "rollback", lambda conn: open_ and open_.pop())
    seen = []

    def fetch(url, user="page"):
        seen.append(len(open_))
        return ics_with()

    monkeypatch.setattr(busy, "fetch", fetch)
    assert connect(anna).status_code == 201
    assert seen == [0]


def test_one_student_reads_one_calendar_at_a_time(anna, server, monkeypatch):
    """Tries sent together each held a thread of the API for up to 30 seconds (fifth round). A
    second try while the first is read is refused, and does not count as a try."""
    answers, tries = [], []
    try_hit = rate_limit.calendar_connects_by_student.try_hit

    def counted(key):
        tries.append(key)
        return try_hit(key)

    def fetch(url, user="page"):
        answers.append(connect(anna))  # the same student again, while the first is read
        return ics_with()

    monkeypatch.setattr(rate_limit.calendar_connects_by_student, "try_hit", counted)
    monkeypatch.setattr(busy, "fetch", fetch)
    assert connect(anna).status_code == 201
    [second] = answers
    assert second.status_code == 429 and "still being read" in second.json()["detail"]
    assert len(tries) == 1
    other = "https://calendar.example.com/other.ics"
    monkeypatch.setattr(busy, "fetch", lambda url, user="page": ics_with())
    # free again afterwards; with a name, since it is from the same host (review of #60)
    assert connect(anna, url=other, name="Other").status_code == 201


def test_connect_answers_429_when_the_process_for_the_pages_is_taken(anna, server, db: Session):
    from app.services import ics_parse

    page = ics_parse.SLOTS["page"]
    assert page.acquire(timeout=1)
    try:
        answer = connect(anna)
    finally:
        page.release()
    assert answer.status_code == 429 and "Try again in a minute" in answer.json()["detail"]
    assert sources(db) == []


def test_a_taken_process_postpones_the_tick_without_an_error_on_the_page(
    anna, server, db: Session, monkeypatch
):
    """The tick's process is taken (a second tick): what is left is read later, and the calendar
    shows no error, since it is not the calendar's fault (fifth round)."""
    connect(anna)
    later = db.scalar(select(m.CalendarSource)).synced_at + timedelta(minutes=10)

    def taken(ics, start, end, user="page"):
        assert user == "tick"
        raise busy.Busy("Too many calendars are being read right now.")

    monkeypatch.setattr(busy, "parse_busy", taken)
    counts = jobs.sync_calendars(db, later)
    assert counts == {"calendars_synced": 0, "calendars_postponed": 1}
    db.expire_all()
    assert db.scalar(select(m.CalendarSource.error)) is None


# --- Sixth round ----------------------------------------------------------------------------


def test_a_busy_answer_does_not_cost_a_try(anna, server, monkeypatch):
    """Nothing was read, so the try is given back."""
    tries = rate_limit.calendar_connects_by_student

    def busy_now(url, user="page"):
        raise busy.FetchBusy("Too many calendars are being read right now. Try again in a minute.")

    monkeypatch.setattr(busy, "fetch", busy_now)
    for _ in range(tries.limit + 2):
        assert connect(anna).status_code == 429
    monkeypatch.setattr(busy, "fetch", lambda url, user="page": ics_with())
    assert connect(anna).status_code == 201  # all ten tries still there


def test_two_ticks_at_once_read_the_calendars_once(anna, server, db: Session, monkeypatch):
    connect(anna)
    later = db.scalar(select(m.CalendarSource)).synced_at + timedelta(minutes=10)
    inner = []

    def fetch_while_a_second_tick_runs(url, user="page"):
        inner.append(jobs.sync_calendars(db, later))
        return ics_with()

    monkeypatch.setattr(busy, "fetch", fetch_while_a_second_tick_runs)
    assert jobs.sync_calendars(db, later)["calendars_synced"] == 1
    assert inner == [{"calendars_synced": 0, "calendars_postponed": 0}]


# --- Seventh round --------------------------------------------------------------------------


def test_connects_from_the_pages_do_not_stop_the_tick(anna, server, db: Session):
    """The tick has a fetch of its own: with all three of the pages taken it still reads."""
    connect(anna)
    later = db.scalar(select(m.CalendarSource)).synced_at + timedelta(minutes=10)
    pages = busy.FETCHES["page"]
    for _ in range(3):
        assert pages.acquire(timeout=1)
    try:
        assert jobs.sync_calendars(db, later)["calendars_synced"] == 1
    finally:
        for _ in range(3):
            pages.release()


def test_a_try_that_loaded_the_link_counts_also_when_no_process_is_free(anna, server, monkeypatch):
    """Seventh round: given back after a full fetch, every account could make the server load
    links without end while the process was taken."""
    from app.services import ics_parse

    tries = rate_limit.calendar_connects_by_student
    monkeypatch.setattr(tries, "limit", 3)  # three tries are enough to see it
    monkeypatch.setattr(ics_parse, "HARD_SECONDS", 0)  # each waits 1 s for the process, not 12
    page = ics_parse.SLOTS["page"]
    monkeypatch.setattr(ics_parse, "slot_free", lambda user: True)  # free when looked at
    assert page.acquire(timeout=1)  # taken by the time the link is loaded
    try:
        answers = [connect(anna) for _ in range(tries.limit)]
    finally:
        page.release()
    assert {a.status_code for a in answers} == {429}
    assert len(server.urls) == tries.limit  # each loaded the link
    assert connect(anna).json()["detail"].startswith("Too many tries")


def test_no_link_is_loaded_while_the_process_is_taken(anna, server):
    """The free process is looked at before the fetch: nothing is loaded for nothing, and the
    try does not count."""
    from app.services import ics_parse

    page = ics_parse.SLOTS["page"]
    assert page.acquire(timeout=1)
    try:
        answers = [connect(anna) for _ in range(rate_limit.calendar_connects_by_student.limit + 2)]
    finally:
        page.release()
    assert {a.status_code for a in answers} == {429}
    assert server.urls == []
    assert connect(anna).status_code == 201


# --- Eighth round ---------------------------------------------------------------------------


def test_a_loaded_calendar_waits_for_the_process_instead_of_failing_after_a_second(anna, server):
    """Three fetches, one process: the two that loaded later lost their try after 1 s."""
    import threading

    from app.services import ics_parse

    page = ics_parse.SLOTS["page"]
    assert page.acquire(timeout=1)
    threading.Timer(2, page.release).start()  # the other read ends after 2 s
    from unittest import mock

    with mock.patch.object(ics_parse, "slot_free", lambda user: True):
        assert connect(anna).status_code == 201


def test_the_tick_takes_calendars_that_were_slow_last(
    booked,  # noqa: F811
    server,
    db: Session,
    monkeypatch,
):
    """A calendar that took long lately comes after the quick ones (eighth round). #32: the time
    is in the database (a restart does not make it quick), slow is from 2.5 s (4.9 s went first),
    and the worst time fades per read, so quick and slow in turn stays slow."""
    anna, ben, *_ = booked
    for client in (anna, ben):
        assert connect(client).status_code == 201
    rows = sources(db)
    later = max(r.synced_at for r in rows) + timedelta(minutes=10)
    first, second = (r.id for r in rows)
    rows[0].seconds = 4.9
    rows[1].seconds = 1.0
    db.commit()
    order: list[int] = []
    monkeypatch.setattr(busy, "sync", lambda db, source, now: order.append(source.id))
    jobs.sync_calendars(db, later)
    assert order == [second, first]
    db.expire_all()
    # read quickly now (the stand-in above): 4.9 x 0.8, still slow next time (review of PR #35)
    assert db.get(m.CalendarSource, first).seconds == 3.92
    assert db.get(m.CalendarSource, second).seconds < jobs.SLOW


@pytest.mark.parametrize("link", ["new link", "same link again"])
def test_35_a_link_connected_during_the_read_keeps_its_start(
    booked,  # noqa: F811
    server,
    db: Session,
    monkeypatch,
    link,
):
    """Third review of PR #35 by CS 2: the tick wrote the time of its read without looking at the
    link, so a new link connected meanwhile got the time of the old one instead of None (a new
    link counts as slow until the tick read it). The same link connected again too (review of
    PR #41 by CS 2). #50: removed and connected again, a link is a new row."""
    anna, *_ = booked
    assert connect(anna).status_code == 201
    later = db.scalar(select(m.CalendarSource)).synced_at + timedelta(minutes=10)
    url = "https://calendar.example.com/new.ics" if link == "new link" else URL

    def read_while_a_link_is_connected(db, source, now):
        assert disconnect(anna).status_code == 204
        assert connect(anna, url=url).status_code == 201

    monkeypatch.setattr(busy, "sync", read_while_a_link_is_connected)
    jobs.sync_calendars(db, later)
    db.expire_all()
    [source] = sources(db)
    assert source.seconds is None


def test_32_slow_and_quick_in_turn_stays_slow():
    """Simulated with 50 honest calendars, slow and quick in turn kept 6 calendars in front for
    30 minutes. Review of PR #35 by CS 2: halved, 4 quick reads and a slow one were in front every
    5th time. Fading by 0.8, one slow read of 21 s counts for 9 quick reads after it."""
    worst = None
    for seconds in (21.0, *[0.1] * 9):
        worst = max(seconds, (worst or 0.0) * jobs.SLOW_FADES)
        assert worst > jobs.SLOW
    assert worst * jobs.SLOW_FADES < jobs.SLOW  # the 10th quick read is in front again


def test_35_a_new_link_counts_as_slow_until_the_tick_read_it(anna, server, db: Session):
    """Review of PR #35 by CS 2: a calendar never read by the tick (None) counted as quick, so every
    new account had one read of 21 s in front. Connecting does not count: whoever connects knows
    when the read comes. A new link starts over."""
    connect(anna)
    [source] = sources(db)
    assert source.seconds is None and jobs._slow(source)
    source.seconds = 0.4
    db.commit()
    assert disconnect(anna).status_code == 204
    connect(anna)  # the same link again: a new row
    [source] = sources(db)
    assert source.seconds is None


def test_35_the_slow_calendars_share_20_seconds_of_a_tick(
    client: TestClient, outbox: Outbox, server, db: Session, monkeypatch
):
    """Review of PR #35 by CS 2: 10 to 15 accounts with slow calendars delayed the others by 50
    to 60 min (FR-32: 15). Now the slow ones share SLOW_BUDGET; the quick ones that failed last
    time, which come after them, still get their turn."""
    names = ["anna", "ben", "carla", "dora"]
    for name in names:
        student = TestClient(client.app)
        sign_up(student, outbox, f"{name}.test@student.unisg.ch", name=f"{name.title()} Test")
        connect(student)
    rows = sources(db)
    later = max(r.synced_at for r in rows) + timedelta(minutes=10)
    for row, seconds in zip(rows, (9.0, 9.0, 9.0, 0.5), strict=True):
        row.seconds = seconds
    rows[3].error = "The calendar server answered 404. Is the calendar still published?"
    db.commit()
    ids = [r.id for r in rows]

    clock = [0.0]
    monkeypatch.setattr(jobs, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    order = []

    def sync(db, source, now):  # each slow one takes 11 seconds
        order.append(source.id)
        clock[0] += 11 if jobs._slow(source) else 1
        return True  # stored, as busy.sync answers

    monkeypatch.setattr(busy, "sync", sync)
    counts = jobs.sync_calendars(db, later)
    assert order == [ids[0], ids[1], ids[3]]  # 22 s on slow ones, then the quick failed one
    assert counts == {"calendars_synced": 3, "calendars_postponed": 1}


def test_32_connecting_has_the_deadline_of_the_tick_and_waits_for_the_other_fetches(
    client: TestClient, outbox: Outbox, server, monkeypatch
):
    """#32: a calendar that loads in 10 to 20 s could be connected (20 s) but failed in every tick
    (10 s); now 10 s for both. And three fetches done at once share one process: the third waited
    12 s and lost its try; now it waits as long as the two before it can take."""
    assert busy.FETCH_SECONDS == 10
    waits: list[float] = []
    real = busy.parse_busy

    def parse(ics, start, end, user="page", wait=None):
        waits.append(wait)
        return real(ics, start, end, user, wait)

    monkeypatch.setattr(busy, "parse_busy", parse)
    sign_up(client, outbox)
    assert connect(client).status_code == 201
    assert waits == [(busy.PAGE_FETCHES - 1) * (ics_parse.HARD_SECONDS + 1)] == [24]


# --- Fourth review of PR #35 by CS 2 ---------------------------------------------------------


def test_35_a_failure_noting_the_time_does_not_stop_the_other_calendars(
    client: TestClient, outbox: Outbox, server, db: Session, monkeypatch
):
    """_note_seconds ran in the except of _sync_due without a guard of its own: after an error of
    the database there, the other calendars of the tick were not read."""
    from sqlalchemy.exc import OperationalError

    for name in ("anna", "ben"):
        student = TestClient(client.app)
        sign_up(student, outbox, f"{name}.test@student.unisg.ch", name=f"{name.title()} Test")
        connect(student)
    later = db.scalar(select(m.CalendarSource.synced_at)) + timedelta(minutes=10)
    failed = []
    real = jobs.update

    def broken_once(*args):
        if not failed:
            failed.append(True)
            raise OperationalError("UPDATE calendar_sources", {}, Exception("connection lost"))
        return real(*args)

    def unreadable_first(db, source, now):
        if not failed:
            raise ValueError("not a calendar")
        return True

    monkeypatch.setattr(jobs, "update", broken_once)
    monkeypatch.setattr(busy, "sync", unreadable_first)
    assert jobs.sync_calendars(db, later) == {"calendars_synced": 1, "calendars_postponed": 0}


def test_35_the_tick_runs_on_when_the_suspensions_cannot_be_read(client: TestClient, monkeypatch):
    """rules.suspensions ran outside _guarded: one error stopped every job after it, the calendars
    too. Now the jobs that need it fail on their own, and the others run."""
    from app.services import rules

    def broken(db, now):
        raise RuntimeError("database gone")

    monkeypatch.setattr(rules, "suspensions", broken)
    secret = get_settings().tick_secret
    response = client.post("/internal/tick", headers={"X-Tick-Secret": secret})
    assert response.status_code == 200
    counts = response.json()
    for job in ("suspension_cancellations", "suspension_lifted", "session_reminders"):
        assert counts[f"{job}_failed"] == 1
    assert "setup_reminders" in counts and "calendars_synced" in counts


# --- Review of PR #41 by CS 2 ----------------------------------------------------------------


@pytest.mark.parametrize("read", ["busy times", "error"])
def test_connecting_the_same_link_again_while_the_tick_reads_it_wins(
    anna, server, db: Session, monkeypatch, read
):
    """The tick compared only the link. Disconnecting and connecting the same link again while it
    read let it write its older result over what the connect had just read, or its error right
    after the student connected. #50: connected again, the link is a new row (busy.sync)."""
    soon = quarter_hour(timedelta(days=2))
    connect(anna)
    later = db.scalar(select(m.CalendarSource)).synced_at + timedelta(minutes=10)

    def fetch_while_the_student_connects_again(url, user="page"):
        monkeypatch.setattr(busy, "fetch", lambda url, user="page": ics_with())  # read now
        assert disconnect(anna).status_code == 204
        assert connect(anna).status_code == 201
        if read == "error":
            raise busy.SourceError("The calendar server answered 404. Is it still published?")
        return ics_with((soon, soon + timedelta(hours=1)))  # what the link said before

    monkeypatch.setattr(busy, "fetch", fetch_while_the_student_connects_again)
    jobs.sync_calendars(db, later)
    db.expire_all()
    assert busy_rows(db) == []  # what the connect read
    state = anna.get("/api/calendar").json()
    assert state["connected"] is True
    assert state["sources"][0]["error"] is None


@pytest.mark.parametrize("change", ["removed", "replaced"])
def test_a_link_removed_after_the_tick_began_is_not_read(
    client: TestClient, outbox: Outbox, server, db: Session, monkeypatch, change
):
    """The tick loads the due calendars at its start. Ben disconnects while it reads Anna's: his
    link was still read once (and the result thrown away). It checks the link before reading.
    #50: also when he connects another calendar instead, which SQLite gives the id of the removed
    one; only the same id and the same connected_at are the same calendar (counter-check)."""
    sign_up(client, outbox)
    ben = TestClient(client.app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    connect(client)
    connect(ben, url=WORK)
    rows = sources(db)
    anna_row = next(r for r in rows if r.student_id != ben_id(db))
    anna_row.synced_at -= timedelta(minutes=1)  # Anna's is read first
    db.commit()
    later = max(r.synced_at for r in rows) + timedelta(minutes=10)
    anna_url = anna_row.url
    read: list[tuple[str, str]] = []

    def fetch(url, user="page"):
        read.append((user, url))
        if len(read) == 1:  # while the tick reads Anna's calendar
            assert disconnect(ben).status_code == 204
            if change == "replaced":
                assert connect(ben, url=CLUB).status_code == 201
        return ics_with()

    monkeypatch.setattr(busy, "fetch", fetch)
    counts = jobs.sync_calendars(db, later)
    assert [url for user, url in read if user == "tick"] == [anna_url]  # Anna's only
    assert counts["calendars_synced"] == 1  # Ben's is not counted as read (review of #60)
    db.expire_all()
    expected = [anna_row.student_id] + ([ben_id(db)] if change == "replaced" else [])
    assert [r.student_id for r in sources(db)] == expected
    assert db.get(m.CalendarSource, anna_row.id).synced_at == later


# --- #50 (weekly of 2.12.2026): up to three calendars ------------------------------------------

UNI = "https://outlook.office365.com/owa/calendar/uni/reachcalendar.ics"
WORK = "https://calendar.google.com/calendar/ical/work/basic.ics"
CLUB = "webcal://p01-caldav.icloud.com/published/2/club"


def test_50_three_calendars_each_removed_on_its_own_and_no_fourth(anna, server, db: Session):
    """Each with a name or, without one, the host of its link; a fourth is refused before its
    link is read; removing one deletes its busy times only, and then there is room again."""
    soon = quarter_hour(timedelta(days=2))
    server.bodies = {
        UNI: ics_with((soon, soon + timedelta(hours=1))),
        WORK: ics_with((soon + timedelta(hours=3), soon + timedelta(hours=4))),
    }
    assert connect(anna, url=UNI, name="  Uni ").status_code == 201
    assert connect(anna, url=WORK, name="Work").status_code == 201
    state = connect(anna, url=CLUB, name="").json()
    shown = [(s["name"], s["host"]) for s in state["sources"]]
    assert shown == [
        ("Uni", "outlook.office365.com"),
        ("Work", "calendar.google.com"),
        (None, "p01-caldav.icloud.com"),
    ]
    assert state["max_sources"] == 3

    fourth = connect(anna, url="https://calendar.example.com/fourth.ics")
    assert fourth.status_code == 409
    assert fourth.json()["detail"] == "You can connect up to 3 calendars. Remove one first."
    assert len(server.urls) == 3  # the fourth link was not read

    assert disconnect(anna, 1).status_code == 204  # Work
    assert [(b.starts, b.ends) for b in busy_rows(db)] == [(soon, soon + timedelta(hours=1))]
    names = [s["name"] for s in anna.get("/api/calendar").json()["sources"]]
    assert names == ["Uni", None]
    assert connect(anna, url="https://calendar.example.com/fourth.ics").status_code == 201


def test_50_the_same_link_twice_is_refused(anna, server):
    """Also written as webcal:// (Apple, Outlook): the same calendar, read once."""
    assert connect(anna, url="https://calendar.example.com/published/secret.ics").status_code == 201
    again = connect(anna)  # URL is the webcal:// form of the same link
    assert again.status_code == 409
    assert again.json()["detail"] == "This calendar is already connected."
    assert len(server.urls) == 1


def test_50_a_calendar_connected_meanwhile_counts_for_the_limit(
    anna, server, db: Session, monkeypatch
):
    """Counted again under the lock after the link was read: a calendar connected meanwhile (a
    second replica) does not make a fourth."""
    for url in (UNI, WORK):
        assert connect(anna, url=url).status_code == 201
    student_id = sources(db)[0].student_id

    def fetch_while_another_is_connected(url, user="page"):
        db.add(m.CalendarSource(student_id=student_id, url=CLUB, connected_at=datetime.now(UTC)))
        db.commit()
        return ics_with()

    monkeypatch.setattr(busy, "fetch", fetch_while_another_is_connected)
    answer = connect(anna, url="https://calendar.example.com/fourth.ics")
    assert answer.status_code == 409
    assert len(sources(db)) == 3


@pytest.mark.parametrize(
    "name",
    [
        "Uni\nWork",
        "Uni\x00",
        "Uni\u2028Work",  # line separator
        "Uni\u202ekroW",  # right-to-left override: shows as "UniWork" backwards
        "Uni\u200bWork",  # zero width space
        "x" * 41,
        " " * 10 + "x" * 41,
        # re-review of #60 by CS 2: names that show nothing
        "\u3164",  # Hangul filler
        "Uni\u3164",
        "\u2800",  # Braille blank
        "\u200d",  # a joiner alone
        "\u200d \u200c",
        "\ufe0f",  # a variation selector alone
    ],
)
def test_50_a_name_is_one_short_line(anna, server, name):
    assert connect(anna, name=name).status_code == 422
    assert server.urls == []


@pytest.mark.parametrize(
    ("name", "stored"),
    [
        ("Uni\u00a0Work", "Uni Work"),  # protected space, Option+Space on the Mac
        ("  Uni   Work ", "Uni Work"),
        ("Code \U0001f469\u200d\U0001f4bb", "Code \U0001f469\u200d\U0001f4bb"),  # with a joiner
        (" " * 10 + "x" * 40 + " " * 10, "x" * 40),  # 40 counted after the spaces
        ("Uni\tWork", "Uni Work"),  # a pasted tab is a space (re-review of #60)
        ("\u2764\ufe0f Club", "\u2764\ufe0f Club"),  # a red heart, with its selector
    ],
)
def test_60_a_name_with_a_protected_space_an_emoji_or_spaces_around(
    anna, server, db: Session, name, stored
):
    """Review of #60 by CS 2: isprintable() refused the protected space and emoji with a joiner
    (422 "cannot contain line breaks or control characters"), and the 40 characters were counted
    before the spaces around were taken away."""
    assert connect(anna, name=name).status_code == 201
    assert sources(db)[0].name == stored


def test_50_only_ones_own_calendar_can_be_removed(
    anna, server, client: TestClient, outbox: Outbox, db: Session
):
    connect(anna)
    [source] = sources(db)
    ben = TestClient(client.app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    assert ben.delete(f"/api/calendar/sources/{source.id}").status_code == 404
    assert len(sources(db)) == 1


def test_50_busy_in_any_calendar_is_busy(anna, server, db: Session):
    """The busy times of two calendars together: FR-34 notes a slot that clashes with the second,
    and the proposals avoid both (FR-33)."""
    day = quarter_hour(timedelta(days=3)).astimezone(busy.ZURICH).date()
    start = lambda h: busy.datetime.combine(day, busy.time(h), busy.ZURICH)  # noqa: E731
    server.bodies = {UNI: ics_with((start(14), start(15))), WORK: ics_with((start(16), start(17)))}
    body = {"start": start(16).isoformat(), "format": "technical", "duration_minutes": 60}
    assert anna.post("/api/slots", json=body | {"online": True}).status_code == 201
    connect(anna, url=UNI)
    assert anna.get("/api/slots/mine").json()[0]["calendar_clash"] is False
    connect(anna, url=WORK)
    assert anna.get("/api/slots/mine").json()[0]["calendar_clash"] is True

    window = {"weekday": day.weekday(), "earliest": "14:00", "latest": "19:00"}
    anna.put(
        "/api/calendar/availability",
        json={"windows": [window], "minutes": 60, "format": "technical"},
    )
    found = [
        busy.datetime.fromisoformat(p["start"]) for p in anna.get("/api/calendar/proposals").json()
    ]
    hours = [
        p.astimezone(busy.ZURICH).hour for p in found if p.astimezone(busy.ZURICH).date() == day
    ]
    assert hours == [15, 17, 18]  # 14:00 Uni, 16:00 Work (and the own slot)


def test_50_a_broken_link_keeps_the_busy_times_of_the_others(anna, server, db: Session):
    """The tick reads each calendar on its own: the error stays with the broken one, which keeps
    its last busy times, and the other one is read as usual."""
    soon = quarter_hour(timedelta(days=2))
    server.bodies = {UNI: ics_with((soon, soon + timedelta(hours=1))), WORK: ics_with()}
    connect(anna, url=UNI)
    connect(anna, url=WORK)
    later = max(s.synced_at for s in sources(db)) + timedelta(minutes=10)
    server.errors = {UNI: "The calendar server answered 404. Is the calendar still published?"}
    server.bodies[WORK] = ics_with((soon + timedelta(hours=2), soon + timedelta(hours=3)))
    assert jobs.sync_calendars(db, later)["calendars_synced"] == 2
    db.expire_all()
    assert sorted((b.starts, b.ends) for b in busy_rows(db)) == [
        (soon, soon + timedelta(hours=1)),
        (soon + timedelta(hours=2), soon + timedelta(hours=3)),
    ]
    uni, work = anna.get("/api/calendar").json()["sources"]
    assert (uni["error"], work["error"]) == (server.errors[UNI], None)
    assert work["synced_at"] is not None and uni["synced_at"] != work["synced_at"]


# --- review of #60 by CS 2 ---------------------------------------------------------------------

SECRET = "https://calendar.example.com/published/secret.ics"


@pytest.mark.parametrize(
    "again",
    [
        "HTTPS://Calendar.Example.com:443/published/secret.ics",
        "https://calendar.example.com:443/published/secret.ics",
        "webcal://CALENDAR.example.com/published/secret.ics",
        # re-review of #60 by CS 2
        "https://calendar.example.com./published/secret.ics",
        "https://calendar.example.com/published/secret.ics#today",
    ],
)
def test_60_the_same_link_in_other_case_or_with_port_443_is_refused(
    anna, server, db: Session, again
):
    """Scheme and host in another case, or the port 443 written out, is the same calendar: it
    took two of the three places and was read twice in every tick. Refused before it is read."""
    assert connect(anna, url=SECRET).status_code == 201
    answer = connect(anna, url=again, name="Again")
    assert answer.status_code == 409
    assert answer.json()["detail"] == "This calendar is already connected."
    assert len(server.urls) == 1
    assert [s.url for s in sources(db)] == [SECRET]


def test_60_a_link_is_stored_in_lower_case_but_its_path_stays(anna, server, db: Session):
    """Only scheme and host: the secret in the path can differ in case only, so the same path in
    another case is another calendar."""
    shouting = "HTTPS://Calendar.Example.com:443/published/SECRET.ics"
    assert connect(anna, url=shouting).status_code == 201
    assert connect(anna, url=SECRET, name="Other").status_code == 201
    stored = [s.url for s in sources(db)]
    assert stored == ["https://calendar.example.com/published/SECRET.ics", SECRET]
    assert server.urls == stored  # read as stored


def test_60_a_link_stored_before_in_other_case_counts_as_the_same(anna, server, db: Session):
    """A link stored before this review kept the case it was typed in; it is compared in the new
    form, so it is not connected a second time."""
    assert connect(anna, url=SECRET).status_code == 201
    [source] = sources(db)
    source.url = "HTTPS://Calendar.Example.com:443/published/secret.ics"
    db.commit()
    assert connect(anna, url=SECRET, name="Again").status_code == 409


@pytest.mark.parametrize("meanwhile", ["same link", "same name"])
def test_60_the_same_link_or_name_connected_during_the_read_is_refused(
    anna, server, db: Session, monkeypatch, meanwhile
):
    """Only the check under the lock catches the same link (or name) connected while the first
    try reads it, e.g. on a second replica; before, only the number was tested."""
    assert connect(anna, url=UNI).status_code == 201
    student_id = sources(db)[0].student_id
    url = WORK if meanwhile == "same link" else CLUB

    def fetch_while_it_is_connected(link, user="page"):
        now = datetime.now(UTC)
        db.add(m.CalendarSource(student_id=student_id, url=url, name="Work", connected_at=now))
        db.commit()
        return ics_with()

    monkeypatch.setattr(busy, "fetch", fetch_while_it_is_connected)
    answer = connect(anna, url=WORK, name="Work" if meanwhile == "same name" else None)
    assert answer.status_code == 409
    expected = {
        "same link": "This calendar is already connected.",
        "same name": "You already have a calendar called Work. Choose another name.",
    }
    assert answer.json()["detail"] == expected[meanwhile]
    assert len(sources(db)) == 2


def test_60_two_calendars_cannot_show_with_the_same_name(anna, server):
    """The HSG Outlook and a private one, both without a name, both showed as
    outlook.office365.com. A second calendar from the same host needs a name, and two names
    cannot be the same, in any case. Refused before the link is read."""
    private = "https://outlook.office365.com/owa/calendar/private/reachcalendar.ics"
    assert connect(anna, url=UNI).status_code == 201
    answer = connect(anna, url=private)
    assert answer.status_code == 409
    assert answer.json()["detail"] == (
        "You already have a calendar from outlook.office365.com. Give this one a name, "
        "for example Uni or Work."
    )
    assert connect(anna, url=private, name="Private").status_code == 201
    same = connect(anna, url=WORK, name="private")
    assert same.status_code == 409
    assert (
        same.json()["detail"] == "You already have a calendar called private. Choose another name."
    )
    assert len(server.urls) == 2  # the refused links were not read


def test_60_a_calendar_can_be_renamed(
    anna, server, client: TestClient, outbox: Outbox, db: Session
):
    """A new name, or none (the host again), without removing the calendar and connecting it
    again: the link is not read, the busy times stay. The names stay distinct; only one's own."""
    soon = quarter_hour(timedelta(days=2))
    server.body = ics_with((soon, soon + timedelta(hours=1)))
    connect(anna, url=UNI)
    connect(anna, url=WORK, name="Work")
    uni, work = (s.id for s in sources(db))

    def rename(source_id: int, name, who: TestClient = anna):
        return who.patch(f"/api/calendar/sources/{source_id}", json={"name": name})

    state = rename(uni, "  HSG ").json()
    assert [(s["name"], s["host"]) for s in state["sources"]] == [
        ("HSG", "outlook.office365.com"),
        ("Work", "calendar.google.com"),
    ]
    taken = rename(uni, "work")
    assert taken.status_code == 409
    assert taken.json()["detail"] == "You already have a calendar called work. Choose another name."
    assert rename(uni, "HSG").status_code == 200  # its own name again
    assert rename(work, None).json()["sources"][1]["name"] is None  # shows the host again
    assert rename(work, "x" * 41).status_code == 422
    ben = TestClient(client.app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    assert rename(uni, "Mine", who=ben).status_code == 404
    assert len(server.urls) == 2  # not read again
    assert len(busy_rows(db)) == 2  # one busy time of each, kept
    assert [s.name for s in sources(db)] == ["HSG", None]


def test_60_names_that_differ_only_in_what_shows_nothing_are_the_same(anna, server):
    """Re-review of #60 by CS 2: "Uni" and "Uni" with a joiner at the end were two names that
    look the same."""
    assert connect(anna, url=UNI, name="Uni").status_code == 201
    answer = connect(anna, url=WORK, name="uni\u200d")
    assert answer.status_code == 409
    assert answer.json()["detail"].startswith("You already have a calendar called uni")
    assert len(server.urls) == 1


def test_60_a_rename_must_give_the_name(anna, server, db: Session):
    """Re-review of #60 by CS 2: a PATCH with {} cleared the name, since it was None by default.
    null or "" still clears it on purpose."""
    connect(anna, url=UNI, name="Uni")
    [uni] = (s.id for s in sources(db))
    path = f"/api/calendar/sources/{uni}"
    assert anna.patch(path, json={}).status_code == 422
    db.expire_all()
    assert sources(db)[0].name == "Uni"
    assert anna.patch(path, json={"name": ""}).json()["sources"][0]["name"] is None


def test_60_the_tick_reads_the_first_calendar_of_everyone_before_anyones_second(
    client: TestClient, outbox: Outbox, server, db: Session, monkeypatch
):
    """With three calendars an account took three times its share of the minute: about 8 accounts
    whose calendars answer just under SLOW filled it. Now everyone's first calendar comes first:
    Ben's one calendar is read second, although Anna's three were read longer ago."""
    sign_up(client, outbox)
    for url in (UNI, WORK, CLUB):
        assert connect(client, url=url).status_code == 201
    ben = TestClient(client.app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    assert connect(ben, url=SECRET).status_code == 201
    rows = sources(db)
    for row in rows:
        row.seconds = jobs.SLOW - 0.1  # quick, just
    for row in rows[:3]:
        row.synced_at -= timedelta(minutes=1)  # Anna's were read longer ago
    db.commit()
    later = max(r.synced_at for r in rows) + timedelta(minutes=10)
    clock = [0.0]
    monkeypatch.setattr(jobs, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    order = []
    real_sync = busy.sync

    def sync(db, source, now):  # every calendar takes 25 seconds: three start within the minute
        order.append(source.id)
        stored = real_sync(db, source, now)
        clock[0] += 25
        return stored

    monkeypatch.setattr(busy, "sync", sync)
    counts = jobs.sync_calendars(db, later)
    assert order == [rows[0].id, rows[3].id, rows[1].id]
    assert counts == {"calendars_synced": 3, "calendars_postponed": 1}


def test_the_week_shows_the_busy_times_merged_and_the_own_sessions(booked, server):  # noqa: F811
    """Feedback of Lukas (8.12.2026): the calendar page shows what Sankt Ready read, the seven
    days from today, so a wrong link shows. Two calendars with the same lecture give one block;
    the entry of an own session is no busy time (FR-38), the session comes on its own."""
    anna, ben, booking_id, start = booked
    noon = (datetime.now(UTC) + timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    lecture = (noon, noon + timedelta(hours=2))
    server.bodies = {
        UNI: ics_with(lecture, (start, start + timedelta(minutes=60))),
        WORK: ics_with((noon + timedelta(hours=1), noon + timedelta(hours=3))),
    }
    assert (
        connect(ben, url=UNI, name="Uni").status_code
        == connect(ben, url=WORK, name="Work").status_code
        == 201
    )

    got = ben.get("/api/calendar/week").json()
    start_of, end_of = (datetime.fromisoformat(got[k]) for k in ("start", "end"))
    today = datetime.now(UTC).astimezone(busy.ZURICH).date()
    assert start_of.astimezone(busy.ZURICH).date() == today and end_of - start_of <= timedelta(
        days=7, hours=1
    )
    as_times = [
        (datetime.fromisoformat(i["start"]), datetime.fromisoformat(i["end"])) for i in got["busy"]
    ]
    assert as_times == [(noon, noon + timedelta(hours=3))]
    sessions = [datetime.fromisoformat(i["start"]) for i in got["sessions"]]
    assert sessions == ([start] if start < end_of else [])

    # only one's own: Anna has no calendar, and sees her session but not Ben's busy times
    mine = anna.get("/api/calendar/week").json()
    assert mine["busy"] == [] and len(mine["sessions"]) == len(got["sessions"])
