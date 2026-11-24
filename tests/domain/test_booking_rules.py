"""Tests of domain/booking_rules.py (BWL 2): FR-7, FR-10, FR-12, part of FR-29.

Written before the code (plan, section 3). Every expected value comes from the FR, not from
what the code returns. Times are local St. Gallen times via ``zurich(...)``.
B-1 to B-4 are the test cases of the plan (Aufteilung, section 5).
"""

from datetime import timedelta

import pytest

from domain.booking_rules import SetupStatus, can_book, cancellation_points, setup_status
from domain.testing import zurich
from domain.types import Booking, Slot

OWNER = 1
BOOKER = 2
OTHER = 3
START = zurich(2026, 12, 10, 14)  # 10.12.2026 14:00
NOW = zurich(2026, 12, 1, 9)  # well before the start


def make_slot(*, owner_id: int = OWNER, booked: bool = False, start=START) -> Slot:
    return Slot(
        slot_id=10,
        owner_id=owner_id,
        start=start,
        duration=timedelta(hours=1),
        online=True,
        booked=booked,
    )


def make_booking(agreed: set[int]) -> Booking:
    return Booking(
        booking_id=100,
        slot=make_slot(booked=True),
        booker_id=BOOKER,
        agreed=frozenset(agreed),
    )


# ── FR-7, FR-29: can_book ─────────────────────────────────────────────────────────────────


def test_fr7_free_future_slot_of_another_student_can_be_booked():
    assert can_book(BOOKER, make_slot(), suspended=set(), now=NOW) is True


def test_fr7_b4_own_slot_and_booked_slot_cannot_be_booked():
    """B-4: the booker owns the slot; another slot is already booked."""
    assert can_book(OWNER, make_slot(), suspended=set(), now=NOW) is False
    assert can_book(BOOKER, make_slot(booked=True), suspended=set(), now=NOW) is False


def test_fr7_slot_in_the_past_or_starting_now_cannot_be_booked():
    assert can_book(BOOKER, make_slot(), suspended=set(), now=START + timedelta(minutes=1)) is False
    assert can_book(BOOKER, make_slot(), suspended=set(), now=START) is False


def test_fr29_suspended_student_cannot_book():
    assert can_book(BOOKER, make_slot(), suspended={BOOKER}, now=NOW) is False


def test_fr29_only_the_booker_counts_as_suspended():
    """Someone else being suspended does not block this booking."""
    assert can_book(BOOKER, make_slot(), suspended={OTHER}, now=NOW) is True


# ── FR-10: cancellation_points ────────────────────────────────────────────────────────────


def test_fr10_b1_late_cancellation_boundary():
    """B-1: exactly 24 h before is not "less than 24 hours", so no point."""
    assert cancellation_points(zurich(2026, 12, 9, 14, 1), START) == 1
    assert cancellation_points(zurich(2026, 12, 9, 14, 0), START) == 0


def test_fr10_early_cancellation_gives_no_point():
    assert cancellation_points(zurich(2026, 12, 1, 9), START) == 0


def test_fr10_cancellation_after_the_start_is_late():
    assert cancellation_points(START + timedelta(minutes=5), START) == 1


# ── FR-12: setup_status ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (zurich(2026, 12, 8, 13), SetupStatus.PENDING),  # 49 h before
        (zurich(2026, 12, 8, 15), SetupStatus.REMIND),  # 47 h before
        (zurich(2026, 12, 9, 15), SetupStatus.CANCEL),  # 23 h before
    ],
)
def test_fr12_b2_only_one_agreed(now, expected):
    """B-2: start 10.12. 14:00, only one student has agreed."""
    assert setup_status(make_booking({BOOKER}), now) == expected


def test_fr12_b3_both_agreed_is_confirmed_even_late():
    """B-3: both agreed, 23 h before the start."""
    assert setup_status(make_booking({OWNER, BOOKER}), zurich(2026, 12, 9, 15)) is (
        SetupStatus.CONFIRMED
    )


def test_fr12_nobody_agreed_is_pending_early():
    assert setup_status(make_booking(set()), NOW) is SetupStatus.PENDING


def test_fr12_boundaries_48h_and_24h():
    """FR-12 says "from 48 h / 24 h before": the exact moment is included."""
    booking = make_booking({OWNER})
    assert setup_status(booking, START - timedelta(hours=48)) is SetupStatus.REMIND
    assert setup_status(booking, START - timedelta(hours=24)) is SetupStatus.CANCEL


def test_fr12_agreement_of_a_third_student_does_not_count():
    """Only the two participants (slot owner and booker) can confirm the setup."""
    booking = make_booking({BOOKER, OTHER})
    assert setup_status(booking, NOW) is SetupStatus.PENDING
