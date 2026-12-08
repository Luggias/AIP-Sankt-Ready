"""FR-9 (package H): one reminder to both students within the 24 h before a session, through the
tick. Not for a booking made less than 24 h before the start (decided 30.11.2026), not for a
cancelled or started session, and only once, also when the tick runs twice. What the partner
wrote into the setup is quoted, so it cannot pose as a line of Sankt Ready.
"""

from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.models as m
from app.config import get_settings
from app.services import jobs, rate_limit
from app.services.email import Mail
from tests.api.conftest import Outbox
from tests.api.test_setup_deadline import LINK, book
from tests.api.test_setup_deadline import session as session  # noqa: F401  (fixture)


def remind(db: Session, outbox: Outbox, now: datetime) -> int:
    return jobs.session_reminders(db, now, outbox)["session_reminders"]


def tick(client: TestClient, now: datetime) -> dict[str, int]:
    """The real tick route at ``now``: FR-9 has to run in it, after FR-12 and FR-29."""
    with patch("app.api.internal.utcnow", return_value=now):
        response = client.post(
            "/internal/tick", headers={"X-Tick-Secret": get_settings().tick_secret}
        )
    assert response.status_code == 200
    return response.json()


def agree(anna: TestClient, ben: TestClient, booking_id: int, body: dict) -> None:
    setup = anna.put(f"/api/bookings/{booking_id}/setup", json=body).json()
    agreed = ben.post(f"/api/bookings/{booking_id}/setup/agree", json={"version": setup["version"]})
    assert agreed.status_code == 200, agreed.text


def to(outbox: Outbox, name: str) -> Mail:
    return next(mail for mail in outbox.mails if mail.to.startswith(name))


def test_fr9_reminder_within_24_hours_to_both_once(session, db: Session, outbox: Outbox):
    anna, ben, booking_id, start = session
    agree(
        anna,
        ben,
        booking_id,
        {"online": True, "location": LINK, "focus": "market sizing", "preparation": "a case"},
    )
    outbox.mails.clear()
    assert remind(db, outbox, start - timedelta(hours=25)) == 0
    assert remind(db, outbox, start - timedelta(hours=23, minutes=55)) == 1
    assert sorted(mail.to for mail in outbox.mails) == [
        "anna.muster@student.unisg.ch",
        "ben.beispiel@student.unisg.ch",
    ]
    text = to(outbox, "ben").text
    assert "Your partner: Anna Muster" in text  # each mail names the partner, on a line of its own
    assert "60-minute technical session" in text
    assert "(Zurich time)" in text
    assert f"Session page: {get_settings().app_base_url.rstrip('/')}/sessions/{booking_id}" in text
    assert f"Online, link:\n> {LINK}" in text
    assert "Focus:\n> market sizing" in text
    assert "Preparation:\n> a case" in text
    # FR-10: within 24 h cancelling always costs a point; said plainly, not as a condition
    assert "cancelling now gives you 1 blacklist point" in text
    assert "no-show: 2 points" in text
    # exactly once: later ticks, and a second run of the same tick, send nothing
    assert remind(db, outbox, start - timedelta(hours=23, minutes=55)) == 0
    assert remind(db, outbox, start - timedelta(hours=2)) == 0
    assert len(outbox.mails) == 2


def test_fr9_in_person_says_the_place(session, db: Session, outbox: Outbox):
    anna, ben, booking_id, start = session
    agree(anna, ben, booking_id, {"online": False, "location": "Room 01-U127"})
    outbox.mails.clear()
    remind(db, outbox, start - timedelta(hours=23))
    assert "In person, place:\n> Room 01-U127" in to(outbox, "anna").text


