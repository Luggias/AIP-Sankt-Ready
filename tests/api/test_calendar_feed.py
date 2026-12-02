"""Own calendar feed per student (CS 1): a secret link that calendar programs subscribe to, without
login. Invitations by mail may be turned off while the feed is on, so no session shows twice.
"""

from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from icalendar import Calendar

from app.main import app
from app.services.email import NO_ANSWER
from tests.api.conftest import Outbox
from tests.api.test_calendar_invitations import ANNA, BEN, booked  # noqa: F401  (fixture)


def path(url: str) -> str:
    return urlsplit(url).path


@pytest.fixture
def stranger(client: TestClient) -> TestClient:
    """A calendar program: no login cookie (``client`` sets up the test database)."""
    return TestClient(app)


def test_defaults_without_a_feed(client: TestClient, outbox: Outbox):
    from tests.api.conftest import sign_up

    sign_up(client, outbox)
    state = client.get("/api/calendar").json()
    assert (state["feed"], state["invitations"], state["feed_url"]) == (False, True, None)
    assert (state["connected"], state["windows"]) == (False, [])


def test_the_feed_shows_the_students_sessions_without_login(booked, stranger: TestClient):  # noqa: F811
    anna, ben, booking_id, start = booked
    created = ben.post("/api/calendar/feed").json()
    assert created["feed"] is True
    url = created["feed_url"]
    assert url.startswith("http://localhost:5173/api/feed/") and url.endswith(".ics")
    assert ben.get("/api/calendar").json()["feed_url"] is None  # shown only once

    response = stranger.get(path(url))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    calendar = Calendar.from_ical(response.text)
    assert calendar["method"] == "PUBLISH"
    [event] = calendar.walk("VEVENT")
    assert event["uid"] == f"booking-{booking_id}@localhost"  # same UID as the invitations
    assert event["summary"] == "Mock interview with Anna Muster (Technical)"
    assert event.decoded("dtstart") == start
    assert "attendee" not in event  # a feed names nobody
    [alarm] = event.walk("VALARM")  # reminder 30 minutes before (idea of CS 2, PR #14)
    assert alarm.decoded("trigger") == -timedelta(minutes=30)


def test_a_new_link_replaces_the_old_one(booked, stranger: TestClient):  # noqa: F811
    _, ben, _, _ = booked
    old = ben.post("/api/calendar/feed").json()["feed_url"]
    new = ben.post("/api/calendar/feed").json()["feed_url"]
    assert stranger.get(path(old)).status_code == 404
    assert stranger.get(path(new)).status_code == 200
    ben.delete("/api/calendar/feed")
    assert stranger.get(path(new)).status_code == 404


def test_a_cancelled_session_leaves_the_feed(booked, stranger: TestClient):  # noqa: F811
    _, ben, booking_id, _ = booked
    url = ben.post("/api/calendar/feed").json()["feed_url"]
    ben.post(f"/api/bookings/{booking_id}/cancel")
    assert Calendar.from_ical(stranger.get(path(url)).text).walk("VEVENT") == []


def test_guessed_or_malformed_links_find_nothing(stranger: TestClient):
    assert stranger.get("/api/feed/" + "a" * 43 + ".ics").status_code == 404
    assert stranger.get("/api/feed/x.ics").status_code == 422


def test_invitations_can_be_turned_off_only_with_a_feed(booked, outbox: Outbox):  # noqa: F811
    anna, ben, booking_id, _ = booked
    off = {"invitations": False}
    assert ben.put("/api/calendar/invitations", json=off).status_code == 409
    ben.post("/api/calendar/feed")
    assert ben.put("/api/calendar/invitations", json=off).json()["invitations"] is False

    outbox.mails.clear()
    anna.put(
        f"/api/bookings/{booking_id}/setup",
        json={"online": True, "location": "https://meet.example.com/x"},
    )
    [to_anna, to_ben] = outbox.mails  # Ben is still told, but without calendar part
    assert to_anna.calendar is not None
    assert to_ben.to == BEN and to_ben.calendar is None

    outbox.mails.clear()
    ben.put(
        f"/api/bookings/{booking_id}/setup",
        json={"online": True, "location": "https://meet.example.com/y"},
    )
    assert [mail.to for mail in outbox.mails] == [ANNA]  # no calendar-only mail to Ben

    ben.delete("/api/calendar/feed")  # without the feed the invitations come again
    assert ben.get("/api/calendar").json()["invitations"] is True


