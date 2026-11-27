"""Partner search and filters (owner: BWL 1). FR-5, FR-6, part of FR-29.

Signatures as decided in Session 1. The bodies are built by BWL 1 with the agent,
tests first (tests/domain/test_matching.py).
"""

from dataclasses import dataclass
from datetime import datetime

from domain.firms import firm_key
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
    free_by_owner: dict[int, list[Slot]] = {}
    for s in slots:
        if not s.booked and s.start > now and s.format == criteria.format:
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
        matches.append(Match(profile=p, free_slots=free, scores=score))

    matches.sort(key=_sort_key)
    return matches


_GPA_RANK = {Gpa.HIGH: 3, Gpa.MID: 2, Gpa.LOW: 1}


def _meets_criteria(p: Profile, c: Criteria) -> bool:
    """Track, at least one shared language, programme (empty = any), semester or
    higher, GPA this or better (no GPA fails), >= 1 internship in the tier, and
    the firm among the target firms (compared with firm_key)."""
    if c.track not in p.tracks:
        return False
    if c.languages.isdisjoint(p.languages):
        return False
    if c.programmes and p.programme not in c.programmes:
        return False
    if c.semester is not None and p.semester < c.semester:
        return False
    if c.gpa is not None and (p.gpa is None or _GPA_RANK[p.gpa] < _GPA_RANK[c.gpa]):
        return False
    if c.tier is not None and p.internships.get(c.tier, 0) < 1:
        return False
    return c.firm is None or firm_key(c.firm) in {firm_key(f) for f in p.target_firms}


_SCORE_KEYS = ("punctuality", "engagement", "preparation")  # FR-15


def _average(s: dict[str, float] | None) -> float | None:
    """Average of the FR-15 scores that are present; None if none is present."""
    values = [s[k] for k in _SCORE_KEYS if k in s] if s else []
    return sum(values) / len(values) if values else None


def _sort_key(m: Match) -> tuple:
    """Earliest free slot, then the average of the scores (highest first,
    no scores last), then student_id ascending."""
    average = _average(m.scores)
    return (m.free_slots[0].start, average is None, -(average or 0.0), m.profile.student_id)
