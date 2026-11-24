"""The business rules of BWL 1-3, called from the API, with a stand-in until a module is done.

The plan (section 2) says: the pages must work before the BWL modules are finished. Each
function here calls the module first; while it still raises NotImplementedError, a simple
stand-in with the same meaning runs instead. Once BWL 2 / BWL 3 fill in their functions, these
stand-ins stop running without any change here. Tests for the rules themselves belong to the
BWL modules (tests/domain/), not to this file.
"""

from datetime import datetime

from domain import booking_rules
from domain.types import Slot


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
