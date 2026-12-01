"""Rating checks, scores, points, suspension (owner: BWL 3).
FR-14, FR-15, FR-26, FR-28, FR-30, part of FR-29.

Signatures as decided in Session 1; point_from_rating also takes the booking since the
review of PR #12 (CS 1, 25.11.2026). Built by BWL 3 with the agent, tests first
(tests/domain/test_ratings_blacklist.py). Choices the specification leaves open are
marked [assumption].

Notes for the integration (CS 2):
- Only bookings that were NOT cancelled may be rated (cancelled under FR-10, FR-12 or
  FR-29). Booking has no status, so validate_rating cannot see a cancellation; without
  this check a no-show could give 2 points for a session that never took place. Load
  active bookings only (review of PR #12, CS 1).
- validate_rating: `booking.agreed` holds only the agreements to the CURRENT setup (cleared
  when the setup changes, as app/api/setup.py does); a stale agreement would let a no-show
  through (issue #29).
- validate_rating: `existing` holds only the ratings stored so far, not the one being
  checked, otherwise it is reported as a duplicate.
- scores: pass only the ratings the student RECEIVED (rated_id = the student), each
  once; ratings the student gave would distort the public averages.
- Call point_from_rating only after validate_rating has accepted the rating ([]).
- status: pass the points of ONE student only, otherwise ValueError. Exact duplicates
  count once; storing the same rating twice with a different time stamp must be
  prevented by the database (one rating per rater and booking).
- status: `mutual_no_show_bookings` is required (keyword); pass
  mutual_no_shows(ratings of the student's bookings), or an empty set. That list needs
  the ratings of BOTH participants (given and received), unlike scores(); with only
  the received ones mutual reports are missed.
- status recomputes everything from the stored points, and a no-show point is dated at
  the slot start although it may be reported up to 7 days after the session. A late
  report can therefore change the result afterwards: points that looked expired count
  again, a different mutual no-show becomes the free one, or a suspension starts earlier
  (and ends earlier). Intended (CS 1, BWL 3): the misconduct happened in that period.
  Show the status as provisional until 7 days after the student's last session.
- validate_sub_feedback: pass `slot_format` from the booked slot, never from the request,
  otherwise criteria of another format could be sent; check in the app that the track is
  one of the rated student's tracks; the sub-feedback is shown only to the rated student
  (FR-16), like performance.
- Points are de-duplicated as exact copies only; the database should allow one point
  per (student_id, reason, booking_id), so that the point history (FR-27) matches.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from domain.types import POINTS, Booking, Format, Point, Rating, Reason, Track

RATING_WINDOW = timedelta(days=7)  # FR-14: until 7 days after the scheduled end
NO_SHOW_DELAY = timedelta(minutes=15)  # no-show only from 15 min after the start (PR #12)
SCORE_FIELDS = ("punctuality", "engagement", "preparation", "performance")
PUBLIC_SCORES = ("punctuality", "engagement", "preparation")  # FR-15, FR-16
MIN_RATINGS_FOR_SCORES = 3  # FR-15
MAX_POINTS = 3  # FR-28: suspended when a student has MORE than this
SUSPENSION = timedelta(days=120)  # FR-28 (Session 2)
# Issue #29: the app shows this text as it is (also used by app/api/ratings.py)
NO_SHOW_NEEDS_AGREED_SETUP = (
    "A no-show can only be reported when you both agreed on the setup. "
    "You can still rate the session."
)
MUTUAL_FREE_WINDOW = timedelta(days=120)  # option D: one free mutual no-show per 120 days
POINTS_EXPIRY = timedelta(days=120)  # FR-30: points expire after 120 days without a new one


# FR-13, issue #36: sub-feedback on the interview performance, one of three levels per
# criterion; every criterion is optional. The criteria depend on the FORMAT of the session and
# the TRACK the rater chose (decided by BWL 3, 01.12.2026; still to be approved by the group):
# a session has exactly one format (Session 2, point 4), and case studies differ per track too
# (consulting: business problem, IB: build and explain a model, PE: thesis and reasoning,
# law: legal case without maths). Personal fit is the same for every track.
SUB_LEVELS = ("strong", "ok", "work_on")
_FIT = ("motivation", "story", "behavioural", "presence")
SUB_FEEDBACK: dict[Format, dict[Track, tuple[str, ...]]] = {
    Format.CASE: {
        Track.CONSULTING: ("structure", "case_math", "business_judgement", "synthesis"),
        Track.IB: ("model_setup", "calculation_accuracy", "interpretation", "presentation"),
        Track.PE: ("investment_thesis", "value_drivers", "risks", "decision"),
        Track.LAW: ("issue_spotting", "legal_assessment", "client_advice", "clarity"),
        Track.OTHER: ("problem_definition", "approach", "analysis", "conclusion"),
    },
    Format.TECHNICAL: {
        Track.CONSULTING: ("mental_math", "market_sizing", "charts", "business_knowledge"),
        Track.IB: ("accounting", "valuation", "ma_lbo", "market_knowledge"),
        Track.PE: ("lbo_mechanics", "returns_valuation", "exits_fund_structure", "industry"),
        Track.LAW: ("legal_knowledge", "legal_method", "legal_language", "commercial_awareness"),
        Track.OTHER: ("domain_knowledge", "problem_solving", "analytical_thinking", "explaining"),
    },
    Format.FIT: dict.fromkeys(Track, _FIT),
}


@dataclass(frozen=True)
class Status:
    points: int  # FR-27: since the last reset
    suspended_until: datetime | None  # FR-28


def validate_rating(rating: Rating, booking: Booking, existing: list[Rating]) -> list[str]:
    """FR-13, FR-14, FR-26: error messages, [] if valid. Only the two
    participants, one rating per rater and booking, from the start of the
    session until 7 days after its scheduled end; no_show -> all scores None
    and no written feedback, and only if both participants agreed to the
    setup (issue #29); otherwise all four scores 1-5."""
    errors = []
    owner, booker = booking.slot.owner_id, booking.booker_id

    if rating.booking_id != booking.booking_id:
        errors.append("Rating does not belong to this booking.")

    # A broken booking (owner = booker) would allow a self-rating
    if owner == booker:
        errors.append("Invalid booking: owner and booker are the same student.")

    # FR-14: only the two participants, and only about each other [assumption]
    if rating.rater_id not in (owner, booker):
        errors.append("Only the two participants may rate this session.")
    elif rating.rated_id != (booker if rating.rater_id == owner else owner):
        errors.append("A participant may only rate the other participant.")

    # From the start of the session, because mock interviews often end early
    # (CS 1, 25.11.2026); until 7 days after the scheduled end, boundary
    # included [assumption]
    end = booking.slot.start + booking.slot.duration
    if rating.submitted < booking.slot.start:
        errors.append("The session can only be rated once it has started.")
    elif rating.no_show and rating.submitted < booking.slot.start + NO_SHOW_DELAY:
        # Someone who is a few minutes late is not a no-show (review of PR #12)
        errors.append("A no-show can only be reported 15 minutes after the start.")
    elif rating.submitted > end + RATING_WINDOW:
        errors.append("The rating period of 7 days has expired.")

    # FR-14: one rating per rater and booking
    if any(r.booking_id == booking.booking_id and r.rater_id == rating.rater_id for r in existing):
        errors.append("This session has already been rated by this student.")

    # FR-26: no-show -> no scores and no written feedback (decided by BWL 3;
    # whitespace only counts as empty); FR-13: otherwise all four scores 1-5
    values = [getattr(rating, f) for f in SCORE_FIELDS]
    if rating.no_show:
        # feedback may be None when mapped from a NULL column; counts as empty
        if any(v is not None for v in values) or (rating.feedback or "").strip():
            errors.append("A no-show rating must not contain scores or written feedback.")
        # Issue #29 (A12 in the threat model): without a setup both agreed to,
        # someone could book shortly before the start, agree to nothing and
        # report the other as a no-show. The video-call part of this rule needs
        # the app's settings and stays in the app (ratings.no_show_allowed).
        if not {owner, booker} <= set(booking.agreed):
            errors.append(NO_SHOW_NEEDS_AGREED_SETUP)
    elif not all(_is_score(v) for v in values):
        errors.append("All four scores must be whole numbers from 1 to 5.")

    return errors


def _is_score(value) -> bool:
    # bool is a subclass of int in Python; True must not count as 1.
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 5


def scores(received: list[Rating]) -> dict[str, float] | None:
    """FR-15: averages of punctuality, engagement and preparation;
    None while fewer than 3 ratings with scores exist."""
    with_scores = [r for r in received if _has_scores(r)]
    if len(with_scores) < MIN_RATINGS_FOR_SCORES:
        return None
    # performance stays private (FR-16) and is not part of the public scores
    return {
        field: sum(getattr(r, field) for r in with_scores) / len(with_scores)
        for field in PUBLIC_SCORES
    }


def ratings_with_scores(received: list[Rating]) -> int:
    """FR-15, issue #29: how many of the received ratings scores() averages,
    for «from N ratings» next to the scores. Same rule as scores(), so the
    number always matches the averages; scores() shows them from
    MIN_RATINGS_FOR_SCORES on."""
    return sum(1 for r in received if _has_scores(r))


def _has_scores(rating: Rating) -> bool:
    # "Rating with scores" = not a no-show AND all three public scores are
    # whole numbers 1-5 (same check as validate_rating); an incomplete or
    # unchecked rating (e.g. from a migration) is skipped instead of crashing
    # or distorting the average. The one rule for scores() and
    # ratings_with_scores(), so «from N ratings» cannot drift (issue #29).
    return not rating.no_show and all(_is_score(getattr(rating, f)) for f in PUBLIC_SCORES)


def validate_sub_feedback(
    no_show: bool,
    track: Track | str | None,
    points: dict[str, str] | None,
    *,
    slot_format: Format | str,
) -> list[str]:
    """FR-13, issue #36: error messages for the sub-feedback of a rating, [] if valid.
    `points` maps criteria of SUB_FEEDBACK[slot_format][track] to one of SUB_LEVELS. A no-show
    has no sub-feedback; points need a track; every criterion must belong to the chosen track
    and to the format of the session. Whether the track is one of the rated student's is the
    app's check (domain/ does not know the profiles). Like performance, it is shown only to the
    rated student (FR-16) and is not part of the public scores.

    `slot_format` (the slot's format) is required: without it criteria of all formats could
    be mixed (review of PR #42 by CS 2). Format and track may also come as their text values."""
    if points is None:
        points = {}
    if not isinstance(points, dict):
        return ["The feedback per track could not be read."]
    if no_show:
        return ["A no-show rating has no feedback per track."] if track or points else []
    if not points:  # nothing to check, before track and format are read (review of PR #42)
        return []
    if not track:  # None, or "" from a form without a choice
        return ["Choose the track the feedback is for."]
    try:
        allowed = SUB_FEEDBACK[Format(slot_format)][Track(track)]
    except ValueError:  # an unknown track or format: its own message, not a crash
        return ["The track or the format of this session is unknown."]
    errors = []
    if any(key not in allowed for key in points):
        # same text as the app's stand-in (rules.sub_feedback_errors), so it is shown once
        errors.append("This feedback point does not belong to the chosen track.")
    if any(level not in SUB_LEVELS for level in points.values()):
        errors.append("Each feedback point is strong, ok or work on it.")
    return errors


def point_from_rating(rating: Rating, booking: Booking) -> Point | None:
    """FR-26: no_show -> a NO_SHOW point for the rated student, dated at the
    start of the slot (CS 1, 25.11.2026), not at the time of the rating."""
    if rating.booking_id != booking.booking_id:
        # Otherwise the point would get the booking of one session and the
        # date of another one (code review, 28.11.2026).
        raise ValueError("point_from_rating() expects the booking of the rating.")
    if not rating.no_show:
        return None
    # A late rating must not shift the point and with it a suspension.
    return Point(
        student_id=rating.rated_id,
        reason=Reason.NO_SHOW,
        booking_id=rating.booking_id,
        at=booking.slot.start,
    )


def mutual_no_shows(ratings: list[Rating]) -> set[int]:
    """Bookings in which both participants reported each other as a no-show.
    This can happen honestly (e.g. they missed each other at an in-person
    meeting without an exact meeting point), or one of them is lying; the
    system cannot tell. Pass the result to status(), which applies option D
    (PR #12). Needs the ratings of BOTH participants of each booking.
    A no-show report against a student who rated the session normally is not
    treated as mutual: the reported student gets the 2 points (residual risk,
    decided by BWL 3; a free case there would let a real no-show escape by
    rating normally afterwards)."""
    # Mutual means: A reported B AND B reported A in the same booking. Two
    # reporters alone are not enough, an invalid report of an outsider would
    # otherwise turn a real no-show into a free case (code review, 29.11.2026).
    reports: dict[int, set[tuple[int, int]]] = {}  # booking -> {(rater, rated)}
    for r in ratings:
        if r.no_show and r.rater_id != r.rated_id:
            reports.setdefault(r.booking_id, set()).add((r.rater_id, r.rated_id))
    return {
        booking_id
        for booking_id, pairs in reports.items()
        if any((rated, rater) in pairs for rater, rated in pairs)
    }


def status(
    points: list[Point],
    now: datetime,
    *,
    mutual_no_show_bookings: set[int] | frozenset[int],
) -> Status:
    """FR-28, FR-30: add up the points in time order; more than 3 ->
    suspended for 120 days from that moment (Session 2); when the
    suspension ends, or after 120 days without a new point, the points go
    back to 0 (expiry proposed by CS 1 in PR #12, built by BWL 3; the FR-30
    wording needs the group's OK). Exactly 120 days after the last point the
    points are gone, like at the end of a suspension. A free mutual no-show
    and a point during a suspension are not a new point.

    Mutual no-shows (option D, decided after consultation in the group,
    PR #12): a no-show point of a booking in `mutual_no_show_bookings`
    (see mutual_no_shows) is free if it is the student's first mutual
    no-show within 120 days; every further one within these 120 days counts
    normally (2 points). Both participants use up their free case, also the
    honest one, because the system cannot tell who is lying. The 120 days are
    measured from the start of the slot (Point.at) and start again more
    than 120 days after the last free case. `mutual_no_show_bookings` is
    required, so a forgotten argument fails instead of counting wrongly."""
    # The caller must pass the points of ONE student only; mixing two students
    # would add up their points and suspend someone wrongly.
    if len({p.student_id for p in points}) > 1:
        raise ValueError("status() expects the points of one student only.")

    total = 0
    suspended_until = None
    last_free = None  # start of the slot of the last free mutual no-show
    last_point = None  # Point.at of the last point that counted (FR-30 expiry)

    # The same point stored twice (e.g. double submit) counts once; only exact
    # duplicates are removed, two real points always differ. Sorting by booking
    # and reason as well keeps the result deterministic for equal time stamps.
    # [assumption] points after `now` do not count yet. Free mutual no-shows
    # are skipped here instead of deleting the stored points (no hard delete,
    # ADR-0003), so a later second report lifts a suspension on the next call.
    counted = {p for p in points if p.at <= now}
    for point in sorted(counted, key=lambda p: (p.at, p.booking_id, p.reason.value)):
        if suspended_until is not None:
            if point.at < suspended_until:
                # Decided by BWL 3: points during a suspension are ignored;
                # they neither count nor extend the suspension.
                continue
            # FR-30: the suspension ended before this point -> start at 0
            total, suspended_until = 0, None

        # Option D: a mutual no-show is free if there was no free case within
        # the last 120 days ([assumption] exactly 120 days later still counts;
        # the window runs on independently of the reset after a suspension).
        if (
            point.reason is Reason.NO_SHOW
            and point.booking_id in mutual_no_show_bookings
            and (last_free is None or point.at - last_free > MUTUAL_FREE_WINDOW)
        ):
            last_free = point.at
            continue

        # FR-30: 120 days or more without a new point -> the old ones expire
        if last_point is not None and point.at - last_point >= POINTS_EXPIRY:
            total = 0

        total += POINTS[point.reason]
        last_point = point.at
        if total > MAX_POINTS:
            # FR-28: 120 days from the moment the limit is exceeded
            suspended_until = point.at + SUSPENSION

    # FR-30: [assumption] the suspension is over exactly at its end date
    if suspended_until is not None and now >= suspended_until:
        total, suspended_until = 0, None

    # FR-30: no running suspension and 120 days without a new point -> 0
    if suspended_until is None and last_point is not None and now - last_point >= POINTS_EXPIRY:
        total = 0

    return Status(points=total, suspended_until=suspended_until)
