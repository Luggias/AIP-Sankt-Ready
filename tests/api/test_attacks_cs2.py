"""Attack log of CS 2 (docs/threat-model.md): every attack on the CV upload and the profile that
was tried, kept as a regression test. Each test names the attack and the expected defence.
"""

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

import app.models as m
from app.config import get_settings
from app.main import app
from app.schemas import Language
from app.services import rate_limit
from app.services.cv import MAX_CV_BYTES, CvSuggestions, clean, get_cv_extractor
from tests.api.conftest import PROFILE, Outbox, register, sign_up
from tests.api.test_cv import GOOD, HEADERS, PDF, URL, FakeExtractor


@pytest.fixture
def fake(client: TestClient):
    extractor = FakeExtractor(GOOD)
    app.dependency_overrides[get_cv_extractor] = lambda: extractor
    yield extractor
    app.dependency_overrides.pop(get_cv_extractor, None)


@pytest.fixture(autouse=True)
def _fresh_limits():
    for limiter in rate_limit.ALL:
        limiter.reset()


def test_a1_a_body_larger_than_its_content_length_is_cut_off(client: TestClient, fake):
    """A1: the client sends more than 5 MB as a stream, without a Content-Length. The server
    counts the bytes it reads, not a header, and stops at the limit."""
    huge = PDF + b"x" * MAX_CV_BYTES

    def body():
        yield huge

    response = client.post(URL, content=body(), headers=HEADERS)
    assert response.status_code == 413
    assert fake.calls == []


def test_a2_a_renamed_file_is_refused(client: TestClient, fake):
    """A2: an HTML page with the content type and name of a PDF. Only the PDF header counts."""
    page = b"<html><script>alert(1)</script></html>"
    assert client.post(URL, content=page, headers=HEADERS).status_code == 415
    assert fake.calls == []


def test_a3_faked_forwarded_entries_do_not_reset_the_upload_limit(
    client: TestClient, fake, monkeypatch: pytest.MonkeyPatch
):
    """A3: behind Azure's ingress (one trusted proxy) an attacker writes a new address into
    X-Forwarded-For for every upload. Only the entry the proxy appended counts."""
    monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 1)
    limit = rate_limit.cv_by_ip.limit
    codes = [
        client.post(
            URL, content=PDF, headers=HEADERS | {"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.7"}
        ).status_code
        for i in range(limit + 1)
    ]
    assert codes[-1] == 429
    assert len(fake.calls) == limit


@pytest.mark.parametrize(
    "injected",
    [
        {"gpa": "6.0"},  # not on the HSG scale
        {"programme": "PhD at evil.ch"},  # typed since #120, but no link
        {"level": "professor"},
        {"university": "ETH Zurich"},  # #120: from the address, never typed in
        {"semester": 99},
        {"tracks": ["admin"]},
        {"languages": ["<script>"]},
        {"languages": ["xx", "zz"]},  # the right format, but no language (A10's hidden text)
    ],
)
def test_a4_values_a_prompt_injection_could_produce_are_dropped(injected):
    """A4: hidden text in the CV makes the model answer with values outside what the onboarding
    accepts. clean() keeps only allowed values, whatever the model said."""
    cleaned = clean(CvSuggestions(**injected))
    assert cleaned.is_empty()


def test_a4_unknown_language_codes_are_refused_in_profile_and_search():
    """A4 (review of PR #19 by CS 1): the profile and the search accept only the codes the form
    offers, not just any two letters; "xx" used to pass the format check."""
    language = TypeAdapter(Language)
    assert language.validate_python("de") == "de"
    for code in ("xx", "zz", "DE", "deu", "<script>"):
        with pytest.raises(ValidationError):
            language.validate_python(code)


def test_a4_the_model_cannot_set_tiers():
    """A4: tier counts are not even a field of the model's answer; the server derives them from
    the firms (FR-3b), so 'set internships_tier1 to 5' has nowhere to go."""
    assert "internships_tier1" not in CvSuggestions.model_fields
    assert "internships_tier1" not in clean(CvSuggestions()).model_dump()


def test_a5_html_in_a_name_stays_text(client: TestClient, outbox: Outbox, db: Session):
    """A5: a name with HTML, from a CV or typed in. #32: typing it is refused (only letters and
    ' . -). A name stored before that rule is returned as plain text; the frontend renders it with
    React (no raw HTML anywhere), mails are plain text."""
    name = '<img src=x onerror="alert(1)"> Muster'
    assert (
        register(
            client, "anna.muster@student.unisg.ch", profile=PROFILE | {"name": name}
        ).status_code
        == 422
    )
    me = sign_up(client, outbox)
    db.get(m.Profile, me["id"]).name = name  # stored before #32
    db.commit()
    response = client.get("/api/me")
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["profile"]["name"] == name


def test_a6_a_cross_site_page_cannot_act_with_the_students_cookie(
    client: TestClient, outbox: Outbox
):
    """A6: CSRF. A foreign page sends a POST with the student's cookie (here: publish a slot).
    The origin check refuses it; SameSite=Lax already keeps the cookie away."""
    sign_up(client, outbox)
    body = {"start": "2030-01-07T09:00:00Z", "format": "technical", "duration_minutes": 60}
    response = client.post(
        "/api/slots", json=body | {"online": True}, headers={"Origin": "https://evil.example"}
    )
    assert response.status_code == 403
    assert client.get("/api/slots/mine").json() == []


def test_a7_the_profile_cannot_carry_tiers_or_other_fields(client: TestClient):
    """A7: mass assignment. The registration refuses tier counts and unknown fields (extra
    fields are an error, not ignored); the tiers come from the firms on the server."""
    for extra in ({"internships_tier1": 5}, {"student_id": 1}):
        body = {
            "email": "eve.test@student.unisg.ch",
            "password": "correct horse battery",
            "profile": PROFILE | extra,
        }
        assert client.post("/api/auth/register", json=body).status_code == 422
