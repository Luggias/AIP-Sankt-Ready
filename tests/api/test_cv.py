"""FR-19, FR-20, FR-22: CV upload with suggestions for the profile (CS 2).

The language model is replaced by a fake: these tests check what the app does with an answer,
not the model itself. Expected values come from the FRs and docs/onboarding-cv-autofill.md.
"""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import rate_limit
from app.services.cv import (
    MAX_CV_BYTES,
    CvSuggestions,
    CvTooLong,
    CvUnavailable,
    clean,
    get_cv_extractor,
    semester_from_start,
)
from domain.programmes import Level
from domain.zones import ZURICH

START = f"{datetime.now(ZURICH).year - 4}-09"  # four years ago in September
PDF = b"%PDF-1.7\n" + b"x" * 1000  # starts like a PDF; the fake never reads the rest
URL = "/api/cv/suggestions"
HEADERS = {"Content-Type": "application/pdf"}


class FakeExtractor:
    def __init__(
        self, answer: CvSuggestions | None = None, error: bool = False, too_long: bool = False
    ) -> None:
        self.answer = answer or CvSuggestions()
        self.error = error
        self.too_long = too_long
        self.calls: list[bytes] = []

    def extract(self, pdf: bytes) -> CvSuggestions:
        self.calls.append(pdf)
        if self.too_long:
            raise CvTooLong(99_999)
        if self.error:
            raise CvUnavailable("provider down")
        return self.answer


@pytest.fixture
def use_extractor(client: TestClient):
    """Install a fake extractor for one test; None means: no LLM configured."""

    def install(extractor: FakeExtractor | None) -> FakeExtractor | None:
        app.dependency_overrides[get_cv_extractor] = lambda: extractor
        return extractor

    return install


def upload(client: TestClient, body: bytes = PDF, headers: dict[str, str] = HEADERS):
    return client.post(URL, content=body, headers=headers)


GOOD = CvSuggestions(
    name="Anna  Muster",
    programme="Master in Banking and Finance (MBF)",
    semester=3,
    tracks=["investment_banking", "consulting"],
    languages=["DE", "en", "pt"],
    gpa="5.0-5.49",
    internship_firms=["McKinsey & Company", "Migros"],
    target_firms=["UBS"],
)


def test_fr20_valid_values_come_back_as_suggestions(client, use_extractor):
    fake = use_extractor(FakeExtractor(GOOD))
    response = upload(client)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    s = body["suggestions"]
    assert s["name"] == "Anna Muster"
    assert s["programme"] == "Master in Banking and Finance (MBF)"
    assert s["level"] == "master"  # #120
    assert s["semester"] == 3
    assert s["tracks"] == ["investment_banking", "consulting"]
    assert s["languages"] == ["de", "en", "pt"]
    assert s["gpa"] == "5.0-5.49"
    assert s["internship_firms"] == ["McKinsey", "Migros"]  # normalised like the onboarding
    assert s["target_firms"] == ["UBS"]
    assert fake.calls == [PDF]


def test_fr20_the_semester_is_counted_from_the_start_through_the_route(client, use_extractor):
    """Review of PR #15 by CS 1: the way from the extractor to clean, with today's real date. A
    start four years ago always gives a semester between 7 and 9, whatever the date."""
    use_extractor(FakeExtractor(CvSuggestions(programme="MBF", programme_start=START)))
    semester = upload(client).json()["suggestions"]["semester"]
    assert semester == semester_from_start(START, datetime.now(ZURICH).date())
    assert 7 <= semester <= 9


def test_fr20_programme_is_mapped_by_abbreviation(client, use_extractor):
    use_extractor(FakeExtractor(CvSuggestions(programme="MBF")))
    assert upload(client).json()["suggestions"]["programme"] == (
        "Master in Banking and Finance (MBF)"
    )


def test_fr22_values_outside_the_lists_stay_empty(client, use_extractor):
    """The model may invent values; only what the onboarding itself accepts is suggested."""
    use_extractor(
        FakeExtractor(
            CvSuggestions(
                name="Anna",  # FR-3 needs first and last name
                programme="Master of Underwater Basket Weaving",
                semester=42,
                tracks=["astronaut", "law"],
                languages=["english", "fr"],
                gpa="6.0",
            )
        )
    )
    s = upload(client).json()["suggestions"]
    assert s["name"] is None
    assert s["programme"] is None
    assert s["semester"] is None
    assert s["tracks"] == ["law"]
    assert s["languages"] == ["fr"]
    assert s["gpa"] is None