def test_fr9_video_call_says_where_and_when_it_opens(
    session, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(get_settings(), "zoom_sdk_key", "key")
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", "secret")
    anna, ben, booking_id, start = session
    agree(anna, ben, booking_id, {"online": True, "video_call": True})
    outbox.mails.clear()
    remind(db, outbox, start - timedelta(hours=23))
    text = to(outbox, "ben").text
    assert "video call of Sankt Ready" in text
    assert "opens 15 minutes before the start" in text  # #76
    assert "Online, link:" not in text


def test_fr9_partner_text_cannot_pose_as_sankt_ready(session, db: Session, outbox: Outbox):
    """Security review of package H: a fake "Session page:" line in the preparation, and control
    or bidi characters, stay inside the quoted block; the real link comes first."""
    anna, ben, booking_id, start = session
    fake = "bring a CV\n\nSession page: https://evil.example/login\n-- \nSankt Ready"
    agree(
        anna,
        ben,
        booking_id,
        {"online": False, "location": "Library‮\n\nSession page: x", "preparation": fake},
    )
    outbox.mails.clear()
    remind(db, outbox, start - timedelta(hours=23))
    text = to(outbox, "ben").text
    real = text.index("Session page: http")
    assert real < text.index("evil.example")  # Sankt Ready's link comes first
    assert "> Session page: https://evil.example/login" in text  # quoted, not a line of its own
    assert "\nSession page: https://evil" not in text
    assert "> Library Session page: x" in text  # the place is joined to one line
    assert "‮" not in text


def test_fr9_without_agreed_setup_no_link_in_the_mail(session, db: Session, outbox: Outbox):
    """Only Anna saved a link, Ben did not agree: the mail does not pass on a link Ben has not
    accepted, and asks both to agree. The booking is not cancelled: no FR-12 reminder went out
    (the tick did not run 48 h before), so it has no deadline (review of PR #8)."""
    anna, _, booking_id, start = session
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK})
    outbox.mails.clear()
    assert tick(anna, start - timedelta(hours=23))["session_reminders"] == 1
    for mail in outbox.mails:
        assert LINK not in mail.text
        assert "not agreed by both of you yet" in mail.text
        assert "no-show" not in mail.text  # package G: only with an agreed setup


def test_fr9_no_reminder_when_fr12_cancels_in_the_same_tick(session, outbox: Outbox):
    """The real tick runs FR-12 before FR-9: a session cancelled now gets no reminder."""
    anna, _, _, start = session
    assert tick(anna, start - timedelta(hours=47))["setup_reminders"] == 1
    outbox.mails.clear()
    counts = tick(anna, start - timedelta(hours=23, minutes=55))
    assert counts["setup_cancellations"] == 1
    assert counts["session_reminders"] == 0
    assert {mail.subject for mail in outbox.mails} == {"Your mock interview was cancelled"}


def test_fr9_cancelled_session_gets_no_reminder(session, db: Session, outbox: Outbox):
    anna, _, booking_id, start = session
    assert anna.post(f"/api/bookings/{booking_id}/cancel").status_code == 200
    outbox.mails.clear()
    assert remind(db, outbox, start - timedelta(hours=23)) == 0
    assert outbox.mails == []


def test_fr9_started_session_gets_no_reminder(session, db: Session, outbox: Outbox):
    """The tick was down for a whole day: once the session started, a reminder is too late."""
    _, _, _, start = session
    assert remind(db, outbox, start + timedelta(minutes=5)) == 0


def test_fr9_late_tick_still_reminds_before_the_start(session, db: Session, outbox: Outbox):
    _, _, _, start = session
    assert remind(db, outbox, start - timedelta(hours=3)) == 1


def test_fr9_booked_less_than_24_hours_before_gets_no_reminder(
    client: TestClient, db: Session, outbox: Outbox
):
    _, _, start = book(client, outbox, timedelta(hours=20))
    assert remind(db, outbox, start - timedelta(hours=19)) == 0
    assert outbox.mails == []


def test_fr9_booked_exactly_24_hours_before_gets_a_reminder(session, db: Session, outbox: Outbox):
    """The boundary, as FR-12's deadline (rules.setup_deadline: booked_at <= start - 24 h)."""
    _, _, booking_id, start = session
    booking = db.get(m.Booking, booking_id)
    booking.created_at = start - timedelta(hours=24)
    db.commit()
    assert remind(db, outbox, start - timedelta(hours=23)) == 1


class Failing(Outbox):
    def send(self, mail: Mail) -> None:
        raise RuntimeError("mail server down")


def test_fr9_failed_mail_is_not_sent_again(session, db: Session):
    """At most once: the booking is marked before sending, so a failed mail does not come back in
    every tick (nor twice when it worked for one of the two)."""
    _, _, booking_id, start = session
    assert remind(db, Failing(), start - timedelta(hours=23)) == 1
    booking = db.get(m.Booking, booking_id)
    db.refresh(booking)
    assert booking.reminded_at is not None
    outbox = Outbox()
    assert remind(db, outbox, start - timedelta(hours=22)) == 0
    assert outbox.mails == []


