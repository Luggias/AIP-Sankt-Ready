"""HSG programme list (CS 1)."""

import pytest

from domain.programmes import LABELS, PROGRAMMES, search


@pytest.mark.parametrize(
    ("query", "label"),
    [
        ("MBF", "Master in Banking and Finance (MBF)"),
        ("banking", "Master in Banking and Finance (MBF)"),
        ("bbwl", "Bachelor in Business Administration (BWL)"),
        ("miqef", "Master in Quantitative Economics and Finance (MiQE/F)"),
    ],
)
def test_programmes_are_found_by_abbreviation_name_or_alias(query: str, label: str):
    assert label in [p.label for p in search(query)]


def test_labels_are_unique():
    assert len(LABELS) == len(PROGRAMMES)
