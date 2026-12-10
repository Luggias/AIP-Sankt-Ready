"""Slots, booking and overview (CS 1). FR-4, FR-7, FR-17; NFR-3 on SQLite (Postgres: tests/db)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

import app.models as m
from app.main import app
from tests.api.conftest import Outbox, sign_up

BEN = "ben.beispiel@student.unisg.ch"


def in_days(days: int, hour: int = 13) -> datetime:
    """A quarter-hour start some days ahead, in UTC."""
    day = datetime.now(UTC) + timedelta(days=days)
    return day.replace(hour=hour, minute=0, second=0, microsecond=0)


def open_ids(client: TestClient) -> list[int]:
    """Ids of the slots the student finds with a search that fits the test profile."""
    found = client.get("/api/search?track=consulting&format=technical&languages=de").json()
    return [slot["id"] for match in found["matches"] for slot in match["slots"]]


def publish(
    client: TestClient,
    start: datetime,
    minutes: int = 60,
    online: bool = True,
    fmt: str = "technical",
):
    body = {
        "start": start.isoformat(),
        "format": fmt,
        "duration_minutes": minutes,
        "online": online,
    }
    return client.post("/api/slots", json=body)


@pytest.fixture
def anna(client: TestClient, outbox: Outbox) -> TestClient:
    sign_up(client, outbox)
    return client


@pytest.fixture
def ben(anna: TestClient, outbox: Outbox) -> TestClient:
    """A second student with their own session cookie."""
    other = TestClient(app)
    sign_up(other, outbox, BEN, name="Ben Beispiel")
    return other


# --- FR-4: publish and delete slots --------------------------------------------------------


def test_fr4_publish_and_list_own_slots(anna: TestClient):
    response = publish(anna, in_days(3))
    assert response.status_code == 201, response.text
    mine = anna.get("/api/slots/mine").json()
    assert [(s["format"], s["duration_minutes"], s["booked"]) for s in mine] == [
        ("technical", 60, False)
    ]


@pytest.mark.parametrize(
    ("fmt", "minutes", "ok"),
    [
        ("case_study", 90, True),
        ("case_study", 120, True),  # CS 1, 10.12.2026
        ("case_study", 60, False),
        ("technical", 60, True),
        ("technical", 90, True),
        ("technical", 120, True),  # CS 1, 10.12.2026
        ("technical", 45, False),
        ("personal_fit", 30, True),
        ("personal_fit", 90, True),
    ],
)
def test_fr4_duration_depends_on_the_format(anna: TestClient, fmt: str, minutes: int, ok: bool):
    """Session 2: case study exactly 90 min, technical at least 60, personal fit at least 30."""
    response = publish(anna, in_days(3), minutes, fmt=fmt)
    assert response.status_code == (201 if ok else 422), response.text


def test_a_120_minute_slot_blocks_its_whole_length(anna: TestClient):
    """The longest slot (a case study of 120 minutes, CS 1, 10.12.2026) still clashes in its
    last half hour: the clash check looks back by the longest length (api/slots.py, LONGEST)."""
    assert publish(anna, in_days(5, 13), 120, fmt="case_study").status_code == 201
    late = publish(anna, in_days(5, 13) + timedelta(minutes=105), 60)
    assert late.status_code == 409
    assert "one of your slots" in late.text
    assert publish(anna, in_days(5, 15), 60).status_code == 201  # right after it ends


def test_fr4_a_slot_needs_exactly_one_format(anna: TestClient):
    body = {"start": in_days(3).isoformat(), "duration_minutes": 60, "online": True}
    assert anna.post("/api/slots", json=body).status_code == 422
    two = body | {"format": ["technical", "personal_fit"]}
    assert anna.post("/api/slots", json=two).status_code == 422


def test_fr4_own_list_shows_running_but_not_ended_slots(anna: TestClient, db: Session):
    running = publish(anna, in_days(3), minutes=90).json()
    ended = publish(anna, in_days(4)).json()
    now = datetime.now(UTC)
    for slot_id, start in (
        (running["id"], now - timedelta(minutes=60)),
        (ended["id"], now - timedelta(days=30)),
    ):
        db.execute(update(m.Slot).values(start=start).where(m.Slot.id == slot_id))
    db.commit()
    assert [s["id"] for s in anna.get("/api/slots/mine").json()] == [running["id"]]


@pytest.mark.parametrize(
    ("start", "minutes", "message"),
    [
        (in_days(-1), 60, "in the future"),
        (in_days(120), 60, "next 90 days"),
        (in_days(3).replace(minute=10), 60, "quarter hour"),
        (in_days(3), 50, "technical slot takes 60, 90 or 120 minutes"),
    ],
    ids=["in-the-past", "too-far", "not-quarter-hour", "odd-duration"],
)
def test_fr4_slot_rules(anna: TestClient, start: datetime, minutes: int, message: str):
    response = publish(anna, start, minutes)
    assert response.status_code == 422
    assert message in response.text


def test_fr4_time_without_time_zone_is_rejected(anna: TestClient):
    body = {
        "start": "2026-12-10T14:00:00",
        "format": "technical",
        "duration_minutes": 60,
        "online": True,
    }
    assert anna.post("/api/slots", json=body).status_code == 422


def test_fr4_own_slots_must_not_overlap(anna: TestClient):
    start = in_days(3)
    assert publish(anna, start, 60).status_code == 201
    assert publish(anna, start + timedelta(minutes=30), 60).status_code == 409
    assert publish(anna, start + timedelta(minutes=60), 60).status_code == 201  # back to back


def test_fr4_delete_a_free_slot(anna: TestClient):
    slot = publish(anna, in_days(3)).json()
    assert anna.delete(f"/api/slots/{slot['id']}").status_code == 204
    assert anna.get("/api/slots/mine").json() == []


def test_fr4_a_booked_slot_cannot_be_deleted(anna: TestClient, ben: TestClient):
    slot = publish(anna, in_days(3)).json()
    assert ben.post("/api/bookings", json={"slot_id": slot["id"]}).status_code == 201
    assert anna.delete(f"/api/slots/{slot['id']}").status_code == 409


def test_fr4_only_the_owner_can_delete(anna: TestClient, ben: TestClient):
    slot = publish(anna, in_days(3)).json()
    assert ben.delete(f"/api/slots/{slot['id']}").status_code == 404


# --- FR-7: booking -------------------------------------------------------------------------


def test_fr7_book_a_free_slot_of_someone_else(anna: TestClient, ben: TestClient):
    slot = publish(anna, in_days(3)).json()
    assert open_ids(ben) == [slot["id"]]

    response = ben.post("/api/bookings", json={"slot_id": slot["id"]})
    assert response.status_code == 201, response.text
    assert response.json()["partner"]["name"] == "Anna Muster"
    assert open_ids(ben) == []  # no longer open
    assert anna.get("/api/slots/mine").json()[0]["booked_by"]["name"] == "Ben Beispiel"


def test_fr7_own_slots_are_not_open_and_cannot_be_booked(anna: TestClient):
    slot = publish(anna, in_days(3)).json()
    assert open_ids(anna) == []
    assert anna.post("/api/bookings", json={"slot_id": slot["id"]}).status_code == 409


def test_nfr3_a_booked_slot_cannot_be_booked_again(
    anna: TestClient, ben: TestClient, outbox: Outbox
):
    slot = publish(anna, in_days(3)).json()
    carla = TestClient(app)
    sign_up(carla, outbox, "carla.test@student.unisg.ch", name="Carla Test")
    assert ben.post("/api/bookings", json={"slot_id": slot["id"]}).status_code == 201
    response = carla.post("/api/bookings", json={"slot_id": slot["id"]})
    assert response.status_code == 409
    assert "Someone else booked" in response.json()["detail"]


def test_fr7_a_slot_in_the_past_cannot_be_booked(anna: TestClient, ben: TestClient, db: Session):
    slot = publish(anna, in_days(3)).json()
    db.execute(
        update(m.Slot)
        .values(start=datetime.now(UTC) - timedelta(hours=2))
        .where(m.Slot.id == slot["id"])
    )
    db.commit()
    assert ben.post("/api/bookings", json={"slot_id": slot["id"]}).status_code == 409


def test_fr7_unknown_or_deleted_slot_is_404(anna: TestClient, ben: TestClient):
    slot = publish(anna, in_days(3)).json()
    anna.delete(f"/api/slots/{slot['id']}")
    assert ben.post("/api/bookings", json={"slot_id": slot["id"]}).status_code == 404
    assert ben.post("/api/bookings", json={"slot_id": 999}).status_code == 404


# --- FR-17: overview -----------------------------------------------------------------------


def test_fr17_overview_for_booker_and_owner(anna: TestClient, ben: TestClient, db: Session):
    upcoming = publish(anna, in_days(3)).json()
    earlier = publish(anna, in_days(2)).json()
    for slot in (upcoming, earlier):
        ben.post("/api/bookings", json={"slot_id": slot["id"]})
    # The earlier session has taken place.
    db.execute(
        update(m.Slot)
        .values(start=datetime.now(UTC) - timedelta(days=1))
        .where(m.Slot.id == earlier["id"])
    )
    db.commit()

    for_ben = ben.get("/api/overview").json()
    assert [(b["role"], b["partner"]["name"]) for b in for_ben["upcoming"]] == [
        ("booker", "Anna Muster")
    ]
    assert len(for_ben["past"]) == 1

    for_anna = anna.get("/api/overview").json()
    assert [b["role"] for b in for_anna["upcoming"]] == ["owner"]
    assert for_anna["upcoming"][0]["partner"]["name"] == "Ben Beispiel"
    # What the partner is preparing for, shown in the overview instead of the programme.
    assert for_ben["upcoming"][0]["partner"]["target_firms"] == ["McKinsey", "BCG"]


# --- Review of PR #5 and own test by CS 1 ----------------------------------------------------


def next_quarter_hour() -> datetime:
    now = datetime.now(UTC)
    hour = now.replace(minute=0, second=0, microsecond=0)
    return hour + timedelta(minutes=15 * (now.minute // 15 + 1))


def test_a_slot_can_start_right_away(anna: TestClient, ben: TestClient):
    """CS 1: also just before, e.g. to meet in person or only get the rating."""
    slot = publish(anna, next_quarter_hour(), 30, fmt="personal_fit").json()
    assert ben.post("/api/bookings", json={"slot_id": slot["id"]}).status_code == 201


def test_nobody_books_two_sessions_at_the_same_time(
    anna: TestClient, ben: TestClient, outbox: Outbox
):
    carla = TestClient(app)
    sign_up(carla, outbox, "carla.test@student.unisg.ch", name="Carla Test")
    at_two = publish(anna, in_days(3, 13)).json()
    half_past = publish(carla, in_days(3, 13) + timedelta(minutes=30)).json()
    assert ben.post("/api/bookings", json={"slot_id": at_two["id"]}).status_code == 201
    response = ben.post("/api/bookings", json={"slot_id": half_past["id"]})
    assert response.status_code == 409
    assert "another session at this time" in response.json()["detail"]


def test_own_slot_and_booked_session_must_not_overlap(anna: TestClient, ben: TestClient):
    slot = publish(anna, in_days(3, 13)).json()
    ben.post("/api/bookings", json={"slot_id": slot["id"]})
    # Ben cannot publish a slot during the session he booked ...
    assert publish(ben, in_days(3, 13) + timedelta(minutes=15)).status_code == 409
    # ... and cannot book a slot during one of his own slots.
    own = publish(ben, in_days(5, 13)).json()
    assert own
    other = publish(anna, in_days(5, 13)).json()
    response = ben.post("/api/bookings", json={"slot_id": other["id"]})
    assert response.status_code == 409
    assert "one of your slots" in response.json()["detail"]


def test_fr29_slots_of_suspended_students_are_hidden_and_not_bookable(
    anna: TestClient, ben: TestClient, monkeypatch: pytest.MonkeyPatch
):
    from app.services import rules

    slot = publish(anna, in_days(3)).json()
    anna_id = anna.get("/api/me").json()["id"]
    monkeypatch.setattr(rules, "suspended_students", lambda db, now: {anna_id})
    assert open_ids(ben) == []
    assert ben.post("/api/bookings", json={"slot_id": slot["id"]}).status_code == 409


# --- Own slot in the way: shown in the search, given up in the booking (wish CS 2, 10.12.2026) -


def found(client: TestClient, slot_id: int) -> dict:
    """The free slot as the student's search shows it."""
    result = client.get("/api/search?track=consulting&format=technical&languages=de").json()
    return next(s for match in result["matches"] for s in match["slots"] if s["id"] == slot_id)


