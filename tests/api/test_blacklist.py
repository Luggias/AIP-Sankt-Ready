"""Package G, step 6 (CS 2): the blacklist page, GET /api/blacklist (FR-27, FR-28, FR-30)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.models as m
from app.main import app
from domain.types import Reason
from tests.api.conftest import Outbox, sign_up
from tests.api.test_ratings import BEN, CARLA, GOOD, rate, session
from tests.api.test_suspension import book_and_cancel_late, move_points_back, publish


@pytest.fixture
def pair(client: TestClient, outbox: Outbox):
    """Anna publishes, Ben books (as in test_ratings.py)."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    return client, ben


def test_fr27_no_points(pair):
    _, ben = pair
    got = ben.get("/api/blacklist").json()
    assert got.pop("rules")
    assert got == {"points": 0, "suspended_until": None, "provisional_until": None, "history": []}


def test_53_the_page_explains_points_with_the_values_of_the_domain():
    """#53: "How points work" takes every number from BWL 2's and BWL 3's modules."""
    from app.api.blacklist import POINT_RULES
    from domain import booking_rules, ratings_blacklist

    assert POINT_RULES.model_dump() == {
        "points": {Reason.LATE_CANCELLATION: 1, Reason.NO_SHOW: 2},
        "late_cancellation_hours": booking_rules.LATE_CANCELLATION.total_seconds() / 3600,
        "max_points": ratings_blacklist.MAX_POINTS,
        "suspension_days": ratings_blacklist.SUSPENSION.days,
        "expiry_days": ratings_blacklist.POINTS_EXPIRY.days,
        "mutual_free_days": ratings_blacklist.MUTUAL_FREE_WINDOW.days,
        "no_show_report_days": ratings_blacklist.RATING_WINDOW.days,
        "no_show_after_minutes": ratings_blacklist.NO_SHOW_DELAY.total_seconds() / 60,
    }
    assert (POINT_RULES.max_points, POINT_RULES.suspension_days) == (3, 120)  # as the page said


def test_fr27_each_point_with_session_reason_and_partner(pair, db: Session):
    anna, ben = pair
    cancelled = book_and_cancel_late(anna, ben, 5)
    no_show = session(db, anna, ben, timedelta(days=1))
    assert rate(anna, no_show, no_show=True).status_code == 201

    got = ben.get("/api/blacklist").json()

    assert got["points"] == 3
    assert got["suspended_until"] is None
    newest, oldest = got["history"]  # newest first: the cancellation was just now
    assert (oldest["reason"], oldest["points"], oldest["mutual"]) == ("no_show", 2, False)
    assert oldest["at"] == oldest["session_start"]  # dated at the start of the session
    assert (newest["reason"], newest["points"]) == ("late_cancellation", 1)
    assert {e["partner"] for e in got["history"]} == {"Anna Muster"}
    assert {e["format"] for e in got["history"]} == {"technical"}
    start = db.get(m.Slot, db.get(m.Booking, cancelled).slot_id).start
    assert datetime.fromisoformat(newest["session_start"]) == start


def test_fr28_the_suspension_and_its_end(pair, db: Session):
    anna, ben = pair
    for hours in (3, 5, 7, 9):
        book_and_cancel_late(anna, ben, hours)
    got = ben.get("/api/blacklist").json()
    assert got["points"] == 4
    end = datetime.fromisoformat(got["suspended_until"])
    assert timedelta(days=119) < end - datetime.now(UTC) <= timedelta(days=120)


def test_fr30_expired_points_stay_in_the_history_but_count_no_more(pair, db: Session):
    anna, ben = pair
    book_and_cancel_late(anna, ben, 3)
    move_points_back(db, timedelta(days=121))
    got = ben.get("/api/blacklist").json()
    assert got["points"] == 0
    assert len(got["history"]) == 1


def test_fr26_a_mutual_no_show_is_marked_and_free(pair, db: Session):
    anna, ben = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(anna, booking, no_show=True).status_code == 201
    assert rate(ben, booking, no_show=True).status_code == 201
    for client in (anna, ben):
        got = client.get("/api/blacklist").json()
        assert got["points"] == 0
        (point,) = got["history"]
        assert (point["mutual"], point["points"], point["counted"]) == (True, 2, 0)
        assert point["not_counted_because"] == "free_mutual"


def test_the_points_are_provisional_while_a_session_can_still_be_reported(pair, db: Session):
    """BWL 3: a no-show can be reported up to 7 days after the end and counts from the start."""
    anna, ben = pair
    session(db, anna, ben, timedelta(days=2))  # ended 2 days ago minus 1 h
    got = ben.get("/api/blacklist").json()
    left = datetime.fromisoformat(got["provisional_until"]) - datetime.now(UTC)
    assert abs(left - timedelta(days=5, hours=1)) < timedelta(minutes=1)


