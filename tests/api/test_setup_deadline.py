"""FR-12 deadline in the tick job (CS 1): remind 48 h before the start, cancel 24 h before, unless
both agreed to the setup. Bookings made less than 24 h before the start have no deadline
(Session 2, 24.11.2026). Runs BWL 2's setup_status (domain/booking_rules.py, merged with #11)
through app/services/rules.py, which has no stand-in for it any more (#72).
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.models as m
from app.config import get_settings
from app.main import app
from app.services import jobs
from tests.api.conftest import Outbox, sign_up

LINK = "https://meet.example.com/abc"


def quarter_hour(after: timedelta) -> datetime:
    start = datetime.now(UTC) + after + timedelta(minutes=15)
    return start.replace(minute=start.minute // 15 * 15, second=0, microsecond=0)


def book(client: TestClient, outbox: Outbox, after: timedelta) -> tuple[TestClient, int, datetime]:
    """Anna (client) publishes a slot starting after `after`, Ben books it.
    Returns (ben, booking id, start)."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    start = quarter_hour(after)
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = client.post("/api/slots", json=body | {"online": True}).json()
    booking = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()
    outbox.mails.clear()
    return ben, booking["id"], start


@pytest.fixture
def session(client: TestClient, outbox: Outbox):
    """A session in three days, booked now: the deadline applies."""
    ben, booking_id, start = book(client, outbox, timedelta(days=3))
    return client, ben, booking_id, start


def run(db: Session, outbox: Outbox, now: datetime) -> dict[str, int]:
    return jobs.setup_deadlines(db, now, outbox)


def remind(db: Session, outbox: Outbox, start: datetime) -> None:
    """The tick 47 hours before the start: the reminder, which must come before a cancellation."""
    assert run(db, outbox, start - timedelta(hours=47))["setup_reminders"] == 1
    outbox.mails.clear()


def test_fr12_reminder_48_hours_before_goes_to_both_once(session, db: Session, outbox: Outbox):
    anna, _, booking_id, start = session
    assert run(db, outbox, start - timedelta(hours=49))["setup_reminders"] == 0
    assert run(db, outbox, start - timedelta(hours=47))["setup_reminders"] == 1
    assert sorted(mail.to for mail in outbox.mails) == [
        "anna.muster@student.unisg.ch",
        "ben.beispiel@student.unisg.ch",
    ]
    to_anna = next(mail for mail in outbox.mails if mail.to.startswith("anna"))
    assert "with Ben Beispiel" in to_anna.text  # each mail names the partner
    assert f"/sessions/{booking_id}" in to_anna.text
    assert run(db, outbox, start - timedelta(hours=30))["setup_reminders"] == 0  # once
    assert len(outbox.mails) == 2
    assert anna.get("/api/overview").json()["upcoming"][0]["id"] == booking_id  # still on


def test_fr12_cancelled_24_hours_before_without_points(session, db: Session, outbox: Outbox):
    anna, ben, booking_id, start = session
    remind(db, outbox, start)
    counts = run(db, outbox, start - timedelta(hours=23))
    assert counts["setup_cancellations"] == 1
    booking = db.get(m.Booking, booking_id)
    db.refresh(booking)
    assert booking.status == m.BookingStatus.CANCELLED
    assert booking.cancel_reason == m.CancelReason.SETUP_TIMEOUT  # FR-12: no points
    assert db.query(m.Point).count() == 0
    assert {mail.subject for mail in outbox.mails} == {"Your mock interview was cancelled"}
    assert len(outbox.mails) == 2
    assert all("/sessions/" not in mail.text for mail in outbox.mails)  # nothing left to open
    assert anna.get("/api/overview").json()["upcoming"] == []
    assert ben.get(f"/api/bookings/{booking_id}/setup").status_code == 404
    assert run(db, outbox, start - timedelta(hours=22))["setup_cancellations"] == 0  # once


def test_fr12_agreed_by_both_is_neither_reminded_nor_cancelled(
    session, db: Session, outbox: Outbox
):
    anna, ben, booking_id, start = session
    setup = anna.put(
        f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK}
    ).json()
    ben.post(f"/api/bookings/{booking_id}/setup/agree", json={"version": setup["version"]})
    outbox.mails.clear()  # the calendar update after saving the setup (FR-37)
    for hours in (47, 23):
        assert run(db, outbox, start - timedelta(hours=hours)) == {
            "setup_reminders": 0,
            "setup_reminders_to_owner_only": 0,
            "setup_cancellations": 0,
        }
    assert outbox.mails == []