def test_the_search_shows_an_own_open_slot_in_the_way(anna: TestClient, ben: TestClient):
    own = publish(ben, in_days(5, 13), 90).json()
    other = publish(anna, in_days(5, 13) + timedelta(minutes=30)).json()
    free = publish(anna, in_days(6, 13)).json()
    clash = found(ben, other["id"])["own_clash"]
    assert clash["replace_slot_id"] == own["id"]
    assert clash["booking_id"] is None
    assert clash["start"].startswith(in_days(5, 13).isoformat()[:16])
    assert found(ben, free["id"])["own_clash"] is None


def test_a_slot_that_only_touches_an_own_slot_is_not_in_the_way(anna: TestClient, ben: TestClient):
    publish(ben, in_days(5, 13)).json()  # 13:00 to 14:00
    after = publish(anna, in_days(5, 14)).json()
    assert found(ben, after["id"])["own_clash"] is None
    assert ben.post("/api/bookings", json={"slot_id": after["id"]}).status_code == 201


def test_booking_gives_up_the_own_open_slot_in_the_same_step(anna: TestClient, ben: TestClient):
    own = publish(ben, in_days(5, 13)).json()
    other = publish(anna, in_days(5, 13)).json()
    response = ben.post(
        "/api/bookings", json={"slot_id": other["id"], "replace_slot_id": own["id"]}
    )
    assert response.status_code == 201
    mine = [s["id"] for s in ben.get("/api/slots/mine").json()]
    assert own["id"] not in mine


