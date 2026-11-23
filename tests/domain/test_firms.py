"""Normalisation of target firms (CS 1)."""

import pytest

from domain.firms import KNOWN_FIRMS, firm_key, normalize_firm, normalize_firms


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("mckinsey", "McKinsey"),
        ("  McKinsey &  Company ", "McKinsey"),
        ("McK", "McKinsey"),
        ("Boston Consulting Group", "BCG"),
        ("jp morgan", "J.P. Morgan"),
        ("Julius Baer", "Julius Bär"),
        ("baer & karrer ag", "Bär & Karrer"),
    ],
)
def test_known_firms_get_the_canonical_spelling(typed: str, stored: str):
    assert normalize_firm(typed) == stored


def test_unknown_firm_keeps_its_spelling_with_tidy_whitespace():
    assert normalize_firm("  Start-up   XY AG ") == "Start-up XY AG"


def test_key_ignores_case_accents_punctuation_and_legal_form():
    assert firm_key("Start-up XY AG") == firm_key("start up xy") == "startupxy"
    assert firm_key("Bär") == firm_key("bar")


def test_legal_form_alone_is_not_stripped_to_nothing():
    assert firm_key("AG") == "ag"


def test_list_drops_duplicates_and_empty_entries_keeping_order():
    assert normalize_firms(["BCG", "  ", "McK", "boston consulting group", "mckinsey"]) == [
        "BCG",
        "McKinsey",
    ]


def test_aliases_do_not_collide_between_firms():
    seen: dict[str, str] = {}
    for canonical, aliases in KNOWN_FIRMS.items():
        for alias in (canonical, *aliases):
            key = firm_key(alias)
            assert seen.setdefault(key, canonical) == canonical, f"{alias} clashes with {seen[key]}"
