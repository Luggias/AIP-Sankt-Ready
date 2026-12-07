"""A12 (docs/threat-model.md), after #54: the setup freezes 24 h before the start, and joins to the
video call protect against a false no-show report (CS 1, with CS 2).

Before: a change shortly before the start removed the partner's agreement, so nobody could be
reported as a no-show, and after FR-12's deadline the tick cancelled the session without a point.
Now a change to a setup both agreed to, within 24 h of the start, waits for the partner, and the
agreed setup applies. A student who got a token for the video call before a no-show could be
reported (15 minutes after the start) cannot be reported, and who ended the session before then
cannot report one (review of #62 by CS 2: against them, a report stays possible).
"""

from datetime import UTC, datetime, timedelta
from itertools import product
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from icalendar import Calendar
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

import app.models as m
from app.api import blacklist, call, ratings, session_changes, setup
from app.config import get_settings
from app.main import app
from app.services import email, jobs
from tests.api.conftest import Outbox, sign_up

ANNA = "anna.muster@student.unisg.ch"
BEN = "ben.beispiel@student.unisg.ch"
LINK = {"focus": "", "online": True, "location": "https://zoom.us/j/1", "preparation": ""}
OTHER = LINK | {"location": "https://zoom.us/j/2"}
CALL = {"focus": "", "online": True, "location": "", "video_call": True, "preparation": ""}
GOOD = {"punctuality": 5, "engagement": 4, "preparation": 3, "performance": 2, "feedback": "Ok"}


def at_13(days: int) -> datetime:
    return (datetime.now(UTC) + timedelta(days=days)).replace(
        hour=13, minute=0, second=0, microsecond=0
    )