def test_a_session_in_the_way_links_it_and_cannot_be_given_up(
    anna: TestClient, ben: TestClient, outbox: Outbox
):
    carla = TestClient(app)
    sign_up(carla, outbox, "carla.test@student.unisg.ch", name="Carla Test")
    own = publish(ben, in_days(5, 13)).json()
    booking = anna.post("/api/bookings", json={"slot_id": own["id"]}).json()  # Anna books Ben
    other = publish(carla, in_days(5, 13) + timedelta(minutes=15)).json()
    clash = found(ben, other["id"])["own_clash"]
    assert clash["booking_id"] == booking["id"]
    assert clash["replace_slot_id"] is None
    response = ben.post(
        "/api/bookings", json={"slot_id": other["id"], "replace_slot_id": own["id"]}
    )
    assert response.status_code == 409
    assert "has changed" in response.json()["detail"]
    assert own["id"] in [s["id"] for s in ben.get("/api/slots/mine").json()]


def test_only_the_own_slot_in_the_way_can_be_given_up(anna: TestClient, ben: TestClient):
    elsewhere = publish(ben, in_days(7, 13)).json()
    annas = publish(anna, in_days(6, 13)).json()
    other = publish(anna, in_days(5, 13)).json()
    for wrong in (elsewhere["id"], annas["id"], 999_999):
        response = ben.post(
            "/api/bookings", json={"slot_id": other["id"], "replace_slot_id": wrong}
        )
        assert response.status_code == 409
        assert "has changed" in response.json()["detail"]
    mine = [s["id"] for s in ben.get("/api/slots/mine").json()]
    assert elsewhere["id"] in mine
    assert annas["id"] in [s["id"] for s in anna.get("/api/slots/mine").json()]


