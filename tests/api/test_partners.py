"""#91 (CS 1): «Partners», the people one had a session with, and messages between the two. Only
after a session that took place: not cancelled, over (also ended early) and without a no-show
report. The locks (100 a day, deleting an account while a message comes in) are tested against
Postgres in tests/db/test_partner_messages.py."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.models as m
from app.main import app
from app.services import partners
from domain.types import Reason
from tests.api.conftest import PASSWORD, Outbox, sign_up
from tests.api.test_ratings import CARLA, GOOD, rate, session
from tests.api.test_ratings import pair as pair  # noqa: F401  (fixture)
from tests.api.test_session_files import upload
from tests.api.test_suspension import publish

HOUR = timedelta(hours=1)


def send(client: TestClient, partner_id: int, text: str = "Shall we practise again?"):
    return client.post(f"/api/partners/{partner_id}/messages", json={"text": text})


def thread(client: TestClient, partner_id: int, **params) -> dict:
    response = client.get(f"/api/partners/{partner_id}", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def texts(client: TestClient, partner_id: int) -> list[str]:
    return [message["text"] for message in thread(client, partner_id)["messages"]]


def names(client: TestClient) -> list[str]:
    response = client.get("/api/partners")
    assert response.status_code == 200, response.text
    return [p["person"]["name"] for p in response.json()]


def unread(client: TestClient) -> int:
    return client.get("/api/partners/unread").json()["unread"]


def suspend(db: Session, student_id: int, booking_id: int) -> None:
    for _ in range(4):
        db.add(
            m.Point(
                student_id=student_id,
                reason=Reason.LATE_CANCELLATION,
                booking_id=booking_id,
                at=datetime.now(UTC) - HOUR,
            )
        )
    db.commit()


def assert_no_partners(anna: TestClient, ben: TestClient, anna_id: int, ben_id: int) -> None:
    for client, other in ((anna, ben_id), (ben, anna_id)):
        assert names(client) == []
        assert client.get(f"/api/partners/{other}").status_code == 404
        assert send(client, other).status_code == 404
        assert client.post(f"/api/partners/{other}/read", json={"up_to": 1}).status_code == 404


# --- who is a partner


def test_91_after_a_session_both_see_each_other_and_write(pair, db: Session):
    anna, ben, anna_id, ben_id = pair
    booking = session(db, anna, ben, 2 * HOUR)
    assert (names(anna), names(ben)) == (["Ben Beispiel"], ["Anna Muster"])

    sent = send(ben, anna_id, "Thanks for the case!")
    assert sent.status_code == 201, sent.text
    assert sent.json()["mine"] is True and sent.json()["text"] == "Thanks for the case!"
    assert send(anna, ben_id, "You too.").status_code == 201

    seen = thread(anna, ben_id)
    assert [(x["text"], x["mine"]) for x in seen["messages"]] == [
        ("Thanks for the case!", False),
        ("You too.", True),
    ]
    assert seen["person"]["name"] == "Ben Beispiel" and seen["cannot_write"] is None
    assert [(s["id"], s["format"], s["files"]) for s in seen["sessions"]] == [
        (booking, "technical", 0)
    ]


def test_91_the_partner_shows_no_more_than_after_a_session(pair, db: Session):
    """GPA, semester and the LinkedIn link are gone after the session (decision 8.12.2026)."""
    anna, ben, _, ben_id = pair
    session(db, anna, ben, 2 * HOUR)
    [entry] = anna.get("/api/partners").json()
    for person in (entry["person"], thread(anna, ben_id)["person"]):
        assert not {"gpa", "semester", "linkedin_url", "email"} & set(person)


def test_91_nobody_without_a_session(pair):
    anna, ben, anna_id, ben_id = pair
    assert_no_partners(anna, ben, anna_id, ben_id)
    assert anna.get(f"/api/partners/{anna_id}").status_code == 404  # nor oneself
    assert anna.get("/api/partners/999999").status_code == 404


@pytest.mark.parametrize(("started", "over"), [(59, False), (61, True)])
def test_91_only_once_the_session_is_over(pair, db: Session, started: int, over: bool):
    anna, ben, _, ben_id = pair
    session(db, anna, ben, timedelta(minutes=started))  # 60 minutes long
    assert names(anna) == (["Ben Beispiel"] if over else [])
    assert send(anna, ben_id).status_code == (201 if over else 404)


def test_91_a_session_ended_early_counts_at_once(pair, db: Session):
    anna, ben, _, ben_id = pair
    booking = session(db, anna, ben, timedelta(minutes=20))
    assert names(anna) == []
    assert ben.post(f"/api/bookings/{booking}/end").status_code in (200, 204)
    assert names(anna) == ["Ben Beispiel"]


def test_91_a_cancelled_session_does_not_count(pair, db: Session):
    anna, ben, anna_id, ben_id = pair
    booking = ben.post("/api/bookings", json={"slot_id": publish(anna, 72)}).json()["id"]
    assert ben.post(f"/api/bookings/{booking}/cancel").status_code == 200
    row = db.get(m.Booking, booking)
    db.get(m.Slot, row.slot_id).start = datetime.now(UTC) - 2 * HOUR  # its time has passed
    db.commit()
    assert_no_partners(anna, ben, anna_id, ben_id)


@pytest.mark.parametrize("reporter", ["anna", "ben"])
def test_91_a_no_show_report_of_either_ends_it_for_both(pair, db: Session, reporter: str):
    anna, ben, anna_id, ben_id = pair
    booking = session(db, anna, ben, 2 * HOUR)
    assert send(ben, anna_id).status_code == 201
    assert unread(anna) == 1
    report = rate({"anna": anna, "ben": ben}[reporter], booking, no_show=True)
    assert report.status_code == 201, report.text
    assert_no_partners(anna, ben, anna_id, ben_id)
    assert unread(anna) == 0  # no number for a message that nobody can open


def test_91_a_no_show_in_one_session_leaves_the_other(pair, db: Session):
    anna, ben, _, ben_id = pair
    first = session(db, anna, ben, 30 * HOUR)
    second = session(db, anna, ben, 2 * HOUR)
    assert rate(anna, second, no_show=True).status_code == 201
    assert rate(anna, first, **GOOD).status_code == 201  # a normal rating changes nothing
    assert [s["id"] for s in thread(anna, ben_id)["sessions"]] == [first]


def test_91_assumption_a_session_without_an_agreed_setup_counts(pair, db: Session):
    """[assumption] The issue names three conditions, an agreed setup is none of them. Without one
    nobody can report a no-show (A12), so booking just before the start is enough to be a partner
    (docs/threat-model.md, section 6; for the group to decide)."""
    anna, ben, _, ben_id = pair
    booking = session(db, anna, ben, 2 * HOUR, agreed=False)
    assert rate(anna, booking, no_show=True).status_code == 422
    assert [s["id"] for s in thread(anna, ben_id)["sessions"]] == [booking]


def test_91_a_third_person_reads_and_writes_nothing(pair, db: Session, outbox: Outbox):
    anna, ben, anna_id, ben_id = pair
    carla = TestClient(app)
    carla_id = sign_up(carla, outbox, CARLA, name="Carla Muster")["id"]
    session(db, anna, ben, 5 * HOUR)
    session(db, anna, carla, 2 * HOUR)
    send(ben, anna_id, "for Anna only")
    assert names(carla) == ["Anna Muster"]
    assert carla.get(f"/api/partners/{ben_id}").status_code == 404
    assert send(carla, ben_id).status_code == 404
    assert texts(carla, anna_id) == [] and texts(anna, carla_id) == []
    # marking as read reaches only the messages of that partner to oneself
    assert carla.post(f"/api/partners/{anna_id}/read", json={"up_to": 10**6}).status_code == 204
    assert unread(anna) == 1


# --- the list


def test_91_sorted_by_the_last_message_or_session(pair, db: Session, outbox: Outbox):
    anna, ben, anna_id, _ = pair
    carla = TestClient(app)
    sign_up(carla, outbox, CARLA, name="Carla Muster")
    session(db, anna, ben, 50 * HOUR)
    session(db, anna, ben, 30 * HOUR)
    session(db, anna, carla, 2 * HOUR)
    assert names(anna) == ["Carla Muster", "Ben Beispiel"]
    send(ben, anna_id, "first")
    send(ben, anna_id, "second")
    ben_entry, carla_entry = anna.get("/api/partners").json()
    assert ben_entry["person"]["name"] == "Ben Beispiel"
    assert (ben_entry["sessions"], ben_entry["unread"]) == (2, 2)
    assert (ben_entry["last_message"]["text"], ben_entry["last_message"]["mine"]) == (
        "second",
        False,
    )
    assert (carla_entry["sessions"], carla_entry["unread"]) == (1, 0)
    assert carla_entry["last_message"] is None


def test_91_unread_until_opened_and_only_up_to_what_was_seen(pair, db: Session):
    anna, ben, anna_id, ben_id = pair
    session(db, anna, ben, 2 * HOUR)
    first = send(ben, anna_id, "one").json()["id"]
    second = send(ben, anna_id, "two").json()["id"]
    assert (unread(anna), unread(ben)) == (2, 0)
    assert thread(anna, ben_id)["unread"] == 2  # reading the page alone marks nothing
    assert unread(anna) == 2
    assert anna.post(f"/api/partners/{ben_id}/read", json={"up_to": first}).status_code == 204
    assert unread(anna) == 1  # the second came in after the page was loaded
    assert anna.post(f"/api/partners/{ben_id}/read", json={"up_to": second}).status_code == 204
    assert unread(anna) == 0 and thread(anna, ben_id)["unread"] == 0
    # the sender is not told whether it was read
    assert set(thread(ben, anna_id)["messages"][0]) == {"id", "mine", "text", "sent_at"}


def test_91_reading_one_partner_leaves_the_others_unread(pair, db: Session, outbox: Outbox):
    anna, ben, anna_id, ben_id = pair
    carla = TestClient(app)
    carla_id = sign_up(carla, outbox, CARLA, name="Carla Muster")["id"]
    session(db, anna, ben, 5 * HOUR)
    session(db, anna, carla, 2 * HOUR)
    for client, to in ((ben, anna_id), (carla, anna_id), (anna, ben_id), (anna, carla_id)):
        assert send(client, to).status_code == 201
    anna.post(f"/api/partners/{ben_id}/read", json={"up_to": 10**6})
    assert [(p["person"]["id"], p["unread"]) for p in anna.get("/api/partners").json()] == [
        (carla_id, 1),
        (ben_id, 0),
    ]
    assert (unread(ben), unread(carla)) == (1, 1)
    ben.post(f"/api/partners/{anna_id}/read", json={"up_to": 10**6})
    assert (unread(ben), unread(carla)) == (0, 1)  # Anna's message to Carla is not Ben's


@pytest.mark.parametrize(
    ("messages", "expected"),
    [(5, [["3", "4"], ["1", "2"], ["0"]]), (4, [["2", "3"], ["0", "1"]])],
)
def test_91_older_messages_page_by_page(pair, db: Session, monkeypatch, messages, expected):
    monkeypatch.setattr(partners, "PAGE", 2)
    anna, ben, anna_id, ben_id = pair
    session(db, anna, ben, 2 * HOUR)
    for n in range(messages):
        send(ben, anna_id, str(n))
    pages, before = [], {}
    while True:
        page = thread(anna, ben_id, **before)
        pages.append([x["text"] for x in page["messages"]])
        if not page["earlier"]:
            break
        before = {"before": page["messages"][0]["id"]}
    assert pages == expected


def test_91_files_of_a_session_are_counted(pair, db: Session):
    anna, ben, _, ben_id = pair
    booking = ben.post("/api/bookings", json={"slot_id": publish(anna, 3)}).json()["id"]
    assert upload(ben, booking).status_code == 201
    db.get(m.Slot, db.get(m.Booking, booking).slot_id).start = datetime.now(UTC) - 2 * HOUR
    db.commit()
    assert [s["files"] for s in thread(anna, ben_id)["sessions"]] == [1]


# --- what one can write


@pytest.mark.parametrize(
    ("text", "stored"),
    [
        ("  Hi Anna  \r\n\r\n\r\n\r\nBen ", "Hi Anna\n\nBen"),
        ("a\u202eb\u200bc\x07d", "abcd"),  # turned text, invisible characters, a bell
        ("u\u0308ber", "über"),
        ("<b>https://example.com</b>", "<b>https://example.com</b>"),  # text, never a link
        ("👍🏽 ok", "👍🏽 ok"),
        ("Mon\t10:00", "Mon 10:00"),  # pasted from a table
        ("👩‍💻 👩🏽‍💻 ❤️‍🔥", "👩‍💻 👩🏽‍💻 ❤️‍🔥"),  # one emoji each, joined by U+200D
        ("a\u200db\u200d👍", "ab👍"),  # which joins nothing else
        ("a\n" + "\u034f\n" * 40 + "b", "a\n\nb"),  # lines that only look empty
    ],
)
def test_91_text_is_stored_as_it_is_shown(pair, db: Session, text: str, stored: str):
    anna, ben, anna_id, _ = pair
    session(db, anna, ben, 2 * HOUR)
    assert send(ben, anna_id, text).json()["text"] == stored
    assert partners.clean(stored) == stored


@pytest.mark.parametrize(
    "text",
    [
        "\u0958\u0301\u0301",
        "e\u200b\u0301\u0301\u0301",
        "a\u2028b\r",
        "👩\u200b\u200d💻",
        "\u2800\u200d👍",
    ],
)
def test_91_cleaning_twice_changes_nothing(text: str):
    once = partners.clean(text)
    assert partners.clean(once) == once


@pytest.mark.parametrize(
    "text",
    ["", " \n ", "\u200b\u202e", "\u3164", "\u2065", "\u034f", "\ufe0f", "\U000e01f0", "\ud83d"],
)
def test_91_an_empty_or_broken_text_is_refused(pair, db: Session, text: str):
    anna, ben, anna_id, _ = pair
    session(db, anna, ben, 2 * HOUR)
    body = b'{"text": "\\ud83d"}' if text == "\ud83d" else None  # half an emoji
    url = f"/api/partners/{anna_id}/messages"
    headers = {"Content-Type": "application/json"}
    response = ben.post(url, content=body, headers=headers) if body else send(ben, anna_id, text)
    assert response.status_code == 422


def test_91_a_refusal_does_not_repeat_the_input(pair, db: Session):
    """Any route: half an emoji, also in the name of an unknown field, is a 422 and not a 500, and
    the answer to a large body stays small."""
    anna, ben, anna_id, _ = pair
    session(db, anna, ben, 2 * HOUR)
    headers = {"Content-Type": "application/json"}
    login, messages = "/api/auth/login", f"/api/partners/{anna_id}/messages"
    for path, body in (
        (login, b'{"email": "\\ud83d", "password": "secret"}'),
        (messages, b'{"text": "secret", "\\ud83d": 1}'),
    ):
        refused = ben.post(path, content=body, headers=headers)
        assert refused.status_code == 422 and refused.json()["detail"][0]["msg"]
        assert "secret" not in refused.text
    large = ben.post(login, json={"email": "é" * 100_000, "password": 1})
    assert large.status_code == 422 and len(large.content) < 2000


def test_91_at_most_1000_characters_after_cleaning(pair, db: Session):
    anna, ben, anna_id, _ = pair
    session(db, anna, ben, 2 * HOUR)
    assert send(ben, anna_id, "é" * 1000).status_code == 201
    assert send(ben, anna_id, "e\u0301" * 1000).status_code == 201  # 1000 once composed
    long = send(ben, anna_id, "é" * 1001)
    assert long.status_code == 422 and "1,000 characters" in long.text


def test_91_100_messages_a_day_to_everyone_together(pair, db: Session, outbox: Outbox):
    anna, ben, anna_id, ben_id = pair
    carla = TestClient(app)
    carla_id = sign_up(carla, outbox, CARLA, name="Carla Muster")["id"]
    session(db, anna, ben, 5 * HOUR)
    session(db, anna, carla, 2 * HOUR)
    now = datetime.now(UTC)
    for n in range(99):
        db.add(
            m.PartnerMessage(sender_id=anna_id, recipient_id=ben_id, text=str(n), created_at=now)
        )
    db.commit()
    assert send(anna, carla_id).status_code == 201  # the hundredth
    full = send(anna, carla_id)
    assert full.status_code == 429 and "100 messages a day" in full.json()["detail"]
    assert send(ben, anna_id).status_code == 201  # everyone has their own
    oldest = db.scalar(select(m.PartnerMessage).order_by(m.PartnerMessage.id))
    oldest.created_at = now - timedelta(hours=24, minutes=1)
    db.commit()
    assert send(anna, ben_id).status_code == 201


# --- suspended, deleted


def test_91_a_suspended_student_reads_but_does_not_write(pair, db: Session):
    """Decision CS 1, 28.12.2026. The partner can still write and is not told why."""
    anna, ben, anna_id, ben_id = pair
    booking = session(db, anna, ben, 2 * HOUR)
    send(ben, anna_id, "before")
    suspend(db, ben_id, booking)
    refused = send(ben, anna_id)
    assert (refused.status_code, refused.json()["detail"]) == (403, partners.SUSPENDED)
    assert thread(ben, anna_id)["cannot_write"] == partners.SUSPENDED
    assert texts(ben, anna_id) == ["before"]
    assert thread(anna, ben_id)["cannot_write"] is None
    assert send(anna, ben_id, "after").status_code == 201
    assert texts(ben, anna_id) == ["before", "after"]


def test_91_deleting_an_account_takes_the_messages_of_both(pair, db: Session, outbox: Outbox):
    anna, ben, anna_id, ben_id = pair
    carla = TestClient(app)
    carla_id = sign_up(carla, outbox, CARLA, name="Carla Muster")["id"]
    booking = session(db, anna, ben, 5 * HOUR)
    session(db, anna, carla, 2 * HOUR)
    send(ben, anna_id, "from Ben")
    send(anna, ben_id, "to Ben")
    send(carla, anna_id, "from Carla")
    assert ben.request("DELETE", "/api/me", json={"password": PASSWORD}).status_code == 204
    left = db.scalars(select(m.PartnerMessage.text)).all()
    assert left == ["from Carla"]
    seen = thread(anna, ben_id)
    assert seen["person"]["name"] == "Deleted account" and seen["person"]["deleted"] is True
    assert seen["messages"] == [] and [s["id"] for s in seen["sessions"]] == [booking]
    assert seen["cannot_write"] == partners.DELETED
    refused = send(anna, ben_id)
    assert (refused.status_code, refused.json()["detail"]) == (409, partners.DELETED)
    assert (unread(anna), texts(anna, carla_id)) == (1, ["from Carla"])
    assert db.scalar(select(func.count()).select_from(m.PartnerMessage)) == 1


def test_91_no_mail_for_a_message(pair, db: Session, outbox: Outbox):
    anna, ben, anna_id, _ = pair
    session(db, anna, ben, 2 * HOUR)
    outbox.mails.clear()
    send(ben, anna_id)
    assert outbox.mails == []
