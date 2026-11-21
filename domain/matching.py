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
    reliability: float | None = None  # FR-5; None if no visible score yet


def find_partners(searcher_id: int, criteria: Criteria,
                  profiles: list[Profile], slots: list[Slot],
                  suspended: set[int], now: datetime,
                  scores: dict[int, float] | None = None) -> list[Match]:
    """FR-5, FR-6, FR-29: students matching the criteria with at least one
    free future slot; never the searcher, never suspended students.

    Decisions (BWL 1, 21.11.2026, to be confirmed by the group):
    - A slot is "future" only if it starts strictly after now.
    - Results are sorted by their earliest free slot; each Match lists only
      its free future slots, earliest first.
    - Ties (same earliest free slot) are broken by reliability score, highest
      first; students without a score come after those with one; remaining
      ties by student_id, ascending.
    - scores maps student_id -> visible reliability score (from
      ratings_blacklist, BWL 3). It is optional: without it, no Match has a
      score. Each Match carries the student's score or None (FR-5).
      [interface extension, to be agreed with CS 1 and BWL 3]
    - Track, format and language: one of the profile's values must equal
      the searched value.
    - Semester filter means "this semester or higher".
    - GPA filter means "this category or better" (HIGH > MID > LOW);
      a profile without a GPA category does not pass a GPA filter.
    - Tier filter means at least one internship in that tier.
    """
    free_by_owner: dict[int, list[Slot]] = {}
    for s in slots:
        if not s.booked and s.start > now:
            free_by_owner.setdefault(s.owner_id, []).append(s)

    matches: list[Match] = []
    for p in profiles:
        sid = p.student_id
        if sid == searcher_id or sid in suspended:
            continue
        if not _meets_criteria(p, criteria):
            continue
        free = sorted(free_by_owner.get(sid, []), key=lambda s: s.start)
        if not free:
            continue
        score = scores.get(sid) if scores else None
        matches.append(Match(profile=p, free_slots=free, reliability=score))

    matches.sort(key=_sort_key)
    return matches


_GPA_RANK = {Gpa.HIGH: 3, Gpa.MID: 2, Gpa.LOW: 1}


def _meets_criteria(p: Profile, c: Criteria) -> bool:
    if c.track not in p.tracks or c.format not in p.formats:
        return False
    if c.language not in p.languages:
        return False
    if c.major is not None and p.major != c.major:
        return False
    if c.semester is not None and p.semester < c.semester:
        return False
    if c.gpa is not None and (
            p.gpa is None or _GPA_RANK[p.gpa] < _GPA_RANK[c.gpa]):
        return False
    if c.tier is not None and p.internships.get(c.tier, 0) < 1:
        return False
    return True


def _sort_key(m: Match):
    """Earliest free slot, then score (highest first, no score last),
    then student_id ascending."""
    has_score = m.reliability is not None
    return (m.free_slots[0].start,
            0 if has_score else 1,
            -m.reliability if has_score else 0.0,
            m.profile.student_id)
