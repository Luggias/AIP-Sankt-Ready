"""Package P (CS 2): edit one's own profile after the onboarding. FR-3, FR-3a, FR-3b.

The same rules as in the registration; tiers always come from the firms on the server.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.api.conftest import PROFILE, Outbox, sign_up

URL = "/api/me/profile"
MBF = "Master in Banking and Finance (MBF)"


@pytest.fixture
def anna(client: TestClient, outbox: Outbox) -> TestClient:
    sign_up(client, outbox)
    return client


def test_p_the_whole_profile_can_be_changed(anna: TestClient):
    changed = PROFILE | {
        "programme": MBF,
        "semester": 4,
        "tracks": ["investment_banking"],
        "languages": ["en"],
        "gpa": "5.5+",
        "internship_firms": ["UBS"],
        "target_firms": [],
    }
    response = anna.put(URL, json=changed)
    assert response.status_code == 200, response.text
    profile = anna.get("/api/me").json()["profile"]
    assert profile["programme"] == MBF
    assert profile["semester"] == 4
    assert profile["tracks"] == ["investment_banking"]
    assert profile["languages"] == ["en"]
    assert profile["gpa"] == "5.5+"
    assert profile["internship_firms"] == ["UBS"]
    assert profile["target_firms"] == []
    assert response.json()["profile"] == profile


def test_p_gpa_can_be_removed(anna: TestClient):
    assert anna.put(URL, json=PROFILE | {"gpa": None}).json()["profile"]["gpa"] is None


def test_fr3b_tiers_follow_the_firms_on_the_server(anna: TestClient):
    response = anna.put(URL, json=PROFILE | {"internship_firms": ["McKinsey", "UBS", "Migros"]})
    profile = response.json()["profile"]
    tiers = [profile[f"internships_tier{i}"] for i in (1, 2, 3)]
    assert sum(tiers) == 3
    assert (
        anna.put(URL, json=PROFILE | {"internship_firms": []}).json()["profile"][
            "internships_tier1"
        ]
        == 0
    )


@pytest.mark.parametrize(
    "change",
    [
        {"name": "Anna"},  # FR-3: first and last name
        {"programme": "Underwater Basket Weaving"},  # only from the list
        {"semester": 0},
        {"semester": 21},
        {"tracks": []},
        {"languages": []},
        {"gpa": "6.0"},
        {"internships_tier1": 5},  # FR-3b: never typed in
        {"email": "other@student.unisg.ch"},  # not part of the profile
    ],
)
def test_p_the_same_rules_as_in_the_registration(anna: TestClient, change):
    before = anna.get("/api/me").json()["profile"]
    assert anna.put(URL, json=PROFILE | change).status_code == 422
    assert anna.get("/api/me").json()["profile"] == before  # nothing changed


def test_p_only_the_logged_in_student_changes_their_own_profile(client: TestClient, outbox: Outbox):
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    ben.put(URL, json=PROFILE | {"name": "Ben Beispiel", "semester": 9})
    assert client.get("/api/me").json()["profile"]["semester"] == PROFILE["semester"]
    assert TestClient(app).put(URL, json=PROFILE).status_code == 401  # NFR-1


def test_p_names_are_tidied_like_in_the_registration(anna: TestClient):
    profile = anna.put(URL, json=PROFILE | {"name": "  Anna   Maria  Muster "}).json()["profile"]
    assert profile["name"] == "Anna Maria Muster"


@pytest.mark.parametrize(
    "name",
    ["Anna-Lena O'Brien", "Zoë Müller", "José Ñúñez", "Jürgen Schmidt Jr.", "Ana María", "李 小龍"],
)
def test_32_names_of_any_script_with_accents_are_fine(anna: TestClient, name: str):
    assert anna.put(URL, json=PROFILE | {"name": name}).status_code == 200


@pytest.mark.parametrize(
    "name",
    [
        "Sankt Ready: verify at https://evil.example",  # reads like a line of the app
        "Anna Muster 2",
        "Anna ‮retsuM",  # bidi override
        "Anna <b>Muster</b>",
        "Anna Mú́́ster",  # three accents on one letter
    ],
)
def test_32_names_are_letters_spaces_and_a_few_signs_only(anna: TestClient, name: str):
    """Nachtrag of #32: mails filter names (only visible characters), but visible text such as
    "Sankt Ready: verify at https://…" stood in the subject of others' mails."""
    response = anna.put(URL, json=PROFILE | {"name": name})
    assert response.status_code == 422
    assert "Use only letters, spaces and ' . - in your name." in response.text
