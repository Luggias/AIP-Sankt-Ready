"""#18: the semester of a profile counts on by itself, one more each February and August.

Unit tests of domain/semester.py (proposal of CS 2 on #18, agreed by CS 1 on 29.11.2026).
"""

from datetime import date

import pytest

from domain import semester as hsg

AUTUMN_2026 = hsg.term(2026, 9)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 8, 1), AUTUMN_2026),  # August: the coming autumn semester
        (date(2026, 12, 10), AUTUMN_2026),
        (date(2027, 1, 31), AUTUMN_2026),  # January: still the exams of the autumn semester
        (date(2027, 2, 1), AUTUMN_2026 + 1),  # February: spring semester
        (date(2027, 7, 31), AUTUMN_2026 + 1),
        (date(2027, 8, 1), AUTUMN_2026 + 2),
    ],
)
def test_18_the_hsg_semester_changes_on_1_february_and_1_august(day: date, expected: int):
    assert hsg.term_of(day) == expected


def test_18_the_semester_goes_up_from_31_january_to_1_february():
    assert hsg.current(3, AUTUMN_2026, date(2027, 1, 31)) == 3
    assert hsg.current(3, AUTUMN_2026, date(2027, 2, 1)) == 4


def test_18_the_semester_goes_up_from_31_july_to_1_august():
    spring = hsg.term(2027, 3)
    assert hsg.current(4, spring, date(2027, 7, 31)) == 4
    assert hsg.current(4, spring, date(2027, 8, 1)) == 5


def test_18_the_semester_counts_every_hsg_semester_since_it_was_entered():
    assert hsg.current(1, AUTUMN_2026, date(2026, 12, 10)) == 1  # the same semester
    assert hsg.current(1, AUTUMN_2026, date(2029, 3, 1)) == 6  # five semesters later


def test_18_the_semester_stays_within_1_to_20():
    assert hsg.current(19, AUTUMN_2026, date(2028, 9, 1)) == 20  # would be 23
    assert hsg.current(20, AUTUMN_2026, date(2026, 12, 10)) == 20
    assert hsg.current(1, AUTUMN_2026, date(2026, 3, 1)) == 1  # a day before it was entered
