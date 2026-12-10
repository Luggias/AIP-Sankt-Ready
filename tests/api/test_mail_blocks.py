"""Brevo's block list (runbook, NFR-5, «Abmelden-Link»; app/services/mail_blocks.py): the tick finds
a student who unsubscribed through Brevo's link, the overview says so, and the student lifts it.

Without network: only HTTP is replaced (httpx.MockTransport), so the requests to Brevo are built
and the answers read as in production."""

from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.models as m
from app.api.profile import MAIL_SERVICE_DOWN, TOO_MANY_LIFTS
from app.config import Settings, get_settings
from app.main import app
from app.services import mail_blocks
from app.services.mail_blocks import BrevoBlocklist, get_blocklist, make_blocklist
from tests.api.conftest import PASSWORD, Outbox, sign_up

ANNA = "anna.muster@student.unisg.ch"
BLOCKED_AT = datetime(2026, 12, 9, 10, 30, tzinfo=UTC)


def contact(email: str, at: str = "2026-12-09T10:30:00Z", code: str = "unsubscribedViaEmail"):
    """One entry as GET /v3/smtp/blockedContacts gives it (Brevo's API reference)."""
    reason = {"code": code, "message": "Unsubscribed via email"}
    return {
        "email": email,
        "senderEmail": "noreply@sanktready.ch",
        "reason": reason,
        "blockedAt": at,
    }


class FakeBrevo:
    """Answers like Brevo's block list and records every request."""

    def __init__(self, contacts=(), status: int = 200, delete_status: int = 204):
        self.contacts = list(contacts)
        self.status = status
        self.delete_status = delete_status
        self.give_count = True  # the reference marks ``count`` optional
        self.after = lambda: None  # called after each page: the list changes, time passes
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        error = {"code": "unauthorized", "message": "Key not found"}
        if request.method == "DELETE":
            if self.delete_status == 404:
                return httpx.Response(404, json={"code": "document_not_found", "message": "no"})
            return httpx.Response(
                self.delete_status, json=error if self.delete_status >= 400 else None
            )
        if self.status != 200:
            return httpx.Response(self.status, json=error)
        offset, limit = int(request.url.params["offset"]), int(request.url.params["limit"])
        page = self.contacts[offset : offset + limit]
        body = ({"count": len(self.contacts)} if self.give_count else {}) | (
            {"contacts": page} if page else {}
        )
        self.after()
        return httpx.Response(200, json=body)

    def blocklist(self) -> BrevoBlocklist:
        return BrevoBlocklist("test-key-not-real", transport=httpx.MockTransport(self))


@pytest.fixture
def brevo(client: TestClient) -> FakeBrevo:
    """After ``client``, whose overrides answer None for Brevo (tests/api/conftest.py)."""
    fake = FakeBrevo()
    app.dependency_overrides[get_blocklist] = fake.blocklist
    return fake


def tick(client: TestClient) -> dict[str, int]:
    response = client.post("/internal/tick", headers={"X-Tick-Secret": get_settings().tick_secret})
    assert response.status_code == 200, response.text
    return response.json()


def anna_blocked(db: Session, since: datetime | None = BLOCKED_AT) -> int:
    user = db.query(m.User).filter_by(email=ANNA).one()
    user.mail_blocked_at = since
    db.commit()
    return user.id


# --- Brevo's API -----------------------------------------------------------------------------


def test_only_with_brevo_as_mail_backend():
    """Locally (smtp, Mailpit) and in the CI (console) the app never asks Brevo."""
    secrets = {"secret_key": "x" * 16, "tick_secret": "x" * 16}
    assert make_blocklist(Settings(**secrets, mail_backend="console")) is None
    assert make_blocklist(Settings(**secrets, mail_backend="smtp", brevo_api_key="key")) is None
    brevo = make_blocklist(Settings(**secrets, mail_backend="brevo", brevo_api_key="key"))
    assert brevo == BrevoBlocklist("key")


def test_the_whole_list_is_read_page_by_page_oldest_first():
    """Brevo gives at most 100 at once; oldest first, so a new block only adds to the end."""
    others = [contact(f"student{i}@student.unisg.ch") for i in range(100)]
    fake = FakeBrevo(
        others + [contact("Anna.Muster@Student.UNISG.ch", "2026-12-09T11:00:00+01:00")]
    )
    found = fake.blocklist().blocked()
    assert len(found) == 101
    assert found[ANNA] == datetime(2026, 12, 9, 10, tzinfo=UTC)  # lower case, in UTC
    first, second = fake.requests
    assert first.url.path == "/v3/smtp/blockedContacts"
    assert first.headers["api-key"] == "test-key-not-real"
    assert dict(first.url.params) == {"limit": "100", "offset": "0", "sort": "asc"}
    assert second.url.params["offset"] == "100"


