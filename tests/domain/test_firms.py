"""Normalisation of target firms (CS 1)."""

import pytest

from domain.firms import (
    KNOWN_FIRMS,
    TIER_1,
    TIER_2,
    count_tiers,
    firm_key,
    normalize_firm,
    normalize_firms,
    tier_of,
)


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


@pytest.mark.parametrize(
    ("firm", "tier"),
    [("McK", 1), ("goldman", 1), ("Lenz und Staehelin", 1), ("Deloitte", 2), ("Migros", 3)],
)
def test_fr3b_tier_of_a_firm(firm: str, tier: int):
    assert tier_of(firm) == tier


def test_fr3b_count_tiers_counts_each_firm_once():
    assert count_tiers(["BCG", "bcg", "KPMG", "Start-up XY"]) == {1: 1, 2: 1, 3: 1}


def test_every_tiered_firm_is_a_known_firm():
    assert set(KNOWN_FIRMS) >= TIER_1 | TIER_2
    assert not TIER_1 & TIER_2
