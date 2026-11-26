"""Partner search and filters (owner: BWL 1). FR-5, FR-6, part of FR-29.

Signatures as decided in Session 1. The bodies are built by BWL 1 with the agent,
tests first (tests/domain/test_matching.py).
"""

from dataclasses import dataclass
from datetime import datetime

from domain.types import Format, Gpa, Profile, Slot, Track


@dataclass(frozen=True)
class Criteria:  # FR-5
    track: Track
    format: Format  # of the slots: only free slots of this format count (Session 2)
    # Several languages and programmes: a profile fits if it has at least one of them
    # (CS 1 after testing the search, 23.11.2026; confirmed in Session 2).
    languages: frozenset[str]
    programmes: frozenset[str] = frozenset()  # optional filters; empty = any programme
    semester: int | None = None  # this semester or higher
    gpa: Gpa | None = None
    tier: int | None = None  # >= 1 internship in this tier
    firm: str | None = None  # one of the profile's target_firms (compare with firms.firm_key)


@dataclass(frozen=True)
class Match:
    profile: Profile
    free_slots: list[Slot]  # free, future, of the searched format, sorted by start
    scores: dict[str, float] | None = None  # FR-15; None while not visible yet


def find_partners(
    searcher_id: int,
    criteria: Criteria,
    profiles: list[Profile],
    slots: list[Slot],
    suspended: set[int],
    now: datetime,
    scores: dict[int, dict[str, float] | None] | None = None,
) -> list[Match]:
    """FR-5, FR-6, FR-29: students matching the criteria with at least one
    free future slot of the searched format; never the searcher, never
    suspended students. Sorted by earliest free slot, then the average of
    the three FR-15 scores (none last), then student_id.

    scores (Session 2, from the draft of BWL 1): student_id -> the result of
    ratings_blacklist.scores(), or None while not visible yet. Each Match
    carries its student's scores."""
    raise NotImplementedError("BWL 1: FR-5, FR-6")
