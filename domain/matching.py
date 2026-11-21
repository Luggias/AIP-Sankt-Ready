"""Modul matching: Partnersuche und Filter (BWL 1).

Schnittstelle aus der Arbeitsaufteilung, Abschnitt 5.2.
Die Funktion find_partners ist noch leer und wird Schritt für Schritt
mit dem Agent gebaut, jeweils zuerst der Test, dann der Code.
"""
from dataclasses import dataclass
from datetime import datetime

from domain.types import Format, Gpa, Profile, Slot, Track


@dataclass(frozen=True)
class Criteria:  # FR-5
    track: Track
    format: Format
    language: str
    major: str | None = None  # optional filters
    semester: int | None = None
    gpa: Gpa | None = None
    tier: int | None = None  # >= 1 internship in this tier


@dataclass(frozen=True)
class Match:
    profile: Profile
    free_slots: list[Slot]  # free, future, sorted by start


def find_partners(searcher_id: int, criteria: Criteria,
                  profiles: list[Profile], slots: list[Slot],
                  suspended: set[int], now: datetime) -> list[Match]:
    """FR-5, FR-6, FR-29: students matching the criteria with at least one
    free future slot; never the searcher, never suspended students;
    sorted by earliest free slot [assumption]."""
    raise NotImplementedError("noch nicht gebaut")