def test_an_empty_list_and_a_time_brevo_does_not_give():
    assert FakeBrevo().blocklist().blocked() == {}  # Brevo leaves out "contacts" then
    found = FakeBrevo([contact(ANNA, at="")]).blocklist().blocked()
    assert found == {ANNA: None}


def test_an_error_of_brevo_is_raised_not_read_as_an_empty_list():
    """An empty list would lift every block in the app; the tick keeps them instead."""
    with pytest.raises(httpx.HTTPStatusError):
        FakeBrevo(status=401).blocklist().blocked()


def students(n: int) -> list[dict]:
    return [contact(f"s{i}@student.unisg.ch") for i in range(n)]


def test_a_full_last_page_is_read_whole(monkeypatch):
    """Exactly as many as fit (review of PR #82 by CS 2): one more request finds the end."""
    monkeypatch.setattr(mail_blocks, "MAX_PAGES", 2)
    fake = FakeBrevo(students(200))
    assert len(fake.blocklist().blocked()) == 200
    assert [r.url.params["offset"] for r in fake.requests] == ["0", "100", "200"]


@pytest.mark.parametrize("give_count", [True, False])
def test_a_list_too_long_to_read_whole_is_an_error(monkeypatch, give_count: bool):
    """With Brevo's count after the first page; without it, once the page after the last has
    an address."""
    monkeypatch.setattr(mail_blocks, "MAX_PAGES", 2)
    fake = FakeBrevo(students(201))
    fake.give_count = give_count
    with pytest.raises(RuntimeError, match="more than 200"):
        fake.blocklist().blocked()
    assert len(fake.requests) == (1 if give_count else 3)


def test_a_block_lifted_while_reading_is_an_error():
    """An address would slide onto the page read already, and the tick would lift its notice
    (review of PR #82 by CS 2): Brevo's count differs between the pages."""
    fake = FakeBrevo(students(150))

    def lifted() -> None:
        if len(fake.requests) == 1:
            del fake.contacts[0]

    fake.after = lifted
    with pytest.raises(RuntimeError, match="changed while it was read"):
        fake.blocklist().blocked()


def test_reading_the_list_stops_at_the_deadline(monkeypatch):
    """20 s for all pages, not 10 s for each of 50 (review of PR #82 by CS 2): the job runs last
    in the tick, which curl stops after 90 s. Each request gets at most the time left."""
    clock = [0.0]
    monkeypatch.setattr(mail_blocks, "monotonic", lambda: clock[0])
    fake = FakeBrevo(students(350))

    def slow() -> None:
        clock[0] += 8

    fake.after = slow
    with pytest.raises(TimeoutError, match="within 20 s"):
        fake.blocklist().blocked()
    assert [r.extensions["timeout"]["read"] for r in fake.requests] == [10, 10, 4]


def test_unblock_sends_the_address_url_encoded():
    fake = FakeBrevo()
    fake.blocklist().unblock("anna+test@student.unisg.ch")
    [request] = fake.requests
    assert request.method == "DELETE"
    assert request.url.raw_path == b"/v3/smtp/blockedContacts/anna%2Btest%40student.unisg.ch"


def test_unblock_of_an_address_not_on_the_list_is_fine_other_errors_are_raised():
    FakeBrevo(delete_status=404).blocklist().unblock(ANNA)  # nothing raised
    with pytest.raises(httpx.HTTPStatusError):
        FakeBrevo(delete_status=500).blocklist().unblock(ANNA)


# --- The tick --------------------------------------------------------------------------------


def test_the_tick_marks_a_blocked_student_and_clears_it_once_off_the_list(
    client: TestClient, outbox: Outbox, brevo: FakeBrevo, db: Session
):
    sign_up(client, outbox)
    brevo.contacts = [contact("Anna.Muster@student.unisg.ch"), contact("nobody@example.org")]
    counts = tick(client)
    assert (counts["mail_blocked"], counts["mail_unblocked"]) == (1, 0)
    assert client.get("/api/me").json()["mail_blocked_at"] == "2026-12-09T10:30:00Z"
    # an address without an account is not kept
    assert db.query(m.User).filter(m.User.mail_blocked_at.is_not(None)).count() == 1

    assert tick(client)["mail_blocked"] == 0  # nothing new
    brevo.contacts = []  # lifted in Brevo's account
    assert tick(client)["mail_unblocked"] == 1
    assert client.get("/api/me").json()["mail_blocked_at"] is None


def test_blocked_again_after_a_lift_takes_brevos_new_time(
    client: TestClient, outbox: Outbox, brevo: FakeBrevo, db: Session
):
    sign_up(client, outbox)
    anna_blocked(db)
    brevo.contacts = [contact(ANNA, at="2026-12-10T08:00:00Z")]
    assert tick(client)["mail_blocked"] == 1
    assert client.get("/api/me").json()["mail_blocked_at"] == "2026-12-10T08:00:00Z"


