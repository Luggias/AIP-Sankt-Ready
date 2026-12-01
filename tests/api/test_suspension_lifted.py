"""Package G, step 7 (CS 2): the mail when a suspension ends (FR-27), jobs.suspension_lifted."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models as m
from app.config import get_settings
from app.main import app
from app.services import jobs, rules
from tests.api.conftest import Outbox, sign_up
from tests.api.test_ratings import BEN, rate, session
from tests.api.test_suspension import book_and_cancel_late, move_points_back

LIFTED = "Your suspension has ended"


@pytest.fixture
def pair(client: TestClient, outbox: Outbox):
    sign_up(client, outbox)
    ben = TestClient(app)
    sign_up(ben, outbox, BEN, name="Ben Beispiel")
    return client, ben


def lifted_mails(outbox: Outbox) -> list:
    return [mail for mail in outbox.mails if mail.subject == LIFTED]


def suspend_ben(anna: TestClient, ben: TestClient, first_hour: int = 3) -> None:
    for hours in range(first_hour, first_hour + 8, 2):  # four late cancellations: 4 points
        book_and_cancel_late(anna, ben, hours)


def tick(db: Session, outbox: Outbox) -> dict[str, int]:
    return jobs.suspension_lifted(db, datetime.now(UTC), outbox)


def test_fr27_one_mail_when_the_suspension_ends(pair, db: Session, outbox: Outbox):
    anna, ben = pair
    suspend_ben(anna, ben)
    assert tick(db, outbox) == {"suspension_lifted_mails": 0}  # suspended: noted, no mail
    assert db.scalar(select(m.SuspensionNotice.student_id)) is not None

    move_points_back(db, timedelta(days=121))  # the 120 days are over
    assert tick(db, outbox) == {"suspension_lifted_mails": 1}
    (mail,) = lifted_mails(outbox)
    assert mail.to == BEN
    assert f"{get_settings().app_base_url.rstrip('/')}/blacklist" in mail.text
    assert "from 0" not in mail.text  # not true when a late report ended it early

    assert tick(db, outbox) == {"suspension_lifted_mails": 0}  # only once
    assert len(lifted_mails(outbox)) == 1


def test_fr27_no_mail_for_someone_never_suspended(pair, db: Session, outbox: Outbox):
    anna, ben = pair
    book_and_cancel_late(anna, ben, 3)
    tick(db, outbox)
    move_points_back(db, timedelta(days=121))
    assert tick(db, outbox) == {"suspension_lifted_mails": 0}
    assert db.scalar(select(m.SuspensionNotice)) is None


def test_fr27_a_second_suspension_gets_its_own_mail(pair, db: Session, outbox: Outbox):
    anna, ben = pair
    suspend_ben(anna, ben)
    tick(db, outbox)
    move_points_back(db, timedelta(days=121))
    tick(db, outbox)

    suspend_ben(anna, ben, first_hour=11)  # suspended again
    tick(db, outbox)
    notice = db.scalar(select(m.SuspensionNotice))
    db.refresh(notice)
    assert notice.lifted_mail_at is None
    move_points_back(db, timedelta(days=121))
    tick(db, outbox)
    assert len(lifted_mails(outbox)) == 2


def test_fr26_a_suspension_lifted_by_a_mutual_no_show_is_told(pair, db: Session, outbox: Outbox):
    """Ben: 2 late cancellations and a no-show reported by Anna = 4 points, suspended. Ben
    reports Anna as well within the 7 days: the first mutual no-show is free (option D)."""
    anna, ben = pair
    book_and_cancel_late(anna, ben, 5)
    book_and_cancel_late(anna, ben, 7)
    booking = session(db, anna, ben, timedelta(hours=2))
    assert rate(anna, booking, no_show=True).status_code == 201
    tick(db, outbox)
    assert lifted_mails(outbox) == []

    assert rate(ben, booking, no_show=True).status_code == 201
    assert tick(db, outbox) == {"suspension_lifted_mails": 1}


class Broken:
    def send(self, mail):
        raise OSError("relay down")


def lift(db: Session, mailer, later: timedelta = timedelta()) -> dict[str, int]:
    return jobs.suspension_lifted(db, datetime.now(UTC) + later, mailer)


AFTER = jobs.LIFTED_MAIL_RETRY_AFTER


def test_fr27_a_failed_mail_is_sent_again_later(pair, db: Session, outbox: Outbox):
    """Review of PR #28 by CS 1: the blacklist page promises the mail, so a failed one is not
    marked as sent and is tried again, after LIFTED_MAIL_RETRY_AFTER (independent reviews: not
    in the next ticks, which one outage of the mail service would all fail)."""
    anna, ben = pair
    suspend_ben(anna, ben)
    tick(db, outbox)
    move_points_back(db, timedelta(days=121))

    from app.services import rate_limit

    left = rate_limit.mails_total.left("all")
    assert lift(db, Broken()) == {"suspension_lifted_mails": 0}  # counted only when sent
    # third review of PR #35 by CS 2: each try took one of the 15 for good
    assert rate_limit.mails_total.left("all") == left
    notice = db.scalar(select(m.SuspensionNotice))
    db.refresh(notice)
    assert (notice.lifted_mail_at, notice.lifted_mail_tries) == (None, 1)

    assert lift(db, outbox, AFTER - timedelta(minutes=10)) == {"suspension_lifted_mails": 0}
    assert lift(db, outbox, AFTER) == {"suspension_lifted_mails": 1}
    assert len(lifted_mails(outbox)) == 1
    assert lift(db, outbox, 2 * AFTER) == {"suspension_lifted_mails": 0}  # and then only once


def test_fr27_at_most_three_tries(pair, db: Session, outbox: Outbox):
    """A mail that fails again and again (e.g. a bad address) is given up after three tries."""
    anna, ben = pair
    suspend_ben(anna, ben)
    tick(db, outbox)
    move_points_back(db, timedelta(days=121))
    for i in range(jobs.MAX_LIFTED_MAIL_TRIES):
        lift(db, Broken(), i * AFTER)
    assert lift(db, outbox, 10 * AFTER) == {"suspension_lifted_mails": 0}
    assert lifted_mails(outbox) == []


def test_fr27_a_new_suspension_gets_its_tries_back(pair, db: Session, outbox: Outbox):
    anna, ben = pair
    suspend_ben(anna, ben)
    tick(db, outbox)
    move_points_back(db, timedelta(days=121))
    for i in range(jobs.MAX_LIFTED_MAIL_TRIES):
        lift(db, Broken(), i * AFTER)

    suspend_ben(anna, ben, first_hour=11)  # suspended again
    tick(db, outbox)
    move_points_back(db, timedelta(days=121))
    assert tick(db, outbox) == {"suspension_lifted_mails": 1}


def test_fr27_and_fr29_the_tick_computes_the_suspensions_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    """Review of PR #28 by CS 1: both jobs of the tick use the same suspensions."""
    calls = []
    real = rules.suspensions

    def counted(db, now):
        calls.append(now)
        return real(db, now)

    monkeypatch.setattr(rules, "suspensions", counted)
    secret = get_settings().tick_secret
    assert client.post("/internal/tick", headers={"X-Tick-Secret": secret}).status_code == 200
    assert len(calls) == 1


