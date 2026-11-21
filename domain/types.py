"""Gemeinsame Datentypen von Sankt Ready.

ENTWURF: übernommen aus der Arbeitsaufteilung, Abschnitt 5.1 (Stand 17.11.2026).
Owner ist CS 1. Wird durch die Version von CS 1 ersetzt, sobald sie auf main liegt.
Module importieren nur diese Datei und die Standardbibliothek.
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
    major: str
    semester: int
    tracks: frozenset[Track]
    formats: frozenset[Format]
    gpa: Gpa | None
    internships: dict[int, int]  # tier 1-3 -> count (FR-3b)
    languages: frozenset[str]  # e.g. {"de", "en"}


@dataclass(frozen=True)
class Slot:  # FR-4
    slot_id: int
    owner_id: int
    start: datetime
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
    submitted: datetime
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
    at: datetime
