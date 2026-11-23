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


class Format(Enum):
    CASE = "case_study"
    TECHNICAL = "technical"
    FIT = "personal_fit"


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
    formats: frozenset[Format]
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
    duration: timedelta
    online: bool
    booked: bool


@dataclass(frozen=True)
class Booking:  # FR-7, FR-11
    booking_id: int
    slot: Slot
    booker_id: int
    agreed: frozenset[int]  # students who accepted the setup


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
    performance: int | None = None
    feedback: str = ""


@dataclass(frozen=True)
class Point:  # FR-10, FR-26, FR-27
    student_id: int
    reason: Reason
    booking_id: int
    at: datetime  # aware, UTC
