"""#53 (CS 2): the ratings page. Per criterion of the feedback sheet the mean and the number of
scores, and what to work on by fixed rules (no LLM): the two weakest criteria with at least two
scores, each with its newest comments. Over all revealed ratings received (decision Lukas)."""

from datetime import timedelta

from sqlalchemy.orm import Session

from app.services import practice_tips, rules
from domain import ratings_blacklist as rb
from domain.types import Format, Track
from tests.api.test_ratings import GOOD, rate, session
from tests.api.test_ratings import pair as pair  # noqa: F401  (fixture)


def test_53_the_means_per_criterion_best_first():
    sheets = [
        {"mental_math": {"score": 2, "comment": "Slow."}, "presence": {"score": 5}},
        {"mental_math": {"score": 3}, "presence": {"score": 4}, "communication": {"score": 4}},
    ]
    stats, _ = rules.sheet_summary(sheets)
    assert stats == [("presence", 4.5, 2), ("communication", 4.0, 1), ("mental_math", 2.5, 2)]


def test_53_the_two_weakest_need_two_scores_and_bring_their_newest_comments():
    """communication has the lowest mean but one score only: it is not a recommendation yet.
    Comments come newest session first (the order of ``sheets``), at most FOCUS_COMMENTS."""
    sheets = [
        {"mental_math": {"score": 2, "comment": "4th"}, "communication": {"score": 1}},
        {"mental_math": {"score": 3, "comment": "3rd"}, "presence": {"score": 3}},
        {"mental_math": {"score": 2, "comment": "2nd"}, "presence": {"score": 4, "comment": "ok"}},
        {"mental_math": {"comment": "1st"}, "synthesis": {"score": 5}, "presence": {"score": 4}},
    ]
    _, focus = rules.sheet_summary(sheets)
    assert focus == [
        ("mental_math", 7 / 3, 3, ["4th", "3rd", "2nd"]),
        ("presence", 11 / 3, 3, ["ok"]),
    ]


def test_53_a_mean_of_4_or_more_is_no_recommendation():
    """Decision Lukas (8.12.2026): someone rated 4 and 5 everywhere gets nothing to work on; a 3
    meets the level for an offer, a 4 is above it. Exactly 4.0 is already good."""
    good = {"math": {"score": 5}, "presence": {"score": 4}, "synthesis": {"score": 4}}
    _, focus = rules.sheet_summary([good, good])
    assert focus == []
    sheets = [
        {"math": {"score": 4}, "presence": {"score": 4}},
        {"math": {"score": 3}, "presence": {"score": 4}},
    ]
    _, focus = rules.sheet_summary(sheets)
    assert [(key, mean) for key, mean, *_ in focus] == [("math", 3.5)]


def test_53_a_tie_goes_to_more_scores_then_to_the_key():
    two = {"math": {"score": 3}, "judgement": {"score": 3}}
    sheets = [two, two, *[{"synthesis": {"score": 3}}] * 3]
    _, focus = rules.sheet_summary(sheets)
    assert [key for key, *_ in focus] == ["synthesis", "judgement"]


def test_53_a_criterion_gone_from_the_module_is_left_out():
    """Code review of #53: the page could not name it, so the server does not count it."""
    stats, focus = rules.sheet_summary([{"renamed": {"score": 1}}, {"renamed": {"score": 1}}])
    assert (stats, focus) == ([], [])


def test_53_too_little_data_gives_no_recommendation_and_odd_entries_are_skipped():
    """Comments alone count no score; a stored score outside 1-5 or of another type (old or odd
    rows, see test_fr13_old_or_odd_stored_entries_do_not_break_the_pages) is left out."""
    sheets = [
        {"math": {"score": 3}},
        {"math": {"comment": "Only a comment."}, "judgement": {"score": True}},
        {"judgement": {"score": 9}, "synthesis": {"score": "4"}},
    ]
    stats, focus = rules.sheet_summary(sheets)
    assert stats == [("math", 3.0, 1)]
    assert focus == []
    assert rules.sheet_summary([]) == ([], [])


def test_53_the_page_gets_criteria_and_focus_of_revealed_ratings_only(pair, db: Session):
    """Ben rates Anna twice (technical sessions). The first is revealed once Anna rated too; the
    second stays hidden, and so do its scores in the means."""
    anna, ben, *_ = pair
    first, second = (session(db, anna, ben, timedelta(hours=2)) for _ in range(2))
    sheet = {"mental_math": {"score": 2, "comment": "Practise squares."}, "presence": {"score": 4}}
    assert rate(ben, first, **GOOD | {"sub_feedback": sheet}).status_code == 201
    assert rate(anna, first, **GOOD).status_code == 201
    assert rate(ben, second, **GOOD | {"sub_feedback": {"mental_math": {"score": 1}}}).is_success

    got = anna.get("/api/ratings/received").json()
    assert got["criteria"] == [
        {"key": "presence", "mean": 4.0, "count": 1},
        {"key": "mental_math", "mean": 2.0, "count": 1},
    ]
    assert got["focus"] == []  # one score each: not enough yet
    assert got["focus_possible"] is False  # review of #75: «Not enough data yet»

    assert rate(anna, second, **GOOD).status_code == 201  # Anna answers: revealed
    got = anna.get("/api/ratings/received").json()
    assert got["focus_possible"] is True
    assert got["focus"][0] == {
        "key": "mental_math",
        "mean": 1.5,
        "count": 2,
        "comments": ["Practise squares."],
        "tip": practice_tips.TIPS["mental_math"],
        "sessions": [{"format": "technical", "track": "consulting"}],
    }


def test_53_nobody_else_gets_the_means(pair, db: Session):
    """FR-16: the means come from private sheets; Ben's own list shows Ben's, never Anna's."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    sheet = {"mental_math": {"score": 1, "comment": "Anna only"}}
    assert rate(ben, booking, **GOOD | {"sub_feedback": sheet}).status_code == 201
    assert rate(anna, booking, **GOOD).status_code == 201
    bens = ben.get("/api/ratings/received").json()
    assert bens["criteria"] == [{"key": "presence", "mean": 2.0, "count": 1}]
    assert "Anna only" not in ben.get("/api/ratings/received").text


def test_53_every_criterion_of_the_sheet_has_a_practice_tip():
    """A criterion BWL 3 adds later must not show up without a tip, nor a tip stay for one gone."""
    assert set(practice_tips.TIPS) == set(rb.SUB_CRITERIA)
    assert all(text.strip() and len(text) <= 300 for text in practice_tips.TIPS.values())


def test_53_the_sessions_that_train_a_criterion():
    """Review of #70 by CS 1: format and track, since a rating takes the session's track (#49);
    Mental math is only in the technical sheet of consulting."""
    assert practice_tips.sessions_for("mental_math") == [(Format.TECHNICAL, Track.CONSULTING)]
    assert practice_tips.sessions_for("model_setup") == [(Format.CASE, Track.IB)]
    fit = practice_tips.sessions_for("motivation")  # the same criteria for every track
    assert {f for f, _ in fit} == {Format.FIT} and {t for _, t in fit} == set(Track)
    assert len(practice_tips.sessions_for("presence")) == len(Format) * len(Track)
    assert practice_tips.sessions_for("unknown") == []