def publish(client: TestClient, start: datetime) -> int:
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    response = client.post("/api/slots", json=body | {"online": True})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def at(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    """The setup routes and the tick see ``now``."""
    monkeypatch.setattr(setup, "utcnow", lambda: now)


def save(client: TestClient, booking_id: int, body: dict):
    return client.put(f"/api/bookings/{booking_id}/setup", json=body)


def agree(client: TestClient, booking_id: int, version: str):
    return client.post(f"/api/bookings/{booking_id}/setup/agree", json={"version": version})


def accept(client: TestClient, booking_id: int, change: dict):
    return client.post(
        f"/api/bookings/{booking_id}/setup/proposal/accept",
        json={"created_at": change["created_at"]},
    )


def drop(client: TestClient, booking_id: int, change: dict):
    return client.delete(
        f"/api/bookings/{booking_id}/setup/proposal", params={"created_at": change["created_at"]}
    )


def setup_of(client: TestClient, booking_id: int) -> dict:
    return client.get(f"/api/bookings/{booking_id}/setup").json()


def flat(text: str) -> str:
    """A mail text without its line breaks: wrapping may break a sentence anywhere."""
    return " ".join(text.split())


def move(proposer: TestClient, accepter: TestClient, booking_id: int, start: datetime):
    """#54: a new time, proposed and accepted (session_changes.py)."""
    body = {"kind": "time", "start": start.isoformat()}
    response = proposer.post(f"/api/bookings/{booking_id}/proposal", json=body)
    assert response.status_code == 200, response.text
    answer = {"created_at": response.json()["proposal"]["created_at"]}
    response = accepter.post(f"/api/bookings/{booking_id}/proposal/accept", json=answer)
    assert response.status_code == 200, response.text


@pytest.fixture
def agreed(client: TestClient, outbox: Outbox, monkeypatch):
    """Anna's slot in three days, booked by Ben; both agreed to LINK. The routes then see 23 hours
    before the start: the setup is frozen."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = at_13(3)
    booking_id = ben.post("/api/bookings", json={"slot_id": publish(client, start)}).json()["id"]
    version = save(client, booking_id, LINK).json()["version"]
    assert agree(ben, booking_id, version).status_code == 200
    at(monkeypatch, start - timedelta(hours=23))
    outbox.mails.clear()
    return client, ben, booking_id, start


# --- the frozen setup --------------------------------------------------------------------------


def test_a_change_within_24_hours_after_both_agreed_waits_for_the_partner(
    agreed, db: Session, outbox: Outbox
):
    anna, ben, booking_id, start = agreed
    before = setup_of(anna, booking_id)
    assert before["setup_frozen"] and before["setup_proposal"] is None
    sequence = db.get(m.Booking, booking_id).calendar_sequence

    response = save(ben, booking_id, OTHER)
    assert response.status_code == 200, response.text
    mine = response.json()
    # The agreed setup applies, agreed by both, same version
    assert (mine["location"], mine["version"]) == (LINK["location"], before["version"])
    assert mine["agreed_by_me"] and mine["agreed_by_partner"]
    assert mine["setup_proposal"]["location"] == OTHER["location"]
    assert mine["setup_proposal"]["by_me"]
    theirs = setup_of(anna, booking_id)["setup_proposal"]
    assert not theirs["by_me"]

    [mail] = outbox.mails  # to Anna only, without a calendar entry: nothing changed yet
    assert mail.to == ANNA and mail.calendar is None
    assert mail.subject == "Ben Beispiel proposes a change to the setup of your mock interview"
    text = flat(mail.text)
    assert "applies until you accept it; the change is open until the start." in text
    # what changes, without the new link (review of #62 by CS 2)
    assert "What changes: Where: a new meeting link, on the session page." in text
    assert OTHER["location"] not in mail.text
    db.expire_all()
    assert db.get(m.Booking, booking_id).calendar_sequence == sequence  # no new version

    # FR-12 sees the agreed setup: no free cancellation by the tick (A12 (1))
    assert jobs.setup_deadlines(db, start - timedelta(hours=23), outbox)["setup_cancellations"] == 0
    db.expire_all()
    assert db.get(m.Booking, booking_id).status == m.BookingStatus.ACTIVE


def test_accepting_the_change_makes_it_the_setup_both_agreed_to(
    agreed, db: Session, outbox: Outbox
):
    anna, ben, booking_id, _ = agreed
    sequence = db.get(m.Booking, booking_id).calendar_sequence
    change = save(ben, booking_id, OTHER).json()["setup_proposal"]
    outbox.mails.clear()

    assert accept(ben, booking_id, change).status_code == 409  # only the partner accepts
    response = accept(anna, booking_id, change)
    assert response.status_code == 200, response.text
    now = response.json()
    assert now["location"] == OTHER["location"] and now["setup_proposal"] is None
    assert now["agreed_by_me"] and now["agreed_by_partner"] and now["setup_frozen"]
    db.expire_all()
    assert db.get(m.Booking, booking_id).calendar_sequence == sequence + 1  # FR-37

    first, second = outbox.mails  # who proposed it first, with the calendar entry
    assert (first.to, first.subject) == (BEN, "Anna Muster accepted your change to the setup")
    assert first.calendar is not None
    # says what happened, also without a calendar entry (review of #62 by CS 2)
    assert (second.to, second.subject) == (ANNA, "You accepted the change to the setup")
    for mail in (first, second):  # #47: the update can be declined, in the text and the entry
        assert email.NO_ANSWER in " ".join(mail.text.split())
        [entry] = Calendar.from_ical(mail.calendar.ics).walk("VEVENT")
        assert email.NO_ANSWER in str(entry["description"])
    assert accept(anna, booking_id, change).json()["detail"] == setup.CHANGE_GONE


def test_the_mail_of_an_accepted_change_is_wrapped_like_the_setup_mail(monkeypatch):
    """#47 for the update of A12: wrapped at 72 like setup_changed_mail, also with a long double
    name, and with a calendar entry the sentence that no answer is needed. Wrapping changes only
    line breaks inside a paragraph; the link to the partner stays on its own line."""
    start = datetime(2026, 12, 10, 9, tzinfo=UTC)
    link = "https://sanktready.ch/sessions/12"
    cal = email.CalendarPart("REQUEST", "x")

    def mails(name: str) -> list:  # by_me first, each with and without a calendar entry
        return [
            email.setup_accepted_mail("a@b.ch", name, start, link, by_me, calendar)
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


def setup_like(**fields) -> SimpleNamespace:
    """The fields of a setup, for setup_changes."""
    base = {"online": True, "video_call": False, "location": "", "focus": "", "preparation": ""}
    return SimpleNamespace(**(base | fields))


def test_the_mail_of_a_change_says_what_changes_and_is_wrapped(monkeypatch):
    """Review of #62 by CS 2: the mail of a change to the frozen setup lists what changes, so the
    partner can decide from it. Without the new link or place: like FR-9, nobody is sent one the
    other has not accepted (the page shows it). Focus and preparation quoted, like FR-9. Wrapped at
    72 like the other setup mails, the link on its own line."""
    start = datetime(2026, 12, 10, 9, tzinfo=UTC)
    link = "https://sanktready.ch/sessions/12"
    call_ = setup_like(video_call=True, focus="Cases", preparation="My CV")
    room = setup_like(online=False, location="Room 01-012 https://evil.example", focus="Sizing")
    changes = email.setup_changes(call_, room)
    assert [flat(change) for change in changes] == [
        "Where: in person instead of the video call in Sankt Ready. The new place is on the "
        "session page.",
        "Focus: > Sizing",
        "Preparation: none any more.",
    ]
    zoom = setup_like(location="https://zoom.us/j/1")
    assert flat(email.setup_changes(zoom, call_)[0]) == (
        "Where: the video call in Sankt Ready instead of online, with a meeting link."
    )
    assert email.setup_changes(zoom, setup_like(location="https://zoom.us/j/2")) == [
        "Where: a new meeting link, on the session page."
    ]
    there = setup_like(online=False, location="Room 1")
    assert email.setup_changes(there, setup_like(online=False, location="Room 2")) == [
        "Where: a new place, on the session page."
    ]
    assert email.setup_changes(call_, setup_like(video_call=True, location="x", focus="Cases")) == [
        "Preparation: none any more."
    ]

    for name in ("Anna", "Anna-Maria Müller-Lüdenscheidt"):
        mail = email.setup_proposal_mail("a@b.ch", name, start, link, changes)
        with monkeypatch.context() as patch:
            patch.setattr(email, "_wrap", lambda text: text)
            before = email.setup_proposal_mail("a@b.ch", name, start, link, changes)
        assert all(len(line) <= 72 for line in mail.text.splitlines()), mail.text
        assert mail.text.split() == before.text.split(), mail.text  # the same words
        assert mail.text.count("\n\n") == before.text.count("\n\n"), mail.text
        assert "Müller-\n" not in mail.text and "Anna-\n" not in mail.text  # review of #33
        assert (
            link in mail.text.splitlines() and "evil" not in mail.text and "Room" not in mail.text
        )
        assert "open until the start" in flat(mail.text)


def test_declining_withdrawing_or_no_answer_leave_the_agreed_setup(
    agreed, monkeypatch, outbox: Outbox
):
    anna, ben, booking_id, start = agreed
    change = save(ben, booking_id, OTHER).json()["setup_proposal"]
    outbox.mails.clear()
    assert drop(anna, booking_id, change).json()["setup_proposal"] is None  # declined
    change = save(ben, booking_id, OTHER).json()["setup_proposal"]
    assert drop(ben, booking_id, change).json()["setup_proposal"] is None  # withdrawn
    assert len(outbox.mails) == 1  # the second proposal; declining and withdrawing send none

    change = save(ben, booking_id, OTHER).json()["setup_proposal"]
    at(monkeypatch, start)  # no answer: it lapses at the start
    assert setup_of(anna, booking_id)["setup_proposal"] is None
    assert accept(anna, booking_id, change).status_code == 409
    assert setup_of(anna, booking_id)["location"] == LINK["location"]


def test_a_new_change_replaces_the_old_and_only_the_version_seen_counts(
    agreed, monkeypatch, outbox: Outbox
):
    anna, ben, booking_id, start = agreed
    old = save(ben, booking_id, OTHER).json()["setup_proposal"]
    at(monkeypatch, start - timedelta(hours=22))
    again = save(ben, booking_id, OTHER).json()["setup_proposal"]
    assert again["created_at"] == old["created_at"] and len(outbox.mails) == 1  # no second mail
    new = save(anna, booking_id, CALL | {"video_call": False, "location": "https://x.ch/m"}).json()
    replaced = new["setup_proposal"]
    assert replaced["by_me"] and replaced["location"] == "https://x.ch/m"
    assert accept(anna, booking_id, old).json()["detail"] == setup.CHANGE_CHANGED
    assert drop(ben, booking_id, old).json()["detail"] == setup.CHANGE_CHANGED
    assert accept(ben, booking_id, replaced).status_code == 200


def test_the_same_change_as_the_partners_open_one_accepts_it(agreed, db: Session, outbox: Outbox):
    """Review of #62 by CS 2: Anna saves exactly Ben's open change. That accepts it, instead of
    replacing it, mailing Ben and asking him to accept his own change."""
    anna, ben, booking_id, _ = agreed
    sequence = db.get(m.Booking, booking_id).calendar_sequence
    save(ben, booking_id, OTHER)
    outbox.mails.clear()

    response = save(anna, booking_id, OTHER)
    assert response.status_code == 200, response.text
    now = response.json()
    assert now["location"] == OTHER["location"] and now["setup_proposal"] is None
    assert now["agreed_by_me"] and now["agreed_by_partner"]
    db.expire_all()
    assert db.get(m.Booking, booking_id).calendar_sequence == sequence + 1  # FR-37
    assert db.scalar(select(m.SetupProposal)) is None
    first = outbox.mails[0]  # who proposed it first, as when accepting on the page
    assert (first.to, first.subject) == (BEN, "Anna Muster accepted your change to the setup")


def test_what_a_change_to_the_frozen_setup_needs(agreed):
    anna, ben, booking_id, _ = agreed
    response = save(ben, booking_id, LINK | {"location": ""})
    assert (response.status_code, response.json()["detail"]) == (
        422,
        "The change needs a meeting link.",
    )
    response = save(ben, booking_id, LINK | {"online": False, "location": ""})
    assert response.json()["detail"] == "The change needs a place."
    same = save(ben, booking_id, LINK).json()  # the agreed setup again: nothing to propose
    assert same["setup_proposal"] is None
    # Without Zoom keys the video call cannot come in by a change either
    assert save(ben, booking_id, CALL).json()["detail"] == setup.NO_CALL


def test_before_24_hours_or_before_both_agreed_a_change_replaces_the_setup(
    client: TestClient, outbox: Outbox, monkeypatch
):
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = at_13(3)
    booking_id = ben.post("/api/bookings", json={"slot_id": publish(client, start)}).json()["id"]
    version = save(client, booking_id, LINK).json()["version"]
    agree(ben, booking_id, version)

    at(monkeypatch, start - timedelta(hours=25))  # 25 h before: not frozen
    changed = save(ben, booking_id, OTHER).json()
    assert not changed["setup_frozen"] and changed["setup_proposal"] is None
    assert changed["location"] == OTHER["location"]
    assert changed["agreed_by_me"] and not changed["agreed_by_partner"]

    at(monkeypatch, start - timedelta(hours=23))  # within 24 h, but only Ben agreed: not frozen
    again = save(client, booking_id, LINK).json()
    assert not again["setup_frozen"] and again["location"] == LINK["location"]


def test_a_booking_made_shortly_before_freezes_once_both_agreed(client: TestClient, outbox: Outbox):
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    start = (datetime.now(UTC) + timedelta(hours=5)).replace(minute=0, second=0, microsecond=0)
    booking_id = ben.post("/api/bookings", json={"slot_id": publish(client, start)}).json()["id"]
    version = save(client, booking_id, LINK).json()["version"]
    assert not setup_of(ben, booking_id)["setup_frozen"]  # FR-12 has no deadline for it
    assert save(ben, booking_id, OTHER).json()["location"] == OTHER["location"]  # not agreed yet
    version = setup_of(client, booking_id)["version"]
    assert agree(client, booking_id, version).json()["setup_frozen"]
    assert save(ben, booking_id, LINK).json()["setup_proposal"]["location"] == LINK["location"]


def test_changes_to_the_frozen_setup_stay_within_the_mail_limits(agreed, outbox: Outbox):
    """Each change mails the partner, like a setup change (invitation_mails_by_pair, 10 a day from
    Ben to Anna, one of them the booking's mail): the last three are saved but send nothing."""
    anna, ben, booking_id, _ = agreed
    for n in range(12):
        response = save(ben, booking_id, LINK | {"location": f"https://zoom.us/j/{100 + n}"})
        assert response.status_code == 200
    assert len(outbox.mails) == 9
    assert setup_of(anna, booking_id)["setup_proposal"]["location"] == "https://zoom.us/j/111"


def test_a_move_drops_an_open_change_to_the_frozen_setup(agreed, db: Session, outbox: Outbox):
    """Review of #62 by CS 2, through the real move of #54 instead of an UPDATE: a change proposed
    to the frozen setup was asked for the old time. It lapses with the move, and the mail of the
    move says so. The setup both agreed to stays; two days later it is no longer frozen, so a
    change replaces it directly."""
    anna, ben, booking_id, start = agreed
    save(ben, booking_id, OTHER)
    outbox.mails.clear()
    move(ben, anna, booking_id, start + timedelta(days=2))

    db.expire_all()
    assert db.scalar(select(m.SetupProposal)) is None
    page = setup_of(anna, booking_id)
    assert page["setup_proposal"] is None and page["location"] == LINK["location"]
    assert page["agreed_by_me"] and page["agreed_by_partner"] and not page["setup_frozen"]
    moved = [mail for mail in outbox.mails if "proposes" not in mail.subject]  # not the proposal
    assert moved[0].subject == "Anna Muster accepted the new time"  # to Ben, who proposed it
    assert all(flat(email.SETUP_CHANGE_LAPSED) in flat(mail.text) for mail in moved)
    changed = save(anna, booking_id, CALL | {"video_call": False, "location": "https://x.ch/m"})
    assert changed.json()["location"] == "https://x.ch/m"


# --- joins to the call and the no-show ---------------------------------------------------------


@pytest.fixture
def running(client: TestClient, outbox: Outbox, db: Session, monkeypatch):
    """A session with the video call, both agreed, that started 20 minutes ago."""
    monkeypatch.setattr(get_settings(), "zoom_sdk_key", "test-sdk-key")
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", "test-sdk-secret-0123456789")
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    booking_id = ben.post("/api/bookings", json={"slot_id": publish(client, at_13(3))}).json()["id"]
    version = save(client, booking_id, CALL).json()["version"]
    agree(ben, booking_id, version)
    start = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=20)
    slot_id = db.get(m.Booking, booking_id).slot_id
    db.execute(update(m.Slot).values(start=start).where(m.Slot.id == slot_id))
    db.commit()
    return client, ben, booking_id, start


def join(client: TestClient, booking_id: int, monkeypatch, when: datetime):
    """A token for the video call at ``when`` (only the call route sees that time)."""
    monkeypatch.setattr(call, "utcnow", lambda: when)
    response = client.post(f"/api/bookings/{booking_id}/call-token", json={"accept_notice": True})
    assert response.status_code == 200, response.text


def rate(client: TestClient, booking_id: int, no_show: bool = False):
    body = {"no_show": True} if no_show else GOOD  # a no-show report has no scores
    return client.post(f"/api/bookings/{booking_id}/rating", json=body)


def no_show(client: TestClient) -> tuple[str | None, str | None]:
    """What the overview and the rating page say on reporting the partner (FR-26): from when,
    or why not (the rating route's message)."""
    overview = client.get("/api/overview").json()
    [session] = overview["upcoming"] + overview["past"]
    return session["no_show_from"], session["no_show_refusal"]


def test_who_joined_the_call_in_time_cannot_be_reported_as_a_no_show(
    running, db: Session, monkeypatch
):
    """A12 (2): Anna joins 5 minutes after the start, Ben stays away and reports her anyway."""
    anna, ben, booking_id, start = running
    join(anna, booking_id, monkeypatch, start + timedelta(minutes=5))

    assert no_show(ben) == (None, ratings.PARTNER_JOINED)  # Ben is not offered a report
    opens, why = no_show(anna)  # Anna may report Ben, who did not join
    assert datetime.fromisoformat(opens) == start + ratings.NO_SHOW_DELAY and why is None
    response = rate(ben, booking_id, no_show=True)
    assert (response.status_code, response.json()["detail"]) == (422, ratings.PARTNER_JOINED)
    assert db.scalar(select(m.Point)) is None
    assert rate(anna, booking_id, no_show=True).status_code == 201
    assert db.scalar(select(m.Point.student_id)) == db.get(m.Booking, booking_id).booker_id
    assert rate(ben, booking_id).status_code == 201  # Ben can still rate normally


def test_a_join_after_the_no_show_moment_does_not_protect(running, db: Session, monkeypatch):
    anna, ben, booking_id, start = running
    join(anna, booking_id, monkeypatch, start + timedelta(minutes=15))
    assert no_show(ben)[1] is None
    assert rate(ben, booking_id, no_show=True).status_code == 201


def test_only_the_first_token_counts(running, db: Session, monkeypatch):
    anna, _, booking_id, start = running
    join(anna, booking_id, monkeypatch, start + timedelta(minutes=2))
    join(anna, booking_id, monkeypatch, start + timedelta(minutes=18))
    [joined] = db.scalars(select(m.CallJoin)).all()
    assert joined.joined_at == start + timedelta(minutes=2)


def test_who_ended_the_session_before_the_no_show_moment_cannot_report_one(
    running, db: Session, monkeypatch
):
    """#54's rest risk: Ben ends the session 5 minutes after the start, before Anna joined, and
    reports her: refused. Against Ben a report stays possible (review of #62 by CS 2): otherwise
    ending it would be a way out of a no-show, cheaper than a late cancellation (FR-10)."""
    anna, ben, booking_id, start = running
    booking = db.get(m.Booking, booking_id)
    ben_id, anna_id = booking.booker_id, db.get(m.Slot, booking.slot_id).owner_id
    monkeypatch.setattr(session_changes, "utcnow", lambda: start + timedelta(minutes=5))
    assert ben.post(f"/api/bookings/{booking_id}/end").status_code == 200
    db.expire_all()  # the blacklist below reads the ended booking with this session

    assert no_show(ben) == (None, ratings.ENDED_EARLY)
    opens, why = no_show(anna)
    assert datetime.fromisoformat(opens) == start + ratings.NO_SHOW_DELAY and why is None
    now = datetime.now(UTC)  # only Ben can still get a point from this session
    assert blacklist._provisional_until(db, anna_id, now) is None
    assert blacklist._provisional_until(db, ben_id, now) is not None
    response = rate(ben, booking_id, no_show=True)
    assert (response.status_code, response.json()["detail"]) == (422, ratings.ENDED_EARLY)
    assert db.scalar(select(m.Point)) is None
    assert rate(anna, booking_id, no_show=True).status_code == 201
    assert db.scalar(select(m.Point.student_id)) == ben_id


def test_a_session_ended_after_the_no_show_moment_keeps_the_no_show(
    running, db: Session, monkeypatch
):
    anna, ben, booking_id, start = running
    monkeypatch.setattr(session_changes, "utcnow", lambda: start + timedelta(minutes=16))
    assert anna.post(f"/api/bookings/{booking_id}/end").status_code == 200
    assert rate(anna, booking_id, no_show=True).status_code == 201


def test_the_blacklist_is_provisional_only_while_the_student_can_be_reported(
    running, db: Session, monkeypatch
):
    """Review of #62 by CS 2: who joined the call in time cannot get a point from the session
    any more, so their blacklist is no longer provisional, even while the partner can be."""
    anna, ben, booking_id, start = running
    booking = db.get(m.Booking, booking_id)
    ben_id, anna_id = booking.booker_id, db.get(m.Slot, booking.slot_id).owner_id
    now = datetime.now(UTC)

    def provisional() -> tuple[bool, bool]:
        return tuple(
            blacklist._provisional_until(db, s, now) is not None for s in (anna_id, ben_id)
        )

    assert provisional() == (True, True)
    join(anna, booking_id, monkeypatch, start + timedelta(minutes=3))
    assert provisional() == (False, True)  # Ben may still be reported, Anna not
    join(ben, booking_id, monkeypatch, start + timedelta(minutes=4))
    assert provisional() == (False, False)


def soon(db: Session, booking_id: int) -> datetime:
    """The session of ``running`` moved to start in 5 minutes (directly, as for ``running``)."""
    start = datetime.now(UTC).replace(microsecond=0) + timedelta(minutes=5)
    slot_id = db.get(m.Booking, booking_id).slot_id
    db.execute(update(m.Slot).values(start=start).where(m.Slot.id == slot_id))
    db.commit()
    return start


def test_a_token_for_the_old_time_does_not_protect_after_a_move(running, db: Session, monkeypatch):
    """Review of #62 by CS 2: Ben gets a token 5 minutes before the start, proposes to move the
    session to tomorrow, and Anna accepts. The token was for the old time (#54 drops it). Tomorrow
    Ben stays away, and Anna can report him."""
    anna, ben, booking_id, _ = running
    start = soon(db, booking_id)
    join(ben, booking_id, monkeypatch, start - timedelta(minutes=5))
    tomorrow = at_13(1)
    move(ben, anna, booking_id, tomorrow)
    db.expire_all()
    assert db.scalar(select(m.CallJoin)) is None
    monkeypatch.setattr(ratings, "utcnow", lambda: tomorrow + timedelta(minutes=20))
    response = rate(anna, booking_id, no_show=True)
    assert response.status_code == 201, response.text


@pytest.mark.parametrize("path", ["accepted", "direct"])
def test_a_token_does_not_protect_once_a_change_drops_the_video_call(
    path, running, db: Session, monkeypatch
):
    """Review of #62 by CS 2: Ben gets a token 5 minutes before the start, then the setup changes
    to in person. ``accepted``: Anna's change to the frozen setup, accepted by Ben. ``direct``:
    only Anna had agreed, so not frozen; her change replaces the setup, and Ben agrees to it. Ben
    then stays away from the room, and Anna can report him."""
    anna, ben, booking_id, _ = running
    start = soon(db, booking_id)
    if path == "direct":
        ben_id = db.get(m.Booking, booking_id).booker_id
        db.execute(delete(m.SetupAgreement).where(m.SetupAgreement.student_id == ben_id))
        db.commit()
    join(ben, booking_id, monkeypatch, start - timedelta(minutes=5))
    response = save(anna, booking_id, LINK | {"online": False, "location": "Room 01-012"})
    assert response.status_code == 200, response.text
    if path == "accepted":
        assert accept(ben, booking_id, response.json()["setup_proposal"]).status_code == 200
    else:
        assert agree(ben, booking_id, response.json()["version"]).status_code == 200
    db.expire_all()
    assert db.scalar(select(m.CallJoin)) is None
    monkeypatch.setattr(ratings, "utcnow", lambda: start + timedelta(minutes=20))
    response = rate(anna, booking_id, no_show=True)
    assert response.status_code == 201, response.text
