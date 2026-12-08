"""Rate limits after the review of package B: real client IP, no lockout by strangers."""

import time

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.services import rate_limit
from app.services.rate_limit import RateLimiter, try_hit_all
from tests.api.conftest import PASSWORD, PROFILE, Outbox, register, sign_up

ANNA = "anna.muster@student.unisg.ch"


@pytest.fixture
def behind_proxy(monkeypatch: pytest.MonkeyPatch):
    """Like Azure: one ingress in front of the app that appends the client IP."""
    monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 1)


def from_ip(ip: str, spoofed: str | None = None) -> dict[str, str]:
    chain = f"{spoofed}, {ip}" if spoofed else ip
    return {"X-Forwarded-For": chain}


def login(client: TestClient, password: str, ip: str, spoofed: str | None = None):
    body = {"email": ANNA, "password": password}
    return client.post("/api/auth/login", json=body, headers=from_ip(ip, spoofed))


def test_a_stranger_cannot_lock_someone_out(client: TestClient, outbox: Outbox, behind_proxy):
    sign_up(client, outbox)
    for _ in range(5):
        assert login(client, "wrong password", "203.0.113.9").status_code == 401
    assert login(client, PASSWORD, "203.0.113.9").status_code == 429  # the guessing machine
    assert login(client, PASSWORD, "198.51.100.7").status_code == 200  # Anna, elsewhere


def test_faked_forwarded_entries_do_not_help(client: TestClient, outbox: Outbox, behind_proxy):
    """Only the entry appended by the ingress counts; what the client writes is ignored."""
    sign_up(client, outbox)
    for i in range(5):
        login(client, "wrong password", "203.0.113.9", spoofed=f"10.0.0.{i}")
    assert login(client, PASSWORD, "203.0.113.9", spoofed="10.0.0.99").status_code == 429


def test_a_lecture_hall_behind_one_ip_can_register(client: TestClient, behind_proxy):
    """HSG Wi-Fi: many students share one public IP; 50 registrations must go through."""
    for i in range(50):
        response = register(client, f"student{i}@student.unisg.ch")
        assert response.status_code == 202, (i, response.text)


def test_35_one_ip_cannot_use_up_the_account_mails_of_everyone(client: TestClient, behind_proxy):
    """Fourth review of PR #35 by CS 2: with 100 an hour per IP, one machine used up the 80 in
    about a second with resets to made-up addresses. 60 a day per IP leave a lecture hall its 50
    (above), and the 65 that any request can use need 2 IPs."""
    from app.services import rate_limit

    answers = [
        client.post(
            "/api/auth/password-reset",
            json={"email": f"nobody{i}@student.unisg.ch"},
            headers=from_ip("203.0.113.7"),
        ).status_code
        for i in range(61)
    ]
    assert answers == [202] * 60 + [429]
    assert rate_limit.open_account_mails_total.left("all") == 5
    other = client.post(
        "/api/auth/password-reset",
        json={"email": "nobody@student.unisg.ch"},
        headers=from_ip("198.51.100.1"),
    )
    assert other.status_code == 202


def test_a_flooded_inbox_gets_no_more_mails_but_the_same_answer(
    client: TestClient, outbox: Outbox, behind_proxy
):
    for i in range(12):  # from many machines, so no IP limit applies
        response = client.post(
            "/api/auth/register",
            json={"email": ANNA, "password": PASSWORD, "profile": PROFILE},
            headers=from_ip(f"203.0.113.{i}"),
        )
        assert response.status_code == 202
    assert len(outbox.mails) == 10  # at most 10 per address and day


