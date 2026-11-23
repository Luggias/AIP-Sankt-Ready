"""Translate between database rows and the frozen dataclasses of domain/types.py.

The BWL modules only ever see domain types: no SQLAlchemy objects, all times aware UTC.
"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Booking, BookingStatus, Profile, Slot
from domain import types as d


def is_booked(db: Session, slot_id: int) -> bool:
    return (
        db.scalar(
            select(Booking.id).where(
                Booking.slot_id == slot_id, Booking.status == BookingStatus.ACTIVE
            )
        )
        is not None
    )


def to_domain_slot(slot: Slot, booked: bool) -> d.Slot:
    """`booked` is derived: a slot is booked while it has an active booking."""
    return d.Slot(
        slot_id=slot.id,
        owner_id=slot.owner_id,
        start=slot.start,
        duration=timedelta(minutes=slot.duration_minutes),
        online=slot.online,
        booked=booked,
    )


def to_domain_profile(profile: Profile) -> d.Profile:
    return d.Profile(
        student_id=profile.student_id,
        programme=profile.programme,
        semester=profile.semester,
        tracks=frozenset(d.Track(t) for t in profile.tracks),
        formats=frozenset(d.Format(f) for f in profile.formats),
        gpa=profile.gpa,
        internships={
            1: profile.internships_tier1,
            2: profile.internships_tier2,
            3: profile.internships_tier3,
        },
        languages=frozenset(profile.languages),
        target_firms=frozenset(profile.target_firms),
    )
