"""Package G, step 2 (CS 2): POST /api/bookings/{id}/rating, FR-13, FR-14, FR-26, NFR-4.

Every error of BWL 3's validate_rating that a request can cause is checked here through the API.
Three cannot be caused by a request, by design of the route:
- "Rating does not belong to this booking." and "A participant may only rate the other
  participant.": the route builds the rating from the booking itself; the body has no booking
  or student field (extra fields are refused, see test_the_body_cannot_name_who_is_rated).
- "Invalid booking: owner and booker are the same student.": booking one's own slot is refused
  with 409 (tests/api/test_slots_bookings.py), so no such booking exists.
"Only the two participants may rate this session." is answered with 404 before validate_rating,
like every other route of a session that is not one's own.
"""

import dataclasses
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models as m
from app import repositories
from app.main import ROUTERS, app
from app.services import rules
from domain import ratings_blacklist
from domain.types import Reason
from tests.api.conftest import Outbox, sign_up
from tests.api.test_suspension import book_and_cancel_late, publish

BEN = "ben.beispiel@student.unisg.ch"
CARLA = "carla.muster@student.unisg.ch"
# #53: the performance is the mean of the feedback sheet (here 2); "presence" is in every sheet
GOOD = {
    "punctuality": 5,
    "engagement": 4,
    "preparation": 3,
    "feedback": "Ok",
    "track": "consulting",
    "sub_feedback": {"presence": {"score": 2}},
}


@pytest.fixture
def pair(client: TestClient, outbox: Outbox):
    """Anna publishes, Ben books. Returns (anna, ben, anna's id, ben's id)."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    return client, ben, client.get("/api/me").json()["id"], ben.get("/api/me").json()["id"]


def session(
    db: Session, anna: TestClient, ben: TestClient, started: timedelta, agreed: bool = True
) -> int:
    """Ben books a slot of Anna, which is then moved so it started ``started`` ago (60 min).
    ``agreed``: both agreed to a setup, which a no-show report needs (ratings.no_show_allowed)."""
    booking_id = ben.post("/api/bookings", json={"slot_id": publish(anna, 3)}).json()["id"]
    booking = db.get(m.Booking, booking_id)
    slot = db.get(m.Slot, booking.slot_id)
    slot.start = datetime.now(UTC) - started
    if agreed:
        db.add(m.BookingSetup(booking_id=booking_id, online=True, location="https://zoom.us/j/1"))
        for student in (booking.booker_id, slot.owner_id):
            db.add(m.SetupAgreement(booking_id=booking_id, student_id=student))
    db.commit()
    return booking_id


def rate(client: TestClient, booking_id: int, **body):
    return client.post(f"/api/bookings/{booking_id}/rating", json=body)


def test_fr13_both_rate_each_other_after_the_session(pair, db: Session):
    anna, ben, anna_id, ben_id = pair
    booking = session(db, anna, ben, timedelta(hours=2))

    response = rate(ben, booking, **GOOD)
    assert response.status_code == 201, response.text
    assert response.json() == {"booking_id": booking, "no_show": False}
    assert rate(anna, booking, **GOOD).status_code == 201

    stored = repositories.ratings_of_booking(db, booking)
    assert {(r.rater_id, r.rated_id) for r in stored} == {(ben_id, anna_id), (anna_id, ben_id)}
    assert stored[0].punctuality == 5 and stored[0].feedback == "Ok"
    assert db.scalar(select(m.Point)) is None  # a normal rating gives no point


def test_fr13_rating_from_the_start_on_because_sessions_end_early(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(minutes=1))
    assert rate(ben, booking, **GOOD).status_code == 201


def test_fr26_a_no_show_gives_the_other_two_points_dated_at_the_start(pair, db: Session):
    anna, ben, _, ben_id = pair
    booking = session(db, anna, ben, timedelta(days=2))
    start = db.get(m.Slot, db.get(m.Booking, booking).slot_id).start

    response = rate(anna, booking, no_show=True)

    assert response.status_code == 201, response.text
    assert response.json() == {"booking_id": booking, "no_show": True}
    (point,) = repositories.points_of(db, ben_id)
    assert (point.reason, point.booking_id, point.at) == (Reason.NO_SHOW, booking, start)


def test_fr26_rating_and_point_are_stored_together_or_not_at_all(pair, db: Session, monkeypatch):
    """If the point cannot be stored (here: a student that does not exist, so the foreign key
    fails at the commit), the no-show rating is not stored either. That is a server error, not
    "already rated" (code review of package G)."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(days=1))
    real = ratings_blacklist.point_from_rating

    def to_nobody(rating, booking):
        return dataclasses.replace(real(rating, booking), student_id=999_999)

    monkeypatch.setattr("app.api.ratings.ratings_blacklist.point_from_rating", to_nobody)
    anna_500 = TestClient(app, raise_server_exceptions=False, cookies=anna.cookies)
    assert rate(anna_500, booking, no_show=True).status_code == 500
    db.expire_all()
    assert db.scalar(select(m.Rating)) is None
    assert db.scalar(select(m.Point)) is None


