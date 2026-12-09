"""#54 (weekly of 2.12.2026): propose a new time or to cancel, and end a session early (CS 1).

Accepting a new time moves the session, both calendar entries and the deadline of FR-12;
declining or no answer leaves it as it is; overlaps are refused. A cancellation both agree to
gives no point, also shortly before the start. Ended early, the call gives no token any more, and
the session is past for both. Runs BWL 2's rules (domain/booking_rules.py) through
app/services/rules.py.
"""

from datetime import UTC, datetime, timedelta
from itertools import product
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from icalendar import Calendar
from sqlalchemy import select, update
from sqlalchemy.orm import Session

import app.models as m
from app import repositories
from app.api import bookings, session_changes, setup
from app.config import get_settings
from app.main import app
from app.services import email, jobs, rate_limit, rules
from domain import booking_rules
from domain.types import Booking, Format, Reason, Slot
from tests.api.conftest import Outbox, sign_up
from tests.api.test_setup_deadline import quarter_hour

ANNA = "anna.muster@student.unisg.ch"
BEN = "ben.beispiel@student.unisg.ch"
CARLA = "carla.test@student.unisg.ch"
CALL = {"focus": "", "online": True, "location": "", "video_call": True, "preparation": ""}
# #53: the performance is the mean of the feedback sheet (here 2); "presence" is in every sheet
GOOD = {
    "punctuality": 5,
    "engagement": 4,
    "preparation": 3,
    "feedback": "Ok",
    "track": "consulting",
    "sub_feedback": {"presence": {"score": 2}},
}
TEAMS = CALL | {"video_call": False, "location": "https://teams.microsoft.com/l/meetup-join/x"}


def at_13(days: int) -> datetime:
    """13:00 UTC in ``days`` days: far from midnight, so a day more or less stays a whole day."""
    return (datetime.now(UTC) + timedelta(days=days)).replace(
        hour=13, minute=0, second=0, microsecond=0
    )


def publish(client: TestClient, start: datetime, minutes: int = 60) -> int:
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": minutes}
    response = client.post("/api/slots", json=body | {"online": True})
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def booked(client: TestClient, outbox: Outbox):
    """Anna's slot in three days at 13:00 UTC, booked by Ben; both have its calendar entry."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = at_13(3)
    booking = ben.post("/api/bookings", json={"slot_id": publish(client, start)}).json()
    outbox.mails.clear()
    return client, ben, booking["id"], start


def url(booking_id: int, path: str = "") -> str:
    return f"/api/bookings/{booking_id}/proposal{path}"


def propose(client: TestClient, booking_id: int, start: datetime | None = None, kind="time"):
    body = {"kind": kind} | ({"start": start.isoformat()} if start else {})
    return client.post(url(booking_id), json=body)


def accept(client: TestClient, booking_id: int, proposal: dict):
    return client.post(url(booking_id, "/accept"), json={"created_at": proposal["created_at"]})


def drop(client: TestClient, booking_id: int, proposal: dict):
    return client.delete(url(booking_id), params={"created_at": proposal["created_at"]})


def setup_of(client: TestClient, booking_id: int) -> dict:
    return client.get(f"/api/bookings/{booking_id}/setup").json()


def flat(text: str) -> str:
    """A mail text without its line breaks: the mails of #54 are wrapped at 72."""
    return " ".join(text.split())


def event(mail):
    [found] = Calendar.from_ical(mail.calendar.ics).walk("VEVENT")
    return found


