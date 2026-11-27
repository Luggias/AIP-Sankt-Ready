"""Rating checks, scores, points, suspension (owner: BWL 3).
FR-14, FR-15, FR-26, FR-28, FR-30, part of FR-29.

Signatures as decided in Session 1. The bodies are built by BWL 3 with the agent,
tests first (tests/domain/test_ratings_blacklist.py).
"""

from dataclasses import dataclass
from datetime import datetime

from domain.types import Booking, Point, Rating


@dataclass(frozen=True)
class Status:
    points: int  # FR-27: since the last reset
    suspended_until: datetime | None  # FR-28


def validate_rating(rating: Rating, booking: Booking, existing: list[Rating]) -> list[str]:
    """FR-13, FR-14, FR-26: error messages, [] if valid. Only the two
    participants, one rating per rater and booking, within 7 days after
    the end; no_show -> all scores None, otherwise all four scores 1-5."""
    raise NotImplementedError("BWL 3: FR-14")


def scores(received: list[Rating]) -> dict[str, float] | None:
    """FR-15: averages of punctuality, engagement and preparation;
    None while fewer than 3 ratings with scores exist."""
    raise NotImplementedError("BWL 3: FR-15")


def point_from_rating(rating: Rating) -> Point | None:
    """FR-26: no_show -> a NO_SHOW point for the rated student."""
    raise NotImplementedError("BWL 3: FR-26")


def status(points: list[Point], now: datetime) -> Status:
    """FR-28, FR-30: add up the points in time order; more than 3 ->
    suspended for 120 days from that moment (Session 2, 24.11.2026);
    when the suspension ends, the points go back to 0."""
    raise NotImplementedError("BWL 3: FR-28, FR-30")
