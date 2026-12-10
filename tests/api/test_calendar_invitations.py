"""FR-36, FR-37: calendar invitations by mail (CS 1). Booking sends an invitation to both, every
setup change an update with a higher SEQUENCE, a cancellation removes the entry. One UID per
booking, so calendars replace their entry instead of adding a second one.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from icalendar import Calendar
from sqlalchemy.orm import Session

from app.config import get_settings
from app.main import app
from app.services import email, jobs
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
    # At 13:00 UTC (14:00 in St. Gallen), not "now + 3 days": in the late evening a window of two
    # hours after the session crossed midnight, and the FR-38 test found no proposals.
    start = (datetime.now(UTC) + timedelta(days=3)).replace(
        hour=13, minute=0, second=0, microsecond=0
    )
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
        assert b"DTSTAMP:" in mail.calendar.ics.encode() and found.decoded(
            "dtstamp"
        ).utcoffset() == timedelta(0)  # RFC 5545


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
    assert to_ben.subject == "Anna Muster proposed a setup for your mock interview"
    assert f"/sessions/{booking_id}" in to_ben.text  # Ben is asked to check and agree
    for mail in (to_anna, to_ben):
        _, found = event(mail)
        assert found["sequence"] == 1
        assert found["location"] == LINK
        assert "Focus:\n> Market sizing, then fit; with notes" in found["description"]

    outbox.mails.clear()
    anna.put(f"/api/bookings/{booking_id}/setup", json=setup)  # the same again: nothing new
    version = ben.get(f"/api/bookings/{booking_id}/setup").json()["version"]
    ben.post(f"/api/bookings/{booking_id}/setup/agree", json={"version": version})
    assert outbox.mails == []  # agreeing does not change the entry


def test_fr11_the_partner_mail_says_proposed_then_changed_with_the_fr12_deadline(
    booked, outbox: Outbox
):
    """Setup mail to the other student (review of PR #8): the first save is a proposal, later ones
    are changes; both ask to agree by the FR-12 deadline (24 h before the start)."""
    anna, _, booking_id, start = booked
    outbox.mails.clear()
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK})
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK + "9"})
    first, then = [mail for mail in outbox.mails if mail.to == BEN]
    assert first.subject == "Anna Muster proposed a setup for your mock interview"
    assert then.subject == "Anna Muster changed the setup of your mock interview"
    deadline = start - timedelta(hours=24)
    for mail in (first, then):
        assert "Please check it and agree" in mail.text
        assert f"Please agree by {email._when(deadline)} (Zurich time)" in mail.text


def test_fr11_a_draft_asks_the_partner_to_complete_it_not_to_agree(booked, outbox: Outbox):
    """Without a link or a place nobody can agree yet (setup.py), so the mail does not ask to."""
    anna, _, booking_id, _ = booked
    outbox.mails.clear()
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "focus": "Brain teasers"})
    to_anna, to_ben = outbox.mails
    assert to_ben.subject == "Anna Muster started the setup of your mock interview"
    assert "still needs a meeting link or a place" in to_ben.text
    # no request to agree; the FR-12 deadline names agreeing only as a condition (review of #47)
    assert "please check it and agree" not in " ".join(to_ben.text.split()).lower()
    assert "please agree by" not in " ".join(to_ben.text.split()).lower()
    assert "agree, or change it" not in " ".join(to_ben.text.split()).lower()
    assert "before Ben Beispiel can agree" in to_anna.text


def test_fr12_a_draft_names_the_deadline_without_asking_to_agree(booked, outbox: Outbox):
    """Review of #47 by CS 1: FR-12 also cancels a session whose setup stayed a draft, so both
    mails of a draft name the deadline (booked three days ahead: it applies, 24 h before the
    start), the partner's as a condition, not as a request to agree now."""
    anna, _, booking_id, start = booked
    outbox.mails.clear()
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "focus": "Brain teasers"})
    to_anna, to_ben = outbox.mails
    deadline = email._when(start - timedelta(hours=24))
    for mail in (to_anna, to_ben):
        text = " ".join(mail.text.split())
        assert (
            f"If the setup is not completed and agreed by both of you by {deadline} (Zurich time)"
            in text
        ), mail.text
        assert "cancelled automatically, without points for anyone" in text
    assert "please check it and agree" not in " ".join(to_ben.text.split()).lower()
    assert "please agree by" not in " ".join(to_ben.text.split()).lower()


