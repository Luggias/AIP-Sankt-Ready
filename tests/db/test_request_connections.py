"""No request holds a connection while it counts or sends a mail (third review of PR #35 by CS 2).

100 resets with made-up addresses from one IP at the same moment: each read the address in a
transaction on the pool of the requests (5 + 10), and kept the connection, idle in transaction,
while it waited for the pool of the budgets and its advisory lock. 40 answered 500 after the 30 s
of the pool, and /api/health/db took 26.8 s. Now the request releases its connection first
(app/db.release).

The fourth review found two more ways to the same standstill: any cookie, also a made-up one,
made require_login hold the connection (auth._session_user), and a route kept it after it
returned, until another thread had checked its answer (db.ReleasingRoute).

Runs only with TEST_DATABASE_URL (CI sets it). The budgets count under names of their own, whose
rows are deleted afterwards.
"""

import asyncio
import os
import threading
import time
from collections import Counter
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.orm import sessionmaker

import app.models as m
from app.db import counting_sessions, get_db
from app.main import create_app
from app.services import rate_limit
from app.services.email import get_email_sender

POSTGRES_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")

REQUESTS = 100


@pytest.fixture
def requests_app(monkeypatch):
    """The app on a pool of the requests as in app/db.py (5 + 10), giving up after 3 s, with
    the budgets counted in Postgres under a name of their own."""
    requests = create_engine(POSTGRES_URL, pool_size=5, max_overflow=10, pool_timeout=3)
    counting = counting_sessions(POSTGRES_URL)
    tag = f"test-{uuid4().hex[:8]}"
    for limiter in rate_limit.ALL:
        limiter.reset()
    for limiter in (rate_limit.account_mails_total, rate_limit.open_account_mails_total):
        monkeypatch.setattr(limiter, "shared", f"{tag}-{limiter.shared}")
        monkeypatch.setattr(limiter, "limit", 2 * REQUESTS)
    monkeypatch.setattr(rate_limit.mails_by_ip_day, "limit", 2 * REQUESTS)  # all from one IP
    rate_limit.count_in_database(counting)
    app = create_app()
    make_session = sessionmaker(bind=requests, expire_on_commit=False)

    def override_db():
        with make_session() as session:
            yield session

    mails: list = []
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_email_sender] = lambda: SimpleNamespace(send=mails.append)
    yield SimpleNamespace(app=app, requests=requests, mails=mails)
    rate_limit.count_in_database(None)
    with make_session() as db, db.begin():
        db.execute(delete(m.RateCount).where(m.RateCount.name.like(f"{tag}%")))
    requests.dispose()
    counting.kw["bind"].dispose()


def test_100_resets_at_the_same_moment_hold_no_connection_while_they_count(requests_app):
    """Each request through a TestClient of its own, so each has an event loop and 40 threads of
    its own: this counts the connections held while counting waits."""
    requests, app, mails = requests_app.requests, requests_app.app, requests_app.mails
    results: Counter = Counter()
    lock = threading.Lock()
    barrier = threading.Barrier(REQUESTS, timeout=30)

    def reset(i: int) -> None:
        try:
            client = TestClient(app)
            barrier.wait()
            address = f"nobody-{i}@student.unisg.ch"
            status = client.post("/api/auth/password-reset", json={"email": address}).status_code
        except Exception as error:  # reported, not hanging the others
            status = repr(error)
        with lock:
            results[status] += 1

    held = requests.connect()  # counting waits for this advisory lock, like under load
    held.execute(select(func.pg_advisory_lock(rate_limit._LOCK)))
    threads = [threading.Thread(target=reset, args=(i,)) for i in range(REQUESTS)]
    try:
        for thread in threads:
            thread.start()
        time.sleep(1.5)  # every request has read the address and waits for counting
        busy = requests.pool.checkedout() - 1  # without the one holding the lock
        health = TestClient(app).get("/api/health/db").status_code
    finally:
        held.execute(select(func.pg_advisory_unlock(rate_limit._LOCK)))
        held.close()
        for thread in threads:
            thread.join(timeout=60)

    assert busy == 0  # before: all 15 held, idle in transaction
    assert health == 200
    assert results == {202: REQUESTS}
    assert mails == []  # made-up addresses: counted, nothing sent


# --- Fourth review of PR #35 by CS 2: in one event loop, like uvicorn --------------------------
# Under uvicorn all requests share one loop and its 40 threads: a route that kept its connection
# after it returned waited for a thread to check its answer, while the threads waited for a
# connection.


def _storm(app, method: str, path: str, *, cookies=None, body=None, during=None) -> tuple:
    """REQUESTS requests at once in one event loop; their status codes, and what ``during``
    returned while they ran (after 1.5 s). ``body(i)``: the JSON of the i-th request."""

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test", cookies=cookies
        ) as client:
            tasks = [
                asyncio.create_task(client.request(method, path, json=body(i) if body else None))
                for i in range(REQUESTS)
            ]
            seen = None
            if during:
                await asyncio.sleep(1.5)
                seen = during()
            answers = await asyncio.gather(*tasks, return_exceptions=True)
        return Counter(getattr(a, "status_code", repr(a)) for a in answers), seen

    return asyncio.run(run())


def test_100_resets_with_a_made_up_cookie_hold_no_connection(requests_app):
    """require_login read the session of any cookie on the request's connection and kept it while
    the reset counted: 100 resets with the cookie "x" gave 71 to 80 times 500, and an unrelated
    request waited 60 s. auth._session_user gives the connection back after the read."""
    held = requests_app.requests.connect()  # counting waits for this advisory lock
    held.execute(select(func.pg_advisory_lock(rate_limit._LOCK)))

    def busy_then_release():
        busy = requests_app.requests.pool.checkedout() - 1  # without the one holding the lock
        held.execute(select(func.pg_advisory_unlock(rate_limit._LOCK)))
        return busy

    try:
        answers, busy = _storm(
            requests_app.app,
            "POST",
            "/api/auth/password-reset",
            cookies={"sr_session": "x"},
            body=lambda i: {"email": f"nobody-{i}@student.unisg.ch"},
            during=busy_then_release,
        )
    finally:
        held.close()
    assert busy == 0  # before: all 15, idle in transaction
    assert answers == {202: REQUESTS}
    assert requests_app.mails == []  # made-up addresses: counted, nothing sent


@pytest.mark.parametrize("cookies", [None, {"sr_session": "x"}])
def test_100_reads_at_once_do_not_stand_still(requests_app, cookies):
    """100 GET /api/health/db at once stood the app still for 30 to 60 s, also before PR #35: each
    kept its connection after it returned, until another thread had checked its answer. The
    routes give it back when they return (db.ReleasingRoute)."""
    began = time.monotonic()
    answers, _ = _storm(requests_app.app, "GET", "/api/health/db", cookies=cookies)
    assert answers == {200: REQUESTS}
    assert time.monotonic() - began < 2.5  # before: 500 after the 3 s of the pool