def test_fr12_agreed_by_one_is_not_enough(session, db: Session, outbox: Outbox):
    anna, _, booking_id, start = session
    anna.put(f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK})
    remind(db, outbox, start)
    assert run(db, outbox, start - timedelta(hours=23))["setup_cancellations"] == 1


def test_fr12_no_cancellation_without_a_reminder(session, db: Session, outbox: Outbox):
    """Review of PR #8: if the job did not run before the deadline (an outage, or bookings older
    than the job), nobody heard of the deadline, so the session stays."""
    _, _, booking_id, start = session
    assert run(db, outbox, start - timedelta(hours=23)) == {
        "setup_reminders": 0,
        "setup_reminders_to_owner_only": 0,
        "setup_cancellations": 0,
    }
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.ACTIVE
    assert outbox.mails == []


def test_fr12_the_pages_show_the_deadline(session):
    anna, ben, booking_id, start = session
    deadline = start - timedelta(hours=24)
    entry = anna.get("/api/overview").json()["upcoming"][0]
    assert datetime.fromisoformat(entry["agree_by"]) == deadline
    setup = ben.get(f"/api/bookings/{booking_id}/setup").json()
    assert datetime.fromisoformat(setup["agree_by"]) == deadline
    setup = anna.put(
        f"/api/bookings/{booking_id}/setup", json={"online": True, "location": LINK}
    ).json()
    assert datetime.fromisoformat(setup["agree_by"]) == deadline  # one agreement is not enough
    agreed = ben.post(f"/api/bookings/{booking_id}/setup/agree", json={"version": setup["version"]})
    assert agreed.json()["agree_by"] is None
    assert anna.get("/api/overview").json()["upcoming"][0]["agree_by"] is None


def test_fr12_no_deadline_when_booked_less_than_24_hours_before(
    client: TestClient, db: Session, outbox: Outbox
):
    """Session 2: whoever books shortly before cannot agree 24 h ahead, so nothing happens."""
    ben, booking_id, start = book(client, outbox, timedelta(hours=5))
    assert client.get("/api/overview").json()["upcoming"][0]["agree_by"] is None
    assert ben.get(f"/api/bookings/{booking_id}/setup").json()["agree_by"] is None
    assert run(db, outbox, start - timedelta(hours=1)) == {
        "setup_reminders": 0,
        "setup_reminders_to_owner_only": 0,
        "setup_cancellations": 0,
    }
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.ACTIVE


def test_fr12_runs_with_the_tick(session, client: TestClient):
    result = client.post("/internal/tick", headers={"X-Tick-Secret": get_settings().tick_secret})
    assert result.status_code == 200
    assert {"setup_reminders", "setup_cancellations", "auth_sessions"} <= result.json().keys()


def test_fr12_a_failed_mail_does_not_stop_the_job(session, db: Session):
    _, _, booking_id, start = session
    booking = db.get(m.Booking, booking_id)
    booking.setup_reminded_at = start - timedelta(hours=47)
    db.commit()

    class Broken:
        def send(self, mail):
            raise RuntimeError("provider down")

    assert jobs.setup_deadlines(db, start - timedelta(hours=23), Broken())["setup_cancellations"]
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.CANCELLED


def test_fr12_the_reminder_waits_when_the_session_mails_of_the_day_are_used_up(
    session, db: Session, outbox: Outbox
):
    """Review of PR #14 by CS 2, seventh round: these mails went out without any limit. Now
    both are counted before the booking is marked; over the cap the next tick tries again, and
    without a reminder nothing is cancelled."""
    from app.services import rate_limit

    _, _, booking_id, start = session
    for _ in range(rate_limit.session_mails_total.limit):
        rate_limit.session_mails_total.hit("all")
    assert run(db, outbox, start - timedelta(hours=47))["setup_reminders"] == 0
    assert db.get(m.Booking, booking_id).setup_reminded_at is None
    assert outbox.mails == []
    assert run(db, outbox, start - timedelta(hours=23))["setup_cancellations"] == 0
    rate_limit.session_mails_total.reset()
    assert run(db, outbox, start - timedelta(hours=46))["setup_reminders"] == 1
    assert len(outbox.mails) == 2


