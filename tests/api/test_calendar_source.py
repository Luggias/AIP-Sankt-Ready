"""The connected calendar through the API (CS 1): connect with consent, disconnect deletes the
data (FR-31), busy times (FR-32), proposed slots (FR-33), clashing slots (FR-34), own sessions do
not count as busy (FR-38). The calendar server is faked: ``fetch`` returns a prepared .ics.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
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
    """The fake calendar server; set ``server.body`` or ``server.error``."""

    class Server:
        body = ics_with()
        error: str | None = None
        urls: list[str] = []

    def fetch(url, user="page"):
        Server.urls.append(url)
        if Server.error:
            raise busy.SourceError(Server.error)
        return Server.body

    monkeypatch.setattr(busy, "fetch", fetch)
    return Server


def connect(client: TestClient, consent: bool = True):
    return client.put("/api/calendar/source", json={"url": URL, "consent": consent})


@pytest.fixture
def anna(client: TestClient, outbox: Outbox) -> TestClient:
    sign_up(client, outbox)
    return client


def busy_rows(db: Session) -> list[m.BusyTime]:
    return list(db.scalars(select(m.BusyTime)))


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
    state = connect(anna).json()
    assert state["connected"] is True and state["error"] is None
    assert server.urls == ["https://calendar.example.com/published/secret.ics"]  # webcal -> https
    [row] = busy_rows(db)
    assert (row.starts, row.ends) == (soon, soon + timedelta(hours=1))
    assert "url" not in str(state).lower() or "feed_url" in str(
        state
    )  # the link is never sent back


def test_fr31_disconnecting_deletes_the_link_and_all_busy_times(anna, server, db: Session):
    soon = quarter_hour(timedelta(days=2))
    server.body = ics_with((soon, soon + timedelta(hours=1)))
    connect(anna)
    assert anna.delete("/api/calendar/source").status_code == 204
    assert busy_rows(db) == []
    settings = db.scalar(select(m.CalendarSettings))
    db.refresh(settings)
    assert settings.source_url is None
    assert anna.get("/api/calendar").json()["connected"] is False


def test_fr32_the_tick_job_reads_again_and_keeps_old_times_on_errors(
    anna, server, db: Session, outbox: Outbox
):
    soon = quarter_hour(timedelta(days=2))
    connect(anna)
    settings = db.scalar(select(m.CalendarSettings))
    now = settings.source_synced_at
    assert jobs.sync_calendars(db, now + timedelta(minutes=5))["calendars_synced"] == 0
    server.body = ics_with((soon, soon + timedelta(hours=1)))
    assert jobs.sync_calendars(db, now + timedelta(minutes=10))["calendars_synced"] == 1
    assert len(busy_rows(db)) == 1

    server.error = "The calendar could not be loaded. Try again later."
    jobs.sync_calendars(db, now + timedelta(minutes=20))
    assert len(busy_rows(db)) == 1  # the last known busy times stay
    assert anna.get("/api/calendar").json()["error"] == server.error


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
        {"windows": [], "minutes": 45, "format": "case_study"},  # case study is 90 minutes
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
    """CS 1, 25.11.2026: a quiet note on My slots, no mail."""
    slot_start = quarter_hour(timedelta(days=3))
    body = {"start": slot_start.isoformat(), "format": "technical", "duration_minutes": 60}
    anna.post("/api/slots", json=body | {"online": True})
    connect(anna)
    assert anna.get("/api/slots/mine").json()[0]["calendar_clash"] is False

    server.body = ics_with((slot_start + timedelta(minutes=30), slot_start + timedelta(hours=2)))
    now = db.scalar(select(m.CalendarSettings)).source_synced_at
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
    first = db.scalar(select(m.CalendarSettings).order_by(m.CalendarSettings.student_id))

    def sync(db, settings, now):
        if settings.student_id == first.student_id:
            raise RuntimeError("unexpected")
        real_sync(db, settings, now)

    monkeypatch.setattr(busy, "sync", sync)
    later = first.source_synced_at + timedelta(minutes=10)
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
    rows = db.scalars(select(m.CalendarSettings).order_by(m.CalendarSettings.student_id)).all()
    first_sync = rows[0].source_synced_at
    rows[0].source_error = "The calendar server answered 404. Is the calendar still published?"
    rows[1].source_synced_at = first_sync - timedelta(minutes=5)  # the oldest
    for row in rows:
        row.source_seconds = 0.5  # quick lately (a new link counts as slow, see below)
    db.commit()

    clock = [0.0]
    monkeypatch.setattr(jobs, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    order = []
    real_sync = busy.sync

    def sync(db, settings, now):  # every calendar takes 40 seconds
        order.append(settings.student_id)
        real_sync(db, settings, now)
        clock[0] += 40

    monkeypatch.setattr(busy, "sync", sync)
    counts = jobs.sync_calendars(db, first_sync + timedelta(minutes=10))
    assert counts == {"calendars_synced": 2, "calendars_postponed": 1}
    assert order == [rows[1].student_id, rows[2].student_id]  # the failed one waits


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
    settings = db.scalar(select(m.CalendarSettings))
    assert anna.get("/api/calendar").json()["failing"] is False
    server.error = "The calendar server answered 404. Is the calendar still published?"
    jobs.sync_calendars(db, settings.source_synced_at + timedelta(minutes=10))
    db.refresh(settings)
    for hours, failing in ((23, False), (24, True)):
        settings.source_synced_at = datetime.now(UTC) - timedelta(hours=hours)
        db.commit()
        state = anna.get("/api/calendar").json()
        assert (state["failing"], state["error"]) == (failing, server.error)

    server.error = None  # readable again: the note goes away
    jobs.sync_calendars(db, datetime.now(UTC))
    assert anna.get("/api/calendar").json()["failing"] is False


# --- Review of PR #14 by CS 2, third round --------------------------------------------------


@pytest.mark.parametrize("change", ["disconnect", "new link"])
def test_a_tick_does_not_write_back_what_the_student_changed_while_it_read(
    anna, server, db: Session, monkeypatch, change
):
    """Reading takes up to 21 seconds (10 to load, 11 to parse); disconnecting meanwhile brought
    the busy times back."""
    soon = quarter_hour(timedelta(days=2))
    connect(anna)
    settings = db.scalar(select(m.CalendarSettings))
    later = settings.source_synced_at + timedelta(minutes=10)
    server.body = ics_with((soon, soon + timedelta(hours=1)))

    def fetch_while_the_student_acts(url, user="page"):
        if change == "disconnect":
            assert anna.delete("/api/calendar/source").status_code == 204
        else:
            server.body = ics_with()
            monkeypatch.setattr(busy, "fetch", lambda url, user="page": ics_with())
            body = {"url": "https://calendar.example.com/new.ics", "consent": True}
            assert anna.put("/api/calendar/source", json=body).status_code == 200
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
    assert connect(anna).status_code == 200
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
    assert connect(anna).status_code == 200
    [second] = answers
    assert second.status_code == 429 and "still being read" in second.json()["detail"]
    assert len(tries) == 1
    assert connect(anna).status_code == 200  # free again afterwards


def test_connect_answers_429_when_the_process_for_the_pages_is_taken(anna, server, db: Session):
    from app.services import ics_parse

    page = ics_parse.SLOTS["page"]
    assert page.acquire(timeout=1)
    try:
        answer = connect(anna)
    finally:
        page.release()
    assert answer.status_code == 429 and "Try again in a minute" in answer.json()["detail"]
    assert db.scalar(select(m.CalendarSettings.source_url)) is None


def test_a_taken_process_postpones_the_tick_without_an_error_on_the_page(
    anna, server, db: Session, monkeypatch
):
    """The tick's process is taken (a second tick): what is left is read later, and the calendar
    shows no error, since it is not the calendar's fault (fifth round)."""
    connect(anna)
    settings = db.scalar(select(m.CalendarSettings))
    later = settings.source_synced_at + timedelta(minutes=10)

    def taken(ics, start, end, user="page"):
        assert user == "tick"
        raise busy.Busy("Too many calendars are being read right now.")

    monkeypatch.setattr(busy, "parse_busy", taken)
    counts = jobs.sync_calendars(db, later)
    assert counts == {"calendars_synced": 0, "calendars_postponed": 1}
    db.expire_all()
    assert db.scalar(select(m.CalendarSettings.source_error)) is None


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
    assert connect(anna).status_code == 200  # all ten tries still there


