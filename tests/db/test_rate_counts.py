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
from sqlalchemy import create_engine, delete, func, select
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
    at the same moment.

    Each request keeps its connection until all four have counted. Otherwise the first to time
    out gave its connection back, and one that began waiting a little later (CI under load) got
    it in time and counted (failed once on the CI of #60)."""
    requests = create_engine(POSTGRES_URL, pool_size=4, max_overflow=0, pool_timeout=2)
    tag = f"test-{uuid4().hex[:8]}"
    limiter = RateLimiter(100, DAY, shared=tag)

    def four_requests(make) -> tuple[list[bool], float]:
        rate_limit.count_in_database(make)
        results: list[bool] = []
        start = threading.Barrier(4)
        counted = threading.Barrier(4, timeout=10)

        def request() -> None:
            with Session(requests) as db:
                db.execute(select(1))  # holds its connection, like a request with a session
                start.wait()
                results.append(limiter.try_hit("all"))
                counted.wait()  # none gives its connection back while another still waits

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


def test_counting_in_the_database_does_not_hold_the_limits_in_memory(budgets):
    """Third review of PR #35 by CS 2: try_hit_all held the locks of the limits in memory while it
    waited for the database (up to 5 s for the pool of the budgets), so every request with the
    same limiter waited too. Now they are released first; a refusal there takes the hit back."""
    make, tag = budgets
    memory = RateLimiter(5, DAY)
    shared = RateLimiter(1, DAY, shared=tag)
    with make() as db:
        db.execute(select(func.pg_advisory_lock(rate_limit._LOCK)))  # counting waits for it
        waiting = threading.Thread(target=lambda: try_hit_all((memory, "ben"), (shared, "all")))
        waiting.start()
        time.sleep(0.3)
        quick = threading.Thread(target=memory.try_hit, args=("carla",))
        quick.start()
        quick.join(timeout=1)
        held_up = quick.is_alive()  # before: until the one waiting had counted
        db.execute(select(func.pg_advisory_unlock(rate_limit._LOCK)))
        db.commit()
    waiting.join()
    quick.join()
    assert not held_up
    assert shared.left("all") == 0
    assert not try_hit_all((memory, "ben"), (shared, "all"))  # refused in the database
    assert memory.left("ben") == 4  # the first hit only, the refused one taken back


def test_a_mail_paid_ahead_counts_until_a_day_after_its_hour(budgets):
    """Third review of PR #35 by CS 2: the cancellations of FR-12 were paid in the hour of the
    reminder and went a day later, on top of that day's budget. Now they count for the hour of
    the deadline: from now on, and still on the day they go. Given back for that hour; an undo
    without an hour takes from hours up to now, not from one paid ahead."""
    make, tag = budgets
    limiter = RateLimiter(10, DAY, shared=tag)
    deadline = datetime.now(UTC) + timedelta(hours=20)
    assert try_hit_all((limiter, "all", 2, deadline))
    assert limiter.try_hit("all")
    assert limiter.left("all") == 7
    with make() as db:
        hours = select(m.RateCount.hour, m.RateCount.n).where(m.RateCount.name == tag)
        rows = dict(db.execute(hours).all())
    assert rows[rate_limit._hour(deadline)] == 2
    limiter.undo("all")  # the mail of this hour
    limiter.undo("all")  # nothing left up to now: the one paid ahead stays
    assert limiter.left("all") == 8
    limiter.undo("all", 2, deadline)
    assert limiter.left("all") == 10
