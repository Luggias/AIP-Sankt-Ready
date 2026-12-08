"""Tests of domain/booking_rules.py (BWL 2): FR-7, FR-10, FR-12, part of FR-29;
cancellation agreed by both and moving a session (#57, weekly of 2.12.2026).

Written before the code (plan, section 3). Every expected value comes from the FR, not from
what the code returns. Times are local St. Gallen times via ``zurich(...)``.
B-1 to B-4 are the test cases of the plan (Aufteilung, section 5).
"""

from datetime import timedelta

import pytest

from domain.booking_rules import (
    SetupStatus,
    can_book,
    can_move,
    cancellation_points,
    setup_status,
)
from domain.testing import zurich
from domain.types import Booking, Format, Slot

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
        format=Format.TECHNICAL,
        online=True,
        booked=booked,
    )


def make_booking(agreed: set[int], booked_at=NOW, *, start=START, moved_at=None) -> Booking:
    return Booking(
        booking_id=100,
        slot=make_slot(booked=True, start=start),
        booker_id=BOOKER,
        agreed=frozenset(agreed),
        booked_at=booked_at,
        moved_at=moved_at,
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


# ── FR-12, Session 2 (24.11.2026): short-notice bookings have no deadline ───────────────


def test_fr12_short_notice_booking_has_no_deadline():
    """Booked 5 h before the start, nobody agreed, 1 h before the start: still PENDING."""
    booking = make_booking(set(), booked_at=START - timedelta(hours=5))
    assert setup_status(booking, START - timedelta(hours=1)) is SetupStatus.PENDING


def test_fr12_booked_exactly_24h_before_still_has_the_deadline():
    """Exactly 24 h before is not "less than 24 h": the deadline applies, so CANCEL."""
    booking = make_booking({BOOKER}, booked_at=START - timedelta(hours=24))
    assert setup_status(booking, START - timedelta(hours=24)) is SetupStatus.CANCEL


def test_fr12_short_notice_booking_can_still_be_confirmed():
    booking = make_booking({OWNER, BOOKER}, booked_at=START - timedelta(hours=5))
    assert setup_status(booking, START - timedelta(hours=1)) is SetupStatus.CONFIRMED


# ── FR-10, #57: cancellation agreed by both gives no point ───────────────────────────────


def test_fr10_cancellation_agreed_by_both_gives_no_point_even_shortly_before():
    """Weekly 2.12.: both agree to cancel, 1 h before the start: 0 points, not 1."""
    assert cancellation_points(START - timedelta(hours=1), START, agreed_by_both=True) == 0


def test_fr10_cancellation_agreed_by_both_early_gives_no_point():
    assert cancellation_points(NOW, START, agreed_by_both=True) == 0


def test_fr10_without_agreement_the_24h_rule_stays():
    """Without the new argument (or with False) everything is as before, boundary included."""
    late = START - timedelta(hours=23, minutes=59)
    exactly_24h = START - timedelta(hours=24)
    assert cancellation_points(late, START) == 1
    assert cancellation_points(late, START, agreed_by_both=False) == 1
    assert cancellation_points(exactly_24h, START) == 0
    assert cancellation_points(exactly_24h, START, agreed_by_both=False) == 0


# ── #57: can_move, proposing a new time ──────────────────────────────────────────────────

NEW_START = START + timedelta(days=1)  # 11.12.2026 14:00


def test_move_to_a_later_future_time_is_allowed():
    assert can_move(make_booking(set()), NEW_START, suspended=set(), now=NOW) is True


def test_move_to_an_earlier_future_time_is_allowed():
    earlier = START - timedelta(days=2)  # 8.12., still after NOW (1.12.)
    assert can_move(make_booking(set()), earlier, suspended=set(), now=NOW) is True


def test_move_after_the_start_is_not_allowed():
    """The session has started (or is over): it can no longer move."""
    booking = make_booking(set())
    assert can_move(booking, NEW_START, set(), now=START + timedelta(minutes=30)) is False


def test_move_at_the_exact_start_is_not_allowed():
    """The rule is now < start: at the start itself the session has begun."""
    assert can_move(make_booking(set()), NEW_START, set(), now=START) is False


def test_move_to_a_time_in_the_past_is_not_allowed():
    assert can_move(make_booking(set()), NOW - timedelta(hours=1), set(), now=NOW) is False


def test_move_to_now_is_not_allowed():
    """The new start must lie in the future; now itself is not the future."""
    assert can_move(make_booking(set()), NOW, set(), now=NOW) is False


def test_move_to_the_same_start_is_not_allowed():
    assert can_move(make_booking(set()), START, set(), now=NOW) is False


@pytest.mark.parametrize("who", [OWNER, BOOKER])
def test_fr29_move_not_allowed_if_a_participant_is_suspended(who):
    assert can_move(make_booking(set()), NEW_START, suspended={who}, now=NOW) is False


def test_fr29_suspension_of_a_third_student_does_not_matter():
    assert can_move(make_booking(set()), NEW_START, suspended={OTHER}, now=NOW) is True


def test_move_one_minute_before_the_start_is_allowed():
    """Review of #63 (CS 1): the boundary from the True side. "Not started yet" is now < start."""
    now = START - timedelta(minutes=1)
    assert can_move(make_booking(set()), NEW_START, set(), now=now) is True


def test_move_to_one_minute_from_now_is_allowed():
    """Review of #63 (CS 2): the domain only asks for a start in the future; the minimum lead of
    15 minutes is the app's (#61). Both students agree to the new time, so a short lead is meant."""
    now = START - timedelta(hours=5)
    assert can_move(make_booking(set()), now + timedelta(minutes=1), set(), now=now) is True


def test_move_to_fifteen_minutes_from_now_is_allowed():
    """The app's minimum lead (#61) is allowed by the domain as well."""
    now = START - timedelta(hours=5)
    assert can_move(make_booking(set()), now + timedelta(minutes=15), set(), now=now) is True


# ── FR-10, review of #63: cancellation agreed by both after the start ─────────────────────


def test_fr10_cancellation_agreed_by_both_after_the_start_gives_no_point():
    """Agreed by both is never late, also after the start (the API refuses cancelling then)."""
    after = START + timedelta(minutes=10)
    assert cancellation_points(after, START, agreed_by_both=True) == 0
    assert cancellation_points(after, START) == 1


# ── FR-12 after a move (#57, review of #63): the deadline counts from the last fixing ────

EARLY = zurich(2026, 12, 1, 9)  # booked long before


def test_fr12_moved_to_less_than_24h_before_has_no_deadline():
    """CS 1's example: booked 1.12., moved on 9.12. at 13:00 to 9.12. 15:00, nobody agreed.
    The new start is less than 24 h after the move: no deadline, so PENDING, not CANCEL."""
    new_start = zurich(2026, 12, 9, 15)
    booking = make_booking(
        set(), booked_at=EARLY, start=new_start, moved_at=zurich(2026, 12, 9, 13)
    )
    assert setup_status(booking, zurich(2026, 12, 9, 14)) is SetupStatus.PENDING


def test_fr12_cs2_example_moved_shortly_before_is_not_cancelled():
    """CS 2's example: booked 1.12. for 10.12. 14:00; on 9.12. 15:00 moved to 9.12. 18:00."""
    booking = make_booking(
        {BOOKER},
        booked_at=EARLY,
        start=zurich(2026, 12, 9, 18),
        moved_at=zurich(2026, 12, 9, 15),
    )
    assert setup_status(booking, zurich(2026, 12, 9, 15, 10)) is SetupStatus.PENDING


def test_fr12_moved_exactly_24h_before_still_has_the_deadline():
    """Like a booking: exactly 24 h before the new start is not "less than", the deadline stays."""
    new_start = zurich(2026, 12, 9, 15)
    booking = make_booking(
        set(), booked_at=EARLY, start=new_start, moved_at=new_start - timedelta(hours=24)
    )
    assert setup_status(booking, new_start - timedelta(hours=24)) is SetupStatus.CANCEL


def test_fr12_moved_early_keeps_the_deadline_from_the_new_start():
    """Moved 5 days before the new start: the normal deadline, counted from the new start."""
    new_start = zurich(2026, 12, 12, 14)
    booking = make_booking(
        {BOOKER}, booked_at=EARLY, start=new_start, moved_at=new_start - timedelta(days=5)
    )
    assert setup_status(booking, new_start - timedelta(hours=47)) is SetupStatus.REMIND
    assert setup_status(booking, new_start - timedelta(hours=23)) is SetupStatus.CANCEL


def test_fr12_short_notice_booking_moved_early_gets_the_deadline_back():
    """The last fixing of the time counts: booked at short notice, then moved 3 days ahead."""
    booking = make_booking(
        set(),
        booked_at=START - timedelta(hours=5),
        start=START + timedelta(days=3),
        moved_at=START - timedelta(hours=4),
    )
    assert setup_status(booking, START + timedelta(days=2, hours=1)) is SetupStatus.CANCEL


def test_fr12_moved_and_both_agreed_is_confirmed():
    new_start = zurich(2026, 12, 9, 15)
    booking = make_booking(
        {OWNER, BOOKER}, booked_at=EARLY, start=new_start, moved_at=zurich(2026, 12, 9, 13)
    )
    assert setup_status(booking, zurich(2026, 12, 9, 14)) is SetupStatus.CONFIRMED
