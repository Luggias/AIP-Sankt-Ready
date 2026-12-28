"""Programmes suggested in the profile (CS 1); any other can be typed (#120)."""

import pytest

from domain.programmes import (
    HSG_LABELS,
    LABELS,
    PROGRAMMES,
    Level,
    level_of,
    search,
    search_hsg,
)
from domain.universities import UNIVERSITIES


@pytest.mark.parametrize(
    ("query", "label"),
    [
        ("MBF", "Master in Banking and Finance (MBF)"),
        ("banking", "Master in Banking and Finance (MBF)"),
        ("bbwl", "Bachelor in Business Administration (BWL)"),
        ("miqef", "Master in Quantitative Economics and Finance (MiQE/F)"),
        ("mtec", "Master in Management, Technology and Economics (MTEC)"),
        ("rechtswissenschaft", "Master in Law"),
    ],
)
def test_programmes_are_found_by_abbreviation_name_or_alias(query: str, label: str):
    assert label in [p.label for p in search(query)]


def test_labels_are_unique():
    assert len(LABELS) == len(PROGRAMMES)


def test_every_programme_belongs_to_a_university_of_the_list():
    keys = {u.key for u in UNIVERSITIES}
    assert all(p.universities and set(p.universities) <= keys for p in PROGRAMMES)


def test_the_level_follows_from_the_programme():
    for p in PROGRAMMES:
        assert p.level == (Level.MASTER if "Master" in p.label else Level.BACHELOR), p.label
    assert level_of("Assessment Year") == Level.BACHELOR
    assert level_of("Something else") is None


def test_the_cv_step_still_reads_hsg_programmes_only():
    """Until the CV step knows other universities, their programmes must not make a match of
    an HSG programme ambiguous, nor be suggested to HSG students."""
    assert len(HSG_LABELS) == 23
    assert "Master in Data Science" not in HSG_LABELS
    assert [p.label for p in search_hsg("Master in Computer Science")] == [
        "Master in Computer Science (MCS)"
    ]
