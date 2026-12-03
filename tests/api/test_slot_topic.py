"""#49 (weekly of 2.12.2026): a slot is for one track of its owner's profile and for some of the
profile's languages; the search compares these instead of the profile's (CS 1; BWL 1 compares them
in domain/matching.py, #56, PR #65)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

import app.models as m
from app import repositories
from app.main import app
from domain.types import Track
from tests.api.conftest import PROFILE, Outbox, sign_up

SEARCH = {"track": "consulting", "format": "case_study", "languages": "de"}


def in_days(days: int, hour: int = 13) -> datetime:
    day = datetime.now(UTC) + timedelta(days=days)
    return day.replace(hour=hour, minute=0, second=0, microsecond=0)


def body(days: int, **topic) -> dict:
    start = in_days(days).isoformat()
    return {"start": start, "format": "case_study", "duration_minutes": 90, "online": True} | topic


def publish(client: TestClient, days: int, **topic) -> dict:
    response = client.post("/api/slots", json=body(days, **topic))
    assert response.status_code == 201, response.text
    return response.json()


def found(client: TestClient, **criteria) -> list[tuple[str, int]]:
    """(name, slot id) of every slot in the search result."""
    response = client.get("/api/search", params=SEARCH | criteria)
    assert response.status_code == 200, response.text
    return [(m["person"]["name"], s["id"]) for m in response.json()["matches"] for s in m["slots"]]


def student(outbox: Outbox, name: str, **profile) -> TestClient:
    other = TestClient(app)
    email = name.lower().replace(" ", ".") + "@student.unisg.ch"
    sign_up(other, outbox, email, name=name, **profile)
    return other


@pytest.fixture
def anna(client: TestClient, outbox: Outbox) -> TestClient:
    """Searches and books; the test profile: consulting, German and English."""
    sign_up(client, outbox)
    return client


def test_49_left_out_the_only_track_and_all_languages_of_the_profile(anna: TestClient):
    """As the form preselects them: one track in the profile, all its languages."""
    slot = publish(anna, 2)
    assert (slot["track"], slot["languages"]) == ("consulting", ["de", "en"])
    mine = anna.get("/api/slots/mine").json()
    assert [(s["track"], s["languages"]) for s in mine] == [("consulting", ["de", "en"])]


def test_49_with_several_tracks_the_slot_needs_one(anna: TestClient, outbox: Outbox):
    eva = student(outbox, "Eva Egli", tracks=["law", "consulting"])
    response = eva.post("/api/slots", json=body(2))
    assert response.status_code == 422
    assert response.json()["detail"] == "Choose the track this slot is for."
    assert publish(eva, 2, track="law")["track"] == "law"


@pytest.mark.parametrize(
    ("topic", "detail"),
    [
        ({"track": "law"}, "Choose one of the tracks in your profile."),
        ({"languages": ["fr"]}, "Choose languages from your profile."),
        ({"languages": ["de", "fr"]}, "Choose languages from your profile."),
    ],
)
def test_49_track_and_languages_come_from_the_profile(anna: TestClient, topic: dict, detail: str):
    response = anna.post("/api/slots", json=body(2, **topic))
    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert anna.get("/api/slots/mine").json() == []


def test_49_a_slot_has_at_least_one_language_and_each_once(anna: TestClient):
    assert anna.post("/api/slots", json=body(2, languages=[])).status_code == 422
    assert publish(anna, 2, languages=["en", "en"])["languages"] == ["en"]


def test_49_the_search_compares_the_slot_not_the_profile(anna: TestClient, outbox: Outbox):
    """Eva prepares for law and consulting in German and English. Her law slot is not found for
    consulting, her English consulting slot not for German, though her profile has both."""
    eva = student(outbox, "Eva Egli", tracks=["law", "consulting"])
    law = publish(eva, 2, track="law")["id"]
    english = publish(eva, 3, track="consulting", languages=["en"])["id"]
    both = publish(eva, 4, track="consulting")["id"]
    assert found(anna) == [("Eva Egli", both)]
    assert found(anna, languages="en") == [("Eva Egli", english), ("Eva Egli", both)]
    assert found(anna, track="law") == [("Eva Egli", law)]
    slot = anna.get("/api/search", params=SEARCH | {"languages": "en"}).json()["matches"][0]
    assert [(s["track"], s["languages"]) for s in slot["slots"]] == [
        ("consulting", ["en"]),
        ("consulting", ["de", "en"]),
    ]


def test_49_the_earliest_fitting_slot_orders_the_search(anna: TestClient, outbox: Outbox):
    """Ben's law slot comes before Carla's consulting slot, but only fitting slots count."""
    ben = student(outbox, "Ben Beispiel", tracks=["law", "consulting"])
    publish(ben, 2, track="law")
    later = publish(ben, 5, track="consulting")["id"]
    carla = publish(student(outbox, "Carla Costa"), 3)["id"]
    assert found(anna) == [("Carla Costa", carla), ("Ben Beispiel", later)]


def test_49_slots_from_before_are_found_by_the_profile(
    anna: TestClient, outbox: Outbox, db: Session
):
    """The migration leaves the track empty when the profile has several: such a slot is found
    for each of them and for each language of the profile, as before #49."""
    eva = student(outbox, "Eva Egli", tracks=["law", "consulting"])
    old = publish(eva, 2, track="law")["id"]
    db.execute(update(m.Slot).where(m.Slot.id == old).values(track=None, languages=[]))
    db.commit()
    for criteria in ({}, {"track": "law"}, {"languages": "en"}):
        assert found(anna, **criteria) == [("Eva Egli", old)]
    assert found(anna, track="private_equity") == []