def test_fr22_no_values_means_empty_suggestions(client, use_extractor):
    use_extractor(FakeExtractor(CvSuggestions()))
    body = upload(client).json()
    assert body["status"] == "empty"
    assert body["suggestions"] == {
        "name": None,
        "programme": None,
        "level": None,  # #120
        "semester": None,
        "tracks": [],
        "languages": [],
        "gpa": None,
        "internship_firms": [],
        "target_firms": [],
        "linkedin_url": None,  # #51
    }


def test_fr3b_tier_counts_and_formats_are_never_suggested(client, use_extractor):
    """Tiers come from the firms on the server (FR-3b); formats are not in a CV."""
    use_extractor(FakeExtractor(GOOD))
    s = upload(client).json()["suggestions"]
    assert not any(key.startswith("internships_tier") for key in s)
    assert "formats" not in s


def test_fr19_file_of_more_than_5_mb_is_refused(client, use_extractor):
    fake = use_extractor(FakeExtractor(GOOD))
    exactly = PDF + b"x" * (MAX_CV_BYTES - len(PDF))
    assert upload(client, exactly).status_code == 200
    assert upload(client, exactly + b"x").status_code == 413
    assert len(fake.calls) == 1  # the large file never reached the model


def test_fr22_a_file_that_is_not_a_pdf_is_refused(client, use_extractor):
    fake = use_extractor(FakeExtractor(GOOD))
    assert upload(client, b"PK\x03\x04 a word file").status_code == 415
    assert upload(client, b"").status_code == 415
    assert fake.calls == []


def test_fr22_provider_error_gives_empty_suggestions_not_500(client, use_extractor):
    use_extractor(FakeExtractor(error=True))
    response = upload(client)
    assert response.status_code == 200
    assert response.json()["status"] == "unavailable"
    assert response.json()["suggestions"]["name"] is None


def test_without_llm_key_the_upload_says_unavailable(client, use_extractor):
    use_extractor(None)
    response = upload(client)
    assert response.status_code == 200
    assert response.json()["status"] == "unavailable"


def test_fr18_upload_works_without_login(client, use_extractor):
    """The CV step comes before the account exists (FR-18, FR-19)."""
    use_extractor(FakeExtractor(GOOD))
    client.cookies.clear()
    assert upload(client).status_code == 200


def test_uploads_per_ip_are_rate_limited(client, use_extractor):
    """Every upload costs money at the LLM provider: one IP gets cv_by_ip.limit per hour."""
    fake = use_extractor(FakeExtractor(GOOD))
    limit = rate_limit.cv_by_ip.limit
    for _ in range(limit):
        assert upload(client).status_code == 200
    assert upload(client).status_code == 429
    assert len(fake.calls) == limit


def test_a_lecture_hall_behind_one_ip_can_all_read_their_cv(client, use_extractor):
    """Own /code-review of PR #7: the HSG Wi-Fi leaves through one public IP (see the docstring
    of rate_limit). 30 students trying the onboarding in one lecture must not get 429."""
    use_extractor(FakeExtractor(GOOD))
    assert [upload(client).status_code for _ in range(30)] == [200] * 30


def test_one_ip_cannot_use_up_the_daily_budget_of_everyone(client, use_extractor):
    """Automated security review of PR #7: with 60 per hour, one IP could take all of cv_total
    (200 per day) in a few hours. A daily limit per IP keeps most of the budget for others."""
    use_extractor(FakeExtractor(GOOD))
    ip = "testclient"
    per_day = rate_limit.cv_by_ip_day.limit
    assert per_day < rate_limit.cv_total.limit / 2
    sent = 0
    while sent < per_day:
        rate_limit.cv_by_ip.reset(ip)  # a new hour
        rate_limit.cv_requests_by_ip.reset(ip)
        assert upload(client).status_code == 200
        sent += 1
    rate_limit.cv_by_ip.reset(ip)
    rate_limit.cv_requests_by_ip.reset(ip)
    assert upload(client).status_code == 429


@pytest.mark.parametrize("prefix", [b"\r\n", b"\xef\xbb\xbf", b" " * 1000])
def test_fr19_a_pdf_whose_header_follows_a_few_bytes_is_accepted(client, use_extractor, prefix):
    """Own /code-review of PR #7: PDF readers accept "%PDF-" within the first 1024 bytes."""
    use_extractor(FakeExtractor(GOOD))
    assert upload(client, body=prefix + PDF).status_code == 200


