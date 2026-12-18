"""FR-21, FR-25: what the server does with the onboarding (CS 2, Debt Ledger D-3).

The steps in the browser (confirm the values, go on to the first slots) are tested with Vitest in
`frontend/src/pages/onboarding.test.tsx` and `confirm.test.tsx`. Here: the CV step saves nothing,
the server keeps exactly what the student confirmed and only creates the profile with the link,
and the onboarding takes no slots.
"""

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.models as m
from app.main import app
from app.services.cv import CvSuggestions, get_cv_extractor
from tests.api.conftest import PROFILE, Outbox, confirm, register

PDF = b"%PDF-1.7\n" + b"x" * 1000


class Suggest:
    """Stands in for the language model: always the same suggestions (FR-20)."""

    def extract(self, pdf: bytes) -> CvSuggestions:
        return CvSuggestions(
            name="Anna Muster",
            programme="MBF",
            semester=5,
            tracks=["investment_banking"],
            languages=["de"],
        )


def suggestions(client: TestClient) -> dict:
    app.dependency_overrides[get_cv_extractor] = lambda: Suggest()
    response = client.post(
        "/api/cv/suggestions", content=PDF, headers={"Content-Type": "application/pdf"}
    )
    assert response.status_code == 200
    return response.json()["suggestions"]


def count(db: Session, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


# --- FR-21: saved only after the student confirmed ------------------------------------------


def test_fr21_the_cv_step_saves_nothing(client: TestClient, db: Session):
    assert suggestions(client)["programme"] == "Master in Banking and Finance (MBF)"
    assert count(db, m.PendingRegistration) == 0
    assert count(db, m.User) == 0
    assert count(db, m.Profile) == 0


def test_fr21_the_server_keeps_what_the_student_sent_and_creates_it_only_with_the_link(
    client: TestClient, outbox: Outbox, db: Session
):
    """The student changed programme, semester, tracks and languages after the CV step.

    The server never sees the suggestions again: what it keeps is what the page sends after
    «Confirm profile». That the page sends the changed values is tested in onboarding.test.tsx.
    """
    suggested = suggestions(client)
    assert suggested["programme"] != PROFILE["programme"]

    assert register(client).status_code == 202
    kept = db.scalar(select(m.PendingRegistration.profile))
    assert kept["programme"] == PROFILE["programme"]
    assert kept["semester"] == PROFILE["semester"]
    assert kept["tracks"] == PROFILE["tracks"]
    assert kept["languages"] == PROFILE["languages"]
    assert count(db, m.Profile) == 0  # not yet: only with the link (FR-2, FR-23)

    assert confirm(client, outbox.last_token()).status_code == 201
    profile = client.get("/api/me").json()["profile"]
    assert profile["programme"] == PROFILE["programme"]
    assert profile["semester"] == PROFILE["semester"]
    assert profile["tracks"] == PROFILE["tracks"]
    assert profile["languages"] == PROFILE["languages"]


# --- FR-25: no slots in the onboarding ------------------------------------------------------


def test_fr25_the_onboarding_profile_takes_no_slots(client: TestClient):
    slot = {"starts_at": "2027-01-15T10:00:00+01:00", "format": "online"}
    response = register(client, profile=PROFILE | {"slots": [slot]})
    assert response.status_code == 422  # ProfileIn forbids fields it does not know


def test_fr25_slots_sent_with_the_registration_are_not_created(
    client: TestClient, outbox: Outbox, db: Session
):
    slot = {"starts_at": "2027-01-15T10:00:00+01:00", "format": "online"}
    assert register(client, slots=[slot]).status_code == 202  # next to the profile: ignored
    assert confirm(client, outbox.last_token()).status_code == 201
    assert count(db, m.User) == 1
    assert count(db, m.Slot) == 0  # the student publishes the first slots afterwards (FR-4)