def test_flow_booking_no_show_point_suspension(pair, db: Session):
    """FR-26, FR-28: Ben has 2 points from late cancellations; Anna reports him as a no-show
    (2 points), so he has 4 and is suspended."""
    anna, ben, _, ben_id = pair
    book_and_cancel_late(anna, ben, 5)
    book_and_cancel_late(anna, ben, 7)
    booking = session(db, anna, ben, timedelta(hours=1))
    assert ben_id not in rules.suspended_students(db, datetime.now(UTC))

    assert rate(anna, booking, no_show=True).status_code == 201

    assert ben_id in rules.suspended_students(db, datetime.now(UTC))
    refused = ben.post("/api/bookings", json={"slot_id": publish(anna, 9)})
    assert refused.status_code == 403


# validate_rating through the API, one test per error a request can cause.


def test_not_before_the_start(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(minutes=-30))  # starts in 30 minutes
    response = rate(ben, booking, **GOOD)
    assert response.status_code == 422
    assert response.json()["detail"] == "The session can only be rated once it has started."


def test_a_no_show_only_15_minutes_after_the_start(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(minutes=10))
    response = rate(anna, booking, no_show=True)
    assert response.status_code == 422
    assert response.json()["detail"] == "A no-show can only be reported 15 minutes after the start."
    assert db.scalar(select(m.Point)) is None


def test_not_later_than_7_days_after_the_end(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(days=7, hours=1, minutes=1))  # ended 7 d 1 min ago
    response = rate(ben, booking, **GOOD)
    assert response.status_code == 422
    assert response.json()["detail"] == "The rating period of 7 days has expired."


def test_fr14_only_once_per_student_and_session(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, booking, **GOOD).status_code == 201
    response = rate(ben, booking, **{**GOOD, "punctuality": 1})
    assert response.status_code == 409
    assert response.json()["detail"] == "This session has already been rated by this student."
    (stored,) = repositories.ratings_of_booking(db, booking)
    assert stored.punctuality == 5  # the first rating stands (NFR-4)


def test_fr14_409_does_not_depend_on_the_wording_of_bwl_3(pair, db: Session, monkeypatch):
    """Review of PR #28 by CS 1: if BWL 3 rewords the message of validate_rating, a second
    rating is still a 409, not a 422."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, booking, **GOOD).status_code == 201
    real = ratings_blacklist.validate_rating

    def reworded(*args):
        return ["Already rated." if "already" in e else e for e in real(*args)]

    monkeypatch.setattr(ratings_blacklist, "validate_rating", reworded)
    assert rate(ben, booking, **GOOD).status_code == 409


def test_fr14_two_requests_at_once_store_one_rating(pair, db: Session, monkeypatch):
    """Both pass validate_rating before either is stored; the unique constraint decides."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, booking, **GOOD).status_code == 201
    monkeypatch.setattr("app.api.ratings.repositories.ratings_of_booking", lambda *_: [])
    response = rate(ben, booking, **GOOD)
    assert response.status_code == 409
    assert response.json()["detail"] == "This session has already been rated by this student."
    assert len(db.scalars(select(m.Rating)).all()) == 1


