"""Package G, step 1 (CS 2): ratings and points between the database and domain/types.py.

The rows are made directly with the ORM, without the API: these tests only check the translation
and the queries, the rules are BWL 3's (tests/domain/test_ratings_blacklist.py).
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session

import app.models as m
from app import repositories
from domain import types as d
from domain.types import Format, Reason

START = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def _user(db: Session, name: str) -> int:
    user = m.User(email=f"{name}@student.unisg.ch", password_hash="x")
    db.add(user)
    db.flush()
    return user.id


def _booking(db: Session, owner: int, booker: int, start: datetime = START) -> int:
    slot = m.Slot(
        owner_id=owner, start=start, duration_minutes=60, format=Format.TECHNICAL, online=True
    )
    db.add(slot)
    db.flush()
    booking = m.Booking(slot_id=slot.id, booker_id=booker)
    db.add(booking)
    db.flush()
    return booking.id


@pytest.fixture
def three(db: Session) -> tuple[int, int, int]:
    """Anna, Ben and Carla, by id."""
    return _user(db, "anna"), _user(db, "ben"), _user(db, "carla")


def _rating(booking_id: int, rater: int, rated: int, **scores) -> d.Rating:
    return d.Rating(
        booking_id=booking_id,
        rater_id=rater,
        rated_id=rated,
        submitted=START + timedelta(hours=2),
        **scores,
    )


GOOD = {"punctuality": 5, "engagement": 4, "preparation": 3, "performance": 2, "feedback": "Ok"}


def test_a_rating_is_stored_and_read_back_unchanged(db: Session, three):
    anna, ben, _ = three
    booking = _booking(db, anna, ben)
    rating = _rating(booking, ben, anna, **GOOD)

    repositories.add_rating(db, rating)
    db.commit()

    assert repositories.ratings_of_booking(db, booking) == [rating]
    row = db.scalar(select(m.Rating))
    assert row.submitted_at == rating.submitted
    assert repositories.to_domain_rating(row) == rating


def test_a_no_show_is_stored_without_scores(db: Session, three):
    anna, ben, _ = three
    booking = _booking(db, anna, ben)
    rating = _rating(booking, anna, ben, no_show=True)

    repositories.add_rating(db, rating)
    db.commit()

    (stored,) = repositories.ratings_of_booking(db, booking)
    assert stored.no_show
    assert (stored.punctuality, stored.performance, stored.feedback) == (None, None, "")
    assert repositories.no_show_ratings(db, [booking]) == [stored]


def test_add_rating_does_not_commit(db: Session, three):
    """Rating and point go in one transaction (FR-14, FR-26): the API commits, the repository
    does not."""
    anna, ben, _ = three
    booking = _booking(db, anna, ben)
    db.commit()

    repositories.add_rating(db, _rating(booking, ben, anna, **GOOD))
    repositories.add_point(
        db, d.Point(student_id=anna, reason=Reason.NO_SHOW, booking_id=booking, at=START)
    )
    db.rollback()

    assert db.scalar(select(m.Rating)) is None
    assert db.scalar(select(m.Point)) is None


def test_ratings_of_booking_only_this_booking(db: Session, three):
    anna, ben, carla = three
    first, second = _booking(db, anna, ben), _booking(db, anna, carla)
    repositories.add_rating(db, _rating(first, ben, anna, **GOOD))
    repositories.add_rating(db, _rating(second, carla, anna, **GOOD))
    db.commit()

    assert [r.rater_id for r in repositories.ratings_of_booking(db, first)] == [ben]


def test_ratings_received_for_several_students_in_one_query(db: Session, three):
    """FR-15: the search needs the scores of every hit; one query, not one per student."""
    anna, ben, carla = three
    first, second = _booking(db, anna, ben), _booking(db, anna, carla)
    repositories.add_rating(db, _rating(first, ben, anna, **GOOD))
    repositories.add_rating(db, _rating(first, anna, ben, **GOOD))
    repositories.add_rating(db, _rating(second, carla, anna, **GOOD))
    db.commit()

    queries = []
    event.listen(db.bind, "before_cursor_execute", lambda *a: queries.append(a[2]))
    later = START + timedelta(days=30)  # the 7 days are over: all revealed
    received = repositories.ratings_received(db, [anna, ben, carla], later)

    assert len(queries) == 1
    assert sorted(r.rater_id for r in received[anna]) == sorted([ben, carla])
    assert [r.rater_id for r in received[ben]] == [anna]
    assert received[carla] == []  # asked for, but rated by nobody


def test_points_of_one_student_oldest_first(db: Session, three):
    """FR-27: the blacklist page lists the student's points with session and reason."""
    anna, ben, _ = three
    first = _booking(db, anna, ben)
    second = _booking(db, anna, ben, START + timedelta(days=1))
    later = d.Point(
        student_id=ben, reason=Reason.NO_SHOW, booking_id=second, at=START + timedelta(days=1)
    )
    earlier = d.Point(student_id=ben, reason=Reason.LATE_CANCELLATION, booking_id=first, at=START)
    other = d.Point(student_id=anna, reason=Reason.NO_SHOW, booking_id=first, at=START)
    for point in (later, earlier, other):
        repositories.add_point(db, point)
    db.commit()

    assert repositories.points_of(db, ben) == [earlier, later]


def test_to_domain_booking_with_agreements(db: Session, three):
    """validate_rating and point_from_rating need the booking as domain type."""
    anna, ben, _ = three
    booking_id = _booking(db, anna, ben)
    db.add(m.SetupAgreement(booking_id=booking_id, student_id=ben))
    db.commit()
    booking = db.get(m.Booking, booking_id)
    slot = db.get(m.Slot, booking.slot_id)

    result = repositories.to_domain_booking(db, booking, slot)

    assert result.booking_id == booking_id
    assert (result.booker_id, result.slot.owner_id) == (ben, anna)
    assert result.slot.start == START
    assert result.slot.duration == timedelta(hours=1)
    assert result.agreed == frozenset({ben})
    assert result.booked_at == booking.created_at


def test_a_rating_is_revealed_once_answered_or_7_days_after_the_end(db: Session, three):
    """FR-16: before that, the rated student could answer a bad rating with a bad one."""
    anna, ben, _ = three
    booking = _booking(db, anna, ben)  # 09:00 to 10:00 on 1 December
    repositories.add_rating(db, _rating(booking, ben, anna, **GOOD))
    db.commit()
    end = START + timedelta(hours=1)

    assert repositories.ratings_received(db, [anna], end + timedelta(days=7)) == {anna: []}
    assert (
        len(repositories.ratings_received(db, [anna], end + timedelta(days=7, seconds=1))[anna])
        == 1
    )

    repositories.add_rating(db, _rating(booking, anna, ben, **GOOD))  # Anna answers
    db.commit()
    assert len(repositories.ratings_received(db, [anna], end)[anna]) == 1
    assert len(repositories.received_with_sessions(db, ben, end)) == 1  # Ben rated: Anna's shown
