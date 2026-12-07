"""Partner search through the API (CS 1). FR-5, FR-6, FR-29.

These tests check the endpoint and the stand-in in app/services/rules.py, which follows the
rules BWL 1 wrote down for find_partners (draft PR #1). Once BWL 1's module is filled in, it
runs instead, and these tests check that it keeps the same meaning.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.models as m
from app.main import app
from app.services import rules
from domain.matching import Criteria
from domain.types import Format, Profile, Slot, Track
from tests.api.conftest import PROFILE, Outbox, sign_up

BASE = {"track": "consulting", "format": "case_study", "languages": "de"}


def in_days(days: int, hour: int = 13) -> datetime:
    day = datetime.now(UTC) + timedelta(days=days)
    return day.replace(hour=hour, minute=0, second=0, microsecond=0)


def publish(client: TestClient, days: int, hour: int = 13, fmt: str = "case_study", **topic) -> int:
    """`topic`: the slot's track and languages (#49); left out, the profile's only track and all
    of its languages."""
    minutes = {"case_study": 90, "technical": 60, "personal_fit": 30}[fmt]
    body = {
        "start": in_days(days, hour).isoformat(),
        "format": fmt,
        "duration_minutes": minutes,
        "online": True,
    } | topic
    response = client.post("/api/slots", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def names(client: TestClient, **criteria) -> list[str]:
    response = client.get("/api/search", params=BASE | criteria)
    assert response.status_code == 200, response.text
    return [match["person"]["name"] for match in response.json()["matches"]]


@pytest.fixture
def searcher(client: TestClient, outbox: Outbox) -> TestClient:
    """Anna searches; the other students below publish slots."""
    sign_up(client, outbox)
    return client


def student(outbox: Outbox, name: str, **profile) -> TestClient:
    other = TestClient(app)
    email = name.lower().replace(" ", ".") + "@student.unisg.ch"
    sign_up(other, outbox, email, name=name, **profile)
    return other


def test_fr5_track_format_and_language_are_required(searcher: TestClient):
    assert searcher.get("/api/search", params={"track": "consulting"}).status_code == 422
    assert searcher.get("/api/search", params=BASE | {"track": "astrology"}).status_code == 422
    assert searcher.get("/api/search", params=BASE | {"colour": "red"}).status_code == 422


def test_fr6_result_lists_free_future_slots_earliest_first(searcher: TestClient, outbox: Outbox):
    ben = student(outbox, "Ben Beispiel")
    later, sooner = publish(ben, 5), publish(ben, 2)
    found = searcher.get("/api/search", params=BASE).json()["matches"]
    assert [m["person"]["name"] for m in found] == ["Ben Beispiel"]
    assert [s["id"] for s in found[0]["slots"]] == [sooner, later]
    assert found[0]["person"]["target_firms"] == ["McKinsey", "BCG"]


def test_fr6_never_oneself_and_only_with_a_free_slot(searcher: TestClient, outbox: Outbox):
    publish(searcher, 2)
    ben = student(outbox, "Ben Beispiel")
    carla = student(outbox, "Carla Costa")
    slot = publish(ben, 3)
    assert carla.post("/api/bookings", json={"slot_id": slot}).status_code == 201
    student(outbox, "Dario Dorn")  # no slot at all
    assert names(searcher) == []


def test_fr6_sorted_by_the_earliest_free_slot(searcher: TestClient, outbox: Outbox):
    publish(student(outbox, "Ben Beispiel"), 4)
    publish(student(outbox, "Carla Costa"), 2)
    assert names(searcher) == ["Carla Costa", "Ben Beispiel"]


def test_fr5_track_format_and_language_must_fit(searcher: TestClient, outbox: Outbox):
    publish(student(outbox, "Ben Beispiel", tracks=["law"]), 2)
    publish(student(outbox, "Carla Costa"), 2, 15, fmt="technical")
    publish(student(outbox, "Dario Dorn", languages=["en"]), 3)
    eva = student(outbox, "Eva Egli", tracks=["law", "consulting"])
    publish(eva, 3, 15, track="consulting")
    publish(eva, 4, 15, track="law")  # #49: a slot is for one track, so one slot per track
    assert names(searcher) == ["Eva Egli"]
    assert names(searcher, track="law") == ["Ben Beispiel", "Eva Egli"]
    assert names(searcher, languages="en") == ["Dario Dorn", "Eva Egli"]  # Ben: only law


def test_fr5_the_format_is_the_slots_not_the_persons(searcher: TestClient, outbox: Outbox):
    """Session 2: a student with slots of several formats is found for each, with only the
    slots of the searched format."""
    ben = student(outbox, "Ben Beispiel")
    case, technical = publish(ben, 2), publish(ben, 3, fmt="technical")
    for fmt, slot_id in (("case_study", case), ("technical", technical)):
        matches = searcher.get("/api/search", params=BASE | {"format": fmt}).json()["matches"]
        assert [(s["id"], s["format"]) for s in matches[0]["slots"]] == [(slot_id, fmt)]
    assert names(searcher, format="personal_fit") == []


def test_fr15_scores_order_students_with_the_same_first_slot():
    """Stand-in for BWL 1 (draft PR #1): same earliest slot -> higher average score first,
    students without scores last, then student id. The app passes no scores yet (BWL 3)."""
    start = in_days(2)
    profiles = [
        Profile(i, "x", 3, frozenset({Track.CONSULTING}), None, {}, frozenset({"de"}))
        for i in (2, 3, 4, 5)
    ]
    slots = [
        Slot(10 + i, i, start, timedelta(minutes=90), Format.CASE, online=True, booked=False)
        for i in (2, 3, 4, 5)
    ]
    criteria = Criteria(Track.CONSULTING, Format.CASE, frozenset({"de"}))
    scores = {2: None, 3: {"a": 3.0, "b": 3.0}, 5: {"a": 4.0, "b": 5.0}}
    found = rules.find_partners(
        1, criteria, profiles, slots, set(), start - timedelta(days=1), scores
    )
    assert [m.profile.student_id for m in found] == [5, 3, 2, 4]
    assert found[0].scores == {"a": 4.0, "b": 5.0}


def test_fr5_optional_filters(searcher: TestClient, outbox: Outbox):
    publish(
        student(
            outbox,
            "Ben Beispiel",
            programme="Master in Banking and Finance (MBF)",
            semester=1,
            gpa="5.5+",
            internship_firms=["Goldman Sachs"],  # tier 1
            target_firms=["Partners Group"],
        ),
        2,
    )
    publish(student(outbox, "Carla Costa", gpa=None, internship_firms=[]), 3)  # semester 3
    publish(student(outbox, "Dario Dorn", semester=5, gpa="<5.0"), 4)

    assert names(searcher, programmes="Master in Banking and Finance (MBF)") == ["Ben Beispiel"]
    assert names(searcher, semester=3) == ["Carla Costa", "Dario Dorn"]  # this or higher
    assert names(searcher, gpa="5.0-5.49") == ["Ben Beispiel"]  # this or better, none fails
    assert names(searcher, tier=1) == ["Ben Beispiel", "Dario Dorn"]  # McKinsey is tier 1
    assert names(searcher, tier=3) == ["Dario Dorn"]  # Start-up XY, Migros
    # Target firms compare like the profile stores them: "mck" is McKinsey.
    assert names(searcher, firm="mck") == ["Carla Costa", "Dario Dorn"]
    assert names(searcher, firm="partners group ag") == ["Ben Beispiel"]


def test_fr5_several_languages_and_programmes_match_if_one_fits(
    searcher: TestClient, outbox: Outbox
):
    publish(student(outbox, "Ben Beispiel", languages=["fr"]), 2)
    publish(student(outbox, "Carla Costa", languages=["it", "en"]), 3)
    publish(student(outbox, "Dario Dorn", programme="Master in Banking and Finance (MBF)"), 4)
    assert names(searcher, languages=["fr", "it"]) == ["Ben Beispiel", "Carla Costa"]
    mbf_or_sim = ["Master in Banking and Finance (MBF)", PROFILE["programme"]]
    everyone = ["de", "fr", "it"]
    assert names(searcher, languages=everyone, programmes=mbf_or_sim[:1]) == ["Dario Dorn"]
    assert names(searcher, languages=everyone, programmes=mbf_or_sim) == [
        "Ben Beispiel",
        "Carla Costa",
        "Dario Dorn",
    ]
    assert (
        searcher.get(
            "/api/search", params={"track": "consulting", "format": "case_study"}
        ).status_code
        == 422
    )


def test_more_results_than_shown_are_flagged(
    searcher: TestClient, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    from app.api import search

    publish(student(outbox, "Ben Beispiel"), 2)
    publish(student(outbox, "Carla Costa"), 3)
    monkeypatch.setattr(search, "MAX_RESULTS", 1)
    found = searcher.get("/api/search", params=BASE).json()
    assert ([m["person"]["name"] for m in found["matches"]], found["truncated"]) == (
        ["Ben Beispiel"],
        True,
    )
    monkeypatch.setattr(search, "MAX_RESULTS", 2)
    assert searcher.get("/api/search", params=BASE).json()["truncated"] is False


def test_fr5_unknown_programme_is_refused(searcher: TestClient):
    response = searcher.get("/api/search", params=BASE | {"programmes": "Astrology"})
    assert response.status_code == 422


def test_fr29_suspended_students_are_not_found(
    searcher: TestClient, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    from app.services import rules

    ben = student(outbox, "Ben Beispiel")
    publish(ben, 2)
    ben_id = ben.get("/api/me").json()["id"]
    monkeypatch.setattr(rules, "suspended_students", lambda db, now: {ben_id})
    assert names(searcher) == []


def test_search_needs_a_login(client: TestClient):
    assert client.get("/api/search", params=BASE).status_code == 401


def test_a_slot_when_my_calendar_is_busy_gets_a_note(
    searcher: TestClient, outbox: Outbox, db: Session
):
    """Idea of CS 2 (review of PR #14), like FR-34 for one's own slots: the searcher sees which
    free slots clash with their connected calendar. Busy times are only known for four weeks."""
    ben = student(outbox, "Ben Beispiel")
    busy_slot, free_slot = publish(ben, 2, 13), publish(ben, 2, 16)
    me = searcher.get("/api/me").json()["id"]
    source = m.CalendarSource(
        student_id=me, url="https://cal.example/me.ics", connected_at=in_days(0)
    )
    db.add(source)
    db.flush()
    db.add(
        m.BusyTime(student_id=me, source_id=source.id, starts=in_days(2, 14), ends=in_days(2, 15))
    )
    db.commit()
    [match] = searcher.get("/api/search", params=BASE).json()["matches"]
    flags = {slot["id"]: slot["calendar_busy"] for slot in match["slots"]}
    assert flags == {busy_slot: True, free_slot: False}  # 13:00-14:30 overlaps 14:00-15:00


def test_35_slots_the_searcher_cannot_book_are_not_found(
    searcher: TestClient, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """#32, review of PR #35 by CS 2: a slot that a limit of api/bookings.py would refuse is not
    offered. Second round: per searcher, since a pair has at most 3 upcoming sessions; with them
    Ben's other slots are gone for this searcher, not for others."""
    from app.api import search

    ben = student(outbox, "Ben Beispiel")
    slots = [publish(ben, 2 + i) for i in range(4)]
    assert names(searcher) == ["Ben Beispiel"]
    for slot in slots[:3]:
        assert searcher.post("/api/bookings", json={"slot_id": slot}).status_code == 201
    assert names(searcher) == []
    carla = student(outbox, "Carla Rossi")
    assert names(carla) == ["Ben Beispiel"]

    ben_id = ben.get("/api/me").json()["id"]
    monkeypatch.setattr(search, "owners_not_bookable", lambda db, student_id, now: {ben_id})
    assert names(carla) == []
