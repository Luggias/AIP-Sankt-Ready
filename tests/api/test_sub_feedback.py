"""FR-13 (issue #36): feedback per point of the partner's target track, three levels, each
optional, only for the rated student (FR-16). The rule is a stand-in in rules.py until BWL 3's
module has it."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services import rules
from domain.types import Track
from tests.api.conftest import Outbox, sign_up
from tests.api.test_ratings import BEN, GOOD, rate, session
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


def test_fr13_every_point_is_optional(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(anna, booking, **GOOD | {"track": "consulting"}).status_code == 201
    assert rate(ben, booking, **GOOD).status_code == 201  # and without any track
    (received,) = ben.get("/api/ratings/received").json()["ratings"]
    assert (received["track"], received["sub_feedback"]) == ("consulting", {})


def test_fr13_the_track_must_be_one_of_the_partners(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    response = rate(anna, booking, **GOOD | {"track": "law", "sub_feedback": {}})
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
