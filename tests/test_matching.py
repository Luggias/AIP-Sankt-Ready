"""Tests for domain/matching.py (BWL 1). Expected values come from the FRs."""
from datetime import datetime, timedelta

from domain.matching import Criteria, find_partners
from domain.types import Format, Profile, Slot, Track

# --- Test data helpers --------------------------------------------------------
# A fixed "now", so the tests give the same result on every day.
NOW = datetime(2026, 12, 1, 12, 0)
TOMORROW = NOW + timedelta(days=1)
YESTERDAY = NOW - timedelta(days=1)


def profile(student_id, tracks=(Track.CONSULTING,), formats=(Format.CASE,),
            languages=("de",), major="BWL", semester=3):
    """A student profile; unless stated otherwise: Consulting, Case, German."""
    return Profile(student_id=student_id, major=major, semester=semester,
                   tracks=frozenset(tracks), formats=frozenset(formats),
                   gpa=None, internships={}, languages=frozenset(languages))


def slot(slot_id, owner_id, start=TOMORROW, booked=False):
    """A one-hour online slot; unless stated otherwise: tomorrow and free."""
    return Slot(slot_id=slot_id, owner_id=owner_id, start=start,
                duration=timedelta(hours=1), online=True, booked=booked)


def ids(matches):
    """Only the student numbers of the result, easier to compare."""
    return [m.profile.student_id for m in matches]


CONSULTING_CASE_DE = Criteria(track=Track.CONSULTING, format=Format.CASE,
                              language="de")


# --- Tests --------------------------------------------------------------------
def test_m1_searcher_is_never_in_result():  # FR-6
    # Arrange: Anna (1) matches the criteria herself and has a free slot tomorrow
    anna = profile(1)
    # Act: Anna searches
    result = find_partners(searcher_id=1, criteria=CONSULTING_CASE_DE,
                           profiles=[anna], slots=[slot(10, owner_id=1)],
                           suspended=set(), now=NOW)
    # Assert: FR-6 says "never the searching student"
    assert ids(result) == []

def test_m2_only_students_with_free_future_slot():  # FR-6
    # Arrange: B (2) matches, but her only slot is booked;
    #          C (3) matches, but her slot was yesterday
    b = profile(2)
    c = profile(3)
    slots = [slot(20, owner_id=2, booked=True),
             slot(30, owner_id=3, start=YESTERDAY)]
    # Act: Anna (1) searches
    result = find_partners(searcher_id=1, criteria=CONSULTING_CASE_DE,
                           profiles=[b, c], slots=slots,
                           suspended=set(), now=NOW)
    # Assert: FR-6 says "only students who have at least one free future slot"
    assert ids(result) == []


def test_m3_only_students_matching_track_format_language():  # FR-5
    # Arrange: B (2) offers Consulting, Case, German and has a free slot tomorrow
    b = profile(2)
    slots = [slot(20, owner_id=2)]
    law_case_de = Criteria(track=Track.LAW, format=Format.CASE, language="de")
    # Act + Assert 1: Anna searches for Law -> B's track does not match
    result = find_partners(searcher_id=1, criteria=law_case_de,
                           profiles=[b], slots=slots,
                           suspended=set(), now=NOW)
    assert ids(result) == []
    # Act + Assert 2: Anna searches for Consulting -> exactly B
    result = find_partners(searcher_id=1, criteria=CONSULTING_CASE_DE,
                           profiles=[b], slots=slots,
                           suspended=set(), now=NOW)
    assert ids(result) == [2]