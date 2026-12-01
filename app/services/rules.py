"""The business rules of BWL 1-3, called from the API, with a stand-in until a module is done.

The plan (section 2) says: the pages must work before the BWL modules are finished. Each
function here calls the module first; while it still raises NotImplementedError, a simple
stand-in with the same meaning runs instead. Once BWL 2 / BWL 3 fill in their functions, these
stand-ins stop running without any change here. Tests for the rules themselves belong to the
BWL modules (tests/domain/), not to this file.

suspended_students has no stand-in any more: it runs BWL 3's status() (merged with PR #12) on the
stored points; tests in tests/api/test_suspension.py.
"""

from contextlib import suppress
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app import repositories
from domain import booking_rules, matching, ratings_blacklist
from domain.booking_rules import SetupStatus
from domain.firms import firm_key
from domain.matching import Criteria, Match
from domain.types import Booking, Gpa, Point, Profile, Reason, Slot, Track


def can_book(booker_id: int, slot: Slot, suspended: set[int], now: datetime) -> bool:
    """FR-7, FR-29 (BWL 2): free, in the future, not one's own, booker not suspended."""
    try:
        return booking_rules.can_book(booker_id, slot, suspended, now)
    except NotImplementedError:
        return (
            not slot.booked
            and slot.start > now
            and slot.owner_id != booker_id
            and booker_id not in suspended
        )


def suspensions(db: Session, now: datetime) -> dict[int, datetime]:
    """FR-28 (BWL 3): who is suspended right now, and until when, by BWL 3's status() for each
    student with a recent point. Points come from late cancellations (FR-10, app/api/bookings.py)
    and, once package G stores ratings, from no-show reports (FR-26); mutual reports follow
    option D."""
    since = now - max(ratings_blacklist.SUSPENSION, ratings_blacklist.POINTS_EXPIRY)
    points = repositories.points_of_students_with_a_point_since(db, since)
    if not points:
        return {}
    bookings = {p.booking_id for student in points.values() for p in student}
    mutual = ratings_blacklist.mutual_no_shows(repositories.no_show_ratings(db, bookings))
    found = {}
    for student_id, student_points in points.items():
        status = ratings_blacklist.status(student_points, now, mutual_no_show_bookings=mutual)
        if status.suspended_until is not None:
            found[student_id] = status.suspended_until
    return found


def status_of(db: Session, student_id: int, now: datetime) -> ratings_blacklist.Status:
    """FR-27, FR-28 (BWL 3's status) for one student, the same way as suspensions(): all their
    points, with the no-show reports of both participants of those bookings (option D)."""
    points = repositories.points_of(db, student_id)
    reports = repositories.no_show_ratings(db, {p.booking_id for p in points})
    mutual = ratings_blacklist.mutual_no_shows(reports)
    return ratings_blacklist.status(points, now, mutual_no_show_bookings=mutual)


def counted_points(points: list[Point], mutual: set[int]) -> dict[Point, tuple[int, str | None]]:
    """FR-27: what each point added when it came, as BWL 3's status() counts it, and why it
    added nothing: "suspension" (it came during a suspension, which status() checks first) or
    "free_mutual" (the student's free mutual no-show, option D). Asked of status() itself, with
    and without the point at its own time, so the page never follows rules of its own (code
    reviews of package G)."""
    order = sorted(set(points), key=lambda p: (p.at, p.booking_id, p.reason.value))
    counted = {}
    for i, point in enumerate(order):
        before = ratings_blacklist.status(order[:i], point.at, mutual_no_show_bookings=mutual)
        after = ratings_blacklist.status(order[: i + 1], point.at, mutual_no_show_bookings=mutual)
        added = max(after.points - before.points, 0)
        why = None
        if added == 0:
            suspended = before.suspended_until is not None and point.at < before.suspended_until
            if suspended:
                why = "suspension"
            elif point.reason is Reason.NO_SHOW and point.booking_id in mutual:
                why = "free_mutual"
        counted[point] = (added, why)
    return counted