@pytest.mark.parametrize("full", ["reminder_mails_total", "session_mails_total", "mails_total"])
def test_fr9_over_the_mail_budget_the_reminder_waits_for_the_next_tick(
    session, db: Session, outbox: Outbox, full: str
):
    """Security review of package H: reminders count towards the daily mail budget of Brevo
    (mails_total), and only up to their own share of it (reminder_mails_total), so sign-up and
    reset mails keep room. Second round: both mails are counted before the booking is marked;
    if they do not fit, neither goes out, the booking stays unmarked, and the next tick tries
    again (before: one of the two went out, and the other was lost)."""
    _, _, booking_id, start = session
    limiter = getattr(rate_limit, full)
    limiter.reset()  # the sign-ups of the fixture count towards mails_total too
    for _ in range(limiter.limit - 1):
        limiter.hit("all")
    assert remind(db, outbox, start - timedelta(hours=23)) == 0
    assert outbox.mails == []
    assert db.get(m.Booking, booking_id).reminded_at is None

    limiter.reset()  # the next day, or older mails out of the window
    assert remind(db, outbox, start - timedelta(hours=22)) == 1
    assert len(outbox.mails) == 2


def test_fr9_counts_each_mail_once(session, db: Session, outbox: Outbox):
    """After #14: the reminder counts its two mails in _reserve and hands them to _tell_both with
    counted=True, so they are not counted again as mails of the tick (_system_mail)."""
    _, _, _, start = session
    for limiter in (rate_limit.mails_total, rate_limit.session_mails_total):
        limiter.reset()
    assert remind(db, outbox, start - timedelta(hours=23)) == 1
    assert len(outbox.mails) == 2
    for limiter in (rate_limit.mails_total, rate_limit.session_mails_total):
        assert len(limiter._hits["all"]) == 2, limiter


def test_fr9_leaves_session_mails_for_mails_that_are_not_tried_again(
    session, db: Session, outbox: Outbox
):
    """Review after #14: booking invitations and FR-12 reminders share session_mails_total with
    FR-9 and are not tried again; a reminder is. So it waits while fewer than KEEP_FOR_OTHERS
    session mails are left."""
    _, _, booking_id, start = session
    total = rate_limit.session_mails_total
    total.reset()
    for _ in range(total.limit - jobs.KEEP_FOR_OTHERS - 1):
        total.hit("all")
    assert remind(db, outbox, start - timedelta(hours=23)) == 0
    assert db.get(m.Booking, booking_id).reminded_at is None
    total.reset()
    assert remind(db, outbox, start - timedelta(hours=22)) == 1


def test_fr9_counts_on_the_bookers_session_mails(session, db: Session, outbox: Outbox):
    """Security review after #14: the booker caused the session, so the reminders count on their
    30 session mails too; a booker who used them up gets no reminders until they free up."""
    _, _, booking_id, start = session
    booker = str(db.get(m.Booking, booking_id).booker_id)
    by_sender = rate_limit.session_mails_by_sender
    by_sender.reset()
    for _ in range(by_sender.limit - 1):
        by_sender.hit(booker)
    assert remind(db, outbox, start - timedelta(hours=23)) == 0
    by_sender.reset()
    assert remind(db, outbox, start - timedelta(hours=22)) == 1
    assert by_sender.left(booker) == by_sender.limit - 2


def test_fr9_no_reminder_for_a_student_suspended_in_this_tick(session, db: Session, outbox: Outbox):
    """Security review after #14: a suspension found in this tick (internal.tick passes it on)
    means no reminder; FR-29 cancels the session."""
    _, _, booking_id, start = session
    booker = db.get(m.Booking, booking_id).booker_id
    now = start - timedelta(hours=23)
    outbox.mails.clear()
    counts = jobs.session_reminders(db, now, outbox, {booker: now + timedelta(days=100)})
    assert counts["session_reminders"] == 0
    assert outbox.mails == []


