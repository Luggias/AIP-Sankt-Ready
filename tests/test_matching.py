"""Tests for domain/matching.py (BWL 1). Expected values come from the FRs."""
from datetime import datetime, timedelta

from domain.matching import Criteria, find_partners
from domain.types import Format, Gpa, Profile, Slot, Track

# --- Test data helpers --------------------------------------------------------
# A fixed "now", so the tests give the same result on every day.
NOW = datetime(2026, 12, 1, 12, 0)
TOMORROW = NOW + timedelta(days=1)
IN_3_DAYS = NOW + timedelta(days=3)
YESTERDAY = NOW - timedelta(days=1)


def profile(student_id, tracks=(Track.CONSULTING,), formats=(Format.CASE,),
            languages=("de",), major="BWL", semester=3, gpa=None,
            internships=None):
    """A student profile; unless stated otherwise: Consulting, Case, German."""
    return Profile(student_id=student_id, major=major, semester=semester,
                   tracks=frozenset(tracks), formats=frozenset(formats),
                   gpa=gpa, internships=internships or {},
                   languages=frozenset(languages))


def slot(slot_id, owner_id, start=TOMORROW, booked=False):
    """A one-hour online slot; unless stated otherwise: tomorrow and free."""
    return Slot(slot_id=slot_id, owner_id=owner_id, start=start,
                duration=timedelta(hours=1), online=True, booked=booked)


def ids(matches):
    """Only the student numbers of the result, easier to compare."""
    return [m.profile.student_id for m in matches]


CONSULTING_CASE_DE = Criteria(track=Track.CONSULTING, format=Format.CASE,
                              language="de")


def search(criteria, profiles, slots, suspended=frozenset(), scores=None):
    """Anna (student 1) searches; she is never one of the profiles below
    unless a test says so."""
    return find_partners(searcher_id=1, criteria=criteria, profiles=profiles,
                         slots=slots, suspended=set(suspended), now=NOW,
                         scores=scores)


# --- FR-6: searcher, free future slots ----------------------------------------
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


def test_m4_slot_starting_exactly_now_is_not_future():  # FR-6 [decision]
    # Boundary: "future" means strictly after now [decision 21.11.]
    b = profile(2)
    assert ids(search(CONSULTING_CASE_DE, [b], [slot(20, 2, start=NOW)])) == []


def test_m5_match_lists_only_free_future_slots_sorted():  # FR-6 [decision]
    # B has a past, a booked and two free future slots (given out of order)
    b = profile(2)
    slots = [slot(21, 2, start=YESTERDAY),
             slot(22, 2, start=TOMORROW, booked=True),
             slot(23, 2, start=IN_3_DAYS),
             slot(24, 2, start=TOMORROW + timedelta(hours=2))]
    result = search(CONSULTING_CASE_DE, [b], slots)
    # Only the two free future slots, earliest first
    assert [s.slot_id for s in result[0].free_slots] == [24, 23]


def test_m6_results_sorted_by_earliest_free_slot():  # FR-5 [decision]
    # B's first free slot is in 3 days, C's is tomorrow
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2, start=IN_3_DAYS), slot(30, 3, start=TOMORROW)]
    assert ids(search(CONSULTING_CASE_DE, [b, c], slots)) == [3, 2]


# --- Ties: average of the three FR-15 scores, then student_id ----------------
def sc(punctuality, engagement, preparation):
    """The scores of one student as ratings_blacklist.scores() returns them."""
    return {"punctuality": punctuality, "engagement": engagement,
            "preparation": preparation}


def test_m15_earlier_slot_beats_higher_scores():  # FR-5 [decision]
    # The scores only break ties: B's slot is earlier, so B comes first
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2, start=TOMORROW), slot(30, 3, start=IN_3_DAYS)]
    assert ids(search(CONSULTING_CASE_DE, [b, c], slots,
                      scores={2: sc(2, 2, 2), 3: sc(5, 5, 5)})) == [2, 3]


def test_m16_same_slot_higher_average_first():  # FR-5, FR-15 [decision]
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2), slot(30, 3)]  # both tomorrow
    # B: average 3.0, C: average 4.5
    assert ids(search(CONSULTING_CASE_DE, [b, c], slots,
                      scores={2: sc(3, 3, 3), 3: sc(5, 4, 4.5)})) == [3, 2]


def test_m17_same_slot_without_scores_comes_last():  # FR-5, FR-15 [decision]
    # B (2) has fewer than 3 ratings (None), D (4) is missing, E (5) has scores
    b = profile(2)
    d = profile(4)
    e = profile(5)
    slots = [slot(20, 2), slot(40, 4), slot(50, 5)]
    assert ids(search(CONSULTING_CASE_DE, [d, e, b], slots,
                      scores={2: None, 5: sc(2, 2, 2)})) == [5, 2, 4]


def test_m18_same_slot_same_average_by_student_id():  # FR-5 [decision]
    # Profiles given in reverse order; the result must not depend on that.
    # B: average 4.0, C: average (5 + 4 + 3) / 3 = 4.0
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2), slot(30, 3)]
    assert ids(search(CONSULTING_CASE_DE, [c, b], slots,
                      scores={2: sc(4, 4, 4), 3: sc(5, 4, 3)})) == [2, 3]
    assert ids(search(CONSULTING_CASE_DE, [c, b], slots)) == [2, 3]


