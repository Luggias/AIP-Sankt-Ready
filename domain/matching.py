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
    free_slots: list[Slot]  # free, future, searched format, fitting the search (#56), by start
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
    free future slot of the searched format that fits the search; never the
    searcher, never suspended students. Sorted by earliest fitting free slot,
    then the average over all values of the scores dict, as in
    app/services/rules.py (none last), then student_id.

    #56: track and languages are checked on the slot, each field on its own.
    The slot's track must be the searched track; a slot without a track
    (from before #49) fits every track of the profile. The slot's languages
    must share at least one with the search; a slot without languages (from
    before #49) uses the profile's languages. Programme, semester, GPA, tier
    and firm stay on the profile. Match.free_slots holds only fitting slots;
    a student without one does not appear.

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
        fitting = [s for s in free_by_owner.get(sid, []) if _slot_fits(s, p, criteria)]
        free = sorted(fitting, key=lambda s: s.start)
        if not free:
            continue
        score = scores.get(sid) if scores else None
        matches.append(Match(profile=p, free_slots=free, scores=score))

    matches.sort(key=_sort_key)
    return matches


_GPA_RANK = {Gpa.HIGH: 3, Gpa.MID: 2, Gpa.LOW: 1}


def _slot_fits(s: Slot, p: Profile, c: Criteria) -> bool:
    """#56: the slot's track and languages fit the search, each field on its own.
    No track (slot from before #49): the profile's tracks count. No languages
    (slot from before #49): the profile's languages count."""
    track_fits = s.track == c.track if s.track is not None else c.track in p.tracks
    return track_fits and not c.languages.isdisjoint(s.languages or p.languages)


def _meets_criteria(p: Profile, c: Criteria) -> bool:
    """On the profile: programme (empty = any), semester or higher, GPA this or
    better (no GPA fails), >= 1 internship in the tier, and the firm among the
    target firms (compared with firm_key). Track and languages are checked on
    the slot (_slot_fits, #56)."""
    if c.programmes and p.programme not in c.programmes:
        return False
    if c.semester is not None and p.semester < c.semester:
        return False
    if c.gpa is not None and (p.gpa is None or _GPA_RANK[p.gpa] < _GPA_RANK[c.gpa]):
        return False
    if c.tier is not None and p.internships.get(c.tier, 0) < 1:
        return False
    return c.firm is None or firm_key(c.firm) in {firm_key(f) for f in p.target_firms}


def _average(s: dict[str, float] | None) -> float | None:
    """Average over all values of the scores dict (same rule as the stand-in in
    app/services/rules.py); None or an empty dict means no scores."""
    return sum(s.values()) / len(s) if s else None


def _sort_key(m: Match) -> tuple:
    """Earliest free slot, then the average of the scores (highest first,
    no scores last), then student_id ascending."""
    average = _average(m.scores)
    return (m.free_slots[0].start, average is None, -(average or 0.0), m.profile.student_id)
