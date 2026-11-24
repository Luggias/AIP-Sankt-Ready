"""Fachlogik für Bewertungen und Blacklist (BWL 3).

Signaturen und Docstrings aus aufteilung.pdf, Abschnitt 5.4. Annahmen, die die
Angabe offen lässt, sind mit [assumption] markiert.

Hinweise für den Einbau (CS 2):
- Zeitangaben einheitlich halten: entweder überall mit Zeitzone oder überall
  ohne. Gemischt wirft der Vergleich einen TypeError (in Session 1 festlegen).
- validate_rating: `existing` enthält nur die bisher gespeicherten Bewertungen,
  nicht die gerade geprüfte, sonst wird sie als Duplikat gemeldet.
- point_from_rating erst aufrufen, wenn validate_rating die Bewertung
  akzeptiert hat ([] zurückgegeben).
- status: nur die Punkte EINER Person übergeben, sonst ValueError. Exakt
  doppelte Punkte zählen einmal; doppeltes Speichern mit unterschiedlichem
  Zeitstempel muss die Datenbank verhindern (eine Bewertung pro Person und
  Buchung).
"""
import calendar
from dataclasses import dataclass
from datetime import datetime, timedelta

from domain.types import POINTS, Booking, Point, Rating, Reason

RATING_WINDOW = timedelta(days=7)  # FR-14
SCORE_FIELDS = ("punctuality", "engagement", "preparation", "performance")
PUBLIC_SCORES = ("punctuality", "engagement", "preparation")  # FR-15, FR-16
MIN_RATINGS_FOR_SCORES = 3  # FR-15
MAX_POINTS = 3  # FR-28: suspended when a student has MORE than this
SUSPENSION_MONTHS = 4  # FR-28: one semester


@dataclass(frozen=True)
class Status:
    points: int  # FR-27: since the last reset
    suspended_until: datetime | None  # FR-28


def validate_rating(rating: Rating, booking: Booking,
                    existing: list[Rating]) -> list[str]:
    """FR-13, FR-14, FR-26: error messages, [] if valid. Only the two
    participants, one rating per rater and booking, within 7 days after
    the end; no_show -> all scores None, otherwise all four scores 1-5."""
    errors = []
    owner, booker = booking.slot.owner_id, booking.booker_id

    if rating.booking_id != booking.booking_id:
        errors.append("Rating does not belong to this booking.")

    # A3: a broken booking (owner = booker) would allow a self-rating
    if owner == booker:
        errors.append("Invalid booking: owner and booker are the same student.")

    # FR-14: only the two participants, and only about each other [assumption]
    if rating.rater_id not in (owner, booker):
        errors.append("Only the two participants may rate this session.")
    elif rating.rated_id != (booker if rating.rater_id == owner else owner):
        errors.append("A participant may only rate the other participant.")

    # FR-13: after the scheduled end; FR-14: within 7 days (boundary
    # included [assumption])
    end = booking.slot.start + booking.slot.duration
    if rating.submitted < end:
        errors.append("The session can only be rated after it has ended.")
    elif rating.submitted > end + RATING_WINDOW:
        errors.append("The rating period of 7 days has expired.")

    # FR-14: one rating per rater and booking
    if any(r.booking_id == booking.booking_id and r.rater_id == rating.rater_id
           for r in existing):
        errors.append("This session has already been rated by this student.")

    # FR-26: no-show -> no scores; FR-13: otherwise all four scores 1-5
    values = [getattr(rating, f) for f in SCORE_FIELDS]
    if rating.no_show:
        # A6, decided by Aurel: a no-show has no scores and no written
        # feedback (whitespace only counts as empty)
        if any(v is not None for v in values) or rating.feedback.strip():
            errors.append("A no-show rating must not contain scores or "
                          "written feedback.")
    elif not all(_is_score(v) for v in values):
        errors.append("All four scores must be whole numbers from 1 to 5.")

    return errors


def _is_score(value) -> bool:
    # bool is a subclass of int in Python; True must not count as 1.
    return (isinstance(value, int) and not isinstance(value, bool)
            and 1 <= value <= 5)


def scores(received: list[Rating]) -> dict[str, float] | None:
    """FR-15: averages of punctuality, engagement and preparation;
    None while fewer than 3 ratings with scores exist.
    """
    # B1: "ratings with scores" = not a no-show AND all three public scores
    # set; an incomplete rating is skipped instead of crashing the average.
    with_scores = [r for r in received if not r.no_show
                   and all(getattr(r, f) is not None for f in PUBLIC_SCORES)]
    if len(with_scores) < MIN_RATINGS_FOR_SCORES:
        return None
    # performance stays private (FR-16) and is not part of the public scores
    return {field: sum(getattr(r, field) for r in with_scores) / len(with_scores)
            for field in PUBLIC_SCORES}


def point_from_rating(rating: Rating) -> Point | None:
    """FR-26: no_show -> a NO_SHOW point for the rated student.
    """
    if not rating.no_show:
        return None
    # [assumption] Zeitpunkt des Punkts = Zeitpunkt der Bewertung.
    return Point(student_id=rating.rated_id, reason=Reason.NO_SHOW,
                 booking_id=rating.booking_id, at=rating.submitted)


def status(points: list[Point], now: datetime) -> Status:
    """FR-28, FR-30: add up the points in time order; more than 3 ->
    suspended for 4 months from that moment; when the suspension
    ends, the points go back to 0."""
    # D2: the caller must pass the points of ONE student only; mixing two
    # students would add up their points and suspend someone wrongly.
    if len({p.student_id for p in points}) > 1:
        raise ValueError("status() expects the points of one student only.")

    total = 0
    suspended_until = None

    # D1: the same point stored twice (e.g. double submit) counts once.
    # Only exact duplicates are removed; two real points always differ.
    # Sorting by booking and reason as well makes the result deterministic
    # when two points share the same time stamp (a set has no fixed order).
    # [assumption] points after `now` do not count yet
    for point in sorted({p for p in points if p.at <= now},
                        key=lambda p: (p.at, p.booking_id, p.reason.value)):
        if suspended_until is not None:
            if point.at < suspended_until:
                # Decided by Aurel: points during a suspension are ignored;
                # they neither count nor extend the suspension.
                continue
            # FR-30: the suspension ended before this point -> start at 0
            total, suspended_until = 0, None

        total += POINTS[point.reason]
        if total > MAX_POINTS:
            # FR-28: four months from the moment the limit is exceeded
            suspended_until = _add_months(point.at, SUSPENSION_MONTHS)

    # FR-30: [assumption] the suspension is over exactly at its end date
    if suspended_until is not None and now >= suspended_until:
        total, suspended_until = 0, None

    return Status(points=total, suspended_until=suspended_until)


def _add_months(moment: datetime, months: int) -> datetime:
    """Calendar months with the standard library only (no python-dateutil).
    [assumption] A day missing in the target month is clipped to its last
    day: 31.10. + 4 months = 28.2."""
    month_index = moment.month - 1 + months
    year, month = moment.year + month_index // 12, month_index % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)