def at(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    """Let the routes of #54 and the session page see ``now`` as the current time."""
    monkeypatch.setattr(session_changes, "utcnow", lambda: now)
    monkeypatch.setattr(setup, "utcnow", lambda: now)


# --- a new time --------------------------------------------------------------------------------


def test_accepting_a_new_time_moves_the_session_and_both_calendar_entries(
    booked, db: Session, outbox: Outbox
):
    anna, ben, booking_id, start = booked
    later = start + timedelta(days=1, hours=2)
    response = propose(ben, booking_id, later)
    assert response.status_code == 200, response.text
    mine = response.json()["proposal"]
    assert (mine["kind"], mine["by_me"]) == ("time", True)
    assert datetime.fromisoformat(mine["start"]) == later
    assert datetime.fromisoformat(mine["expires_at"]) == start  # the earlier of the two

    seen = setup_of(anna, booking_id)["proposal"]
    assert (seen["by_me"], seen["created_at"]) == (False, mine["created_at"])
    [asked] = outbox.mails  # only the partner, without a calendar part: nothing changed yet
    assert asked.to == ANNA
    assert asked.subject == "Ben Beispiel proposes a new time for your mock interview"
    assert f"/sessions/{booking_id}" in asked.text
    assert asked.calendar is None
    outbox.mails.clear()

    moved = accept(anna, booking_id, seen)
    assert moved.status_code == 200, moved.text
    assert moved.json()["cancelled"] is False
    page = moved.json()["setup"]
    assert datetime.fromisoformat(page["start"]) == later
    assert page["proposal"] is None

    booking = db.get(m.Booking, booking_id)
    slot_id = booking.slot_id
    db.refresh(booking)
    assert booking.slot_id == slot_id  # nobody booked the slot before: it moves itself
    assert db.get(m.Slot, booking.slot_id).start == later
    assert db.scalar(select(m.SessionProposal)) is None
    to_ben, to_anna = outbox.mails  # the one who proposed first
    assert (to_ben.to, to_anna.to) == (BEN, ANNA)
    assert to_ben.subject == "Anna Muster accepted the new time"
    assert to_anna.subject == "Your mock interview was moved"
    for mail in (to_ben, to_anna):  # FR-37: the same entry, at the new time, in a newer version
        assert mail.calendar.method == "REQUEST"
        found = event(mail)
        assert found["uid"] == f"booking-{booking_id}@localhost"
        assert found.decoded("dtstart") == later
        assert found.decoded("dtend") == later + timedelta(minutes=60)
        assert found["sequence"] == 1
        assert email.NO_ANSWER in " ".join(mail.text.split())  # #47: an update can be declined
        assert email.NO_ANSWER in str(found["description"])
        assert "Teams" not in mail.text  # no Teams meeting in this setup
    [upcoming] = ben.get("/api/overview").json()["upcoming"]
    assert datetime.fromisoformat(upcoming["start"]) == later


def test_the_mail_of_a_new_time_is_wrapped_like_the_setup_mail(monkeypatch):
    """#47 for the update of #54: wrapped at 72 like setup_changed_mail, also with a long double
    name, and with a calendar entry the sentence that no answer is needed. Wrapping changes only
    line breaks inside a paragraph; the link to the partner stays on its own line."""
    old, new = datetime(2026, 12, 10, 9, tzinfo=UTC), datetime(2026, 12, 11, 14, tzinfo=UTC)
    link = "https://sanktready.ch/sessions/12"
    cal = email.CalendarPart("REQUEST", "x")

    def mails(name: str) -> list:  # by_me first, each with and without a calendar entry
        return [
            email.session_moved_mail("a@b.ch", name, old, new, link, by_me, calendar)
            for by_me, calendar in product((True, False), (cal, None))
        ]

    for name in ("Anna", "Anna-Maria Müller-Lüdenscheidt"):
        wrapped = mails(name)
        with monkeypatch.context() as patch:
            patch.setattr(email, "_wrap", lambda text: text)
            unwrapped = mails(name)
        for mail, before in zip(wrapped, unwrapped, strict=True):
            assert all(len(line) <= 72 for line in mail.text.splitlines()), mail.text
            assert mail.text.split() == before.text.split(), mail.text  # the same words
            assert mail.text.count("\n\n") == before.text.count("\n\n"), mail.text
            assert "Müller-\n" not in mail.text and "Anna-\n" not in mail.text  # review of #33
            said = email.NO_ANSWER in " ".join(mail.text.split())
            assert said == (mail.calendar is not None), mail.text
        assert all(link not in mail.text for mail in wrapped[:2])
        assert all(link in mail.text.splitlines() for mail in wrapped[2:])


def undo_spy(monkeypatch: pytest.MonkeyPatch) -> list[tuple]:
    """What is given back to mails_total and session_mails_total, with the hour (``at``)."""
    undone: list[tuple] = []
    limiters = (("mails", rate_limit.mails_total), ("session", rate_limit.session_mails_total))
    for name, limiter in limiters:

        def undo(key, weight=1, at=None, _name=name, _undo=limiter.undo):
            undone.append((_name, key, weight, at))
            _undo(key, weight, at)

        monkeypatch.setattr(limiter, "undo", undo)
    return undone


def test_the_fr12_deadline_and_the_reminders_count_from_the_new_start(
    booked, db: Session, outbox: Outbox, monkeypatch
):
    """Reminded for the old start, moved two days later: the old deadline passes without a
    cancellation, the new one reminds again and then cancels. The deadline's mails paid ahead
    for the old start are given back (session_mail.give_back_deadline_at)."""
    anna, ben, booking_id, start = booked
    assert jobs.setup_deadlines(db, start - timedelta(hours=47), outbox)["setup_reminders"] == 1
    db.execute(update(m.Booking).values(reminded_at=start - timedelta(hours=20)))  # FR-9's as well
    db.commit()
    paid = rate_limit.session_mails_total.left("all")
    outbox.mails.clear()

    later = start + timedelta(days=2)
    proposal = propose(ben, booking_id, later).json()["proposal"]
    undone = undo_spy(monkeypatch)
    assert accept(anna, booking_id, proposal).status_code == 200
    assert len(outbox.mails) == 3  # the proposal, then the two updated entries
    assert rate_limit.session_mails_total.left("all") == paid - 3 + 2  # 2 given back
    # In memory the hour is ignored; in Postgres it decides which hour gets them back (review
    # of #61 by CS 2): the deadline of the old start, for which they were paid.
    old_deadline = start - rules.CANCEL_BEFORE
    assert undone == [("mails", "all", 2, old_deadline), ("session", "all", 2, old_deadline)]

    booking = db.get(m.Booking, booking_id)
    db.refresh(booking)
    assert (booking.setup_reminded_at, booking.reminded_at) == (None, None)
    assert datetime.fromisoformat(setup_of(anna, booking_id)["agree_by"]) == later - timedelta(
        hours=24
    )
    outbox.mails.clear()

    old_deadline = jobs.setup_deadlines(db, start - timedelta(hours=23), outbox)
    assert old_deadline["setup_cancellations"] == 0
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.ACTIVE
    assert jobs.setup_deadlines(db, later - timedelta(hours=47), outbox)["setup_reminders"] == 1
    assert email._when(later) in outbox.mails[0].text  # the reminder names the new time
    assert jobs.setup_deadlines(db, later - timedelta(hours=23), outbox)["setup_cancellations"] == 1


def test_57_moved_to_less_than_24_hours_before_the_new_start_the_setup_has_no_deadline(
    booked, db: Session, outbox: Outbox, monkeypatch
):
    """#57 (BWL 2, #63): FR-12 counts from when the session got its time, the booking or the last
    accepted new time (bookings.moved_at). Moved 20 h before the new start, BWL 2's rule gives no
    deadline, like a booking made then: the tick neither reminds nor cancels, and the pages show
    none. Moved exactly 24 h before, the deadline stays (at the moment of the move)."""
    anna, ben, booking_id, start = booked
    assert db.get(m.Booking, booking_id).moved_at is None

    def move(now: datetime, new_start: datetime) -> m.Booking:
        at(monkeypatch, now)
        proposal = propose(ben, booking_id, new_start).json()["proposal"]
        assert accept(anna, booking_id, proposal).status_code == 200
        db.expire_all()
        booking = db.get(m.Booking, booking_id)
        assert booking.moved_at == now
        return booking

    def decided(now: datetime) -> booking_rules.SetupStatus:
        """BWL 2's decision as the tick and the rating (repositories) see it."""
        found = jobs._decide_setup(db, booking_id, now)
        db.rollback()  # release the lock
        assert found is not None
        booking, slot, decision = found
        domain = repositories.to_domain_booking(db, booking, slot)
        assert domain.moved_at == booking.moved_at
        assert rules.setup_status(domain, now) == decision
        return decision

    moved = start - timedelta(hours=40)
    sooner = moved + timedelta(hours=20)
    booking = move(moved, sooner)
    assert setup_of(anna, booking_id)["agree_by"] is None
    slot = db.get(m.Slot, booking.slot_id)
    assert rules.setup_deadline(booking.created_at, slot.start, booking.moved_at) is None
    tick = sooner - timedelta(hours=1)  # past 24 h before the new start
    assert decided(tick) == booking_rules.SetupStatus.PENDING  # without moved_at: CANCEL
    assert jobs.setup_deadlines(db, tick, outbox) == {
        "setup_reminders": 0,
        "setup_reminders_to_owner_only": 0,
        "setup_cancellations": 0,
    }
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.ACTIVE

    again = moved + timedelta(hours=1)
    exactly = again + rules.CANCEL_BEFORE
    booking = move(again, exactly)
    slot = db.get(m.Slot, booking.slot_id)
    assert rules.setup_deadline(booking.created_at, slot.start, booking.moved_at) == again
    assert decided(exactly - timedelta(hours=1)) == booking_rules.SetupStatus.CANCEL


@pytest.mark.parametrize(
    ("booked", "moved", "deadline"),
    [
        (72, None, True),  # booked three days ahead, never moved
        (20, None, False),  # booked shortly before (Session 2)
        (72, 20, False),  # moved to 20 h before the new start (#57)
        (72, 24, True),  # moved exactly 24 h before: the deadline stays
        # booked shortly before the old start, moved three days ahead: booked_at alone already gives
        # the deadline, as both count from the new start and a move can only take one away
        (73, 72, True),
    ],
)
def test_57_the_pages_show_the_deadline_of_bwl_2s_rule(
    booked: int, moved: int | None, deadline: bool
):
    """rules.setup_deadline (the pages and mails) and BWL 2's setup_status (the tick) agree on the
    deadline, also after a move. Hours before the current start."""
    start = datetime(2026, 12, 20, 13, tzinfo=UTC)
    booked_at = start - timedelta(hours=booked)
    moved_at = None if moved is None else start - timedelta(hours=moved)
    slot = Slot(1, 10, start, timedelta(minutes=60), Format.TECHNICAL, True, True)
    booking = Booking(1, slot, 20, frozenset(), booked_at, moved_at)
    late = start - timedelta(hours=1)
    status = booking_rules.SetupStatus.CANCEL if deadline else booking_rules.SetupStatus.PENDING

    shown = rules.setup_deadline(booked_at, start, moved_at)
    assert shown == (start - rules.CANCEL_BEFORE if deadline else None)
    assert booking_rules.setup_status(booking, late) == status


def test_declining_withdrawing_or_no_answer_leave_the_session_as_it_is(
    booked, db: Session, outbox: Outbox, monkeypatch
):
    anna, ben, booking_id, start = booked
    slot_id = db.get(m.Booking, booking_id).slot_id

    proposal = propose(ben, booking_id, start + timedelta(days=1)).json()["proposal"]
    outbox.mails.clear()
    declined = drop(anna, booking_id, proposal)
    assert declined.status_code == 200
    assert declined.json()["proposal"] is None
    assert setup_of(ben, booking_id)["proposal"] is None
    # feedback of Lukas (8.12.2026): Ben learns of the decline; before, it was simply gone
    (mail,) = outbox.mails
    assert mail.to == BEN
    assert mail.subject == "Anna Muster declined your proposal for your mock interview"
    assert "The session stays as it is" in " ".join(mail.text.split())  # wherever the line breaks
    assert f"/sessions/{booking_id}" in mail.text
    assert accept(anna, booking_id, proposal).status_code == 409

    proposal = propose(ben, booking_id, start + timedelta(days=1)).json()["proposal"]
    outbox.mails.clear()
    assert drop(ben, booking_id, proposal).json()["proposal"] is None  # withdrawn
    assert outbox.mails == []  # his own: nobody to tell

    # Earlier than now: it lapses at its own start, before the session's
    earlier = start - timedelta(days=1)
    proposal = propose(ben, booking_id, earlier).json()["proposal"]
    assert datetime.fromisoformat(proposal["expires_at"]) == earlier
    at(monkeypatch, earlier + timedelta(minutes=1))
    assert setup_of(anna, booking_id)["proposal"] is None
    lapsed = accept(anna, booking_id, proposal)
    assert (lapsed.status_code, lapsed.json()["detail"]) == (409, session_changes.GONE)

    db.expire_all()
    assert db.get(m.Slot, slot_id).start == start
    assert db.get(m.Booking, booking_id).calendar_sequence == 0


def test_the_overview_shows_the_open_proposal_to_both(booked, outbox: Outbox, monkeypatch):
    """Feedback of Lukas (8.12.2026): after proposing to cancel, the overview said nothing about
    it; now both see it, each from their side, until it is answered or lapses."""
    anna, ben, booking_id, start = booked
    proposal = propose(ben, booking_id, kind="cancel").json()["proposal"]

    def shown(client):
        (entry,) = client.get("/api/overview").json()["upcoming"]
        return entry["proposal"] and (entry["proposal"]["kind"], entry["proposal"]["by_me"])

    assert (shown(ben), shown(anna)) == (("cancel", True), ("cancel", False))
    outbox.mails.clear()
    assert drop(anna, booking_id, proposal).status_code == 200
    assert shown(ben) is None
    (mail,) = outbox.mails
    assert mail.to == BEN and "declined your proposal to cancel your session" in mail.text

    propose(ben, booking_id, kind="cancel")
    monkeypatch.setattr(bookings, "utcnow", lambda: start + timedelta(minutes=1))  # the overview
    assert shown(anna) is None  # lapsed at the start


def test_declining_or_withdrawing_a_proposal_no_longer_open_is_409_as_accepting_it(
    booked, monkeypatch
):
    """Review of #62 by CS 2, here as for A12's changes: 200 said the answer went through, and the
    page dropped the card without a word. An answer to a proposal no longer open is 409 with GONE:
    withdrawn after it was accepted, declined or withdrawn again after it was withdrawn, and both
    after it lapsed at the start. After an agreed cancellation the session is gone: 404, as its page
    (review of #69 by CS 2)."""
    anna, ben, booking_id, start = booked
    gone = (409, session_changes.GONE)

    def answer(response) -> tuple[int, str]:
        return response.status_code, response.json()["detail"]

    moved = start + timedelta(days=1)
    proposal = propose(ben, booking_id, moved).json()["proposal"]
    assert accept(anna, booking_id, proposal).status_code == 200
    assert answer(drop(ben, booking_id, proposal)) == gone  # withdrawn after it was accepted

    proposal = propose(anna, booking_id, kind="cancel").json()["proposal"]
    assert drop(anna, booking_id, proposal).status_code == 200  # withdrawn
    assert answer(drop(ben, booking_id, proposal)) == gone  # declined after that
    assert answer(drop(anna, booking_id, proposal)) == gone  # withdrawn again
    assert answer(accept(ben, booking_id, proposal)) == gone  # as before

    proposal = propose(ben, booking_id, kind="cancel").json()["proposal"]
    with monkeypatch.context() as later:
        at(later, moved + timedelta(minutes=1))  # it lapsed at the start
        assert answer(drop(anna, booking_id, proposal)) == gone
        assert answer(drop(ben, booking_id, proposal)) == gone

    assert accept(anna, booking_id, proposal).json()["cancelled"]  # both agreed: cancelled
    for client in (ben, anna):
        assert answer(drop(client, booking_id, proposal)) == (404, "Session not found.")
        assert client.get(f"/api/bookings/{booking_id}/setup").status_code == 404


def test_a_new_proposal_replaces_the_old_and_only_the_version_seen_is_accepted(booked, db: Session):
    anna, ben, booking_id, start = booked
    old = propose(anna, booking_id, kind="cancel").json()["proposal"]
    new = propose(ben, booking_id, start + timedelta(days=1)).json()["proposal"]
    assert len(db.scalars(select(m.SessionProposal)).all()) == 1
    assert setup_of(anna, booking_id)["proposal"]["kind"] == "time"

    stale = accept(anna, booking_id, old)
    assert (stale.status_code, stale.json()["detail"]) == (409, session_changes.CHANGED)
    assert drop(anna, booking_id, old).status_code == 409  # nor declined
    own = accept(ben, booking_id, new)
    assert (own.status_code, own.json()["detail"]) == (
        409,
        "Your partner has to accept your proposal.",
    )
    assert accept(anna, booking_id, new).status_code == 200


def test_overlaps_with_other_slots_or_sessions_of_both_are_refused(
    booked, db: Session, outbox: Outbox
):
    anna, ben, booking_id, start = booked
    anna_free = start + timedelta(days=1)
    publish(anna, anna_free)
    refused = propose(ben, booking_id, anna_free)
    assert (refused.status_code, refused.json()["detail"]) == (409, session_changes.PARTNER_BUSY)
    own = propose(anna, booking_id, anna_free + timedelta(minutes=30))
    assert (own.status_code, own.json()["detail"]) == (409, "This overlaps with one of your slots.")

    # Ben booked a session with Carla, and has a free slot of his own: both count
    carla = TestClient(app)
    sign_up(carla, outbox, CARLA, name="Carla Test")
    with_carla = start + timedelta(days=2)
    carla_slot = publish(carla, with_carla)
    assert ben.post("/api/bookings", json={"slot_id": carla_slot}).status_code == 201
    assert propose(anna, booking_id, with_carla).json()["detail"] == session_changes.PARTNER_BUSY
    ben_free = start + timedelta(days=4)
    publish(ben, ben_free)
    assert propose(anna, booking_id, ben_free).json()["detail"] == session_changes.PARTNER_BUSY

    # Half an hour later overlaps only the session itself: allowed
    assert propose(ben, booking_id, start + timedelta(minutes=30)).status_code == 200

    # Free when proposed, taken before it is accepted: checked again
    free = start + timedelta(days=5)
    proposal = propose(ben, booking_id, free).json()["proposal"]
    publish(anna, free + timedelta(minutes=15))
    late = accept(anna, booking_id, proposal)
    assert (late.status_code, late.json()["detail"]) == (
        409,
        "This overlaps with one of your slots.",
    )
    db.expire_all()
    assert db.get(m.Slot, db.get(m.Booking, booking_id).slot_id).start == start


@pytest.mark.parametrize(
    ("change", "detail"),
    [
        (timedelta(days=-4), "Choose a time in the future."),
        (timedelta(days=91), "Choose a time within the next 90 days."),
        (timedelta(days=1, minutes=10), "Choose a start on the quarter hour."),
        (timedelta(0), "The session already starts then. Choose another time."),
    ],
)
def test_a_new_time_follows_the_rules_of_publishing(booked, change, detail):
    anna, _, booking_id, start = booked
    response = propose(anna, booking_id, start + change)
    assert (response.status_code, response.json()["detail"]) == (422, detail)


def test_what_a_proposal_needs(booked, client: TestClient, outbox: Outbox, monkeypatch):
    anna, ben, booking_id, start = booked
    assert propose(anna, booking_id).json()["detail"] == "Choose the new start."
    with_start = propose(anna, booking_id, start + timedelta(days=1), kind="cancel")
    assert with_start.json()["detail"] == "A proposal to cancel has no start."
    assert propose(anna, booking_id, kind="later").status_code == 422
    carla = TestClient(app)
    sign_up(carla, outbox, CARLA, name="Carla Test")
    assert propose(carla, booking_id, kind="cancel").status_code == 404  # not her session
    assert TestClient(app).post(url(booking_id), json={"kind": "cancel"}).status_code == 401
    proposal = propose(anna, booking_id, kind="cancel").json()["proposal"]
    unknown = {"created_at": proposal["created_at"], "kind": "time"}  # like ProposalIn (#61)
    assert ben.post(url(booking_id, "/accept"), json=unknown).status_code == 422

    at(monkeypatch, start)
    started = propose(anna, booking_id, start + timedelta(days=1))
    assert (started.status_code, started.json()["detail"]) == (
        409,
        "This session has already started.",
    )


def test_a_suspended_student_cannot_propose_and_a_suspension_stops_the_move(
    booked, db: Session, monkeypatch
):
    anna, ben, booking_id, start = booked
    ben_id = db.get(m.Booking, booking_id).booker_id
    proposal = propose(ben, booking_id, start + timedelta(days=1)).json()["proposal"]
    monkeypatch.setattr(rules, "suspended_students", lambda db, now: {ben_id})
    refused = propose(ben, booking_id, kind="cancel")
    assert (refused.status_code, refused.json()["detail"]) == (
        403,
        "You are suspended and cannot propose changes.",
    )
    stopped = accept(anna, booking_id, proposal)  # BWL 2's can_move: nobody suspended
    assert (stopped.status_code, stopped.json()["detail"]) == (
        409,
        "This session cannot move to that time.",
    )


# --- cancelling together -----------------------------------------------------------------------


def test_an_agreed_cancellation_gives_no_point_also_2_hours_before(
    client: TestClient, db: Session, outbox: Outbox
):
    anna = client
    sign_up(anna, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = quarter_hour(timedelta(hours=2))
    booking_id = ben.post("/api/bookings", json={"slot_id": publish(anna, start)}).json()["id"]
    outbox.mails.clear()

    proposal = propose(ben, booking_id, kind="cancel").json()["proposal"]
    assert datetime.fromisoformat(proposal["expires_at"]) == start
    [asked] = outbox.mails
    assert asked.subject == "Ben Beispiel proposes to cancel your mock interview"
    assert "If you agree, it is cancelled without points for either of you." in flat(asked.text)
    # the deadline, like a proposal of a new time (review of #61 by CS 2)
    until = f"Without an answer by {email._when(start)} (Zurich time), the session stays"
    assert until in flat(asked.text)
    assert setup_of(anna, booking_id)["agreed_cancel_points"] == 0
    outbox.mails.clear()

    response = accept(anna, booking_id, setup_of(anna, booking_id)["proposal"])
    assert response.status_code == 200, response.text
    assert response.json() == {"cancelled": True, "setup": None}
    booking = db.get(m.Booking, booking_id)
    db.refresh(booking)
    assert booking.status == m.BookingStatus.CANCELLED
    assert booking.cancel_reason == m.CancelReason.AGREED
    assert booking.cancelled_by == booking.booker_id  # who proposed it
    assert list(db.scalars(select(m.Point))) == []
    assert ben.get(f"/api/bookings/{booking_id}/setup").status_code == 404

    to_ben, to_anna = outbox.mails
    assert (to_ben.to, to_anna.to) == (BEN, ANNA)
    assert "Anna Muster agreed to cancel your session" in flat(to_ben.text)
    assert "Nobody gets points for this." in flat(to_ben.text)
    assert to_anna.subject == "You cancelled your mock interview"
    assert "Your slot is open again" in to_anna.text  # the booker proposed it
    assert to_ben.calendar.method == to_anna.calendar.method == "CANCEL"  # FR-37
    assert event(to_ben)["sequence"] == event(to_anna)["sequence"] == 1  # newer than the booking
    [slot] = anna.get("/api/slots/mine").json()
    assert slot["booked"] is False


def test_an_agreed_cancellation_proposed_by_the_owner_withdraws_the_slot(
    booked, db: Session, outbox: Outbox
):
    anna, ben, booking_id, _ = booked
    propose(anna, booking_id, kind="cancel")
    outbox.mails.clear()
    assert accept(ben, booking_id, setup_of(ben, booking_id)["proposal"]).json()["cancelled"]
    assert anna.get("/api/slots/mine").json() == []
    to_anna, to_ben = outbox.mails
    assert "Ben Beispiel agreed to cancel" in to_anna.text
    assert "book another slot" in to_anna.text and "book another slot" in to_ben.text


def test_without_agreement_nothing_happens_and_the_normal_cancellation_stays(
    booked, db: Session, outbox: Outbox
):
    anna, ben, booking_id, _ = booked
    proposal = propose(ben, booking_id, kind="cancel").json()["proposal"]
    assert drop(anna, booking_id, proposal).status_code == 200
    db.expire_all()
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.ACTIVE
    assert list(db.scalars(select(m.Point))) == []
    assert ben.post(f"/api/bookings/{booking_id}/cancel").json() == {"points": 0}  # FR-10


def test_a_point_bwl2_gives_for_an_agreed_cancellation_goes_to_who_proposed_it(
    booked, db: Session, outbox: Outbox, monkeypatch
):
    """And the proposal, its mail, the page and the mails of the cancellation say so (review of
    #61 by CS 2: they said "without points" whatever the rule gave)."""
    anna, ben, booking_id, _ = booked
    monkeypatch.setattr(rules, "cancellation_points", lambda *a, **k: 1)
    propose(anna, booking_id, kind="cancel")
    [asked] = outbox.mails
    assert "Anna Muster gets 1 blacklist point for it; you get none." in flat(asked.text)
    assert "without points" not in flat(asked.text)
    assert setup_of(ben, booking_id)["agreed_cancel_points"] == 1
    assert setup_of(ben, booking_id)["proposal"]["points"] == 1
    outbox.mails.clear()
    assert accept(ben, booking_id, setup_of(ben, booking_id)["proposal"]).status_code == 200
    [point] = db.scalars(select(m.Point))
    assert point.student_id == db.get(m.Slot, db.get(m.Booking, booking_id).slot_id).owner_id
    to_anna, to_ben = outbox.mails  # who proposed it first
    assert "You get 1 blacklist point for it, as the one who proposed it." in flat(to_anna.text)
    said = "Anna Muster gets 1 blacklist point for it, as the one who proposed it."
    assert said in flat(to_ben.text)
    assert all("Nobody gets points" not in mail.text for mail in (to_anna, to_ben))


def test_the_points_of_an_agreed_cancellation_are_those_of_when_it_was_proposed(
    booked, db: Session, outbox: Outbox, monkeypatch
):
    """Approval of #61 by CS 2: if BWL 2 counts points by time (#57), the one asked could wait
    until the cancellation costs the other a point, although the proposal and its mail said none.
    The points are those of the moment it was proposed; a new proposal would count from now."""
    anna, ben, booking_id, _ = booked
    propose(anna, booking_id, kind="cancel")
    [proposal] = db.scalars(select(m.SessionProposal))
    proposal.created_at -= timedelta(days=2)  # proposed two days ago, without a point then
    db.commit()
    since = datetime.now(UTC) - timedelta(hours=1)
    # a rule by time: a point for cancelling within the last hour, as if the start came close
    monkeypatch.setattr(rules, "cancellation_points", lambda at, start, **k: int(at > since))
    setup = setup_of(ben, booking_id)
    assert setup["proposal"]["points"] == 0
    assert setup["agreed_cancel_points"] == 1  # a cancellation proposed now would cost one
    outbox.mails.clear()
    assert accept(ben, booking_id, setup["proposal"]).status_code == 200
    db.expire_all()
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.CANCELLED
    assert list(db.scalars(select(m.Point))) == []
    assert all("Nobody gets points" in mail.text for mail in outbox.mails)


def test_proposal_mails_stay_within_the_session_mail_limits(booked, outbox: Outbox):
    """Each proposal mails the partner, like a setup change (invitation_mails_by_pair, 10 a day,
    one of them the booking's mail): the 10th and 11th are saved but send nothing."""
    anna, ben, booking_id, start = booked
    for day in range(1, 12):
        response = propose(ben, booking_id, start + timedelta(days=day))
        assert response.status_code == 200
    assert len(outbox.mails) == 9
    proposal = setup_of(anna, booking_id)["proposal"]
    assert datetime.fromisoformat(proposal["start"]) == start + timedelta(days=11)


def test_declines_have_a_limit_of_their_own_and_leave_the_calendar_entries(booked, outbox: Outbox):
    """Review of #77 by CS 1 and its code review: ten declines a day used up the pair of the mail
    that moves the proposer's calendar entry; counted on the proposer's own pair instead, they
    would use up the mails of their own entries. Now declines have a pair of their own."""
    anna, ben, booking_id, start = booked
    for _ in range(10):
        proposal = propose(ben, booking_id, start + timedelta(days=1)).json()["proposal"]
        assert drop(anna, booking_id, proposal).status_code == 200
    declined = [m for m in outbox.mails if m.to == BEN and "declined" in m.subject]
    assert len(declined) == 10  # none taken by the booking's mails

    def moved_entry_of_ben(proposer, accepter, days):
        propose(proposer, booking_id, start + timedelta(days=days))
        outbox.mails.clear()
        response = accept(accepter, booking_id, setup_of(accepter, booking_id)["proposal"])
        assert response.status_code == 200
        (mail,) = [m for m in outbox.mails if m.to == BEN]
        return mail.calendar

    assert moved_entry_of_ben(ben, anna, 2) is not None  # sent by Anna's accepting
    assert moved_entry_of_ben(anna, ben, 3) is not None  # his own entry, as he accepts


@pytest.mark.parametrize("kind", ["time", "cancel"])
def test_the_same_proposal_again_changes_nothing(booked, outbox: Outbox, kind):
    """Review of #77 by CS 1: the same proposal from a second tab neither mails the partner again
    nor gives it a new version, so the partner can still answer the one they saw."""
    anna, ben, booking_id, start = booked
    new_start = start + timedelta(days=1) if kind == "time" else None
    first = propose(ben, booking_id, new_start, kind=kind).json()["proposal"]
    outbox.mails.clear()
    again = propose(ben, booking_id, new_start, kind=kind)
    assert again.status_code == 200
    assert again.json()["proposal"]["created_at"] == first["created_at"]
    assert outbox.mails == []
    assert accept(anna, booking_id, first).status_code == 200


def test_a_session_moved_while_the_fr9_tick_runs_is_reminded_for_its_new_start(
    booked, db: Session, outbox: Outbox, monkeypatch
):
    """Review of #61 by CS 2: the tick finds the session due (it starts in 20 h), then it moves
    five days later before the tick locks it. The start is checked again under the lock: no mail
    "less than 24 hours" now, and the reminder 24 h before the new start."""
    anna, ben, booking_id, start = booked
    later = start + timedelta(days=5)
    proposal = propose(ben, booking_id, later).json()["proposal"]
    outbox.mails.clear()
    execute = db.execute
    moved: list[int] = []

    def move_after_finding(statement, *args, **kwargs):
        result = execute(statement, *args, **kwargs)
        if moved:
            return result
        rows = result.all()  # the due sessions, as the tick found them
        moved.append(accept(anna, booking_id, proposal).status_code)
        return SimpleNamespace(all=lambda: rows)

    with monkeypatch.context() as patch:
        patch.setattr(db, "execute", move_after_finding)
        counts = jobs.session_reminders(db, start - timedelta(hours=20), outbox, until={})
    assert counts == {"session_reminders": 0}
    assert moved == [200]
    assert len(outbox.mails) == 2  # only the two mails of the move
    db.expire_all()
    assert db.get(m.Booking, booking_id).reminded_at is None
    outbox.mails.clear()
    assert jobs.session_reminders(db, later - timedelta(hours=23), outbox)["session_reminders"] == 1
    assert all(email._when(later) in flat(mail.text) for mail in outbox.mails)


def test_a_session_moved_between_the_two_fr9_mails_gets_no_second_one_for_the_old_start(
    booked, db: Session, monkeypatch
):
    """Review of #61 by CS 2, the same race a moment later: the reminder is marked and its first
    mail sent when the session moves. The move takes reminded_at back, so the second mail, with
    the old start, is not sent (jobs._WhileActive); both are reminded for the new start."""
    anna, ben, booking_id, start = booked
    later = start + timedelta(days=5)
    proposal = propose(ben, booking_id, later).json()["proposal"]
    sent: list = []

    class MoveAfterFirst(Outbox):
        def send(self, mail) -> None:
            sent.append(mail)
            if len(sent) == 1:
                assert accept(anna, booking_id, proposal).status_code == 200

    counts = jobs.session_reminders(db, start - timedelta(hours=20), MoveAfterFirst(), until={})
    assert counts == {"session_reminders": 1}
    assert len(sent) == 1  # the first reminder; the two mails of the move went to the outbox
    db.expire_all()
    assert db.get(m.Booking, booking_id).reminded_at is None
    again = Outbox()
    assert jobs.session_reminders(db, later - timedelta(hours=23), again)["session_reminders"] == 1
    assert len(again.mails) == 2


def test_a_session_moved_while_the_fr12_tick_pays_is_not_reminded_for_the_old_start(
    booked, db: Session, outbox: Outbox, monkeypatch
):
    """Review of #61 by CS 2: the tick pays the reminder for the old start without the lock, and
    the session moves to 30 h after the tick before it is locked again. The tick compares the
    start, gives the payment back for the old deadline and sends nothing. For the new start it is
    too late for a reminder (less than 36 h), so it has no deadline either."""
    anna, ben, booking_id, start = booked
    now = start - timedelta(hours=47)
    sooner = now + timedelta(hours=30)
    proposal = propose(ben, booking_id, sooner).json()["proposal"]
    outbox.mails.clear()
    pay = jobs._pay_setup_reminder

    def pay_then_move(booker_id: int, paid_for: datetime):
        paid = pay(booker_id, paid_for)
        assert accept(anna, booking_id, proposal).status_code == 200
        return paid

    with monkeypatch.context() as patch:
        patch.setattr(jobs, "_pay_setup_reminder", pay_then_move)
        undone = undo_spy(patch)
        counts = jobs.setup_deadlines(db, now, outbox)
    assert counts["setup_reminders"] == counts["setup_reminders_to_owner_only"] == 0
    old_deadline = start - rules.CANCEL_BEFORE
    assert ("session", "all", 2, old_deadline) in undone  # given back for the hour it was paid
    assert ("mails", "all", 2, old_deadline) in undone
    assert [mail.subject for mail in outbox.mails] == [
        "Anna Muster accepted the new time",
        "Your mock interview was moved",
    ]
    db.expire_all()
    assert db.get(m.Booking, booking_id).setup_reminded_at is None
    assert jobs.setup_deadlines(db, now, outbox)["setup_reminders"] == 0  # too late for one
    deadline = jobs.setup_deadlines(db, sooner - timedelta(hours=23), outbox)
    assert deadline["setup_cancellations"] == 0


def test_a_session_on_a_slot_booked_before_moves_to_a_slot_of_its_own(
    booked, db: Session, outbox: Outbox
):
    """Review of #61 by CS 2: after a cancellation (FR-10) the slot is booked again, and all its
    bookings share its start. Moved in place, the point of the first booking showed the new time
    on the blacklist page (NFR-4). Now the session moves to a new slot row; the old one keeps the
    time of the earlier booking and is withdrawn, so nobody books the old time again."""
    anna, ben, first_id, start = booked
    old_slot = db.get(m.Booking, first_id).slot_id
    assert ben.post(f"/api/bookings/{first_id}/cancel").status_code == 200
    ben_id = db.get(m.Booking, first_id).booker_id
    point = m.Point(
        student_id=ben_id,
        reason=Reason.LATE_CANCELLATION,
        booking_id=first_id,
        at=datetime.now(UTC),
    )
    db.add(point)  # as if cancelled late: the point names the session it was for
    db.commit()
    carla = TestClient(app)
    sign_up(carla, outbox, CARLA, name="Carla Test")
    second_id = carla.post("/api/bookings", json={"slot_id": old_slot}).json()["id"]
    later = start + timedelta(days=1)
    proposal = propose(carla, second_id, later).json()["proposal"]
    moved = accept(anna, second_id, proposal)
    assert moved.status_code == 200, moved.text
    assert datetime.fromisoformat(moved.json()["setup"]["start"]) == later

    db.expire_all()
    second = db.get(m.Booking, second_id)
    assert second.slot_id != old_slot
    new = db.get(m.Slot, second.slot_id)
    old = db.get(m.Slot, old_slot)
    assert (new.start, new.owner_id, new.duration_minutes, new.deleted_at) == (
        later,
        old.owner_id,
        60,
        None,
    )
    assert (new.format, new.online, new.track, new.languages) == (
        old.format,
        old.online,
        old.track,
        old.languages,
    )
    assert old.start == start
    assert old.deleted_at is not None
    [shown] = ben.get("/api/blacklist").json()["history"]
    assert datetime.fromisoformat(shown["session_start"]) == start  # the time it was for
    [mine] = anna.get("/api/slots/mine").json()  # the moved session, not the old time
    assert (datetime.fromisoformat(mine["start"]), mine["booked"]) == (later, True)
    [upcoming] = carla.get("/api/overview").json()["upcoming"]
    assert datetime.fromisoformat(upcoming["start"]) == later


def test_a_moved_session_with_a_teams_meeting_says_it_stays_at_the_old_time(booked, outbox: Outbox):
    """Review of #61 by CS 2: Sankt Ready cannot move a Teams meeting; the cancellations said so
    already (TEAMS_MEETING_STAYS), the move now too."""
    anna, ben, booking_id, start = booked
    assert anna.put(f"/api/bookings/{booking_id}/setup", json=TEAMS).status_code == 200
    proposal = propose(ben, booking_id, start + timedelta(days=1)).json()["proposal"]
    outbox.mails.clear()
    assert accept(anna, booking_id, proposal).status_code == 200
    assert len(outbox.mails) == 2
    assert all(email.TEAMS_MEETING_MOVES in flat(mail.text) for mail in outbox.mails)


def test_the_mails_of_proposals_and_agreed_cancellations_are_wrapped(monkeypatch):
    """Review of #61 by CS 2: like session_moved_mail since #47, at 72, also with a long double
    name, with the same words and paragraphs; the link stays whole on its own line. Both kinds of
    proposal say until when it can be accepted."""
    start, new = datetime(2026, 12, 14, 13, tzinfo=UTC), datetime(2026, 12, 15, 14, tzinfo=UTC)
    link = "https://sanktready.ch/sessions/12"
    cal = email.CalendarPart("CANCEL", "x")

    def mails(name: str) -> list:  # the three proposals first
        proposals = [
            email.proposal_mail(
                "a@b.ch", name, start, link, new_start=new_start, expires=start, points=points
            )
            for new_start, points in ((new, 0), (None, 0), (None, 2))
        ]
        cancellations = [
            email.cancel_agreed_mail(
                "a@b.ch", name, start, by_me, calendar, slot_open=slot, teams=teams, points=points
            )
            for by_me, calendar, slot, teams, points in product(
                (True, False), (cal, None), (True, False), (True, False), (0, 2)
            )
        ]
        return proposals + cancellations

    until = f"Without an answer by {email._when(start)} (Zurich time), the session stays as it is."
    for name in ("Anna", "Anna-Maria Müller-Lüdenscheidt"):
        wrapped = mails(name)
        with monkeypatch.context() as patch:
            patch.setattr(email, "_wrap", lambda text: text)
            unwrapped = mails(name)
        for mail, before in zip(wrapped, unwrapped, strict=True):
            assert all(len(line) <= 72 for line in mail.text.splitlines()), mail.text
            assert mail.text.split() == before.text.split(), mail.text  # the same words
            assert mail.text.count("\n\n") == before.text.count("\n\n"), mail.text
            assert "Müller-\n" not in mail.text and "Anna-\n" not in mail.text  # review of #33
        for mail in wrapped[:3]:
            assert link in mail.text.splitlines()
            assert until in flat(mail.text)
        assert "2 blacklist points for it; you get none." in flat(wrapped[2].text)


# --- ending early ------------------------------------------------------------------------------


@pytest.fixture
def started(booked, db: Session, monkeypatch):
    """The session with the video call in the app, both agreed; started 5 minutes ago."""
    monkeypatch.setattr(get_settings(), "zoom_sdk_key", "test-sdk-key")
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", "test-sdk-secret-0123456789")
    anna, ben, booking_id, _ = booked
    version = anna.put(f"/api/bookings/{booking_id}/setup", json=CALL).json()["version"]
    ben.post(f"/api/bookings/{booking_id}/setup/agree", json={"version": version})
    slot_id = db.get(m.Booking, booking_id).slot_id
    start = datetime.now(UTC) - timedelta(minutes=5)
    db.execute(update(m.Slot).values(start=start).where(m.Slot.id == slot_id))
    db.commit()
    return anna, ben, booking_id, start


def token(client: TestClient, booking_id: int):
    return client.post(f"/api/bookings/{booking_id}/call-token", json={"accept_notice": True})


def test_ending_early_stops_the_call_and_both_can_rate(started, db: Session, outbox: Outbox):
    anna, ben, booking_id, start = started
    assert token(anna, booking_id).status_code == 200
    sequence = db.get(m.Booking, booking_id).calendar_sequence
    outbox.mails.clear()

    response = ben.post(f"/api/bookings/{booking_id}/end")
    assert response.status_code == 200, response.text
    ended = response.json()["ended_at"]
    assert ended is not None
    assert setup_of(anna, booking_id)["ended_at"] == ended
    # who ended it, for a dispute about a no-show (review of #61 by CS 2)
    assert response.json()["ended_by"] == "me"
    assert setup_of(anna, booking_id)["ended_by"] == "partner"
    again = anna.post(f"/api/bookings/{booking_id}/end")  # both at the same moment: no error
    assert (again.status_code, again.json()["ended_at"]) == (200, ended)

    refused = token(anna, booking_id)
    assert (refused.status_code, refused.json()["detail"]) == (409, "The call has ended.")
    for client in (anna, ben):
        overview = client.get("/api/overview").json()
        assert overview["upcoming"] == []
        [past] = overview["past"]
        assert past["rating"] == "open"
        # no "Join the call" any more (review of #61 by CS 2): the call closed when it ended
        assert past["call_available"] is False
        assert datetime.fromisoformat(past["call_closes_at"]) == datetime.fromisoformat(ended)
        page = setup_of(client, booking_id)
        assert page["call_available"] is False
        assert datetime.fromisoformat(page["call_closes_at"]) == datetime.fromisoformat(ended)
        # A12: Ben ended it before a no-show could be reported (15 minutes after the start), so he
        # cannot report one (ratings.ENDED_EARLY); Anna still can, against him, since she joined
        # the call and he did not (the one exception, re-review of #62 by CS 2)
        if client is ben:
            assert past["no_show_from"] is None
        else:
            assert datetime.fromisoformat(past["no_show_from"]) == start + timedelta(minutes=15)
    assert ben.post(f"/api/bookings/{booking_id}/rating", json=GOOD).status_code == 201

    db.expire_all()  # the slot, the calendar entries and the mails stay as they were
    booking = db.get(m.Booking, booking_id)
    assert booking.calendar_sequence == sequence
    assert db.get(m.Slot, booking.slot_id).start == start
    assert outbox.mails == []


def test_a_session_can_only_be_ended_between_its_start_and_its_planned_end(
    booked, db: Session, outbox: Outbox, monkeypatch
):
    anna, _, booking_id, start = booked
    early = anna.post(f"/api/bookings/{booking_id}/end")
    assert (early.status_code, early.json()["detail"]) == (409, "The session has not started yet.")
    at(monkeypatch, start + timedelta(minutes=60))
    over = anna.post(f"/api/bookings/{booking_id}/end")
    assert (over.status_code, over.json()["detail"]) == (409, "The session is already over.")
    at(monkeypatch, start + timedelta(minutes=59))
    assert anna.post(f"/api/bookings/{booking_id}/end").status_code == 200

    carla = TestClient(app)
    sign_up(carla, outbox, CARLA, name="Carla Test")
    assert carla.post(f"/api/bookings/{booking_id}/end").status_code == 404
    assert db.get(m.Booking, booking_id).ended_at is not None


# --- BWL 2's rules ----------------------------------------------------------------------------


def _booking(start: datetime) -> Booking:
    slot = Slot(1, 10, start, timedelta(minutes=60), Format.TECHNICAL, True, True)
    return Booking(1, slot, 20, frozenset(), start - timedelta(days=3))


def test_the_app_runs_bwl_2s_rules_without_stand_ins(monkeypatch):
    """All four rules of BWL 2 are on main since #63, and #72 removed the stand-ins of rules.py:
    what BWL 2's function answers is what the app does, with the same arguments, and FR-10's 24 h
    are BWL 2's constant, not a copy."""
    calls = []

    def spy(name: str):
        def answer(*args, **kwargs):
            calls.append((name, args, kwargs))
            return name

        return answer

    for name in ("can_book", "setup_status", "cancellation_points", "can_move"):
        monkeypatch.setattr(booking_rules, name, spy(name))
    now = datetime(2026, 12, 10, 9, tzinfo=UTC)
    booking = _booking(now + timedelta(days=1))
    later = now + timedelta(days=2)
    assert rules.can_book(20, booking.slot, {7}, now) == "can_book"
    assert rules.setup_status(booking, now) == "setup_status"
    assert rules.cancellation_points(now, later, agreed_by_both=True) == "cancellation_points"
    assert rules.can_move(booking, later, {7}, now) == "can_move"
    assert calls == [
        ("can_book", (20, booking.slot, {7}, now), {}),
        ("setup_status", (booking, now), {}),
        ("cancellation_points", (now, later), {"agreed_by_both": True}),
        ("can_move", (booking, later, {7}, now), {}),
    ]
    assert rules.LATE_CANCEL is booking_rules.LATE_CANCELLATION