def test_fr12_a_cancellation_over_the_caps_goes_without_the_removal(
    session, db: Session, outbox: Outbox
):
    from app.services import rate_limit

    _, _, booking_id, start = session
    remind(db, outbox, start)
    for limiter in (rate_limit.session_mails_total, rate_limit.removal_mails_total):
        for _ in range(limiter.limit):
            limiter.hit("all")
    assert run(db, outbox, start - timedelta(hours=23))["setup_cancellations"] == 1
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.CANCELLED
    # Eighth round: the cancellation always goes out, only the removal of the entry waits for room
    assert len(outbox.mails) == 2
    assert all(mail.calendar is None for mail in outbox.mails)
    from app.services.email import ENTRY_LEFT

    assert all(ENTRY_LEFT in mail.text for mail in outbox.mails)  # #32: delete it by hand


def test_32_the_reminder_counts_on_the_bookers_limit(session, db: Session, outbox: Outbox):
    """Nachtrag of #32: a pair that books 30 slots and agrees on nothing made 60 reminders in 15 h
    and filled session_mails_total. Now per booker, like FR-9; since the review of PR #35 on a
    limit of FR-12 (deadline_mails_by_booker), with the two cancellations that may follow."""
    from app.services import rate_limit

    _, ben, booking_id, start = session
    ben_id = db.get(m.Booking, booking_id).booker_id
    assert run(db, outbox, start - timedelta(hours=46))["setup_reminders"] == 1
    assert rate_limit.deadline_mails_by_booker.left(str(ben_id)) == 16  # 2 reminders, 2 ahead


def test_35_over_the_bookers_limit_the_deadline_applies_and_only_the_owner_is_reminded(
    session, db: Session, outbox: Outbox
):
    """Third review of PR #35 by CS 2: the booker's limit lets 5 bookings a day be reminded, but
    one may have 15. The others were never reminded and so never cancelled: 8 bookings without a
    setup on one day held 3 slots until the start. Now the deadline applies to them, with their
    cancellations paid ahead; the pages show it to both. The student with the slot gets the
    reminder (fourth review: the session dropped without warning), the booker, who caused it,
    does not."""
    from app.services import rate_limit

    anna, ben, booking_id, start = session
    ben_id = str(db.get(m.Booking, booking_id).booker_id)
    for _ in range(rate_limit.deadline_mails_by_booker.limit - 3):  # 4 other bookings and a bit
        rate_limit.deadline_mails_by_booker.hit(ben_id)
    before = rate_limit.session_mails_total.left("all")
    assert run(db, outbox, start - timedelta(hours=47)) == {
        "setup_reminders": 0,
        "setup_reminders_to_owner_only": 1,
        "setup_cancellations": 0,
    }
    [reminder] = outbox.mails
    assert reminder.to == "anna.muster@student.unisg.ch"  # the slot is Anna's
    assert reminder.subject == "Agree on the setup of your mock interview"
    assert db.get(m.Booking, booking_id).setup_reminded_at is not None
    assert rate_limit.session_mails_total.left("all") == before - 3  # 1 and the 2 cancellations
    outbox.mails.clear()
    assert rate_limit.deadline_mails_by_booker.left(ben_id) == 3  # not on the booker's limit
    deadline = start - timedelta(hours=24)
    for client in (anna, ben):
        entry = client.get("/api/overview").json()["upcoming"][0]
        assert datetime.fromisoformat(entry["agree_by"]) == deadline
    assert run(db, outbox, start - timedelta(hours=23))["setup_cancellations"] == 1
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.CANCELLED
    assert len(outbox.mails) == 2  # both learn of it


def test_35_over_the_bookers_limit_and_the_budget_it_waits(session, db: Session, outbox: Outbox):
    """Without room for the cancellations either, nothing is marked: the next tick tries again,
    and a booking that was never marked keeps its session (review of PR #8)."""
    from app.services import rate_limit

    _, _, booking_id, start = session
    ben_id = str(db.get(m.Booking, booking_id).booker_id)
    for _ in range(rate_limit.deadline_mails_by_booker.limit):
        rate_limit.deadline_mails_by_booker.hit(ben_id)
    for _ in range(rate_limit.session_mails_total.limit - 1):
        rate_limit.session_mails_total.hit("all")
    assert run(db, outbox, start - timedelta(hours=47))["setup_reminders_to_owner_only"] == 0
    assert db.get(m.Booking, booking_id).setup_reminded_at is None


