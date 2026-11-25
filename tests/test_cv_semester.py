"""FR-20: the current semester from the start of the programme, counted in HSG semesters.

Unit tests of semester_from_start and clean (no route): the model only reads the start month,
the code counts (own test with a real key; review of PR #15 by CS 1).
"""

from datetime import date

import pytest

from app.services.cv import CvSuggestions, clean, semester_from_start


@pytest.mark.parametrize(
    ("start", "today", "expected"),
    [
        ("2026-09", date(2026, 11, 25), 1),  # first autumn semester
        ("2026-09", date(2027, 1, 20), 1),  # January: exams of the same autumn semester
        ("2026-09", date(2027, 2, 22), 2),  # February: spring semester, end of Assessment year
        ("2026-09", date(2027, 7, 15), 2),
        ("2026-09", date(2027, 8, 20), 3),  # August counts as the coming autumn semester
        ("2025-09", date(2026, 11, 25), 3),
        ("2024-09", date(2026, 11, 25), 5),
        ("2026-02", date(2026, 11, 25), 2),  # a Master that started in spring
        ("2027-09", date(2026, 11, 25), None),  # starts in the future
        ("2027-01", date(2026, 11, 25), None),  # future, though January is still autumn 2026
        ("2026-12", date(2026, 11, 25), None),  # next month
        ("2026-11", date(2026, 11, 25), 1),  # this month
        ("2025-9", date(2026, 11, 25), 3),  # month without leading zero (review of PR #15)
        ("2025-09-01", date(2026, 11, 25), 3),  # a full date
        ("2025-09-1", date(2026, 11, 25), 3),
        ("2025/09", date(2026, 11, 25), 3),
        (" 2025-09 ", date(2026, 11, 25), 3),  # spaces around (review of PR #15)
        ("2026-01", date(2026, 11, 25), 2),  # a start in January is the spring semester
        ("2026-01", date(2026, 3, 10), 1),  # ... so in March it is the first semester
        ("2000-09", date(2026, 11, 25), None),  # more than 20 semesters
        ("2025-13", date(2026, 11, 25), None),
        ("autumn 2025", date(2026, 11, 25), None),
        (None, date(2026, 11, 25), None),
    ],
)
def test_the_semester_is_counted_in_hsg_semesters(start, today, expected):
    assert semester_from_start(start, today) == expected


MBF = "Master in Banking and Finance (MBF)"


def test_the_start_wins_over_the_number_the_model_guessed():
    raw = CvSuggestions(programme=MBF, programme_start="2025-09", semester=4)
    assert clean(raw, today=date(2026, 11, 25)).semester == 3


def test_without_a_start_the_semester_stated_in_the_cv_is_kept():
    raw = CvSuggestions(programme=MBF, semester=4)
    assert clean(raw, today=date(2026, 11, 25)).semester == 4


def test_the_semester_is_kept_when_the_programme_is_not_recognised():
    """Review of PR #15 by CS 1: then only the programme is filled in by hand, not both."""
    raw = CvSuggestions(programme="MSc Banking & Finance", programme_start="2025-09")
    cleaned = clean(raw, today=date(2026, 11, 25))
    assert cleaned.programme is None
    assert cleaned.semester == 3


def test_a_start_in_january_counts_like_february():
    """Review of PR #15 by CS 1: no programme starts during the autumn exams."""
    for today in (date(2026, 3, 10), date(2026, 11, 25), date(2027, 1, 15)):
        assert semester_from_start("2026-01", today) == semester_from_start("2026-02", today)
