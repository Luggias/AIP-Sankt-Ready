"""Tests for domain/matching.py (BWL 1). Expected values come from the FRs."""

from datetime import timedelta

from domain.matching import Criteria, find_partners
from domain.testing import utc
from domain.types import DURATIONS, Format, Gpa, Profile, Slot, Track

# --- Test data helpers --------------------------------------------------------
# A fixed "now", so the tests give the same result on every day.
NOW = utc(2026, 12, 1, 12)
TOMORROW = NOW + timedelta(days=1)
IN_2_DAYS = NOW + timedelta(days=2)
IN_3_DAYS = NOW + timedelta(days=3)
YESTERDAY = NOW - timedelta(days=1)


def profile(
    student_id,
    tracks=(Track.CONSULTING,),
    languages=("de",),
    programme="BWL",
    semester=3,
    gpa=None,
    internships=None,
    target_firms=(),
):
    """A student profile; unless stated otherwise: Consulting, German, BWL."""
    return Profile(
        student_id=student_id,
        programme=programme,
        semester=semester,
        tracks=frozenset(tracks),
        gpa=gpa,
        internships=internships or {},
        languages=frozenset(languages),
        target_firms=frozenset(target_firms),
    )


def slot(
    slot_id, owner_id, start=TOMORROW, booked=False, format=Format.CASE, track=None, languages=None
):
    """An online slot; unless stated otherwise: a Case slot tomorrow, free,
    with a duration allowed for its format (FR-4). Without track and
    languages it is a slot from before #49: the profile decides."""
    topic = {}  # #56: only passed when a test sets them
    if track is not None:
        topic["track"] = track
    if languages is not None:
        topic["languages"] = frozenset(languages)
    return Slot(
        slot_id=slot_id,
        owner_id=owner_id,
        start=start,
        duration=timedelta(minutes=DURATIONS[format][0]),
        format=format,
        online=True,
        booked=booked,
        **topic,
    )


def ids(matches):
    """Only the student numbers of the result, easier to compare."""
    return [m.profile.student_id for m in matches]


CONSULTING_CASE_DE = Criteria(
    track=Track.CONSULTING, format=Format.CASE, languages=frozenset({"de"})
)


def search(criteria, profiles, slots, suspended=frozenset(), scores=None):
    """Anna (student 1) searches; she is never one of the profiles below
    unless a test says so."""
    return find_partners(
        searcher_id=1,
        criteria=criteria,
        profiles=profiles,
        slots=slots,
        suspended=set(suspended),
        now=NOW,
        scores=scores,
    )


# --- FR-6: searcher, free future slots ----------------------------------------
def test_m1_searcher_is_never_in_result():  # FR-6
    # Arrange: Anna (1) matches the criteria herself and has a free slot tomorrow
    anna = profile(1)
    # Act: Anna searches
    result = find_partners(
        searcher_id=1,
        criteria=CONSULTING_CASE_DE,
        profiles=[anna],
        slots=[slot(10, owner_id=1)],
        suspended=set(),
        now=NOW,
    )
    # Assert: FR-6 says "never the searching student"
    assert ids(result) == []


def test_m2_only_students_with_free_future_slot():  # FR-6
    # Arrange: B (2) matches, but her only slot is booked;
    #          C (3) matches, but her slot was yesterday
    b = profile(2)
    c = profile(3)
    slots = [slot(20, owner_id=2, booked=True), slot(30, owner_id=3, start=YESTERDAY)]
    # Act: Anna (1) searches
    result = find_partners(
        searcher_id=1,
        criteria=CONSULTING_CASE_DE,
        profiles=[b, c],
        slots=slots,
        suspended=set(),
        now=NOW,
    )
    # Assert: FR-6 says "only students who have at least one free future slot"
    assert ids(result) == []


def test_m4_slot_starting_exactly_now_is_not_future():  # FR-6 [decision]
    # Boundary: "future" means strictly after now [decision 21.11.]
    b = profile(2)
    assert ids(search(CONSULTING_CASE_DE, [b], [slot(20, 2, start=NOW)])) == []


