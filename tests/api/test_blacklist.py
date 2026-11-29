"""Package G, step 6 (CS 2): the blacklist page, GET /api/blacklist (FR-27, FR-28, FR-30)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.models as m
from app.main import app
from tests.api.conftest import Outbox, sign_up
from tests.api.test_ratings import BEN, CARLA, rate, session
from tests.api.test_suspension import book_and_cancel_late, move_points_back


@pytest.fixture
def pair(client: TestClient, outbox: Outbox):
    """Anna publishes, Ben books (as in test_ratings.py)."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    return client, ben


def test_fr27_no_points(pair):
    _, ben = pair
    assert ben.get("/api/blacklist").json() == {
        "points": 0,
        "suspended_until": None,
        "provisional_until": None,
        "history": [],
    }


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
        assert point["mutual"] is True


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