def test_fr27_runs_in_the_tick(client: TestClient):
    secret = get_settings().tick_secret
    counts = client.post("/internal/tick", headers={"X-Tick-Secret": secret}).json()
    assert counts["suspension_lifted_mails"] == 0


def test_32_the_mail_counts_on_the_budget_and_waits_without_losing_a_try(
    pair, db: Session, outbox: Outbox
):
    """#32: it counted on no limit. Now on mails_total; over it, the notice waits for the next tick
    and the refusal is not a failed try (only MAX_LIFTED_MAIL_TRIES are made)."""
    from app.services import rate_limit

    anna, ben = pair
    suspend_ben(anna, ben)
    tick(db, outbox)
    move_points_back(db, timedelta(days=121))
    for _ in range(rate_limit.mails_total.limit):
        rate_limit.mails_total.hit("all")
    assert tick(db, outbox) == {"suspension_lifted_mails": 0}
    notice = db.scalar(select(m.SuspensionNotice))
    db.refresh(notice)
    assert (notice.lifted_mail_at, notice.lifted_mail_tries) == (None, 0)
    rate_limit.mails_total.reset()
    assert tick(db, outbox) == {"suspension_lifted_mails": 1}
    assert rate_limit.mails_total.left("all") == rate_limit.mails_total.limit - 1
