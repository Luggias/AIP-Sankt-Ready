"""The daily budgets of rate_limit.py in Postgres (review of PR #35 by CS 2): with minReplicas 0 the
container stops after a quiet phase, and counters in memory started from zero, so the 80 sign-up
mails, a pause and 80 more used up Brevo's 300. In the table rate_counts they hold across
restarts, and requests at the same moment cannot both take the last place.

Runs only with TEST_DATABASE_URL (CI sets it), against the schema of the migrations. The rows get
a name of their own per test and are deleted afterwards.
"""

import os
import threading
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session, sessionmaker

import app.models as m
from app.db import counting_sessions
from app.services import rate_limit
from app.services.rate_limit import DAY, RateLimiter, try_hit_all

POSTGRES_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="needs TEST_DATABASE_URL (Postgres)")


@pytest.fixture
def budgets():
    engine = create_engine(POSTGRES_URL, pool_size=30, max_overflow=5)
    make = sessionmaker(bind=engine)
    rate_limit.count_in_database(make)
    tag = f"test-{uuid4().hex[:8]}"
    yield make, tag
    rate_limit.count_in_database(None)
    with make() as db, db.begin():
        db.execute(delete(m.RateCount).where(m.RateCount.name.like(f"{tag}%")))
    engine.dispose()


def test_a_budget_holds_when_the_container_restarts(budgets):
    _, tag = budgets
    before = RateLimiter(3, DAY, shared=tag)
    assert [before.try_hit("all") for _ in range(4)] == [True, True, True, False]
    after = RateLimiter(3, DAY, shared=tag)  # a new process: nothing in its memory
    assert (after.try_hit("all"), after.left("all"), after.blocked("all")) == (False, 0, True)
    after.undo("all")  # a mail that did not go after all
    assert after.left("all") == 1


def test_requests_at_the_same_moment_take_the_last_places_once(budgets):
    _, tag = budgets
    limiter = RateLimiter(10, DAY, shared=tag)
    results: list[bool] = []
    start = threading.Barrier(25)

    def hit() -> None:
        start.wait()
        results.append(limiter.try_hit("all"))

    threads = [threading.Thread(target=hit) for _ in range(25)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results.count(True) == 10
    assert limiter.left("all") == 0


def test_all_or_nothing_with_the_limits_in_memory_and_weights(budgets):
    _, tag = budgets
    shared = RateLimiter(5, DAY, shared=tag)
    small = RateLimiter(2, DAY, shared=f"{tag}-small")
    memory = RateLimiter(1, DAY)
    assert try_hit_all((shared, "all"), (memory, "ben"))
    assert not try_hit_all((shared, "all"), (memory, "ben"))  # refused in memory
    assert not try_hit_all((shared, "all", 2), (small, "all", 3))  # refused in the database
    assert (shared.left("all"), small.left("all")) == (4, 2)  # nothing counted by the refusals
    assert try_hit_all((shared, "all", 4), (small, "all", 2), (memory, "carla"))
    assert (shared.left("all"), small.left("all"), memory.left("carla")) == (0, 0, 0)


def test_hours_older_than_a_day_no_longer_count(budgets):
    make, tag = budgets
    limiter = RateLimiter(5, DAY, shared=tag)
    hour = rate_limit._hour(datetime.now(UTC))
    with make() as db, db.begin():
        db.add(m.RateCount(name=tag, hour=hour - timedelta(hours=25), n=3))  # out of the window
        db.add(m.RateCount(name=tag, hour=hour - timedelta(hours=24), n=2))  # in it: 24 to 25 h
        db.add(m.RateCount(name=tag, hour=hour - timedelta(days=3), n=9))  # deleted when counting
    assert limiter.left("all") == 3
    assert limiter.try_hit("all")
    with make() as db:
        hours = db.scalars(select(m.RateCount.hour).where(m.RateCount.name == tag)).all()
    assert hour - timedelta(days=3) not in hours
    assert sorted(hours)[-1] == hour


def test_requests_that_hold_their_connection_still_count():
    """Second review of PR #35 by CS 2: counted on the pool of the requests, 16 requests at the
    same moment, each holding its own connection, waited for a 16th that never came free (30 s,
    measured with uvicorn), and the app stood still. On a pool of its own (db.counting_sessions)
    they count at once. Here the requests have 4 connections, all held by 4 requests that count
    at the same moment."""
    requests = create_engine(POSTGRES_URL, pool_size=4, max_overflow=0, pool_timeout=2)
    tag = f"test-{uuid4().hex[:8]}"
    limiter = RateLimiter(100, DAY, shared=tag)

    def four_requests(make) -> tuple[list[bool], float]:
        rate_limit.count_in_database(make)
        results: list[bool] = []
        start = threading.Barrier(4)

        def request() -> None:
            with Session(requests) as db:
                db.execute(select(1))  # holds its connection, like a request with a session
                start.wait()
                results.append(limiter.try_hit("all"))

        threads = [threading.Thread(target=request) for _ in range(4)]
        began = time.monotonic()
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return results, time.monotonic() - began

    counting = counting_sessions(POSTGRES_URL)
    try:
        assert four_requests(sessionmaker(bind=requests))[0] == [False] * 4  # before: timed out
        results, seconds = four_requests(counting)
        assert results == [True] * 4
        assert seconds < 2
    finally:
        rate_limit.count_in_database(None)
        with Session(requests) as db, db.begin():
            db.execute(delete(m.RateCount).where(m.RateCount.name == tag))
        requests.dispose()
        counting.kw["bind"].dispose()
