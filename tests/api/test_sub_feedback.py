"""FR-13 (issue #36): the feedback sheet. Per criterion of the session's format and the partner's
target track a score 1-5 and/or a comment, each optional, only for the rated student (FR-16).
The criteria and the check are BWL 3's (domain/ratings_blacklist.py); the app adds the partner's
tracks, serves the sheet to the page and stores it."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models as m
from domain import ratings_blacklist as rb
from domain.types import Format
from tests.api.conftest import Outbox, sign_up
from tests.api.test_ratings import BEN, GOOD, overview_entry, rate, session
from tests.api.test_ratings import pair as pair  # noqa: F401  (fixture)

POINTS = {
    "structuring": {"score": 4, "comment": "Clear tree,\nbut slow to start."},
    "math": {"score": 2},
    "presence": {"comment": "Calm and friendly."},
}


def as_format(db: Session, booking: int, fmt: Format) -> None:
    """Turns the session into another format (the slot's duration does not matter here)."""
    slot = db.get(m.Slot, db.get(m.Booking, booking).slot_id)
    slot.format = fmt
    db.commit()


def case(db: Session, anna: TestClient, ben: TestClient) -> int:
    """A case study that started 2 hours ago (the shared fixture publishes technical slots)."""
    booking = session(db, anna, ben, timedelta(hours=2))
    as_format(db, booking, Format.CASE)
    return booking


def test_fr13_the_sheet_per_criterion_reaches_the_partner(pair, db: Session):
    """Anna (consulting, the fixture's profile) rates Ben; Ben sees scores and comments with the
    rating, once he has rated as well (FR-16)."""
    anna, ben, *_ = pair
    booking = case(db, anna, ben)
    body = GOOD | {"track": "consulting", "sub_feedback": POINTS}
    assert rate(anna, booking, **body).status_code == 201
    assert rate(ben, booking, **GOOD).status_code == 201
    (received,) = ben.get("/api/ratings/received").json()["ratings"]
    assert received["track"] == "consulting"
    assert received["sub_feedback"] == {
        "structuring": {"score": 4, "comment": "Clear tree,\nbut slow to start."},
        "math": {"score": 2, "comment": None},
        "presence": {"score": None, "comment": "Calm and friendly."},
    }


def test_fr13_comments_are_stripped_and_blank_ones_dropped(pair, db: Session):
    anna, ben, anna_id, _ = pair
    booking = case(db, anna, ben)
    points = {"math": {"score": 3, "comment": "   "}, "synthesis": {"comment": "  Good.  "}}
    assert rate(anna, booking, **GOOD | {"track": "consulting", "sub_feedback": points}).is_success
    stored = select(m.Rating.sub_feedback).where(
        m.Rating.booking_id == booking, m.Rating.rater_id == anna_id
    )
    assert db.scalar(stored) == {"math": {"score": 3}, "synthesis": {"comment": "Good."}}


def test_53_a_rating_needs_a_score_in_the_sheet(pair, db: Session):
    """#53, issue #58: the performance is the mean of the sheet, so without a no-show at least
    one criterion has a score. Each one is still optional; only comments are not enough."""
    anna, ben, anna_id, _ = pair
    booking = case(db, anna, ben)
    without = {k: v for k, v in GOOD.items() if k != "sub_feedback"}
    only_comments = GOOD | {"sub_feedback": {"math": {"comment": "Fast."}}}
    for body in (without, only_comments):
        response = rate(anna, booking, **body)
        assert response.status_code == 422
        assert response.json()["detail"] == rb.SUB_SCORE_REQUIRED  # the only message
    assert db.scalar(select(m.Rating)) is None


def test_53_the_performance_is_the_mean_of_the_sheet(pair, db: Session):
    """#53: 4, 2 and a comment alone give 3.0; 4, 4 and 3 give 3.7 (one decimal, half up). The
    request has no performance field any more."""
    anna, ben, anna_id, _ = pair
    booking = case(db, anna, ben)
    assert rate(anna, booking, **GOOD | {"performance": 5}).status_code == 422  # not a field
    assert rate(anna, booking, **GOOD | {"sub_feedback": POINTS}).status_code == 201
    sheet = {"structuring": {"score": 4}, "math": {"score": 4}, "presence": {"score": 3}}
    assert rate(ben, booking, **GOOD | {"sub_feedback": sheet}).status_code == 201
    (to_ben,) = ben.get("/api/ratings/received").json()["ratings"]
    (to_anna,) = anna.get("/api/ratings/received").json()["ratings"]
    assert (to_ben["performance"], to_anna["performance"]) == (3.0, 3.7)
    assert db.scalar(select(m.Rating.performance).where(m.Rating.rater_id == anna_id)) == 3.0


def test_fr13_a_lone_track_is_not_checked_either(pair, db: Session):
    """A track without criteria is dropped before the checks: a track the partner no longer has,
    or one sent with a no-show, does not refuse the whole rating (independent review of #39)."""
    anna, ben, *_ = pair
    booking = case(db, anna, ben)
    lone = {k: v for k, v in GOOD.items() if k != "sub_feedback"} | {"track": "law"}
    # #53: a sheet is needed now; the lone track itself is still not checked (one message)
    assert rate(anna, booking, **lone).json()["detail"] == rb.SUB_SCORE_REQUIRED
    assert rate(ben, booking, no_show=True, track="consulting").status_code == 201


def test_fr13_the_track_must_be_one_of_the_partners(pair, db: Session):
    anna, ben, *_ = pair
    booking = case(db, anna, ben)
    body = GOOD | {"track": "law", "sub_feedback": {"issue_spotting": {"score": 3}}}
    response = rate(anna, booking, **body)
    assert response.status_code == 422
    assert "tracks your partner prepares for" in response.json()["detail"]


def test_fr13_the_module_checks_criteria_scores_and_comments(pair, db: Session):
    """BWL 3's messages reach the student as they are."""
    anna, ben, *_ = pair
    booking = case(db, anna, ben)

    def detail(points: dict, track: str | None = "consulting") -> str:
        body = GOOD | {"sub_feedback": points, "track": track}
        response = rate(anna, booking, **body)
        assert response.status_code == 422, response.text
        return response.json()["detail"]

    assert "does not belong to the chosen track" in detail({"mental_math": {"score": 3}})
    assert "score from 1 to 5" in detail({"math": {"score": 6}})
    assert "Give a score or a comment" in detail({"math": {}})
    assert "Give a score or a comment" in detail({"math": {"comment": "​"}})
    assert "control characters" in detail({"math": {"comment": "a‮b"}})
    assert "Choose the track" in detail({"math": {"score": 3}}, track=None)


def test_fr13_the_schema_refuses_what_is_not_a_sheet(pair, db: Session):
    """Before the rules: no strings for scores, no other fields, at most 500 characters after
    stripping, at most as many criteria as the longest list (8)."""
    anna, ben, *_ = pair
    booking = case(db, anna, ben)
    for points in (
        {"math": "ok"},  # the first draft's levels
        {"math": {"score": "5"}},
        {"math": {"score": True}},
        {"math": {"score": 3, "level": "ok"}},
        {"math": {"comment": "x" * 501}},
        {f"p{i}": {"score": 3} for i in range(9)},
    ):
        body = GOOD | {"track": "consulting", "sub_feedback": points}
        assert rate(anna, booking, **body).status_code == 422, points
    points = {"math": {"score": 3, "comment": f" {'x' * 500} "}}
    assert rate(anna, booking, **GOOD | {"sub_feedback": points}).status_code == 201


def test_fr13_a_no_show_has_no_sheet(pair, db: Session):
    anna, ben, *_ = pair
    booking = case(db, anna, ben)
    body = {"no_show": True, "track": "consulting", "sub_feedback": {"math": {"score": 3}}}
    response = rate(anna, booking, **body)
    assert response.status_code == 422
    assert "no-show rating has no feedback per track" in response.json()["detail"]


def test_fr13_the_format_of_the_session_decides_the_criteria(pair, db: Session):
    """A technical session has other criteria than a case: a case criterion is refused there."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))  # technical
    structuring = GOOD | {"track": "consulting", "sub_feedback": {"structuring": {"score": 3}}}
    assert "does not belong" in rate(anna, booking, **structuring).json()["detail"]
    technical = GOOD | {"track": "consulting", "sub_feedback": {"market_sizing": {"score": 3}}}
    assert rate(anna, booking, **technical).status_code == 201


def test_fr13_personal_fit_needs_no_track_and_stores_none(pair, db: Session):
    """Fit has the same criteria for every track: no track is asked, one sent is not stored
    (and so not checked against the partner's tracks)."""
    anna, ben, anna_id, _ = pair
    booking = case(db, anna, ben)
    as_format(db, booking, Format.FIT)
    body = GOOD | {"track": "law", "sub_feedback": {"motivation": {"score": 5}}}
    assert rate(anna, booking, **body).status_code == 201
    stored = select(m.Rating.track, m.Rating.sub_feedback).where(
        m.Rating.booking_id == booking, m.Rating.rater_id == anna_id
    )
    assert tuple(db.execute(stored).one()) == (None, {"motivation": {"score": 5}})


def test_fr13_a_partner_with_several_tracks(client: TestClient, outbox: Outbox, db: Session):
    """Ben prepares for consulting and investment banking: either track may be chosen."""
    sign_up(client, outbox)
    ben = TestClient(client.app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel", tracks=["consulting", "investment_banking"])
    booking = case(db, client, ben)
    body = GOOD | {"track": "investment_banking", "sub_feedback": {"model_setup": {"score": 4}}}
    assert rate(client, booking, **body).status_code == 201


def test_fr13_the_page_gets_the_sheet_from_the_module(pair):
    """GET /api/ratings/criteria serves BWL 3's lists, so the page has no copy that could drift
    (it had one in the first draft, review of #39 by CS 1)."""
    anna, *_ = pair
    sheet = anna.get("/api/ratings/criteria").json()
    assert sheet["scale"] == {str(k): v for k, v in rb.SUB_SCALE.items()}
    assert sheet["comment_max"] == rb.SUB_COMMENT_MAX
    assert sheet["general"] == list(rb.SUB_GENERAL)
    assert sheet["sheets"] == {
        f.value: {t.value: list(keys) for t, keys in tracks.items()}
        for f, tracks in rb.SUB_FEEDBACK.items()
    }
    assert sheet["criteria"]["structuring"] == vars(rb.SUB_CRITERIA["structuring"])
    every_key = {k for tracks in rb.SUB_FEEDBACK.values() for keys in tracks.values() for k in keys}
    assert every_key <= set(sheet["criteria"])  # every criterion has its label and anchors


def test_fr13_the_sheet_needs_a_login(client: TestClient):
    assert client.get("/api/ratings/criteria").status_code == 401


def test_fr16_the_sheet_stays_hidden_until_revealed_also_in_the_overview(pair, db: Session):
    """FR-16/FR-17: Ben sees Anna's sheet neither in /ratings/received nor in the overview before
    he has rated as well; afterwards both show the track and the sheet."""
    anna, ben, *_ = pair
    booking = case(db, anna, ben)
    body = GOOD | {"track": "consulting", "sub_feedback": POINTS}
    assert rate(anna, booking, **body).status_code == 201
    assert ben.get("/api/ratings/received").json()["ratings"] == []
    assert "slow to start" not in ben.get("/api/overview").text
    assert overview_entry(ben, booking)["received"] is None

    assert rate(ben, booking, **GOOD).status_code == 201
    received = overview_entry(ben, booking)["received"]
    assert received["track"] == "consulting"
    assert received["sub_feedback"]["structuring"]["comment"] == "Clear tree,\nbut slow to start."
    assert "slow to start" not in anna.get("/api/overview").text  # Anna's own sheet stays hers


def test_fr13_old_or_odd_stored_entries_do_not_break_the_pages(pair, db: Session):
    """Rows of the first draft ({"math": "ok"}, only ever in local databases) and stored entries
    with other keys: /ratings/received and the overview still answer, with what can be read
    (independent reviews of #39)."""
    anna, ben, anna_id, _ = pair
    booking = case(db, anna, ben)
    assert rate(anna, booking, **GOOD | {"track": "consulting", "sub_feedback": POINTS}).is_success
    assert rate(ben, booking, **GOOD).status_code == 201
    row = db.scalar(
        select(m.Rating).where(m.Rating.booking_id == booking, m.Rating.rater_id == anna_id)
    )
    row.sub_feedback = {"math": "ok", "synthesis": {"score": 4, "level": "x"}}
    db.commit()
    (received,) = ben.get("/api/ratings/received").json()["ratings"]
    assert received["sub_feedback"] == {"synthesis": {"score": 4, "comment": None}}
    assert overview_entry(ben, booking)["received"]["sub_feedback"] == received["sub_feedback"]


def test_fr13_windows_line_breaks_are_stored_as_one(pair, db: Session):
    """BWL 3's note (#42): CRLF becomes LF before the check and is stored like that, so 500
    characters with CRLF still fit; a lone CR stays refused."""
    anna, ben, anna_id, _ = pair
    booking = case(db, anna, ben)
    lone_cr = GOOD | {"track": "consulting", "sub_feedback": {"math": {"comment": "a\rb"}}}
    assert "control characters" in rate(anna, booking, **lone_cr).json()["detail"]
    text = "x" * 249 + "\r\n" + "y" * 250  # 501 characters, 500 with one line break
    body = GOOD | {"track": "consulting", "sub_feedback": {"math": {"score": 3, "comment": text}}}
    assert rate(anna, booking, **body).status_code == 201
    stored = select(m.Rating.sub_feedback).where(
        m.Rating.booking_id == booking, m.Rating.rater_id == anna_id
    )
    assert db.scalar(stored) == {"math": {"score": 3, "comment": "x" * 249 + "\n" + "y" * 250}}


def test_fr13_what_is_stored_is_what_was_checked(pair, db: Session):
    """Independent security review of #39: with a replace in the schema and another in the
    module, "a\r\r\nb" was checked as "a\nb" but stored as "a\r\nb". No CR is stored."""
    anna, ben, anna_id, _ = pair
    booking = case(db, anna, ben)
    body = GOOD | {"sub_feedback": {"math": {"score": 3, "comment": "a\r\r\nb"}}}
    assert rate(anna, booking, **body).status_code == 201
    stored = select(m.Rating.sub_feedback).where(
        m.Rating.booking_id == booking, m.Rating.rater_id == anna_id
    )
    assert db.scalar(stored) == {"math": {"score": 3, "comment": "a\nb"}}


def test_53_a_partner_without_tracks_can_still_be_rated(pair, db: Session):
    """Code review of #53: the sheet is required now, so the check of the partner's tracks must
    not refuse every rating when there are none (a deleted account, #52, has no profile)."""
    anna, ben, _, ben_id = pair
    booking = case(db, anna, ben)
    db.get(m.Profile, ben_id).tracks = []
    db.commit()
    body = GOOD | {"track": "law", "sub_feedback": {"issue_spotting": {"score": 3}}}
    assert rate(anna, booking, **body).status_code == 201
