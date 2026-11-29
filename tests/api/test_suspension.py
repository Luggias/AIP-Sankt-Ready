"""FR-28, FR-29, FR-30 in the app (CS 1): suspended_students runs BWL 3's status() on the stored
points. No stand-in any more: more than 3 points suspend for 120 days, a suspended student can
neither book nor publish and is not found (FR-29). Points come from late cancellations (FR-10)
and, once package G stores ratings, from no-show reports (FR-26, option D for mutual ones).
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models as m
from app.main import app
from app.services import rules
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