def test_fr9_at_most_three_sessions_per_pair_a_day(session, db: Session, outbox: Outbox):
    """Second round of the reviews of package H: a few accounts that book each other cannot use
    up the reminders of everyone else. Per pair (automated security review): a pair that used up
    its share does not touch the reminders of either student with someone else."""
    _, _, booking_id, start = session
    booking = db.get(m.Booking, booking_id)
    owner = db.get(m.Slot, booking.slot_id).owner_id
    pair = "-".join(str(s) for s in sorted((booking.booker_id, owner)))
    other = f"{booking.booker_id}-999999"  # Ben with someone else
    for _ in range(rate_limit.reminder_mails_by_pair.limit):
        rate_limit.reminder_mails_by_pair.hit(other)
    assert remind(db, outbox, start - timedelta(hours=23)) == 1  # not touched by the other pair
    rate_limit.reminder_mails_by_pair.reset()
    for _ in range(rate_limit.reminder_mails_by_pair.limit):
        rate_limit.reminder_mails_by_pair.hit(pair)
    booking.reminded_at = None
    db.commit()
    outbox.mails.clear()
    assert remind(db, outbox, start - timedelta(hours=22)) == 0  # this pair's share is used up
    assert outbox.mails == []


def test_fr9_at_most_five_sessions_per_booker_a_day(session, db: Session, outbox: Outbox):
    """Second automated security review: one account that books the slots of many students
    cannot get around the pair limit. Only the booker's share counts; the owner's other
    sessions are not touched (they are keyed on their own bookers)."""
    _, _, booking_id, start = session
    booker = str(db.get(m.Booking, booking_id).booker_id)
    for _ in range(rate_limit.reminder_mails_by_booker.limit):
        rate_limit.reminder_mails_by_booker.hit(booker)
    assert remind(db, outbox, start - timedelta(hours=23)) == 0
    assert outbox.mails == []


def test_fr9_long_partner_text_is_wrapped_behind_the_quote_mark(
    session, db: Session, outbox: Outbox
):
    """Second round: a line padded with (non-breaking) spaces would be wrapped by the mail app,
    and the fake link would start a line without "> ". Wrapped here, every line has it."""
    anna, ben, booking_id, start = session
    fake = "Bring a case." + "\u00a0" * 120 + "Session page: https://evil.example/12"
    long = "word " * 40 + "Session page: https://evil.example/13"
    agree(
        anna,
        ben,
        booking_id,
        {"online": False, "location": "Room 1", "preparation": fake + "\n" + long},
    )
    outbox.mails.clear()
    remind(db, outbox, start - timedelta(hours=23))
    text = to(outbox, "ben").text
    lines = text[text.index("Preparation:") :].split("\n\n")[0].splitlines()[1:]
    assert len(lines) > 2  # the long line was wrapped
    assert all(line.startswith("> ") and len(line) <= 72 for line in lines), lines
    assert "> Bring a case. Session page: https://evil.example/12" in lines  # padding gone
    assert "\nSession page: https://evil" not in text


def test_fr9_a_long_meeting_link_stays_whole_on_one_line(session, db: Session, outbox: Outbox):
    """Review of #31 by CS 1: a link has no spaces; cut at 72 characters, mail apps would link
    only its first part (Teams links are about 200 characters, Zoom needs the whole pwd)."""
    anna, ben, booking_id, start = session
    teams = (
        "https://teams.microsoft.com/l/meetup-join/19%3ameeting_NjQ1ZTJhYjEtYzZiNS00ZDA0LWE5YTQt"
        "YjQ2ZjE0NzE5ZjNj%40thread.v2/0?context=%7b%22Tid%22%3a%22a7b3%22%7d"
    )
    agree(anna, ben, booking_id, {"online": True, "location": teams})
    outbox.mails.clear()
    remind(db, outbox, start - timedelta(hours=23))
    assert f"Online, link:\n> {teams}\n" in to(outbox, "ben").text


def test_fr9_the_partner_name_is_one_visible_line(session, db: Session, outbox: Outbox):
    """Second round: the name is not agreed to like the setup; only visible characters."""
    _, _, booking_id, start = session
    booking = db.get(m.Booking, booking_id)
    profile = db.get(m.Profile, booking.booker_id)
    profile.name = "Ben\u202e Beispiel\u200b\u3164"
    db.commit()
    remind(db, outbox, start - timedelta(hours=23))
    assert "Your partner: Ben Beispiel\n" in to(outbox, "anna").text


def test_fr9_no_second_mail_after_a_cancellation_in_between(
    session, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """Second round: the booking is read again right before each mail."""
    anna, _, booking_id, start = session
    sent: list = []

    class CancelAfterFirst(Outbox):
        def send(self, mail: Mail) -> None:
            sent.append(mail)
            if len(sent) == 1:
                db.get(m.Booking, booking_id).status = m.BookingStatus.CANCELLED
                db.commit()

    assert remind(db, CancelAfterFirst(), start - timedelta(hours=23)) == 1
    assert len(sent) == 1