# --- Review of PR #14 by CS 2, third round: the calendar follows the setting ---------------


def sequence(mail) -> int:
    [event] = Calendar.from_ical(mail.calendar.ics).walk("VEVENT")
    return int(event["sequence"])


def test_turning_invitations_off_moves_booked_sessions_to_the_feed(booked, outbox: Outbox):  # noqa: F811
    """The entry from the invitation leaves Ben's calendar, else the session is in it twice;
    when the session is cancelled later, nothing is left to remove."""
    anna, ben, booking_id, _ = booked
    [invitation] = [m for m in outbox.mails if m.to == BEN]
    ben.post("/api/calendar/feed")
    outbox.mails.clear()
    ben.put("/api/calendar/invitations", json={"invitations": False})
    [moved] = outbox.mails
    assert moved.to == BEN and moved.calendar.method == "CANCEL"
    assert moved.subject == "Moved to your calendar feed: mock interview with Anna Muster"
    assert sequence(moved) > sequence(invitation)

    outbox.mails.clear()
    anna.post(f"/api/bookings/{booking_id}/cancel")
    [to_ben] = [m for m in outbox.mails if m.to == BEN]
    assert to_ben.calendar is None  # the feed drops the session by itself


def test_a_cancellation_removes_the_entry_also_after_invitations_were_turned_off(
    booked,  # noqa: F811
    outbox: Outbox,
    monkeypatch,
):
    """If the mail that moves the session to the feed was not sent (here: the mail server fails),
    the entry is still in Ben's calendar: the cancellation removes it although his invitations
    are off."""
    from app.api import calendar as calendar_api

    anna, ben, booking_id, _ = booked
    ben.post("/api/calendar/feed")
    with monkeypatch.context() as patch:
        patch.setattr(calendar_api.session_mail, "send", lambda *args, **kwargs: False)
        ben.put("/api/calendar/invitations", json={"invitations": False})

    outbox.mails.clear()
    anna.post(f"/api/bookings/{booking_id}/cancel")
    [to_ben] = [m for m in outbox.mails if m.to == BEN]
    assert to_ben.calendar is not None and to_ben.calendar.method == "CANCEL"