def test_mail_provider_error_gives_a_clear_503_and_can_be_retried(
    client: TestClient, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    def broken(mail):
        raise ConnectionError("provider down")

    monkeypatch.setattr(outbox, "send", broken)
    response = register(client)
    assert response.status_code == 503
    assert "could not send" in response.json()["detail"]

    monkeypatch.undo()
    assert register(client).status_code == 202  # the failed try was not counted


def test_quiet_keys_are_forgotten():
    limiter = RateLimiter(3, window_seconds=0.01)
    limiter.hit("a@student.unisg.ch")
    time.sleep(0.02)
    assert not limiter.blocked("a@student.unisg.ch")
    assert len(limiter) == 0


def test_several_limits_count_all_or_nothing():
    """Review of PR #13: a request that one limit refuses counts towards none of the others."""
    per_inbox, per_sender = RateLimiter(5, 60), RateLimiter(1, 60)
    assert try_hit_all((per_inbox, "anna"), (per_sender, "ben"))
    for _ in range(3):
        assert not try_hit_all((per_inbox, "anna"), (per_sender, "ben"))
    assert len(per_inbox._hits["anna"]) == 1  # the three refused requests were not counted
    assert per_inbox.try_hit("anna")  # the same limiter on its own still works


def test_sign_up_and_reset_mails_have_80_of_their_own(client: TestClient, outbox: Outbox):
    """Review of PR #14 by CS 2, eighth round: they need no account, so without a cap of their
    own they could use up the day's mails, and not even a cancellation shortly before a session
    went out. Now they stop at 80, and mails about sessions do not stop them. #32: the two caps
    are apart and add up to 280; within the 200, session mails and removals leave 40."""
    from app.services import rate_limit

    for _ in range(rate_limit.mails_total.limit):  # the sessions used up the whole day
        rate_limit.mails_total.hit("all")
    assert register(client, "new.student@student.unisg.ch").status_code == 202
    rate_limit.account_mails_total.reset()
    for _ in range(rate_limit.account_mails_total.limit):
        rate_limit.account_mails_total.hit("all")
    assert register(client, "other.student@student.unisg.ch").status_code == 503
    assert rate_limit.account_mails_total.limit == 80
    sessions = rate_limit.session_mails_total.limit + rate_limit.removal_mails_total.limit
    assert rate_limit.mails_total.limit + rate_limit.account_mails_total.limit == 280
    assert rate_limit.mails_total.limit - sessions == 40


def test_32_sign_up_counts_on_its_80_only_in_one_step_and_a_failed_mail_not_at_all(
    client: TestClient, outbox: Outbox, monkeypatch
):
    """#32: on account_mails_total only (not mails_total), checked and counted in one step before
    sending (before, blocked() then hit() let sign-ups at the same moment all pass), and a mail the
    provider refused is given back, so trying again is possible."""
    from app.services import rate_limit

    assert register(client, "new.student@student.unisg.ch").status_code == 202
    assert rate_limit.account_mails_total.left("all") == 79
    assert rate_limit.mails_total.left("all") == rate_limit.mails_total.limit

    def refuse(mail) -> None:
        raise OSError("provider down")

    monkeypatch.setattr(outbox, "send", refuse)
    assert register(client, "other.student@student.unisg.ch").status_code == 503
    assert rate_limit.account_mails_total.left("all") == 79


def test_35_without_the_database_a_budget_refuses_instead_of_letting_mails_through(
    monkeypatch: pytest.MonkeyPatch,
):
    """Review of PR #35 by CS 2: the daily budgets are counted in Postgres. If it cannot be
    reached, nothing is counted and the mail is not sent (no mail rather than more than Brevo's
    300); the limits in memory are not counted either."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    unreachable = create_engine("postgresql+psycopg://nobody@127.0.0.1:1/none")
    monkeypatch.setattr(rate_limit, "_database", lambda: Session(unreachable))
    shared = rate_limit.RateLimiter(5, rate_limit.DAY, shared="test")
    memory = rate_limit.RateLimiter(5, rate_limit.DAY)
    assert not rate_limit.try_hit_all((shared, "all"), (memory, "ben"))
    assert (shared.left("all"), memory.left("ben")) == (0, 5)
    shared.undo("all")  # logged, no exception
    unreachable.dispose()


def test_35_the_daily_budgets_are_the_ones_in_the_database():
    shared = {limiter.shared for limiter in rate_limit.ALL if limiter.shared}
    assert shared == {
        "mails",
        "account_mails",
        "open_account_mails",
        "session_mails",
        "student_session_mails",
        "removal_mails",
        "urgent_mails",
        "free_urgent_mails",
        "reminder_mails",
        "calendar_mails",
        "decline_mails",  # #66
        "cv",
    }


def test_35_the_budgets_count_on_a_pool_of_their_own(monkeypatch: pytest.MonkeyPatch):
    """Second review of PR #35 by CS 2: the budgets counted on SessionLocal, the pool of the
    requests (5 + 10), while each request held its own connection: 16 at the same moment waited
    for each other for 30 s, and the app stood still. With Postgres, create_app counts them on a
    small pool of their own (tests/db/test_rate_counts.py measures it)."""
    from types import SimpleNamespace

    from app import main
    from app.db import counting_sessions, engine

    wired: list = []
    monkeypatch.setattr(main, "engine", SimpleNamespace(dialect=SimpleNamespace(name="postgresql")))
    monkeypatch.setattr(main, "counting_sessions", lambda url: ("own pool", url))
    monkeypatch.setattr(rate_limit, "count_in_database", wired.append)
    main.create_app()
    assert wired == [("own pool", get_settings().database_url)]

    counting = counting_sessions("postgresql+psycopg://nobody@127.0.0.1:1/none").kw["bind"]
    assert counting is not engine  # nothing connects before the first count
    assert (counting.pool.size(), counting.pool._max_overflow, counting.pool._timeout) == (3, 0, 5)
    counting.dispose()


def test_35_no_request_holds_its_transaction_while_a_mail_is_counted(
    client: TestClient, engine, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """Third review of PR #35 by CS 2: a request that read something kept its connection, idle in
    transaction, while counting waited up to 5 s for the pool of the budgets (and Brevo after it),
    so many requests at once left the others without a connection. Every route that counts a mail
    releases it first (app/db.release): sign-up, reset, booking, setup, cancellation. The load
    test against Postgres is tests/db/test_request_connections.py."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy.orm import sessionmaker

    from app.db import get_db
    from app.main import app
    from app.services import rate_limit

    sessions: list = []
    make = sessionmaker(bind=engine, expire_on_commit=False)

    def recorded():
        with make() as session:
            sessions.append(session)
            yield session

    app.dependency_overrides[get_db] = recorded
    held: list[bool] = []
    real = rate_limit.RateLimiter._in_database

    def counting(limiter):  # every read and count of a budget in the database (fourth review)
        if limiter.shared:
            held.append(any(session.in_transaction() for session in sessions))
        return real(limiter)

    monkeypatch.setattr(rate_limit.RateLimiter, "_in_database", counting)
    from tests.api.conftest import register, sign_up

    sign_up(client, outbox)  # the confirmation mail
    assert register(client).status_code == 202  # the address has an account
    client.post("/api/auth/password-reset", json={"email": "anna.muster@student.unisg.ch"})
    ben = TestClient(app)
    sign_up(ben, outbox, "ben.beispiel@student.unisg.ch", name="Ben Beispiel")
    start = (datetime.now(UTC) + timedelta(days=3)).replace(minute=0, second=0, microsecond=0)
    body = {"start": start.isoformat(), "format": "technical", "duration_minutes": 60}
    slot = client.post("/api/slots", json=body | {"online": False}).json()
    booking = ben.post("/api/bookings", json={"slot_id": slot["id"]}).json()
    setup = {"online": False, "location": "Bibliothek", "focus": "", "preparation": ""}
    assert client.put(f"/api/bookings/{booking['id']}/setup", json=setup).status_code == 200
    assert client.post("/api/calendar/feed").status_code == 200
    off = client.put("/api/calendar/invitations", json={"invitations": False})
    assert off.status_code == 200  # removes Anna's entry by mail
    assert ben.post(f"/api/bookings/{booking['id']}/cancel").status_code == 200
    assert len(held) >= 9
    assert not any(held)


def test_35_with_any_cookie_no_request_holds_its_transaction_while_a_budget_is_read(
    client: TestClient, engine, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """Fourth review of PR #35 by CS 2: require_login runs for every route, also the public ones,
    and with any cookie, also the made-up "x", it read the session on the request's connection and
    kept it, idle in transaction, while reset and sign-up read the budget (blocked(), up to 5 s)
    and the CV upload counted, read its body and waited for the model. 100 resets with "x" stood
    still. auth._session_user gives the connection back after the read."""
    from sqlalchemy.orm import sessionmaker

    from app.db import get_db
    from app.main import app
    from app.services import rate_limit
    from app.services.cv import get_cv_extractor
    from tests.api.conftest import register, sign_up
    from tests.api.test_cv import HEADERS, PDF, URL, FakeExtractor

    sessions: list = []
    make = sessionmaker(bind=engine, expire_on_commit=False)

    def recorded():
        with make() as session:
            sessions.append(session)
            yield session

    app.dependency_overrides[get_db] = recorded
    app.dependency_overrides[get_cv_extractor] = lambda: FakeExtractor()
    held: list[bool] = []
    real = rate_limit.RateLimiter._in_database

    def counting(limiter):
        if limiter.shared:
            held.append(any(session.in_transaction() for session in sessions))
        return real(limiter)

    sign_up(client, outbox)  # a real cookie as well
    monkeypatch.setattr(rate_limit.RateLimiter, "_in_database", counting)
    made_up = TestClient(app, cookies={"sr_session": "x"})
    for user in (made_up, client):
        reset = {"email": "anna.muster@student.unisg.ch"}
        assert user.post("/api/auth/password-reset", json=reset).status_code == 202
        assert register(user, "new.student@student.unisg.ch").status_code == 202
        assert user.post(URL, content=PDF, headers=HEADERS).status_code == 200
    assert len(held) >= 6
    assert not any(held)


def test_35_the_connection_is_given_back_before_the_answer_is_checked(
    client: TestClient, engine, outbox: Outbox, monkeypatch: pytest.MonkeyPatch
):
    """Fourth review of PR #35 by CS 2: a route returned with its read transaction open, and
    FastAPI checked the answer afterwards in another of the 40 threads; 100 GETs at once (the
    health check, or the pages of one account) held the 15 connections while they waited for a
    thread, and the 25 others waited for a connection: 30 to 60 s still, also before PR #35.
    Every route ends its transaction when it returns (db.ReleasingRoute)."""
    import fastapi.routing
    from sqlalchemy.orm import sessionmaker

    from app.db import get_db
    from app.main import app
    from tests.api.conftest import sign_up

    sessions: list = []
    make = sessionmaker(bind=engine, expire_on_commit=False)

    def recorded():
        with make() as session:
            sessions.append(session)
            yield session

    sign_up(client, outbox)
    app.dependency_overrides[get_db] = recorded
    open_at_answer: list[bool] = []
    real = fastapi.routing.serialize_response

    async def checking(*args, **kwargs):
        open_at_answer.append(any(session.in_transaction() for session in sessions))
        return await real(*args, **kwargs)

    monkeypatch.setattr(fastapi.routing, "serialize_response", checking)
    for path in ("/api/health/db", "/api/me", "/api/overview"):
        assert client.get(path).status_code == 200, path
    assert len(open_at_answer) == 3
    assert not any(open_at_answer)


def test_35_every_route_gives_its_connection_back_when_it_returns():
    """A router without route_class=ReleasingRoute would bring the standstill back (above), and so
    would a route on the app itself (fifth review of PR #35 by CS 2: only the routers were
    looked at; main.py sets the class for the app's own routes too)."""
    from fastapi.routing import APIRoute

    from app.db import ReleasingRoute
    from app.main import ROUTERS, create_app

    routes = [route for _, router in ROUTERS for route in router.routes]
    own = [route for route in create_app().routes if isinstance(route, APIRoute)]
    assert [r.path for r in own] == ["/api/{path:path}"]  # the app's own, beside the routers
    assert len(routes) > 30
    assert [r.path for r in routes + own if not isinstance(r, ReleasingRoute)] == []


def test_35_a_failed_rollback_does_not_hide_the_error_of_the_route(caplog):
    """Fifth review of PR #35 by CS 2: when the rollback after a route fails itself (connection
    gone), its error replaced the route's own in the log. It is logged, and the route's error is
    the one raised; after a route that worked, its answer still goes out."""
    from sqlalchemy.exc import OperationalError
    from sqlalchemy.orm import Session

    from app.db import _released_after

    class Gone(Session):
        def rollback(self):
            raise OperationalError("ROLLBACK", None, Exception("connection gone"))

    def failing(db):
        raise ValueError("the route's own error")

    with pytest.raises(ValueError, match="own error"):
        _released_after(failing)(db=Gone())
    assert "Giving the connection back" in caplog.text
    assert _released_after(lambda db: "answer")(db=Gone()) == "answer"