def test_m5_match_lists_only_free_future_slots_sorted():  # FR-6 [decision]
    # B has a past, a booked and two free future slots (given out of order)
    b = profile(2)
    slots = [
        slot(21, 2, start=YESTERDAY),
        slot(22, 2, start=TOMORROW, booked=True),
        slot(23, 2, start=IN_3_DAYS),
        slot(24, 2, start=TOMORROW + timedelta(hours=2)),
    ]
    result = search(CONSULTING_CASE_DE, [b], slots)
    # Only the two free future slots, earliest first
    assert [s.slot_id for s in result[0].free_slots] == [24, 23]


def test_m6_results_sorted_by_earliest_free_slot():  # FR-5 [decision]
    # B's first free slot is in 3 days, C's is tomorrow
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2, start=IN_3_DAYS), slot(30, 3, start=TOMORROW)]
    assert ids(search(CONSULTING_CASE_DE, [b, c], slots)) == [3, 2]


def test_m21_slot_of_another_format_does_not_count():  # FR-5, FR-6 (Session 2)
    # The format belongs to the slot: only free slots of the searched format count.
    # B (2) only has a Fit slot; C (3) has a Fit slot tomorrow and a Case slot in 3 days.
    b = profile(2)
    c = profile(3)
    slots = [
        slot(20, 2, format=Format.FIT),
        slot(30, 3, start=TOMORROW, format=Format.FIT),
        slot(31, 3, start=IN_3_DAYS, format=Format.CASE),
    ]
    result = search(CONSULTING_CASE_DE, [b, c], slots)
    assert ids(result) == [3]
    assert [s.slot_id for s in result[0].free_slots] == [31]


# --- Ties: average over all score values, then student_id --------------------
def sc(punctuality, engagement, preparation):
    """The scores of one student as ratings_blacklist.scores() returns them."""
    return {"punctuality": punctuality, "engagement": engagement, "preparation": preparation}


def test_m15_earlier_slot_beats_higher_scores():  # FR-5 [decision]
    # The scores only break ties: B's slot is earlier, so B comes first
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2, start=TOMORROW), slot(30, 3, start=IN_3_DAYS)]
    assert ids(
        search(CONSULTING_CASE_DE, [b, c], slots, scores={2: sc(2, 2, 2), 3: sc(5, 5, 5)})
    ) == [2, 3]


def test_m16_same_slot_higher_average_first():  # FR-5, FR-15 [decision]
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2), slot(30, 3)]  # both tomorrow
    # B: average 3.0, C: average 4.5
    assert ids(
        search(CONSULTING_CASE_DE, [b, c], slots, scores={2: sc(3, 3, 3), 3: sc(5, 4, 4.5)})
    ) == [3, 2]


def test_m17_same_slot_without_scores_comes_last():  # FR-5, FR-15 [decision]
    # B (2) has fewer than 3 ratings (None), D (4) is missing, E (5) has scores
    b = profile(2)
    d = profile(4)
    e = profile(5)
    slots = [slot(20, 2), slot(40, 4), slot(50, 5)]
    scores = {2: None, 5: sc(2, 2, 2)}
    assert ids(search(CONSULTING_CASE_DE, [d, e, b], slots, scores=scores)) == [5, 2, 4]


def test_m18_same_slot_same_average_by_student_id():  # FR-5 [decision]
    # Profiles given in reverse order; the result must not depend on that.
    # B: average 4.0, C: average (5 + 4 + 3) / 3 = 4.0
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2), slot(30, 3)]
    assert ids(
        search(CONSULTING_CASE_DE, [c, b], slots, scores={2: sc(4, 4, 4), 3: sc(5, 4, 3)})
    ) == [2, 3]
    assert ids(search(CONSULTING_CASE_DE, [c, b], slots)) == [2, 3]


def test_m19_match_carries_the_three_scores():  # FR-5, FR-15
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2), slot(30, 3, start=IN_3_DAYS)]
    result = search(CONSULTING_CASE_DE, [b, c], slots, scores={2: sc(4.5, 3.8, 4.2)})
    assert [m.scores for m in result] == [sc(4.5, 3.8, 4.2), None]


def test_m20_tie_break_uses_average_not_one_score():  # FR-5 [decision]
    # B is perfectly punctual but weak otherwise (average 7/3 = 2.33);
    # C is 3 everywhere (average 3.0). The average decides: C first.
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2), slot(30, 3)]
    assert ids(
        search(CONSULTING_CASE_DE, [b, c], slots, scores={2: sc(5, 1, 1), 3: sc(3, 3, 3)})
    ) == [3, 2]