def test_stopping_the_feed_invites_to_the_sessions_booked_meanwhile(booked, outbox: Outbox):  # noqa: F811
    """Ben books while his invitations are off; when he stops the feed, the session comes into
    his calendar by invitation, so it is not missing."""
    from datetime import timedelta

    anna, ben, booking_id, start = booked
    ben.post("/api/calendar/feed")
    ben.put("/api/calendar/invitations", json={"invitations": False})
    later = start + timedelta(hours=3)
    body = {"start": later.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = anna.post("/api/slots", json=body | {"online": True}).json()
    outbox.mails.clear()
    ben.post("/api/bookings", json={"slot_id": slot["id"]})
    assert [m.calendar for m in outbox.mails if m.to == BEN] == [None]

    outbox.mails.clear()
    assert ben.delete("/api/calendar/feed").status_code == 204
    mails = [m for m in outbox.mails if m.to == BEN]
    assert (
        sorted(m.subject for m in mails)
        == ["In your calendar: mock interview with Anna Muster"] * 2
    )  # both sessions: the first one was moved to the feed when he turned them off
    assert all(m.calendar.method == "REQUEST" for m in mails)
    # what an answer to it does (2.12.2026); the text is wrapped at 72, wherever
    assert all(NO_ANSWER in " ".join(m.text.split()) for m in mails)
    assert outbox.mails == mails  # nothing to Anna

    outbox.mails.clear()
    ben.delete("/api/calendar/feed")  # nothing changed: no mail again
    assert outbox.mails == []


def test_the_entry_is_marked_before_the_invitation_goes_out(
    client, outbox: Outbox, db, monkeypatch
):
    """A cancellation while the invitation is on its way must send the removal, so the booking
    knows of the entry before the mail is sent (review of PR #14 by CS 2, fourth round)."""
    from sqlalchemy import select

    import app.models as m
    from app.api import bookings
    from tests.api.conftest import sign_up

    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    from datetime import UTC, datetime, timedelta

    start = (datetime.now(UTC) + timedelta(days=3)).replace(minute=0, second=0, microsecond=0)
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = client.post("/api/slots", json=body | {"online": True}).json()
    seen = []
    send = bookings.session_mail.send

    def look_then_send(*args, **kwargs):
        db.expire_all()
        booking = db.scalar(select(m.Booking))
        seen.append((booking.owner_invited, booking.booker_invited))
        return send(*args, **kwargs)

    monkeypatch.setattr(bookings.session_mail, "send", look_then_send)
    ben.post("/api/bookings", json={"slot_id": slot["id"]})
    assert seen == [(True, True), (True, True)]


def test_a_cancelled_session_gets_no_invitation_when_they_are_turned_on(
    booked,  # noqa: F811
    outbox: Outbox,
    monkeypatch,
):
    """The sessions are listed first and then locked one by one; one cancelled in between is
    skipped, not invited to (fourth round)."""
    from app.services import calendar as calendar_service

    anna, ben, booking_id, _ = booked
    ben.post("/api/calendar/feed")
    ben.put("/api/calendar/invitations", json={"invitations": False})
    listed = calendar_service.upcoming

    def list_then_cancel(db, student_id, now):
        found = listed(db, student_id, now)
        anna.post(f"/api/bookings/{booking_id}/cancel")
        return found

    monkeypatch.setattr(calendar_service, "upcoming", list_then_cancel)
    outbox.mails.clear()
    ben.put("/api/calendar/invitations", json={"invitations": True})
    assert [m.subject for m in outbox.mails if m.to == BEN] == ["Your mock interview was cancelled"]


# --- Fifth round ----------------------------------------------------------------------------


def test_a_failed_booking_mail_does_not_take_back_an_entry_a_later_mail_brought(
    booked,  # noqa: F811
    outbox: Outbox,
    db,
    monkeypatch,
):
    """CS 2's case: while the booking mails go out, Ben saves the setup and Anna gets the update
    (an entry). The booking mail to Anna then fails. Its mark must stay, or Ben's cancellation
    would leave the session in Anna's calendar for good."""
    from sqlalchemy import select

    import app.models as m
    from app.services import session_mail

    anna, ben, _, _ = booked
    start = (datetime.now(UTC) + timedelta(days=4)).replace(hour=13, minute=0, second=0)
    start = start.replace(microsecond=0)
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = anna.post("/api/slots", json=body | {"online": True}).json()
    real = session_mail.send

    def setup_then_fail(mailer, mail, **kwargs):
        if mail.to == ANNA and mail.subject == "Ben Beispiel booked your slot":
            booking_id = db.scalar(select(m.Booking.id).order_by(m.Booking.id.desc()))
            setup = {"online": True, "location": "https://meet.example.com/abc"}
            assert ben.put(f"/api/bookings/{booking_id}/setup", json=setup).status_code == 200
            return False  # e.g. the limit the setup mail just used up
        return real(mailer, mail, **kwargs)

    monkeypatch.setattr(session_mail, "send", setup_then_fail)
    booking_id = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()["id"]
    monkeypatch.setattr(session_mail, "send", real)
    db.expire_all()
    assert db.get(m.Booking, booking_id).owner_invited  # the update brought the entry
    outbox.mails.clear()
    assert ben.post(f"/api/bookings/{booking_id}/cancel").status_code == 200
    [to_anna] = [mail for mail in outbox.mails if mail.to == ANNA]
    assert to_anna.calendar is not None and to_anna.calendar.method == "CANCEL"


def test_a_removal_that_was_not_sent_always_gives_the_mark_back(booked, db):  # noqa: F811
    """The other way round: a removal that was not sent leaves the entry in the calendar, so
    the mark comes back whatever happened since; a removal too many does no harm."""
    import app.models as m
    from app.services import calendar

    _, _, booking_id, _ = booked
    booking = db.get(m.Booking, booking_id)
    booking.calendar_sequence, booking.booker_invited = 5, False
    db.commit()
    calendar.release_entry(db, booking_id, booking.booker_id, sequence=3, value=True)
    db.expire_all()
    assert db.get(m.Booking, booking_id).booker_invited
    calendar.release_entry(db, booking_id, booking.booker_id, sequence=3)  # a later version went
    db.expire_all()
    assert db.get(m.Booking, booking_id).booker_invited
    calendar.release_entry(db, booking_id, booking.booker_id, sequence=5)
    db.expire_all()
    assert not db.get(m.Booking, booking_id).booker_invited
