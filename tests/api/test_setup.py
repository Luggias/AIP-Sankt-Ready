"""Session setup (CS 1, package E). FR-11; the agreement part of FR-12 (not the deadline)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

import app.models as m
from app.main import app
from tests.api.conftest import Outbox, sign_up

LINK = "https://unisg.zoom.us/j/123456789"
ONLINE = {"focus": "Market sizing case", "online": True, "location": LINK, "preparation": ""}


@pytest.fixture
def session(client: TestClient, outbox: Outbox) -> tuple[TestClient, TestClient, int]:
    """Anna's slot in three days, booked by Ben. Returns (anna, ben, booking id)."""
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    start = (datetime.now(UTC) + timedelta(days=3)).replace(
        hour=13, minute=0, second=0, microsecond=0
    )
    body = {
        "start": start.isoformat(),
        "format": "technical",
        "duration_minutes": 60,
        "online": False,
    }
    slot = client.post("/api/slots", json=body).json()
    booking = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()
    return client, ben, booking["id"]


def url(booking_id: int, action: str = "") -> str:
    return f"/api/bookings/{booking_id}/setup{action}"


def state(client: TestClient) -> str:
    return client.get("/api/overview").json()["upcoming"][0]["setup"]


def test_fr11_defaults_before_anyone_proposes(session):
    anna, ben, booking = session
    setup = ben.get(url(booking)).json()
    assert (setup["proposed"], setup["online"], setup["partner"]["name"]) == (
        False,
        False,  # from the slot: in person
        "Anna Muster",
    )
    assert state(anna) == state(ben) == "none"


def test_only_the_two_students_see_each_others_address_for_the_teams_invitation(session):
    """Teams button (CS 1): the partner's address is in the setup of the session, nowhere else."""
    anna, ben, booking = session
    assert ben.get(url(booking)).json()["partner_email"] == "anna.muster@student.unisg.ch"
    assert anna.get(url(booking)).json()["partner_email"] == "ben.beispiel@student.unisg.ch"
    # Search for the addresses themselves, not for a key name (review of the Teams button).
    for page in ("/api/overview", "/api/slots/mine"):
        assert "ben.beispiel@" not in anna.get(page).text
        assert "anna.muster@" not in ben.get(page).text


def test_fr11_propose_then_agree(session):
    anna, ben, booking = session
    proposed = anna.put(url(booking), json=ONLINE).json()
    assert (proposed["agreed_by_me"], proposed["agreed_by_partner"]) == (True, False)
    assert (state(anna), state(ben)) == ("partner", "you")
    assert ben.get("/api/overview").json()["upcoming"][0]["online"] is True  # from the setup

    seen = ben.get(url(booking)).json()
    agreed = ben.post(url(booking, "/agree"), json={"version": seen["version"]}).json()
    assert (agreed["agreed_by_me"], agreed["agreed_by_partner"]) == (True, True)
    assert state(anna) == state(ben) == "agreed"


def test_fr12_a_change_resets_the_agreement(session):
    anna, ben, booking = session
    first = anna.put(url(booking), json=ONLINE).json()
    ben.post(url(booking, "/agree"), json={"version": first["version"]})
    changed = ben.put(url(booking), json=ONLINE | {"focus": "Fit questions"}).json()
    assert (changed["agreed_by_me"], changed["agreed_by_partner"]) == (True, False)
    # Anna agrees to what she saw before the change: refused.
    response = anna.post(url(booking, "/agree"), json={"version": first["version"]})
    assert response.status_code == 409
    assert "changed" in response.json()["detail"]
    assert (
        anna.post(url(booking, "/agree"), json={"version": changed["version"]}).status_code == 200
    )
    assert state(anna) == "agreed"


def test_saving_the_same_setup_again_keeps_the_agreements(session):
    anna, ben, booking = session
    first = anna.put(url(booking), json=ONLINE).json()
    ben.post(url(booking, "/agree"), json={"version": first["version"]})
    again = anna.put(url(booking), json=ONLINE).json()
    assert (again["agreed_by_me"], again["agreed_by_partner"]) == (True, True)
    assert again["version"] == first["version"]


def test_saving_twice_does_not_break_a_pending_agreement(session):
    anna, ben, booking = session
    seen = anna.put(url(booking), json=ONLINE).json()
    anna.put(url(booking), json=ONLINE)  # e.g. a second tab or a double click
    assert ben.post(url(booking, "/agree"), json={"version": seen["version"]}).status_code == 200


def test_my_slots_shows_online_or_in_person_from_the_setup(session):
    anna, _, booking = session  # the slot itself is in person
    anna.put(url(booking), json=ONLINE)
    assert [s["online"] for s in anna.get("/api/slots/mine").json()] == [True]


def test_without_link_or_place_nobody_agrees(session):
    anna, ben, booking = session
    draft = anna.put(url(booking), json=ONLINE | {"location": ""}).json()
    ben.put(url(booking), json=ONLINE | {"location": ""})  # the same draft, saved by both
    assert draft["agreed_by_me"] is False
    assert state(anna) == "draft"
    response = ben.post(url(booking, "/agree"), json={"version": draft["version"]})
    assert response.status_code == 409


@pytest.mark.parametrize(
    "location",
    ["javascript:alert(1)", "http://insecure.example", "zoom link follows", "https://a b"],
)
def test_online_needs_an_https_link(session, location: str):
    anna, _, booking = session
    response = anna.put(url(booking), json=ONLINE | {"location": location})
    assert response.status_code == 422


def test_in_person_takes_a_place(session):
    anna, _, booking = session
    body = {
        "online": False,
        "location": "Library, group room 3",
        "focus": "",
        "preparation": "Bring a CV",
    }
    assert anna.put(url(booking), json=body).json()["location"] == "Library, group room 3"


def test_only_the_two_students_see_the_setup(session, outbox: Outbox):
    _, _, booking = session
    carla = TestClient(app)
    sign_up(carla, outbox, "carla.costa@student.unisg.ch", name="Carla Costa")
    assert carla.get(url(booking)).status_code == 404
    assert carla.put(url(booking), json=ONLINE).status_code == 404
    assert carla.get(url(999_999)).status_code == 404


def test_no_changes_after_the_start(session, db: Session):
    anna, _, booking = session
    first = anna.put(url(booking), json=ONLINE).json()
    slot_id = db.get(m.Booking, booking).slot_id
    db.execute(
        update(m.Slot)
        .values(start=datetime.now(UTC) - timedelta(minutes=5))
        .where(m.Slot.id == slot_id)
    )
    db.commit()
    assert anna.put(url(booking), json=ONLINE).status_code == 409
    assert anna.post(url(booking, "/agree"), json={"version": first["version"]}).status_code == 409
    assert anna.get(url(booking)).json()["editable"] is False


def test_setup_needs_a_login(client: TestClient):
    assert client.get(url(1)).status_code == 401
