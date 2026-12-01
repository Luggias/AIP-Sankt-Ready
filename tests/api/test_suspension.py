"""FR-28, FR-29, FR-30 in the app (CS 1): suspended_students runs BWL 3's status() on the stored
points. No stand-in any more: more than 3 points suspend for 120 days, a suspended student can
neither book nor publish and is not found (FR-29). Points come from late cancellations (FR-10)
and, once package G stores ratings, from no-show reports (FR-26, option D for mutual ones).
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from icalendar import Calendar
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models as m
from app.config import get_settings
from app.main import app
from app.services import email, jobs, rules
from domain.types import Reason
from tests.api.conftest import Outbox, sign_up
from tests.api.test_setup_deadline import quarter_hour

BEN = "ben.beispiel@student.unisg.ch"


@pytest.fixture
def pair(client: TestClient, outbox: Outbox):
    """Anna publishes, Ben books. Returns (anna, ben, ben's id)."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    return client, ben, ben.get("/api/me").json()["id"]


def publish(anna: TestClient, hours: int) -> int:
    body = {
        "start": quarter_hour(timedelta(hours=hours)).isoformat(),
        "format": "technical",
        "duration_minutes": 60,
        "online": True,
    }
    response = anna.post("/api/slots", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def move_points_back(db: Session, by: timedelta) -> None:
    for point in db.scalars(select(m.Point)):
        point.at -= by
    db.commit()


def book_and_cancel_late(anna: TestClient, ben: TestClient, hours: int) -> int:
    """Ben books Anna's slot in `hours` and cancels it: a late cancellation, 1 point (FR-10)."""
    booking = ben.post("/api/bookings", json={"slot_id": publish(anna, hours)}).json()
    assert ben.post(f"/api/bookings/{booking['id']}/cancel").json() == {"points": 1}
    return booking["id"]


def test_fr28_a_fourth_point_suspends_and_fr29_blocks_booking_and_publishing(pair, db: Session):
    anna, ben, ben_id = pair
    for hours in (3, 5, 7):
        book_and_cancel_late(anna, ben, hours)
    assert ben_id not in rules.suspended_students(db, datetime.now(UTC))  # 3 points: not yet

    book_and_cancel_late(anna, ben, 9)
    assert ben_id in rules.suspended_students(db, datetime.now(UTC))  # more than 3
    refused = ben.post("/api/bookings", json={"slot_id": publish(anna, 11)})
    assert (refused.status_code, refused.json()["detail"]) == (
        403,
        "You are suspended and cannot book.",
    )
    body = {
        "start": quarter_hour(timedelta(days=2)).isoformat(),
        "format": "technical",
        "duration_minutes": 60,
        "online": True,
    }
    assert ben.post("/api/slots", json=body).status_code == 403


def test_fr30_the_suspension_ends_after_120_days(pair, db: Session):
    anna, ben, ben_id = pair
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    move_points_back(db, timedelta(days=121))
    assert ben_id not in rules.suspended_students(db, datetime.now(UTC))
    assert ben.post("/api/bookings", json={"slot_id": publish(anna, 11)}).status_code == 201


def test_fr26_a_mutual_no_show_is_free_once(pair, db: Session):
    """Option D: Ben has 2 points from late cancellations; a no-show (2 points) would make 4. Did
    both report each other, the first such report in 120 days is free."""
    anna, ben, ben_id = pair
    book_and_cancel_late(anna, ben, 3)
    book_and_cancel_late(anna, ben, 5)
    slot_id = publish(anna, 7)
    booking = ben.post("/api/bookings", json={"slot_id": slot_id}).json()
    anna_id = anna.get("/api/me").json()["id"]
    # As package G will store it: dated at the start of the slot (here 1 day ago, so it counts).
    started = datetime.now(UTC) - timedelta(days=1)
    db.add(m.Point(student_id=ben_id, reason=Reason.NO_SHOW, booking_id=booking["id"], at=started))
    db.commit()
    now = datetime.now(UTC)
    assert ben_id in rules.suspended_students(db, now)  # 2 + 2 points

    for rater, rated in ((anna_id, ben_id), (ben_id, anna_id)):  # both report each other
        db.add(
            m.Rating(
                booking_id=booking["id"],
                rater_id=rater,
                rated_id=rated,
                submitted_at=now,
                no_show=True,
            )
        )
    db.commit()
    assert ben_id not in rules.suspended_students(db, now)


def test_students_without_recent_points_are_not_even_looked_at(pair, db: Session, monkeypatch):
    """Only students with a point in the last 120 days can be suspended; the rest is skipped."""
    anna, ben, ben_id = pair
    book_and_cancel_late(anna, ben, 3)
    move_points_back(db, timedelta(days=121))
    asked = []
    monkeypatch.setattr(rules.ratings_blacklist, "status", lambda *a, **k: asked.append(a))
    assert rules.suspended_students(db, datetime.now(UTC)) == set()
    assert asked == []
    assert db.scalar(select(m.Point.student_id)) == ben_id


def test_fr29_future_sessions_are_cancelled_without_points_and_everyone_is_told(
    pair, db: Session, outbox: Outbox
):
    """FR-29: while suspended, the student's future bookings are cancelled without points for
    the other student, and all are told by e-mail, the suspended student with the end date."""
    anna, ben, ben_id = pair
    carla = TestClient(app)
    sign_up(carla, outbox, "carla.test@student.unisg.ch", name="Carla Test")
    bens_slot = publish(ben, 72)  # Ben's slot, booked by Carla
    as_owner = carla.post("/api/bookings", json={"slot_id": bens_slot}).json()["id"]
    annas_slot = publish(anna, 48)  # Anna's slot, booked by Ben
    as_booker = ben.post("/api/bookings", json={"slot_id": annas_slot}).json()["id"]
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    outbox.mails.clear()

    now = datetime.now(UTC)
    assert jobs.suspension_cancellations(db, now, outbox) == {"suspension_cancellations": 2}
    for booking_id in (as_owner, as_booker):
        booking = db.get(m.Booking, booking_id)
        db.refresh(booking)
        assert booking.status == m.BookingStatus.CANCELLED
        assert booking.cancel_reason == m.CancelReason.SUSPENSION
    assert {p.student_id for p in db.scalars(select(m.Point))} == {ben_id}  # nobody else
    assert db.get(m.Slot, bens_slot).deleted_at is not None  # withdrawn
    assert db.get(m.Slot, annas_slot).deleted_at is None  # Anna's slot is free again
    assert [s["booked"] for s in anna.get("/api/slots/mine").json() if s["id"] == annas_slot] == [
        False
    ]

    mails = {}
    for mail in outbox.mails:
        mails.setdefault(mail.to, []).append(mail.text)
    [to_anna] = mails["anna.muster@student.unisg.ch"]
    [to_carla] = mails["carla.test@student.unisg.ch"]
    [to_ben] = mails[BEN]  # #32: one mail with both sessions, not one per session
    until = rules.suspensions(db, now)[ben_id]
    assert f"suspended until {email._when(until)}" in to_ben.replace("\n", " ")
    for start, partner in ((72, "Carla Test"), (48, "Anna Muster")):
        slot = db.get(m.Slot, bens_slot if start == 72 else annas_slot)
        assert f"- {email._when(slot.start)} (Zurich time), with {partner}" in to_ben
    for text in (to_anna, to_carla):
        assert "Ben Beispiel can no longer take part. Nobody gets points" in text
        assert "suspend" not in text  # a suspension is nobody else's business
    assert "slot is open again" in to_anna
    assert "book another slot" in to_carla

    assert jobs.suspension_cancellations(db, now, outbox)["suspension_cancellations"] == 0


def test_fr29_a_session_that_has_started_is_left_alone(pair, db: Session, outbox: Outbox):
    anna, ben, ben_id = pair
    annas_slot = publish(anna, 48)
    booking = ben.post("/api/bookings", json={"slot_id": annas_slot}).json()["id"]
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    db.get(m.Slot, annas_slot).start = datetime.now(UTC) - timedelta(minutes=10)
    db.commit()
    jobs.suspension_cancellations(db, datetime.now(UTC), outbox)
    assert db.get(m.Booking, booking).status == m.BookingStatus.ACTIVE


def test_fr29_runs_in_the_tick(client: TestClient):
    secret = get_settings().tick_secret
    counts = client.post("/internal/tick", headers={"X-Tick-Secret": secret}).json()
    assert counts["suspension_cancellations"] == 0


def test_fr29_the_cancellation_also_removes_the_calendar_entries(pair, db: Session, outbox: Outbox):
    """FR-37 for FR-29: like every other cancellation, the mails remove the entries of the
    invitation, with a higher SEQUENCE than the invitation."""
    anna, ben, ben_id = pair
    annas_slot = publish(anna, 48)
    booking = ben.post("/api/bookings", json={"slot_id": annas_slot}).json()["id"]
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    outbox.mails.clear()
    jobs.suspension_cancellations(db, datetime.now(UTC), outbox)
    assert len(outbox.mails) == 2
    for mail in outbox.mails:
        assert mail.calendar is not None and mail.calendar.method == "CANCEL"
        [found] = Calendar.from_ical(mail.calendar.ics).walk("VEVENT")
        assert found["uid"].startswith(f"booking-{booking}@")
        assert found["status"] == "CANCELLED"
        assert found["sequence"] == 1  # after the invitation (0)


def test_32_the_suspended_student_gets_one_mail_and_deletes_several_entries_by_hand(
    pair, db: Session, outbox: Outbox
):
    """#32: one mail per session were 300 mails for 150 bookings in one tick. Now one mail with all
    sessions; a mail removes one entry only, so with several it names them to delete by hand. The
    partners' mails still remove their entries (FR-37)."""
    anna, ben, _ = pair
    first = ben.post("/api/bookings", json={"slot_id": publish(anna, 50)}).json()["id"]
    second = ben.post("/api/bookings", json={"slot_id": publish(anna, 74)}).json()["id"]
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    outbox.mails.clear()
    assert jobs.suspension_cancellations(db, datetime.now(UTC), outbox) == {
        "suspension_cancellations": 2
    }
    [to_ben] = [mail for mail in outbox.mails if mail.to == BEN]
    assert to_ben.subject == "Your mock interviews were cancelled"
    assert to_ben.calendar is None
    # review of PR #35 by CS 2: only the sessions from invitations are marked to delete
    assert to_ben.text.count(" *\n") == 2
    assert "* Came as an invitation by e-mail: please delete it from your calendar" in to_ben.text
    to_anna = [mail for mail in outbox.mails if mail.to != BEN]
    assert len(to_anna) == 2
    for mail, booking in zip(to_anna, (first, second), strict=True):
        [found] = Calendar.from_ical(mail.calendar.ics).walk("VEVENT")
        assert found["uid"].startswith(f"booking-{booking}@")


def test_32_a_partner_far_from_the_session_counts_on_the_session_mails(
    pair, db: Session, outbox: Outbox
):
    """#32: the partners' mails of a suspension count on mails_total; those about a session within
    48 hours must arrive (they keep the last 15 of mails_total), later ones also count on
    session_mails_total, so a suspension with many bookings cannot use up the 15."""
    from app.services import rate_limit

    anna, ben, _ = pair
    soon = publish(anna, 30)
    later = publish(anna, 74)
    for slot in (soon, later):
        assert ben.post("/api/bookings", json={"slot_id": slot}).status_code == 201
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    outbox.mails.clear()
    for _ in range(rate_limit.session_mails_total.limit):
        rate_limit.session_mails_total.hit("all")
    jobs.suspension_cancellations(db, datetime.now(UTC), outbox)
    [to_anna] = [mail for mail in outbox.mails if mail.to != BEN]
    assert email._when(db.get(m.Slot, soon).start) in to_anna.text
    assert [mail.to for mail in outbox.mails].count(BEN) == 1  # Ben's own mail must arrive too


PAIR_FULL = (
    "You can have at most 3 upcoming sessions with the same student. Book someone else or wait "
    "until one has taken place."
)


def test_35_one_account_cannot_take_all_the_slots_of_someone(pair, db: Session, outbox: Outbox):
    """#32 (agreed by CS 1, to confirm with BWL 2). Second review of PR #35 by CS 2: with 15
    sessions for both roles, one account that booked 15 slots of Anna left her unable to book
    anyone, and her other slots to everyone, for free and every week. Now at most 3 upcoming
    sessions per pair, either way round, and Anna's own bookings do not depend on her slots."""
    from app.repositories import MAX_SESSIONS_PER_PAIR, owners_not_bookable

    anna, ben, ben_id = pair
    carla = TestClient(app)
    sign_up(carla, outbox, "carla.rossi@student.unisg.ch", name="Carla Rossi")
    annas = [publish(anna, 30 + 2 * i) for i in range(5)]
    for slot in annas[:3]:
        assert ben.post("/api/bookings", json={"slot_id": slot}).status_code == 201
    assert MAX_SESSIONS_PER_PAIR == 3
    refused = ben.post("/api/bookings", json={"slot_id": annas[3]})
    assert (refused.status_code, refused.json()["detail"]) == (409, PAIR_FULL)
    anna_id = anna.get("/api/me").json()["id"]
    assert owners_not_bookable(db, ben_id, datetime.now(UTC)) == {anna_id}
    refused = anna.post("/api/bookings", json={"slot_id": publish(ben, 60)})  # the other way
    assert (refused.status_code, refused.json()["detail"]) == (409, PAIR_FULL)

    assert carla.post("/api/bookings", json={"slot_id": annas[3]}).status_code == 201
    assert anna.post("/api/bookings", json={"slot_id": publish(carla, 70)}).status_code == 201


def test_35_at_most_15_bookings_and_15_booked_own_slots_apart(
    pair, db: Session, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """#32: a suspension (FR-29) cancels every upcoming session with a mail to each partner, so
    their number is bounded: 15 that the student booked and 15 that others booked in their slots,
    30 at most (review of PR #35 by CS 2: 15 bookings and 30 booked own slots made 46 mails).
    Apart since the second round, so full own slots do not stop one's own bookings. Here with 2
    instead of 15, so the test needs few students."""
    from app import repositories

    assert (repositories.MAX_UPCOMING_BOOKINGS, repositories.MAX_BOOKED_OWN_SLOTS) == (15, 15)
    monkeypatch.setattr(repositories, "MAX_UPCOMING_BOOKINGS", 2)
    monkeypatch.setattr(repositories, "MAX_BOOKED_OWN_SLOTS", 2)
    anna, ben, ben_id = pair
    carla = TestClient(app)
    sign_up(carla, outbox, "carla.rossi@student.unisg.ch", name="Carla Rossi")
    annas = [publish(anna, 30 + 2 * i) for i in range(3)]
    carlas = [publish(carla, 60 + 2 * i) for i in range(3)]
    for slot in annas[:2]:  # Ben books 2 of Anna's slots: hers are full
        assert ben.post("/api/bookings", json={"slot_id": slot}).status_code == 201
    refused = carla.post("/api/bookings", json={"slot_id": annas[2]})
    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        "This slot is no longer available.",
    )
    anna_id = anna.get("/api/me").json()["id"]
    carla_id = carla.get("/api/me").json()["id"]
    assert anna_id in repositories.owners_not_bookable(db, carla_id, datetime.now(UTC))
    assert anna.post("/api/bookings", json={"slot_id": carlas[0]}).status_code == 201  # hers

    refused = ben.post("/api/bookings", json={"slot_id": carlas[1]})  # Ben has 2 bookings
    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        "You can have at most 15 upcoming bookings. Cancel one or wait until one has taken place.",
    )


# --- Review of PR #35 by CS 2 ---------------------------------------------------------------


def test_35_mails_of_a_suspension_over_the_budget_wait_for_a_later_tick(
    pair, db: Session, outbox: Outbox
):
    """Point 1: the bookings were cancelled first and then the mails refused, with nothing left
    to send them later; the partner learnt nothing and kept the entry. Now each mail is a
    PendingNotice until it goes out."""
    from app.services import rate_limit

    anna, ben, _ = pair
    ben.post("/api/bookings", json={"slot_id": publish(anna, 50)})
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    outbox.mails.clear()
    for _ in range(rate_limit.mails_total.limit):
        rate_limit.mails_total.hit("all")
    now = datetime.now(UTC)
    assert jobs.suspension_cancellations(db, now, outbox) == {"suspension_cancellations": 1}
    assert outbox.mails == []
    assert len(db.scalars(select(m.PendingNotice)).all()) == 2

    rate_limit.mails_total.reset()
    later = now + timedelta(minutes=10)
    assert jobs.suspension_cancellations(db, later, outbox) == {"suspension_cancellations": 0}
    assert sorted(mail.to for mail in outbox.mails) == ["anna.muster@student.unisg.ch", BEN]
    assert db.scalars(select(m.PendingNotice)).all() == []
    jobs.suspension_cancellations(db, later + timedelta(minutes=10), outbox)
    assert len(outbox.mails) == 2  # once


def test_35_a_suspension_removes_entries_on_the_limit_of_the_suspended_student(
    pair, db: Session, outbox: Outbox
):
    """Point 4: removals of FR-29 counted on removal_mails_total only, so one suspension used up
    the 40 of everyone. Now on the 15 of the suspended student as well; beyond, the partner's
    mail goes without it and says to delete the entry."""
    from app.services import rate_limit

    anna, ben, ben_id = pair
    ben.post("/api/bookings", json={"slot_id": publish(anna, 50)})
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    outbox.mails.clear()
    for _ in range(rate_limit.removal_mails_by_sender.limit):
        rate_limit.removal_mails_by_sender.hit(str(ben_id))
    removals_left = rate_limit.removal_mails_total.left("all")
    jobs.suspension_cancellations(db, datetime.now(UTC), outbox)
    [to_anna] = [mail for mail in outbox.mails if mail.to != BEN]
    assert to_anna.calendar is None
    assert email.ENTRY_LEFT in to_anna.text
    assert rate_limit.removal_mails_total.left("all") == removals_left  # the 40 of the others


def test_35_the_summary_marks_only_the_entries_from_invitations():
    """Minor point: "Please delete these sessions" stood there for the feed's sessions as well,
    which leave the calendar by themselves."""
    start = datetime(2026, 12, 3, 9, tzinfo=UTC)
    sessions = [
        email.CancelledSession("Anna Muster", start, entry=True),
        email.CancelledSession("Carla Rossi", start + timedelta(days=1), entry=False),
    ]
    mail = email.suspended_cancelled_mail(BEN, sessions, start + timedelta(days=120))
    lines = [line for line in mail.text.splitlines() if line.startswith("- ")]
    assert lines[0].endswith("with Anna Muster *")
    assert lines[1].endswith("with Carla Rossi")
    feed_only = [email.CancelledSession("Carla Rossi", start, entry=False)] * 2
    plain = email.suspended_cancelled_mail(BEN, feed_only, start + timedelta(days=120))
    assert "*" not in plain.text and "delete" not in plain.text
