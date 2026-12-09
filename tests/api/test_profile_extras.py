"""#51 (CS 2): LinkedIn link, the text to the track "Other", and the card in the search.

The card shows more than a student sees of another one elsewhere (GPA, internships per tier,
LinkedIn, semester); only the search returns it (schemas.PersonCardOut), the other answers keep
PersonOut.
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.models as m
from app.schemas import NOT_A_TRACK_NAME, ProfileOut
from app.services import linkedin, names, rate_limit
from app.services.cv import CvSuggestions, clean
from tests.api.conftest import PROFILE, Outbox, sign_up
from tests.api.test_search import BASE, publish, student

URL = "/api/me/profile"
CARD_ONLY = {
    "semester",
    "gpa",
    "internships_tier1",
    "internships_tier2",
    "internships_tier3",
    "linkedin_url",
}


@pytest.fixture
def anna(client: TestClient, outbox: Outbox) -> TestClient:
    sign_up(client, outbox)
    return client


# --- LinkedIn -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "typed",
    [
        "https://www.linkedin.com/in/anna-muster",
        "https://ch.linkedin.com/in/anna-muster/",
        "http://de.linkedin.com/in/anna-muster",
        "linkedin.com/in/anna-muster",
        "www.linkedin.com/in/anna-muster?utm_source=share&utm_medium=member_ios",
        "https://uk.LinkedIn.com/in/anna-muster#about",
        "  https://www.linkedin.com/in/anna-muster  ",
        # "://" in the query is no scheme (review of #68)
        "linkedin.com/in/anna-muster?u=https://x",
    ],
)
def test_51_a_linkedin_link_is_kept_in_one_form(typed: str):
    assert linkedin.normalize(typed) == "https://www.linkedin.com/in/anna-muster"


def test_51_a_percent_encoded_name_is_kept():
    link = "https://www.linkedin.com/in/j%C3%BCrg-m%C3%BCller-12ab34"
    assert linkedin.normalize(link) == link
    # pasted with its letters, or with /IN/ (code review #51)
    assert linkedin.normalize("linkedin.com/in/jürg-müller-12ab34") == link
    assert linkedin.normalize("https://www.linkedin.com/IN/anna-muster") == (
        "https://www.linkedin.com/in/anna-muster"
    )


def test_51_the_longest_stored_link_is_accepted_again():
    # 50 letters beyond ASCII (two %XX each): 328 characters once stored, and a later save
    # sends those 328 back (#68 review)
    stored = linkedin.normalize("linkedin.com/in/" + "ü" * 50)
    assert stored is not None and len(stored) == 328
    assert linkedin.normalize(stored) == stored


def test_51_half_a_utf16_pair_is_refused_not_an_error():
    assert linkedin.normalize("linkedin.com/in/anna\ud800muster") is None
    assert linkedin.normalize("linkedin.com/in/anna-muster?x=\udc00") is None


@pytest.mark.parametrize(
    "typed",
    [
        "https://evil.ch/in/anna-muster",
        "https://linkedin.com.evil.ch/in/anna-muster",
        "https://evil.ch/linkedin.com/in/anna-muster",
        "https://www.linkedin.com@evil.ch/in/anna-muster",
        "https://user:pw@www.linkedin.com/in/anna-muster",
        "https://www.linkedin.com:8443/in/anna-muster",
        "https://www.linkedin.com:x/in/anna-muster",
        "https://www.linkedin.com/company/ubs",
        "https://www.linkedin.com/in/anna-muster/details/experience",
        "https://www.linkedin.com/in/ab",
        "https://www.linkedin.com/in/anna<script>",
        "https://www.linkedin.com/in/anna%zz",
        "https://www.linkedin.com/in/anna muster",
        "javascript:alert(1)//linkedin.com/in/anna",
        "ftp://www.linkedin.com/in/anna-muster",
        "javascript://www.linkedin.com/in/anna-muster",
        "https://www.www.linkedin.com/in/anna-muster",
        "https://www.linkedin.com/in/" + "a" * 300,
        "",
    ],
)
def test_51_anything_but_a_linkedin_profile_is_refused(typed: str):
    assert linkedin.normalize(typed) is None


def test_51_the_profile_stores_the_link_in_its_one_form(anna: TestClient):
    response = anna.put(URL, json=PROFILE | {"linkedin_url": "ch.linkedin.com/in/anna-muster/"})
    assert response.status_code == 200, response.text
    assert response.json()["profile"]["linkedin_url"] == "https://www.linkedin.com/in/anna-muster"
    removed = anna.put(URL, json=PROFILE | {"linkedin_url": " "})  # empty removes it
    assert removed.json()["profile"]["linkedin_url"] is None


def test_51_a_link_to_another_site_is_refused(anna: TestClient):
    response = anna.put(URL, json=PROFILE | {"linkedin_url": "https://evil.ch/in/anna-muster"})
    assert response.status_code == 422
    assert "LinkedIn profile" in response.text


# --- "Other" --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text", ["Marketing", "M&A", "Tech/Product", "Web3", "Asset Management", "M&A 2027", "Big4"]
)
def test_51_the_text_to_other_allows_digits_ampersand_and_slash(text: str):
    assert names.is_a_track_name(text)


@pytest.mark.parametrize(
    "text", ["evil.ch", "see https://x", "a:b", "Ｍarketing", "x​y", "50%", "a@b"]
)
def test_51_the_text_to_other_makes_no_link(text: str):
    assert not names.is_a_track_name(text)


@pytest.mark.parametrize(
    "text",
    [
        "WhatsApp 0791234567",
        "Code 123456",
        "Call 079 123 45 67",
        "1",
        "2027",
        "&&&",
        "///",
        "1 & 2",
    ],
)
def test_51_the_text_to_other_holds_no_number_and_has_a_letter(text: str):
    """Review CS 1 of #68: at most 4 digits (in the whole text: groups too), a letter."""
    assert not names.is_a_track_name(text)


