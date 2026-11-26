"""Bookability, cancellation points, setup deadlines (owner: BWL 2).
FR-7 (check), FR-10, FR-12, part of FR-29.

Signatures as decided in Session 1. The bodies are built by BWL 2 with the agent,
tests first (tests/domain/test_booking_rules.py).
"""

from datetime import datetime, timedelta
from enum import Enum

from domain.types import POINTS, Booking, Reason, Slot

LATE_CANCELLATION = timedelta(hours=24)  # FR-10
SETUP_REMIND = timedelta(hours=48)  # FR-12
SETUP_CANCEL = timedelta(hours=24)  # FR-12


class SetupStatus(Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REMIND = "remind"  # < 48 h before start, not agreed: inform both
    CANCEL = "cancel"  # < 24 h before start, not agreed: cancel, no points


def can_book(booker_id: int, slot: Slot, suspended: set[int], now: datetime) -> bool:
    """FR-7, FR-29: slot is free, in the future, not the booker's own,
    and the booker is not suspended."""
    return (
        not slot.booked
        and slot.start > now  # a slot that starts right now is no longer bookable
        and slot.owner_id != booker_id
        and booker_id not in suspended
    )


def cancellation_points(cancelled_at: datetime, start: datetime) -> int:
    """FR-10: 1 if cancelled less than 24 h before the start, else 0.

    Exactly 24 h before is not "less than", so it gives no point. A cancellation after the
    start is late as well.
    """
    if start - cancelled_at < LATE_CANCELLATION:
        return POINTS[Reason.LATE_CANCELLATION]
    return 0


def setup_status(booking: Booking, now: datetime) -> SetupStatus:
    """FR-12: both participants agreed -> CONFIRMED; otherwise CANCEL from
    24 h before the start, REMIND from 48 h before, else PENDING.

    Booked less than 24 h before the start (booking.booked_at): the deadline
    does not apply, so never REMIND or CANCEL, only PENDING or CONFIRMED
    (Session 2, 24.11.2026). Booked exactly 24 h before still has the deadline.

    The participants are the slot owner and the booker; agreement of anyone else does not
    count. "From 24 h / 48 h before" includes the exact moment.
    """
    participants = {booking.slot.owner_id, booking.booker_id}
    if participants <= booking.agreed:
        return SetupStatus.CONFIRMED
    if booking.booked_at > booking.slot.start - SETUP_CANCEL:
        return SetupStatus.PENDING  # short-notice booking: no deadline (Session 2)
    left = booking.slot.start - now
    if left <= SETUP_CANCEL:
        return SetupStatus.CANCEL
    if left <= SETUP_REMIND:
        return SetupStatus.REMIND
    return SetupStatus.PENDING