def test_a_time_brevo_does_not_give_keeps_the_one_stored(
    client: TestClient, outbox: Outbox, brevo: FakeBrevo, db: Session
):
    sign_up(client, outbox)
    anna_blocked(db)
    brevo.contacts = [contact(ANNA, at="not a time")]
    assert tick(client)["mail_blocked"] == 0
    assert client.get("/api/me").json()["mail_blocked_at"] == "2026-12-09T10:30:00Z"


def test_if_brevo_fails_the_tick_keeps_the_blocks_and_runs_on(
    client: TestClient, outbox: Outbox, brevo: FakeBrevo, db: Session
):
    sign_up(client, outbox)
    anna_blocked(db)
    brevo.status = 500
    counts = tick(client)
    assert counts["sync_mail_blocks_failed"] == 1
    assert "setup_reminders" in counts  # the other jobs ran
    assert client.get("/api/me").json()["mail_blocked_at"] == "2026-12-09T10:30:00Z"


def test_without_brevo_the_tick_does_nothing(client: TestClient, outbox: Outbox, db: Session):
    """The default of the tests, like locally and in the CI (get_blocklist is None)."""
    sign_up(client, outbox)
    anna_blocked(db)
    assert not {"mail_blocked", "mail_unblocked"} & tick(client).keys()
    assert client.get("/api/me").json()["mail_blocked_at"] == "2026-12-09T10:30:00Z"


# --- «Receive e-mails again» -----------------------------------------------------------------


def lift(client: TestClient):
    return client.delete("/api/me/mail-block")


def test_lifting_takes_only_the_own_address_off_brevos_list(
    client: TestClient, outbox: Outbox, brevo: FakeBrevo, db: Session
):
    sign_up(client, outbox)
    anna_blocked(db)
    response = lift(client)
    assert response.status_code == 200, response.text
    assert response.json()["mail_blocked_at"] is None
    assert response.json()["email"] == ANNA
    [request] = brevo.requests
    assert (request.method, request.url.path) == ("DELETE", f"/v3/smtp/blockedContacts/{ANNA}")
    assert client.get("/api/me").json()["mail_blocked_at"] is None


def test_lifting_an_address_brevo_no_longer_blocks_clears_the_notice(
    client: TestClient, outbox: Outbox, brevo: FakeBrevo, db: Session
):
    sign_up(client, outbox)
    anna_blocked(db)
    brevo.delete_status = 404  # lifted meanwhile in Brevo's account
    assert lift(client).json()["mail_blocked_at"] is None


def test_if_brevo_fails_the_notice_stays(
    client: TestClient, outbox: Outbox, brevo: FakeBrevo, db: Session
):
    sign_up(client, outbox)
    anna_blocked(db)
    brevo.delete_status = 500
    response = lift(client)
    assert (response.status_code, response.json()["detail"]) == (502, MAIL_SERVICE_DOWN)
    assert client.get("/api/me").json()["mail_blocked_at"] == "2026-12-09T10:30:00Z"


def test_at_most_five_tries_in_15_minutes_reach_brevo(
    client: TestClient, outbox: Outbox, brevo: FakeBrevo, db: Session
):
    """Each try asks Brevo with the key of the whole app (review of PR #82 by CS 2)."""
    sign_up(client, outbox)
    anna_blocked(db)
    brevo.delete_status = 500
    assert [lift(client).status_code for _ in range(5)] == [502] * 5
    response = lift(client)
    assert (response.status_code, response.json()["detail"]) == (429, TOO_MANY_LIFTS)
    assert len(brevo.requests) == 5
    assert client.get("/api/me").json()["mail_blocked_at"] == "2026-12-09T10:30:00Z"


def test_without_a_block_brevo_is_not_asked(client: TestClient, outbox: Outbox, brevo: FakeBrevo):
    """So pressing the button again, or calling the route, never reaches Brevo."""
    sign_up(client, outbox)
    assert lift(client).status_code == 200
    assert brevo.requests == []


def test_without_brevo_lifting_only_clears_the_time(
    client: TestClient, outbox: Outbox, db: Session
):
    sign_up(client, outbox)
    anna_blocked(db)
    assert lift(client).json()["mail_blocked_at"] is None


def test_deleting_the_account_drops_the_time(client: TestClient, outbox: Outbox, db: Session):
    me = sign_up(client, outbox)
    anna_blocked(db)
    assert client.request("DELETE", "/api/me", json={"password": PASSWORD}).status_code == 204
    db.expire_all()
    assert db.get(m.User, me["id"]).mail_blocked_at is None
