"""Translate between database rows and the frozen dataclasses of domain/types.py.

The BWL modules only ever see domain types: no SQLAlchemy objects, all times aware UTC.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models as m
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
        format=slot.format,
        online=slot.online,
        booked=booked,
    )


def to_domain_profile(profile: Profile) -> d.Profile:
    return d.Profile(
        student_id=profile.student_id,
        programme=profile.programme,
        semester=profile.semester,
        tracks=frozenset(d.Track(t) for t in profile.tracks),
        gpa=profile.gpa,
        internships={
            1: profile.internships_tier1,
            2: profile.internships_tier2,
            3: profile.internships_tier3,
        },
        languages=frozenset(profile.languages),
        target_firms=frozenset(profile.target_firms),
    )


def points_of_students_with_a_point_since(db: Session, since: datetime) -> dict[int, list[d.Point]]:
    """FR-27, FR-28: all points of every student who received one at or after ``since``. Only
    those can be suspended or hold points (domain/ratings_blacklist.py: a suspension lasts 120
    days from a point, and points expire 120 days after the last one), but status() needs their
    whole history."""
    recent = select(m.Point.student_id).where(m.Point.at >= since).distinct()
    points: dict[int, list[d.Point]] = defaultdict(list)
    for row in db.scalars(select(m.Point).where(m.Point.student_id.in_(recent))):
        points[row.student_id].append(
            d.Point(
                student_id=row.student_id, reason=row.reason, booking_id=row.booking_id, at=row.at
            )
        )
    return dict(points)


def no_show_ratings(db: Session, booking_ids: Iterable[int]) -> list[d.Rating]:
    """FR-26: the no-show reports of these bookings, from both participants, for mutual_no_shows."""
    rows = db.scalars(
        select(m.Rating).where(m.Rating.booking_id.in_(list(booking_ids)), m.Rating.no_show)
    )
    return [
        d.Rating(
            booking_id=r.booking_id,
            rater_id=r.rater_id,
            rated_id=r.rated_id,
            submitted=r.submitted_at,
            no_show=True,
        )
        for r in rows
    ]