def test_35_reminders_to_the_owner_alone_have_a_limit_per_booker(
    session, db: Session, outbox: Outbox
):
    """Fifth review of PR #35 by CS 2: the reminders to the student with the slot alone had no
    limit per booker, so a few accounts that book each other's slots and agree on nothing took the
    30 that FR-12 keeps (3 mails a booking, 10 bookings per account). At most 5 a day per booker;
    beyond that the booking waits as when the budget is full, and no budget is touched."""
    from app.services import rate_limit

    _, _, booking_id, start = session
    ben_id = str(db.get(m.Booking, booking_id).booker_id)
    for _ in range(rate_limit.deadline_mails_by_booker.limit):
        rate_limit.deadline_mails_by_booker.hit(ben_id)
    for _ in range(rate_limit.owner_reminders_by_booker.limit):  # 5 such reminders today
        rate_limit.owner_reminders_by_booker.hit(ben_id)
    budgets = rate_limit.session_mails_total, rate_limit.mails_total
    before = [budget.left("all") for budget in budgets]
    counts = run(db, outbox, start - timedelta(hours=47))
    assert counts["setup_reminders"] == counts["setup_reminders_to_owner_only"] == 0
    assert outbox.mails == []
    assert db.get(m.Booking, booking_id).setup_reminded_at is None
    assert [budget.left("all") for budget in budgets] == before
    assert rate_limit.owner_reminders_by_booker.left("another booker") == 5  # per booker

    rate_limit.owner_reminders_by_booker.reset()  # room again, as once the 5 are a day old
    assert run(db, outbox, start - timedelta(hours=40))["setup_reminders_to_owner_only"] == 1
    assert rate_limit.owner_reminders_by_booker.left(ben_id) == 4


def test_35_a_booking_cancelled_by_a_student_gives_back_the_cancellations_paid_ahead(
    session, db: Session, outbox: Outbox
):
    """Third review of PR #35 by CS 2: the two cancellations paid with the reminder were never
    given back when the booking was cancelled otherwise, so they took room of the day for
    nothing. A student who cancels after the reminder gives them back; FR-12 cancels nothing
    then. Not on an agreement: a new setup before the start takes it back (session_mail.py)."""
    from app.services import rate_limit

    _, ben, booking_id, start = session
    remind(db, outbox, start)
    before = rate_limit.session_mails_total.left("all")
    assert ben.post(f"/api/bookings/{booking_id}/cancel").status_code == 200
    # the cancellation's own mails within 48 hours are urgent, not on the session mails
    assert rate_limit.session_mails_total.left("all") == before + 2
    assert run(db, outbox, start - timedelta(hours=23))["setup_cancellations"] == 0


def test_35_the_reminder_does_not_wait_for_the_30_of_the_booker(
    session, db: Session, outbox: Outbox
):
    """Review of PR #35 by CS 2: on the 30 of the booker, a reminder fell out of its window once
    they were used (8 bookings with invitations, or a setup saved again and again), and the
    deadline with it. The reminder has its own limit now, and the cancellations then count only
    their removals on a limit of the booker (second round)."""
    from app.services import rate_limit

    _, _, booking_id, start = session
    ben_id = db.get(m.Booking, booking_id).booker_id
    for _ in range(rate_limit.session_mails_by_sender.limit):
        rate_limit.session_mails_by_sender.hit(str(ben_id))
    remind(db, outbox, start)
    assert run(db, outbox, start - timedelta(hours=23))["setup_cancellations"] == 1
    assert len(outbox.mails) == 2
    assert rate_limit.deadline_mails_by_booker.left(str(ben_id)) == 16


def test_35_five_bookings_a_day_per_booker_get_a_deadline(db: Session, outbox: Outbox):
    """4 per booking (2 reminders, 2 cancellations): 5 a day. 4 accounts with 15 bookings each and
    no setup filled the 200 every day, for free."""
    from app.services import rate_limit

    assert rate_limit.deadline_mails_by_booker.limit // 4 == 5