def test_m23_scores_with_missing_keys_do_not_crash():  # FR-15 [decision]
    # Average over all values of the dict; None or an empty dict = no scores.
    # B: only punctuality 4 (average 4.0); C: empty dict (no scores, last);
    # D: 3 everywhere (3.0); E: engagement 5, preparation 4 (average 4.5).
    b = profile(2)
    c = profile(3)
    d = profile(4)
    e = profile(5)
    slots = [slot(20, 2), slot(30, 3), slot(40, 4), slot(50, 5)]
    scores = {
        2: {"punctuality": 4},
        3: {},
        4: sc(3, 3, 3),
        5: {"engagement": 5, "preparation": 4},
    }
    assert ids(search(CONSULTING_CASE_DE, [b, c, d, e], slots, scores=scores)) == [5, 2, 4, 3]


# --- FR-29: suspended students ------------------------------------------------
def test_m7_suspended_student_is_not_shown():  # FR-29
    # B (2) and C (3) both match and have a free slot; B is suspended
    b = profile(2)
    c = profile(3)
    slots = [slot(20, 2), slot(30, 3)]
    assert ids(search(CONSULTING_CASE_DE, [b, c], slots, suspended={2})) == [3]


# --- FR-5: track, format, language --------------------------------------------
def test_m3_only_students_matching_track_format_language():  # FR-5
    # Arrange: B (2) offers Consulting and German and has a free Case slot tomorrow
    b = profile(2)
    slots = [slot(20, owner_id=2, format=Format.CASE)]
    law_case_de = Criteria(track=Track.LAW, format=Format.CASE, languages=frozenset({"de"}))
    # Act + Assert 1: Anna searches for Law -> B's track does not match
    result = find_partners(
        searcher_id=1,
        criteria=law_case_de,
        profiles=[b],
        slots=slots,
        suspended=set(),
        now=NOW,
    )
    assert ids(result) == []
    # Act + Assert 2: Anna searches for Consulting, Case, German or English -> exactly B
    consulting_case_de_en = Criteria(
        track=Track.CONSULTING, format=Format.CASE, languages=frozenset({"de", "en"})
    )
    result = find_partners(
        searcher_id=1,
        criteria=consulting_case_de_en,
        profiles=[b],
        slots=slots,
        suspended=set(),
        now=NOW,
    )
    assert ids(result) == [2]


def test_m8_format_or_language_mismatch_excludes():  # FR-5
    b = profile(2)  # German, one free Case slot
    slots = [slot(20, 2, format=Format.CASE)]
    fit = Criteria(track=Track.CONSULTING, format=Format.FIT, languages=frozenset({"de"}))
    english = Criteria(track=Track.CONSULTING, format=Format.CASE, languages=frozenset({"en"}))
    english_or_french = Criteria(
        track=Track.CONSULTING, format=Format.CASE, languages=frozenset({"en", "fr"})
    )
    assert ids(search(fit, [b], slots)) == []  # B has no Fit slot
    assert ids(search(english, [b], slots)) == []
    assert ids(search(english_or_french, [b], slots)) == []  # no language shared


def test_m9_one_of_several_values_is_enough():  # FR-5
    # B lists several tracks and languages and has a Fit and a Case slot;
    # the search shares one track and one language, and asks for Case
    b = profile(2, tracks=(Track.LAW, Track.CONSULTING), languages=("en", "de"))
    slots = [slot(20, 2, format=Format.FIT), slot(21, 2, format=Format.CASE)]
    crit = Criteria(track=Track.CONSULTING, format=Format.CASE, languages=frozenset({"fr", "de"}))
    result = search(crit, [b], slots)
    assert ids(result) == [2]
    assert [s.slot_id for s in result[0].free_slots] == [21]  # only the Case slot


# --- FR-5: optional filters ---------------------------------------------------
def test_m10_without_optional_filters_all_matching_students():  # FR-5
    # B and C differ only in programme, semester, GPA and internships
    b = profile(2, programme="BWL", semester=3, gpa=Gpa.HIGH, internships={1: 1})
    c = profile(3, programme="VWL", semester=7, gpa=None, internships={})
    slots = [slot(20, 2), slot(30, 3, start=IN_3_DAYS)]
    assert ids(search(CONSULTING_CASE_DE, [b, c], slots)) == [2, 3]