def test_56_the_slot_decides_also_after_its_track_and_language_left_the_profile(
    anna: TestClient, outbox: Outbox
):
    """Decision CS 1 (review of #65): only the slot decides. Eva publishes a law slot in English,
    then takes law and English out of her profile. The slot is still found for law in English,
    and her profile does not bring it up for consulting in German."""
    eva = student(outbox, "Eva Egli", tracks=["law", "consulting"])
    law = publish(eva, 2, track="law", languages=["en"])["id"]
    changed = PROFILE | {"name": "Eva Egli", "tracks": ["consulting"], "languages": ["de"]}
    response = eva.put("/api/me/profile", json=changed)
    assert response.status_code == 200, response.text
    assert found(anna, track="law", languages="en") == [("Eva Egli", law)]
    assert found(anna) == []


def test_56_the_domain_slot_carries_track_and_languages(
    client: TestClient, outbox: Outbox, db: Session
):
    """Review of #65: to_domain_slot passes the slot's track and languages on to BWL 1's
    find_partners, otherwise every slot would count as one from before #49. The track as a Track
    (a text never equals one), the languages as a frozenset (the frozen Slot stays hashable); a
    slot from before #49 gets None and an empty set."""
    eva = student(outbox, "Eva Egli", tracks=["law", "consulting"])
    new = publish(eva, 2, track="law", languages=["en"])["id"]
    old = publish(eva, 3, track="consulting")["id"]
    db.execute(update(m.Slot).where(m.Slot.id == old).values(track=None, languages=[]))
    db.commit()
    db.expire_all()
    slots = [repositories.to_domain_slot(db.get(m.Slot, i), booked=False) for i in (new, old)]
    assert [(s.track, s.languages) for s in slots] == [
        (Track.LAW, frozenset({"en"})),
        (None, frozenset()),
    ]
    assert len(set(slots)) == 2  # hashable


def test_49_overview_and_session_show_the_slots_track_and_languages(
    anna: TestClient, outbox: Outbox
):
    slot = publish(student(outbox, "Ben Beispiel"), 2, languages=["en"])
    booked = anna.post("/api/bookings", json={"slot_id": slot["id"]})
    assert booked.status_code == 201, booked.text
    assert (booked.json()["track"], booked.json()["languages"]) == ("consulting", ["en"])
    session = anna.get("/api/overview").json()["upcoming"][0]
    assert (session["track"], session["languages"]) == ("consulting", ["en"])
    setup = anna.get(f"/api/bookings/{session['id']}/setup").json()
    assert (setup["track"], setup["languages"]) == ("consulting", ["en"])
