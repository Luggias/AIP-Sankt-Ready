"""The blacklist page (CS 2, package G): FR-27, FR-28, FR-30.

Read only: points come from late cancellations (FR-10, app/api/bookings.py) and no-show reports
(FR-26, app/api/ratings.py) and are never changed or deleted (NFR-4). Whether they still count
is BWL 3's status(), via rules.status_of.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import or_, select
from sqlalchemy.orm import aliased

from app import repositories
from app.auth import CurrentUser
from app.db import DbSession, utcnow
from app.models import Booking, BookingStatus, Point, Profile, Slot
from app.schemas import BlacklistOut, PointOut
from app.services import rules
from domain import ratings_blacklist
from domain.types import POINTS

router = APIRouter(tags=["blacklist"])


@router.get("/blacklist")
def blacklist(user: CurrentUser, db: DbSession) -> BlacklistOut:
    """FR-27: only the student's own points; nobody sees anyone else's."""
    now = utcnow()
    status = rules.status_of(db, user.id, now)
    booker, owner = aliased(Profile), aliased(Profile)
    rows = db.execute(
        select(Point, Slot, booker.name, owner.name)
        .join(Booking, Booking.id == Point.booking_id)
        .join(Slot, Slot.id == Booking.slot_id)
        .outerjoin(booker, booker.student_id == Booking.booker_id)
        .outerjoin(owner, owner.student_id == Slot.owner_id)
        .where(Point.student_id == user.id)
        .order_by(Point.at.desc(), Point.id.desc())
    ).all()
    reports = repositories.no_show_ratings(db, {p.booking_id for p, *_ in rows})
    mutual = ratings_blacklist.mutual_no_shows(reports)
    history = [
        PointOut(
            at=point.at,
            reason=point.reason,
            points=POINTS[point.reason],
            mutual=point.booking_id in mutual,
            session_start=slot.start,
            format=slot.format,
            partner=(owner_name if slot.owner_id != user.id else booker_name)
            or "a deleted account",
        )
        for point, slot, booker_name, owner_name in rows
    ]
    return BlacklistOut(
        points=status.points,
        suspended_until=status.suspended_until,
        provisional_until=_provisional_until(db, user.id, now),
        history=history,
    )


def _provisional_until(db: DbSession, student_id: int, now: datetime) -> datetime | None:
    """The end of the rating window of the student's last session that has started and can
    still be reported as a no-show; None if there is none."""
    rows = db.execute(
        select(Slot.start, Slot.duration_minutes)
        .join(Booking, Booking.slot_id == Slot.id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            or_(Booking.booker_id == student_id, Slot.owner_id == student_id),
            Slot.start <= now,
            Slot.start > now - ratings_blacklist.RATING_WINDOW - timedelta(hours=3),
        )
    ).all()
    windows = [
        start + timedelta(minutes=minutes) + ratings_blacklist.RATING_WINDOW
        for start, minutes in rows
    ]
    open_ = [w for w in windows if w >= now]
    return max(open_) if open_ else None