def test_35_the_cancellations_of_fr12_are_paid_with_the_reminder(
    session, db: Session, outbox: Outbox
):
    """Second review of PR #35 by CS 2: the cancellations counted only on mails_total when they
    went, so 4 accounts that booked and agreed on nothing used up the 25 for urgent mails, and the
    tick's 15. Now the reminder pays them ahead, on mails_total and the 120 session mails: they go
    even on a full day and take nothing more. Their removals count on the booker's 15."""
    from app.services import rate_limit

    _, _, booking_id, start = session
    ben_id = str(db.get(m.Booking, booking_id).booker_id)
    before = rate_limit.mails_total.left("all"), rate_limit.session_mails_total.left("all")
    remind(db, outbox, start)
    after = rate_limit.mails_total.left("all"), rate_limit.session_mails_total.left("all")
    assert after == (before[0] - 4, before[1] - 4)
    for _ in range(after[0]):
        rate_limit.mails_total.hit("all")
    assert run(db, outbox, start - timedelta(hours=23))["setup_cancellations"] == 1
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.CANCELLED
    assert sorted(mail.to for mail in outbox.mails) == [
        "anna.muster@student.unisg.ch",
        "ben.beispiel@student.unisg.ch",
    ]
    assert notices(db) == []
    assert rate_limit.mails_total.left("all") == 0  # nothing counted twice
    assert rate_limit.urgent_mails_total.left("all") == 25
    assert rate_limit.removal_mails_by_sender.left(ben_id) == 13  # both entries, on the booker
    run(db, outbox, start - timedelta(hours=22))
    assert len(outbox.mails) == 2  # once


def test_35_the_deadlines_of_fr12_stay_within_the_120_session_mails(
    session, db: Session, outbox: Outbox
):
    """The 4 mails of a booking (2 reminders, 2 cancellations) fit the 120, or nothing is sent and
    no deadline set: 120 + 40 + 25 + 15 of the 200 hold (rate_limit.py)."""
    from app.services import rate_limit

    _, _, booking_id, start = session
    while rate_limit.session_mails_total.left("all") > 3:
        rate_limit.session_mails_total.hit("all")
    assert run(db, outbox, start - timedelta(hours=47))["setup_reminders"] == 0
    assert db.get(m.Booking, booking_id).setup_reminded_at is None
    rate_limit.session_mails_total.undo("all")
    assert run(db, outbox, start - timedelta(hours=46))["setup_reminders"] == 1
    assert rate_limit.session_mails_total.left("all") == 0


def notices(db: Session) -> list:
    from sqlalchemy import select

    return list(db.scalars(select(m.PendingNotice)).all())