def test_m19_match_carries_the_three_scores():  # FR-5, FR-15
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2), slot(30, 3, start=IN_3_DAYS)]
    result = search(CONSULTING_CASE_DE, [b, c], slots,
                    scores={2: sc(4.5, 3.8, 4.2)})
    assert [m.scores for m in result] == [sc(4.5, 3.8, 4.2), None]


def test_m20_tie_break_uses_average_not_one_score():  # FR-5 [decision]
    # B is perfectly punctual but weak otherwise (average 7/3 = 2.33);
    # C is 3 everywhere (average 3.0). The average decides: C first.
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2), slot(30, 3)]
    assert ids(search(CONSULTING_CASE_DE, [b, c], slots,
                      scores={2: sc(5, 1, 1), 3: sc(3, 3, 3)})) == [3, 2]


# --- FR-29: suspended students ------------------------------------------------
def test_m7_suspended_student_is_not_shown():  # FR-29
    # B (2) and C (3) both match and have a free slot; B is suspended
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2), slot(30, 3)]
    assert ids(search(CONSULTING_CASE_DE, [b, c], slots, suspended={2})) == [3]


# --- FR-5: track, format, language --------------------------------------------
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


def test_m8_format_or_language_mismatch_excludes():  # FR-5
    b = profile(2)  # Case, German
    slots = [slot(20, 2)]
    fit = Criteria(track=Track.CONSULTING, format=Format.FIT, language="de")
    english = Criteria(track=Track.CONSULTING, format=Format.CASE,
                       language="en")
    assert ids(search(fit, [b], slots)) == []
    assert ids(search(english, [b], slots)) == []


def test_m9_one_of_several_values_is_enough():  # FR-5
    # B lists several tracks, formats and languages; the searched ones are among them
    b = profile(2, tracks=(Track.LAW, Track.CONSULTING),
                formats=(Format.FIT, Format.CASE), languages=("en", "de"))
    assert ids(search(CONSULTING_CASE_DE, [b], [slot(20, 2)])) == [2]


# --- FR-5: optional filters ---------------------------------------------------
def test_m10_without_optional_filters_all_matching_students():  # FR-5
    # B and C differ only in major, semester, GPA and internships
    b = profile(2, major="BWL", semester=3, gpa=Gpa.HIGH, internships={1: 1})
    c = profile(3, major="VWL", semester=7, gpa=None, internships={})
    slots = [slot(20, 2), slot(30, 3, start=IN_3_DAYS)]
    assert ids(search(CONSULTING_CASE_DE, [b, c], slots)) == [2, 3]


def test_m11_filter_by_major():  # FR-5
    b = profile(2, major="BWL")
    c = profile(3, major="VWL")
    slots = [slot(20, 2), slot(30, 3)]
    crit = Criteria(track=Track.CONSULTING, format=Format.CASE, language="de",
                    major="VWL")
    assert ids(search(crit, [b, c], slots)) == [3]


def test_m12_filter_by_minimum_semester():  # FR-5 [decision: "from semester X on"]
    # Filter "semester 5" means semester 5 or higher
    b = profile(2, semester=3)
    c = profile(3, semester=5)
    d = profile(4, semester=7)
    slots = [slot(20, 2), slot(30, 3), slot(40, 4)]
    crit = Criteria(track=Track.CONSULTING, format=Format.CASE, language="de",
                    semester=5)
    assert ids(search(crit, [b, c, d], slots)) == [3, 4]


def test_m13_filter_by_gpa_this_or_better():  # FR-5, FR-3a [decision: "this or better"]
    # Order of the categories: 5.5+ (HIGH) > 5.0-5.49 (MID) > below 5.0 (LOW)
    b = profile(2, gpa=Gpa.HIGH)
    c = profile(3, gpa=Gpa.MID)
    d = profile(4, gpa=Gpa.LOW)
    e = profile(5, gpa=None)  # no GPA category given
    slots = [slot(20, 2), slot(30, 3), slot(40, 4), slot(50, 5)]
    crit = Criteria(track=Track.CONSULTING, format=Format.CASE, language="de",
                    gpa=Gpa.MID)
    # Filter MID: HIGH and MID are shown, LOW and "no GPA" are not
    assert ids(search(crit, [b, c, d, e], slots)) == [2, 3]


def test_m14_filter_by_internship_tier():  # FR-5, FR-3b
    b = profile(2, internships={1: 1})
    c = profile(3, internships={2: 2})
    d = profile(4, internships={1: 0})  # tier 1 stated, but zero internships
    slots = [slot(20, 2), slot(30, 3), slot(40, 4)]
    crit = Criteria(track=Track.CONSULTING, format=Format.CASE, language="de",
                    tier=1)
    # Criteria says ">= 1 internship in this tier"
    assert ids(search(crit, [b, c, d], slots)) == [2]
