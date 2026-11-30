"""Package G (CS 2): a no-show and the video call in the app (ADR-0006), security review round 3."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

import app.models as m
from app.config import get_settings
from app.main import app
from tests.api.conftest import Outbox, sign_up
from tests.api.test_call import CALL, KEY, SECRET, setup_url


@pytest.fixture(autouse=True)
def zoom_keys(monkeypatch):
    """Fake keys, as in test_call.py."""
    monkeypatch.setattr(get_settings(), "zoom_sdk_key", KEY)
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", SECRET)


@pytest.fixture
def session(client: TestClient, outbox: Outbox) -> tuple[TestClient, TestClient, int]:
    """Anna's online slot in three days, booked by Ben (as in test_call.py)."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    start = (datetime.now(UTC) + timedelta(days=3)).replace(minute=0, second=0, microsecond=0)
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = client.post("/api/slots", json=body | {"online": True}).json()
    booking = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()
    return client, ben, booking["id"]


def agree_on_the_call(anna, ben, booking: int) -> None:
    version = anna.put(setup_url(booking), json=CALL).json()["version"]
    assert ben.post(f"{setup_url(booking)}/agree", json={"version": version}).status_code == 200


def started_20_minutes_ago(db: Session, booking: int) -> None:
    slot_id = db.get(m.Booking, booking).slot_id
    start = datetime.now(UTC) - timedelta(minutes=20)
    db.execute(update(m.Slot).values(start=start).where(m.Slot.id == slot_id))
    db.commit()


def test_fr26_no_no_show_when_the_video_call_could_not_run(session, db: Session, monkeypatch):
    """Both agreed on the call in the app, but the Zoom keys are gone: nobody could join, so
    nobody can be reported (ratings.no_show_allowed)."""
    anna, ben, booking = session
    agree_on_the_call(anna, ben, booking)
    monkeypatch.setattr(get_settings(), "zoom_sdk_key", "")  # both, as Settings allows only
    monkeypatch.setattr(get_settings(), "zoom_sdk_secret", "")
    started_20_minutes_ago(db, booking)
    response = ben.post(f"/api/bookings/{booking}/rating", json={"no_show": True})
    assert response.status_code == 422
    assert "video call in Sankt Ready was not available" in response.json()["detail"]
    assert anna.get("/api/blacklist").json()["provisional_until"] is None
    assert db.scalar(select(m.Point)) is None
    (entry,) = ben.get("/api/overview").json()["upcoming"]  # started, not ended: still upcoming
    assert entry["no_show_from"] is None


def test_fr26_a_no_show_with_a_working_video_call_counts(session, db: Session):
    anna, ben, booking = session
    agree_on_the_call(anna, ben, booking)
    started_20_minutes_ago(db, booking)
    assert ben.post(f"/api/bookings/{booking}/rating", json={"no_show": True}).status_code == 201
