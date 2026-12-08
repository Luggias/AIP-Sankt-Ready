"""Translate between database rows and the frozen dataclasses of domain/types.py.

The BWL modules only ever see domain types: no SQLAlchemy objects, all times aware UTC.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, aliased

import app.models as m
from app.models import Booking, BookingStatus, Profile, SetupAgreement, Slot
from domain import types as d
from domain.ratings_blacklist import RATING_WINDOW


def rating_closes_at(slot: Slot) -> datetime:
    """FR-13, FR-14: when the window for rating a session closes, the scheduled end plus 7 days.
    The one place in the app for it (review of #74 by CS 1); validate_rating of BWL 3 uses the same
    end (domain/ratings_blacklist.py), which tests/api/test_ratings.py checks at the boundary."""
    return slot.start + timedelta(minutes=slot.duration_minutes) + RATING_WINDOW


def is_booked(db: Session, slot_id: int) -> bool:
    return (
        db.scalar(
            select(Booking.id).where(
                Booking.slot_id == slot_id, Booking.status == BookingStatus.ACTIVE
            )
        )
        is not None
    )


# #32 (from the ninth round of the review of PR #14, agreed by CS 1, to confirm with BWL 2): a
# suspension (FR-29) cancels every upcoming session of a student at once, with a mail to each
# partner, so their number is bounded: at most MAX_UPCOMING_BOOKINGS that the student booked and
# MAX_BOOKED_OWN_SLOTS that others booked in their slots, 30 sessions and 31 mails at most (review
# of PR #35 by CS 2: only the booked ones counted, so 15 bookings and 30 booked own slots made 46).
# Apart, not one limit for both roles (second round): with 15 for both, one account that booked
# 15 slots of someone left her unable to book anyone, for free and every week. And at most
# MAX_SESSIONS_PER_PAIR between the same two students, so one account cannot take all the slots
# of someone: it takes 5 accounts to fill the 15 of a student's slots.
MAX_UPCOMING_BOOKINGS = 15
MAX_BOOKED_OWN_SLOTS = 15
MAX_SESSIONS_PER_PAIR = 3


def _upcoming(now: datetime):
    return (Booking.status == BookingStatus.ACTIVE) & (Slot.start > now)


def _count(db: Session, now: datetime, *where) -> int:
    return db.scalar(
        select(func.count())
        .select_from(Booking)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(_upcoming(now), *where)
    )


def booking_limit(db: Session, booker_id: int, owner_id: int, now: datetime) -> str | None:
    """Which limit above a booking of a slot of ``owner_id`` by ``booker_id`` would break:
    "bookings", "pair", "own slots" (of the owner) or None."""
    if _count(db, now, Booking.booker_id == booker_id) >= MAX_UPCOMING_BOOKINGS:
        return "bookings"
    together = or_(
        (Booking.booker_id == booker_id) & (Slot.owner_id == owner_id),
        (Booking.booker_id == owner_id) & (Slot.owner_id == booker_id),
    )
    if _count(db, now, together) >= MAX_SESSIONS_PER_PAIR:
        return "pair"
    if _count(db, now, Slot.owner_id == owner_id) >= MAX_BOOKED_OWN_SLOTS:
        return "own slots"
    return None


def owners_not_bookable(db: Session, student_id: int, now: datetime) -> set[int]:
    """Students whose slots ``student_id`` cannot book for a limit above (the search hides them):
    MAX_BOOKED_OWN_SLOTS of their slots are booked, or the two have MAX_SESSIONS_PER_PAIR."""
    full = set(
        db.scalars(
            select(Slot.owner_id)
            .join(Booking, Booking.slot_id == Slot.id)
            .where(_upcoming(now))
            .group_by(Slot.owner_id)
            .having(func.count() >= MAX_BOOKED_OWN_SLOTS)
        )
    )
    partner = case((Booking.booker_id == student_id, Slot.owner_id), else_=Booking.booker_id)
    pairs = db.scalars(
        select(partner)
        .select_from(Booking)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(_upcoming(now), or_(Booking.booker_id == student_id, Slot.owner_id == student_id))
        .group_by(partner)
        .having(func.count() >= MAX_SESSIONS_PER_PAIR)
    )
    return full | set(pairs)


def to_domain_slot(slot: Slot, booked: bool) -> d.Slot:
    """`booked` is derived: a slot is booked while it has an active booking. Track and languages
    (#49) go to BWL 1's find_partners (#56): the track as a Track (the column gives one; a text
    would never equal it), the languages as a frozenset (the JSON column gives a list, and the
    frozen Slot must stay hashable). A slot from before #49 has None and an empty set."""
    return d.Slot(
        slot_id=slot.id,
        owner_id=slot.owner_id,
        start=slot.start,
        duration=timedelta(minutes=slot.duration_minutes),
        format=slot.format,
        online=slot.online,
        booked=booked,
        track=slot.track,
        languages=frozenset(slot.languages or ()),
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
        points[row.student_id].append(to_domain_point(row))
    return dict(points)


def no_show_ratings(db: Session, booking_ids: Iterable[int]) -> list[d.Rating]:
    """FR-26: the no-show reports of these bookings, from both participants, for mutual_no_shows."""
    rows = db.scalars(
        select(m.Rating).where(m.Rating.booking_id.in_(list(booking_ids)), m.Rating.no_show)
    )
    return [to_domain_rating(r) for r in rows]


# Package G (CS 2): ratings and points. Nothing here commits: the rating API stores a rating and
# its no-show point in one transaction (FR-14, FR-26). There is no update or delete (NFR-4).


def to_domain_booking(db: Session, booking: Booking, slot: Slot) -> d.Booking:
    """For validate_rating and point_from_rating; ``slot`` is the booking's slot."""
    agreed = db.scalars(
        select(SetupAgreement.student_id).where(SetupAgreement.booking_id == booking.id)
    )
    return d.Booking(
        booking_id=booking.id,
        slot=to_domain_slot(slot, booked=booking.status == BookingStatus.ACTIVE),
        booker_id=booking.booker_id,
        agreed=frozenset(agreed),
        booked_at=booking.created_at,
        moved_at=booking.moved_at,
    )


def to_domain_rating(row: m.Rating) -> d.Rating:
    return d.Rating(
        booking_id=row.booking_id,
        rater_id=row.rater_id,
        rated_id=row.rated_id,
        submitted=row.submitted_at,
        no_show=row.no_show,
        punctuality=row.punctuality,
        engagement=row.engagement,
        preparation=row.preparation,
        performance=row.performance,
        feedback=row.feedback,
    )


def to_domain_point(row: m.Point) -> d.Point:
    return d.Point(
        student_id=row.student_id, reason=row.reason, booking_id=row.booking_id, at=row.at
    )


def add_rating(
    db: Session, rating: d.Rating, track: str | None = None, sub_feedback: dict | None = None
) -> None:
    """``track``, ``sub_feedback``: FR-13, stored next to BWL 3's Rating until its type has them
    (issue #36)."""
    db.add(
        m.Rating(
            booking_id=rating.booking_id,
            rater_id=rating.rater_id,
            rated_id=rating.rated_id,
            submitted_at=rating.submitted,
            no_show=rating.no_show,
            punctuality=rating.punctuality,
            engagement=rating.engagement,
            preparation=rating.preparation,
            performance=rating.performance,
            feedback=rating.feedback,
            track=track,
            sub_feedback=sub_feedback or {},
        )
    )


def sub_feedback_received(
    db: Session, student_id: int, booking_ids: Iterable[int]
) -> dict[int, tuple[str | None, dict[str, dict]]]:
    """FR-13, FR-16: per booking, the track and the feedback sheet the student received there (one
    rating per booking can be about them). Only for the student themselves. Only the score and the
    comment of each criterion; entries of the first draft (a level as text, only ever in local
    databases) are left out."""
    rows = db.execute(
        select(m.Rating.booking_id, m.Rating.track, m.Rating.sub_feedback).where(
            m.Rating.rated_id == student_id, m.Rating.booking_id.in_(list(booking_ids))
        )
    )
    return {
        booking: (
            track,
            {
                key: {part: point.get(part) for part in ("score", "comment")}
                for key, point in (sub or {}).items()
                if isinstance(point, dict)
            },
        )
        for booking, track, sub in rows
    }


def add_point(db: Session, point: d.Point) -> None:
    db.add(
        m.Point(
            student_id=point.student_id,
            reason=point.reason,
            booking_id=point.booking_id,
            at=point.at,
        )
    )


def ratings_of_booking(db: Session, booking_id: int) -> list[d.Rating]:
    """FR-14: the ratings already given for this booking (``existing`` of validate_rating)."""
    rows = db.scalars(
        select(m.Rating).where(m.Rating.booking_id == booking_id).order_by(m.Rating.id)
    )
    return [to_domain_rating(r) for r in rows]


def _revealed_received(
    db: Session, student_ids: list[int], now: datetime
) -> list[tuple[d.Rating, Slot]]:
    """The ratings these students received that are revealed (FR-16, review of package G): a
    rating counts and can be read once the rated student has rated that session as well, or
    once the 7 days for rating it are over. Before that, the rated student could see it and
    answer a bad rating with a bad one. A rating by a deleted account (#52) too: it can no longer
    be rated, but reported as a no-show, which is the answer here (review of #73 by CS 1). One
    query; newest session first."""
    answer = aliased(m.Rating)
    rows = db.execute(
        select(m.Rating, Slot, answer.id)
        .join(Booking, Booking.id == m.Rating.booking_id)
        .join(Slot, Slot.id == Booking.slot_id)
        .outerjoin(
            answer,
            (answer.booking_id == m.Rating.booking_id) & (answer.rater_id == m.Rating.rated_id),
        )
        .where(m.Rating.rated_id.in_(student_ids))
        .order_by(Slot.start.desc(), m.Rating.id.desc())
    ).all()
    return [
        (to_domain_rating(rating), slot)
        for rating, slot, answered in rows
        if answered is not None or now > rating_closes_at(slot)
    ]


def ratings_received(
    db: Session, student_ids: Iterable[int], now: datetime
) -> dict[int, list[d.Rating]]:
    """FR-15: the revealed ratings each of these students received, in one query (the search
    asks for all its hits at once). Every student asked for is a key, also without ratings."""
    ids = list(student_ids)
    received: dict[int, list[d.Rating]] = {i: [] for i in ids}
    for rating, _ in _revealed_received(db, ids, now):
        received[rating.rated_id].append(rating)
    return received


def points_of(db: Session, student_id: int) -> list[d.Point]:
    """FR-27: every point of one student, oldest first; which still count is status()'s call."""
    rows = db.scalars(
        select(m.Point).where(m.Point.student_id == student_id).order_by(m.Point.at, m.Point.id)
    )
    return [to_domain_point(r) for r in rows]


def received_with_sessions(
    db: Session, student_id: int, now: datetime
) -> list[tuple[d.Rating, Slot]]:
    """FR-16: the revealed ratings the student received, each with the slot of its session,
    newest session first. Only for the student themselves: performance and feedback are
    private."""
    return _revealed_received(db, [student_id], now)