def test_m11_filter_by_programme():  # FR-5
    # Several programmes: a profile fits if its programme is one of them
    b = profile(2, programme="BWL")
    c = profile(3, programme="VWL")
    d = profile(4, programme="Law")
    slots = [slot(20, 2), slot(30, 3), slot(40, 4)]
    crit = Criteria(
        track=Track.CONSULTING,
        format=Format.CASE,
        languages=frozenset({"de"}),
        programmes=frozenset({"VWL", "Law"}),
    )
    assert ids(search(crit, [b, c, d], slots)) == [3, 4]


def test_m12_filter_by_minimum_semester():  # FR-5 [decision: "from semester X on"]
    # Filter "semester 5" means semester 5 or higher
    b = profile(2, semester=3)
    c = profile(3, semester=5)
    d = profile(4, semester=7)
    slots = [slot(20, 2), slot(30, 3), slot(40, 4)]
    crit = Criteria(
        track=Track.CONSULTING, format=Format.CASE, languages=frozenset({"de"}), semester=5
    )
    assert ids(search(crit, [b, c, d], slots)) == [3, 4]


def test_m13_filter_by_gpa_this_or_better():  # FR-5, FR-3a [decision: "this or better"]
    # Order of the categories: 5.5+ (HIGH) > 5.0-5.49 (MID) > below 5.0 (LOW)
    b = profile(2, gpa=Gpa.HIGH)
    c = profile(3, gpa=Gpa.MID)
    d = profile(4, gpa=Gpa.LOW)
    e = profile(5, gpa=None)  # no GPA category given
    slots = [slot(20, 2), slot(30, 3), slot(40, 4), slot(50, 5)]
    crit = Criteria(
        track=Track.CONSULTING, format=Format.CASE, languages=frozenset({"de"}), gpa=Gpa.MID
    )
    # Filter MID: HIGH and MID are shown, LOW and "no GPA" are not
    assert ids(search(crit, [b, c, d, e], slots)) == [2, 3]


def test_m14_filter_by_internship_tier():  # FR-5, FR-3b
    b = profile(2, internships={1: 1})
    c = profile(3, internships={2: 2})
    d = profile(4, internships={1: 0})  # tier 1 stated, but zero internships
    slots = [slot(20, 2), slot(30, 3), slot(40, 4)]
    crit = Criteria(track=Track.CONSULTING, format=Format.CASE, languages=frozenset({"de"}), tier=1)
    # Criteria says ">= 1 internship in this tier"
    assert ids(search(crit, [b, c, d], slots)) == [2]


def test_m22_filter_by_firm_matches_spelling_variants():  # FR-5 (Session 2)
    # target_firms are compared with firms.firm_key: case, "&" and legal form are ignored
    b = profile(2, target_firms=("McKinsey & Company",))
    c = profile(3, target_firms=("BCG",))
    d = profile(4)  # no target firms
    slots = [slot(20, 2), slot(30, 3), slot(40, 4)]

    def by_firm(firm):
        return Criteria(
            track=Track.CONSULTING, format=Format.CASE, languages=frozenset({"de"}), firm=firm
        )

    assert ids(search(by_firm("mckinsey"), [b, c, d], slots)) == [2]
    assert ids(search(by_firm("MCKINSEY & CO."), [b, c, d], slots)) == [2]


# --- #56: track and languages of the slot (weekly 2.12.2026) --------------------------
def crit(track=Track.CONSULTING, languages=("de",)):
    """A Case search for one track and some languages."""
    return Criteria(track=track, format=Format.CASE, languages=frozenset(languages))


def test_m24_track_of_the_slot_decides():  # FR-5, #56
    # B prepares for Consulting and IB, but her slot is a Consulting slot
    b = profile(2, tracks=(Track.CONSULTING, Track.IB))
    slots = [slot(20, 2, track=Track.CONSULTING, languages=("de",))]
    assert ids(search(crit(Track.IB), [b], slots)) == []
    assert ids(search(crit(Track.CONSULTING), [b], slots)) == [2]


