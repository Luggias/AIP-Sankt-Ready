"""No request holds a connection while it counts or sends a mail (third review of PR #35 by CS 2).

100 resets with made-up addresses from one IP at the same moment: each read the address in a
transaction on the pool of the requests (5 + 10), and kept the connection, idle in transaction,
while it waited for the pool of the budgets and its advisory lock. 40 answered 500 after the 30 s
of the pool, and /api/health/db took 26.8 s. Now the request releases its connection first
(app/db.release).

Runs only with TEST_DATABASE_URL (CI sets it). The budget counts under a name of its own, whose
rows are deleted afterwards.
"""

import os
import threading
import time
from collections import Counter
from types import SimpleNamespace
from uuid import uuid4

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


def test_100_resets_at_the_same_moment_hold_no_connection_while_they_count(monkeypatch):
    # The pool of the requests as in app/db.py (5 + 10), but giving up after 3 s instead of 30
    requests = create_engine(POSTGRES_URL, pool_size=5, max_overflow=10, pool_timeout=3)
    counting = counting_sessions(POSTGRES_URL)
    tag = f"test-{uuid4().hex[:8]}"
    for limiter in rate_limit.ALL:
        limiter.reset()  # in memory: before counting in the database
    monkeypatch.setattr(rate_limit.account_mails_total, "shared", tag)
    monkeypatch.setattr(rate_limit.account_mails_total, "limit", 2 * REQUESTS)
    rate_limit.count_in_database(counting)

    app = create_app()
    make_session = sessionmaker(bind=requests, expire_on_commit=False)

    def override_db():
        with make_session() as session:
            yield session

    mails: list = []
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_email_sender] = lambda: SimpleNamespace(send=mails.append)

    results: Counter = Counter()
    lock = threading.Lock()
    barrier = threading.Barrier(REQUESTS, timeout=30)

    def reset(i: int) -> None:
        try:
            client = TestClient(app)
            barrier.wait()
            address = f"nobody-{tag}-{i}@student.unisg.ch"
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
        rate_limit.count_in_database(None)
        with make_session() as db, db.begin():
            db.execute(delete(m.RateCount).where(m.RateCount.name == tag))
        requests.dispose()
        counting.kw["bind"].dispose()

    assert busy == 0  # before: all 15 held, idle in transaction
    assert health == 200
    assert results == {202: REQUESTS}
    assert mails == []  # made-up addresses: counted, nothing sent