@pytest.mark.parametrize("extra", [{"punctuality": 3}, {"feedback": "He never came."}])
def test_fr26_a_no_show_has_no_scores_and_no_feedback(pair, db: Session, extra):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    response = rate(anna, booking, no_show=True, **extra)
    assert response.status_code == 422
    assert response.json()["detail"] == (
        "A no-show rating must not contain scores or written feedback."
    )


@pytest.mark.parametrize(
    "scores",
    [
        {k: v for k, v in GOOD.items() if k != "punctuality"},  # one missing
        {**GOOD, "engagement": 6},
        {**GOOD, "preparation": 0},
    ],
)
def test_fr13_three_scores_from_1_to_5(pair, db: Session, scores):
    """#53: three scores now, the performance comes from the sheet; the domain's message about
    "four scores" is said for the three (rules.rating_errors)."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    response = rate(ben, booking, **scores)
    assert response.status_code == 422
    assert response.json()["detail"] == rules.THREE_SCORES


@pytest.mark.parametrize("value", [True, "5", 4.0])
def test_scores_must_be_whole_numbers_not_converted(pair, db: Session, value):
    """Without strict ints, pydantic would read True as 1 and "5" as 5."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, booking, **{**GOOD, "punctuality": value}).status_code == 422
    assert db.scalar(select(m.Rating)) is None


@pytest.mark.parametrize("value", [3, 6, 10**400])
def test_fr16_performance_cannot_be_sent(pair, db: Session, value):
    """#53, issue #58: the performance is the mean of the sheet (performance_of); a request that
    sends one is refused, also a huge number (a 422, not a 500; review of #64 by CS 1)."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    response = rate(ben, booking, **{**GOOD, "performance": value})
    assert response.status_code == 422
    assert db.scalar(select(m.Rating)) is None


def test_feedback_is_limited(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, booking, **{**GOOD, "feedback": "x" * 2001}).status_code == 422
    assert rate(ben, booking, **{**GOOD, "feedback": "x" * 2000}).status_code == 201


def test_the_body_cannot_name_who_is_rated(pair, db: Session):
    """The rated student follows from the booking; a body that names one is refused."""
    anna, ben, anna_id, _ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    response = rate(ben, booking, **GOOD, rated_id=anna_id + 100)
    assert response.status_code == 422
    assert db.scalar(select(m.Rating)) is None


def test_a_third_student_cannot_rate_the_session(pair, outbox: Outbox, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    carla = TestClient(app)
    sign_up(carla, outbox, CARLA, name="Carla Muster")
    response = rate(carla, booking, no_show=True)
    assert (response.status_code, response.json()["detail"]) == (404, "Session not found.")
    assert db.scalar(select(m.Point)) is None


def test_a_cancelled_session_cannot_be_rated(pair, db: Session):
    """Otherwise a no-show could give 2 points for a session that never took place (BWL 3)."""
    anna, ben, *_ = pair
    booking = ben.post("/api/bookings", json={"slot_id": publish(anna, 50)}).json()["id"]
    assert ben.post(f"/api/bookings/{booking}/cancel").status_code == 200
    slot = db.get(m.Slot, db.get(m.Booking, booking).slot_id)
    slot.start = datetime.now(UTC) - timedelta(hours=2)
    db.commit()
    response = rate(anna, booking, no_show=True)
    assert (response.status_code, response.json()["detail"]) == (404, "Session not found.")
    assert db.scalar(select(m.Point)) is None  # cancelled 50 h ahead: free, and no no-show point


def test_not_logged_in(client: TestClient):
    assert rate(client, 1, **GOOD).status_code == 401


def test_nfr4_no_route_changes_or_deletes_ratings_or_points():
    """Ratings and points are only ever added: no route of the API other than POST touches a
    path about ratings, and none at all exists for points (FR-27 only shows them)."""
    for prefix, router in ROUTERS:
        for route in router.routes:
            path = prefix + route.path
            if "rating" in path or "point" in path:
                assert route.methods <= {"POST", "GET", "HEAD"}, (path, route.methods)
                if "point" in path:
                    assert route.methods <= {"GET", "HEAD"}, (path, route.methods)


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_nfr4_a_rating_can_be_neither_changed_nor_deleted(pair, db: Session, method):
    """The unknown method lands on the JSON 404 of all unknown /api paths (app/main.py)."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, booking, **GOOD).status_code == 201
    response = getattr(ben, method)(f"/api/bookings/{booking}/rating")
    assert response.status_code == 404
    (stored,) = repositories.ratings_of_booking(db, booking)
    assert stored.punctuality == 5


