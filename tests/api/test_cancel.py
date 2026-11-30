"""FR-10: cancelling a session (CS 1). Less than 24 h before the start the one who cancels gets a
point; after the start cancelling is refused (CS 1, review of PR #11). Runs the stand-in in
app/services/rules.py until BWL 2's cancellation_points is filled in.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models as m
from app.api import bookings
from app.main import app
from app.services import rate_limit
from tests.api.conftest import Outbox, sign_up
from tests.api.test_setup_deadline import book

ANNA = "anna.muster@student.unisg.ch"
BEN = "ben.beispiel@student.unisg.ch"


@pytest.fixture
def session(client: TestClient, outbox: Outbox):
    """Anna's slot in three days, booked by Ben."""
    ben, booking_id, start = book(client, outbox, timedelta(days=3))
    return client, ben, booking_id, start


def points(db: Session) -> list[m.Point]:
    return list(db.scalars(select(m.Point)))


def at(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    """Let the cancel route see `now` as the current time."""
    monkeypatch.setattr(bookings, "utcnow", lambda: now)


def test_fr10_booker_cancels_early_without_points_and_the_slot_is_free_again(
    session, db: Session, outbox: Outbox
):
    anna, ben, booking_id, _ = session
    response = ben.post(f"/api/bookings/{booking_id}/cancel")
    assert response.status_code == 200
    assert response.json() == {"points": 0}

    booking = db.get(m.Booking, booking_id)
    assert booking.status == m.BookingStatus.CANCELLED
    assert booking.cancel_reason == m.CancelReason.BY_STUDENT
    assert booking.cancelled_by == db.scalar(select(m.User.id).where(m.User.email == BEN))
    assert points(db) == []
    assert ben.get("/api/overview").json()["upcoming"] == []
    assert anna.get("/api/overview").json()["upcoming"] == []

    to_anna, to_ben = outbox.mails  # the partner first, then the one who cancelled
    assert to_anna.to == ANNA
    assert "Ben Beispiel cancelled your session" in to_anna.text
    assert "slot is open again" in to_anna.text
    assert to_ben.to == BEN
    assert to_ben.subject == "You cancelled your mock interview"
    # FR-37: both mails remove the calendar entry
    assert to_anna.calendar.method == to_ben.calendar.method == "CANCEL"

    [slot] = anna.get("/api/slots/mine").json()
    assert slot["booked"] is False  # free again, and bookable again (NFR-3 index allows it)
    assert ben.post("/api/bookings", json={"slot_id": slot["id"]}).status_code == 201


def test_fr10_owner_cancels_and_the_slot_is_withdrawn(session, db: Session, outbox: Outbox):
    anna, ben, booking_id, _ = session
    assert anna.post(f"/api/bookings/{booking_id}/cancel").json() == {"points": 0}
    assert anna.get("/api/slots/mine").json() == []  # not offered to others again
    slot = db.get(m.Slot, db.get(m.Booking, booking_id).slot_id)
    assert slot.deleted_at is not None
    to_ben, to_anna = outbox.mails
    assert to_ben.to == BEN
    assert "Anna Muster cancelled your session" in to_ben.text
    assert "book another slot" in to_ben.text
    assert to_anna.to == ANNA


def test_fr10_less_than_24_hours_before_gives_the_one_who_cancels_a_point(
    client: TestClient, db: Session, outbox: Outbox
):
    ben, booking_id, _ = book(client, outbox, timedelta(hours=5))
    assert ben.post(f"/api/bookings/{booking_id}/cancel").json() == {"points": 1}
    [point] = points(db)
    assert point.student_id == db.scalar(select(m.User.id).where(m.User.email == BEN))
    assert point.reason.value == "late_cancellation"
    assert point.booking_id == booking_id
    assert datetime.now(UTC) - point.at < timedelta(minutes=1)


@pytest.mark.parametrize(
    ("before", "expected"),
    [(timedelta(hours=24), 0), (timedelta(hours=24) - timedelta(seconds=1), 1)],
)
def test_fr10_exactly_24_hours_before_is_still_free(
    session, db: Session, monkeypatch: pytest.MonkeyPatch, before, expected
):
    _, ben, booking_id, start = session
    at(monkeypatch, start - before)
    assert ben.post(f"/api/bookings/{booking_id}/cancel").json() == {"points": expected}
    assert len(points(db)) == expected


def test_fr10_no_cancelling_after_the_start(session, db: Session, monkeypatch: pytest.MonkeyPatch):
    anna, ben, booking_id, start = session
    for now in (start, start + timedelta(minutes=10)):
        at(monkeypatch, now)
        response = ben.post(f"/api/bookings/{booking_id}/cancel")
        assert response.status_code == 409
        assert "already started" in response.json()["detail"]
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.ACTIVE
    assert points(db) == []


def test_fr10_only_the_two_students_can_cancel_and_only_once(session, outbox: Outbox):
    anna, ben, booking_id, _ = session
    carla = TestClient(app)
    sign_up(carla, outbox, "carla.test@student.unisg.ch", name="Carla Test")
    assert carla.post(f"/api/bookings/{booking_id}/cancel").status_code == 404
    assert ben.post(f"/api/bookings/{booking_id}/cancel").status_code == 200
    assert anna.post(f"/api/bookings/{booking_id}/cancel").status_code == 404  # already cancelled
    assert ben.post("/api/bookings/999999/cancel").status_code == 404


def test_fr10_a_failed_mail_does_not_undo_the_cancellation(
    session, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    _, ben, booking_id, _ = session

    def broken(mail):
        raise ConnectionError("provider down")

    monkeypatch.setattr(outbox, "send", broken)
    assert ben.post(f"/api/bookings/{booking_id}/cancel").status_code == 200
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.CANCELLED


def test_fr10_the_session_page_shows_until_when_cancelling_is_free(session):
    _, ben, booking_id, start = session
    setup = ben.get(f"/api/bookings/{booking_id}/setup").json()
    assert datetime.fromisoformat(setup["free_cancel_until"]) == start - timedelta(hours=24)


def test_fr10_the_session_page_warns_once_cancelling_gives_a_point(
    client: TestClient, outbox: Outbox
):
    ben, booking_id, _ = book(client, outbox, timedelta(hours=5))
    assert ben.get(f"/api/bookings/{booking_id}/setup").json()["free_cancel_until"] is None


def test_fr10_booking_and_cancelling_again_and_again_does_not_flood_the_inbox(
    session, outbox: Outbox
):
    """Review of PR #14 by CS 2, fourth round: every entry that reached Anna's calendar is removed
    again (it stayed there for good when the cancellation hit a limit the invitation had not);
    the number of mails stays bounded, because the invitations are limited."""
    anna, ben, booking_id, _ = session
    slot_id = anna.get("/api/slots/mine").json()[0]["id"]
    for _ in range(20):
        assert ben.post(f"/api/bookings/{booking_id}/cancel").status_code == 200
        booking_id = ben.post("/api/bookings", json={"slot_id": slot_id}).json()["id"]
    to_anna = [m for m in outbox.mails if m.to == ANNA]
    invitations = [m for m in to_anna if m.calendar and m.calendar.method == "REQUEST"]
    cancelled = [m for m in to_anna if "cancelled your session" in m.text]
    removals = [m for m in cancelled if m.calendar and m.calendar.method == "CANCEL"]
    # Ben's 20 session mails a day: 10 bookings with 2 mails each, the first one in the fixture
    # (its mails are not in the outbox).
    assert len(invitations) == 9
    assert len(removals) == len(invitations) + 1  # each entry leaves the calendar again
    # Without an entry the cancellation is an ordinary mail of Ben's, and his are used up.
    assert cancelled == removals


def test_fr10_cancellation_mails_do_not_use_up_the_limit_of_reset_mails(session, outbox: Outbox):
    """Review of FR-10: own counters, so Ben cannot block Anna's password reset."""
    anna, ben, booking_id, _ = session
    slot_id = anna.get("/api/slots/mine").json()[0]["id"]
    for _ in range(10):
        ben.post(f"/api/bookings/{booking_id}/cancel")
        booking_id = ben.post("/api/bookings", json={"slot_id": slot_id}).json()["id"]
    outbox.mails.clear()
    assert ben.post("/api/auth/password-reset", json={"email": ANNA}).status_code == 202
    assert [mail.to for mail in outbox.mails] == [ANNA]


def test_fr10_one_student_cannot_send_more_than_10_cancellation_mails_a_day(
    client: TestClient, outbox: Outbox
):
    """Ben cancels 11 sessions with 11 different partners: the eleventh gets no mail."""
    ben, booking_id, start = book(client, outbox, timedelta(days=3))
    for i in range(11):
        assert ben.post(f"/api/bookings/{booking_id}/cancel").status_code == 200
        other = TestClient(app)
        sign_up(other, outbox, f"owner{i}.test@student.unisg.ch", name=f"Owner {i}")
        later = start + timedelta(hours=2 * (i + 1))
        body = {"start": later.isoformat(), "format": "technical", "duration_minutes": 60}
        slot = other.post("/api/slots", json=body | {"online": True}).json()
        booking_id = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()["id"]
    cancellations = [m for m in outbox.mails if m.subject == "Your mock interview was cancelled"]
    assert len(cancellations) == 10


def test_fr10_the_owner_who_cancels_late_gets_the_point(
    client: TestClient, db: Session, outbox: Outbox
):
    """Review of PR #13: the point goes to whoever cancels, also to the owner of the slot."""
    _, booking_id, _ = book(client, outbox, timedelta(hours=5))
    anna = client  # book() leaves the owner signed in on `client`
    assert anna.post(f"/api/bookings/{booking_id}/cancel").json() == {"points": 1}
    [point] = points(db)
    assert point.student_id == db.scalar(select(m.User.id).where(m.User.email == ANNA))


def test_fr10_a_real_cancellation_within_48_hours_always_sends_the_mail(
    client: TestClient, outbox: Outbox
):
    """Review of PR #13: the per-inbox limit only holds far ahead; a real cancellation is mailed."""
    for _ in range(rate_limit.cancel_mails_by_recipient.limit):  # Anna's inbox is at the limit
        rate_limit.cancel_mails_by_recipient.hit(ANNA)
    ben, booking_id, _ = book(client, outbox, timedelta(hours=30))
    outbox.mails.clear()
    assert ben.post(f"/api/bookings/{booking_id}/cancel").status_code == 200
    # Anna is told although her inbox is at the limit; Ben gets his own calendar removal (FR-37).
    assert sorted(mail.to for mail in outbox.mails) == [ANNA, BEN]


@pytest.mark.parametrize(
    ("link", "teams"),
    [
        ("https://teams.microsoft.com/l/meetup-join/19%3ameeting_abc/0", True),
        ("https://teams.live.com/meet/9876", True),
        ("https://teams.cloud.microsoft/meet/123?p=abc", True),  # newer address (review PR #16)
        ("https://gov.teams.microsoft.com/l/meetup-join/1", True),  # subdomain
        ("https://evilteams.microsoft.com.example/x", False),
        ("https://unisg.zoom.us/j/123", False),
        ("https://example.ch/teams.microsoft.com", False),  # by host, not anywhere in the link
    ],
)
def test_fr10_the_cancellation_mail_says_the_teams_meeting_stays(
    session, outbox: Outbox, link, teams
):
    """Review of the Teams button (CS 1): we cannot remove a Teams meeting, so the mail says so."""
    anna, ben, booking_id, _ = session
    setup = {"focus": "", "online": True, "location": link, "preparation": ""}
    saved = ben.put(f"/api/bookings/{booking_id}/setup", json=setup)
    assert saved.status_code == 200
    assert saved.json()["teams_meeting"] is teams  # the frontend reads only this (review PR #16)
    outbox.mails.clear()
    assert ben.post(f"/api/bookings/{booking_id}/cancel").status_code == 200
    assert ben.get(f"/api/bookings/{booking_id}/setup").status_code == 404  # cancelled
    # The partner's mail; Ben gets his own calendar removal as well (FR-37).
    [mail] = [m for m in outbox.mails if m.to == ANNA]
    assert ("Teams meeting for this session stays" in mail.text) is teams