def public_scores(
    db: Session, student_ids, now: datetime
) -> dict[int, tuple[dict[str, float] | None, int]]:
    """FR-15 (BWL 3's scores): what others see of each student's revealed ratings (see
    repositories.ratings_received), in one query, with how many ratings with scores they come
    from. Only punctuality, engagement and preparation; performance and feedback stay private
    (FR-16)."""
    received = repositories.ratings_received(db, student_ids, now)
    return {
        sid: (ratings_blacklist.scores(ratings), _with_scores(ratings))
        for sid, ratings in received.items()
    }


def _with_scores(ratings) -> int:
    """How many ratings the scores come from. Asked of BWL 3's scores() itself, one rating at a
    time (repeated up to the minimum it needs), so the number always follows its rule of which
    ratings count, instead of a copy of it (review of PR #28 by CS 1). [Proposed to BWL 3:
    scores() returns the number as well.]"""
    need = ratings_blacklist.MIN_RATINGS_FOR_SCORES
    return sum(ratings_blacklist.scores([r] * need) is not None for r in ratings)


def suspended_students(db: Session, now: datetime) -> set[int]:
    """FR-28, FR-29: the students suspended right now (see suspensions)."""
    return set(suspensions(db, now))


_GPA_RANK = {Gpa.HIGH: 3, Gpa.MID: 2, Gpa.LOW: 1}


def find_partners(
    searcher_id: int,
    criteria: Criteria,
    profiles: list[Profile],
    slots: list[Slot],
    suspended: set[int],
    now: datetime,
    scores: dict[int, dict[str, float] | None] | None = None,
) -> list[Match]:
    """FR-5, FR-6, FR-29 (BWL 1): matching students with their free future slots.

    Stand-in with the rules BWL 1 wrote down in their draft (PR #1, 21.11.2026), as confirmed in
    Session 2: only free future slots of the searched format count (the format belongs to the
    slot); one of the profile's tracks equals the searched one, and it shares at least one
    language and (if given) one programme with the search; semester "this or higher"; GPA "this
    category or better" (no GPA does not pass); tier "at least one internship in it"; firm: one
    of the target firms, compared with firm_key. Sorted by the earliest free slot, then the
    average of the FR-15 scores (none last), then student id.
    """
    try:
        return matching.find_partners(
            searcher_id, criteria, profiles, slots, suspended, now, scores
        )
    except NotImplementedError:
        pass
    scores = scores or {}
    free: dict[int, list[Slot]] = {}
    for slot in sorted(slots, key=lambda s: s.start):
        if not slot.booked and slot.start > now and slot.format == criteria.format:
            free.setdefault(slot.owner_id, []).append(slot)
    matches = [
        Match(profile=p, free_slots=free[p.student_id], scores=scores.get(p.student_id))
        for p in profiles
        if p.student_id != searcher_id
        and p.student_id not in suspended
        and p.student_id in free
        and _meets(p, criteria)
    ]
    return sorted(matches, key=_order)


def _order(m: Match) -> tuple:
    average = sum(m.scores.values()) / len(m.scores) if m.scores else None
    return (m.free_slots[0].start, average is None, -(average or 0), m.profile.student_id)


def _meets(p: Profile, c: Criteria) -> bool:
    return (
        c.track in p.tracks
        and not c.languages.isdisjoint(p.languages)
        and (not c.programmes or p.programme in c.programmes)
        and (c.semester is None or p.semester >= c.semester)
        and (c.gpa is None or (p.gpa is not None and _GPA_RANK[p.gpa] >= _GPA_RANK[c.gpa]))
        and (c.tier is None or p.internships.get(c.tier, 0) >= 1)
        and (c.firm is None or firm_key(c.firm) in {firm_key(f) for f in p.target_firms})
    )


REMIND_BEFORE = timedelta(hours=48)
CANCEL_BEFORE = timedelta(hours=24)
# The reminder of FR-12 goes out at least this long before the deadline; later it is not sent, and
# without a reminder the deadline does not apply (review of PR #14 by CS 2, eighth round: a
# reminder held back by the mail limits came 10 minutes before the cancellation). Harmless: without
# an agreed setup there is no no-show either (package G).
REMIND_AT_LEAST = timedelta(hours=12)