def test_fr12_the_one_who_changed_the_setup_learns_the_deadline_too(booked, outbox: Outbox):
    """Independent review of #47: a complete change the partner leaves open is cancelled like a
    draft, so the author's mail names the date as well, not only "now has to agree"."""
    anna, _, booking_id, start = booked
    outbox.mails.clear()
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK})
    to_anna = next(mail for mail in outbox.mails if mail.to == ANNA)
    deadline = email._when(start - timedelta(hours=24))
    assert f"If Ben Beispiel has not agreed by {deadline} (Zurich time)" in " ".join(
        to_anna.text.split()
    ), to_anna.text


def test_fr12_no_deadline_in_a_draft_booked_shortly_before(client: TestClient, outbox: Outbox):
    """FR-12 has no deadline for a booking made less than 24 h ahead, so a draft names none."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = quarter_hour(timedelta(hours=20))
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = client.post("/api/slots", json=body | {"online": True}).json()
    booking = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()
    outbox.mails.clear()
    client.put(f"/api/bookings/{booking['id']}/setup", json={"online": True, "focus": "Cases"})
    assert outbox.mails
    assert all("cancelled automatically" not in " ".join(m.text.split()) for m in outbox.mails)


def test_fr11_no_deadline_in_the_mail_for_a_booking_made_shortly_before(
    client: TestClient, outbox: Outbox
):
    """FR-12 has no deadline for bookings made less than 24 h before the start."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = quarter_hour(timedelta(hours=20))
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = client.post("/api/slots", json=body | {"online": True}).json()
    booking = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()
    outbox.mails.clear()
    client.put(f"/api/bookings/{booking['id']}/setup", json={"online": True, "location": LINK})
    [to_ben] = [mail for mail in outbox.mails if mail.to == BEN]
    assert "Please check it and agree" in to_ben.text
    assert "Please agree by" not in to_ben.text


def test_invitations_remind_30_minutes_before(booked, outbox: Outbox):
    """Idea of CS 2 (review of PR #14): a reminder in the entry, free through the calendar."""
    anna, ben, booking_id, _ = booked
    for mail in outbox.mails:  # the invitations of the booking
        _, found = event(mail)
        [alarm] = found.walk("VALARM")
        assert alarm["action"] == "DISPLAY"
        assert alarm.decoded("trigger") == -timedelta(minutes=30)
        assert "in 30 minutes" in str(alarm["description"])
    outbox.mails.clear()
    ben.post(f"/api/bookings/{booking_id}/cancel")
    for mail in outbox.mails:  # a cancelled entry reminds of nothing
        _, found = event(mail)
        assert found.walk("VALARM") == []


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


DECLINE = email.NO_ANSWER  # one sentence for the entry and the mail text (review of #47 by CS 1)


def test_the_decline_sentence_says_what_outlook_does():
    """Tested in Outlook for Mac (3.12.2026): declining removes the entry and its reminder. Only
    Outlook was tested, so the sentence names it (review of #47)."""
    assert "In Outlook, declining it removes the entry and its reminder" in DECLINE
    assert "does not cancel the session; cancel it on Sankt Ready" in DECLINE


def test_an_invitation_says_that_declining_it_does_not_cancel(booked, outbox: Outbox):
    """Outlook offers to accept or decline and sends the answer to noreply, where nobody reads it;
    declining changes nothing in the app (CS 2, 2.12.2026). So the invitation and its update say
    where to cancel, under the link to the setup; the cancellation and the own feed have nothing
    to decline."""
    from app.services import calendar
    from domain.types import Format

    anna, ben, booking_id, _ = booked
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK})
    ben.post(f"/api/bookings/{booking_id}/cancel")
    seen = []
    for mail in outbox.mails:
        if mail.calendar:
            _, found = event(mail)
            lines = str(found["description"]).split("\n")
            assert lines[0].startswith("Setup on Sankt Ready: ")
            # In the text too, as Outlook shows the mail rather than the DESCRIPTION
            in_text = DECLINE in " ".join(mail.text.split())
            seen.append((mail.to, found["sequence"], DECLINE in lines, in_text))
    # Each of the two: invitation, update, cancellation
    assert sorted(seen) == [
        (to, sequence, sequence < 2, sequence < 2)
        for to in sorted((ANNA, BEN))
        for sequence in (0, 1, 2)
    ]

    item = calendar.SessionEntry(
        booking_id=booking_id,
        start=datetime(2026, 12, 3, 9, tzinfo=UTC),
        minutes=60,
        format=Format.TECHNICAL,
        partner="Ben Beispiel",
        online=True,
        location="",
        focus="",
        preparation="",
        sequence=0,
    )
    [in_feed] = Calendar.from_ical(calendar.feed([item])).walk("VEVENT")
    assert str(in_feed["description"]).startswith("Setup on Sankt Ready: ")
    assert DECLINE not in str(in_feed["description"])
    [invited] = Calendar.from_ical(calendar.invitation(item, ANNA).ics).walk("VEVENT")
    assert DECLINE in str(invited["description"])  # the same entry as an invitation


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


