"""Shared domain types of Sankt Ready (decided in Session 1, owner: CS 1).

Rules for everything in ``domain/``:

* Import only this module and the standard library: no database, no web framework.
* **All datetimes are timezone-aware and in UTC.** Naive datetimes never occur.
  The database stores ``timestamptz``; only the frontend and the e-mails convert
  to Europe/Zurich. In tests use ``domain.testing.utc(...)`` or
  ``domain.testing.zurich(...)`` (14:00 in Zurich in December is 13:00 UTC).

Change this file only by agreement of the whole group.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum


class Track(Enum):
    CONSULTING = "consulting"
    LAW = "law"
    IB = "investment_banking"
    PE = "private_equity"
    OTHER = "other"


class Format(Enum):  # of a slot, not of a person (Session 2, 24.11.2026)
    CASE = "case_study"
    TECHNICAL = "technical"
    FIT = "personal_fit"


# FR-4: the durations a slot of each format may have, in minutes (Session 2, 24.11.2026; case
# study and technical also 120, for a long round on both sides, CS 1, 10.12.2026).
DURATIONS = {
    Format.CASE: (90, 120),
    Format.TECHNICAL: (60, 90, 120),
    Format.FIT: (30, 45, 60, 90),
}


class Gpa(Enum):  # FR-3a
    HIGH = "5.5+"
    MID = "5.0-5.49"
    LOW = "<5.0"


class Reason(Enum):  # FR-27
    LATE_CANCELLATION = "late_cancellation"
    NO_SHOW = "no_show"


POINTS = {Reason.LATE_CANCELLATION: 1, Reason.NO_SHOW: 2}  # FR-10, FR-26


@dataclass(frozen=True)
class Profile:  # FR-3
    student_id: int
    programme: str  # HSG programme, bachelor or master (was "major", renamed after review)
    semester: int
    tracks: frozenset[Track]
    # No formats: the format belongs to each slot (Session 2, 24.11.2026).
    gpa: Gpa | None
    internships: dict[int, int]  # tier 1-3 -> count (FR-3b)
    languages: frozenset[str]  # e.g. {"de", "en"}
    # Firms the student is preparing for, optional. Already normalised with
    # domain.firms.normalize_firm, so compare with domain.firms.firm_key.
    target_firms: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Slot:  # FR-4
    slot_id: int
    owner_id: int
    start: datetime  # aware, UTC
    duration: timedelta  # one of DURATIONS[format]
    format: Format
    online: bool
    booked: bool
    track: Track | None = None  # None: slot from before #49, fits every track of the profile
    languages: frozenset[str] = frozenset()  # empty: from before #49, the profile's languages count


@dataclass(frozen=True)
class Booking:  # FR-7, FR-11
    booking_id: int
    slot: Slot
    booker_id: int
    agreed: frozenset[int]  # students who accepted the setup
    booked_at: datetime  # aware, UTC; FR-12 does not apply to bookings made < 24 h before
    moved_at: datetime | None = (
        None  # aware, UTC; last accepted new time (#54); None if never moved
    )


@dataclass(frozen=True)
class Rating:  # FR-13, FR-26
    booking_id: int
    rater_id: int
    rated_id: int
    submitted: datetime  # aware, UTC
    no_show: bool = False
    punctuality: int | None = None  # 1-5; None if no_show
    engagement: int | None = None
    preparation: int | None = None
    performance: float | None = None  # issue #58: mean of the feedback sheet, one decimal
    feedback: str = ""


@dataclass(frozen=True)
class Point:  # FR-10, FR-26, FR-27
    student_id: int
    reason: Reason
    booking_id: int
    at: datetime  # aware, UTC
