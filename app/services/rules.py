"""The business rules of BWL 1-3, called from the API, with a stand-in until a module is done.

The plan (section 2) says: the pages must work before the BWL modules are finished. Each
function here calls the module first; while it still raises NotImplementedError, a simple
stand-in with the same meaning runs instead. Once BWL 2 / BWL 3 fill in their functions, these
stand-ins stop running without any change here. Tests for the rules themselves belong to the
BWL modules (tests/domain/), not to this file.

suspended_students has no stand-in any more: it runs BWL 3's status() (merged with PR #12) on the
stored points; tests in tests/api/test_suspension.py.
"""

import inspect
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app import repositories
from domain import booking_rules, matching, ratings_blacklist
from domain.booking_rules import SetupStatus
from domain.firms import firm_key
from domain.matching import Criteria, Match
from domain.types import Booking, Format, Gpa, Point, Profile, Reason, Slot, Track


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
    from (ratings_with_scores: the same rule as scores(), issue #29). Only punctuality,
    engagement and preparation; performance and feedback stay private (FR-16)."""
    received = repositories.ratings_received(db, student_ids, now)
    return {
        sid: (ratings_blacklist.scores(ratings), ratings_blacklist.ratings_with_scores(ratings))
        for sid, ratings in received.items()
    }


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


# FR-12: the deadlines of BWL 2's module, not a copy of them (B4 of the review of #11 by CS 1, done
# in #45 after the review by CS 2). setup_status below is BWL 2's since #11; its stand-in no longer
# runs. The app's own is REMIND_AT_LEAST from the reviews of #14, used by the tick (jobs.py) and
# the setup page (api/setup.py), not by setup_status.
REMIND_BEFORE = booking_rules.SETUP_REMIND
CANCEL_BEFORE = booking_rules.SETUP_CANCEL
# The reminder of FR-12 goes out at least this long before the deadline; later it is not sent, and
# without a reminder the deadline does not apply (review of PR #14 by CS 2, eighth round: a
# reminder held back by the mail limits came 10 minutes before the cancellation). Harmless: without
# an agreed setup there is no no-show either (package G).
REMIND_AT_LEAST = timedelta(hours=12)


def setup_status(booking: Booking, now: datetime) -> SetupStatus:
    """FR-12 (BWL 2): confirmed once both agreed; otherwise remind from 48 h and cancel from 24 h
    before the start. Bookings made less than 24 h before the start have no deadline
    (Session 2, 24.11.2026), nor sessions moved then (#57)."""
    try:
        return booking_rules.setup_status(booking, now)
    except NotImplementedError:
        pass
    start = booking.slot.start
    if {booking.booker_id, booking.slot.owner_id} <= booking.agreed:
        return SetupStatus.CONFIRMED
    if time_fixed(booking.booked_at, booking.moved_at) > start - CANCEL_BEFORE:
        return SetupStatus.PENDING
    if now >= start - CANCEL_BEFORE:
        return SetupStatus.CANCEL
    if now >= start - REMIND_BEFORE:
        return SetupStatus.REMIND
    return SetupStatus.PENDING


def setup_deadline(
    booked_at: datetime, start: datetime, moved_at: datetime | None = None
) -> datetime | None:
    """FR-12 for the pages (review of PR #8): when both must have agreed to the setup, or None for
    a booking made, or a session last moved (#57), less than 24 h before the start. The same rule
    as setup_status above; if BWL 2 changes the deadline there, change it here too."""
    deadline = start - CANCEL_BEFORE
    return deadline if time_fixed(booked_at, moved_at) <= deadline else None


def time_fixed(booked_at: datetime, moved_at: datetime | None) -> datetime:
    """FR-12, #57 (BWL 2's setup_status): when the session got its current time, at the booking
    or at the last accepted new time (bookings.moved_at), whichever is later."""
    return moved_at if moved_at is not None and moved_at > booked_at else booked_at


LATE_CANCEL = timedelta(hours=24)  # FR-10


def cancellation_points(
    cancelled_at: datetime, start: datetime, *, agreed_by_both: bool = False
) -> int:
    """FR-10 (BWL 2): 1 point for cancelling less than 24 h before the start, else 0; exactly 24 h
    before is still free. Cancelling after the start never gets here: the API refuses it (CS 1,
    review of PR #11). #54: 0 when both agreed to the cancellation, also shortly before the start.

    BWL 2 adds ``agreed_by_both`` in #57; until their version has it, the app gives 0 itself."""
    if agreed_by_both and not _takes(booking_rules.cancellation_points, "agreed_by_both"):
        return 0
    extra = {"agreed_by_both": True} if agreed_by_both else {}
    try:
        return booking_rules.cancellation_points(cancelled_at, start, **extra)
    except NotImplementedError:
        return 0 if agreed_by_both else 1 if start - cancelled_at < LATE_CANCEL else 0


def can_move(booking: Booking, new_start: datetime, suspended: set[int], now: datetime) -> bool:
    """#54 (BWL 2's can_move from #57): a session may move to ``new_start`` while it has not
    started, to a new start in the future that differs from the current one, and while neither
    student is suspended (FR-29). What needs the database (90 days ahead at most, no overlap with
    other slots or sessions) the API checks itself (app/api/session_changes.py). Until BWL 2's
    function is on main, the same rule here."""
    rule = getattr(booking_rules, "can_move", None)
    if rule is not None:
        try:
            return rule(booking, new_start, suspended, now)
        except NotImplementedError:
            pass
    start = booking.slot.start
    return (
        now < start
        and now < new_start != start
        and booking.booker_id not in suspended
        and booking.slot.owner_id not in suspended
    )


def _takes(function, name: str) -> bool:
    """The function has a parameter of that name (a module of BWL 2 from before #57 has not)."""
    return name in inspect.signature(function).parameters


def free_cancel_until(start: datetime) -> datetime:
    """FR-10 for the pages: until when cancelling gives no point. The same rule as
    cancellation_points above; if BWL 2 changes it there, change it here too."""
    return start - LATE_CANCEL


# FR-13: "detailed sub-feedback points per target track" (issue #36). The criteria, the 1-5
# scale with its anchors and the check are BWL 3's (domain/ratings_blacklist.py, SUB_FEEDBACK
# per format and track, validate_sub_feedback); the app adds what domain/ cannot know.


def sub_feedback_errors(
    no_show: bool,
    track: Track | None,
    points: dict[str, dict],
    rated_tracks: list[str],
    slot_format: Format,
) -> list[str]:
    """FR-13: messages for the student, [] if valid. BWL 3's check of the criteria, scores and
    comments for the session's format and the chosen track, then the app's own: the track must
    be one the rated student prepares for (domain/ does not know the profiles)."""
    # require_score (#53, issue #58): the performance is the mean of the sheet's scores
    errors = ratings_blacklist.validate_sub_feedback(
        no_show, track, points, slot_format=slot_format, require_score=True
    )
    # Without a profile or tracks (a deleted account, #52) any track of the sheet is fine: the
    # rating needs one now (#53), so a check against nothing would refuse every rating.
    if track is not None and rated_tracks and track.value not in rated_tracks:
        errors.append("Choose one of the tracks your partner prepares for.")
    return errors


# #53: the domain's message speaks of four scores; the student gives three now, the performance
# comes from the sheet (performance_of), whose own check says when it has no score. BWL 3's
# constant (review of #70 by CS 1), so a change of its wording changes nothing here.
FOUR_SCORES = ratings_blacklist.SCORES_INVALID
THREE_SCORES = "Punctuality, engagement and preparation must be whole numbers from 1 to 5."


def rating_errors(errors: list[str], public_scores: list[int | None]) -> list[str]:
    """#53: BWL 3's messages of validate_rating for a rating whose performance came from the
    sheet. FOUR_SCORES becomes THREE_SCORES when one of the three is wrong; when only the
    performance is missing it is dropped, since sub_feedback_errors reports the sheet."""
    if FOUR_SCORES not in errors:
        return errors
    rest = [e for e in errors if e != FOUR_SCORES]
    if all(isinstance(v, int) and 1 <= v <= 5 for v in public_scores):
        return rest
    return [*rest, THREE_SCORES]


# #53: the ratings page. Means per criterion of the sheet and what to work on, by fixed rules
# (no LLM, decision in the weekly of 2.12.2026), over all revealed ratings received.
FOCUS_COUNT = 2  # the two weakest criteria
FOCUS_MIN_SCORES = 2  # a criterion needs this many scores to be one of them
FOCUS_COMMENTS = 3  # the newest comments shown with each


def sheet_summary(
    sheets: list[dict[str, dict]],
) -> tuple[list[tuple[str, float, int]], list[tuple[str, float, int, list[str]]]]:
    """Per criterion (key, mean, number of scores), the best mean first; and the FOCUS_COUNT
    weakest with at least FOCUS_MIN_SCORES scores, the weakest first, each with up to
    FOCUS_COMMENTS comments. ``sheets``: the sheets received, newest session first. A tie goes to
    the criterion with more scores, then by its key, so the order never changes by chance."""
    scores: dict[str, list[int]] = {}
    comments: dict[str, list[str]] = {}
    for sheet in sheets:
        for key, point in sheet.items():
            if key not in ratings_blacklist.SUB_CRITERIA:  # gone from the module: nothing to show
                continue
            score, comment = point.get("score"), point.get("comment")
            if isinstance(score, int) and not isinstance(score, bool) and 1 <= score <= 5:
                scores.setdefault(key, []).append(score)
            if isinstance(comment, str) and comment:
                comments.setdefault(key, []).append(comment)
    stats = [(key, sum(given) / len(given), len(given)) for key, given in scores.items()]
    stats.sort(key=lambda s: (-s[1], -s[2], s[0]))
    weakest = sorted(
        (s for s in stats if s[2] >= FOCUS_MIN_SCORES), key=lambda s: (s[1], -s[2], s[0])
    )
    focus = [(*s, comments.get(s[0], [])[:FOCUS_COMMENTS]) for s in weakest[:FOCUS_COUNT]]
    return stats, focus