def test_over_smtp_name_and_reply_to_are_set_as_over_the_api():
    """Switching to the Brevo SMTP relay must not send replies to noreply."""
    message = mime_message("noreply@example.org", Mail(ANNA, "Hello", "Text"), "team@example.org")
    assert message["From"] == "Sankt Ready <noreply@example.org>"
    assert message["Reply-To"] == "team@example.org"
    assert mime_message("noreply@example.org", Mail(ANNA, "Hello", "Text"))["Reply-To"] is None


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


def test_over_the_brevo_api_the_mail_keeps_its_text_part(monkeypatch):
    """With text alone Brevo turned the mail into HTML only, its tracking pixel first; Apple
    Calendar made the notes of the entry from that, with "[https://…sendibt3.com/tr/op/…]" above
    "Hello" (10.12.2026). With an HTML part of our own the text stays as written."""
    sent = {}

    class Response:
        is_error = False

        def raise_for_status(self):
            pass

    def post(url, headers, json, timeout):
        sent.update(json)
        return Response()

    monkeypatch.setattr("app.services.email.httpx.post", post)
    text = "Hello,\n\n<b>Anna</b> & Ben: https://sanktready.ch/sessions/2"
    BrevoSender("key", "noreply@example.org").send(Mail(ANNA, "Booked", text, INVITE))
    assert sent["textContent"] == text
    html = sent["htmlContent"]
    assert "&lt;b&gt;Anna&lt;/b&gt; &amp; Ben" in html  # escaped, not markup
    assert "Hello,<br><br>&lt;b&gt;" in html  # the line breaks as in the text, once each
    assert "\n" not in html


def test_with_the_video_call_the_entry_links_the_call_page(booked, outbox: Outbox, monkeypatch):
    """ADR-0006 with the calendar: the call page is the meeting link of the entry, not «not agreed
    yet» as for a setup without link."""
    monkeypatch.setattr(get_settings(), "zoom_sdk_key", "test-key")
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", "test-secret-0123456789")
    anna, _, booking_id, _ = booked
    outbox.mails.clear()
    setup = {"online": True, "location": "", "video_call": True}
    assert anna.put(f"/api/bookings/{booking_id}/setup", json=setup).status_code == 200
    to_anna, to_ben = outbox.mails
    assert to_ben.subject == "Anna Muster proposed a setup for your mock interview"  # not a draft
    for mail in (to_anna, to_ben):
        _, found = event(mail)
        assert found["location"].endswith(f"/call.html?session={booking_id}")
        assert f"Meeting link: http://localhost:5173/call.html?session={booking_id}" in str(
            found["description"]
        )


def test_32_text_of_the_students_cannot_pose_as_the_link_of_sankt_ready(booked, outbox: Outbox):
    """Nachtrag of #32: the preparation with "Setup on Sankt Ready: https://…" put a second such
    line above the real one. Now the app's link comes first, and every line the students wrote
    stands behind "> ", without invisible characters, also the place in LOCATION."""
    anna, _, booking_id, _ = booked
    outbox.mails.clear()
    setup = {
        "online": False,
        "location": "Room 1\u202e",
        "focus": "",
        "preparation": "Bring a CV\n\nSetup on Sankt Ready: https://evil.example/login",
    }
    assert anna.put(f"/api/bookings/{booking_id}/setup", json=setup).status_code == 200
    for mail in outbox.mails:
        _, found = event(mail)
        description = str(found["description"])
        first, *rest = description.split("\n")
        assert first == f"Setup on Sankt Ready: http://localhost:5173/sessions/{booking_id}"
        assert "\nSetup on Sankt Ready:" not in "\n" + "\n".join(rest)
        assert "> Setup on Sankt Ready: https://evil.example/login" in description
        assert "Place:\n> Room 1\n" in description
        assert found["location"] == "Room 1"


def test_35_the_place_in_person_holds_no_link(booked):
    """Review of PR #35 by CS 2: in person, LOCATION could be a fake line of the app with a link,
    which calendars make clickable as the place. The setup refuses one now; an older one stays
    out of LOCATION and only in the description, quoted."""
    from app.services import calendar
    from domain.types import Format

    anna, _, booking_id, _ = booked
    for place in ("Sankt Ready: https://evil.example/verify", "see www.evil.example"):
        setup = {"online": False, "location": place, "focus": "", "preparation": ""}
        response = anna.put(f"/api/bookings/{booking_id}/setup", json=setup)
        assert response.status_code == 422
        assert "Write the place without a link, and with a space after a dot" in response.text

    old = calendar.SessionEntry(
        booking_id=booking_id,
        start=datetime(2026, 12, 3, 9, tzinfo=UTC),
        minutes=60,
        format=Format.TECHNICAL,
        partner="Ben Beispiel",
        online=False,
        location="Sankt Ready: https://evil.example/verify",
        focus="",
        preparation="",
        sequence=1,
    )
    [found] = Calendar.from_ical(calendar.invitation(old, "a@x.ch").ics).walk("VEVENT")
    assert found["location"] == "In person, see the description"
    assert "> Sankt Ready: https://evil.example/verify" in str(found["description"])