def test_m25_languages_of_the_slot_decide():  # FR-5, #56
    # B speaks German and English, but her slot is only in German
    b = profile(2, languages=("de", "en"))
    slots = [slot(20, 2, track=Track.CONSULTING, languages=("de",))]
    assert ids(search(crit(languages=("en",)), [b], slots)) == []
    assert ids(search(crit(languages=("en", "de")), [b], slots)) == [2]  # one shared is enough


def test_m26_only_fitting_slots_count_and_decide_the_order():  # FR-5, FR-6, #56
    # B: an IB slot tomorrow and a Consulting slot in 3 days; C: a Consulting slot in 2 days.
    # Searching Consulting: B appears with only her Consulting slot, and its start (not the
    # earlier IB slot) decides the order, so C comes first.
    b = profile(2, tracks=(Track.CONSULTING, Track.IB))
    c = profile(3)
    slots = [
        slot(20, 2, start=TOMORROW, track=Track.IB, languages=("de",)),
        slot(21, 2, start=IN_3_DAYS, track=Track.CONSULTING, languages=("de",)),
        slot(30, 3, start=IN_2_DAYS, track=Track.CONSULTING, languages=("de",)),
    ]
    result = search(crit(Track.CONSULTING), [b, c], slots)
    assert ids(result) == [3, 2]
    assert [s.slot_id for s in result[1].free_slots] == [21]


def test_m27_old_slot_behaves_as_before():  # FR-5, #56 (slot from before #49)
    # No track and no languages: every track and language of the profile fits
    b = profile(2, tracks=(Track.CONSULTING, Track.IB), languages=("de", "en"))
    old = Slot(
        slot_id=20,
        owner_id=2,
        start=TOMORROW,
        duration=timedelta(minutes=DURATIONS[Format.CASE][0]),
        format=Format.CASE,
        online=True,
        booked=False,
        track=None,
        languages=frozenset(),
    )
    assert ids(search(crit(Track.IB, ("en",)), [b], [old])) == [2]
    assert ids(search(crit(Track.CONSULTING, ("de",)), [b], [old])) == [2]
    assert ids(search(crit(Track.LAW, ("de",)), [b], [old])) == []  # not in the profile
    assert ids(search(crit(Track.IB, ("fr",)), [b], [old])) == []  # not in the profile


def test_m28_track_set_languages_empty_uses_profile_languages():  # FR-5, #56 [per field]
    b = profile(2, tracks=(Track.CONSULTING, Track.IB), languages=("de", "en"))
    slots = [slot(20, 2, track=Track.CONSULTING, languages=())]
    assert ids(search(crit(Track.CONSULTING, ("en",)), [b], slots)) == [2]  # profile has en
    assert ids(search(crit(Track.CONSULTING, ("fr",)), [b], slots)) == []  # profile has no fr
    assert ids(search(crit(Track.IB, ("de",)), [b], slots)) == []  # slot is Consulting


def test_m29_track_none_languages_set_uses_profile_tracks():  # FR-5, #56 [per field]
    b = profile(2, tracks=(Track.CONSULTING, Track.IB), languages=("de", "en"))
    slots = [slot(20, 2, languages=("de",))]  # track=None
    assert ids(search(crit(Track.IB, ("de",)), [b], slots)) == [2]  # IB is in the profile
    assert ids(search(crit(Track.LAW, ("de",)), [b], slots)) == []  # Law is not
    assert ids(search(crit(Track.IB, ("en",)), [b], slots)) == []  # slot is only German


def test_m30_slot_track_decides_even_if_no_longer_in_profile():  # FR-5, #56 [review CS 1]
    # The slot decides, not the profile: e.g. IB was removed from the profile after publishing
    b = profile(2, tracks=(Track.CONSULTING,))
    slots = [slot(20, 2, track=Track.IB, languages=("de",))]
    assert ids(search(crit(Track.IB), [b], slots)) == [2]


def test_m31_slot_languages_decide_even_if_not_in_profile():  # FR-5, #56 [review CS 1]
    b = profile(2, languages=("de",))
    slots = [slot(20, 2, track=Track.CONSULTING, languages=("en",))]
    assert ids(search(crit(languages=("en",)), [b], slots)) == [2]
