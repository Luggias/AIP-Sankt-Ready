"""The business rules of BWL 1-3, called from the API, with a stand-in until a module is done.

The plan (section 2) says: the pages must work before the BWL modules are finished. Each
function here calls the module first; while it still raises NotImplementedError, a simple
stand-in with the same meaning runs instead. Once BWL 2 / BWL 3 fill in their functions, these
stand-ins stop running without any change here. Tests for the rules themselves belong to the
BWL modules (tests/domain/), not to this file.
"""

from datetime import datetime

from domain import booking_rules, matching
from domain.firms import firm_key
from domain.matching import Criteria, Match
from domain.types import Gpa, Profile, Slot


def can_book(booker_id: int, slot: Slot, suspended: set[int], now: datetime) -> bool:
    """FR-7, FR-29 (BWL 2): free, in the future, not one's own, booker not suspended."""
    try:
        return booking_rules.can_book(booker_id, slot, suspended, now)
    except NotImplementedError:
        return (
            not slot.booked
            and slot.start > now
            and slot.owner_id != booker_id
            and booker_id not in suspended
        )


def suspended_students(now: datetime) -> set[int]:
    """FR-28, FR-29 (BWL 3): who is suspended right now.

    Stand-in: nobody. Points only come from ratings and late cancellations, which do not exist
    yet; this becomes a query plus domain.ratings_blacklist.status once BWL 3 and the rating
    pages of CS 2 are in.
    """
    return set()


_GPA_RANK = {Gpa.HIGH: 3, Gpa.MID: 2, Gpa.LOW: 1}


def find_partners(
    searcher_id: int,
    criteria: Criteria,
    profiles: list[Profile],
    slots: list[Slot],
    suspended: set[int],
    now: datetime,
) -> list[Match]:
    """FR-5, FR-6, FR-29 (BWL 1): matching students with their free future slots.

    Stand-in with the rules BWL 1 wrote down in their draft (PR #1, 21.11.2026): one of the
    profile's tracks and formats equals the searched one, and it shares at least one language
    and (if given) one programme with the search (CS 1, 23.11.2026); semester "this or
    higher"; GPA "this category or better" (no GPA does not pass); tier "at least one
    internship in it"; firm: one of the target firms, compared with firm_key. Sorted by the
    earliest free slot, then student id. The scores of FR-15 come with BWL 3.
    """
    try:
        return matching.find_partners(searcher_id, criteria, profiles, slots, suspended, now)
    except NotImplementedError:
        pass
    free: dict[int, list[Slot]] = {}
    for slot in sorted(slots, key=lambda s: s.start):
        if not slot.booked and slot.start > now:
            free.setdefault(slot.owner_id, []).append(slot)
    matches = [
        Match(profile=p, free_slots=free[p.student_id])
        for p in profiles
        if p.student_id != searcher_id
        and p.student_id not in suspended
        and p.student_id in free
        and _meets(p, criteria)
    ]
    return sorted(matches, key=lambda m: (m.free_slots[0].start, m.profile.student_id))


def _meets(p: Profile, c: Criteria) -> bool:
    return (
        c.track in p.tracks
        and c.format in p.formats
        and not c.languages.isdisjoint(p.languages)
        and (not c.programmes or p.programme in c.programmes)
        and (c.semester is None or p.semester >= c.semester)
        and (c.gpa is None or (p.gpa is not None and _GPA_RANK[p.gpa] >= _GPA_RANK[c.gpa]))
        and (c.tier is None or p.internships.get(c.tier, 0) >= 1)
        and (c.firm is None or firm_key(c.firm) in {firm_key(f) for f in p.target_firms})
    )
