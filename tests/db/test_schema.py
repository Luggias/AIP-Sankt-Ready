"""Database rules that protect the domain.

Every test runs twice: on SQLite (fast, always) and on the real Postgres schema built by the
Alembic migrations, if ``TEST_DATABASE_URL`` is set (CI does that). The Postgres run matters:
NFR-3 relies on a partial unique index, and only Postgres runs what the migrations created
(review of PR #2, finding R8). Each Postgres test runs in a transaction that is rolled back.
"""

import os
from collections.abc import Iterator
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.models as m
from app.db import Base
from domain.testing import utc
from domain.types import Format, Reason

POSTGRES_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(params=["sqlite", "postgres"])
def db(request: pytest.FixtureRequest) -> Iterator[Session]:
    if request.param == "sqlite":
        engine = create_engine("sqlite://")
        # SQLite checks foreign keys only when asked to; Postgres always does.
        event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            yield session
        engine.dispose()  # closes the in-memory database (no ResourceWarning at garbage collection)
        return

    if not POSTGRES_URL:
        pytest.skip("TEST_DATABASE_URL not set (CI runs these against the migrated schema)")
    engine = create_engine(POSTGRES_URL)
    with engine.connect() as connection:
        outer = connection.begin()
        # Every flush that fails only rolls back to a savepoint; the outer transaction is
        # rolled back at the end, so the shared database stays empty.
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        outer.rollback()
    engine.dispose()


def _slot(db: Session) -> tuple[m.Slot, int]:
    """A slot and the id of a second student who can book it."""
    # Unique addresses: the Postgres run may share a database that already has users.
    tag = uuid4().hex[:8]
    owner = m.User(email=f"owner-{tag}@student.unisg.ch", password_hash="x")
    booker = m.User(email=f"booker-{tag}@student.unisg.ch", password_hash="x")
    db.add_all([owner, booker])
    db.flush()
    slot = m.Slot(
        owner_id=owner.id,
        start=utc(2026, 12, 10, 13),
        format=Format.TECHNICAL,
        duration_minutes=60,
        online=True,
    )
    db.add(slot)
    db.flush()
    return slot, booker.id


def test_nfr3_only_one_active_booking_per_slot(db: Session):
    slot, booker_id = _slot(db)
    db.add(m.Booking(slot_id=slot.id, booker_id=booker_id))
    db.flush()
    db.add(m.Booking(slot_id=slot.id, booker_id=booker_id))
    with pytest.raises(IntegrityError):
        db.flush()


def test_cancelled_booking_frees_the_slot(db: Session):
    slot, booker_id = _slot(db)
    first = m.Booking(slot_id=slot.id, booker_id=booker_id)
    db.add(first)
    db.flush()
    first.status = m.BookingStatus.CANCELLED
    db.add(m.Booking(slot_id=slot.id, booker_id=booker_id))
    db.flush()  # no error


def test_rating_scores_must_be_1_to_5(db: Session):
    slot, booker_id = _slot(db)
    booking = m.Booking(slot_id=slot.id, booker_id=booker_id)
    db.add(booking)
    db.flush()
    db.add(
        m.Rating(
            booking_id=booking.id,
            rater_id=slot.owner_id,
            rated_id=booker_id,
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
    slot, booker_id = _slot(db)
    booking = m.Booking(slot_id=slot.id, booker_id=booker_id)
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


def test_55_the_files_go_with_their_booking(db: Session):
    """#55: ON DELETE CASCADE from the migration; #52 relies on it when an account goes."""
    slot, booker_id = _slot(db)
    booking = m.Booking(slot_id=slot.id, booker_id=booker_id)
    db.add(booking)
    db.flush()
    file = m.SessionFile(
        booking_id=booking.id,
        uploader_id=booker_id,
        name="a.pdf",
        size=5,
        sha256="0" * 64,
        content=b"%PDF-",
    )
    db.add(file)
    db.flush()
    db.execute(delete(m.Booking).where(m.Booking.id == booking.id))
    db.expire_all()
    gone = select(func.count()).where(m.SessionFile.booking_id == booking.id)
    assert db.scalar(gone) == 0
