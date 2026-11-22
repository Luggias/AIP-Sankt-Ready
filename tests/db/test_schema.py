"""Database rules that protect the domain (run on SQLite; CI repeats NFR-3 on Postgres later)."""

from datetime import timedelta

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.models as m
from app.db import Base
from domain.testing import utc
from domain.types import Reason


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    # SQLite checks foreign keys only when asked to; Postgres always does.
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _slot(db: Session) -> m.Slot:
    owner = m.User(email="a@student.unisg.ch", password_hash="x")
    booker = m.User(email="b@student.unisg.ch", password_hash="x")
    db.add_all([owner, booker])
    db.flush()
    slot = m.Slot(owner_id=owner.id, start=utc(2026, 12, 10, 13), duration_minutes=60, online=True)
    db.add(slot)
    db.flush()
    return slot


def test_nfr3_only_one_active_booking_per_slot(db: Session):
    slot = _slot(db)
    db.add(m.Booking(slot_id=slot.id, booker_id=slot.owner_id + 1))
    db.flush()
    db.add(m.Booking(slot_id=slot.id, booker_id=slot.owner_id + 1))
    with pytest.raises(IntegrityError):
        db.flush()


def test_cancelled_booking_frees_the_slot(db: Session):
    slot = _slot(db)
    first = m.Booking(slot_id=slot.id, booker_id=slot.owner_id + 1)
    db.add(first)
    db.flush()
    first.status = m.BookingStatus.CANCELLED
    db.add(m.Booking(slot_id=slot.id, booker_id=slot.owner_id + 1))
    db.flush()  # no error


def test_rating_scores_must_be_1_to_5(db: Session):
    slot = _slot(db)
    booking = m.Booking(slot_id=slot.id, booker_id=slot.owner_id + 1)
    db.add(booking)
    db.flush()
    db.add(
        m.Rating(
            booking_id=booking.id,
            rater_id=slot.owner_id,
            rated_id=slot.owner_id + 1,
            submitted_at=utc(2026, 12, 10, 15) + timedelta(hours=1),
            punctuality=6,
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()


def test_email_must_be_stored_lower_case(db: Session):
    db.add(m.User(email="Max@student.unisg.ch", password_hash="x"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_user_with_history_cannot_be_hard_deleted(db: Session):
    """Review of PR #2: deleting an account must not wipe points or ratings (NFR-4, FR-27)."""
    slot = _slot(db)
    booking = m.Booking(slot_id=slot.id, booker_id=slot.owner_id + 1)
    db.add(booking)
    db.flush()
    db.add(
        m.Point(
            student_id=booking.booker_id,
            reason=Reason.NO_SHOW,
            booking_id=booking.id,
            at=utc(2026, 12, 10, 15),
        )
    )
    db.flush()
    db.delete(db.get(m.User, booking.booker_id))
    with pytest.raises(IntegrityError):
        db.flush()
