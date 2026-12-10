"""HSG semesters as numbers, so the semester of a profile counts on by itself.

Proposal of CS 2 on PR #18 (25.11.2026), agreed by CS 1 (29.11.2026): a profile keeps the
semester as the student entered it and the HSG semester it was right in (``term``); today's
semester is that number plus the HSG semesters since. Each February and each August it goes up
by one. Who changes programme (e.g. Bachelor to Master) sets programme and semester again.
"""

from datetime import date

# The semesters a profile accepts; app/schemas.py takes them from here, frontend/src/lib/profile.ts
# checks the same.
FIRST, LAST = 1, 20


def term(year: int, month: int) -> int:
    """A number for the HSG semester a month belongs to, +1 per semester. HSG semesters
    (unisg.ch, semester dates): the autumn semester has lectures from mid-September and exams
    until February, the spring semester lectures from late February and exams until July. So
    February to July is spring, August to January autumn (August: the coming autumn semester;
    January: still the autumn semester of the year before)."""
    if month == 1:
        return 2 * (year - 1) + 1  # autumn of the year before
    return 2 * year + (1 if month >= 8 else 0)


def term_of(day: date) -> int:
    """The HSG semester of a day (in St. Gallen: the caller passes the date there)."""
    return term(day.year, day.month)


def current(semester: int, since: int, today: date) -> int:
    """The semester today of someone who was in ``semester`` in the HSG semester ``since``: one
    more for each HSG semester since then, and never outside 1 to 20."""
    return max(FIRST, min(LAST, semester + term_of(today) - since))
