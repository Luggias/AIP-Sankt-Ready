"""The blacklist page (CS 2, package G): FR-27, FR-28, FR-30.

Read only: points come from late cancellations (FR-10, app/api/bookings.py) and no-show reports
(FR-26, app/api/ratings.py) and are never changed or deleted (NFR-4). Whether they still count
is BWL 3's status(), from the same points as the history.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import or_, select
from sqlalchemy.orm import aliased

from app import repositories
from app.api.ratings import joined_in_time, no_show_allowed
from app.api.slots import LONGEST
from app.auth import CurrentUser
from app.db import DbSession, ReleasingRoute, utcnow
from app.models import (
    Booking,
    BookingSetup,
    BookingStatus,
    Point,
    Profile,
    Rating,
    SetupAgreement,
    Slot,
    User,
)
from app.schemas import BlacklistOut, PointOut, PointRulesOut
from app.services import accounts, rules
from domain import booking_rules, ratings_blacklist
from domain.types import POINTS

router = APIRouter(tags=["blacklist"], route_class=ReleasingRoute)


@router.get("/blacklist")
def blacklist(user: CurrentUser, db: DbSession) -> BlacklistOut:
    """FR-27: only the student's own points; nobody sees anyone else's. Points that came back
    with the address (#52) belong to sessions of a deleted account of the student: there, the
    partner is the other one too, not that account (review of #73 by CS 1)."""
    now = utcnow()
    me = {user.id} | accounts.former_ids(db, user.id)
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
    points = [repositories.to_domain_point(p) for p, *_ in rows]
    # The status from the same points and reports as the history, read once, so the two always
    # agree (review of PR #28 by CS 1); as rules.status_of, which reads them itself.
    status = ratings_blacklist.status(points, now, mutual_no_show_bookings=mutual)
    counted = rules.counted_points(points, mutual)
    history = [
        PointOut(
            at=point.at,
            reason=point.reason,
            points=POINTS[point.reason],
            counted=counted[repositories.to_domain_point(point)][0],
            not_counted_because=counted[repositories.to_domain_point(point)][1],
            mutual=point.booking_id in mutual,
            session_start=slot.start,
            format=slot.format,
            partner=(owner_name if slot.owner_id not in me else booker_name) or "a deleted account",
        )
        for point, slot, booker_name, owner_name in rows
    ]
    return BlacklistOut(
        points=status.points,
        suspended_until=status.suspended_until,
        provisional_until=_provisional_until(db, me, now),
        history=history,
        rules=POINT_RULES,
    )


def _days(span: timedelta) -> int:
    return span // timedelta(days=1)


# #53: "How points work" on the blacklist page, with the values of the domain modules (BWL 2,
# BWL 3), so the page copies none of them.
rb = ratings_blacklist
POINT_RULES = PointRulesOut(
    points=dict(POINTS),
    late_cancellation_hours=booking_rules.LATE_CANCELLATION // timedelta(hours=1),
    max_points=rb.MAX_POINTS,
    suspension_days=_days(rb.SUSPENSION),
    expiry_days=_days(rb.POINTS_EXPIRY),
    mutual_free_days=_days(rb.MUTUAL_FREE_WINDOW),
    no_show_report_days=_days(rb.RATING_WINDOW),
    no_show_after_minutes=rb.NO_SHOW_DELAY // timedelta(minutes=1),
)


def _provisional_until(db: DbSession, me: set[int], now: datetime) -> datetime | None:
    """The end of the rating window of the student's last started session in which the student
    can still be reported as a no-show (ratings.no_show_allowed) and whose partner has not rated
    yet, since each rates once (FR-14). None if there is none. ``me``: the student's account and
    the deleted ones of the address, against which a no-show can still come (#52). Asked of the
    partner, not of both (code review of #73): a deleted account never rates again, so "not both"
    stayed provisional for 7 days with no report possible."""
    rows = db.execute(
        select(Booking, Slot, BookingSetup)
        .join(Slot, Slot.id == Booking.slot_id)
        .outerjoin(BookingSetup, BookingSetup.booking_id == Booking.id)
        .where(
            Booking.status == BookingStatus.ACTIVE,
            or_(Booking.booker_id.in_(me), Slot.owner_id.in_(me)),
            Slot.start <= now,
            Slot.start > now - ratings_blacklist.RATING_WINDOW - LONGEST,
        )
    ).all()
    agreed: dict[int, set[int]] = {}
    ids = [booking.id for booking, *_ in rows]
    for agreement in db.scalars(select(SetupAgreement).where(SetupAgreement.booking_id.in_(ids))):
        agreed.setdefault(agreement.booking_id, set()).add(agreement.student_id)
    joined = joined_in_time(db, [(booking.id, slot.start) for booking, slot, _ in rows])
    rated = set(
        db.execute(select(Rating.booking_id, Rating.rater_id).where(Rating.booking_id.in_(ids)))
    )
    against = {
        booking.id: booking.booker_id if booking.booker_id in me else slot.owner_id
        for booking, slot, _ in rows
    }
    partner = {
        booking.id: slot.owner_id if against[booking.id] == booking.booker_id else booking.booker_id
        for booking, slot, _ in rows
    }
    # a deleted partner reports nothing any more (code review of #73)
    gone = set(
        db.scalars(
            select(User.id).where(User.id.in_(partner.values()), User.deleted_at.is_not(None))
        )
    )
    windows = [
        slot.start + timedelta(minutes=slot.duration_minutes) + ratings_blacklist.RATING_WINDOW
        for booking, slot, setup in rows
        if (booking.id, partner[booking.id]) not in rated
        and partner[booking.id] not in gone
        # Only a report against the student changes their points: also a report back (A11) needs
        # one against them first, which was allowed then. Who joined the call in time, or whose
        # session was ended early (but for the exception of ratings.py), stays as shown (reviews
        # of #62 by CS 2).
        and no_show_allowed(
            slot.owner_id,
            booking.booker_id,
            agreed.get(booking.id, set()),
            setup,
            start=slot.start,
            ended_at=booking.ended_at,
            ended_by=booking.ended_by,
            joined=joined.get(booking.id, set()),
            against=against[booking.id],
        )
    ]
    open_ = [w for w in windows if w >= now]
    return max(open_) if open_ else None