# FR-16: performance and feedback only for the rated student.


def test_fr16_the_rated_student_sees_everything_of_their_ratings(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert (
        rate(
            ben, booking, **{**GOOD, "feedback": "Clear structure, work on the numbers."}
        ).status_code
        == 201
    )
    assert anna.get("/api/ratings/received").json()["ratings"] == []  # not answered yet
    assert rate(anna, booking, **GOOD).status_code == 201

    got = anna.get("/api/ratings/received").json()

    assert got["scores"] is None  # FR-15: fewer than 3 ratings
    (one,) = got["ratings"]
    assert one["performance"] == 2
    assert one["feedback"] == "Clear structure, work on the numbers."
    assert one["format"] == "technical"
    assert "rater_id" not in one and "rater" not in one  # [assumption CS 2]
    (bens,) = ben.get("/api/ratings/received").json()["ratings"]  # Ben rated too: revealed
    assert bens["feedback"] == "Ok"


def test_fr16_a_no_show_is_listed_without_scores(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(anna, booking, no_show=True).status_code == 201
    assert rate(ben, booking, **GOOD).status_code == 201  # Ben may still rate (A11, 2)
    (one,) = ben.get("/api/ratings/received").json()["ratings"]
    assert one["no_show"] and one["performance"] is None and one["feedback"] == ""


# FR-15 and NFR-2: others see the averages of three scores, never performance or feedback.

SECRET = "Private feedback for Anna only"
SHEET_SECRET = "Private comment on the sheet"  # FR-13: as private as the feedback
SEARCH = {"track": "consulting", "format": "technical", "languages": ["de"]}


def anna_rated_three_times(db: Session, anna: TestClient, ben: TestClient) -> None:
    """Ben rates three sessions with Anna: punctuality 5, 4, 3; performance 2 (#53: the sheet's
    mean); secret feedback
    and a secret comment on the feedback sheet (FR-13, review of #39 by CS 1). Anna rates Ben
    back, so Ben's ratings are revealed. The sessions are technical; Anna prepares for
    consulting."""
    sheet = {"mental_math": {"score": 2, "comment": SHEET_SECRET}}
    for punctuality in (5, 4, 3):
        booking = session(db, anna, ben, timedelta(hours=2))
        body = {**GOOD, "punctuality": punctuality, "feedback": SECRET}
        body |= {"track": "consulting", "sub_feedback": sheet}
        assert rate(ben, booking, **body).status_code == 201
        assert rate(anna, booking, **GOOD).status_code == 201


def test_fr15_the_search_shows_the_scores_from_3_ratings(pair, outbox: Outbox, db: Session):
    anna, ben, *_ = pair
    carla = TestClient(app)
    sign_up(carla, outbox, CARLA, name="Carla Muster")
    publish(anna, 30)
    (before,) = carla.get("/api/search", params=SEARCH).json()["matches"]
    assert before["person"]["scores"] is None

    anna_rated_three_times(db, anna, ben)

    (after,) = carla.get("/api/search", params=SEARCH).json()["matches"]
    assert after["person"]["scores"] == {"punctuality": 4.0, "engagement": 4.0, "preparation": 3.0}
    assert anna.get("/api/ratings/received").json()["scores"] == after["person"]["scores"]


def test_fr15_the_overview_shows_the_partners_scores(pair, db: Session):
    anna, ben, *_ = pair
    anna_rated_three_times(db, anna, ben)
    ben.post("/api/bookings", json={"slot_id": publish(anna, 30)})
    (upcoming,) = ben.get("/api/overview").json()["upcoming"]
    assert upcoming["partner"]["scores"]["punctuality"] == 4.0


def test_nfr2_a_third_student_sees_no_performance_or_feedback_anywhere(
    pair, outbox: Outbox, db: Session
):
    """Carla calls every GET route of the API that takes no id; none returns Anna's
    performance, feedback or feedback sheet. A route added later is checked as well."""
    anna, ben, *_ = pair
    anna_rated_three_times(db, anna, ben)
    publish(anna, 30)
    carla = TestClient(app)
    sign_up(carla, outbox, CARLA, name="Carla Muster")
    carla.post("/api/bookings", json={"slot_id": publish(anna, 32)})  # Carla knows Anna

    called = []
    for prefix, router in ROUTERS:
        for route in router.routes:
            path = prefix + route.path
            if "GET" not in route.methods or "{" in path or prefix == "/internal":
                continue
            response = carla.get(path, params=SEARCH if path == "/api/search" else None)
            called.append(path)
            assert SECRET not in response.text, path
            assert SHEET_SECRET not in response.text, path
            assert '"performance"' not in response.text or path == "/api/ratings/received", path
    assert {"/api/search", "/api/overview", "/api/ratings/received", "/api/me"} <= set(called)
    assert carla.get("/api/ratings/received").json()["ratings"] == []
    assert SHEET_SECRET in anna.get("/api/ratings/received").text  # it was stored and is Anna's


def test_fr16_a_rating_is_revealed_after_the_answer_or_after_7_days(pair, db: Session):
    """Otherwise Anna could read Ben's rating and answer a bad one with a bad one (review of
    package G). Hidden from her list and from her public scores alike."""
    anna, ben, *_ = pair
    bookings = [session(db, anna, ben, timedelta(hours=2)) for _ in range(3)]
    for booking in bookings:
        assert rate(ben, booking, **GOOD).status_code == 201
    hidden = {"scores": None, "ratings": [], "criteria": [], "focus": [], "focus_possible": False}
    assert anna.get("/api/ratings/received").json() == hidden

    for booking in bookings:  # the 7 days are over: revealed without Anna's answer
        slot = db.get(m.Slot, db.get(m.Booking, booking).slot_id)
        slot.start -= timedelta(days=8)
    db.commit()
    got = anna.get("/api/ratings/received").json()
    assert len(got["ratings"]) == 3
    assert got["scores"] == {"punctuality": 5.0, "engagement": 4.0, "preparation": 3.0}


# FR-13: the overview asks both to rate, from the start until 7 days after the end.


def overview_entry(client: TestClient, booking_id: int) -> dict:
    got = client.get("/api/overview").json()
    (entry,) = [e for e in got["upcoming"] + got["past"] if e["id"] == booking_id]
    return entry


def test_fr13_the_overview_asks_both_to_rate_until_they_did(pair, db: Session):
    anna, ben, *_ = pair
    upcoming = ben.post("/api/bookings", json={"slot_id": publish(anna, 30)}).json()["id"]
    done = session(db, anna, ben, timedelta(hours=2))
    assert overview_entry(ben, upcoming)["rating"] is None  # not started yet
    assert overview_entry(ben, done)["rating"] == overview_entry(anna, done)["rating"] == "open"

    assert overview_entry(ben, upcoming)["rate_until"] is None
    # until when, for the date of the chip in the overview (design review of CS 2)
    slot = db.get(m.Slot, db.get(m.Booking, done).slot_id)
    until = slot.start + timedelta(minutes=slot.duration_minutes, days=7)
    assert overview_entry(ben, done)["rate_until"][:16] == until.isoformat()[:16]

    assert rate(ben, done, **GOOD).status_code == 201
    assert overview_entry(ben, done)["rating"] == "done"
    assert overview_entry(ben, done)["rate_until"] is None
    assert overview_entry(anna, done)["rating"] == "open"


def test_fr13_a_running_session_can_be_rated_and_an_old_one_not(pair, db: Session):
    anna, ben, *_ = pair
    running = session(db, anna, ben, timedelta(minutes=20))
    old = session(db, anna, ben, timedelta(days=7, hours=1, minutes=1))
    assert overview_entry(ben, running)["rating"] == "open"
    assert overview_entry(ben, old)["rating"] is None


def test_fr13_rate_until_is_where_validate_rating_closes(pair, db: Session):
    """The date of the chip in the overview (rate_until, repositories.rating_closes_at) and the
    window of validate_rating (BWL 3) end at the same time (review of #74 by CS 1): a minute before
    it a rating is taken, a minute after it refused."""
    anna, ben, *_ = pair
    closing = session(db, anna, ben, timedelta(days=7, minutes=59))  # closes in a minute
    closed = session(db, anna, ben, timedelta(days=7, hours=1, minutes=1))  # closed a minute ago
    until = datetime.fromisoformat(overview_entry(ben, closing)["rate_until"])
    until = until if until.tzinfo else until.replace(tzinfo=UTC)
    assert timedelta(0) < until - datetime.now(UTC) <= timedelta(minutes=1)
    assert rate(ben, closing, **GOOD).status_code == 201
    assert rate(ben, closed, **GOOD).status_code == 422


# Security reviews of package G (A12): a no-show needs a setup both agreed to.


def test_fr26_no_no_show_without_an_agreed_setup(pair, db: Session):
    """Ben books Anna's slot shortly before it starts and no setup is agreed: Anna had nowhere
    to come to. Two such reports would have suspended her at no cost to Ben."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=1), agreed=False)
    for reporter in (ben, anna):  # the same for both sides
        response = rate(reporter, booking, no_show=True)
        assert response.status_code == 422
        assert response.json()["detail"] == ratings_blacklist.NO_SHOW_NEEDS_AGREED_SETUP
    assert db.scalar(select(m.Point)) is None
    assert rate(ben, booking, **GOOD).status_code == 201  # rating it normally still works


def test_fr26_route_still_refuses_a_no_show_without_setup_if_the_domain_does_not(
    pair, db: Session, monkeypatch
):
    """Issue #29 (BWL 3): validate_rating refuses a no-show without a setup both agreed to. The
    route checks the rule as well, as a second line of defence for A12: if the domain check is
    ever loosened, the no-show is still refused with one clear message and no point is stored."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=1), agreed=False)
    monkeypatch.setattr(ratings_blacklist, "validate_rating", lambda *_: [])
    response = rate(ben, booking, no_show=True)
    assert response.status_code == 422
    assert response.json()["detail"] == ratings_blacklist.NO_SHOW_NEEDS_AGREED_SETUP
    assert db.scalar(select(m.Point)) is None


def test_fr26_a_change_shortly_before_is_only_proposed_so_a_no_show_counts(pair, db: Session):
    """Both agreed; Ben changes the link 3 hours before the start. Before A12 was closed, that
    removed Anna's agreement, so no no-show could be reported either way, and FR-12 cancelled a
    session changed after its deadline without a point (independent security review, A12 (1)).
    Now the setup is frozen 24 h before the start: Ben's change is only a proposal, the agreed
    link stays, and a no-show is reported against it."""
    anna, ben, anna_id, _ = pair
    booking = ben.post("/api/bookings", json={"slot_id": publish(anna, 3)}).json()["id"]
    body = {"focus": "", "online": True, "location": "https://zoom.us/j/1", "preparation": ""}
    version = anna.put(f"/api/bookings/{booking}/setup", json=body).json()["version"]
    assert (
        ben.post(f"/api/bookings/{booking}/setup/agree", json={"version": version}).status_code
        == 200
    )
    changed = ben.put(
        f"/api/bookings/{booking}/setup", json={**body, "location": "https://zoom.us/j/2"}
    ).json()
    assert (
        changed["setup_frozen"] and changed["setup_proposal"]["location"] == "https://zoom.us/j/2"
    )
    assert (changed["location"], changed["agreed_by_me"], changed["agreed_by_partner"]) == (
        "https://zoom.us/j/1",
        True,
        True,
    )
    slot = db.get(m.Slot, db.get(m.Booking, booking).slot_id)
    slot.start = datetime.now(UTC) - timedelta(hours=1)
    db.commit()
    assert rate(ben, booking, no_show=True).status_code == 201
    assert db.scalar(select(m.Point)).student_id == anna_id


def test_fr26_a_double_no_show_after_a_rating_is_409_not_422(pair, db: Session):
    """Code review: a second submit stays 409 also when the setup rule would refuse it too."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=1), agreed=False)
    assert rate(ben, booking, **GOOD).status_code == 201
    response = rate(ben, booking, no_show=True)
    assert response.status_code == 409
    assert response.json()["detail"] == "This session has already been rated by this student."


def test_the_overview_says_from_when_a_no_show_can_be_reported(pair, db: Session):
    anna, ben, *_ = pair
    agreed = session(db, anna, ben, timedelta(hours=2))
    not_agreed = session(db, anna, ben, timedelta(hours=2), agreed=False)
    start = db.get(m.Slot, db.get(m.Booking, agreed).slot_id).start
    shown = datetime.fromisoformat(overview_entry(ben, agreed)["no_show_from"])
    assert shown == start + timedelta(minutes=15)
    assert overview_entry(ben, not_agreed)["no_show_from"] is None


# FR-17, FR-15, FR-27 in the overview (additions after the review of package G).


def test_fr17_the_overview_shows_the_rating_received_once_revealed(pair, db: Session):
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, booking, **{**GOOD, "feedback": "Well prepared."}).status_code == 201
    assert overview_entry(anna, booking)["received"] is None  # Anna has not rated yet
    assert rate(anna, booking, **GOOD).status_code == 201
    got = overview_entry(anna, booking)["received"]
    assert (got["feedback"], got["performance"]) == ("Well prepared.", 2)


def test_fr15_the_number_of_ratings_comes_with_the_scores(pair, outbox: Outbox, db: Session):
    anna, ben, *_ = pair
    anna_rated_three_times(db, anna, ben)
    ben.post("/api/bookings", json={"slot_id": publish(anna, 30)})
    (upcoming,) = ben.get("/api/overview").json()["upcoming"]
    assert upcoming["partner"]["ratings_count"] == 3


def test_fr27_the_overview_shows_the_points(pair, db: Session):
    anna, ben, *_ = pair
    book_and_cancel_late(anna, ben, 5)
    got = ben.get("/api/overview").json()
    assert (got["points"], got["suspended_until"]) == (1, None)


def test_nfr4_the_rated_student_cannot_change_or_delete_it_either(pair, db: Session):
    """NFR-4 acceptance test: as the author and as the student rated (author: test above)."""
    anna, ben, *_ = pair
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(ben, booking, **GOOD).status_code == 201
    for method in ("put", "patch", "delete"):
        assert getattr(anna, method)(f"/api/bookings/{booking}/rating").status_code == 404
    (stored,) = repositories.ratings_of_booking(db, booking)
    assert stored.punctuality == 5