def test_51_other_needs_its_text_and_shows_it(anna: TestClient):
    body = PROFILE | {"tracks": ["consulting", "other"]}
    assert anna.put(URL, json=body).status_code == 422
    assert anna.put(URL, json=body | {"other_track": "  "}).status_code == 422
    response = anna.put(URL, json=body | {"other_track": "  M&A   Advisory "})
    assert response.status_code == 200, response.text
    assert response.json()["profile"]["other_track"] == "M&A Advisory"


def test_51_a_text_to_other_with_a_link_is_refused(anna: TestClient):
    body = PROFILE | {"tracks": ["other"], "other_track": "sankt-ready.evil.ch"}
    response = anna.put(URL, json=body)
    assert response.status_code == 422
    assert NOT_A_TRACK_NAME in response.text
    too_long = anna.put(URL, json=body | {"other_track": "a" * 41})
    assert too_long.status_code == 422
    # 40 characters that NFC makes 80 ("क़" is two code points): the column holds 40 (code review)
    assert anna.put(URL, json=body | {"other_track": "\u0958" * 40}).status_code == 422


def test_51_a_name_that_nfc_makes_too_long_is_refused(anna: TestClient):
    """Found in the review of #51: the name had the same gap as the text to «Other»."""
    name = "Ab " + "\u0958" * 60 + " Cd"  # 66 characters, 126 after NFC; the column holds 120
    response = anna.put(URL, json=PROFILE | {"name": name})
    assert response.status_code == 422
    assert "at most 120 characters" in response.text
    fits = "Ab " + "\u0958" * 50 + " Cd"  # 106 after NFC
    assert anna.put(URL, json=PROFILE | {"name": fits}).status_code == 200


def test_51_who_drops_other_loses_the_text(anna: TestClient):
    anna.put(URL, json=PROFILE | {"tracks": ["other"], "other_track": "Marketing"})
    response = anna.put(URL, json=PROFILE | {"tracks": ["law"], "other_track": "Marketing"})
    assert response.json()["profile"]["other_track"] is None


def test_51_the_registration_takes_both(client: TestClient, outbox: Outbox, db: Session):
    sign_up(
        client,
        outbox,
        tracks=["other"],
        other_track="Marketing",
        linkedin_url="linkedin.com/in/anna-muster",
    )
    profile = client.get("/api/me").json()["profile"]
    assert profile["other_track"] == "Marketing"
    assert profile["linkedin_url"] == "https://www.linkedin.com/in/anna-muster"


def test_51_a_stored_profile_loads_even_if_a_rule_gets_stricter():
    """ProfileOut checks neither the text nor the link (code review #51): a stricter rule later
    must not lock anyone out of /api/me."""
    stored = PROFILE | {"tracks": ["other"], "other_track": "a.b", "linkedin_url": "x"}
    assert ProfileOut.model_validate(stored).other_track == "a.b"


def test_51_an_older_profile_with_other_but_no_text_still_loads(anna: TestClient, db: Session):
    """Profiles from before #51 have "Other" without the text; they must still load, and the
    text is asked for when they are saved next."""
    profile = db.query(m.Profile).one()
    profile.tracks = ["other"]
    db.commit()
    assert anna.get("/api/me").status_code == 200
    assert ProfileOut.model_validate(profile).other_track is None
    assert anna.put(URL, json=PROFILE | {"tracks": ["other"]}).status_code == 422


# --- The card in the search -----------------------------------------------------------------


