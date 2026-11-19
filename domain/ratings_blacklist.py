"""Fachlogik für Bewertungen und Blacklist (BWL 3).

Signaturen und Docstrings aus aufteilung.pdf, Abschnitt 5.4. Annahmen, die die
Angabe offen lässt, sind mit [assumption] markiert.
"""
from dataclasses import dataclass
from datetime import datetime

from domain.types import Booking, Point, Rating, Reason


@dataclass(frozen=True)
class Status:
    points: int  # FR-27: since the last reset
    suspended_until: datetime | None  # FR-28


def validate_rating(rating: Rating, booking: Booking,
                    existing: list[Rating]) -> list[str]:
    """FR-13, FR-14, FR-26: error messages, [] if valid. Only the two
    participants, one rating per rater and booking, within 7 days after
    the end; no_show -> all scores None, otherwise all four scores 1-5."""
    raise NotImplementedError


def scores(received: list[Rating]) -> dict[str, float] | None:
    """FR-15: averages of punctuality, engagement and preparation;
    None while fewer than 3 ratings with scores exist.
    """
    raise NotImplementedError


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
    raise NotImplementedError
