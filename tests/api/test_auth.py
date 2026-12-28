"""Registration, confirmation, login and password reset (CS 1). FR-1, FR-2, FR-23, FR-24."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

import app.models as m
from app.api import auth
from app.db import get_db, utcnow
from app.services import jobs
from tests.api.conftest import PASSWORD, PROFILE, Outbox, confirm, register, sign_up

# --- FR-1: addresses of the universities on the list ------------------------------------


@pytest.mark.parametrize(
    "email",
    [
        "anna@gmail.com",
        "anna@student.unisg.ch.evil.com",
        "anna@student.example.com",
        "anna@alumni.unisg.ch",
        "@student.unisg.ch",
        "anna muster@student.unisg.ch",
        "anna@evil.com@student.unisg.ch",
    ],
)
def test_fr1_registration_needs_an_address_of_a_university(client: TestClient, email: str):
    response = register(client, email)
    assert response.status_code == 422
    assert "your university" in response.text or "before the @" in response.text


def test_fr1_address_is_case_insensitive_and_stored_lower_case(
    client: TestClient, outbox: Outbox, db: Session
):
    sign_up(client, outbox, "Anna.Muster@Student.UNISG.ch")
    assert db.scalar(select(m.User.email)) == "anna.muster@student.unisg.ch"


# --- FR-2, FR-23: account only after the link, profile kept 24 h --------------------------


def test_fr2_no_account_before_the_link_is_clicked(client: TestClient, outbox: Outbox, db: Session):
    assert register(client).status_code == 202
    assert db.scalar(select(m.User)) is None
    assert db.scalar(select(m.PendingRegistration)) is not None
    assert outbox.mails[-1].to == "anna.muster@student.unisg.ch"
    assert "/confirm?token=" in outbox.mails[-1].text


def test_fr23_clicking_the_link_creates_account_with_profile_and_logs_in(
    client: TestClient, outbox: Outbox, db: Session
):
    me = sign_up(client, outbox)
    assert me["email"] == "anna.muster@student.unisg.ch"
    assert me["profile"]["programme"] == PROFILE["programme"]
    assert me["profile"]["target_firms"] == ["McKinsey", "BCG"]  # normalised
    assert db.scalar(select(m.PendingRegistration)) is None
    assert client.get("/api/me").status_code == 200  # session cookie set


def test_fr23_link_works_only_once(client: TestClient, outbox: Outbox):
    sign_up(client, outbox)
    again = confirm(client, outbox.last_token())
    assert again.status_code == 400


def test_fr23_link_expires_after_24_hours(client: TestClient, outbox: Outbox, db: Session):
    register(client)
    db.execute(update(m.PendingRegistration).values(expires_at=utcnow() - timedelta(seconds=1)))
    db.commit()
    response = confirm(client, outbox.last_token())
    assert response.status_code == 400


def test_fr23_tick_deletes_unconfirmed_profiles_after_24_hours(client: TestClient, db: Session):
    register(client)
    assert jobs.delete_expired(db, utcnow() + timedelta(hours=23))["pending_registrations"] == 0
    assert jobs.delete_expired(db, utcnow() + timedelta(hours=25))["pending_registrations"] == 1
    assert db.scalar(select(m.PendingRegistration)) is None


def test_registering_again_replaces_the_first_link(client: TestClient, outbox: Outbox):
    register(client)
    first = outbox.last_token()
    register(client)
    assert confirm(client, first).status_code == 400
    assert confirm(client, outbox.last_token()).status_code == 201


def test_existing_address_gets_a_hint_mail_but_the_same_answer(client: TestClient, outbox: Outbox):
    sign_up(client, outbox)
    response = register(client)
    assert response.status_code == 202  # no hint for an attacker that the account exists
    assert outbox.mails[-1].subject == "You already have a Sankt Ready account"


def test_profile_is_validated(client: TestClient):
    bad = PROFILE | {"tracks": [], "semester": 0, "languages": ["german"]}
    response = register(client, profile=bad)
    assert response.status_code == 422
    fields = {error["loc"][-1] for error in response.json()["detail"]}
    assert {"tracks", "semester"} <= fields


def test_fr3_name_must_be_a_full_name(client: TestClient):
    response = register(client, profile=PROFILE | {"name": "Anna"})
    assert response.status_code == 422
    assert "full name" in response.text


def test_fr3_a_typed_programme_must_not_be_a_link(client: TestClient):
    response = register(client, profile=PROFILE | {"programme": "See evil.ch"})
    assert response.status_code == 422
    assert "for the programme" in response.text


def test_fr3b_tiers_come_from_the_internship_firms(client: TestClient, outbox: Outbox):
    profile = sign_up(client, outbox)["profile"]
    assert profile["internship_firms"] == ["McKinsey", "Start-up XY", "Migros"]
    # McKinsey is tier 1; unknown firms count as tier 3.
    assert (
        profile["internships_tier1"],
        profile["internships_tier2"],
        profile["internships_tier3"],
    ) == (1, 0, 2)


def test_profile_has_no_formats(client: TestClient):
    """Session 2: the format belongs to each slot, the onboarding no longer asks for it."""
    response = register(client, profile=PROFILE | {"formats": ["case_study"]})
    assert response.status_code == 422


def test_fr3b_tier_counts_cannot_be_typed_in(client: TestClient):
    response = register(client, profile=PROFILE | {"internships_tier1": 5})
    assert response.status_code == 422


def test_target_firms_are_optional(client: TestClient, outbox: Outbox):
    profile = {k: v for k, v in PROFILE.items() if k != "target_firms"}
    assert register(client, profile=profile).status_code == 202
    me = confirm(client, outbox.last_token()).json()
    assert me["profile"]["target_firms"] == []


# --- FR-24: password, login, logout, reset ------------------------------------------------


def test_fr24_password_needs_at_least_10_characters(client: TestClient):
    assert register(client, password="123456789").status_code == 422
    assert register(client, password="1234567890").status_code == 202


def test_fr24_login_and_logout(client: TestClient, outbox: Outbox):
    sign_up(client, outbox)
    client.post("/api/auth/logout")
    assert client.get("/api/me").status_code == 401

    response = client.post(
        "/api/auth/login", json={"email": "ANNA.MUSTER@student.unisg.ch", "password": PASSWORD}
    )
    assert response.status_code == 200
    assert client.get("/api/me").json()["profile"]["name"] == "Anna Muster"


def test_fr24_session_cookie_is_http_only_and_same_site(client: TestClient, outbox: Outbox):
    register(client)
    response = confirm(client, outbox.last_token())
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


@pytest.mark.parametrize(
    ("email", "password"),
    [("anna.muster@student.unisg.ch", "wrong password"), ("nobody@student.unisg.ch", PASSWORD)],
)
def test_fr24_wrong_login_gives_the_same_answer(
    client: TestClient, outbox: Outbox, email: str, password: str
):
    sign_up(client, outbox)
    client.post("/api/auth/logout")
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 401
    assert response.json()["detail"] == "E-mail or password is wrong."


def test_login_is_rate_limited_after_5_wrong_passwords(client: TestClient, outbox: Outbox):
    sign_up(client, outbox)
    wrong = {"email": "anna.muster@student.unisg.ch", "password": "wrong password"}
    for _ in range(5):
        assert client.post("/api/auth/login", json=wrong).status_code == 401
    right = wrong | {"password": PASSWORD}
    assert client.post("/api/auth/login", json=right).status_code == 429


@pytest.fixture
def held_during_argon2(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """Per argon2 call in a route: whether one of the request's sessions had a transaction open,
    that is held a connection (and on Postgres maybe a row lock) while argon2 waited for its turn
    (security.MAX_PARALLEL_HASHES). 50 logins at once, each with its connection, would leave the
    15 of the pool to no other request (NFR-7 on Azure); the links held a row lock too (review of
    #108 by CS 2)."""
    sessions: list[Session] = []
    held: list[bool] = []
    inner = client.app.dependency_overrides[get_db]

    def recording_db():
        for session in inner():
            sessions.append(session)
            yield session

    def watching(real):
        def call(*args: str):
            held.append(any(session.in_transaction() for session in sessions))
            return real(*args)

        return call

    client.app.dependency_overrides[get_db] = recording_db
    monkeypatch.setattr(auth, "verify_password", watching(auth.verify_password))
    monkeypatch.setattr(auth, "hash_password", watching(auth.hash_password))
    return held


@pytest.mark.parametrize(
    ("email", "status"), [("anna.muster@student.unisg.ch", 200), ("nobody@student.unisg.ch", 401)]
)
def test_a20_login_holds_no_connection_while_it_waits_for_argon2(
    client: TestClient, outbox: Outbox, held_during_argon2: list[bool], email: str, status: int
):
    sign_up(client, outbox)
    client.post("/api/auth/logout")
    held_during_argon2.clear()
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == status
    assert held_during_argon2 == [False]


@pytest.mark.parametrize(
    ("password", "status"), [(PASSWORD, 201), ("wrong password", 400)], ids=["right", "wrong"]
)
def test_a20_confirming_holds_no_lock_while_it_waits_for_argon2(
    client: TestClient,
    outbox: Outbox,
    db: Session,
    held_during_argon2: list[bool],
    password: str,
    status: int,
):
    register(client)
    held_during_argon2.clear()
    assert confirm(client, outbox.last_token(), password).status_code == status
    assert held_during_argon2 == [False]
    users = db.scalar(select(func.count()).select_from(m.User))
    assert users == (1 if status == 201 else 0)


def test_a20_a_new_password_is_hashed_without_lock_and_only_for_a_valid_link(
    client: TestClient, outbox: Outbox, held_during_argon2: list[bool]
):
    sign_up(client, outbox)
    client.post("/api/auth/password-reset", json={"email": "anna.muster@student.unisg.ch"})
    token = outbox.last_token()
    held_during_argon2.clear()
    made_up = {"token": "made-up-but-long-enough", "password": "another long password"}
    assert client.post("/api/auth/password-reset/confirm", json=made_up).status_code == 400
    assert held_during_argon2 == []  # this route has no rate limit: no argon2 for made-up links
    body = made_up | {"token": token}
    assert client.post("/api/auth/password-reset/confirm", json=body).status_code == 204
    assert held_during_argon2 == [False]
    login = {"email": "anna.muster@student.unisg.ch", "password": "another long password"}
    assert client.post("/api/auth/login", json=login).status_code == 200


def test_fr24_password_reset(client: TestClient, outbox: Outbox):
    sign_up(client, outbox)
    other_device = TestClient(client.app, cookies=client.cookies)

    assert (
        client.post(
            "/api/auth/password-reset", json={"email": "anna.muster@student.unisg.ch"}
        ).status_code
        == 202
    )
    token = outbox.last_token()
    new = "a brand new passphrase"
    assert (
        client.post(
            "/api/auth/password-reset/confirm", json={"token": token, "password": new}
        ).status_code
        == 204
    )

    assert other_device.get("/api/me").status_code == 401  # all sessions ended
    login = {"email": "anna.muster@student.unisg.ch", "password": new}
    assert client.post("/api/auth/login", json=login).status_code == 200
    again = {"token": token, "password": "yet another passphrase"}
    assert client.post("/api/auth/password-reset/confirm", json=again).status_code == 400


def test_fr24_reset_link_expires_after_1_hour(client: TestClient, outbox: Outbox, db: Session):
    sign_up(client, outbox)
    client.post("/api/auth/password-reset", json={"email": "anna.muster@student.unisg.ch"})
    db.execute(update(m.PasswordResetToken).values(expires_at=utcnow() - timedelta(seconds=1)))
    db.commit()
    body = {"token": outbox.last_token(), "password": "a brand new passphrase"}
    assert client.post("/api/auth/password-reset/confirm", json=body).status_code == 400


def test_reset_for_unknown_address_answers_the_same_and_sends_nothing(
    client: TestClient, outbox: Outbox
):
    response = client.post("/api/auth/password-reset", json={"email": "nobody@student.unisg.ch"})
    assert response.status_code == 202
    assert outbox.mails == []


def test_mails_per_address_are_rate_limited(client: TestClient, outbox: Outbox):
    for _ in range(3):
        assert register(client).status_code == 202
    assert register(client).status_code == 429
    assert len(outbox.mails) == 3


# --- Review of PR #3 by CS 2: no account with a stranger's password ------------------------


def test_confirming_needs_the_password_chosen_at_registration(
    client: TestClient, outbox: Outbox, db: Session
):
    """Someone registers Anna's address with their own password. Anna gets the mail and opens
    the link, but she does not know that password, so no account is created."""
    register(client, password="the attackers own password")
    response = client.post(
        "/api/auth/confirm", json={"token": outbox.last_token(), "password": PASSWORD}
    )
    assert response.status_code == 400
    assert "not the password you chose" in response.json()["detail"]
    assert db.scalar(select(m.User)) is None


def test_confirm_mail_says_ignore_if_not_you(client: TestClient, outbox: Outbox):
    register(client)
    assert "Not you? Ignore this e-mail, nothing will be created." in outbox.mails[-1].text


def test_link_is_used_up_after_5_wrong_passwords(client: TestClient, outbox: Outbox, db: Session):
    register(client)
    token = outbox.last_token()
    wrong = {"token": token, "password": "not the password"}
    for _ in range(4):
        assert "not the password" in client.post("/api/auth/confirm", json=wrong).text
    assert client.post("/api/auth/confirm", json=wrong).json()["detail"] == (
        "This link is invalid or has expired."
    )
    right = {"token": token, "password": PASSWORD}
    assert client.post("/api/auth/confirm", json=right).status_code == 400
    assert db.scalar(select(m.PendingRegistration)) is None


def test_35_a_reset_counts_the_same_with_or_without_an_account(client: TestClient, outbox: Outbox):
    """Review of PR #35 by CS 2: a reset counted on the 80 only if the account existed, so at 79
    the answers told which addresses have one; so did the 3 per hour of one address. Now both
    count either way, and an unknown address still gets no mail."""
    from app.services import rate_limit

    sign_up(client, outbox)
    outbox.mails.clear()
    rate_limit.mails_by_account_and_ip.reset()  # the confirmation mail of the sign-up
    left = rate_limit.account_mails_total.left("all")
    for address in ("anna.muster@student.unisg.ch", "nobody@student.unisg.ch"):
        answers = [
            client.post("/api/auth/password-reset", json={"email": address}).status_code
            for _ in range(4)
        ]
        assert answers == [202, 202, 202, 429]
    assert rate_limit.account_mails_total.left("all") == left - 6
    assert [mail.to for mail in outbox.mails] == ["anna.muster@student.unisg.ch"] * 3

    # Fourth review: when the 65 any request can use are gone, the answer is 202 all the same, and
    # only a reset for an address with an account takes one of the 15 kept for resets
    rate_limit.mails_by_account_and_ip.reset()
    outbox.mails.clear()
    for _ in range(rate_limit.open_account_mails_total.left("all")):
        rate_limit.open_account_mails_total.hit("all")
    kept = rate_limit.account_mails_total.left("all")
    for address in ("anna.muster@student.unisg.ch", "nobody@student.unisg.ch"):
        response = client.post("/api/auth/password-reset", json={"email": address})
        assert response.status_code == 202
    assert [mail.to for mail in outbox.mails] == ["anna.muster@student.unisg.ch"]
    assert rate_limit.account_mails_total.left("all") == kept - 1
    assert register(client, "new.student@student.unisg.ch").status_code == 503  # sign-ups: 503

    for _ in range(rate_limit.account_mails_total.left("all")):  # the 15 are gone as well
        rate_limit.account_mails_total.hit("all")
    response = client.post(
        "/api/auth/password-reset", json={"email": "anna.muster@student.unisg.ch"}
    )
    assert response.status_code == 202
    assert len(outbox.mails) == 1  # no mail, and nothing tells


# --- Second review of PR #35 by CS 2 ---------------------------------------------------------


def test_35_the_reset_mail_goes_after_the_answer(
    client: TestClient, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """The call to Brevo took long only for an address with an account, so the time of the answer
    told which ones have one; so did a 503 when Brevo failed. Now the mail goes after the answer
    (a background task): the answer is the same, and a failure is logged and not counted."""
    from app.api import auth
    from app.services import rate_limit

    sign_up(client, outbox)
    outbox.mails.clear()
    order: list[str] = []
    original = auth.Accepted

    def answered():
        order.append("answer")
        return original()

    monkeypatch.setattr(auth, "Accepted", answered)
    monkeypatch.setattr(outbox, "send", lambda mail: order.append("mail"))
    reset = {"email": "anna.muster@student.unisg.ch"}
    assert client.post("/api/auth/password-reset", json=reset).status_code == 202
    assert order == ["answer", "mail"]

    def broken(mail):
        raise RuntimeError("provider down")

    monkeypatch.setattr(outbox, "send", broken)
    left = rate_limit.account_mails_total.left("all")
    assert client.post("/api/auth/password-reset", json=reset).status_code == 202
    assert rate_limit.account_mails_total.left("all") == left  # counted and given back


def test_35_a_registration_takes_as_long_with_or_without_an_account(
    client: TestClient, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """The same for a registration: argon2 ran only for a new address."""
    from app.api import auth

    sign_up(client, outbox)
    hashed: list[str] = []
    monkeypatch.setattr(auth, "hash_password", lambda password: hashed.append(password) or "x")
    assert register(client).status_code == 202  # the address has an account
    assert register(client, "nobody@student.unisg.ch").status_code == 202
    assert hashed == [PASSWORD, PASSWORD]


def test_35_requests_refused_for_the_budget_count_on_the_ip(client: TestClient, outbox: Outbox):
    """A request refused with 503 (the budget used up, or not countable) threw before mails_by_ip
    was counted, so one machine could send them without end. Now every request that gets past
    the 429 counts on its IP. Since the fourth review only sign-ups get the 503."""
    from app.services import rate_limit

    for _ in range(rate_limit.open_account_mails_total.limit):
        rate_limit.open_account_mails_total.hit("all")
    ip = "testclient"
    for i in range(3):
        response = register(client, f"nobody{i}@student.unisg.ch")
        assert response.status_code == 503
    assert rate_limit.mails_by_ip.left(ip) == rate_limit.mails_by_ip.limit - 3