def test_35_a_mail_that_cannot_be_built_waits_and_is_dropped_once_the_session_started(
    session, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """Second review of PR #35 by CS 2: an error while building a notice's mail stopped the tick,
    every 10 minutes. Now it is logged, the job goes on and the notice stays; once the session has
    started it is dropped, without a mail."""
    _, _, booking_id, start = session
    remind(db, outbox, start)

    def broken(*args, **kwargs):
        raise RuntimeError("template broken")

    monkeypatch.setattr(jobs, "setup_cancelled_mail", broken)
    assert run(db, outbox, start - timedelta(hours=23))["setup_cancellations"] == 1
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.CANCELLED
    assert outbox.mails == []
    assert len(notices(db)) == 2
    monkeypatch.undo()
    run(db, outbox, start + timedelta(minutes=1))
    assert outbox.mails == []
    assert notices(db) == []


def test_35_a_job_that_fails_does_not_stop_the_tick(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    """Second review of PR #35 by CS 2: the tick had no guard per job, so an error in one stopped
    all that come after it. Now it is logged, the answer names it and the others run."""

    def broken(*args):
        raise RuntimeError("job broken")

    broken.__name__ = "setup_deadlines"
    monkeypatch.setattr(jobs, "setup_deadlines", broken)
    secret = {"X-Tick-Secret": get_settings().tick_secret}
    result = client.post("/internal/tick", headers=secret)
    assert result.status_code == 200
    assert result.json()["setup_deadlines_failed"] == 1
    others = {"suspension_cancellations", "session_reminders", "auth_sessions"}
    assert others <= result.json().keys()


def test_fr12_no_reminder_and_no_deadline_once_it_is_too_late_for_one(
    session, db: Session, outbox: Outbox
):
    """Eighth round: a reminder held back by the mail limits came 10 minutes before the
    cancellation. Later than 12 h before the deadline none is sent, and the session stays."""
    from app.api.setup import agree_by

    _, _, booking_id, start = session
    assert run(db, outbox, start - timedelta(hours=35))["setup_reminders"] == 0
    assert outbox.mails == []
    booking = db.get(m.Booking, booking_id)
    slot = db.get(m.Slot, booking.slot_id)
    assert agree_by(booking, slot, False, start - timedelta(hours=35)) is None  # pages agree
    assert agree_by(booking, slot, False, start - timedelta(hours=40)) is not None
    assert run(db, outbox, start - timedelta(hours=23))["setup_cancellations"] == 0
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.ACTIVE


# --- Fourth review of PR #35 by CS 2 ---------------------------------------------------------


def test_35_students_leave_30_session_mails_for_fr12(session, db: Session, outbox: Outbox):
    """4 accounts with their 30 each filled the 120 session mails, setup_deadlines could not pay,
    and the reminders and deadlines of other bookings were dropped. Mails students cause stop at
    90 of them now."""
    from app.services import rate_limit, session_mail
    from app.services.email import Mail

    room = rate_limit.student_session_mails_total.left("all")  # 2 went for the booking
    sent = 0
    for sender in range(1000, 1004):
        for i in range(rate_limit.session_mails_by_sender.limit):
            mail = Mail(to=f"s{sender}-{i}@x.ch", subject="Your mock interview", text="...")
            sent += session_mail.send(outbox, mail, sender=sender, kind="invitation", booking_id=1)
    assert sent == room < 4 * rate_limit.session_mails_by_sender.limit
    assert rate_limit.session_mails_total.left("all") == 30
    outbox.mails.clear()
    _, _, booking_id, start = session
    assert run(db, outbox, start - timedelta(hours=47))["setup_reminders"] == 1
    assert len(outbox.mails) == 2


def test_35_the_booking_is_not_locked_while_the_reminder_is_paid(
    session, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """Counting can wait up to 5 s for the pool of the budgets; with the booking locked, saving
    its setup waited as long. The tick pays without the lock, then locks and decides again."""
    from app.services import rate_limit

    held = []
    real = rate_limit.try_hit_all

    def counting(*checks):
        held.append(db.in_transaction())
        return real(*checks)

    monkeypatch.setattr(rate_limit, "try_hit_all", counting)
    _, _, booking_id, start = session
    remind(db, outbox, start)
    assert held == [False]
    assert db.get(m.Booking, booking_id).setup_reminded_at is not None


def test_35_agreed_while_the_reminder_was_paid_it_is_given_back(
    session, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """Both agree while the tick counts the reminder without the lock: decided again under the
    lock, the booking needs no reminder, and what was paid is given back."""
    from app.services import rate_limit

    anna, ben, booking_id, start = session
    booking = db.get(m.Booking, booking_id)
    students = (booking.booker_id, db.get(m.Slot, booking.slot_id).owner_id)
    left = {
        "mails": rate_limit.mails_total.left("all"),
        "session": rate_limit.session_mails_total.left("all"),
        "booker": rate_limit.deadline_mails_by_booker.left(str(booking.booker_id)),
    }
    real = rate_limit.try_hit_all

    def agreed_meanwhile(*checks):
        paid = real(*checks)
        db.add_all(m.SetupAgreement(booking_id=booking_id, student_id=s) for s in students)
        db.commit()
        return paid

    monkeypatch.setattr(rate_limit, "try_hit_all", agreed_meanwhile)
    assert run(db, outbox, start - timedelta(hours=47))["setup_reminders"] == 0
    assert outbox.mails == []
    assert db.get(m.Booking, booking_id).setup_reminded_at is None
    assert left == {
        "mails": rate_limit.mails_total.left("all"),
        "session": rate_limit.session_mails_total.left("all"),
        "booker": rate_limit.deadline_mails_by_booker.left(str(booking.booker_id)),
    }


def test_35_a_booking_cancelled_by_a_suspension_gives_back_the_cancellations_paid_ahead(
    session, db: Session, outbox: Outbox
):
    """Like a cancellation by a student (third review): FR-29 cancels a reminded booking, FR-12
    will not, so its two cancellations paid ahead come back."""
    from app.services import rate_limit

    _, _, booking_id, start = session
    remind(db, outbox, start)
    booker = db.get(m.Booking, booking_id).booker_id
    before = rate_limit.session_mails_total.left("all")
    now = start - timedelta(hours=30)
    until = {booker: now + timedelta(days=120)}
    assert jobs.suspension_cancellations(db, now, outbox, until)["suspension_cancellations"] == 1
    # the notices within 48 hours of the start do not count on the 120 (_notice_mail)
    assert rate_limit.session_mails_total.left("all") == before + 2


def test_the_deadlines_of_fr12_are_those_of_bwl_2s_module():
    """B4 of the review of #11 by CS 1 (review of #45 by CS 2): the app kept its own copy of the
    48 and 24 hours next to SETUP_REMIND and SETUP_CANCEL in domain/booking_rules.py."""
    from app.services import rules
    from domain import booking_rules

    assert rules.REMIND_BEFORE is booking_rules.SETUP_REMIND
    assert rules.CANCEL_BEFORE is booking_rules.SETUP_CANCEL