def test_51_the_search_shows_the_card(anna: TestClient, outbox: Outbox):
    ben = student(
        outbox,
        "Ben Beispiel",
        tracks=["consulting", "other"],
        other_track="Marketing",
        linkedin_url="https://ch.linkedin.com/in/ben-beispiel",
        gpa="5.5+",
        semester=5,
    )
    publish(ben, 2, track="consulting")  # two tracks: the slot names one (#49)
    person = anna.get("/api/search", params=BASE).json()["matches"][0]["person"]
    assert person["other_track"] == "Marketing"
    assert person["linkedin_url"] == "https://www.linkedin.com/in/ben-beispiel"
    assert person["gpa"] == "5.5+"
    assert person["semester"] == 5
    # counts per tier, never the firms
    tiers = [person[f"internships_tier{i}"] for i in (1, 2, 3)]
    assert sum(tiers) == 3
    assert "internship_firms" not in person


def test_68_the_search_has_a_limit_per_person(
    anna: TestClient, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """Review CS 1 of #68: no table of all cards by script. Counted per person, not per IP."""
    monkeypatch.setattr(rate_limit.searches_by_student, "limit", 2)
    ben = student(outbox, "Ben Beispiel")
    for _ in range(2):
        assert anna.get("/api/search", params=BASE).status_code == 200
    refused = anna.get("/api/search", params=BASE)
    assert refused.status_code == 429
    assert "Too many searches" in refused.text
    assert ben.get("/api/search", params=BASE).status_code == 200  # Ben has his own count


def test_partners_see_the_card_of_the_search(anna: TestClient, outbox: Outbox):
    """UI review of CS 2 (decision Lukas, 8.12.2026): the partner's name opens the card of «Book
    a slot» in the overview, on the session page and on one's own slots, so these answers carry
    it (until then only the search did, #51)."""
    ben = student(outbox, "Ben Beispiel", linkedin_url="linkedin.com/in/ben-beispiel")
    slot = publish(ben, 2)
    booked = anna.post("/api/bookings", json={"slot_id": slot})
    assert booked.status_code == 201

    booker = ben.get("/api/slots/mine").json()[0]["booked_by"]
    partner = anna.get("/api/overview").json()["upcoming"][0]["partner"]
    setup = anna.get(f"/api/bookings/{booked.json()['id']}/setup").json()["partner"]
    for person in (booked.json()["partner"], booker, partner, setup):
        assert person.keys() >= CARD_ONLY, person
        assert "other_track" in person
    assert (
        partner["linkedin_url"]
        == setup["linkedin_url"]
        == "https://www.linkedin.com/in/ben-beispiel"
    )


def test_75_after_the_session_the_partner_has_no_card(
    anna: TestClient, outbox: Outbox, db: Session
):
    """Review of #75 by CS 1 (decision 8.12.2026): the card helps to prepare, so it comes only
    while the session lies ahead; after its end, or once one of the two ended it early (#54), the
    overview and the session page show the name only, which also keeps the CV out of the rating."""
    ben = student(outbox, "Ben Beispiel", linkedin_url="linkedin.com/in/ben-beispiel")
    over = anna.post("/api/bookings", json={"slot_id": publish(ben, 2)}).json()["id"]
    early = anna.post("/api/bookings", json={"slot_id": publish(ben, 3)}).json()["id"]
    db.get(m.Slot, db.get(m.Booking, over).slot_id).start = datetime.now(UTC) - timedelta(hours=2)
    db.get(m.Booking, early).ended_at = datetime.now(UTC)
    db.commit()

    got = anna.get("/api/overview").json()
    assert {e["id"] for e in got["past"]} == {over, early}
    for booking in (over, early):
        (entry,) = [e for e in got["past"] if e["id"] == booking]
        setup = anna.get(f"/api/bookings/{booking}/setup").json()
        for person in (entry["partner"], setup["partner"]):
            assert person["name"] == "Ben Beispiel"
            assert not person.keys() & CARD_ONLY, person
    # Ben's own slots: the early one is still listed until its planned end, without the card
    mine = {s["id"]: s["booked_by"] for s in ben.get("/api/slots/mine").json()}
    (booker,) = [p for p in mine.values() if p]
    assert booker["name"] == "Anna Muster" and not booker.keys() & CARD_ONLY


# --- CV -------------------------------------------------------------------------------------


def test_51_the_cv_suggests_the_linkedin_link_only_if_it_is_one():
    today = date(2026, 12, 7)
    found = clean(CvSuggestions(linkedin_url="linkedin.com/in/anna-muster"), today)
    assert found.linkedin_url == "https://www.linkedin.com/in/anna-muster"
    assert clean(CvSuggestions(linkedin_url="https://evil.ch/in/x"), today).linkedin_url is None
    assert clean(CvSuggestions(), today).linkedin_url is None
