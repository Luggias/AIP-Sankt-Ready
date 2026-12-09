"""Video call in the app (ADR-0006, an extension of FR-11): setup option and Zoom token."""

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

import app.models as m
from app.api import call
from app.config import get_settings
from app.main import app
from app.services import rate_limit, rules, video_call
from tests.api.conftest import Outbox, sign_up

KEY, SECRET = "test-sdk-key", "test-sdk-secret-0123456789"
CALL = {"focus": "", "online": True, "location": "", "video_call": True, "preparation": ""}


@pytest.fixture(autouse=True)
def zoom_keys(monkeypatch):
    """Fake keys, never the ones from a developer's .env."""
    monkeypatch.setattr(get_settings(), "zoom_sdk_key", KEY)
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", SECRET)


@pytest.fixture
def session(client: TestClient, outbox: Outbox) -> tuple[TestClient, TestClient, int]:
    """Anna's online slot in three days, booked by Ben. Returns (anna, ben, booking id)."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    start = (datetime.now(UTC) + timedelta(days=3)).replace(minute=0, second=0, microsecond=0)
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = client.post("/api/slots", json=body | {"online": True}).json()
    booking = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()
    return client, ben, booking["id"]


def setup_url(booking_id: int) -> str:
    return f"/api/bookings/{booking_id}/setup"


def token_url(booking_id: int) -> str:
    return f"/api/bookings/{booking_id}/call-token"


def starts_in(db: Session, booking_id: int, minutes: int, seconds: int = 0) -> None:
    slot_id = db.get(m.Booking, booking_id).slot_id
    start = datetime.now(UTC) + timedelta(minutes=minutes, seconds=seconds)
    db.execute(update(m.Slot).values(start=start).where(m.Slot.id == slot_id))
    db.commit()


def payload(token: str, secret: str = SECRET) -> dict:
    """Checks the HS256 signature, then returns the claims."""
    unsigned, _, signature = token.rpartition(".")
    expected = hmac.new(secret.encode(), unsigned.encode(), hashlib.sha256).digest()
    assert base64.urlsafe_b64decode(signature + "==") == expected
    header, claims = (json.loads(base64.urlsafe_b64decode(p + "==")) for p in unsigned.split("."))
    assert header == {"alg": "HS256", "typ": "JWT"}
    return claims


def test_token_follows_zoom_rules():
    now = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    claims = payload(video_call.sign_token(KEY, SECRET, "topic-1", video_call.HOST, now))
    assert claims["app_key"] == KEY
    assert (claims["tpc"], claims["role_type"], claims["version"]) == ("topic-1", 1, 1)
    assert claims["geo_regions"] == "DE,NL"  # NFR-5
    assert claims["exp"] - claims["iat"] == 1800  # the shortest Zoom accepts
    assert len(claims["user_key"]) <= 36
    other = payload(video_call.sign_token(KEY, SECRET, "topic-1", video_call.PARTICIPANT, now))
    assert other["role_type"] == 0
    assert other["user_key"] != claims["user_key"]  # random, not the student


def test_the_video_call_is_a_complete_setup(session):
    anna, ben, booking = session
    offered = ben.get(setup_url(booking)).json()
    assert (offered["video_call"], offered["video_call_available"]) == (False, True)
    proposed = anna.put(setup_url(booking), json=CALL).json()
    assert (proposed["video_call"], proposed["agreed_by_me"]) == (True, True)
    agreed = ben.post(f"{setup_url(booking)}/agree", json={"version": proposed["version"]})
    assert agreed.status_code == 200
    assert agreed.json()["agreed_by_partner"] is True
    assert ben.get("/api/overview").json()["upcoming"][0]["setup"] == "agreed"


@pytest.mark.parametrize(
    "changes",
    [{"online": False}, {"location": "https://teams.microsoft.com/l/meetup-join/x"}],
    ids=["in person", "with a link"],
)
def test_the_video_call_is_online_and_without_a_link(session, changes):
    anna, _, booking = session
    assert anna.put(setup_url(booking), json=CALL | changes).status_code == 422


def test_without_zoom_keys_the_call_is_not_offered(session, monkeypatch):
    anna, ben, booking = session
    anna.put(setup_url(booking), json=CALL)
    monkeypatch.setattr(get_settings(), "zoom_sdk_key", "")
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", "")
    assert ben.get(setup_url(booking)).json()["video_call_available"] is False
    # A setup that already has it can still be saved, e.g. with a new focus ...
    assert anna.put(setup_url(booking), json=CALL | {"focus": "Brain teasers"}).status_code == 200
    # ... but nobody chooses it anew.
    anna.put(setup_url(booking), json=CALL | {"video_call": False, "location": "https://x.ch/m"})
    assert anna.put(setup_url(booking), json=CALL).status_code == 409


def test_both_join_the_same_session_and_the_slot_owner_is_host(session, db: Session):
    anna, ben, booking = session
    anna.put(setup_url(booking), json=CALL)
    starts_in(db, booking, 5)
    host = anna.post(token_url(booking), json={"accept_notice": True})
    guest = ben.post(token_url(booking), json={"accept_notice": True})
    assert host.status_code == guest.status_code == 200
    assert host.json()["topic"] == guest.json()["topic"]
    assert len(host.json()["topic"]) >= 32  # cannot be guessed
    assert payload(host.json()["token"])["role_type"] == 1
    assert payload(guest.json()["token"])["role_type"] == 0
    assert payload(guest.json()["token"])["tpc"] == guest.json()["topic"]
    assert (host.json()["name"], guest.json()["name"]) == ("Anna", "Ben")  # first name only
    for client in (anna, ben):
        assert "beispiel" not in client.post(token_url(booking), json={}).text.lower()


def test_the_call_does_not_wait_for_both_to_agree(session, db: Session):
    """On purpose (review of PR #23 by CS 2): agreeing is closed after the start, so waiting for it
    could lock the call for good after a late change. Anna proposed, Ben has not agreed yet."""
    anna, ben, booking = session
    proposed = anna.put(setup_url(booking), json=CALL).json()
    assert (proposed["agreed_by_me"], proposed["agreed_by_partner"]) == (True, False)
    starts_in(db, booking, 5)
    assert ben.post(token_url(booking), json={"accept_notice": True}).status_code == 200


def test_the_notice_on_zoom_is_accepted_once(session, db: Session):
    anna, _, booking = session
    anna.put(setup_url(booking), json=CALL)
    starts_in(db, booking, 5)
    assert anna.get(setup_url(booking)).json()["call_notice_accepted"] is False
    refused = anna.post(token_url(booking), json={})
    assert refused.status_code == 409
    assert "notice" in refused.json()["detail"]
    assert anna.post(token_url(booking), json={"accept_notice": True}).status_code == 200
    assert anna.get(setup_url(booking)).json()["call_notice_accepted"] is True
    assert anna.post(token_url(booking), json={}).status_code == 200  # not asked again


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [(16, 409), (15, 200), (-60 - 29, 200), (-60 - 31, 409)],
    ids=["too early", "15 min before", "29 min after the end", "31 min after the end"],
)
def test_tokens_only_around_the_session(session, db: Session, minutes, expected):
    anna, _, booking = session
    anna.put(setup_url(booking), json=CALL)
    # 20 seconds inside the window, so the request itself does not cross the border.
    nudge = 0 if expected == 409 else -20 if minutes > 0 else 20
    starts_in(db, booking, minutes, nudge)
    response = anna.post(token_url(booking), json={"accept_notice": True})
    assert response.status_code == expected, response.text
    setup = anna.get(setup_url(booking)).json()
    opens = datetime.fromisoformat(setup["call_opens_at"])
    assert datetime.fromisoformat(setup["start"]) - opens == timedelta(minutes=15)  # #76


def test_76_the_call_opens_exactly_15_minutes_before_the_start(
    session, db: Session, monkeypatch: pytest.MonkeyPatch
):
    """#76: the call opens 15 minutes before the start (was 10), so there is time to test camera
    and microphone. A token from exactly then; a second earlier 409, the message saying 15."""
    anna, _, booking = session
    anna.put(setup_url(booking), json=CALL)
    starts_in(db, booking, 60)
    start = db.get(m.Slot, db.get(m.Booking, booking).slot_id).start
    monkeypatch.setattr(call, "utcnow", lambda: start - timedelta(minutes=15, seconds=1))
    early = anna.post(token_url(booking), json={"accept_notice": True})
    assert (early.status_code, early.json()["detail"]) == (
        409,
        "The call opens 15 minutes before the start.",
    )
    monkeypatch.setattr(call, "utcnow", lambda: start - timedelta(minutes=15))
    assert anna.post(token_url(booking), json={"accept_notice": True}).status_code == 200


def test_no_token_for_other_students_cancelled_sessions_or_links(
    session, db: Session, client: TestClient, outbox: Outbox
):
    anna, ben, booking = session
    anna.put(setup_url(booking), json=CALL | {"video_call": False, "location": "https://x.ch/m"})
    starts_in(db, booking, 5)
    assert anna.post(token_url(booking), json={"accept_notice": True}).status_code == 409
    anna.put(setup_url(booking), json=CALL)
    carla = TestClient(app)
    sign_up(carla, outbox, "carla.test@student.unisg.ch", name="Carla Test")
    assert carla.post(token_url(booking), json={"accept_notice": True}).status_code == 404
    db.execute(
        update(m.Booking).values(status=m.BookingStatus.CANCELLED).where(m.Booking.id == booking)
    )
    db.commit()
    assert ben.post(token_url(booking), json={"accept_notice": True}).status_code == 404


def test_fr28_suspended_students_get_no_token(session, db: Session, monkeypatch):
    anna, ben, booking = session
    anna.put(setup_url(booking), json=CALL)
    starts_in(db, booking, 5)
    ben_id = db.get(m.Booking, booking).booker_id
    monkeypatch.setattr(rules, "suspended_students", lambda db, now: {ben_id})
    assert ben.post(token_url(booking), json={"accept_notice": True}).status_code == 403
    assert anna.post(token_url(booking), json={"accept_notice": True}).status_code == 200


def test_without_zoom_keys_there_is_no_token(session, db: Session, monkeypatch):
    anna, _, booking = session
    anna.put(setup_url(booking), json=CALL)
    starts_in(db, booking, 5)
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", "")
    assert anna.post(token_url(booking), json={"accept_notice": True}).status_code == 503


def test_the_call_needs_a_login(client: TestClient):
    assert client.post(token_url(1), json={}).status_code == 401
    assert client.post(check_url(1), json={}).status_code == 401


def check_url(booking_id: int) -> str:
    return f"/api/bookings/{booking_id}/call-check"


def answers(client: TestClient, booking: int, body: dict) -> list[tuple[int, object]]:
    """The check of the preview, then the token, with the same body: status and message."""
    out = []
    for url in (check_url(booking), token_url(booking)):
        response = client.post(url, json=body)
        out.append((response.status_code, response.json().get("detail")))
    return out


def test_the_preview_is_checked_like_the_token_but_is_no_join(session, db: Session, monkeypatch):
    """Re-review of #62 by CS 2: the call page got a token as soon as it showed its preview, so
    who only opened the page and closed it counted as joined (A12). The preview now asks
    call-check: the same refusals as the token, the notice accepted there, but no token, no Zoom
    session and no join kept. The token comes on "Join"."""
    anna, ben, booking = session
    anna.put(setup_url(booking), json=CALL)
    starts_in(db, booking, 16)
    too_early = (409, "The call opens 15 minutes before the start.")
    assert answers(anna, booking, {"accept_notice": True}) == [too_early] * 2
    starts_in(db, booking, 5)
    notice = (409, "Read and accept the notice on Zoom first.")
    assert answers(anna, booking, {}) == [notice] * 2
    ben_id = db.get(m.Booking, booking).booker_id
    with monkeypatch.context() as patch:
        patch.setattr(rules, "suspended_students", lambda db, now: {ben_id})
        suspended = (403, "You are suspended and cannot join.")
        assert answers(ben, booking, {"accept_notice": True}) == [suspended] * 2

    checked = anna.post(check_url(booking), json={"accept_notice": True})
    assert (checked.status_code, checked.json()) == (200, {"name": "Anna"})
    db.expire_all()
    assert db.get(m.Booking, booking).call_topic is None
    assert db.scalar(select(m.CallJoin)) is None
    assert anna.get(setup_url(booking)).json()["call_notice_accepted"] is True
    assert anna.post(token_url(booking), json={}).status_code == 200  # on "Join"
    [joined] = db.scalars(select(m.CallJoin)).all()
    assert joined.student_id == db.get(m.Slot, db.get(m.Booking, booking).slot_id).owner_id


def test_the_overview_knows_the_call_and_when_it_opens(session, db: Session):
    """The overview shows "Join" while the call is open, so it gets the same window as the session
    page (15 minutes before the start until 30 minutes after the end)."""
    anna, _, booking = session
    entry = anna.get("/api/overview").json()["upcoming"][0]
    assert entry["video_call"] is False  # nothing agreed yet: no call
    anna.put(setup_url(booking), json=CALL)
    entry = anna.get("/api/overview").json()["upcoming"][0]
    start = datetime.fromisoformat(entry["start"])
    assert entry["video_call"] is True
    assert datetime.fromisoformat(entry["call_opens_at"]) == start - timedelta(minutes=15)
    end = start + timedelta(minutes=entry["duration_minutes"] + 30)
    assert datetime.fromisoformat(entry["call_closes_at"]) == end
    in_person = CALL | {"online": False, "video_call": False, "location": "Room 1"}
    anna.put(setup_url(booking), json=in_person)
    assert anna.get("/api/overview").json()["upcoming"][0]["video_call"] is False


def available(client: TestClient, booking: int) -> tuple[bool, bool]:
    """`call_available` on the overview and on the session page."""
    entry = client.get("/api/overview").json()["upcoming"][0]
    return entry["call_available"], client.get(setup_url(booking)).json()["call_available"]


def test_join_is_offered_only_where_the_token_is_given(session, db: Session, monkeypatch):
    """Review of #34 by CS 2: the overview and the session page showed "Join" also without Zoom keys
    and to a suspended student, and the click ended in 503 or 403."""
    anna, ben, booking = session
    anna.put(setup_url(booking), json=CALL)
    assert available(anna, booking) == (True, True)
    ben_id = db.get(m.Booking, booking).booker_id
    monkeypatch.setattr(rules, "suspended_students", lambda db, now: {ben_id})
    assert available(ben, booking) == (False, False)
    assert available(anna, booking) == (True, True)
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", "")
    assert available(anna, booking) == (False, False)


def test_no_join_without_the_video_call(session):
    """Second review of #34 by CS 2: a session without the video call offers no "Join", to neither
    student: no setup yet, a meeting link, in person."""
    anna, ben, booking = session
    assert available(anna, booking) == available(ben, booking) == (False, False)
    link = CALL | {"video_call": False, "location": "https://x.ch/m"}
    in_person = CALL | {"online": False, "video_call": False, "location": "Room 1"}
    for setup in (link, in_person):
        assert anna.put(setup_url(booking), json=setup).status_code == 200
        assert available(anna, booking) == available(ben, booking) == (False, False)
    anna.put(setup_url(booking), json=CALL)  # the same session with the call: both may join
    assert available(anna, booking) == available(ben, booking) == (True, True)


def test_tokens_are_limited_per_student(session, db: Session, monkeypatch):
    """Second review of #34 by CS 2: a limit per student on the token route, like in auth.py; every
    request counts, and the partner keeps their own."""
    anna, ben, booking = session
    anna.put(setup_url(booking), json=CALL)
    starts_in(db, booking, 5)
    monkeypatch.setattr(rate_limit.call_tokens_by_student, "limit", 2)
    token = {"accept_notice": True}
    answers = [anna.post(token_url(booking), json=token).status_code for _ in range(3)]
    assert answers == [200, 200, 429]
    assert ben.post(token_url(booking), json=token).status_code == 200
    assert anna.post(token_url(booking), json=token).status_code == 429