def test_two_own_slots_in_the_way_are_not_given_up(anna: TestClient, ben: TestClient):
    first = publish(ben, in_days(5, 13), 30, fmt="personal_fit").json()
    second = publish(ben, in_days(5, 13) + timedelta(minutes=30), 30, fmt="personal_fit").json()
    other = publish(anna, in_days(5, 13)).json()  # 13:00 to 14:00 covers both
    assert found(ben, other["id"])["own_clash"]["replace_slot_id"] is None
    response = ben.post(
        "/api/bookings", json={"slot_id": other["id"], "replace_slot_id": first["id"]}
    )
    assert response.status_code == 409
    assert "one of your slots" in response.json()["detail"]
    mine = [s["id"] for s in ben.get("/api/slots/mine").json()]
    assert {first["id"], second["id"]} <= set(mine)


def test_a_session_booked_with_someone_else_is_shown_before_an_open_slot(
    anna: TestClient, ben: TestClient, outbox: Outbox
):
    carla = TestClient(app)
    sign_up(carla, outbox, "carla.test@student.unisg.ch", name="Carla Test")
    carlas = publish(carla, in_days(5, 13)).json()
    booking = ben.post("/api/bookings", json={"slot_id": carlas["id"]}).json()  # Ben books Carla
    own = publish(ben, in_days(5, 14)).json()  # and has an open slot right after
    other = publish(anna, in_days(5, 13) + timedelta(minutes=30)).json()  # 13:30 to 14:30
    clash = found(ben, other["id"])["own_clash"]
    assert clash["booking_id"] == booking["id"]
    assert clash["replace_slot_id"] is None
    response = ben.post(
        "/api/bookings", json={"slot_id": other["id"], "replace_slot_id": own["id"]}
    )
    assert response.status_code == 409
    assert "another session at this time" in response.json()["detail"]
    assert own["id"] in [s["id"] for s in ben.get("/api/slots/mine").json()]