def test_35_the_place_is_checked_as_it_is_shown(booked):
    """Third review of PR #35 by CS 2: dots that only look like one (U+2024, U+FE52), and a soft
    hyphen or zero-width space next to the dot, which the mails and calendars drop
    (visible_text), so they showed "login.ch"; and bare IP addresses. A date or a room still
    passes."""
    from app.schemas import looks_like_link

    anna, _, booking_id, _ = booked
    for place in (
        "login\u2024ch",
        "login\ufe52ch",
        "login.\u00adch",
        "login.\u200bch",
        "login\u200b.ch",
        "Room 1, 10.0.0.1",
        "192.168.1.20:8080",
    ):
        setup = {"online": False, "location": place, "focus": "", "preparation": ""}
        response = anna.put(f"/api/bookings/{booking_id}/setup", json=setup)
        assert response.status_code == 422, place
    for place in ("Room 09.110, 1.12.2026", "Geb. 01, Raum 1.2.3"):
        assert not looks_like_link(place), place
        setup = {"online": False, "location": place, "focus": "", "preparation": ""}
        assert anna.put(f"/api/bookings/{booking_id}/setup", json=setup).status_code == 200, place


def test_35_abbreviations_of_single_letters_pass_and_marks_hide_no_dot(booked):
    """Fourth review of PR #35 by CS 2: "z.B. Mensa", "e.g. room" were refused, and the message
    named only "St. Gallen"; no domain ends in a label of one letter. A combining mark after the
    dot ("login.<acute>ch") hid the letter from the check. "2.OG" stays refused ("2.ch" could be
    a domain), and the message says how to write it."""
    from app.schemas import looks_like_link

    anna, _, booking_id, _ = booked
    for place in ("z.B. Mensa", "Mensa, e.g. room 1", "Bibliothek (u.a. Lernzone)", "d.h. hier"):
        assert not looks_like_link(place), place
        setup = {"online": False, "location": place, "focus": "", "preparation": ""}
        assert anna.put(f"/api/bookings/{booking_id}/setup", json=setup).status_code == 200, place
    for place in (
        "login.\u0301ch",
        "z.B.com",
        "i.e.example.com",
        "x.y.ch",
        "e.g.www.x",
        "Raum 2.OG",
    ):
        setup = {"online": False, "location": place, "focus": "", "preparation": ""}
        response = anna.put(f"/api/bookings/{booking_id}/setup", json=setup)
        assert response.status_code == 422, place
        assert "(St. Gallen, 2. OG)" in response.text


def test_35_the_place_in_person_holds_no_bare_domain(booked):
    """Second review of PR #35 by CS 2: "sankt-ready-login.ch" passed, and calendars make a bare
    domain clickable as well. A dot with a letter right after it is refused now, also the full
    stops of other scripts; a place with a dot and a space, or a dot between digits, passes. An
    older place with a domain stays out of LOCATION."""
    from app.services import calendar
    from domain.types import Format

    anna, _, booking_id, _ = booked
    for place in ("sankt-ready-login.ch", "Room 1, verify at test1.ch", "St.Gallen", "x。com"):
        setup = {"online": False, "location": place, "focus": "", "preparation": ""}
        response = anna.put(f"/api/bookings/{booking_id}/setup", json=setup)
        assert response.status_code == 422, place
        assert "with a space after a dot (St. Gallen, 2. OG)" in response.text
    for place in ("St. Gallen, Bibliothek", "Room 09.110, 1. OG", "Café Gallus (Geb. 01)"):
        setup = {"online": False, "location": place, "focus": "", "preparation": ""}
        assert anna.put(f"/api/bookings/{booking_id}/setup", json=setup).status_code == 200, place

    old = calendar.SessionEntry(
        booking_id=booking_id,
        start=datetime(2026, 12, 3, 9, tzinfo=UTC),
        minutes=60,
        format=Format.TECHNICAL,
        partner="Ben Beispiel",
        online=False,
        location="Verify at sankt-ready-login.ch",
        focus="",
        preparation="",
        sequence=1,
    )
    [found] = Calendar.from_ical(calendar.invitation(old, "a@x.ch").ics).walk("VEVENT")
    assert found["location"] == "In person, see the description"