def test_fr22_a_pdf_header_after_1024_bytes_is_refused(client, use_extractor):
    use_extractor(FakeExtractor(GOOD))
    assert upload(client, body=b" " * 1024 + PDF).status_code == 415


def test_a_refused_model_call_counts_against_no_limit():
    """Review of PR #7 by CS 1: when cv_total refused, cv_by_ip and cv_by_ip_day had already
    counted the upload. Now a refused call counts nowhere. Tested on the counting step itself:
    the route's early check usually answers 429 before, so only uploads arriving together reach
    this point with the budget full."""
    from fastapi import HTTPException

    from app.api.cv import _count_model_call

    for _ in range(rate_limit.cv_total.limit):
        rate_limit.cv_total.hit("all")
    with pytest.raises(HTTPException) as refused:
        _count_model_call("10.0.0.1")
    assert refused.value.status_code == 429
    assert len(rate_limit.cv_by_ip) == 0  # nothing left behind for this IP
    assert len(rate_limit.cv_by_ip_day) == 0


def test_simultaneous_uploads_cannot_pass_the_rate_limit(client, use_extractor):
    """Regression (automated security review of PR #7): the limit was checked before reading the
    body and counted only afterwards, so uploads sent at the same moment all passed the check.
    Checking and counting is now one step: of limit + 10 parallel uploads, only limit reach the
    model."""
    import asyncio

    import httpx

    fake = use_extractor(FakeExtractor(GOOD))

    async def send_all() -> list[int]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
            responses = await asyncio.gather(
                *(ac.post(URL, content=PDF, headers=HEADERS) for _ in range(limit + 10))
            )
        return [r.status_code for r in responses]

    limit = rate_limit.cv_by_ip.limit
    codes = asyncio.run(send_all())
    assert len(fake.calls) == limit
    assert sorted(codes) == [200] * limit + [429] * 10


def test_fr19_a_cv_that_is_too_long_is_refused_with_a_message(client, use_extractor):
    """Review of PR #7 by CS 1: cost per upload is capped by the token count of the CV."""
    use_extractor(FakeExtractor(too_long=True))
    response = upload(client)
    assert response.status_code == 413
    assert "shorter" in response.json()["detail"]


def test_rejected_uploads_count_against_a_limit_before_the_body_is_read(client, use_extractor):
    """Review of PR #7 by CS 1: non-PDFs (415) and uploads without a key were never counted, so
    one machine could send 5 MB bodies without end. Every request now counts, before reading."""
    use_extractor(None)
    for _ in range(rate_limit.cv_requests_by_ip.limit):
        assert upload(client, body=b"not a pdf").status_code == 415
    assert upload(client).status_code == 429


def test_cross_site_upload_is_blocked(client, use_extractor):
    use_extractor(FakeExtractor(GOOD))
    response = upload(client, headers=HEADERS | {"Origin": "https://evil.example"})
    assert response.status_code == 403


@pytest.fixture(autouse=True)
def _fresh_limits():
    for limiter in rate_limit.ALL:
        limiter.reset()


def test_35_the_budget_of_the_cv_is_counted_outside_the_event_loop(
    client, use_extractor, monkeypatch
):
    """Third review of PR #35 by CS 2: cv_total is counted in the database, which can wait up to
    5 s for a connection; in the event loop of the async route every request waited with it. Now
    the checks run in a thread, like the call of the model."""
    import asyncio

    from app.services import rate_limit

    in_loop: list[bool] = []

    def where(*args) -> None:
        try:
            asyncio.get_running_loop()
            in_loop.append(True)
        except RuntimeError:
            in_loop.append(False)

    real_blocked, real_try_hit_all = rate_limit.cv_total.blocked, rate_limit.try_hit_all
    monkeypatch.setattr(rate_limit.cv_total, "blocked", lambda key: where() or real_blocked(key))
    monkeypatch.setattr(rate_limit, "try_hit_all", lambda *c: where() or real_try_hit_all(*c))
    use_extractor(FakeExtractor(GOOD))
    assert upload(client).status_code == 200
    assert len(in_loop) >= 2 and not any(in_loop)  # the early checks and the binding one


def test_120_the_cv_step_reads_hsg_programmes_only_so_far():
    """The list of the profile also has ETH and UZH programmes since #120. Here they would make
    this name ambiguous and leave the field empty for an HSG student."""
    found = clean(CvSuggestions(programme="Master in Computer Science"))
    assert (found.programme, found.level) == ("Master in Computer Science (MCS)", Level.MASTER)
