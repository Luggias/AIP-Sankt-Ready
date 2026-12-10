"""#18: the semester of a profile counts on by itself, one more each February and August.

The profile keeps the semester as entered and the HSG semester it was right in
(``semester_term``); the API, the card in the search and the search filter get today's semester.
The clock of the profile (``app.models.profile.utcnow``) is set by the tests; slots and bookings
keep the real time.
"""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

import app.models as m
import app.models.profile as profile_module
from domain import semester as hsg
from tests.api.conftest import PROFILE, Outbox, confirm, register, sign_up
from tests.api.test_search import BASE, names, publish, student

# 31 January, 23:30 in St. Gallen, and an hour later, 1 February, 00:30
LAST_EVENING_OF_AUTUMN = datetime(2027, 1, 31, 22, 30, tzinfo=UTC)
FIRST_NIGHT_OF_SPRING = datetime(2027, 1, 31, 23, 30, tzinfo=UTC)


@pytest.fixture
def clock(monkeypatch):
    """Set the time the profile counts its semester with: clock(datetime)."""

    def set_to(now: datetime) -> None:
        monkeypatch.setattr(profile_module, "utcnow", lambda: now)

    return set_to


def semester(client: TestClient) -> int:
    return client.get("/api/me").json()["profile"]["semester"]


def test_18_the_profile_shows_one_semester_more_from_1_february(
    client: TestClient, outbox: Outbox, clock
):
    clock(LAST_EVENING_OF_AUTUMN)
    sign_up(client, outbox, semester=3)
    assert semester(client) == 3
    clock(FIRST_NIGHT_OF_SPRING)
    assert semester(client) == 4


def test_18_the_search_card_and_filter_use_todays_semester(
    client: TestClient, outbox: Outbox, clock
):
    clock(LAST_EVENING_OF_AUTUMN)
    sign_up(client, outbox)  # the searcher
    publish(student(outbox, "Ben Beispiel", semester=3), 2)
    assert names(client, semester=4) == []
    clock(FIRST_NIGHT_OF_SPRING)
    assert names(client, semester=4) == ["Ben Beispiel"]
    person = client.get("/api/search", params=BASE).json()["matches"][0]["person"]
    assert person["semester"] == 4


def test_18_a_profile_saved_again_counts_from_then(
    client: TestClient, outbox: Outbox, db: Session, clock
):
    """Saving the profile page (also with a semester from a newer CV) sets the semester as of
    today: it is not counted twice."""
    clock(datetime(2026, 12, 10, 12, tzinfo=UTC))
    student_id = sign_up(client, outbox, semester=3)["id"]
    clock(datetime(2027, 3, 1, 12, tzinfo=UTC))
    assert semester(client) == 4
    response = client.put("/api/me/profile", json=PROFILE | {"semester": 4})
    assert response.status_code == 200, response.text
    assert response.json()["profile"]["semester"] == 4
    saved = db.get(m.Profile, student_id)
    assert (saved.semester_entered, saved.semester_term) == (4, hsg.term(2027, 3))
    clock(datetime(2027, 8, 1, 12, tzinfo=UTC))
    assert semester(client) == 5  # one more for the autumn semester, not two


def test_18_the_semester_counts_from_the_registration_not_the_confirmation(
    client: TestClient, outbox: Outbox, db: Session, clock
):
    """Registered on the last evening of the autumn semester, confirmed the next morning: the
    semester was entered in autumn, so it is one more in spring."""
    assert register(client, profile=PROFILE | {"semester": 3}).status_code == 202
    db.execute(
        update(m.PendingRegistration).values(created_at=datetime(2027, 1, 31, 22, tzinfo=UTC))
    )
    db.commit()
    clock(datetime(2027, 2, 1, 7, tzinfo=UTC))
    assert confirm(client, outbox.last_token()).status_code == 201
    assert semester(client) == 4


def test_18_a_page_opened_before_1_february_keeps_counting(
    client: TestClient, outbox: Outbox, db: Session, clock
):
    """Review of #88 by CS 2: the page was opened on 31 January and shows 3; after midnight the
    student only changes the name. The page leaves the semester out, so the profile does not
    stay one semester behind for good."""
    clock(LAST_EVENING_OF_AUTUMN)
    student_id = sign_up(client, outbox, semester=3)["id"]
    clock(FIRST_NIGHT_OF_SPRING)
    without_semester = {k: v for k, v in PROFILE.items() if k != "semester"}
    response = client.put("/api/me/profile", json=without_semester | {"name": "Anna Neuname"})
    assert response.status_code == 200, response.text
    assert response.json()["profile"]["semester"] == 4
    assert response.json()["profile"]["name"] == "Anna Neuname"
    saved = db.get(m.Profile, student_id)
    assert (saved.semester_entered, saved.semester_term) == (3, hsg.term(2027, 1))
    clock(datetime(2027, 8, 1, 12, tzinfo=UTC))
    assert semester(client) == 5


@pytest.mark.parametrize("value", [hsg.FIRST - 1, hsg.LAST + 1])
def test_18_the_page_takes_a_semester_from_1_to_20_only(
    client: TestClient, outbox: Outbox, value: int
):
    sign_up(client, outbox, semester=3)
    response = client.put("/api/me/profile", json=PROFILE | {"semester": value})
    assert response.status_code == 422
    assert semester(client) == 3