def test_fr27_a_third_student_sees_only_their_own_points(pair, outbox: Outbox, db: Session):
    anna, ben = pair
    book_and_cancel_late(anna, ben, 3)
    carla = TestClient(app)
    sign_up(carla, outbox, CARLA, name="Carla Muster")
    assert carla.get("/api/blacklist").json()["history"] == []
    assert anna.get("/api/blacklist").json()["history"] == []


def test_fr26_only_the_first_mutual_no_show_in_120_days_is_free(pair, db: Session):
    """Option D: a second mutual no-show within 120 days counts (code review of package G)."""
    anna, ben = pair
    for started in (timedelta(days=3), timedelta(hours=2)):
        booking = session(db, anna, ben, started)
        assert rate(anna, booking, no_show=True).status_code == 201
        assert rate(ben, booking, no_show=True).status_code == 201
    got = ben.get("/api/blacklist").json()
    assert got["points"] == 2
    newer, older = got["history"]
    assert (older["mutual"], older["counted"]) == (True, 0)
    assert (newer["mutual"], newer["counted"]) == (True, 2)


def test_fr28_points_during_a_suspension_count_for_nothing(pair, db: Session):
    anna, ben = pair
    booked = ben.post("/api/bookings", json={"slot_id": publish(anna, 30)}).json()["id"]
    for hours in (3, 5, 7, 9):  # suspended with the fourth point
        book_and_cancel_late(anna, ben, hours)
    # A fifth point now, during the suspension (from a session booked before it).
    student = db.get(m.Booking, booked).booker_id
    now = datetime.now(UTC)
    db.add(m.Point(student_id=student, reason=Reason.LATE_CANCELLATION, booking_id=booked, at=now))
    db.commit()
    got = ben.get("/api/blacklist").json()
    assert got["points"] == 4
    assert [p["counted"] for p in got["history"]] == [0, 1, 1, 1, 1]  # newest first
    assert [p["not_counted_because"] for p in got["history"]] == [
        "suspension",
        None,
        None,
        None,
        None,
    ]


def test_fr26_a_mutual_no_show_during_a_suspension_keeps_the_free_case(pair, db: Session):
    """Review of PR #28 by CS 1: status() checks the suspension first, so a mutual no-show during
    a suspension counts for nothing because of the suspension, and Ben's free mutual no-show
    (option D) is still open for the next one, after the suspension. The page says which."""
    anna, ben = pair
    during = session(db, anna, ben, timedelta(hours=3))
    after = session(db, anna, ben, timedelta(hours=2))
    for hours in (3, 5, 7, 9):  # Ben: four late cancellations, suspended for 120 days
        book_and_cancel_late(anna, ben, hours)
    for booking in (during, after):
        assert rate(anna, booking, no_show=True).status_code == 201
        assert rate(ben, booking, no_show=True).status_code == 201
    # The cancellations 125 days ago: suspended until 5 days ago. The first mutual no-show 60
    # days ago, during the suspension; the second 2 hours ago, after it.
    now = datetime.now(UTC)
    for point in db.query(m.Point):
        if point.reason is Reason.LATE_CANCELLATION:
            point.at = now - timedelta(days=125, minutes=point.id)
        elif point.booking_id == during:
            point.at = now - timedelta(days=60)
    db.commit()

    history = ben.get("/api/blacklist").json()["history"]  # newest first
    assert [(p["reason"], p["counted"], p["not_counted_because"]) for p in history] == [
        ("no_show", 0, "free_mutual"),  # after: the free case was still open
        ("no_show", 0, "suspension"),  # during the suspension
        *[("late_cancellation", 1, None)] * 4,
    ]
    # Anna was never suspended: her first mutual no-show is the free one, the second counts.
    history = anna.get("/api/blacklist").json()["history"]
    assert [(p["counted"], p["not_counted_because"]) for p in history] == [
        (2, None),
        (0, "free_mutual"),
    ]


def test_nothing_is_provisional_once_both_rated(pair, db: Session):
    anna, ben = pair
    booking = session(db, anna, ben, timedelta(days=2))
    assert rate(ben, booking, **GOOD).status_code == 201
    assert ben.get("/api/blacklist").json()["provisional_until"] is not None  # Anna may report
    assert rate(anna, booking, **GOOD).status_code == 201
    assert ben.get("/api/blacklist").json()["provisional_until"] is None


def test_not_provisional_when_no_setup_was_agreed(pair, db: Session):
    """Without a setup both agreed to, no no-show can come (A12), so nothing is provisional."""
    anna, ben = pair
    session(db, anna, ben, timedelta(days=2), agreed=False)
    assert ben.get("/api/blacklist").json()["provisional_until"] is None
