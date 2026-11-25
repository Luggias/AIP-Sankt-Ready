"""FR-36, FR-37: calendar invitations by mail (CS 1). Booking sends an invitation to both, every
setup change an update with a higher SEQUENCE, a cancellation removes the entry. One UID per
booking, so calendars replace their entry instead of adding a second one.
"""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from icalendar import Calendar
from sqlalchemy.orm import Session

from app.main import app
from app.services import jobs
from app.services.email import BrevoSender, CalendarPart, Mail, mime_message
from tests.api.conftest import Outbox, sign_up
from tests.api.test_setup_deadline import LINK, quarter_hour

ANNA = "anna.muster@student.unisg.ch"
BEN = "ben.beispiel@student.unisg.ch"


def event(mail: Mail):
    """The one VEVENT of the mail's invitation, parsed."""
    calendar = Calendar.from_ical(mail.calendar.ics)
    [found] = calendar.walk("VEVENT")
    return calendar, found


@pytest.fixture
def booked(client: TestClient, outbox: Outbox):
    """Anna publishes a slot in three days, Ben books it. The mails of the booking stay."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = quarter_hour(timedelta(days=3))
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = client.post("/api/slots", json=body | {"online": True}).json()
    outbox.mails.clear()
    booking = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()
    return client, ben, booking["id"], start


def test_fr36_booking_sends_both_an_invitation(booked, outbox: Outbox):
    _, _, booking_id, start = booked
    to_ben, to_anna = outbox.mails
    assert (to_ben.to, to_anna.to) == (BEN, ANNA)
    assert to_ben.subject == "Booked: mock interview with Anna Muster"
    assert to_anna.subject == "Ben Beispiel booked your slot"
    for mail, partner in ((to_ben, "Anna Muster"), (to_anna, "Ben Beispiel")):
        calendar, found = event(mail)
        assert mail.calendar.method == calendar["method"] == "REQUEST"
        assert found["uid"] == f"booking-{booking_id}@localhost"
        assert found.decoded("dtstart") == start
        assert found.decoded("dtend") == start + timedelta(minutes=60)
        assert found["summary"] == f"Mock interview with {partner} (Technical)"
        assert found["sequence"] == 0
        assert str(found["attendee"]) == f"mailto:{mail.to}"
        assert f"/sessions/{booking_id}" in found["description"]


def test_fr37_a_setup_change_updates_both_entries(booked, outbox: Outbox):
    anna, ben, booking_id, _ = booked
    outbox.mails.clear()
    setup = {
        "online": True,
        "location": LINK,
        "focus": "Market sizing, then fit; with notes",
        "preparation": "",
    }
    anna.put(f"/api/bookings/{booking_id}/setup", json=setup)
    to_anna, to_ben = outbox.mails
    assert to_anna.subject == "Your calendar entry was updated"
    assert to_ben.subject == "Anna Muster changed the setup of your mock interview"
    assert f"/sessions/{booking_id}" in to_ben.text  # Ben is asked to check and agree
    for mail in (to_anna, to_ben):
        _, found = event(mail)
        assert found["sequence"] == 1
        assert found["location"] == LINK
        assert "Focus: Market sizing, then fit; with notes" in found["description"]

    outbox.mails.clear()
    anna.put(f"/api/bookings/{booking_id}/setup", json=setup)  # the same again: nothing new
    version = ben.get(f"/api/bookings/{booking_id}/setup").json()["version"]
    ben.post(f"/api/bookings/{booking_id}/setup/agree", json={"version": version})
    assert outbox.mails == []  # agreeing does not change the entry


def test_fr37_cancelling_removes_both_entries(booked, outbox: Outbox):
    anna, ben, booking_id, _ = booked
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK})
    outbox.mails.clear()
    ben.post(f"/api/bookings/{booking_id}/cancel")
    assert {mail.to for mail in outbox.mails} == {ANNA, BEN}
    for mail in outbox.mails:
        calendar, found = event(mail)
        assert calendar["method"] == "CANCEL"
        assert found["status"] == "CANCELLED"
        assert found["sequence"] == 2  # after the invitation (0) and the setup change (1)


def test_fr37_the_tick_job_removes_the_entries_when_it_cancels(booked, db: Session, outbox: Outbox):
    _, _, booking_id, start = booked
    jobs.setup_deadlines(db, start - timedelta(hours=47), outbox)  # the reminder first
    outbox.mails.clear()
    assert jobs.setup_deadlines(db, start - timedelta(hours=23), outbox)["setup_cancellations"]
    assert {mail.to for mail in outbox.mails} == {ANNA, BEN}
    for mail in outbox.mails:
        assert mail.calendar.method == "CANCEL"
        _, found = event(mail)
        assert found["uid"] == f"booking-{booking_id}@localhost"


INVITE = CalendarPart("REQUEST", "BEGIN:VCALENDAR\r\nMETHOD:REQUEST\r\nEND:VCALENDAR\r\n")


def test_over_smtp_the_invitation_is_a_calendar_alternative_outlook_understands():
    """Outlook reads a meeting request only from text/calendar with a method parameter inside
    multipart/alternative, without Content-Disposition (calendar spike, CS 1)."""
    message = mime_message("noreply@example.org", Mail(ANNA, "Booked", "Hello", INVITE))
    assert message.get_content_type() == "multipart/alternative"
    text, invite = message.get_payload()
    assert text.get_content_type() == "text/plain"
    assert invite.get_content_type() == "text/calendar"
    assert invite.get_param("method") == "REQUEST"
    assert invite["Content-Disposition"] is None


def test_a_mail_without_invitation_stays_plain_text():
    message = mime_message("noreply@example.org", Mail(ANNA, "Hello", "Text"))
    assert message.get_content_type() == "text/plain"


def test_over_the_brevo_api_the_invitation_is_an_ics_attachment(monkeypatch):
    sent = {}

    class Response:
        is_error = False

        def raise_for_status(self):
            pass

    def post(url, headers, json, timeout):
        sent.update(json)
        return Response()

    monkeypatch.setattr("app.services.email.httpx.post", post)
    BrevoSender("key", "noreply@example.org").send(Mail(ANNA, "Booked", "Hello", INVITE))
    [attachment] = sent["attachment"]
    assert attachment["name"] == "invite.ics"