def setup_status(booking: Booking, now: datetime) -> SetupStatus:
    """FR-12 (BWL 2): confirmed once both agreed; otherwise remind from 48 h and cancel from 24 h
    before the start. Bookings made less than 24 h before the start have no deadline
    (Session 2, 24.11.2026)."""
    try:
        return booking_rules.setup_status(booking, now)
    except NotImplementedError:
        pass
    start = booking.slot.start
    if {booking.booker_id, booking.slot.owner_id} <= booking.agreed:
        return SetupStatus.CONFIRMED
    if booking.booked_at > start - CANCEL_BEFORE:
        return SetupStatus.PENDING
    if now >= start - CANCEL_BEFORE:
        return SetupStatus.CANCEL
    if now >= start - REMIND_BEFORE:
        return SetupStatus.REMIND
    return SetupStatus.PENDING


def setup_deadline(booked_at: datetime, start: datetime) -> datetime | None:
    """FR-12 for the pages (review of PR #8): when both must have agreed to the setup, or None for
    a booking made less than 24 h before the start. The same rule as setup_status above; if BWL 2
    changes the deadline there, change it here too."""
    deadline = start - CANCEL_BEFORE
    return deadline if booked_at <= deadline else None


LATE_CANCEL = timedelta(hours=24)  # FR-10


def cancellation_points(cancelled_at: datetime, start: datetime) -> int:
    """FR-10 (BWL 2): 1 point for cancelling less than 24 h before the start, else 0; exactly 24 h
    before is still free. Cancelling after the start never gets here: the API refuses it (CS 1,
    review of PR #11)."""
    try:
        return booking_rules.cancellation_points(cancelled_at, start)
    except NotImplementedError:
        return 1 if start - cancelled_at < LATE_CANCEL else 0


def free_cancel_until(start: datetime) -> datetime:
    """FR-10 for the pages: until when cancelling gives no point. The same rule as
    cancellation_points above; if BWL 2 changes it there, change it here too."""
    return start - LATE_CANCEL


# FR-13: "detailed sub-feedback points per target track". Stand-in for BWL 3 (issue #36, decided
# by Lukas as PO on 1.12.2026): per point of the chosen track one of three levels, each optional,
# only for the rated student (FR-16). Once BWL 3's module has validate_sub_feedback and these
# lists, they apply instead.
SUB_LEVELS = ("strong", "ok", "work_on")
SUB_FEEDBACK: dict[Track, tuple[str, ...]] = {
    Track.CONSULTING: ("structure", "math", "synthesis", "communication"),
    Track.IB: ("technicals", "market", "story", "precision"),
    Track.PE: ("judgement", "modelling", "industry", "communication"),
    Track.LAW: ("legal_reasoning", "argument", "language", "commercial"),
    Track.OTHER: ("problem_solving", "communication", "knowledge", "motivation"),
}


def sub_feedback_errors(
    no_show: bool, track: Track | None, points: dict[str, str], rated_tracks: list[str]
) -> list[str]:
    """FR-13 (BWL 3, stand-in): messages for the student, [] if valid. The allow-list of points
    and levels always applies here, also once BWL 3 has its own check, which is added on top
    (security review of FR-13). Whether the track is one of the rated student's is the app's
    check: domain/ does not know the profiles. Issue #36 proposes the check inside
    validate_rating; until it is agreed there, this hook looks for validate_sub_feedback, and
    switching to BWL 3's version may need a change here."""
    errors: list[str] = []
    if no_show and (track is not None or points):
        errors.append("A no-show rating has no feedback per track.")
    elif track is None and points:
        errors.append("Choose the track the feedback is for.")
    elif track is not None:
        allowed = SUB_FEEDBACK[track]
        if any(key not in allowed for key in points):
            errors.append("This feedback point does not belong to the chosen track.")
        if any(level not in SUB_LEVELS for level in points.values()):
            errors.append("Each feedback point is strong, ok or work on it.")
    validate = getattr(ratings_blacklist, "validate_sub_feedback", None)
    if validate is not None:
        with suppress(NotImplementedError):
            errors += [e for e in validate(no_show, track, points) if e not in errors]
    if track is not None and track.value not in rated_tracks:
        errors.append("Choose one of the tracks your partner prepares for.")
    return errors
