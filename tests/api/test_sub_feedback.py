"""FR-13 (issue #36): feedback per point of the partner's target track, three levels, each
optional, only for the rated student (FR-16). The rule is a stand-in in rules.py until BWL 3's
module has it."""

import re
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models as m
from app.services import rules
from domain.types import Track
from tests.api.conftest import Outbox, sign_up
from tests.api.test_ratings import BEN, GOOD, overview_entry, rate, session
from tests.api.test_ratings import pair as pair  # noqa: F401  (fixture)

POINTS = {"structure": "strong", "math": "work_on", "synthesis": "ok"}


def test_fr13_feedback_per_point_of_the_partners_track(pair, db: Session):
    """Anna (consulting, the fixture's profile) rates Ben; Ben sees the points with the rating,
    once he has rated as well (FR-16)."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    body = GOOD | {"track": "consulting", "sub_feedback": POINTS}
    assert rate(anna, booking, **body).status_code == 201
    assert rate(ben, booking, **GOOD).status_code == 201
    (received,) = ben.get("/api/ratings/received").json()["ratings"]
    assert received["track"] == "consulting"
    assert received["sub_feedback"] == POINTS


def test_fr13_every_point_is_optional_and_a_track_alone_is_not_stored(pair, db: Session):
    """Without a point the track is dropped, as on the rating page: nothing would show it
    (review of #39 by CS 1)."""
    anna, ben, anna_id, _ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(anna, booking, **GOOD | {"track": "consulting"}).status_code == 201
    assert rate(ben, booking, **GOOD).status_code == 201  # and without any track
    (received,) = ben.get("/api/ratings/received").json()["ratings"]
    assert (received["track"], received["sub_feedback"]) == (None, {})
    stored = select(m.Rating.track).where(
        m.Rating.booking_id == booking, m.Rating.rater_id == anna_id
    )
    assert db.scalar(stored) is None


def test_fr13_a_lone_track_is_not_checked_either(pair, db: Session):
    """A track without points is dropped before the checks: a track the partner no longer has, or
    one sent with a no-show, does not refuse the whole rating (independent review of #39)."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(anna, booking, **GOOD | {"track": "law"}).status_code == 201
    assert rate(ben, booking, no_show=True, track="consulting").status_code == 201


def test_fr13_the_track_must_be_one_of_the_partners(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    response = rate(
        anna, booking, **GOOD | {"track": "law", "sub_feedback": {"legal_reasoning": "ok"}}
    )
    assert response.status_code == 422
    assert "tracks your partner prepares for" in response.json()["detail"]


def test_fr13_points_and_levels_are_checked(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    wrong_point = GOOD | {"track": "consulting", "sub_feedback": {"modelling": "ok"}}
    assert "does not belong to the chosen track" in rate(anna, booking, **wrong_point).text
    wrong_level = GOOD | {"track": "consulting", "sub_feedback": {"math": "great"}}
    assert "strong, ok or work on it" in rate(anna, booking, **wrong_level).text
    no_track = GOOD | {"sub_feedback": {"math": "ok"}}
    assert "Choose the track" in rate(anna, booking, **no_track).text


def test_fr13_a_no_show_has_no_feedback_per_track(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    body = {"no_show": True, "track": "consulting", "sub_feedback": {"math": "ok"}}
    response = rate(anna, booking, **body)
    assert response.status_code == 422
    assert "no-show rating has no feedback per track" in response.json()["detail"]


def test_fr13_too_many_points_are_refused_before_the_rules(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    many = {f"p{i}": "ok" for i in range(9)}
    response = rate(anna, booking, **GOOD | {"track": "consulting", "sub_feedback": many})
    assert response.status_code == 422


def test_fr13_a_partner_with_several_tracks(client: TestClient, outbox: Outbox, db: Session):
    """Ben prepares for consulting and investment banking: either track may be chosen."""
    sign_up(client, outbox)
    ben = TestClient(client.app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel", tracks=["consulting", "investment_banking"])
    booking = session(db, client, ben, timedelta(hours=2))
    body = GOOD | {"track": "investment_banking", "sub_feedback": {"technicals": "strong"}}
    assert rate(client, booking, **body).status_code == 201


def test_fr13_every_track_has_points_and_the_levels_are_three():
    """The stand-in covers every track of the profile (domain/types.Track)."""
    assert set(rules.SUB_FEEDBACK) == set(Track)
    assert all(len(points) == 4 for points in rules.SUB_FEEDBACK.values())
    assert rules.SUB_LEVELS == ("strong", "ok", "work_on")


def test_fr13_the_rating_page_knows_the_same_points_and_levels():
    """The points stand twice, in rules.py and in frontend/src/lib/ratings.ts. If a key drifts,
    the server refuses every rating with that point and the page cannot say why (review of #39
    by CS 1). This reads the page's list and compares."""
    source = (Path(__file__).parents[2] / "frontend/src/lib/ratings.ts").read_text()
    block = source.split("export const SUB_FEEDBACK", 1)[1].split("\n}\n", 1)[0]
    page = {
        track: re.findall(r'key: "(\w+)"', points)
        for track, points in re.findall(r"^  (\w+): \[(.*?)^  \],", block, re.M | re.S)
    }
    assert page == {track.value: list(points) for track, points in rules.SUB_FEEDBACK.items()}
    levels = source.split("export const SUB_LEVELS", 1)[1].split("]\n", 1)[0]
    assert tuple(re.findall(r'value: "(\w+)"', levels)) == rules.SUB_LEVELS


def test_fr16_the_points_stay_hidden_until_revealed_also_in_the_overview(pair, db: Session):
    """FR-16/FR-17: Ben sees Anna's points neither in /ratings/received nor in the overview
    before he has rated as well; afterwards both show the track and the points."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert (
        rate(anna, booking, **GOOD | {"track": "consulting", "sub_feedback": POINTS}).status_code
        == 201
    )
    assert ben.get("/api/ratings/received").json()["ratings"] == []
    assert "structure" not in ben.get("/api/overview").text
    assert overview_entry(ben, booking)["received"] is None

    assert rate(ben, booking, **GOOD).status_code == 201
    received = overview_entry(ben, booking)["received"]
    assert (received["track"], received["sub_feedback"]) == ("consulting", POINTS)
    assert "structure" not in anna.get("/api/overview").text  # Anna's own points stay hers
