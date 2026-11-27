"""Bookability, cancellation points, setup deadlines (owner: BWL 2).
FR-7 (check), FR-10, FR-12, part of FR-29.

Signatures as decided in Session 1. The bodies are built by BWL 2 with the agent,
tests first (tests/domain/test_booking_rules.py).
"""

from datetime import datetime
from enum import Enum

from domain.types import Booking, Slot


class SetupStatus(Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REMIND = "remind"  # < 48 h before start, not agreed: inform both
    CANCEL = "cancel"  # < 24 h before start, not agreed: cancel, no points


def can_book(booker_id: int, slot: Slot, suspended: set[int], now: datetime) -> bool:
    """FR-7, FR-29: slot is free, in the future, not the booker's own,
    and the booker is not suspended."""
    raise NotImplementedError("BWL 2: FR-7")


def cancellation_points(cancelled_at: datetime, start: datetime) -> int:
    """FR-10: 1 if cancelled less than 24 h before the start, else 0."""
    raise NotImplementedError("BWL 2: FR-10")


def setup_status(booking: Booking, now: datetime) -> SetupStatus:
    """FR-12: both participants agreed -> CONFIRMED; otherwise CANCEL from
    24 h before the start, REMIND from 48 h before, else PENDING.

    Booked less than 24 h before the start (booking.booked_at): the deadline
    does not apply, so never REMIND or CANCEL, only PENDING or CONFIRMED
    (Session 2, 24.11.2026)."""
    raise NotImplementedError("BWL 2: FR-12")