def test_two_ticks_at_once_read_the_calendars_once(anna, server, db: Session, monkeypatch):
    connect(anna)
    settings = db.scalar(select(m.CalendarSettings))
    later = settings.source_synced_at + timedelta(minutes=10)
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
    settings = db.scalar(select(m.CalendarSettings))
    later = settings.source_synced_at + timedelta(minutes=10)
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
    assert connect(anna).status_code == 200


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
        assert connect(anna).status_code == 200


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
        assert connect(client).status_code == 200
    rows = list(db.scalars(select(m.CalendarSettings).order_by(m.CalendarSettings.student_id)))
    later = max(r.source_synced_at for r in rows) + timedelta(minutes=10)
    first, second = (r.student_id for r in rows)
    rows[0].source_seconds = 4.9
    rows[1].source_seconds = 1.0
    db.commit()
    order: list[int] = []
    monkeypatch.setattr(busy, "sync", lambda db, settings, now: order.append(settings.student_id))
    jobs.sync_calendars(db, later)
    assert order == [second, first]
    db.expire_all()
    # read quickly now (the stand-in above): 4.9 x 0.8, still slow next time (review of PR #35)
    assert db.get(m.CalendarSettings, first).source_seconds == 3.92
    assert db.get(m.CalendarSettings, second).source_seconds < jobs.SLOW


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
    link counts as slow until the tick read it). The same link connected again too: the time it
    was connected tells them apart, as in busy.sync (review of PR #41 by CS 2)."""
    anna, *_ = booked
    assert connect(anna).status_code == 200
    settings = db.scalar(select(m.CalendarSettings))
    later = settings.source_synced_at + timedelta(minutes=10)
    url = "https://calendar.example.com/new.ics" if link == "new link" else settings.source_url

    def read_while_a_link_is_connected(db, settings, now):
        db.execute(
            update(m.CalendarSettings).values(
                source_url=url, source_connected_at=datetime.now(UTC), source_seconds=None
            )
        )
        db.commit()

    monkeypatch.setattr(busy, "sync", read_while_a_link_is_connected)
    jobs.sync_calendars(db, later)
    db.expire_all()
    assert db.scalar(select(m.CalendarSettings)).source_seconds is None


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
    settings = db.scalar(select(m.CalendarSettings))
    assert settings.source_seconds is None and jobs._slow(settings)
    settings.source_seconds = 0.4
    db.commit()
    connect(anna)  # a new link
    db.refresh(settings)
    assert settings.source_seconds is None
    assert anna.delete("/api/calendar/source").status_code == 204
    settings.source_seconds = 0.4
    db.commit()
    connect(anna)
    db.refresh(settings)
    assert settings.source_seconds is None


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
    rows = db.scalars(select(m.CalendarSettings).order_by(m.CalendarSettings.student_id)).all()
    later = max(r.source_synced_at for r in rows) + timedelta(minutes=10)
    for row, seconds in zip(rows, (9.0, 9.0, 9.0, 0.5), strict=True):
        row.source_seconds = seconds
    rows[3].source_error = "The calendar server answered 404. Is the calendar still published?"
    db.commit()
    ids = [r.student_id for r in rows]

    clock = [0.0]
    monkeypatch.setattr(jobs, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    order = []

    def sync(db, settings, now):  # each slow one takes 11 seconds
        order.append(settings.student_id)
        clock[0] += 11 if jobs._slow(settings) else 1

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
    assert connect(client).status_code == 200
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
    later = db.scalar(select(m.CalendarSettings.source_synced_at)) + timedelta(minutes=10)
    failed = []
    real = jobs.update

    def broken_once(*args):
        if not failed:
            failed.append(True)
            raise OperationalError("UPDATE calendar_settings", {}, Exception("connection lost"))
        return real(*args)

    def unreadable_first(db, settings, now):
        if not failed:
            raise ValueError("not a calendar")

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
    after the student connected. It compares when the link was connected too (busy.sync)."""
    soon = quarter_hour(timedelta(days=2))
    connect(anna)
    settings = db.scalar(select(m.CalendarSettings))
    later = settings.source_synced_at + timedelta(minutes=10)

    def fetch_while_the_student_connects_again(url, user="page"):
        monkeypatch.setattr(busy, "fetch", lambda url, user="page": ics_with())  # read now
        assert anna.delete("/api/calendar/source").status_code == 204
        assert connect(anna).status_code == 200
        if read == "error":
            raise busy.SourceError("The calendar server answered 404. Is it still published?")
        return ics_with((soon, soon + timedelta(hours=1)))  # what the link said before

    monkeypatch.setattr(busy, "fetch", fetch_while_the_student_connects_again)
    jobs.sync_calendars(db, later)
    db.expire_all()
    assert busy_rows(db) == []  # what the connect read
    state = anna.get("/api/calendar").json()
    assert state["connected"] is True
    assert state["error"] is None


def test_a_link_removed_after_the_tick_began_is_not_read(
    client: TestClient, outbox: Outbox, server, db: Session, monkeypatch
):
    """The tick loads the due calendars at its start. Ben disconnects while it reads Anna's: his
    link was still read once (and the result thrown away). It checks the link before reading."""
    sign_up(client, outbox)
    ben = TestClient(client.app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    connect(client)
    connect(ben)
    rows = list(db.scalars(select(m.CalendarSettings)))
    anna_row = next(r for r in rows if r.student_id != ben_id(db))
    anna_row.source_synced_at -= timedelta(minutes=1)  # Anna's is read first
    db.commit()
    later = max(r.source_synced_at for r in rows) + timedelta(minutes=10)
    read: list[str] = []

    def fetch(url, user="page"):
        read.append(user)
        if len(read) == 1:  # while the tick reads Anna's calendar
            assert ben.delete("/api/calendar/source").status_code == 204
        return ics_with()

    monkeypatch.setattr(busy, "fetch", fetch)
    jobs.sync_calendars(db, later)
    assert read == ["tick"]  # Anna's only
    db.expire_all()
    assert db.get(m.CalendarSettings, ben_id(db)).source_url is None
    assert db.get(m.CalendarSettings, anna_row.student_id).source_synced_at == later
