"""#120: students of other universities register, fill in their profile, are found and booked."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.models as m
from app.api import auth
from app.main import app
from app.services import accounts, names, rate_limit
from domain.programmes import LABELS
from tests.api.conftest import PASSWORD, PROFILE, Outbox, confirm, register, sign_up
from tests.api.test_search import BASE, publish

ETH, ETH_SHORT = "amuster@student.ethz.ch", "amuster@ethz.ch"
ETH_PROFILE = PROFILE | {"programme": "Master in Data Science", "level": "master"}


def login(client: TestClient, email: str, password: str = PASSWORD) -> int:
    return client.post("/api/auth/login", json={"email": email, "password": password}).status_code


# --- registration ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("email", "university"),
    [
        (ETH, "ETH Zurich"),
        (ETH_SHORT, "ETH Zurich"),
        ("anna.muster@uzh.ch", "University of Zurich (UZH)"),
        ("anna.muster@stud.unibas.ch", "University of Basel"),
        ("anna.muster@unisg.ch", "University of St. Gallen (HSG)"),  # staff may join too
        ("anna.muster@student.unisg.ch", "University of St. Gallen (HSG)"),
    ],
)
def test_the_university_comes_from_the_address(
    client: TestClient, outbox: Outbox, email: str, university: str
):
    me = sign_up(client, outbox, email, **ETH_PROFILE | {"name": "Anna Muster"})
    assert outbox.mails[-1].to == email  # never sent to another form of the address
    assert me["email"] == email
    assert me["university"] == university
    assert client.get("/api/me").json()["university"] == university


def test_login_and_password_reset_work_for_another_university(client: TestClient, outbox: Outbox):
    sign_up(client, outbox, ETH)
    client.post("/api/auth/logout")
    assert login(client, ETH) == 200
    assert client.post("/api/auth/password-reset", json={"email": ETH}).status_code == 202
    assert outbox.mails[-1].to == ETH
    new = {"token": outbox.last_token(), "password": "another long password"}
    assert client.post("/api/auth/password-reset/confirm", json=new).status_code == 204
    assert login(client, ETH, "another long password") == 200


def test_the_list_of_universities_is_public(client: TestClient):
    listed = {u["name"]: u["domains"] for u in client.get("/api/universities").json()}
    assert listed["ETH Zurich"] == ["ethz.ch", "student.ethz.ch"]
    assert len(listed) == 12


def test_an_umlaut_before_the_at_gets_its_own_message(client: TestClient):
    response = register(client, "jürg@ethz.ch")
    assert response.status_code == 422
    assert "before the @" in response.text
    assert "not on our list" not in response.text


# --- the two addresses of ETH: one person, one account --------------------------------------


@pytest.mark.parametrize(("first", "second"), [(ETH, ETH_SHORT), (ETH_SHORT, ETH)])
def test_both_addresses_of_eth_make_one_account(
    client: TestClient, outbox: Outbox, db: Session, first: str, second: str
):
    sign_up(client, outbox, first)
    assert register(client, second).status_code == 202  # the answer tells nothing
    assert outbox.mails[-1].subject == "You already have a Sankt Ready account"
    assert outbox.mails[-1].to == second
    assert db.scalar(select(m.PendingRegistration)) is None
    client.post("/api/auth/logout")
    assert login(client, second) == 200  # the one account, with either address
    client.post("/api/auth/password-reset", json={"email": second})
    assert outbox.mails[-1].to == first  # to the address of the account


def test_only_the_newest_link_of_both_addresses_works(
    client: TestClient, outbox: Outbox, db: Session
):
    register(client, ETH)
    old = outbox.last_token()
    register(client, ETH_SHORT)
    assert confirm(client, old).status_code == 400
    assert confirm(client, outbox.last_token()).status_code == 201
    assert db.scalar(select(func.count()).select_from(m.User)) == 1


def test_both_links_at_the_same_moment_make_one_account(
    client: TestClient, outbox: Outbox, db: Session, monkeypatch
):
    """Neither request sees the account of the other: the database refuses the second one."""
    monkeypatch.setattr(auth, "_account_of", lambda db, email: None)
    register(client, ETH)
    pending = db.scalar(select(m.PendingRegistration))
    row = {c.name: getattr(pending, c.name) for c in pending.__table__.columns if c.name != "id"}
    first = outbox.last_token()
    register(client, ETH_SHORT)  # replaces the first one, so that comes back by hand
    db.add(m.PendingRegistration(**row))
    db.commit()
    assert confirm(client, first).status_code == 201
    again = confirm(client, outbox.last_token())
    assert again.status_code == 400, again.text
    assert db.scalars(select(m.User.email)).all() == [ETH]


def test_wrong_passwords_count_for_both_addresses_together(client: TestClient, outbox: Outbox):
    sign_up(client, outbox, ETH)
    client.post("/api/auth/logout")
    answers = [login(client, (ETH, ETH_SHORT)[i % 2], "wrong password") for i in range(20)]
    stopped = answers.index(429)
    client.post("/api/auth/logout")
    for limiter in rate_limit.ALL:
        limiter.reset()
    alone = [login(client, ETH, "wrong password") for _ in range(20)].index(429)
    assert stopped == alone


def test_mails_to_both_addresses_count_on_one_limit(client: TestClient, outbox: Outbox):
    """They reach the same inbox, so it does not get twice as many mails."""
    limit = rate_limit.mails_by_account_and_ip.limit
    answers = [register(client, (ETH, ETH_SHORT)[i % 2]).status_code for i in range(limit + 1)]
    assert answers == [202] * limit + [429]


def test_kept_points_find_both_addresses():
    assert accounts.email_key(ETH) == accounts.email_key(ETH_SHORT)
    assert accounts.email_key(ETH) != accounts.email_key("amuster@uzh.ch")


# --- programme and level -------------------------------------------------------------------


def test_a_programme_can_be_typed(client: TestClient, outbox: Outbox):
    typed = "  Politics,   Philosophy & Economics (PPE) "
    profile = sign_up(client, outbox, ETH, programme=typed, level="phd")["profile"]
    assert profile["programme"] == "Politics, Philosophy & Economics (PPE)"
    assert profile["level"] == "phd"


def test_the_level_of_a_suggested_programme_is_not_taken_from_the_client(
    client: TestClient, outbox: Outbox
):
    sign_up(client, outbox, ETH, programme="Bachelor in Physics", level="phd")
    assert client.get("/api/me").json()["profile"]["level"] == "bachelor"
    changed = PROFILE | {"programme": "Master in Physics", "level": "bachelor"}
    assert client.put("/api/me/profile", json=changed).json()["profile"]["level"] == "master"


def test_the_level_is_required_for_a_typed_programme(client: TestClient):
    without = {k: v for k, v in PROFILE.items() if k != "level"} | {"programme": "Data Science"}
    response = register(client, profile=without)
    assert response.status_code == 422
    assert "Choose your level" in response.text


def test_a_page_from_before_120_still_registers_and_saves(client: TestClient, outbox: Outbox):
    """A tab opened before the deploy sends no level, but only programmes of the list."""
    old = {k: v for k, v in PROFILE.items() if k != "level"}
    assert register(client, profile=old).status_code == 202
    assert confirm(client, outbox.last_token()).json()["profile"]["level"] == "master"
    saved = client.put("/api/me/profile", json=old | {"programme": "Assessment Year"})
    assert saved.json()["profile"]["level"] == "bachelor"


def test_saving_the_profile_keeps_the_university(client: TestClient, outbox: Outbox):
    sign_up(client, outbox, ETH)
    me = client.put("/api/me/profile", json=PROFILE | {"name": "Anna Neu"}).json()
    assert me["university"] == "ETH Zurich"


@pytest.mark.parametrize("known", [True, False])
def test_a_link_from_before_120_still_makes_the_account(
    client: TestClient, outbox: Outbox, db: Session, known: bool
):
    """Registered before the deploy, confirmed after it: the stored answers have no level."""
    register(client)
    pending = db.scalar(select(m.PendingRegistration))
    old = {k: v for k, v in pending.profile.items() if k != "level"}
    pending.profile = old if known else old | {"programme": "Gone from the list"}
    db.commit()
    me = confirm(client, outbox.last_token()).json()
    assert me["profile"]["level"] == ("master" if known else "other")
    assert me["university"] == "University of St. Gallen (HSG)"


@pytest.mark.parametrize("label", sorted(LABELS))
def test_every_suggested_programme_keeps_to_the_rule_of_a_typed_one(label: str):
    assert names.is_a_programme(label)


@pytest.mark.parametrize(
    "text", ["Data Science", "Économie & Management", "MSc Finance, Minor in Law", "MA (Hons)"]
)
def test_these_programmes_can_be_typed(text: str):
    assert names.is_a_programme(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "()",
        "12",
        "visit evil.ch",
        "https://evil.ch",
        "evil(.)ch",
        "Finance \u202egnp",
        "Finance\u200b",
        "call 079 123 45 67",
        "Finance!",
        "<b>Finance</b>",
        "a@b",
    ],
)
def test_a_link_a_number_or_hidden_characters_are_no_programme(text: str):
    assert not names.is_a_programme(text)


# --- search and booking across universities --------------------------------------------------


def test_students_of_different_universities_find_and_book_each_other(
    client: TestClient, outbox: Outbox
):
    eth = TestClient(app)
    sign_up(eth, outbox, ETH, "Emil Ethler", programme="Data Science", level="master")
    sign_up(client, outbox, "hanna.muster@student.unisg.ch", "Hanna Muster")
    publish(eth, 3)
    (match,) = client.get("/api/search", params=BASE).json()["matches"]
    person = match["person"]
    assert (person["name"], person["university"]) == ("Emil Ethler", "ETH Zurich")
    assert (person["programme"], person["level"]) == ("Data Science", "master")
    booked = client.post("/api/bookings", json={"slot_id": match["slots"][0]["id"]})
    assert booked.status_code == 201, booked.text
